import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import httpx

from aidigest.dedupe import canonical_id
from aidigest.fetchers import official

FIXTURES = json.loads((Path(__file__).parent / 'fixtures/official.json').read_text())
NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)
URLS = {
    'deepseek': 'https://api-docs.deepseek.com/updates/',
    'kimi_news': 'https://www.kimi.com/news/',
    'kimi_research': 'https://www.kimi.com/en/blog/',
    'qwen': 'https://qwen.ai/api/v2/article/retrieval?type=qwen_ai&language=en-US',
    'zhipu': 'https://docs.bigmodel.cn/cn/update/new-releases.md',
    'grok': 'https://docs.grok.com/developers/release-notes',
}


class OfficialTests(unittest.TestCase):
    def test_real_source_parsing_and_window(self):
        expected = {'deepseek': 0, 'kimi_news': 4, 'kimi_research': 0,
                    'qwen': 0, 'zhipu': 2, 'grok': 0}
        for key, body in FIXTURES.items():
            with self.subTest(source=key):
                provider = 'kimi' if key.startswith('kimi') else key
                rows = official.parse_entries(provider, body, URLS[key], NOW)
                self.assertTrue(rows)
                response = httpx.Response(200, text=body, request=httpx.Request('GET', URLS[key]))
                with patch.object(official.httpx, 'get', return_value=response):
                    items = official.fetch(key, URLS[key], provider, 'company', now=NOW)
                self.assertEqual(len(items), expected[key])
                self.assertTrue(all('2026-11-21' <= i.published.date().isoformat() <= '2026-12-05' for i in items))

    def test_changelog_dates_follow_document_order(self):
        rows = official.parse_entries('deepseek', FIXTURES['deepseek'], URLS['deepseek'], NOW)
        self.assertEqual(rows[0][2], '2026-11-13')
        self.assertIn('application APIs', rows[0][0])
        rows = official.parse_entries('grok', FIXTURES['grok'], URLS['grok'], NOW)
        self.assertEqual(rows[0][2], '2026-11-19T00:00:00')
        self.assertTrue(any(r[2].startswith('2025-') for r in rows))

    def test_multiple_releases_on_same_day_are_distinct(self):
        body = '<h2>Date: 2026-12-04</h2><h3 id="a">Model</h3><h3 id="b">API</h3>'
        response = httpx.Response(200, text=body, request=httpx.Request('GET', URLS['deepseek']))
        with patch.object(official.httpx, 'get', return_value=response):
            items = official.fetch('DeepSeek', URLS['deepseek'], 'deepseek', 'company', now=NOW)
        self.assertEqual(len(items), 2)
        self.assertNotEqual(items[0].id, items[1].id)

    def test_article_identity_preserves_only_relevant_parts(self):
        self.assertNotEqual(canonical_id('https://qwen.ai/blog?id=a'), canonical_id('https://qwen.ai/blog?id=b'))
        self.assertEqual(canonical_id('https://qwen.ai/blog?id=a&utm_source=x'), canonical_id('https://qwen.ai/blog?id=a'))
        for key in ('deepseek', 'grok', 'zhipu'):
            base = URLS[key].removesuffix('.md')
            self.assertNotEqual(canonical_id(base+'#one'), canonical_id(base+'#two'))
        self.assertEqual(canonical_id('https://example.com/post#one'), canonical_id('https://example.com/post#two'))
        self.assertEqual(canonical_id('http://arxiv.org/abs/2612.06322v1'), canonical_id('https://arxiv.org/abs/2612.06322v2'))

    def test_filter_future_old_and_duplicate(self):
        body=json.dumps({'data':{'articles':[{'title':'t','path':path,'extra':{'date':date}}
            for path,date in [('new','2026-12-05'),('new','2026-12-05'),('old','2026-11-20'),('future','2026-12-06')]]}})
        response=httpx.Response(200,text=body,request=httpx.Request('GET',URLS['qwen']))
        with patch.object(official.httpx,'get',return_value=response):
            items=official.fetch('qwen',URLS['qwen'],'qwen','company',now=NOW)
        self.assertEqual([i.url for i in items],['https://qwen.ai/blog?id=new'])

    def test_empty_or_failed_source_is_not_no_updates(self):
        with self.assertRaises(ValueError):
            official.parse_entries('kimi','<html>changed layout</html>',URLS['kimi_news'],NOW)
        response=httpx.Response(403,request=httpx.Request('GET',URLS['grok']))
        with patch.object(official.httpx,'get',return_value=response), self.assertRaises(httpx.HTTPStatusError):
            official.fetch('grok',URLS['grok'],'grok','company',now=NOW)

if __name__ == '__main__':
    unittest.main()
