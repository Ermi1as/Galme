#!/usr/bin/env python3
"""Saves news headlines and the Forex Factory weekly calendar to data/news/ (standard library only)."""
import datetime as dt
import html
import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "news")
CNBC = ("CNBC Economy", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258")
FEEDS = {
    "latest": [("BBC Amharic", "https://feeds.bbci.co.uk/amharic/rss.xml"),
               ("BBC Africa", "https://feeds.bbci.co.uk/news/world/africa/rss.xml"),
               ("Addis Standard", "https://addisstandard.com/feed/")],
    "economy": [("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"), CNBC],
    "usa": [CNBC, ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
            ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml")],
    "crypto": [("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
               ("Cointelegraph", "https://cointelegraph.com/rss"), ("Decrypt", "https://decrypt.co/feed")],
}
FOREX = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; galmee-news-bot)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def tag(el):
    return el.tag.rsplit("}", 1)[-1]


def millis(text):
    for parse in (parsedate_to_datetime, lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00"))):
        try:
            d = parse(text.strip())
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
            return int(d.timestamp() * 1000)
        except Exception:  # noqa: BLE001
            pass
    return 0


def read_feed(source, url):
    items = []
    for node in ET.fromstring(download(url).strip()).iter():
        if tag(node) not in ("item", "entry"):
            continue
        item = {"title": "", "link": "", "ts": 0, "img": "", "src": source}
        for child in node:
            name, text = tag(child), (child.text or "").strip()
            if name == "title":
                item["title"] = html.unescape(text)
            elif name == "link":
                item["link"] = item["link"] or text or child.get("href", "")
            elif name in ("pubDate", "published", "updated", "date"):
                item["ts"] = item["ts"] or millis(text)
            elif name in ("thumbnail", "content", "enclosure") and child.get("url"):
                if not re.search(r"video|audio", child.get("type", "")):
                    item["img"] = item["img"] or child.get("url")
        if item["title"] and item["link"].startswith("http"):
            items.append(item)
    return items[:20]


def save(name, items):
    with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8") as f:
        json.dump({"updated": int(time.time() * 1000), "items": items}, f, ensure_ascii=False)


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, feeds in FEEDS.items():
        items = []
        for source, url in feeds:
            try:
                items += read_feed(source, url)
            except Exception as e:  # noqa: BLE001
                print(f"{name}: {source} failed: {e}")
        if items:  # keep the previous file if every source failed
            unique = {i["link"]: i for i in items}.values()
            save(name, sorted(unique, key=lambda i: i["ts"], reverse=True)[:30])
        print(name, len(items))
    try:
        events = [{"title": e.get("title", ""), "cur": e.get("country", ""), "ts": millis(e.get("date", "")),
                   "impact": e.get("impact", ""), "forecast": e.get("forecast", ""), "previous": e.get("previous", "")}
                  for e in json.loads(download(FOREX).decode("utf-8"))]
        events = [e for e in events if e["ts"]]
        if events:
            save("forex", events)
        print("forex", len(events))
    except Exception as e:  # noqa: BLE001
        print(f"forex failed: {e}")


if __name__ == "__main__":
    main()
