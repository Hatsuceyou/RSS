#!/usr/bin/env python3

import urllib.request, xml.etree.ElementTree as ET, html, re, sys, time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime, format_datetime

FEEDS = [
    {"id": "main",    "label": "X メイン",   "account": "@Hatsuce",      "url": "https://fxtwitter.com/hatsuce/feed.xml",      "link": "https://x.com/Hatsuce"},
    {"id": "sub",     "label": "X サブ",     "account": "@82cechan",     "url": "https://fxtwitter.com/82cechan/feed.xml",     "link": "https://x.com/82cechan"},
    {"id": "act",     "label": "X 活動",     "account": "@kenyamasugar", "url": "https://fxtwitter.com/kenyamasugar/feed.xml", "link": "https://x.com/kenyamasugar"},
    {"id": "bsky",    "label": "Bluesky",    "account": "@hatsuce.bsky.social", "url": "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?actor=hatsuce.bsky.social&limit=30", "link": "https://bsky.app/profile/hatsuce.bsky.social"},
    {"id": "blog",    "label": "ブログ",     "account": "りす耳中華街",   "url": "https://risumimi.jp/?mode=rss",                 "link": "https://risumimi.jp/"},
]
FEED_TITLE = "You-Hatsuce Activity"
PAGE_TITLE = "Hatsuceyou"
SITE_TITLE = "Hatsuceyou-Activity"
SITE_DESC = "ここにないものはないらしい Update/30min"

def fetch(url, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 activity-feed-builder"})
            return urllib.request.urlopen(req, timeout=30).read()
        except Exception as e:
            last = e; time.sleep(3 * (i + 1))
    raise last

def clean(text, limit=None):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit] + ("…" if limit and len(text) > limit else "") if limit else text

def parse_bluesky(src):
    """Bluesky has no working /rss for bots (403), so use the public ATProto API."""
    import json as _json
    items = []
    try:
        data = _json.loads(fetch(src["url"]))
    except Exception as e:
        print(f"WARN: {src['label']} 取得失敗: {e}", file=sys.stderr); return items
    for f in data.get("feed", []):
        post = f.get("post", {})
        rec = post.get("record", {}) or {}
        text = clean(rec.get("text") or "")
        if not text or text.startswith("@"):
            continue
        uri = post.get("uri") or ""
        rkey = uri.rsplit("/", 1)[-1] if "/" in uri else ""
        link = f"https://bsky.app/profile/hatsuce.bsky.social/post/{rkey}" if rkey else src["link"]
        try:
            dt = datetime.fromisoformat((post.get("indexedAt") or "").replace("Z", "+00:00"))
        except Exception:
            dt = datetime.now(timezone.utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        items.append({"source": src, "title": text, "desc": text, "link": link, "dt": dt})
    return items

def parse_feed(src):
    if src["id"] == "bsky":
        return parse_bluesky(src)
    items = []
    try:
        root = ET.fromstring(fetch(src["url"]))
    except Exception as e:
        print(f"WARN: {src['label']} 取得失敗: {e}", file=sys.stderr); return items
    for it in root.findall(".//item"):
        title = clean(it.findtext("title") or "")
        desc = clean(it.findtext("description") or "")
        # X: @で始まる投稿はリプライなので除外する
        if src["id"] in ("main", "sub", "act") and (title.startswith("@") or desc.startswith("@")):
            continue
        if not title: title = desc[:60]
        raw_date = it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date")
        try: dt = parsedate_to_datetime(raw_date) if raw_date and "," in raw_date else datetime.fromisoformat((raw_date or "").replace("Z", "+00:00"))
        except Exception: dt = datetime.now(timezone.utc)
        if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
        items.append({"source": src, "title": title, "desc": desc,
                      "link": (it.findtext("link") or src["link"]).strip(), "dt": dt})
    return items

def main():
    all_items = []
    for f in FEEDS: all_items += parse_feed(f)
    all_items.sort(key=lambda x: x["dt"], reverse=True)
    all_items = all_items[:80]
    now = datetime.now(timezone.utc)

    # ---- merged RSS (通知用) ----
    rss_items = ""
    for x in all_items[:50]:
        rss_items += ("<item>"
            f"<title>[{html.escape(x['source']['label'])}] {html.escape(x['title'])}</title>"
            f"<link>{html.escape(x['link'])}</link><guid>{html.escape(x['link'])}</guid>"
            f"<pubDate>{format_datetime(x['dt'])}</pubDate>"
            f"<description>{html.escape('' if x['desc'].startswith(x['title']) else x['desc'][:500])}</description></item>\n")
    feed_xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
        f"<title>{FEED_TITLE}</title><link>./</link><description>{SITE_DESC}</description>"
        f"<lastBuildDate>{format_datetime(now)}</lastBuildDate>{rss_items}</channel></rss>")
    open("feed.xml", "w", encoding="utf-8").write(feed_xml)

    # ---- HTML ----
    badges = "".join(f'<button class="chip" data-f="{f["id"]}">{f["label"]} {f["account"]}</button>' for f in FEEDS)
    cards = ""
    for x in all_items:
        s = x["source"]; d = x["dt"].astimezone(timezone.utc)
        if s["id"] in ("main", "sub", "act", "bsky"):
            body = x["desc"] or x["title"]
            cards += (f'<article class="card" data-src="{s["id"]}">'
                f'<div class="meta"><span class="badge">{s["label"]}</span>'
                f'<time>{d.strftime("%Y/%m/%d %H:%M")}</time></div>'
                f'<h2>{html.escape(body[:220])}</h2>'
                f'<a href="{html.escape(x["link"])}" target="_blank" rel="noopener">元投稿を見る →</a></article>\n')
        else:
            cards += (f'<article class="card" data-src="{s["id"]}">'
                f'<div class="meta"><span class="badge">{s["label"]}</span>'
                f'<time>{d.strftime("%Y/%m/%d %H:%M")}</time></div>'
                f'<h2>{html.escape(x["title"])}</h2><p>{html.escape(x["desc"][:220])}</p>'
                f'<a href="{html.escape(x["link"])}" target="_blank" rel="noopener">元投稿を見る →</a></article>\n')
    page = f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{PAGE_TITLE}</title>
