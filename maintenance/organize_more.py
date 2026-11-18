"""Preserve collected chapters, tables, notes and images in work-level candidates."""
from __future__ import annotations

from collections import Counter
import hashlib
import html
import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from collect import ROOT, load, save


def clean(text):
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line.strip() for line in text.splitlines())).strip()


class SourcePage:
    def __init__(self, source, sources):
        self.source, self.sources = source, sources
        raw = (ROOT / source["path"]).read_bytes()
        declared = re.search(br"charset\s*=\s*['\"]?([\w-]+)", raw[:1500], re.I)
        encoding = declared[1].decode("ascii").lower() if declared else "utf-8"
        # Some pages declare GB2312 but include extended GB characters. Automatic
        # detection incorrectly treated two entire chapters as Windows-1252.
        self.encoding = "gb18030" if encoding in {"gb2312", "gbk", "gb18030"} else encoding
        assert self.encoding in {"utf-8", "gb18030"}, (source["url"], self.encoding)
        soup = BeautifulSoup(raw.decode(self.encoding), "html.parser")
        if soup.title:
            source["page_title"] = soup.title.get_text(" ", strip=True)
        nav = soup.find("hr", attrs={"color": re.compile(r"^#808080$", re.I)})
        assert nav is not None, source["url"]
        self.root = BeautifulSoup("<main></main>", "html.parser").main
        for node in list(nav.next_siblings):
            self.root.append(node.extract())
        # A few source files have the entire article inside an unclosed <head>.
        # Selecting siblings after the actual navigation avoids relying on <body>.
        for p in list(self.root.find_all("p")):
            labels = {a.get_text(strip=True) for a in p.find_all("a")}
            if "回目录" in labels and labels <= {"上一篇", "下一篇", "回目录"}:
                prev = p.find_previous_sibling()
                if prev and prev.name == "hr" and not prev.get("color"):
                    prev.extract()
                p.extract()
        self.endnotes = []
        boundary = self.root.find("hr", attrs={"color": re.compile(r"^#C0C0C0$", re.I), "width": "60%"})
        if boundary:
            assert boundary.parent is self.root, source["url"]
            self.endnotes = [n.extract() for n in list(boundary.next_siblings)]
            boundary.extract()
        self.visited = Counter()
        self.image_urls = []
        self.tables = 0

    def text(self, node):
        self.visited[id(node)] += 1
        return re.sub(r"[\r\n\t]+", " ", str(node))

    def image(self, node):
        url = urljoin(self.source["url"], node["src"])
        original = self.sources.get(url)
        assert original and original.get("path"), (self.source["url"], url)
        self.image_urls.append(url)
        return "../" + original["path"]

    def table_html(self, node):
        if isinstance(node, Comment):
            return ""
        if isinstance(node, NavigableString):
            return html.escape(self.text(node))
        if not isinstance(node, Tag):
            return ""
        if node.name == "img":
            return f'<img src="{self.image(node)}" alt="原页公式或图示" />'
        if node.name == "br":
            return "<br>"
        content = "".join(self.table_html(c) for c in node.children)
        if node.name in {"table", "tbody", "tr", "td", "th", "sup", "sub", "b", "i", "u",
                         "p", "div", "blockquote", "center", "h1", "h2", "h3", "h4", "h5", "h6"}:
            attrs = "".join(f' {key}="{html.escape(str(node[key]))}"' for key in ["rowspan", "colspan"] if key in node.attrs)
            return f"<{node.name}{attrs}>{content}</{node.name}>"
        if node.name == "a" and node.get("href"):
            return f'<a href="{html.escape(urljoin(self.source["url"], node["href"]))}">{content}</a>'
        return content

    def render(self, node):
        if isinstance(node, Comment):
            return ""
        if isinstance(node, NavigableString):
            return self.text(node)
        if not isinstance(node, Tag):
            return ""
        if node.name == "br":
            return "\n\n"
        if node.name == "hr":
            return "\n\n---\n\n"
        if node.name == "img":
            return f"![原页公式或图示，尚待文字化]({self.image(node)})"
        if node.name == "table":
            self.tables += 1
            return "\n\n" + self.table_html(node) + "\n\n"
        content = "".join(self.render(c) for c in node.children)
        if node.name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            assert len(node.get_text()) < 300, (self.source["url"], "unclosed heading")
            return f"\n\n{'#' * int(node.name[1])} {clean(content)}\n\n"
        if node.name == "p" and any(c.startswith("title") for c in node.get("class", [])):
            level = 2 if "title0" in node.get("class", []) else 3
            return f"\n\n{'#' * level} " + re.sub(r"\s+", " ", content).strip() + "\n\n"
        if node.name in {"b", "strong", "i", "em"}:
            return f"**{content.strip()}**" if content.strip() else ""
        if node.name in {"sup", "sub"}:
            return f"<{node.name}>{content}</{node.name}>"
        if node.name == "a" and node.get("href") and content.strip():
            return f"[{content}]({urljoin(self.source['url'], node['href'])})"
        if node.name in {"p", "div", "center", "blockquote"}:
            content = clean(content)
            if node.name == "blockquote" or "a3" in node.get("class", []):
                content = "\n".join("> " + line for line in content.splitlines())
            return "\n\n" + content + "\n\n"
        return content

    def convert(self):
        body = clean(self.render(self.root))
        notes = clean("".join(self.render(n) for n in self.endnotes))
        expected = [n for root in [self.root, *self.endnotes]
                    for n in ([root] if isinstance(root, NavigableString) else root.descendants)
                    if isinstance(n, NavigableString) and not isinstance(n, Comment)]
        assert all(self.visited[id(n)] == 1 for n in expected), self.source["url"]
        assert len(self.visited) == len(expected)
        assert "\ufffd" not in body + notes
        return body, notes, {"source": self.source["url"], "source_path": self.source["path"],
                             "source_sha256": self.source["sha256"], "encoding": self.encoding,
                             "text_nodes": len(expected), "all_text_nodes_visited_once": True,
                             "tables_preserved_as_html": self.tables, "image_references": len(self.image_urls)}


