"""Download selected source volumes or directory snapshots, never install them."""
import argparse
import json
import re
from pathlib import Path

import fitz
import httpx
from bs4 import BeautifulSoup
from mind_spark.corpus.conversion import convert_source

from collect import ROOT, get, links, load, save


def audit_pdf(record):
    source = ROOT / record["path"]
    doc = fitz.open(source)
    stem = source.stem
    drafts = ROOT / "drafts"
    drafts.mkdir(exist_ok=True)
    draft = drafts / f"{stem}.md"
    counts = []
    samples = []
    sample_pages = set(range(min(18, len(doc)))) | set(range(max(0, len(doc)-8), len(doc)))
    sample_pages |= {len(doc)//4, len(doc)//2, len(doc)*3//4}
    with draft.open("w", encoding="utf-8", newline="\n") as out:
        out.write(f'# {record["title"]}\n\n> 原始 PDF 文字提取稿，未清理页眉、目录、编者内容，也未导入应用。PDF 页码不等于书内页码。\n')
        for i, page in enumerate(doc):
            text = page.get_text(sort=True)
            counts.append(len(text.strip()))
            out.write(f"\n\n<!-- PDF page {i+1} -->\n\n{text}")
            if i in sample_pages:
                samples.append({"pdf_page": i+1, "text": text})
    audit_dir = ROOT / "checks"
    audit_dir.mkdir(exist_ok=True)
    sample_path = audit_dir / f"{stem}.json"
    sample_path.write_text(json.dumps(samples, ensure_ascii=False, indent=2), encoding="utf-8")
    record["checks"] = {"pdf_opens": True, "pdf_pages": len(doc),
        "text_chars": sum(counts), "pages_under_30_chars": [i+1 for i,c in enumerate(counts) if c<30],
        "sample_pages": sorted(i+1 for i in sample_pages),
        "sample_file": sample_path.relative_to(ROOT).as_posix(),
        "note": "结构和文字层检查，不等于逐页校对或全书完整性认证。"}
    record["draft"] = draft.relative_to(ROOT).as_posix()
    record["status"] = "downloaded_structure_checked"
    doc.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["directories", "volumes", "capital"])
    args = parser.parse_args()
    data = load()
    if args.mode == "capital":
        targets = [{"title": "《全集》第二版第44卷：资本论第一卷", "url": "https://www.marxists.org/chinese/marx-engels-2/44/index.htm"}]
        targets += [{"title": f"《文集》2009年第{v}卷：资本论第{v-4}卷", "url": f"https://www.marxists.org/chinese/marx-engels2/{v:02d}/index.htm"} for v in (6,7)]
    elif args.mode == "directories":
        root = next(r for r in data["sources"] if r["title"] == "中文全集总目录")
        targets = [r for r in root["links"] if re.search(r"/marx-engels(?:-2)?/\d+(?:-\d)?/index.htm$", r["url"])]
    else:
        root = next(r for r in data["sources"] if r["title"] == "中文二版 PDF 目录")
        selected = {"01", "30", "31", "32", "33", "34", "35", "36", "37", "38", "40a", "44", "45", "46"}
        targets = [r for r in root["links"] if r["url"].rsplit("/", 1)[-1].removeprefix("me2-").removesuffix(".pdf") in selected]
        targets.sort(key=lambda r: (not bool(re.search(r"me2-4[456]\.pdf$", r["url"])), r["url"]))
    with httpx.Client(timeout=120, follow_redirects=True, headers={"User-Agent": "MindSpark-Research/0.2 (local scholarly corpus collection)"}) as client:
        for item in targets:
            record = get(item["url"], data, client, kind="source_volume" if args.mode=="volumes" else "directory", title=item["title"], group="中文全集第二版" if args.mode=="volumes" else "中文目录", note="原始来源卷册，尚未按作品筛选，编者内容和恩格斯独作不得当作马克思正文。")
            if record.get("path"):
                if args.mode != "volumes":
                    record["links"] = links(record)
                elif "checks" not in record:
                    try:
                        audit_pdf(record)
                    except Exception as error:
                        record["status"] = "review_failed"
                        record["error"] = f"{type(error).__name__}: {error}"
                save(data)
            print(json.dumps({"title": record["title"], "status": record["status"], "bytes": record.get("bytes"), "pages":record.get("checks",{}).get("pdf_pages"), "error": record.get("error")}, ensure_ascii=False), flush=True)
            if args.mode == "capital" and record.get("path"):
                base = record["url"].rsplit("/",1)[0]+"/"
                seen = set()
                for child in record["links"]:
                    if not child["url"].startswith(base) or child["url"]==record["url"] or child["url"] in seen:
                        continue
                    seen.add(child["url"])
                    body = bool(re.match(r"第[一二三四五六七八九十百]+章",child["title"]))
                    own_preface = child["title"].startswith("卡") and "马克思" in child["title"]
                    kind = "work_part" if body or own_preface else "editorial_reference"
                    r = get(child["url"], data, client, kind=kind, title=child["title"], group=record["title"], note="正文版本以所属卷册为准，不跨版本拼接；恩格斯序言和编者说明另作来源说明，不归作马克思正文。")
                    if r.get("path"):
                        draft = ROOT / "drafts" / (Path(r["path"]).stem+".md")
                        draft.parent.mkdir(exist_ok=True)
                        draft.write_text(convert_source(ROOT/r["path"]), encoding="utf-8")
                        soup = BeautifulSoup((ROOT/r["path"]).read_bytes(), "html.parser")
                        r["draft"] = draft.relative_to(ROOT).as_posix()
                        r["images"] = [i.get("src") for i in soup.find_all("img")]
                        r["status"] = "downloaded_pending_text_review"
                        save(data)
                    print(json.dumps({"part":r["title"],"status":r["status"],"chars":r.get("text_chars")},ensure_ascii=False),flush=True)


if __name__ == "__main__":
    main()
