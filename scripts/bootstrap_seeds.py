"""One-time draft of the two seed tables. Run once, then review and edit the CSVs by hand.

    python scripts/bootstrap_seeds.py           # writes seeds only if they don't exist yet
    python scripts/bootstrap_seeds.py --force   # overwrite (throws away manual edits!)

seeds/referrer_channel.csv   referrer -> one of the 8 channels, with the rule that fired
seeds/map_product_handle.csv product_title -> page handle, exact slug matches only
                             (the AI URL matcher adds the harder ones later)
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bgpipe.config import CHANNELS, RAW_DIR, SEEDS_DIR  # noqa: E402
from bgpipe.text import candidate_slugs, product_handle  # noqa: E402

DIRECT_LABEL = "(direct)"  # blank referrer = typed the URL, bookmark, or untracked app

# ---- Draft taxonomy: (channel, channel_type) -> referrer names. Anything not listed is Referral.
RULES = {
    ("Meta", "Facebook / Instagram"): {"facebook", "instagram", "meta"},
    ("Organic Search", "Search engine"): {
        "google", "bing", "duckduckgo", "yahoo!", "yandex", "ecosia", "baidu", "brave",
        "qwant", "mojeek", "naver", "startpage", "seznam", "sogou", "ask", "petalsearch",
        "yellow-search", "searchnowfind", "gosearchresults", "resulthunter", "infospace",
        "freespoke", "gibiru", "lilo", "blackle", "polymersearch", "browseand-search",
        "find-open", "ya", "aol", "luxxle", "yahoo",
    },
    ("Paid Ads", "Ad network / paid search"): {
        "googlesyndication", "doubleclick", "adsensecustomsearchads", "syndicatedsearch",
        "admagic", "adcombo", "adlibraryspy", "bigspy", "minea",
    },
    ("Other Social", "Social / video / community"): {
        "tiktok", "youtube", "reddit", "pinterest", "twitter", "linkedin", "snapchat",
        "vkontakte", "odnoklassniki", "nextdoor", "linktr", "beacons", "dcinside",
        "ruliweb", "steamcommunity", "stocktwits", "tinder", "okcupid", "neighbourly",
        "feishu", "workplace", "medium", "blogspot", "feedly", "raindrop",
    },
    ("Email", "Email / webmail"): {
        "gmail", "klaviyo", "outlook.com", "office", "live", "yahoo! mail", "aol mail",
        "seznam mail", "deref-gmx", "deref-mail", "deref-web", "gmx", "mailchi",
        "campaign-archive", "inbox", "emailprotection", "juno", "titan", "zixcentral",
    },
    ("Email", "ISP portal / webmail"): {
        "orange", "bigpond", "t-online", "centurylink", "comcast", "spectrum", "optimum",
        "vodafone", "telenet", "bt", "centrum", "hinet", "wp", "web", "auone", "163",
    },
    ("Internal", "Own sites / shop tooling"): {
        "breakinggames", "dwellingsofeldervaleshop", "poopthegame", "mixtapethegame",
        "fakenewsgame", "breakinggamesdistribution", "shopify", "myshopify", "shopifyapps",
        "pagefly", "localhost", "sheet2site-staging", "scalesstaging", "herokuapp",
        "heroku", "unbouncepages", "aftership", "shop",
    },
    ("Referral", "AI assistant"): {"chatgpt", "perplexity", "openai", "claude", "qwenlm"},
    ("Referral", "Board game community / press"): {
        "boardgamegeek", "bgg", "rpggeek", "boardgamearena", "kickstarter", "gencon",
        "paxsite", "mapyourshow", "tabletopia", "tabletop", "boardlife", "printplaygames",
        "brettspiel-news", "spieletastisch", "boardgamequest", "casualgamerevolution",
        "tabletopgamesblog", "leagueofgamemakers", "gry-planszowe", "milan-spiele",
        "secrethitler", "nerdstable",
    },
}
DEFAULT = ("Referral", "Other website")


def classify(referrer):
    if referrer == DIRECT_LABEL:
        return "Direct", "No referrer", "blank referrer"
    for (channel, ctype), names in RULES.items():
        if referrer in names:
            return channel, ctype, f"listed under {channel} / {ctype}"
    return (*DEFAULT, "default: not on any list")


def build_referrer_seed(referrals):
    refs = referrals["referrer"].fillna(DIRECT_LABEL).str.strip().str.lower()
    out = pd.DataFrame({"referrer": sorted(refs.unique())})
    out[["channel", "channel_type", "rule"]] = out["referrer"].apply(lambda r: pd.Series(classify(r)))
    assert set(out["channel"]) <= set(CHANNELS), "draft used a channel outside the allowed 8"
    return out


def build_product_handle_seed(sales, referrals):
    handles = set(referrals["landing_page"].map(product_handle).dropna())
    rows = []
    for title in sales["product_title"].str.strip():
        match = next((s for s in candidate_slugs(title) if s in handles), None)
        if match:
            rows.append({"product_title": title, "shopify_handle": match, "match_method": "exact_slug"})
    return pd.DataFrame(rows, columns=["product_title", "shopify_handle", "match_method"])


def write(df, path, force):
    if path.exists() and not force:
        print(f"skip  {path.name} (already exists; use --force to overwrite)")
        return
    df.to_csv(path, index=False)
    print(f"wrote {path.name}: {len(df)} rows")


def main():
    force = "--force" in sys.argv
    SEEDS_DIR.mkdir(exist_ok=True)
    referrals = pd.read_csv(RAW_DIR / "referrals.csv", dtype=str)
    sales = pd.read_csv(RAW_DIR / "shopify_sales.csv", dtype=str)

    ref_seed = build_referrer_seed(referrals)
    write(ref_seed, SEEDS_DIR / "referrer_channel.csv", force)
    print(ref_seed["channel"].value_counts().to_string())

    handle_seed = build_product_handle_seed(sales, referrals)
    write(handle_seed, SEEDS_DIR / "map_product_handle.csv", force)
    print(f"products matched to a page: {len(handle_seed)} of {len(sales)}")


if __name__ == "__main__":
    main()