def write_work(data, *, title, slug, urls, authors, edition, note, kind="book"):
    sources = {s["url"]: s for s in data["sources"]}
    target = ROOT / "works" / f"{slug}.md"
    parts = ["---", "title: " + json.dumps(title, ensure_ascii=False),
             "authors: " + json.dumps(authors, ensure_ascii=False),
             "edition: " + json.dumps(edition, ensure_ascii=False), "language: zh", "---", "",
             "# " + title, "", "> 整理候选，尚未入库。" + note,
             "> 保留源页正文、随文注及页末注释；页末注释可能含作者、编者或译者文字，不能全部当成编者注或作者主张。复杂表格保留HTML行列结构，公式图片保留原位置，未伪造逐段书页。", ""]
    checks, all_notes = [], []
    for url in urls:
        source = sources[url]
        body, notes, check = SourcePage(source, sources).convert()
        parts += [f"<!-- 原页：{url}；原文件：{source['path']} -->", body, ""]
        if notes:
            label = title if len(urls) == 1 else source.get("title", source.get("page_title", url))
            all_notes.append((url, label, notes))
        checks.append(check)
    if all_notes:
        parts += ["## 原页页末注释（保留原编号和署名）", ""]
        for url, label, text in all_notes:
            parts += [f"### {label}", f"来源：{url}", "", text, ""]
    parts += ["## 来源", ""] + [f"- {url}" for url in urls]
    text = "\n".join(parts).strip() + "\n"
    target.write_text(text, encoding="utf-8")
    return {"title": title, "authors": authors, "edition": edition, "kind": kind,
            "selected_sources": urls, "path": target.relative_to(ROOT).as_posix(),
            "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "status": "organized_pending_review", "checks": checks, "limits": [note,
            "仅结构整理；源页错字、公式文字化、逐段页码及注释归属仍须核对。"]}


def capital(data):
    records = []
    for title, slug, group, edition, note in [
        ("资本论第一卷", "capital-volume-1", "马恩全集 第44卷", "《马克思恩格斯全集》中文第二版第44卷，2001年人民出版社；MIA文字页", "本稿包含25章及已选的3篇马克思序跋；公式图片及复杂表格尚待进一步核对。"),
        ("资本论第二卷", "capital-volume-2", "《文集》2009年第6卷：资本论第2卷", "2009年《马克思恩格斯文集》第6卷；MIA文字页", "21章正文；恩格斯编辑出版。编辑序言尚未合入本稿，不能称已整理全卷所有附属文字。"),
        ("资本论第三卷", "capital-volume-3", "《文集》2009年第7卷：资本论第3卷", "2009年《马克思恩格斯文集》第7卷；MIA文字页", "52章正文；恩格斯编辑出版，第4章是恩格斯增补。编辑序跋尚未合入；第4章源页已知文字和公式疑点保留待核，不作默改。"),
    ]:
        urls = sorted(s["url"] for s in data["sources"] if s.get("group") == group and s["kind"] == "work_part")
        assert len(urls) == {"capital-volume-1": 28, "capital-volume-2": 21, "capital-volume-3": 52}[slug]
        records.append(write_work(data, title=title, slug=slug, urls=urls, authors=["卡尔·马克思"], edition=edition, note=note))
    return records


