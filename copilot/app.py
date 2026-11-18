"""Streamlit screen for the Data Copilot. All logic lives in engine.py.

    streamlit run copilot/app.py
"""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine  # noqa: E402

st.set_page_config(page_title="Breaking Games Data Copilot", page_icon="📊")
st.title("Breaking Games Data Copilot")
st.caption("Ask a question in plain English. You get the answer, the SQL behind it, and whether it is exact or an estimate.")

EXAMPLES = [
    "What is total revenue?",
    "What are the top 5 products by revenue and their share of revenue?",
    "Compare Organic Search and Meta: sessions, checkout sessions, conversion rate and Meta spend.",
    "How many products are in each reprint bucket, and how much revenue does each bucket hold?",
    "What was the abandonment rate in July 2025 before and after removing bot carts?",
    "Which products are in the Investigate bucket, with their pageviews and units sold?",
]
with st.sidebar:
    st.subheader("Try one of these")
    for q in EXAMPLES:
        if st.button(q, use_container_width=True):
            st.session_state["question"] = q
    st.divider()
    st.caption("Safety: schema only is sent to Claude (no data rows); SELECT-only; 200-row limit; "
               "read-only database connection; 5-second time limit.")

question = st.text_input("Your question", key="question", placeholder="e.g. What is total revenue?")
if question:
    with st.spinner("Writing and running the query..."):
        r = engine.ask(question)
    if r["error"]:
        st.error(f"Could not answer: {r['error']}")
    else:
        if r["label"] == "exact":
            st.success("EXACT — computed directly from Shopify / Meta exports.")
        else:
            st.warning("ESTIMATE — " + "; ".join(r["label_reasons"]))
        st.dataframe(r["result"], use_container_width=True, hide_index=True)
        st.caption(r["plan"])
    with st.expander("SQL used"):
        st.code(r["sql"] or "(none)", language="sql")
    st.caption(f"Session API usage: {engine.llm.COST}")
