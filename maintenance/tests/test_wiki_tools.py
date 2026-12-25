"""Unit tests for build_index.py and validate_wiki.py."""

from __future__ import annotations

import pathlib
import sys

TOOLS_DIR = pathlib.Path(__file__).resolve().parents[1] / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from build_index import render_index  # noqa: E402
from validate_wiki import validate_wiki  # noqa: E402


def _make_sample_repo(tmp_path: pathlib.Path, *, quote: str = "劳动创造了人本身。", related: str = "[]") -> pathlib.Path:
    wiki = tmp_path / "better-call-socrates" / "references" / "wiki"
    sys_dir = wiki / "systems" / "demo"
    concepts = sys_dir / "concepts"
    concepts.mkdir(parents=True)

    (sys_dir / "overview.md").write_text(
        "---\nid: demo\nname: 示例体系\nsummary: 演示用体系。\nbest_for:\n  - 示例问题\n---\n\n# 示例体系\n",
        encoding="utf-8",
    )
    (concepts / "sample.md").write_text(
        f"""---
id: demo/sample
title: 示例概念
system: demo
aliases:
  - 测试问法
related: {related}
verified_on: 2026-12-17
---

# 示例概念

## 一、它解决什么现实问题
内容

## 二、语境前提与核心论证链
内容

## 三、原著关键语句与真实出处
- **测试要点**
  - 原话：“{quote}”
  - 公开原文链接：https://example.com/demo

## 四、演变与适用边界
内容

## 五、跨流派对照指针
内容
""",
        encoding="utf-8",
    )
    (wiki / "index.md").write_text(render_index(wiki / "systems"), encoding="utf-8")
    return tmp_path


def test_valid_wiki_passes_live_web_quote_check(tmp_path: pathlib.Path) -> None:
    repo = _make_sample_repo(tmp_path)
    res = validate_wiki(
        repo,
        check_urls=True,
        check_index=True,
        url_fetcher=lambda _url: (True, "网页正文：劳动创造了&#8203;人本身。〔1〕后面还有内容。"),
    )
    assert res.errors == []
    assert res.systems_checked == 1
    assert res.concepts_checked == 1
    assert res.quotes_verified == 1
    assert res.urls_checked == 1


def test_mismatched_web_quote_fails_validation(tmp_path: pathlib.Path) -> None:
    repo = _make_sample_repo(tmp_path, quote="这是模型编造的假原话。")
    res = validate_wiki(
        repo,
        check_urls=True,
        check_index=True,
        url_fetcher=lambda _url: (True, "网页正文里只有完全不同的句子。"),
    )
    assert any("quote not found verbatim" in err for err in res.errors)


def test_broken_related_link_fails_validation(tmp_path: pathlib.Path) -> None:
    repo = _make_sample_repo(tmp_path, related="\n  - nonexistent/concept")
    res = validate_wiki(repo, check_urls=False, check_index=True)
    assert any("broken related concept id" in err for err in res.errors)
