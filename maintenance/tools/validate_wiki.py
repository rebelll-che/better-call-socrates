"""Validate Better Call Socrates Wiki structure, cross-links, live URL reachability, and verbatim web quotes."""

from __future__ import annotations

import argparse
import html as html_lib
import pathlib
import re
import sys
import time
import urllib.request
from dataclasses import dataclass
from typing import Callable

from build_index import REPO_ROOT, parse_frontmatter, render_index

REQUIRED_OVERVIEW_FIELDS = ("id", "name", "summary", "best_for")
REQUIRED_CONCEPT_FIELDS = ("id", "title", "system", "aliases", "related", "verified_on")
REQUIRED_CONCEPT_HEADINGS = ("## 一、", "## 二、", "## 三、", "## 四、", "## 五、")

QUOTE_RE = re.compile(r"^\s*-\s*原话：[“\"](.+)[”\"]\s*$")
PUBLIC_URL_RE = re.compile(r"^\s*-\s*公开原文链接：\s*(https?://[^\s\)>\]\"']+)\s*$")
SOURCE_CHECK_RE = re.compile(r"^\s*-\s*源校验：`?([^`\s]+)`?\s*$")
URL_RE = re.compile(r"https?://[^\s\)>\]\"']+")


@dataclass
class ValidationResult:
    errors: list[str]
    warnings: list[str]
    systems_checked: int = 0
    concepts_checked: int = 0
    quotes_found: int = 0
    quotes_verified: int = 0
    urls_checked: int = 0


def _normalize_for_match(text: str) -> str:
    """Normalize HTML entities, footnote markers, zero-width spaces, and whitespace for strict verbatim matching."""
    cleaned = html_lib.unescape(text)
    cleaned = re.sub(r"〔\d+〕|\[\d+\]", "", cleaned)
    cleaned = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", cleaned)
    cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned


def fetch_web_plain_text(url: str, timeout: float = 20.0, retries: int = 3) -> tuple[bool, str]:
    """Fetch a live webpage (with brief retries) and return (ok, plain_text_or_error_detail)."""
    last_err = "unreachable"
    raw = b""
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": "BetterCallSocratesWikiValidator/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = getattr(resp, "status", 200)
                if not (200 <= code < 400):
                    return False, f"HTTP {code}"
                raw = resp.read()
                last_err = ""
                break
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)
            if attempt + 1 < retries:
                time.sleep(1.0 * (attempt + 1))
    if last_err:
        return False, last_err

    head = raw[:2000].lower()
    if b"gb2312" in head or b"gbk" in head or b"gb18030" in head:
        decoded = raw.decode("gb18030", errors="ignore")
    else:
        try:
            decoded = raw.decode("utf-8")
        except UnicodeDecodeError:
            decoded = raw.decode("gb18030", errors="ignore")

    decoded = re.sub(r"(?is)<(script|style|sup).*?>.*?</\1>", "", decoded)
    plain = re.sub(r"<[^>]+>", "", decoded)
    return True, plain


