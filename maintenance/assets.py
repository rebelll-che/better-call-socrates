"""Preserve source formula images and render a few original PDF pages for checking."""
import json
from urllib.parse import urljoin
import httpx
import pymupdf
from collect import ROOT, get, load, save

data = load()
urls = sorted({urljoin(r["url"],src) for r in data["sources"] for src in r.get("images",[])})
with httpx.Client(timeout=60, follow_redirects=True) as client:
    for url in urls:
        r = get(url,data,client,kind="source_asset",title=url.rsplit("/",1)[-1],note="原网页公式图片，保留原字节；不属于独立作品。")
        print(json.dumps({"url":url,"path":r.get("path"),"status":r["status"]}),flush=True)
for r in data["sources"]:
    if r["kind"]!="source_volume" or not r.get("checks"):
        continue
    doc=pymupdf.open(ROOT/r["path"])
    numbers=[2, len(doc)-1]
    if r["url"].endswith("me2-45.pdf"):
        numbers += [39,340]
    r["rendered_samples"] = []
    for i in numbers:
        target=ROOT/"checks"/f'{r["url"].rsplit("/",1)[-1]}-p{i+1}.png'
        doc[i].get_pixmap(matrix=pymupdf.Matrix(1.2,1.2)).save(target)
        r["rendered_samples"].append(target.relative_to(ROOT).as_posix())
    doc.close()
save(data)
