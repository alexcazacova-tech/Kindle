"""Free web access. SearXNG (self-hosted, JSON) if SEARXNG_URL is set, else DuckDuckGo HTML. No API keys."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import urllib.parse
import urllib.request
from html.parser import HTMLParser

UA = "Mozilla/5.0 (X11; Linux x86_64) JarvisOS/0.2"


def _get(url: str, data: bytes | None = None, timeout: int = 20) -> tuple[str, str]:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(1_500_000)
        return raw.decode(r.headers.get_content_charset() or "utf-8", "replace"), r.headers.get("content-type", "")


def search(query: str, n: int = 8) -> list[dict]:
    base = os.environ.get("SEARXNG_URL", "").rstrip("/")
    if base:
        body, _ = _get(f"{base}/search?" + urllib.parse.urlencode({"q": query, "format": "json"}))
        return [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
                for r in json.loads(body).get("results", [])[:n]]
    body, _ = _get("https://html.duckduckgo.com/html/", urllib.parse.urlencode({"q": query}).encode())
    out = []
    for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>',
                         body, re.S):
        href = m.group(1)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        url = q.get("uddg", [href])[0]
        strip = lambda s: re.sub(r"<[^>]+>|&amp;|&#x27;", lambda t: "&" if t.group() == "&amp;" else "'" if t.group() == "&#x27;" else "", s).strip()  # noqa: E731
        out.append({"title": strip(m.group(2)), "url": url, "snippet": strip(m.group(3))})
        if len(out) >= n:
            break
    return out


def _public(host: str) -> bool:
    try:
        for fam, *_rest, sa in socket.getaddrinfo(host, None):
            ip = ipaddress.ip_address(sa[0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except Exception:  # noqa: BLE001
        return False


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg") and self.skip:
            self.skip -= 1

    def handle_data(self, d):
        if not self.skip and d.strip():
            self.parts.append(d.strip())


def fetch(url: str, limit: int = 6000) -> dict:
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname or not _public(u.hostname):
        return {"error": "blocked: only public http(s) URLs"}
    body, ctype = _get(url)
    if "html" in ctype:
        p = _Text()
        p.feed(body)
        body = " ".join(p.parts)
    return {"url": url, "text": body[:limit], "truncated": len(body) > limit}