def validate_wiki(
    repo_root: pathlib.Path = REPO_ROOT,
    *,
    check_urls: bool = False,
    check_index: bool = True,
    url_fetcher: Callable[[str], tuple[bool, str]] = fetch_web_plain_text,
) -> ValidationResult:
    wiki_root = repo_root / "better-call-socrates" / "references" / "wiki"
    systems_dir = wiki_root / "systems"
    index_path = wiki_root / "index.md"
    result = ValidationResult(errors=[], warnings=[])

    if not systems_dir.exists():
        result.errors.append(f"Missing systems directory: {systems_dir}")
        return result

    concept_ids: dict[str, pathlib.Path] = {}
    pending_related: list[tuple[pathlib.Path, str]] = []
    source_cache: dict[pathlib.Path, str] = {}
    web_quote_checks: list[tuple[pathlib.Path, int, str, str]] = []
    all_urls: dict[str, list[pathlib.Path]] = {}

    for sys_dir in sorted(p for p in systems_dir.iterdir() if p.is_dir()):
        result.systems_checked += 1
        overview_path = sys_dir / "overview.md"
        if not overview_path.exists():
            result.errors.append(f"{sys_dir.name}: missing overview.md")
            continue

        try:
            ometa, _ = parse_frontmatter(overview_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            result.errors.append(f"{overview_path}: {exc}")
            continue

        for field in REQUIRED_OVERVIEW_FIELDS:
            if not ometa.get(field):
                result.errors.append(f"{overview_path}: missing required field '{field}'")

        expected_sys_id = str(ometa.get("id", sys_dir.name))
        if expected_sys_id != sys_dir.name:
            result.errors.append(f"{overview_path}: frontmatter id '{expected_sys_id}' != directory '{sys_dir.name}'")

        concepts_dir = sys_dir / "concepts"
        if not concepts_dir.exists():
            result.warnings.append(f"{sys_dir.name}: no concepts/ directory yet")
            continue

        for cf in sorted(concepts_dir.glob("*.md")):
            result.concepts_checked += 1
            raw_text = cf.read_text(encoding="utf-8")
            try:
                cmeta, body = parse_frontmatter(raw_text)
            except ValueError as exc:
                result.errors.append(f"{cf}: {exc}")
                continue

            for field in REQUIRED_CONCEPT_FIELDS:
                if field not in cmeta:
                    result.errors.append(f"{cf}: missing required field '{field}'")

            cid = str(cmeta.get("id", ""))
            if cid:
                if cid in concept_ids:
                    result.errors.append(f"Duplicate concept id '{cid}' in {cf} and {concept_ids[cid]}")
                concept_ids[cid] = cf

            if str(cmeta.get("system", "")) != expected_sys_id:
                result.errors.append(f"{cf}: system '{cmeta.get('system')}' != '{expected_sys_id}'")

            for heading in REQUIRED_CONCEPT_HEADINGS:
                if heading not in body:
                    result.errors.append(f"{cf}: missing required section heading '{heading}'")

            related = cmeta.get("related", [])
            if isinstance(related, list):
                for target in related:
                    pending_related.append((cf, target))

            lines = body.splitlines()
            last_quote: tuple[int, str] | None = None
            quote_verified_locally = False
            for idx, line in enumerate(lines, 1):
                qm = QUOTE_RE.match(line)
                if qm:
                    result.quotes_found += 1
                    last_quote = (idx, qm.group(1))
                    quote_verified_locally = False
                    continue

                sm = SOURCE_CHECK_RE.match(line)
                if sm and last_quote is not None:
                    rel_src = sm.group(1)
                    src_path = (repo_root / rel_src).resolve()
                    if src_path.exists():
                        if src_path not in source_cache:
                            source_cache[src_path] = _normalize_for_match(src_path.read_text(encoding="utf-8"))
                        if _normalize_for_match(last_quote[1]) in source_cache[src_path]:
                            result.quotes_verified += 1
                            quote_verified_locally = True
                        else:
                            result.errors.append(
                                f"{cf}:{idx}: quote not found verbatim in '{rel_src}': {last_quote[1][:60]}..."
                            )
                    continue

                pm = PUBLIC_URL_RE.match(line)
                if pm:
                    url = pm.group(1).rstrip(".,;。；")
                    all_urls.setdefault(url, []).append(cf)
                    if last_quote is not None and not quote_verified_locally:
                        web_quote_checks.append((cf, last_quote[0], last_quote[1], url))
                    last_quote = None
                    continue

                for url in URL_RE.findall(line):
                    all_urls.setdefault(url.rstrip(".,;。；"), []).append(cf)

    # Check related cross-links
    for cf, target in pending_related:
        if target not in concept_ids:
            result.errors.append(f"{cf}: broken related concept id '{target}'")

    # Check index.md freshness
    if check_index:
        expected_index = render_index(systems_dir)
        if not index_path.exists() or index_path.read_text(encoding="utf-8") != expected_index:
            result.errors.append(f"{index_path}: out of date (run maintenance/tools/build_index.py)")

    # Optional live URL reachability + verbatim web quote verification
    if check_urls:
        web_cache: dict[str, tuple[bool, str]] = {}
        for url, files in sorted(all_urls.items()):
            result.urls_checked += 1
            ok, payload = url_fetcher(url)
            if ok:
                web_cache[url] = (True, _normalize_for_match(payload))
            else:
                web_cache[url] = (False, payload)
                locs = ", ".join(sorted({f.name for f in files}))
                result.errors.append(f"URL check failed ({payload}) for {url} (referenced in {locs})")

        for cf, line_no, quote, url in web_quote_checks:
            ok, norm_body = web_cache.get(url, (False, "unfetched"))
            if not ok:
                continue  # URL failure already reported above
            if _normalize_for_match(quote) in norm_body:
                result.quotes_verified += 1
            else:
                result.errors.append(
                    f"{cf.name}:{line_no}: quote not found verbatim at {url}: {quote[:60]}..."
                )

    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Better Call Socrates Wiki")
    parser.add_argument("--check-urls", action="store_true", help="Fetch live URLs and verify quotes verbatim")
    parser.add_argument("--no-index-check", action="store_true", help="Skip index.md freshness check")
    args = parser.parse_args(argv)

    res = validate_wiki(check_urls=args.check_urls, check_index=not args.no_index_check)
    print(
        f"Checked {res.systems_checked} system(s), {res.concepts_checked} concept(s), "
        f"{res.quotes_verified}/{res.quotes_found} quote(s) verified, "
        f"{res.urls_checked} URL(s) checked."
    )
    for w in res.warnings:
        print(f"WARN: {w}")
    for e in res.errors:
        print(f"ERROR: {e}", file=sys.stderr)
    if res.errors:
        return 1
    print("WIKI VALIDATION OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
