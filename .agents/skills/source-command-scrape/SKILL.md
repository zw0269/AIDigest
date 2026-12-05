---
name: source-command-scrape
description: 抓取配置信源的新增内容，依据原文补中文摘要，渲染日报 HTML 并 git commit。用于 scrape、抓取信息、跑日报或更新 digest。
---

# /scrape — AIDigest 一键抓取

在项目根目录执行：抓取 → 补中文 → 渲染与校验 → git commit。用户调用本技能即授权完整流程，不逐条请求确认；除非明确要求，不 push。

## 默认分析与表达要求

以第一性原理，从原始需求和问题本质出发，不从惯例或模板出发，并严格、步步推导其中的逻辑。输出说重点，砍掉一切不改变决策的信息。小白可以懂，如果有复杂的知识信息，需要对该信息进行补充解释。

落实到每条摘要：
- 从原文识别要解决的问题，依据方法、数据和事实形成结论，保留会改变判断的限制。
- 只输出必要依据和结论，不强制套固定栏目或展开冗长推演。复杂术语用一句白话说明。
- 区分事实、作者主张、提案、实验结果与推断；不能把单次演示推广为普遍能力。
- 标题不够时先补读正文、官方说明或视频描述。无法取得时明确标注信息边界，不猜测细节。付费文章只概括实际取得的公开内容。

## 1. 抓取并检查覆盖

```bash
bash scripts/run.sh
```

以 `config/sources.yaml` 为信源唯一配置。公司来源包括现有 OpenAI、Anthropic、Google DeepMind，以及 DeepSeek、Kimi 资讯和研究、Qwen、智谱 GLM、Grok、Gemini 产品更新。

新增官方列表使用 `official` 抓取器，默认只取最近 14 天有日期的条目；Gemini 使用官方 RSS，沿用 RSS 的 14 天窗口。Kimi 资讯使用官网列出的更新日期。Grok 新闻页访问受限时，当前配置使用官方开发者更新日志；智谱使用官方模型与产品发布记录。不要把这些入口的覆盖范围描述成全部公司新闻。

记下本轮新增数和当日累计数。SQLite 已去重，同日重跑会合并当天旧条目。Qwen 文章的 `id` 查询参数、官方更新日志的条目锚点是身份的一部分，不应清掉。

检查日志中的 WARNING / ERROR，不能只看末行 `0 errors`：部分旧抓取器会吞掉异常。访问失败必须报告覆盖不完整，不能说该来源没有新增。新官方解析器在结构失效时会报错；列表解析成功但没有近期文章属于正常无新增。

如果本轮新增为 0，且当天已有产物完整，报告无新增及信源失败情况后结束；若前次中断导致摘要或产物缺失，继续补齐当天已有条目。

## 2. 补中文摘要

读取 `reports/YYYY-MM-DD.md`，把摘要写入 **`data/translations/YYYY-MM-DD.json`**，保留同日已有内容：

```json
{
  "manual_summaries": {"完整条目 URL": "中文核心要点"},
  "translations": {"完整条目 URL": "中文核心要点"}
}
```

- RSS 公司 / 博客：读取 RSS description 或正文，写入 `translations`。可用 `scripts/build_digest.py` 的 `rss_index()`；其缓存截断了长摘要，需要细节时读原文。
- HTML、官方列表、社区来源：读取可用原文后写入 `manual_summaries`。官方列表中的参数和锚点必须保留在 key 中。中文原文也需要登记摘要，不能因为原文是中文就省略。
- arXiv：必须用 `arxiv` 库按报告中的 ID 获取 `summary`，根据摘要写中文要点，放入 `translations`。key 使用完整 `result.entry_id`（含版本后缀）。
- 不再使用过时的 `scripts/data.py`、`TRANSLATIONS` 或 `MANUAL_SUMMARIES` 常量。

批量读取论文摘要示例：

```python
import arxiv
ids = [...]  # 从当日报告取 ID，含 v1 等版本后缀
client = arxiv.Client(page_size=50, delay_seconds=3, num_retries=3)
for result in client.results(arxiv.Search(id_list=ids)):
    print(result.entry_id, result.title, result.summary)
```

## 3. 渲染与校验

```bash
PYTHONPATH=src ./.venv/bin/python scripts/build_digest.py YYYY-MM-DD
PYTHONPATH=src ./.venv/bin/python scripts/build_index.py
```

验证 Markdown 的 `中文:` 行数、HTML 条目数均等于当日累计条目总数，且每个 URL 有对应中文摘要；缺失先补再渲染。检查日期、来源、重复话题及关键限制是否正确。

改动 `config/sources.yaml` 或项目规则后，还必须运行：

```bash
./.venv/bin/python scripts/build_sources_rules.py
```

## 4. 提交与汇报

只 stage 本次相关文件：

```bash
git add data/translations/YYYY-MM-DD.json \
        llm-ai/digests/digest-YYYY-MM-DD.md \
        llm-ai/digests/digest-YYYY-MM-DD.html llm-ai/index.html
git diff --cached --check
git commit -m "content: 抓取 MM-DD 新增 N 条 ..."
```

信源或规则更新时，把相关源文件与 `llm-ai/sources-and-rules.html` 一起提交。不要提交被忽略的报告、SQLite 或无关文件。

简短汇报日期、本轮新增数（同日补抓另列累计数）、来源构成、中文和渲染校验结果、信源失败限制、commit hash，以及日报链接。
