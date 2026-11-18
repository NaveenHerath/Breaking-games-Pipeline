"""Label referrers (e.g. 'duckduckgo', 'klaviyo') with one of the 8 marketing channels using Claude Haiku.

    python ai/referrer_labeller.py test                     # score against seeds/referrer_channel.csv
    python ai/referrer_labeller.py test --labels my.csv     # score against your own labelled file
    python ai/referrer_labeller.py new                      # label referrers missing from the seed

test: hides the known labels, asks Claude in batches of 50, reports agreement % and every disagreement
      (some disagreements may be labels worth fixing). Writes review/referrer_test_results.csv.
new:  writes review/referrer_suggestions.csv (channel, confidence, reason, approved) for you to review.
Only referrer names are sent to the API - no traffic numbers, no customer data.
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bgpipe import llm  # noqa: E402
from bgpipe.config import CHANNELS, REVIEW_DIR, SEEDS_DIR  # noqa: E402
from bgpipe.db import connect  # noqa: E402

BATCH = 50
DEFINITIONS = """Channels (pick exactly one):
- Direct: no referrer at all, shown as "(direct)".
- Organic Search: unpaid results from a search engine (google, bing, duckduckgo, yandex, ecosia...).
- Paid Ads: ad networks and paid search/display (googlesyndication, doubleclick, adsense, syndicated search, ad spy tools).
- Meta: Facebook, Instagram and other Meta properties (paid and organic Meta traffic is not separable here).
- Other Social: social networks, video, forums and link-in-bio tools other than Meta (tiktok, youtube, reddit, pinterest, linktr).
- Email: email clients, webmail, email marketing tools and ISP mail portals (gmail, outlook, klaviyo, mailchimp, gmx).
- Referral: any other website linking to the store: board game communities and press, blogs, partners, AI assistants (chatgpt, perplexity), unknown sites.
- Internal: Breaking Games' own sites and the store's own tooling (breakinggames, game microsites, shopify, localhost, staging)."""
SYSTEM = ("You classify website referrers for Breaking Games, a US board game publisher, into marketing "
          "channels. The referrer is a short source name taken from the visit's referring domain.")
SCHEMA = {
    "type": "object",
    "properties": {"labels": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "referrer": {"type": "string"},
            "channel": {"type": "string", "enum": CHANNELS},
            "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
            "reason": {"type": "string"},
        },
        "required": ["referrer", "channel", "confidence", "reason"],
        "additionalProperties": False,
    }}},
    "required": ["labels"],
    "additionalProperties": False,
}


def label(referrers):
    out = []
    for i in range(0, len(referrers), BATCH):
        batch = referrers[i:i + BATCH]

        def validate(obj, expected=set(batch)):
            got = {x["referrer"] for x in obj["labels"]}
            if got != expected:
                raise ValueError(f"missing {sorted(expected - got)[:5]}, unexpected {sorted(got - expected)[:5]}")

        prompt = f"{DEFINITIONS}\n\nLabel each of these {len(batch)} referrers:\n" + "\n".join(batch)
        out += llm.ask_json(llm.HAIKU, SYSTEM, prompt, SCHEMA, validate=validate)["labels"]
        print(f"  labelled {min(i + BATCH, len(referrers))}/{len(referrers)}")
    return pd.DataFrame(out)


def test_mode(labels_path):
    truth = pd.read_csv(labels_path, dtype=str)[["referrer", "channel"]].dropna()
    truth["referrer"] = truth["referrer"].str.strip().str.lower()
    truth = truth.drop_duplicates("referrer")
    print(f"Test: {len(truth)} labelled referrers from {labels_path.name} (labels hidden from Claude)")
    pred = label(list(truth["referrer"]))
    res = truth.merge(pred, on="referrer", suffixes=("_label", "_claude"))
    res["agree"] = res["channel_label"] == res["channel_claude"]

    print(f"\nAgreement: {res['agree'].sum()} of {len(res)} = {res['agree'].mean():.1%}")
    for conf, g in res.groupby("confidence"):
        print(f"  when Claude says {conf:<6} confidence: {g['agree'].mean():.0%} agree ({len(g)} referrers)")
    print("\nWhere they disagree most (your label -> Claude):")
    print(pd.crosstab(res.loc[~res.agree, "channel_label"], res.loc[~res.agree, "channel_claude"]).to_string())
    print("\nEvery disagreement:")
    for _, r in res[~res["agree"]].sort_values("channel_label").iterrows():
        print(f"  {r.referrer:<28} {r.channel_label:<15} -> {r.channel_claude:<15} ({r.confidence}) {r.reason}")
    REVIEW_DIR.mkdir(exist_ok=True)
    res.to_csv(REVIEW_DIR / "referrer_test_results.csv", index=False)
    print("\nWrote review/referrer_test_results.csv")


def new_mode():
    conn = connect(read_only=True)
    missing = [r[0] for r in conn.execute("SELECT referrer FROM dim_referrer WHERE channel IS NULL ORDER BY referrer")]
    conn.close()
    if not missing:
        print("Every referrer in the data already has a channel in seeds/referrer_channel.csv. Nothing to label.")
        return
    print(f"{len(missing)} new referrers without a channel")
    out = label(missing)
    out["approved"] = ""
    REVIEW_DIR.mkdir(exist_ok=True)
    out.to_csv(REVIEW_DIR / "referrer_suggestions.csv", index=False)
    print(out["channel"].value_counts().to_string())
    print("Wrote review/referrer_suggestions.csv - review it, then add approved rows to seeds/referrer_channel.csv")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["test", "new"])
    ap.add_argument("--labels", type=Path, default=SEEDS_DIR / "referrer_channel.csv")
    args = ap.parse_args()
    test_mode(args.labels) if args.mode == "test" else new_mode()
    print(f"API cost: {llm.COST}")


if __name__ == "__main__":
    main()
