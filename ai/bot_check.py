"""Bot check: does an unsupervised model re-find the 28 rule-flagged bot carts, and what else looks odd?

    python ai/bot_check.py

Isolation Forest in plain English: it builds many random trees that keep splitting the carts on
random features. Normal carts look alike, so it takes many splits to isolate one. A weird cart
(12 units of one product at 3am, alongside 9 identical carts that day) gets isolated in a few
splits. Fewer splits = higher anomaly score. No labels are used, so it can find patterns no rule names.

Reads int_carts / stg_shopify_checkouts read-only. Writes review/bot_suggestions.csv only.
"""
import sys
from pathlib import Path

import pandas as pd
from sklearn.ensemble import IsolationForest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bgpipe.config import REVIEW_DIR  # noqa: E402
from bgpipe.db import connect  # noqa: E402

FEATURES = {
    "max_line_quantity": "largest quantity on one line",
    "total_units": "total units in the cart",
    "distinct_products": "number of different products",
    "subtotal": "cart subtotal (USD)",
    "no_address": "no shipping address entered",
    "night_hour": "created between midnight and 5am (store time)",
    "same_product_carts_that_day": "carts with the same product on the same day",
}
FLAG_SHARE = 0.05     # the model flags the most unusual 5% of carts (~53 of 1,062)
REASON_PERCENTILE = 0.97


def build_features(conn):
    carts = pd.read_sql("SELECT * FROM int_carts", conn)
    lines = pd.read_sql(
        "SELECT cart_id, line_product_name, DATE(created_at_local) AS day "
        "FROM stg_shopify_checkouts WHERE line_product_name IS NOT NULL", conn)
    # fill each line's day from its cart (created_at sits on the first line only for some carts)
    lines["day"] = lines["day"].fillna(lines["cart_id"].map(carts.set_index("cart_id")["created_at_local"].str[:10]))
    per_day = lines.drop_duplicates(["cart_id", "line_product_name"]) \
                   .groupby(["day", "line_product_name"])["cart_id"].transform("count")
    lines["same_product_carts_that_day"] = per_day
    same = lines.groupby("cart_id")["same_product_carts_that_day"].max()

    hour = pd.to_datetime(carts["created_at_local"]).dt.hour
    feats = pd.DataFrame({
        "cart_id": carts["cart_id"],
        "max_line_quantity": carts["max_line_quantity"].fillna(0),
        "total_units": carts["total_units"].fillna(0),
        "distinct_products": carts["distinct_products"].fillna(0),
        "subtotal": carts["subtotal"].fillna(0),
        "no_address": 1 - carts["has_address"].fillna(0),
        "night_hour": hour.between(0, 4).astype(int),
        "same_product_carts_that_day": carts["cart_id"].map(same).fillna(0),
    })
    return carts, feats


def reasons(row, thresholds):
    hits = [f"{FEATURES[f]} = {row[f]:g}" for f in ("max_line_quantity", "total_units", "distinct_products",
                                                      "subtotal", "same_product_carts_that_day")
            if row[f] >= thresholds[f]]
    if not hits and row["no_address"] and row["night_hour"]:
        hits.append("night-time cart with no address")
    return "; ".join(hits) or "unusual combination of features"


def main():
    conn = connect(read_only=True)
    carts, feats = build_features(conn)
    conn.close()

    X = feats[list(FEATURES)]
    model = IsolationForest(n_estimators=300, contamination=FLAG_SHARE, random_state=42).fit(X)
    feats["anomaly_score"] = -model.score_samples(X)          # higher = more unusual
    feats["model_flag"] = (model.predict(X) == -1).astype(int)
    feats["rule_flag"] = carts["is_bot"].values
    thresholds = X.quantile(REASON_PERCENTILE)
    feats["reason"] = feats.apply(lambda r: reasons(r, thresholds), axis=1)

    rule = feats["rule_flag"] == 1
    both = int((rule & (feats["model_flag"] == 1)).sum())
    n_rule, n_model = int(rule.sum()), int(feats["model_flag"].sum())
    print(f"Carts: {len(feats):,}  |  rule flags (any line qty > 5): {n_rule}  |  model flags (top {FLAG_SHARE:.0%}): {n_model}")
    print(f"Recall: the model re-finds {both} of the {n_rule} rule-flagged carts ({both / n_rule:.0%}) without being told the rule.")
    ranks = feats["anomaly_score"].rank(ascending=False)
    top10 = int((rule & (ranks <= len(feats) * 0.10)).sum())
    print(f"Within the most unusual 10%: {top10} of {n_rule}. Rule carts' median anomaly rank: "
          f"{ranks[rule].median():.0f} of {len(feats):,}")
    print("Typical rule cart: 6 units of ONE product, $60-$185, usually no address, no same-day spike -"
          " only mild outliers, so some may be real bulk buyers rather than bots.")

    new = feats[(feats["model_flag"] == 1) & ~rule].sort_values("anomaly_score", ascending=False)
    print(f"\nTop 10 NEW unusual carts (flagged by the model, not by the rule) - {len(new)} in total:")
    show = new.head(10).merge(carts[["cart_id", "created_at_local"]], on="cart_id")
    for _, r in show.iterrows():
        print(f"  {r.cart_id:<10} {str(r.created_at_local)[:16]}  score {r.anomaly_score:.3f}  {r.reason}")

    REVIEW_DIR.mkdir(exist_ok=True)
    out = feats[(feats["model_flag"] == 1) | rule].sort_values("anomaly_score", ascending=False)
    out = out[["cart_id", "rule_flag", "model_flag", "anomaly_score", "reason", *FEATURES]].round(4)
    out["approved"] = ""   # you fill: yes = treat as bot, no = real customer
    out.to_csv(REVIEW_DIR / "bot_suggestions.csv", index=False)
    print(f"\nWrote review/bot_suggestions.csv ({len(out)} carts to review). No API used, nothing written to the warehouse.")


if __name__ == "__main__":
    main()
