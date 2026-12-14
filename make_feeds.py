# /// script
# requires-python = ">=3.10"
# dependencies = ["requests", "beautifulsoup4"]
# ///
"""Build RSS feeds for blogs that don't publish one. Run: uv run make_feeds.py"""

import re
import sys
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup

# To follow another site, add a line: output name, feed title, listing page.
# Posts must live one level under the listing URL (/blog/some-post).
SITES = [
    ("scale-labs", "Scale Labs Blog", "https://labs.scale.com/blog"),
    ("chroma-research", "Chroma Research", "https://www.trychroma.com/research"),
    ("pinecone-blog", "Pinecone Blog", "https://www.pinecone.io/learn/"),
]
MAX_POSTS = 20
OUT_DIR = Path("docs")

MONTHS = ("January February March April May June July August "
          "September October November December").split()
MONTH_RE = "|".join(MONTHS + [m[:3] for m in MONTHS] + ["Sept"])
DATE_PATTERNS = [
    re.compile(r"\b(?P<y>20\d\d)-(?P<m>\d\d)-(?P<d>\d\d)"),
    re.compile(r"\b(?P<m>\d{1,2})/(?P<d>\d{1,2})/(?P<y>20\d\d)\b"),
    re.compile(rf"\b(?P<mon>{MONTH_RE})\b\.?\s+(?:(?P<d>\d{{1,2}}),?\s+)?(?P<y>20\d\d)\b", re.I),
]


def parse_date(text):
    """Return the first date in text (day defaults to 1), or None."""
    hits = [(m.start(), m) for p in DATE_PATTERNS if (m := p.search(text))]
    for _, match in sorted(hits, key=lambda h: h[0]):
        g = match.groupdict()
        if g.get("mon"):
            month = [m[:3].lower() for m in MONTHS].index(g["mon"][:3].lower()) + 1
        else:
            month = int(g["m"])
        try:
            return datetime(int(g["y"]), month, int(g.get("d") or 1), 12, tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def fetch(url):
    response = requests.get(url, timeout=30, headers={"User-Agent": "personal-rss-builder/1.0"})
    response.raise_for_status()
    response.encoding = response.encoding if "charset" in response.headers.get("content-type", "") else "utf-8"
    return BeautifulSoup(response.text, "html.parser")


def post_url(listing_url, href):
    """Return the clean URL if href is a post under the listing page, else None."""
    base = urlsplit(listing_url)
    url = urlsplit(urljoin(listing_url, href))
    if url.netloc.removeprefix("www.") != base.netloc.removeprefix("www."):
        return None
    prefix = base.path.rstrip("/") + "/"
    slug = url.path.removeprefix(prefix).strip("/")
    if not url.path.startswith(prefix) or not slug or "/" in slug or "." in slug:
        return None
    return f"{base.scheme}://{base.netloc}{prefix}{slug}"


def find_posts(listing_url, soup):
    """Map post URL -> {date, text} from the listing page."""
    anchors = [(a, u) for a in soup.find_all("a", href=True) if (u := post_url(listing_url, a["href"]))]
    posts = {}
    for anchor, url in anchors:
        post = posts.setdefault(url, {"date": None, "text": ""})
        post["text"] = post["text"] or anchor.get_text(" ", strip=True)
        node = anchor
        # Look for the date in the link, then in each wrapper that holds only this post.
        while node is not None and post["date"] is None:
            links = {post_url(listing_url, a["href"]) for a in node.find_all("a", href=True)} - {None}
            if links - {url}:
                break
            post["date"] = parse_date(node.get_text(" ", strip=True))
            node = node.parent
    return posts


def meta(soup, *names):
    for name in names:
        tag = soup.find("meta", property=name) or soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return tag["content"].strip()
    return ""


def add_details(url, post):
    """Take title, summary and (if missing) date from the post's own page."""
    try:
        soup = fetch(url)
    except requests.RequestException as error:
        print(f"  warning: {url}: {error}", file=sys.stderr)
        soup = BeautifulSoup("", "html.parser")
    heading = soup.find("h1")
    title = meta(soup, "og:title", "twitter:title") or (heading.get_text(" ", strip=True) if heading else "")
    post["title"] = re.split(r"\s+[|]\s+", title)[0] or post["text"][:120] or url.rsplit("/", 1)[-1]
    post["summary"] = meta(soup, "og:description", "description")
    post["date"] = post["date"] or parse_date(meta(soup, "article:published_time"))


def build_rss(title, listing_url, posts):
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    for tag, value in (("title", title), ("link", listing_url), ("description", f"Unofficial feed for {listing_url}")):
        ET.SubElement(channel, tag).text = value
    for url, post in posts:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = post["title"]
        ET.SubElement(item, "link").text = url
        ET.SubElement(item, "guid").text = url
        ET.SubElement(item, "description").text = post["summary"]
        if post["date"]:
            ET.SubElement(item, "pubDate").text = format_datetime(post["date"])
    ET.indent(rss)
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


def main():
    OUT_DIR.mkdir(exist_ok=True)
    failed = []
    for name, title, listing_url in SITES:
        try:
            posts = find_posts(listing_url, fetch(listing_url))
            if not posts:
                raise ValueError("no post links found (layout changed, or page needs JavaScript)")
            # Newest first. Undated links are usually navigation, so drop them if others have dates.
            dated = [p for p in posts.items() if p[1]["date"]]
            chosen = sorted(dated, key=lambda p: p[1]["date"], reverse=True) if dated else list(posts.items())
            chosen = chosen[:MAX_POSTS]
            for url, post in chosen:
                add_details(url, post)
            (OUT_DIR / f"{name}.xml").write_bytes(build_rss(title, listing_url, chosen))
            print(f"{name}: {len(chosen)} posts")
        except (requests.RequestException, ValueError) as error:
            # Keep the previous feed file rather than overwriting it with nothing.
            print(f"{name}: FAILED: {error}", file=sys.stderr)
            failed.append(name)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
