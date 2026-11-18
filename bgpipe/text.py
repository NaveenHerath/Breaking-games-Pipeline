"""Text helpers for joining products to their web pages.

Shopify product pages live at /products/<handle>. A handle is a URL-safe version of the
product name ("We're Doomed!" -> "were-doomed"). These two functions produce comparable
strings from each side of that join.
"""
import re
from urllib.parse import unquote

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def slugify(text):
    """Turn a product title into a Shopify-style handle: lower case, words joined by '-'."""
    if not isinstance(text, str):
        return None
    text = text.lower().replace("'", "").replace("’", "")
    return _NON_ALNUM.sub("-", text).strip("-") or None


def candidate_slugs(title):
    """Slugs a title could plausibly have, most specific first.

    Many titles carry SEO suffixes ("Poop | Family Card Game | 2-10 Players") or notes in
    brackets ("(Base Game Required)") that the page handle may or may not include.
    """
    if not isinstance(title, str):
        return []
    variants = [
        title,
        title.split("|")[0],
        re.sub(r"\(.*?\)", "", title.split("|")[0]),
    ]
    seen, out = set(), []
    for v in variants:
        s = slugify(v)
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def product_handle(landing_page):
    """Extract the product handle from a landing page path, or None if it isn't a product page.

    '/collections/games/products/were-doomed?variant=1' -> 'were-doomed'
    """
    if not isinstance(landing_page, str) or "/products/" not in landing_page:
        return None
    handle = landing_page.split("/products/", 1)[1]
    handle = re.split(r"[?&#/]", handle, maxsplit=1)[0]
    handle = unquote(handle).strip().lower()
    return handle or None
