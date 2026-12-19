"""Automatically generate and check better-call-socrates/references/wiki/index.md."""

from __future__ import annotations

import argparse
import pathlib
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
WIKI_ROOT = REPO_ROOT / "better-call-socrates" / "references" / "wiki"
SYSTEMS_DIR = WIKI_ROOT / "systems"
INDEX_PATH = WIKI_ROOT / "index.md"


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Parse minimal flat YAML frontmatter (scalars + string lists) using stdlib only."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("Missing opening YAML frontmatter delimiter '---'")
    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        raise ValueError("Missing closing YAML frontmatter delimiter '---'")

    data: dict[str, Any] = {}
    current_key: str | None = None
    for raw in lines[1:end_idx]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw.startswith("  - ") or raw.startswith("- "):
            if current_key is None or not isinstance(data.get(current_key), list):
                raise ValueError(f"Unexpected list item in frontmatter: {raw!r}")
            item = raw.split("-", 1)[1].strip().strip("\"'")
            data[current_key].append(item)
            continue
        if ":" not in raw:
            raise ValueError(f"Invalid frontmatter line: {raw!r}")
        key, val = raw.split(":", 1)
        key = key.strip()
        val = val.strip()
        if val == "":
            data[key] = []
            current_key = key
        elif val == "[]":
            data[key] = []
            current_key = None
        else:
            data[key] = val.strip("\"'")
            current_key = None

    body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")
    return data, body


def render_index(systems_dir: pathlib.Path) -> str:
    """Build deterministic Markdown content for wiki/index.md."""
    out: list[str] = [
        "# 思想 Wiki 总地图",
        "",
        "> 本文件由 `maintenance/tools/build_index.py` 自动生成，请勿手改。",
        "",
        "阅读本总地图，根据用户当前困惑的本质，自主挑选最切题的 1 个或多个思想体系与词条深入阅读。",
        "",
    ]

    if not systems_dir.exists():
        return "\n".join(out) + "\n"

    system_dirs = sorted(p for p in systems_dir.iterdir() if p.is_dir())
    out.append("## 收录思想体系一览")
    out.append("")
    out.append("| 体系 | 一句话定位 | 擅长拆解的现实问题 | 总览路径 |")
    out.append("| --- | --- | --- | --- |")

    sections: list[str] = []
    for sys_dir in system_dirs:
        overview_path = sys_dir / "overview.md"
        if not overview_path.exists():
            continue
        meta, _ = parse_frontmatter(overview_path.read_text(encoding="utf-8"))
        sys_id = str(meta.get("id", sys_dir.name))
        name = str(meta.get("name", sys_id))
        summary = str(meta.get("summary", ""))
        best_for_list = meta.get("best_for", [])
        best_for = "；".join(best_for_list) if isinstance(best_for_list, list) else str(best_for_list)
        rel_overview = f"systems/{sys_dir.name}/overview.md"
        out.append(f"| **{name}** (`{sys_id}`) | {summary} | {best_for} | `{rel_overview}` |")

        concepts_dir = sys_dir / "concepts"
        concept_files = sorted(concepts_dir.glob("*.md")) if concepts_dir.exists() else []
        sec: list[str] = [
            f"## {name}（`{sys_id}`）",
            "",
            f"- 体系总览：`{rel_overview}`",
            "",
            "| 词条 | ID | 常见问法关键词 | 路径 |",
            "| --- | --- | --- | --- |",
        ]
        for cf in concept_files:
            cmeta, _ = parse_frontmatter(cf.read_text(encoding="utf-8"))
            ctitle = str(cmeta.get("title", cf.stem))
            cid = str(cmeta.get("id", f"{sys_id}/{cf.stem}"))
            aliases = cmeta.get("aliases", [])
            alias_str = " / ".join(aliases) if isinstance(aliases, list) else str(aliases)
            rel_concept = f"systems/{sys_dir.name}/concepts/{cf.name}"
            sec.append(f"| {ctitle} | `{cid}` | {alias_str} | `{rel_concept}` |")
        sec.append("")
        sections.extend(sec)

    out.append("")
    out.extend(sections)
    return "\n".join(out).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or check wiki/index.md")
    parser.add_argument("--check", action="store_true", help="Exit non-zero if index.md is out of date")
    args = parser.parse_args(argv)

    expected = render_index(SYSTEMS_DIR)
    if args.check:
        if not INDEX_PATH.exists():
            print(f"ERROR: {INDEX_PATH} does not exist. Run build_index.py first.", file=sys.stderr)
            return 1
        actual = INDEX_PATH.read_text(encoding="utf-8")
        if actual != expected:
            print(f"ERROR: {INDEX_PATH} is out of date. Run build_index.py to refresh.", file=sys.stderr)
            return 1
        print("INDEX CHECK OK")
        return 0

    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(expected, encoding="utf-8", newline="\n")
    print(f"WROTE {INDEX_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
