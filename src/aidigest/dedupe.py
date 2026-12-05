import re
from urllib.parse import parse_qs, urlencode, urlparse

from .models import Item


_ARXIV_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})")


def canonical_id(url: str) -> str:
    m = _ARXIV_RE.search(url)
    if m:
        return f"arxiv:{m.group(1)}"
    p = urlparse(url)
    host = p.netloc.lower().removeprefix("www.")
    path = p.path.rstrip("/")
    identity = f"{host}{path}"
    if host == "qwen.ai" and path == "/blog":
        article_id = parse_qs(p.query).get("id")
        if article_id:
            identity += "?" + urlencode({"id": article_id[0]})
    if (host, path) in {
        ("api-docs.deepseek.com", "/updates"),
        ("docs.bigmodel.cn", "/cn/update/new-releases"),
        ("docs.grok.com", "/developers/release-notes"),
    } and p.fragment:
        identity += "#" + p.fragment
    return identity


def dedupe(items: list[Item]) -> list[Item]:
    seen: set[str] = set()
    out: list[Item] = []
    for it in items:
        if it.id in seen:
            continue
        seen.add(it.id)
        out.append(it)
    return out
