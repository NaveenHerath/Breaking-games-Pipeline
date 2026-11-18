"""Generate a SYNTHETIC copy of the six exports: same files, same columns, invented values.

    python synthetic/make_sample.py [output_dir]      # default: synthetic/output/raw

Nothing here is read from the real data. Products, prices and every number are made up, but the
data has the same shape and the same traps as the real exports, so the pipeline and the demo tell
the same story: revenue concentrated in one flagship line whose pages were renamed, bots with large
quantities, a checkout file spanning years while orders cover July 2025 only, and Meta spend that
converts worse than organic search. Deterministic: the same seed always gives the same files.
"""
import csv
import random
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

SEED = 7
TOTAL_REVENUE = 52_000
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "output" / "raw"

# (title, product_type, revenue weight, unit price, page)  page: "slug" | "renamed:<handle>" | "none"
PRODUCTS = [
    ("Hollowmere 2nd Edition: Standard", "Game", 22, 89.99, "renamed:hollowmere-standard-edition-core"),
    ("Hollowmere - EPIC Upgrade Kit", "Game", 20, 199.99, "renamed:hollowmere-epic-edition-core"),
    ("Hollowmere - GRAND Upgrade Kit", "Game", 8, 149.99, "renamed:hollowmere-grand-edition-core"),
    ("Panic Stations!", "Game", 6, 29.99, "slug"),
    ("Hollowmere - Oak Resource Tokens", "Game Accessory", 4, 34.99, "slug"),
    ("Gravy Train | Family Party Game | 3-8 Players", "Game", 3.5, 19.99, "slug"),
    ("Hollowmere - Exclusive Play Mat", "Game Accessory", 3, 49.99, "renamed:hollowmere-custom-play-mat"),
    ("Sockpuppet Senate", "game", 2.8, 24.99, "slug"),
    ("Lantern Thieves | Strategy Game | 2-5 Players", "Game", 2.5, 39.99, "slug"),
    ("Hollowmere - Wyvern Mercenary Mini Expansion", "Game", 2.2, 24.99, "renamed:hollowmere-wyvern-miniature"),
    ("Tumble Town", "Game", 2, 29.99, "slug"),
    ("Panic Stations: Overtime Expansion", "Game", 1.8, 14.99, "renamed:panic-stations-overtime-pack"),
    ("Cosmic Cupcakes", "", 1.6, 19.99, "slug"),
    ("Fable Forge (Base Game)", "Game", 1.4, 44.99, "slug"),
    ("Mild Peril", "Game", 1.2, 19.99, "slug"),
    ("Tumble Town: Booster Pack", "Game", 1.0, 9.99, "renamed:promo-tumble-town-booster-pack"),
    ("Quack Attack", "Game", 0.9, 14.99, "slug"),
    ("Lantern Thieves: Night Market Expansion", "Game", 0.8, 24.99, "slug"),
    ("Gravy Train: Second Helping", "Game", 0.7, 12.99, "slug"),
    ("Knot Again", "Toy", 0.6, 9.99, "slug"),
    ("Sockpuppet Senate: Filibuster Pack", "Game", 0.5, 9.99, "none"),
    ("Pixel Picnic", "Game", 0.5, 19.99, "slug"),
    ("Moonlit Moles", "Game", 0.45, 17.99, "slug"),
    ("Cosmic Cupcakes: Sprinkles Expansion", "Game", 0.4, 9.99, "renamed:cosmic-cupcakes-sprinkles"),
    ("Brick by Brick", "Gift", 0.35, 14.99, "slug"),
    ("Wobble", "Game", 0.3, 12.99, "slug"),
    ("Hollowmere - Dice Tower", "Game Accessory", 0.3, 29.99, "none"),
    ("Fizzbang Pairs", "Game", 0.25, 7.99, "slug"),
    ("Quack Attack: Pond Life", "", 0.2, 9.99, "slug"),
    ("Velvet Heist", "Game", 0.15, 24.99, "slug"),
    ("Ghost Gardeners", "Game", 0.12, 19.99, "slug"),
    ("Paper Planets", "Game", 0.1, 14.99, "slug"),
    ("Mapmaker's Mess", "Game", 0.1, 14.99, "slug"),
    ("Tiny Titans", "Game", 0.08, 9.99, "slug"),
    ("Replacement Parts - DEMO", "Game Accessory", 0, 0, "none"),
]
# Pages that get far more traffic than their sales suggest ("Investigate" candidates)
HIGH_INTEREST = {"Velvet Heist": 3500, "Ghost Gardeners": 2800, "Paper Planets": 1600}

