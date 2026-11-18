"""Organize inspected MIA pages locally; never install or publish this collection."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from collect import ROOT, load, save


BOOKS = [
    {"title": "哲学的贫困", "slug": "poverty-of-philosophy", "volume": "04",
     "pages": list(range(11, 15)), "edition": "《马克思恩格斯全集》第4卷（MIA中文网页；具体印次待核）",
     "page_ranges": ["71—198（全书范围；本页为题页及出版说明）", "75", "77—137", "138—198"]},
    {"title": "政治经济学批判", "slug": "critique-of-political-economy", "volume": "13",
     "pages": list(range(1, 8)), "edition": "《马克思恩格斯全集》第13卷（MIA中文网页；具体印次待核）",
     "page_ranges": ["7—11", "15—53", "54起", "77起", "112起", "143起", "148起"]},
]


def tidy(text):
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


class Page:
    def __init__(self, source):
        self.source = source
        self.url = source["url"]
        self.key = "-".join(self.url.split("/")[-2:]).replace(".htm", "")
        self.soup = BeautifulSoup((ROOT / source["path"]).read_bytes(), "html.parser")
        self.encoding = self.soup.original_encoding
        self.body = self.soup.body
        nav = self.body.find("hr", attrs={"color": re.compile("^#808080$", re.I)})
        assert nav is not None and nav.parent is self.body, self.url
        for node in list(nav.previous_siblings):
            node.extract()
        nav.extract()
        self.editorial = []
        boundary = self.body.find("hr", attrs={"color": re.compile("^#C0C0C0$", re.I), "width": "60%"})
        if boundary:
            following = list(boundary.next_siblings)
            assert "注释：" in "".join(str(n) for n in following)[:400], self.url
            self.editorial = [n.extract() for n in following]
            boundary.extract()
        self.notes = []
        self.visited = Counter()
        self.tables = []
        self.issues = []
        self.pub = []

    def children(self, node, *, in_note=False):
        return "".join(self.render(c, in_note=in_note) for c in node.children)

    def render(self, node, *, in_note=False):
        if isinstance(node, Comment):
            return ""
        if isinstance(node, NavigableString):
            self.visited[id(node)] += 1
            return re.sub(r"\s+", " ", str(node))
        if not isinstance(node, Tag):
            return ""
        name = node.name
        if name == "br":
            return "\n\n"
        if name == "hr":
            return "\n\n---\n\n"
        if name == "img":
            raise ValueError(f"Image needs explicit handling: {self.url}")
        if name == "font" and node.get("color", "").lower() == "#003e00" and not in_note:
            content = tidy(self.children(node, in_note=True))
            number = len(self.notes) + 1
            label = "原页随文注，署名未核"
            plain = node.get_text("", strip=True)
            if re.search(r"译者注[］\]。]*$", plain):
                label = "译者注"
            elif re.search(r"编者注[］\]。]*$", plain):
                label = "编者注"
            elif "恩格斯在1885年" in plain or "弗・恩" in plain or "弗·恩" in plain:
                label = "恩格斯增注（按原署名）"
            self.notes.append({"id": f"{self.key}-n{number}", "label": label, "text": content})
            return f"[^{self.key}-n{number}]"
        if name == "table":
            return self.table(node, in_note=in_note)
        if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            assert len(node.get_text()) < 250, f"Malformed heading {self.url}"
            return f"\n\n{'#' * int(name[1])} {self.children(node, in_note=in_note).strip()}\n\n"
        classes = node.get("class", [])
        if name == "p" and any(c.startswith("title") for c in classes):
            return "\n\n## " + self.children(node, in_note=in_note).strip() + "\n\n"
        if name in {"b", "strong", "i", "em"}:
            text = self.children(node, in_note=in_note).strip()
            return f"**{text}**" if text else ""
        if name in {"sup", "sub"}:
            return f"<{name}>" + self.children(node, in_note=in_note) + f"</{name}>"
        if name == "a":
            text = self.children(node, in_note=in_note)
            href = node.get("href")
            # Links to the source preserve original numbered note locations.
            return f"[{text}]({urljoin(self.url, href)})" if href and text else text
        text = self.children(node, in_note=in_note)
        if name == "div" and node.get("align") == "right" and "原文是" in node.get_text():
            text = tidy(text)
            marker = "卡・马克思写于"
            assert marker in text, self.url
            signature, publication = text.split(marker, 1)
            self.pub.append(marker + publication)
            return "\n\n" + signature.strip() + "\n\n"
        if name in {"p", "div", "center", "blockquote"}:
            text = tidy(text)
            if name == "blockquote" or (name == "div" and "a3" in classes):
                text = "\n".join("> " + line for line in text.splitlines())
            return "\n\n" + text + "\n\n"
        return text

    def table(self, node, *, in_note=False):
        rows = node.find_all("tr")
        cells_per_row = [len(r.find_all(["td", "th"], recursive=False)) for r in rows]
        self.tables.append({"text_start": node.get_text(" ", strip=True)[:65], "rows": len(rows), "cells_per_row": cells_per_row})
        # Two comparison tables have an ornamental brace between label and text.
        if self.url.endswith("/04/014.htm"):
            output = ["| 项目 | 原文 |", "| --- | --- |"]
            for row in rows:
                cells = row.find_all(["td", "th"], recursive=False)
                values = [tidy(self.children(c, in_note=in_note)).replace("\n\n", "<br>").replace("|", "&#124;") for c in cells]
                if not any(values):
                    continue
                assert len(cells) == 3, values
                assert values[1].strip() in {"｛", "["}, values
                output.append(f"| {values[0]} | {values[2]} |")
            return "\n\n" + "\n".join(output) + "\n\n"
        if self.url.endswith("/13/006.htm"):
            # The source stores this table in a single cell, separated by spaces.
            raw = self.children(node, in_note=in_note)
            clean = tidy(raw)
            output = ["**1盎斯银的价格**", "", "| 年份 | 3月（原页单位：辨士） | 7月（同左） | 11月（同左） |", "| --- | --- | --- | --- |"]
            year_lines = [line for line in clean.splitlines() if re.match(r"185[2-8] ", line)]
            assert len(year_lines) == 7
            for line in year_lines:
                values = line.split()
                assert len(values) == 4, values
                output.append("| " + " | ".join(values) + " |")
            self.issues.append("13/006银价表原网页单位写‘辨士’，原样保留，待核同版原页；注释末缺右方括号也是源页原状。")
            return "\n\n" + "\n".join(output) + "\n\n"
        assert max(cells_per_row) == 1 and len(rows) == 1, f"Uninspected table {self.url}"
        text = tidy(self.children(node, in_note=in_note))
        if self.url.endswith("/13/002.htm"):
            # Preserve each equation and the half fraction, without flattening rows.
            return "\n\n" + "\n".join("> " + line for line in text.splitlines()) + "\n\n"
        return "\n\n" + text + "\n\n"

    def convert(self):
        body = tidy(self.children(self.body))
        if "/13/" in self.url:
            body = restore_critique_headings(body, self.url)
        editorial = tidy("".join(self.render(n) for n in self.editorial))
        expected = [n for root in [self.body, *self.editorial] for n in ([root] if isinstance(root, NavigableString) else root.descendants)
                    if isinstance(n, NavigableString) and not isinstance(n, Comment)]
        assert all(self.visited[id(n)] == 1 for n in expected), self.url
        assert len(self.visited) == len(expected), self.url
        assert "\ufffd" not in body + editorial
        return body, editorial, {
            "source": self.url, "source_path": self.source["path"], "source_sha256": self.source["sha256"],
            "encoding": self.encoding, "text_nodes": len(expected), "all_text_nodes_visited_once": True,
            "inline_notes": len(self.notes), "editorial_notes_separated": bool(editorial),
            "tables": self.tables, "issues": self.issues,
        }


def restore_critique_headings(body, url):
    # Explicit mapping read from volume 13's directory, never inferred from length.
    page = url.rsplit("/", 1)[1]
    replacements = {
        "001.htm": {"## 政治经济学批判[1]": "政治经济学批判[1]", "### 序言": "## 序言"},
        "002.htm": {"## 第一篇 资本一般。第一章 商品": "### 第一篇 资本一般\n\n#### 第一章 商品", "### A．关于商品分析的历史": "##### A．关于商品分析的历史"},
        "003.htm": {"## 第二章 货币或简单流通。1．价值尺度": "#### 第二章 货币或简单流通", "### 1．价值尺度": "##### 1．价值尺度", "**B．关于货币计量单位的学说**": "##### B．关于货币计量单位的学说"},
        "004.htm": {"## 第二章。2．流通手段": "##### 2．流通手段"},
        "005.htm": {"## 第二章。3.货币": "##### 3．货币"},
        "006.htm": {"## 第二章。4．贵金属": "##### 4．贵金属"},
        "007.htm": {"## 第二章。C．关于流通手段和货币的学说": "##### C．关于流通手段和货币的学说"},
    }
    for old, new in replacements[page].items():
        assert body.splitlines().count(old) == 1, (url, old)
        body = re.sub(r"^" + re.escape(old) + r"$", lambda _: new, body, flags=re.M)
    if page in {"004.htm", "005.htm"}:
        titles = ["商品的形态变化", "货币的流通", "铸币。价值符号"] if page == "004.htm" else ["货币贮藏", "支付手段", "世界货币"]
        for title in titles:
            pattern = r"^(?:\*\*)?([^\n]{0,12}" + re.escape(title) + r")(?:\*\*)?$"
            matches = re.findall(pattern, body, re.M)
            assert len(matches) == 1, (url, title, matches)
            body = re.sub(pattern, lambda m: "###### " + m[1], body, flags=re.M)
    return body


def organize(book, data):
    sources = {s["url"]: s for s in data["sources"]}
    urls = [f"https://www.marxists.org/chinese/marx-engels/{book['volume']}/{p:03}.htm" for p in book["pages"]]
    output = ["---", f"title: {book['title']}", "author: 卡尔·马克思", f"edition: {book['edition']}", "language: zh", "---", "", f"# {book['title']}", "",
              "> 整理稿，尚未进入应用知识库。按同一卷的网页连续整理；没有改写正文或默改疑字。网页章节与书页范围可追溯，但尚未逐字与纸本校对。出版社及印次待补同版版权页证据。",
              "> 随文注保留原文和显式署名；未署名者不自动判为马克思原注。卷末编者注释及出版说明置于文后，不能直接当作作者立场。", ""]
    all_notes, all_editorial, all_pub, checks = [], [], [], []
    for url, pages in zip(urls, book["page_ranges"]):
        page = Page(sources[url])
        body, editorial, check = page.convert()
        check["book_pages_from_directory"] = pages
        output += [f"<!-- 原页：{url}；目录所列书页：{pages}；原文件：{sources[url]['path']} -->", body, ""]
        all_notes += page.notes
        if editorial:
            all_editorial.append((url, editorial))
        if page.pub:
            all_pub.append((url, "\n\n".join(page.pub)))
        checks.append(check)
    output += ["## 随文注释（保留原署名）", ""]
    for n in all_notes:
        lines = n["text"].splitlines()
        output.append(f"[^{n['id']}]: **{n['label']}** — {lines[0]}")
        output += [("    " + line) if line else "" for line in lines[1:]]
        output.append("")
    for title, groups in [("编者注释（原卷注释，不作为作者正文）", all_editorial), ("原页出版说明", all_pub)]:
        if groups:
            output += [f"## {title}", ""]
            for url, text in groups:
                output += [f"### 来源：{url}", "", text, ""]
    output += ["## 来源与整理范围", "", "以下页码是原网站目录给出的书页范围或起始页，不能据此伪造逐段页码。", ""]
    output += [f"- [{s['page_title']}]({s['source']})：{s['book_pages_from_directory']}。" for s in [dict(c, page_title=sources[c['source']].get('page_title', c['source'])) for c in checks]]
    target = ROOT / "works" / f"{book['slug']}.md"
    target.parent.mkdir(exist_ok=True)
    text, proof = apply_book_proofreading(book, "\n".join(output).strip() + "\n")
    target.write_text(text, encoding="utf-8")
    record = {"title": book["title"], "author": "卡尔·马克思", "edition": book["edition"],
              "language": "zh", "selected_sources": urls, "path": target.relative_to(ROOT).as_posix(),
              "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
              "status": "organized_pending_review", "checks": checks,
              "limits": ["未逐字与同版原页校对；印次及版权页尚未补齐。", "随文注只按明确署名分类，未署名注释仍需核对。", "书页范围只来自目录，不等于逐段页码。"]}
    if proof:
        record.update(edition=proof["edition"], publisher="人民出版社", proofreading=proof,
                      status="electronic_text_checked_pending_final_review",
                      limits=["具体印次未标；电子重排PDF不能证明纸本逐字无误。", "保留未解决的异文和标点疑点，详见校对记录。", "尚未正式入库，逐段页码未补。"])
        for check in record["checks"]:
            if check["source"].endswith("/13/006.htm"):
                check["issues"] = ["‘辨士’及银价表数值已核，保留；网页注释外层缺右括号已显式补齐，见校对记录。"]
    previous = next((w for w in data.get("works", []) if w["title"] == book["title"]), None)
    if previous and previous.get("sha256") == record["sha256"] and previous.get("review"):
        record["review"] = previous["review"]
        record["status"] = previous["status"]
    if book["volume"] == "13":
        record["overlaps_existing"] = [{"source": urls[0], "path": "corpus-package/works/05-preface-critique-political-economy.md",
            "handling": "旧版为2009文集单篇序言。本稿统一用第13卷，不拼接不同译本；未来导入整本时须只保留一份序言，当前不改旧包。"}]
    return record


def apply_book_proofreading(book, text):
    volume = book["volume"]
    report_path = ROOT / "checks" / f"edition-{volume}" / "result.json"
    if not report_path.exists():
        return text, None
    report = json.loads(report_path.read_text(encoding="utf-8"))
    changes = []
    if volume == "04":
        edition = report["edition_evidence"]["recommended_display"]
        year = "1958"
        for c in report["reliable_corrections"]:
            if c["scope"].endswith("标签"):
                start = text.index("[^04-013-n14]:")
                end = text.index("[^04-013-n15]:", start)
                note = text[start:end]
                assert note.count(c["old"]) == 1
                text = text[:start] + note.replace(c["old"], c["new"]) + text[end:]
            else:
                assert text.count(c["old"]) == c["expected_occurrences"], c["old"]
                text = text.replace(c["old"], c["new"])
            changes.append({"old": c["old"], "new": c["new"], "count": c["expected_occurrences"],
                            "pages": c["book_page"], "reason": c["reason"]})
    else:
        edition = report["edition_evidence"]["recommended_edition"]
        year = "1962"
        c = report["corrections"][0]
        paragraph = c["old"]
        assert text.count(paragraph) == 1 and paragraph.endswith("]。")
        # The final full stop belongs to the body sentence preceding the note.
        text = text.replace(paragraph, "", 1)
        text = text.replace("价值[^13-005-n15]", "价值[^13-005-n15]。", 1)
        start = text.index("[^13-005-n15]:")
        end = text.index("[^13-005-n16]:", start)
        text = text[:end].rstrip() + "\n\n    " + paragraph[:-2] + "］\n\n" + text[end:]
        c2 = report["corrections"][1]
        assert text.count(c2["old"]) == 1
        text = text.replace(c2["old"], c2["new"], 1)
        changes = [{"kind": c["kind"], "reason": c["reason"], "pages": [c["book_page"]]},
                   {"kind": c2["kind"], "reason": c2["reason"], "pages": [c2["book_page"]]}]
        text = text.replace("3月（原页单位：辨士）", "3月（辨士）")
    text = text.replace("edition: " + book["edition"], "edition: " + edition + "\npublisher: 人民出版社\npublication_year: " + year, 1)
    text = text.replace("> 整理稿，尚未进入应用知识库。按同一卷的网页连续整理；没有改写正文或默改疑字。网页章节与书页范围可追溯，但尚未逐字与纸本校对。出版社及印次待补同版版权页证据。",
        "> 整理稿，尚未进入应用知识库。以同卷网页为正文基础，经过同卷电子文本交叉校对；仅采用下文列明的修正，不整篇覆盖另一电子本。版本信息据馆藏书目与卷内说明补齐，具体印次未标。此处不是纸本逐字校对认证。", 1)
    text += "\n## 本次校对说明\n\n"
    text += "编译者：中共中央马克思恩格斯列宁斯大林著作编译局。对照PDF为S22PDF电子重排版，自身也存在错字；未采用其全部差异。原始网页和PDF均保留，以下改动仅作用于整理稿。\n\n"
    if volume == "04":
        text += "出版信息依据：[日本国立国会图书馆第4卷书目](https://ndlsearch.ndl.go.jp/en/books/R100000002-I022599832)及同卷译后记；不把参考过的何思敬译本署名当成当前编译者。\n\n"
        for c in changes:
            text += f"- {c['old']} → {c['new']}（{c['count']}处，书页{'、'.join(str(p) for p in c['pages'])}）：{c['reason']}\n"
    else:
        text += "出版信息依据：[陕西师范大学文学院馆藏目录](https://lit.snnu.edu.cn/info/1041/1358.htm)第13卷记录，以及同卷编译说明。\n\n"
        text += "- 将西尼耳、施托尔希引文段移回原所属随文注，恢复书123页显示的注释范围；补全网页注释包装的右括号。\n- 银价表数值及‘辨士’保留，按书147页核对；补全表末网页注释包装的右括号，不把补号冒称纸本原字。\n"
    text += f"\n完整证据、检查范围和未解疑点见 [校对记录](../checks/edition-{volume}/result.json)。具体印次、剩余异文及部分源文标点尚未有独立纸本证据，不作无依据替换。\n"
    proof = {"edition": edition, "report": report_path.relative_to(ROOT).as_posix(),
             "report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest(), "applied_changes": changes,
             "scope": "全文电子交叉比较与关键差异视觉核对；不是纸本逐字认证。"}
    return text, proof


def main():
    data = load()
    existing = list(data.get("works", []))
    def put_work(record):
        identity = (record.get("selected_sources") or [record.get("path")])[0]
        for index, old in enumerate(existing):
            old_identity = (old.get("selected_sources") or [old.get("path")])[0]
            if identity == old_identity:
                existing[index] = record
                return
        existing.append(record)
    for relative, sha in data["baseline"].items():
        if not relative.startswith("works/"):
            continue
        path = ROOT.parent / "corpus-package" / relative
        text = path.read_text(encoding="utf-8")
        title = re.search(r"^title: (.+)$", text, re.M)[1]
        edition = re.search(r"^edition: (.+)$", text, re.M)[1]
        record = {"title": title, "edition": edition, "path": "../corpus-package/" + relative,
                  "sha256": sha, "status": "existing_recheck_pending",
                  "note": "旧包作为现用基线；按当前流程重查来源和转换，结论见legacy_recheck，不自动认定通过，不重复导入。"}
        previous = next((w for w in existing if w.get("path") == record["path"]), None)
        if previous and previous.get("sha256") == sha and previous.get("legacy_recheck"):
            record["legacy_recheck"] = previous["legacy_recheck"]
            record["status"] = previous["status"]
        put_work(record)
    for title, group, author_note in [
        ("资本论第一卷", "马恩全集 第44卷", "正文及马克思序跋；编者和恩格斯序跋单列，不自动归为马克思正文。"),
        ("资本论第二卷", "《文集》2009年第6卷：资本论第2卷", "马克思著，恩格斯编辑出版；编辑说明保留归属。"),
        ("资本论第三卷", "《文集》2009年第7卷：资本论第3卷", "马克思著，恩格斯编辑；第4章为恩格斯增补，且源页存在错字和公式问题。"),
        ("神圣家族", "神圣家族", "马克思与恩格斯合著；单章按原署名，不把恩格斯执笔部分算作马克思独作。"),
        ("德意志意识形态", "德意志意识形态", "合作手稿按该卷编排；末章可能赫斯起草、魏德迈抄写、马克思与恩格斯校订。"),
    ]:
        parts = [s["url"] for s in data["sources"] if s.get("group") == group and s["kind"] == "work_part"]
        assert parts, title
        if not any(w["title"] == title and w.get("path") for w in existing):
            put_work({"title": title, "selected_sources": parts, "status": "pages_collected_pending_organization", "authorship_note": author_note})
    for book in BOOKS:
        w = organize(book, data)
        put_work(w)
        print(json.dumps({"title": w["title"], "path": w["path"], "pages": len(w["checks"]), "notes": sum(c["inline_notes"] for c in w["checks"])}, ensure_ascii=False))
    data["works"] = existing
    data["work_catalog_note"] = "works记录按作品整理的主选文本；sources是原文件、entries是待核目录页。尚未逐篇归并的文章不计为已经确认的独立作品。原件不修改，整理稿暂不入库。"
    merge_mega(data)
    register_proof_sources(data)
    # These checks concern files and conversion coverage, not textual truth.
    for relative, sha in data["baseline"].items():
        assert hashlib.sha256((ROOT.parent / "corpus-package" / relative).read_bytes()).hexdigest() == sha
    for source in data["sources"]:
        if source.get("path"):
            assert hashlib.sha256((ROOT / source["path"]).read_bytes()).hexdigest() == source["sha256"], source["path"]
    data["verification"]["organized_work_checks"] = {"baseline_files_unchanged": len(data["baseline"]),
        "normalized_works": sum(w.get("path", "").startswith("works/") for w in data["works"]),
        "source_pages": sum(len(w.get("checks", [])) for w in data["works"]), "formal_corpus_additions": 0,
        "note": "遍历覆盖检查、目录映射及表格抽查；不等于逐字校对。独立审查另记在对应works条目。"}
    save(data)
    write_progress(data)


def register_proof_sources(data):
    known = {s["url"] for s in data["sources"]}
    for volume in ["04", "13"]:
        folder = ROOT / "checks" / f"edition-{volume}"
        report = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        for item in report.get("references", report.get("source_downloads", [])):
            if item.get("error") or item["url"] in known:
                continue
            if "path" in item:
                path = ROOT.parent / item["path"]
            else:
                path = folder / item["file"]
            assert path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
            data["sources"].append({"url": item["url"], "path": path.relative_to(ROOT).as_posix(),
                "sha256": item["sha256"], "bytes": path.stat().st_size, "kind": "verification_reference",
                "status": "downloaded_reference", "review_details": f"checks/edition-{volume}/result.json"})
            known.add(item["url"])


def merge_mega(data):
    result = json.loads((ROOT / "mega" / "result.json").read_text(encoding="utf-8"))
    by_url = {s["url"]: s for s in data["sources"]}
    core = {s.get("raw_source", s.get("raw_tei"))["url"]: s for s in result["sources"]}
    for raw in result["supporting_downloads"]:
        if raw["url"] in by_url:
            if raw["url"] in core:
                by_url[raw["url"]]["status"] = core[raw["url"]]["status"]
            continue
        record = {k: raw[k] for k in ["url", "final_url", "bytes", "sha256", "retrieved_at"]}
        record["path"] = "mega/" + raw["path"]
        record["kind"] = "source_volume" if raw["url"] in core else "source_reference"
        record["title"] = raw["id"]
        record["status"] = core[raw["url"]]["status"] if raw["url"] in core else "downloaded_reference"
        record["review_details"] = "mega/result.json"
        by_url[raw["url"]] = record
    data["sources"] = list(by_url.values())
    data["manuscript_sources"] = [{"title": s.get("bibliography", s.get("title")), "identifier": s["id"],
        "url": s.get("raw_source", s.get("raw_tei"))["url"], "status": s["status"],
        "review_details": "mega/result.json",
        "note": "手稿卷/笔记本尚未分篇整理，不当作一部已整理作品或整部全集。"} for s in result["sources"]]
    for candidate in data["text_source_candidates"]:
        if "II/4.2" in candidate["title"]:
            candidate["check"] = "已保存官方整卷XML；14—106页连续93页无可直接提取文字，但保留扫描图引用。逐页文字接口也为空，不能视为完整文字版或断言原稿缺页。扫描图核验及书目头部模板错置详见mega/result.json。"
        elif "II/11" in candidate["title"]:
            candidate["check"] = "已保存官方整卷XML，1—828页标存在，829为结束标；短页、公式、删改层次与编辑内容尚待逐项整理。不是1867—1882所有手稿。"
        elif "IV/27" in candidate["title"]:
            candidate["check"] = "已保存指定笔记本官方TEI及HTML，含来源摘录、马克思批注和恩格斯/编辑内容；只是一册，尚未拆分归属，不能称整个IV/27收齐。"
    for gap in data["gaps"]:
        if "第三册完整手稿" in gap["item"]:
            gap["status"] = "中文二版39仍无所选网站链接；官方MEGA II/4.2整XML已取得，但14—106页只有扫描图引用、没有直接文字，不能作为完整非OCR替代。继续优先找文字来源。"
        elif "摘录、自然科学" in gap["item"]:
            gap["status"] = "已补一册1880—1881摘录笔记本的官方TEI；摘录、自然科学/数学笔记、外文和晚期书信仍远未收齐。"


def write_progress(data):
    from collections import Counter
    from pathlib import Path
    works = data["works"]
    closeout = data.get("current_version_material_closeout_complete", False)
    gap_heading = "暂缓收录与已知限制" if closeout else "尚待完成和已知限制"
    organized = [w for w in works if w.get("path", "").startswith("works/")]
    reviewed = [w for w in organized if w.get("status", "").startswith("source_and_conversion_reviewed")]
    letters = [w for w in organized if not w["path"].startswith("works/article-") and (w.get("kind") == "letter" or w["path"].startswith("works/letter-"))]
    articles = [w for w in organized if w["path"].startswith("works/article-") or w.get("kind") == "article"]
    other = [w for w in organized if w not in letters and w not in articles]
    sources = [s for s in data["sources"] if s.get("path")]
    def report_of(work):
        for name in ("independent_review", "review", "verification_report"):
            value = work.get(name)
            if isinstance(value, dict):
                for key in ("path", "report", "file"):
                    if value.get(key): return value[key]
        value = work.get("report")
        return value if isinstance(value, str) else ""
    lines = ["# 马克思材料收集与整理进度", "",
        "本页保存此前由 `catalog.json` 生成的历史收集进度。当前活动原著以Skill的 `references/works/` 为唯一维护源；本页数量不代表当前活动范围或全集完成率。", "",
        "catalog.json中的use_for_retrieval和active_retrieval_selection仅为历史选择及交付记录；当前活动原著以Skill的references/works/为准。", "",
        "## 已完成的整理", "",
        f"清单登记 {len(organized)} 份新增或重整的 Markdown，其中 {len(reviewed)} 份标记为来源与转换已复核；另有原有九份材料的复查修订候选。一个文件可能包含一组文章或多个稿本，文件数不是作品总数，也不表示全集完成率。", "",
        f"另有 {len(data.get('associated_documents', []))} 份关联文献和 {len(data.get('authorship_pending_works', []))} 份已转换但作者归属待定的候选，分别登记，不计入已确认主稿。新版正式归属但依靠历史推定的文章会保留推定说明，不冒称亲笔署名。", "",
        ("**本轮整理已收尾。** 用户已确认以经典马克思主义的理论论述、历史应用和研究材料为重点；缺源、损坏及归属待定项暂缓，不作为本版材料收尾的阻塞，也不冒称这些内容已收齐。" if closeout else "**材料阶段尚未全部完成。** 缺可靠原件、作者待核与图片尚未文字化是不同问题，具体见本页“尚待完成和已知限制”。"), "",
        f"已保存 {len(sources)} 条原始来源记录，包含目录、正文、卷册、图像和核验参照，并非 {len(sources)} 部作品。", "",
        "| 分组 | 整理文件数 | 查阅位置 |", "| --- | ---: | --- |",
        f"| 文章、讲话、组织文书及补遗 | {len(articles)} | catalog.json 的 works，逐篇保留来源与归属说明 |",
        f"| 书信 | {len(letters)} | 同一封完整信只选一个版本，独立草稿及附笔说明见清单 |",
        f"| 其他著作、长手稿及笔记 | {len(other)} | 见下表 |", "",
        "## 著作和长手稿", "", "| 材料 | 整理范围与检查 |", "| --- | --- |"]
    for w in other:
        check = report_of(w)
        details = w.get("scope_note") or w.get("source_check", {}).get("scope") or w.get("edition", "具体版次、范围与限制见清单")
        if isinstance(details, str): details = details.replace("|", "／").replace("\n", " ")
        else: details = "具体版次、范围与限制见清单"
        link = f"；[复核记录]({check})" if check and (ROOT / check).is_file() else ""
        lines.append(f"| [{w['title']}]({w['path']}) | {details}{link} |")
    lines += ["", "《资本论》第三卷包含52章、恩格斯1894序言和1895增补；编者文字与马克思正文分别标明。1861—1863经济学手稿、第二册后续稿、第三册主要稿与出版定稿为不同稿本，不当作重复译本删除。", "",
        "公式、表格、书影和地图中只能作为图片保存的内容已明确记录，不能把保留原图说成图中文字已全部可检索。", "",
        "## 原有九份材料", "",
        "原有材料同样执行先核原件、再核转换的流程。下列修订稿尚未替换应用发布包。", "",
        "| 材料 | 复查与候选 |", "| --- | --- |"]
    for w in works:
        rv = w.get("legacy_recheck")
        if not rv: continue
        links = []
        for key,label in (("report","检查记录"),("candidate","修订稿")):
            if rv.get(key): links.append(f"[{label}]({rv[key]})")
        lines.append(f"| {w['title']} | {' · '.join(links)} |")
    lines += ["", "旧包扫描原件的版权、卷次和内容已核对；未能追溯最初下载网址的原件如实标记未知，不补造来源地址。", "",
        f"## {gap_heading}", "",
        ("以下项目已按用户确认的范围调整暂缓，不继续反复追索。缺原件、来源损坏、作者待核与图片尚未文字化分别记录；仍保留已知限制，后续使用时不能把相关缺失或损坏内容作为可靠依据。" if closeout else "先对照本版全部范围核清遗漏、重复和不可获取项，再进入下一阶段。以下包括待处理任务和已记录的来源限制，不能把两者都称作缺失正文。"), "",
        "当前汇总见 [本轮检查结果](checks/scope-coverage/current-summary.json)。早期批次报告保存当时的范围与检查对象，其中的旧待办数量不能当成当前缺口。", ""]
    for gap in data.get("gaps", []):
        lines.append(f"- **{gap['item']}**：{gap.get('status', '')}")
    lines += ["", "同篇不同译本只保留一份主选；完整稿替换旧缺页稿。不同草稿、独立发表文本、私人附函及组织公开声明按实际内容核定，不按同名或同日机械删除。", "",
        "## 文件职责", "",
        "- `catalog.json`：来源与处理记录，保存历史选择、来源、重复关系、检查状态和限制；旧use_for_retrieval标记不再决定活动材料。",
        "- `works/marx/`、`works/engels/`、`works/marx-engels/`：活动原著按作者保存一份；其余未启用整理稿仍保留记录。阅读层次见Skill的唯一阅读指引，不按主题复制正文。",
        "- `sources/`、`mega/`、`checks/` 内的原件：保存未经修改的下载字节，检查结果与原件分开。",
        "- `checks/`：来源核实、转换比对、独立复核及有依据的修正记录。",
        "- 应用使用 `corpus-package/`，外部Skill由同一选材包导出；只分发已选正文与必要附件，不自动发布全部原始收集文件，也不包含用户数据。", ""]
    (ROOT / "README.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