<style>
*{{border-radius:0 !important}}
body{{margin:0;font-family:sans-serif;background:#fff;color:#111}}
header{{border-bottom:1px solid #111;padding:28px 16px 18px;max-width:720px;margin:0 auto}}
header h1{{margin:0 0 6px;font-size:22px;font-weight:normal;letter-spacing:.02em}}
header p{{margin:0;font-size:12px;color:#555}}
header nav{{margin-top:12px;font-size:13px;line-height:2}}
header nav a{{color:#111;margin-right:14px}}
main{{max-width:720px;margin:0 auto;padding:14px 16px 40px}}
.filters{{display:flex;flex-wrap:wrap;gap:0;margin-bottom:8px;border-bottom:1px solid #ddd;padding-bottom:12px}}
.chip{{border:1px solid #111;background:#fff;color:#111;padding:5px 10px;cursor:pointer;font-size:12px;margin:0 6px 6px 0}}
.chip.on{{background:#111;color:#fff}}
.card{{border-bottom:1px solid #ddd;padding:14px 0}}
.card h2{{font-size:15px;margin:6px 0 4px;line-height:1.6;font-weight:normal}}
.card p{{font-size:13px;color:#444;line-height:1.7;margin:0 0 6px}}
.card a{{font-size:12px;color:#111}}
.meta{{display:flex;gap:10px;align-items:center;font-size:11px;color:#777}}
.badge{{border:1px solid #111;color:#111;padding:1px 6px;font-size:11px}}
footer{{max-width:720px;margin:0 auto;padding:0 16px 28px;font-size:11px;color:#999}}
</style></head><body>
<header><h1>{SITE_TITLE}</h1><p>{SITE_DESC}</p>
<nav>
<a href="https://github.com/Hatsuceyou" target="_blank" rel="noopener">Links</a>
<a href="https://x.com/Hatsuce" target="_blank" rel="noopener">X-Main</a>
<a href="https://x.com/82cechan" target="_blank" rel="noopener">X-Sub</a>
<a href="https://x.com/kenyamasugar" target="_blank" rel="noopener">X-Activity</a>
<a href="https://bsky.app/profile/hatsuce.bsky.social" target="_blank" rel="noopener">Bluesky</a>
<a href="https://risumimi.jp/" target="_blank" rel="noopener">Blog</a>
</nav>
<p style="margin-top:8px">最終更新: {now.strftime("%Y/%m/%d %H:%M")} UTC</p></header>
<main><div class="filters"><button class="chip on" data-f="all">全部</button>{badges}</div>
{cards}</main>
<footer>You-Hatsuce Activity</footer>
<script>
document.querySelectorAll('.chip').forEach(b=>b.onclick=()=>{{
 document.querySelectorAll('.chip').forEach(x=>x.classList.remove('on')); b.classList.add('on');
 const f=b.dataset.f;
 document.querySelectorAll('.card').forEach(c=>c.style.display=(f==='all'||c.dataset.src===f)?'':'none');
}});
</script></body></html>"""
    open("index.html", "w", encoding="utf-8").write(page)
    print(f"OK: {len(all_items)} items")

if __name__ == "__main__": main()