# referrer -> (share of pageviews, pageviews per session, checkout sessions per session)
REFERRERS = {
    "": (0.34, 3.0, 0.0070), "google": (0.18, 2.0, 0.0095), "bing": (0.03, 2.0, 0.0090),
    "duckduckgo": (0.02, 2.1, 0.0090), "facebook": (0.22, 1.15, 0.0016), "instagram": (0.04, 1.2, 0.0016),
    "googlesyndication": (0.012, 1.3, 0.0030), "tiktok": (0.012, 1.4, 0.0030), "youtube": (0.006, 1.5, 0.0030),
    "reddit": (0.006, 2.0, 0.0040), "gmail": (0.012, 2.4, 0.0150), "klaviyo": (0.012, 2.6, 0.0150),
    "boardgamegeek": (0.02, 2.5, 0.0060), "chatgpt": (0.006, 2.2, 0.0060), "myshopify": (0.006, 3.5, 0.0280),
}
TOTAL_PAGEVIEWS = 180_000
CITIES = [("Austin", "Texas", "US"), ("Denver", "Colorado", "US"), ("Toronto", "Ontario", "CA"),
          ("Portland", "Oregon", "US"), ("Leeds", "England", "GB"), ("Chicago", "Illinois", "US")]


def slug(title):
    return re.sub(r"[^a-z0-9]+", "-", title.split("|")[0].lower().replace("'", "")).strip("-")


def handle_for(title, page):
    if page == "none":
        return None
    return page.split(":", 1)[1] if page.startswith("renamed:") else re.sub(r"-base-game$", "", slug(title))


def write(name, header, rows):
    with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"  {name}.csv: {len(rows):,} rows")


def money(x):
    return f"{x:.2f}"


def make_sales(rng):
    total_w = sum(p[2] for p in PRODUCTS)
    rows, units = [], {}
    for title, ptype, w, price, _ in PRODUCTS:
        if w == 0:
            rows.append([title, "Breaking Games", ptype, 0, "0.00", "0.00", "0.00", "0.00", "0.00", "0.00"])
            units[title] = 0
            continue
        total = TOTAL_REVENUE * w / total_w * rng.uniform(0.95, 1.05)
        net = total / 1.065
        gross = round(net / 0.955, 2)
        disc = round(-gross * 0.03, 2)
        ret = round(-gross * 0.015, 2)
        net = round(gross + disc + ret, 2)
        tax = round(net * 0.065, 2)
        n = max(1, round(net / price))
        units[title] = n
        rows.append([title, "Breaking Games", ptype, n, money(gross), money(disc), money(ret), money(net),
                     money(tax), money(net + tax)])
    write("shopify_sales", ["product_title", "product_vendor", "product_type", "net_items_sold", "gross_sales",
                            "discounts", "returns", "net_sales", "taxes", "total_sales"], rows)
    return units


