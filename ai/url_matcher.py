"""Suggest product -> web page matches for products that have no page yet.

    python ai/url_matcher.py

1. Candidates: every product-page handle seen in referrals that no product uses yet.
2. Fuzzy score (rapidfuzz, local, free) of each unmatched product's title against every handle.
     score >= 90 and the numbers agree ("#3" vs "-2")  -> auto-accept
     best score < 60                                   -> reject
     anything in between                               -> ask Claude Haiku (top 5 candidates)
3. Write review/url_suggestions.csv. YOU review it (set approved to yes/no), then run ai/promote.py.
Nothing here writes to the warehouse or the seeds.
"""
import re
import sys
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bgpipe import llm  # noqa: E402
from bgpipe.config import REVIEW_DIR  # noqa: E402
from bgpipe.db import connect  # noqa: E402
from bgpipe.text import candidate_slugs  # noqa: E402

AUTO, REJECT, TOP_K, BATCH = 90, 60, 5, 10
OUT = REVIEW_DIR / "url_suggestions.csv"

SYSTEM = (
    "You match Shopify products to their product-page URL handles for Breaking Games, a board game "
    "publisher. Pages are sometimes renamed (e.g. a '2nd Edition: Standard' product may live at a "
    "'standard-edition' page). Say same_product=true only if the page sells this exact product; a base "
    "game page is NOT the same as an expansion, add-on, bundle or a different numbered package."
)
SCHEMA = {
    "type": "object",
    "properties": {"matches": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "product_id": {"type": "integer"},
            "handle": {"type": "string", "description": "one of the candidates, or empty if none match"},
            "same_product": {"type": "boolean"},
            "reason": {"type": "string"},
        },
        "required": ["product_id", "handle", "same_product", "reason"],
        "additionalProperties": False,
    }}},
    "required": ["matches"],
    "additionalProperties": False,
}


def numbers(text):
    return set(re.findall(r"\d+", text))


def load(conn):
    products = pd.read_sql("SELECT product_id, product_title, product_slug FROM dim_product "
                           "WHERE shopify_handle IS NULL ORDER BY product_id", conn)
    used = {r[0] for r in conn.execute("SELECT shopify_handle FROM dim_product WHERE shopify_handle IS NOT NULL")}
    handles = pd.read_sql("SELECT product_handle AS handle, SUM(pageviews) AS pageviews FROM stg_referrals "
                          "WHERE product_handle IS NOT NULL GROUP BY 1", conn)
    # drop handles already taken and truncated/garbled ones like 'dwellings-of-elder='
    handles = handles[~handles["handle"].isin(used) & ~handles["handle"].str.contains(r"[=%\s]")]
    return products, handles.set_index("handle")["pageviews"]


def fuzzy_candidates(title, handle_list):
    spaced = [h.replace("-", " ") for h in handle_list]
    best = {}
    for query in candidate_slugs(title):
        for _, score, i in process.extract(query.replace("-", " "), spaced, scorer=fuzz.token_sort_ratio, limit=TOP_K):
            best[handle_list[i]] = max(best.get(handle_list[i], 0), score)
    return sorted(best.items(), key=lambda kv: -kv[1])[:TOP_K]


def ask_claude(batch):
    lines = []
    for p in batch:
        cands = ", ".join(h for h, _ in p["candidates"])
        lines.append(f"product_id={p['product_id']} | title: {p['product_title']} | slug: {p['product_slug']} | candidates: {cands}")
    allowed = {p["product_id"]: {h for h, _ in p["candidates"]} for p in batch}

    def validate(obj):
        ids = {m["product_id"] for m in obj["matches"]}
        if ids != set(allowed):
            raise ValueError(f"expected product ids {sorted(allowed)}, got {sorted(ids)}")
        for m in obj["matches"]:
            if m["same_product"] and m["handle"] not in allowed[m["product_id"]]:
                raise ValueError(f"handle {m['handle']!r} is not a candidate for product {m['product_id']}")

    prompt = "For each product, pick the candidate handle that is the same product, or none.\n\n" + "\n".join(lines)
    return llm.ask_json(llm.HAIKU, SYSTEM, prompt, SCHEMA, validate=validate)["matches"]


def main():
    conn = connect(read_only=True)
    products, pageviews = load(conn)
    conn.close()
    handle_list = list(pageviews.index)
    print(f"{len(products)} products without a page; {len(handle_list)} unused product-page handles.")

    rows, middle = [], []
    for p in products.to_dict("records"):
        p["candidates"] = fuzzy_candidates(p["product_title"], handle_list)
        top_handle, top_score = p["candidates"][0] if p["candidates"] else ("", 0)
        base = {"product_id": p["product_id"], "product_title": p["product_title"],
                "handle": top_handle, "fuzzy_score": round(top_score)}
        if top_score >= AUTO and numbers(p["product_title"]) == numbers(top_handle):
            rows.append({**base, "method": "fuzzy_auto", "same_product": True,
                         "reason": f"fuzzy score {top_score:.0f}", "approved": "yes"})
        elif top_score < REJECT:
            rows.append({**base, "method": "fuzzy_reject", "same_product": False,
                         "reason": f"best fuzzy score only {top_score:.0f}", "approved": "no"})
        else:
            middle.append(p)

    print(f"Fuzzy: {sum(r['method'] == 'fuzzy_auto' for r in rows)} auto-accepted, "
          f"{sum(r['method'] == 'fuzzy_reject' for r in rows)} rejected, {len(middle)} sent to Claude Haiku.")
    for i in range(0, len(middle), BATCH):
        batch = middle[i:i + BATCH]
        by_id = {p["product_id"]: p for p in batch}
        for m in ask_claude(batch):
            p = by_id[m["product_id"]]
            score = dict(p["candidates"]).get(m["handle"], 0)
            rows.append({"product_id": p["product_id"], "product_title": p["product_title"],
                         "handle": m["handle"] if m["same_product"] else "", "fuzzy_score": round(score),
                         "method": "llm", "same_product": m["same_product"], "reason": m["reason"],
                         "approved": "yes" if m["same_product"] else "no"})

    out = pd.DataFrame(rows).sort_values(["approved", "product_id"], ascending=[False, True])
    out.insert(3, "handle_pageviews", out["handle"].map(pageviews).fillna(0).astype(int))
    REVIEW_DIR.mkdir(exist_ok=True)
    out.to_csv(OUT, index=False)

    yes = out[out["approved"] == "yes"]
    print(f"\nSuggested matches: {len(yes)} ({(yes['method'] == 'llm').sum()} from Claude), "
          f"covering {yes['handle_pageviews'].sum():,} pageviews.")
    for _, r in yes.iterrows():
        print(f"  [{r.method:<10}] {r.product_title[:52]:<52} -> {r.handle}")
    print(f"\nWrote {OUT.relative_to(REVIEW_DIR.parent)}. Review the 'approved' column, then run: python ai/promote.py")
    print(f"API cost: {llm.COST}")


if __name__ == "__main__":
    main()
