"""Collect verified book ranges and explicitly Marx-authored items from saved directories."""
import json
from pathlib import Path
import re
import httpx
from bs4 import BeautifulSoup
from mind_spark.corpus.conversion import convert_source
from collect import ROOT, get, load, save

data=load()
# Directory-defined book sections plus early articles, political work and outgoing letters.
extra_volumes={"04", "09", "17", "19", "27"}
skip_existing=["共产党宣言", "法兰西内战", "哥达纲领批判", "工资、价格和利润", "工资、价格与利润"]
queue=[]
for entry in data.get("entries",[]):
    if entry["selection"]!="candidate":
        continue
    volume=entry["directory"].split("/")[-2]
    if not entry.get("work") and volume not in extra_volumes:
        continue
    label=entry["directory_titles"][0]
    if any(t in label for t in skip_existing):
        entry["collection_note"]="已有相同作品或可能重叠，先核对现有九部作品，不重复下载本页。"
        continue
    queue.append(entry)
save(data)
print("queued",len(queue),flush=True)
failed=0
with httpx.Client(timeout=60,follow_redirects=True,headers={"User-Agent":"MindSpark-Research/0.2 (local scholarly corpus collection)"}) as client:
    for i,entry in enumerate(queue,1):
        existing=next((r for r in data["sources"] if r["url"]==entry["url"]),None)
        if existing and existing.get("draft") and (ROOT/existing["draft"]).exists():
            continue
        record=get(entry["url"],data,client,kind="work_part" if entry.get("work") else "work_candidate", title=entry["directory_titles"][0], group=entry.get("work",entry["directory"]),note=entry["reason"])
        if record.get("path"):
            source=ROOT/record["path"]
            draft=ROOT/"drafts"/(source.stem+".md")
            draft.write_text(convert_source(source),encoding="utf-8")
            soup=BeautifulSoup(source.read_bytes(),"html.parser")
            record["draft"]=draft.relative_to(ROOT).as_posix()
            record["images"]=[x.get("src") for x in soup.find_all("img")]
            record["status"]="downloaded_pending_text_review"
            failed=0
        else:
            failed+=1
        save(data)
        if i%25==0 or failed or i==len(queue):
            print(json.dumps({"done":i,"queued":len(queue),"latest":record["title"],"status":record["status"]},ensure_ascii=False),flush=True)
        if failed>=3:
            print("Stopped after three consecutive network failures; saved queue is resumable.",flush=True)
            break