def make_referrals(rng):
    pages = {}
    for title, _, w, _, page in PRODUCTS:
        h = handle_for(title, page)
        if h:
            pages[f"/products/{h}"] = (w ** 0.75) * 1000 + HIGH_INTEREST.get(title, 0) * 4
    pages["/"] = sum(pages.values()) * 0.45
    pages["/collections/all"] = sum(pages.values()) * 0.12
    pages["/products/hollowmere-standard-edition-core?variant=1"] = pages["/products/hollowmere-standard-edition-core"] * 0.05
    total_page_w = sum(pages.values())

    header = ["referrer", "landing_page", "pageviews", "added_to_cart_rate", "pageviews_per_session",
              "conversion_rate", "bounce_rate", "checkout_sessions", "pageviews_previous_year",
              "added_to_cart_rate_previous_year", "pageviews_per_session_previous_year",
              "conversion_rate_previous_year", "bounce_rate_previous_year",
              "sessions_that_completed_checkout_previous_year"]
    rows = []
    for ref, (share, pps, conv) in REFERRERS.items():
        for page, pw in pages.items():
            pv = round(TOTAL_PAGEVIEWS * share * pw / total_page_w * rng.uniform(0.6, 1.4))
            if pv == 0 and rng.random() < 0.7:
                continue
            sessions = max(1, round(pv / (pps * rng.uniform(0.85, 1.15)))) if pv else 0
            checkouts = sum(rng.random() < conv for _ in range(sessions))
            rows.append([ref, page, pv, f"{rng.uniform(0.01, 0.08):.4f}",
                         repr(pv / sessions) if sessions else "0.0",
                         repr(checkouts / sessions) if sessions else "0.0",
                         f"{rng.uniform(0.3, 0.8):.4f}", checkouts, round(pv * rng.uniform(0.5, 1.2)),
                         "", "", "", "", ""])
    write("referrals", header, rows)


def make_checkouts(rng):
    header = ["name", "email", "customer_id", "customer_name", "financial_status", "fulfillment_status",
              "accepts_marketing", "currency", "subtotal", "shipping", "taxes", "total", "discount_code",
              "discount_amount", "shipping_method", "created_at", "lineitem_quantity", "lineitem_name",
              "lineitem_price", "lineitem_sku", "lineitem_discount", "billing_city", "billing_province",
              "billing_country", "shipping_city", "shipping_province", "shipping_country", "payment_method",
              "refunded_amount", "vendor", "risk_level", "source"]
    sellable = [p for p in PRODUCTS if p[2] > 0]
    weights = [p[2] ** 0.6 for p in sellable]
    # cart dates: a long tail back to 2019, most in 2025, exactly 60 in July 2025
    dates = [datetime(2019, 1, 1) + timedelta(days=rng.uniform(0, 2190)) for _ in range(250)]
    dates += [datetime(2025, 1, 1) + timedelta(days=rng.uniform(0, 180)) for _ in range(290)]
    dates += [datetime(2025, 7, 1) + timedelta(days=rng.uniform(0, 28.5)) for _ in range(60)]
    dates.sort()
    bots = set(rng.sample(range(540), 13)) | set(540 + i for i in rng.sample(range(60), 3))

    rows = []
    for i, when in enumerate(dates):
        cart = f"#{30000000000000 + i * 7919}"
        if i in bots:  # one product, a big quantity, usually no address, often at night
            when = when.replace(hour=rng.choice([1, 2, 3, 14]))
            lines = [(rng.choice(sellable[:12]), rng.choice([6, 6, 8, 10, 12]))]
        else:
            lines = [(p, rng.choice([1, 1, 1, 2, 3])) for p in rng.choices(sellable, weights, k=rng.choice([1, 1, 2, 3]))]
        subtotal = round(sum(p[3] * q for p, q in lines), 2)
        ship = 0.0 if subtotal > 75 else 7.99
        tax = round(subtotal * 0.065, 2)
        has_addr = rng.random() < (0.2 if i in bots else 0.55)
        city = rng.choice(CITIES) if has_addr else ("", "", "")
        stamp = when.strftime("%Y-%m-%d %H:%M:%S") + " -0400"
        cust = f"{i + 1:03d}"
        for n, (p, q) in enumerate(lines):
            first = n == 0
            rows.append([
                cart, f"customer_{cust}@example.com", f"9{cust}", f"Customer {cust}", "", "unfulfilled",
                rng.choice(["yes", "no"]), "USD",
                money(subtotal) if first else "", money(ship) if first else "", money(tax) if first else "",
                money(subtotal + ship + tax) if first else "", "", "", "Standard" if first else "", stamp, q,
                p[0], money(p[3]), "", "0", city[0] if first else "", city[1] if first else "",
                city[2] if first else "", city[0] if first else "", city[1] if first else "",
                city[2] if first else "", "", "", "Breaking Games", "Low" if first else "", "web" if first else "",
            ])
    write("shopify_checkouts", header, rows)


