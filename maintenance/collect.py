"""Local collection helper; full texts stay outside the application corpus and Git."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1] / "collection"
CATALOG = ROOT / "catalog.json"


def load():
    if CATALOG.exists():
        return json.loads(CATALOG.read_text(encoding="utf-8"))
    return {"scope": "马克思本人、合著或可核实参与的文献；可靠中文优先，外文补缺；一作品一主选文本，保留独立手稿。", "sources": [], "gaps": [], "baseline": {}}


def save(data):
    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    pending = CATALOG.with_suffix(".tmp")
    pending.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for attempt in range(5):
        try:
            pending.replace(CATALOG)
            break
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.3 * (attempt+1))


def get(url, data, client, *, kind="directory", title="", group="", note=""):
    url = urldefrag(url)[0]
    found = next((r for r in data["sources"] if r["url"] == url), None)
    if found and found.get("path") and (ROOT / found["path"]).exists():
        return found
    record = found or {"url": url}
    if not found:
        data["sources"].append(record)
    record.update(kind=kind, title=title, group=group, note=note)
    try:
        response = client.get(url)
        response.raise_for_status()
        content = response.content
        if not content:
            raise ValueError("empty response")
        mime = response.headers.get("content-type", "").split(";",1)[0]
        ext = ".pdf" if content.startswith(b"%PDF-") else {"image/jpeg":".jpg", "image/png":".png", "image/gif":".gif"}.get(mime, ".html")
        if urlsplit(url).path.lower().endswith(".pdf") and ext != ".pdf":
            raise ValueError("PDF URL returned non-PDF data")
        sha = hashlib.sha256(content).hexdigest()
        target = ROOT / "sources" / f"{sha}{ext}"
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(content)
        record.update(path=target.relative_to(ROOT).as_posix(), sha256=sha,
                      bytes=len(content), retrieved_at=datetime.now(timezone.utc).isoformat(),
                      final_url=str(response.url), status="downloaded_pending_review")
        record.pop("error", None)
        if ext == ".html":
            soup = BeautifulSoup(content, "html.parser")
            record["page_title"] = soup.title.get_text(" ", strip=True) if soup.title else ""
            record["text_chars"] = len(soup.get_text(" ", strip=True))
    except Exception as error:
        record.update(status="unavailable", error=f"{type(error).__name__}: {error}")
    save(data)
    time.sleep(0.2)
    return record


def links(record):
    soup = BeautifulSoup((ROOT / record["path"]).read_bytes(), "html.parser")
    result = []
    for a in soup.find_all("a", href=True):
        url = urldefrag(urljoin(record["url"], a["href"]))[0]
        label = a.get_text(" ", strip=True)
        if label and url.startswith("https://"):
            result.append({"title": label, "url": url})
    return result


def main():
    data = load()
    if not data["baseline"]:
        base = ROOT.parent / "corpus-package"
        data["baseline"] = {p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in base.rglob("*") if p.is_file()}
    seeds = [
        ("https://mega.bbaw.de/de/mega-baende", "MEGA 总目录"),
        ("https://mega.bbaw.de/de/mega-baende/i-abteilung", "MEGA I 著作文章草稿"),
        ("https://mega.bbaw.de/de/mega-baende/ii-abteilung", "MEGA II 资本论及手稿"),
        ("https://mega.bbaw.de/de/mega-baende/iii-abteilung", "MEGA III 书信"),
        ("https://mega.bbaw.de/de/mega-baende/iv-abteilung", "MEGA IV 摘录笔记批注"),
        ("https://megadigital.bbaw.de/", "MEGA 数字版"),
        ("https://www.marxists.org/chinese/marx-engels/index.htm", "中文全集总目录"),
        ("https://www.marxists.org/chinese/pdf/me-2.htm", "中文二版 PDF 目录"),
        ("https://www.marxists.org/chinese/pdf/me-old.htm", "中文一版 PDF 目录"),
    ]
    with httpx.Client(timeout=90, follow_redirects=True, headers={"User-Agent": "MindSpark-Research/0.2 (local scholarly corpus collection)"}) as client:
        for url, title in seeds:
            r = get(url, data, client, title=title)
            print(json.dumps({"title": title, "status": r["status"], "bytes": r.get("bytes"), "error": r.get("error")}, ensure_ascii=False), flush=True)
            if r.get("path"):
                r["links"] = links(r)
                save(data)


if __name__ == "__main__":
    main()
