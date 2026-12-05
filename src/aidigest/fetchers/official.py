"""Dated entries from official lists that are not RSS or static link indexes."""
import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urljoin

import httpx
from selectolax.parser import HTMLParser

from ..dedupe import canonical_id, dedupe
from ..models import Item


def parse_entries(provider: str, body: str, url: str, now: datetime):
    """Return (title, article URL, source date) before applying the lookback."""
    rows = []
    tree = HTMLParser(body)
    if provider == "deepseek":
        date = None
        for node in (n for n in tree.css('*') if n.tag in {'h2', 'h3'}):
            if node.tag == 'h2':
                match = re.search(r'Date:\s*(\d{4}-\d{2}-\d{2})', node.text())
                date = match.group(1) if match else None
            elif date:
                title = node.text(strip=True).replace('\u200b', '')
                anchor = node.attributes.get('id') or 'date-' + date
                rows.append((title, url + '#' + anchor, date))
    elif provider == "kimi":
        for script in tree.css('script'):
            text = script.text().strip()
            prefix = 'self.__next_f.push('
            if not text.startswith(prefix):
                continue
            packet = json.loads(text[len(prefix):].rstrip(';')[:-1])
            if len(packet) < 2 or not isinstance(packet[1], str):
                continue
            for match in re.finditer(r'"articleList":', packet[1]):
                listing, _ = json.JSONDecoder().raw_decode(packet[1][match.end():].lstrip())
                for obj in listing['items']:
                    date = obj.get('date') or obj.get('dateModified')
                    if obj.get('title') and obj.get('href') and date:
                        rows.append((obj['title'], urljoin(url, obj['href']), date))
    elif provider == "qwen":
        for obj in json.loads(body)['data']['articles']:
            rows.append((obj['title'], 'https://qwen.ai/blog?id=' + quote(obj['path']),
                         obj['extra']['date']))
    elif provider == "zhipu":
        for match in re.finditer(r'^\*\*(\d{4}-\d{2}-\d{2})\*\*\s*\n+([^\n]+)', body, re.M):
            date, title = match.groups()
            # Text fragments point to dated entries without dedicated HTML anchors.
            article = url.removesuffix('.md') + '#:~:text=' + quote(date) + ',' + quote(title)
            rows.append((title, article, date))
    elif provider == "grok":
        year = now.year
        for node in (n for n in tree.css('*') if n.tag in {'h2', 'h3'}):
            if node.tag == 'h2':
                label = node.text(strip=True)
                explicit = re.search(r'\b(20\d{2})\b', label)
                if explicit:
                    year = int(explicit.group(1))
                else:
                    try:
                        month = datetime.strptime(label, '%B').month
                        year = now.year - (month > now.month)
                    except ValueError:
                        continue
            else:
                card = node.parent
                while card and 'grid-cols-' not in card.attributes.get('class', ''):
                    card = card.parent
                if card is None:
                    continue
                match = re.match(r'([A-Z][a-z]+ \d{1,2})', card.text(separator=' ', strip=True))
                if match and node.attributes.get('id'):
                    try:
                        parsed = datetime.strptime(f'{match.group(1)} {year}', '%B %d %Y')
                    except ValueError:
                        parsed = datetime.strptime(f'{match.group(1)} {year}', '%b %d %Y')
                    date = parsed.isoformat()
                    rows.append((node.text(strip=True), url + '#' + node.attributes['id'], date))
    else:
        raise ValueError(f'Unknown official source parser: {provider}')
    if not rows:
        raise ValueError(f'No dated articles parsed from {url}; source layout may have changed')
    return rows


def fetch(source_name: str, url: str, provider: str, category: str,
          lookback_days: int = 14, now: datetime | None = None) -> list[Item]:
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=lookback_days)).date()
    response = httpx.get(url, follow_redirects=True, timeout=30.0,
                         headers={'User-Agent': 'Mozilla/5.0 (compatible; AIDigest/0.1)'})
    response.raise_for_status()
    items = []
    for title, link, raw_date in parse_entries(provider, response.text, url, now):
        published = datetime.fromisoformat(raw_date.replace('Z', '+00:00'))
        if cutoff <= published.date() <= now.date():
            items.append(Item(id=canonical_id(link), title=title, url=link,
                              source=source_name, category=category, published=published))
    return dedupe(items)