def make_orders(rng):
    header = ["day", "sale_id", "order_name", "product_title", "gross_sales", "discounts", "returns", "net_sales",
              "shipping_charges", "return_fees", "taxes", "total_sales"]
    sellable = [p for p in PRODUCTS if p[2] > 0]
    weights = [p[2] for p in sellable]
    rows, sale = [], 18600000000000
    for i in range(55):  # 55 completed orders, July 2025 only
        day = (datetime(2025, 7, 1) + timedelta(days=rng.randint(0, 28))).strftime("%Y-%m-%d")
        name = f"DEMO-{51000 + i}"
        for p in rng.choices(sellable, weights, k=rng.choice([1, 1, 2])):
            sale += rng.randint(1000, 99999)
            tax = round(p[3] * 0.065, 2)
            rows.append([day, sale, name, p[0], money(p[3]), "0.0", "0.0", money(p[3]), "0", "0", money(tax),
                         money(p[3] + tax)])
        sale += rng.randint(1000, 99999)
        rows.append([day, sale, name, "", "0.0", "0.0", "0.0", "0.0", "7.99", "0", "0.0", "7.99"])  # shipping line
    write("shopify_orders", header, rows)


def make_meta(rng):
    header = ["reporting_starts", "reporting_ends", "{name}", "delivery_status", "results", "result_indicator",
              "reach", "frequency", "cost_per_result", "spend_usd", "impressions", "cpm_usd", "link_clicks",
              "shop_clicks", "cpc_usd", "ctr_link", "clicks_all", "ctr_all", "cpc_all_usd"]
    campaigns = [  # (name, result_indicator, results, spend)
        ("DEMO | Traffic | Top of Funnel", "actions:landing_page_view", 21000, 4800.00),
        ("DEMO | Traffic | Hollowmere LPV", "actions:landing_page_view", 9800, 2650.00),
        ("DEMO | Traffic | Panic Stations LPV", "actions:landing_page_view", 2100, 840.00),
        ("DEMO | Sales | Advantage Plus", "actions:offsite_conversion.fb_pixel_purchase", 52, 3950.00),
        ("DEMO | Sales | Add to Cart", "actions:offsite_conversion.fb_pixel_add_to_cart", 180, 960.00),
        ("DEMO | Reach | Retargeting", "reach", 640000, 1100.00),
        ("DEMO | Sales", "", "", 6950.00),
        ("DEMO | Sales | Catalog", "", "", 0.0), ("DEMO | Video Views | Awareness", "", "", 0.0),
        ("Gravy Train Static Ads", "", "", 0.0), ("Tumble Town Launch", "", "", 0.0),
        ("DEMO | Sales | Black Friday", "", "", 0.0),
    ]
    rows = []
    for name, indicator, results, spend in campaigns:
        impressions = int(spend * rng.uniform(45, 75))
        clicks = int(impressions * rng.uniform(0.008, 0.02))
        reach = int(impressions / rng.uniform(1.3, 2.2)) if impressions else 0
        cpr = repr(spend / results) if results else ""
        rows.append(["2025-01-01", "2025-07-29", name, "inactive", results, indicator, reach,
                     repr(impressions / reach) if reach else "", cpr, money(spend), impressions,
                     repr(spend / impressions * 1000) if impressions else "", clicks, "",
                     repr(spend / clicks) if clicks else "", repr(clicks / impressions) if impressions else "",
                     int(clicks * 1.6), "", ""])
    write("meta_campaigns", [h.replace("{name}", "campaign_name") for h in header], rows)
    ad_sets = [r[:] for r in rows[6:7]] * 4
    for i, r in enumerate(ad_sets):
        r[2] = f"DEMO | Sales - Audience {i + 1}"
        r[9] = money(6950.00 / 4)
    write("meta_ad_sets", [h.replace("{name}", "ad_set_name") for h in header], ad_sets)


def main():
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"Writing synthetic exports to {OUT}")
    make_sales(rng)
    make_referrals(rng)
    make_checkouts(rng)
    make_orders(rng)
    make_meta(rng)


if __name__ == "__main__":
    main()