def articles_and_letters(data):
    # This batch was individually checked for attribution and overlap with the old package.
    articles = [
        (17, "中国革命和欧洲革命"), (22, "不列颠在印度的统治"),
        (25, "东印度公司，它的历史与结果"), (26, "印度问题。——爱尔兰的租佃权"),
        (28, "土耳其战争问题。——《纽约论坛报》在下院。——印度的管理"),
        (32, "战争问题。——议会动态。——印度"), (33, "不列颠在印度统治的未来结果"),
        (46, "西方列强和土耳其。——日益迫近的经济危机。——印度的铁路建设"),
    ]
    letters = [(27, "1848年3月12日左右"), (28, "1848年3月16日"), (30, "1848年4月25日以前"),
               (34, "1848年11月中"), (35, "1848年11月29日"), (38, "1849年4月23日"),
               (39, "1849年4月下半月—5月初"), (40, "1849年6月7日")]
    records = []
    for volume, items, kind in [("09", articles, "article"), ("27", letters, "letter")]:
        for number, label in items:
            title = "马克思致恩格斯（" + label + "）" if kind == "letter" else label
            url = f"https://www.marxists.org/chinese/marx-engels/{volume}/{number:03}.htm"
            note = "作者、日期、正文与已有9部的重复关系已核；尚未做同卷全文校对。"
            if url.endswith("/09/017.htm"):
                note += "原页注93还含文库读者意见，该部分仅作为网页后加说明保留，不能当作马克思或原卷编者的话。"
            if kind == "letter":
                note += "日期的‘左右’‘以前’等不确定程度按原文保留；称呼、署名和本人续笔不删。"
            record = write_work(data, title=title, slug=f"{kind}-{volume}-{number:03}", urls=[url],
                authors=["卡尔·马克思"], edition=f"《马克思恩格斯全集》中文第一版第{int(volume)}卷，MIA文字页；具体印次未标", note=note, kind=kind)
            record["selection_check"] = {"reviewer": "article_letter_dedup", "date": "2026-10-27",
                                         "result": "核过正文、作者、日期及已收作品关系；没有按长度或相同标题自动删除。"}
            records.append(record)
    return records


def main():
    data = load()
    records = capital(data) + articles_and_letters(data)
    previous = {work_identity(w): w for w in data["works"]}
    for record in records:
        key = work_identity(record)
        old = previous.get(key, {})
        if old.get("sha256") == record["sha256"] and old.get("review"):
            record.update(review=old["review"], status=old["status"])
        previous[key] = record
        print(json.dumps({"title": record["title"], "sources": len(record["selected_sources"]),
            "tables": sum(c["tables_preserved_as_html"] for c in record["checks"]),
            "images": sum(c["image_references"] for c in record["checks"])}, ensure_ascii=False))
    data["works"] = list(previous.values())
    data["overlap_relations"] = [
        {"sources": ["https://www.marxists.org/chinese/marx-engels/09/009.htm", "https://www.marxists.org/chinese/marx-engels/09/010.htm"], "relation": "共用段落但分别发表的两篇文章，保留；09/010注64说明旧版曾省略而现页补回。"},
        {"sources": ["https://www.marxists.org/chinese/marx-engels/17/014.htm", "https://www.marxists.org/chinese/marx-engels/17/015.htm"], "relation": "后一信内嵌前一声明且另有首尾，保留两个独立作品，注171/175可核。"},
        {"sources": ["https://www.marxists.org/chinese/marx-engels/17/040.htm", "https://www.marxists.org/chinese/marx-engels/17/041.htm"], "relation": "同题同日，分别为私人附函及公开答复，不能仅按题名日期去重；注283可核。"},
        {"sources": ["https://www.marxists.org/chinese/marx-engels/27/153.htm", "https://www.marxists.org/chinese/marx-engels/27/154.htm"], "relation": "同一收件人、同一约期但正文不同，保留两封。"},
        {"sources": ["https://www.marxists.org/chinese/marx-engels/19/026.htm", "https://www.marxists.org/chinese/marx-engels/19/055.htm"], "relation": "查苏利奇复信定稿与草稿分别保留，不因同题删除手稿演变。"},
    ]
    save(data)


def work_identity(work):
    # Titles and approximate dates do not uniquely identify a work.
    return (work.get("selected_sources") or [work.get("path") or work["title"]])[0]


if __name__ == "__main__":
    main()
