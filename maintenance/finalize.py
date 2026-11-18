"""Record collection checks and make a readable local index; does not admit corpus."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup, NavigableString
from mind_spark.corpus.conversion import _html_parts, _finish_markdown
from collect import ROOT, get, load, save

data=load()
image_urls=sorted({urljoin(r["url"],src) for r in data["sources"] for src in r.get("images",[]) if src})
with httpx.Client(timeout=60,follow_redirects=True) as client:
    for url in image_urls:
        get(url,data,client,kind="source_asset",title=url.rsplit("/",1)[-1],note="正文内图片，保留原字节和位置；不计独立作品。")
by_url={r["url"]:r for r in data["sources"]}
entries={e["url"]:e for e in data.get("entries",[])}
duplicates={
    "https://www.marxists.org/chinese/marx-engels/17/001.htm":"corpus-package/works/08-civil-war-in-france.md：第一篇普法战争宣言",
    "https://www.marxists.org/chinese/marx-engels/17/006.htm":"corpus-package/works/08-civil-war-in-france.md：第二篇普法战争宣言",
    "https://www.marxists.org/chinese/marx-engels/13/001.htm":"corpus-package/works/05-preface-critique-political-economy.md：已有序言，整书整理时归并",
}
pdf_findings={
    "me2-01.pdf":"1995年6月第2版；末页书1142。散文抽样较好，但外文和索引有明显OCR错误，未核遍各篇首尾。",
    "me2-30.pdf":"1995年6月第2版，1997年2月印；末页书748。PDF384/书365分数拆乱，PDF576/书557引文乱码。仅含1857—58手稿前半及相关文本。",
    "me2-44.pdf":"2001年6月第2版；正文PDF60—900/书47—887；末页书1127。目录及正文有错识与脚注乱码。",
    "me2-45.pdf":"2003年4月第2版；正文PDF40—599/书31—590；末页书672。PDF341/书332的100镑识作W0镑，分数损坏。",
    "me2-46.pdf":"2003年5月第2版；正文PDF40—1013/书29—1002；末页书1190。正文结束保留手稿中断说明；OCR有公式损坏、劳动识别错误。",
}
for r in data["sources"]:
    entry=entries.get(r["url"])
    if entry and entry["selection"]=="editorial_reference":
        r["kind"]="editorial_reference"
        r["attribution_note"]=entry["reason"]
        r["note"]=entry["reason"]
    if r["url"] in duplicates:
        r["selection"]="already_covered"
        r["preferred_existing"]=duplicates[r["url"]]
        r["note"]="保留来源用于核对，不作为第二份主用文本导入。"
        if entry:
            entry.update(selection="already_covered",reason=r["preferred_existing"])
    if r["kind"]=="source_volume" and r.get("path"):
        r["status"]="reference_only_ocr_needs_correction"
        r["review_note"]=pdf_findings.get(r["url"].rsplit("/",1)[-1],"尚待人工核对。")
        r["review_limit"]="核对版权页、目录与首中尾抽样；未逐页查漏或逐字校订。文件能打开与字符量不证明文字正确。"
    if r["url"].endswith("/marx-engels2/07/04.htm"):
        r["attribution_note"]="恩格斯整章增补，作为资本论成书组成保留，不算马克思亲笔。"
        r["quality_issues"]=["源HTML有m′叫日上所述、第二册州的、15 11∕13等疑似错字或数值缺失，需对照同版原件，不可默改成其他版本。"]
    if re.search(r"/marx-engels/02/00[234]\.htm$",r["url"]):
        r["attribution_note"]="神圣家族共著书的一部分；目录明确本章由恩格斯执笔。"
    if r["url"].endswith("/marx-engels/03/025.htm"):
        r["attribution_note"]="注154：大概由赫斯起草、魏德迈抄写、马克思和恩格斯校订；保留原有不确定性。"
    if r.get("images") and r.get("draft"):
        soup=BeautifulSoup((ROOT/r["path"]).read_bytes(),"html.parser")
        resolved=[]
        for img in soup.find_all("img"):
            url=urljoin(r["url"],img.get("src", ""))
            asset=by_url.get(url)
            target="../"+asset["path"] if asset and asset.get("path") else url
            img.replace_with(NavigableString(f" [原文图片，公式/图示待转写] ![原文图片]({target}) "))
            resolved.append({"url":url,"local_path":asset.get("path") if asset else None})
        (ROOT/r["draft"]).write_text(_finish_markdown(_html_parts(str(soup))),encoding="utf-8")
        r["image_sources"]=resolved
        r["quality_issues"]=list(dict.fromkeys(r.get("quality_issues",[])+["图片已在原位置保留；公式转成可检索文字、表格行列关系仍待处理，不能把当前提取稿直接用于索引。"] ))
    if r.get("draft") and r["kind"]!="source_volume":
        text=(ROOT/r["draft"]).read_text(encoding="utf-8")
        r["draft_checks"]={"chars":len(text),"replacement_characters":text.count("\ufffd"),"image_references":text.count("![原文图片]")}
    if entry:
        entry["download_status"]=r["status"]

data["gaps"]=[
    {"item":"经济学手稿中文二版31—38、40上", "status":"本次请求连接中断，未取得文件；已有30不能替代31、已有资本论定稿不能替代手稿。", "source":"https://www.marxists.org/chinese/pdf/me-2.htm"},
    {"item":"1863—65第三册完整手稿（中文二版39）", "status":"MIA二版PDF目录无链接；须继续寻找该卷或MEGA II/4.2原文，不以38冒充完整。", "source":"https://www.dswxyjy.org.cn/BIG5/n1/2023/0509/c427184-32681903.html"},
    {"item":"文集第5卷资本论第一卷网页", "status":"实际仅标题和插图占位，没有正文章目录；已改选全集二版44文字页。", "source":"https://www.marxists.org/chinese/marx-engels2/05/index.htm"},
    {"item":"摘录、自然科学与数学笔记、外文原文及晚期书信", "status":"本批未完整收集；仍按MEGA各部与数字版补齐，不拿中文全集已上网页代替全范围。", "source":"https://mega.bbaw.de/de/mega-baende"},
    {"item":"未标作者、他人记录、无链接目录项与同篇异名", "status":"保留待核对，目录页数量不是独立作品数量；仅按明确归属采集不意味着其他项被排除。", "source":"https://www.marxists.org/chinese/marx-engels/index.htm"},
]
base=ROOT.parent/"corpus-package"
current={p.relative_to(base).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in base.rglob("*") if p.is_file()}
assert current==data["baseline"], "Existing corpus changed"
for r in data["sources"]:
    if r.get("path"):
        assert hashlib.sha256((ROOT/r["path"]).read_bytes()).hexdigest()==r["sha256"],r["url"]
books=[]
for suffix,label,expected in [("/marx-engels-2/44/","资本论第一卷（全集二版44）",25),("/marx-engels2/06/","资本论第二卷（文集2009年第6卷）",21),("/marx-engels2/07/","资本论第三卷（文集2009年第7卷）",52)]:
    chapters=[r for r in data["sources"] if suffix in r["url"] and re.match(r"第[一二三四五六七八九十百]+章",r["title"]) and r.get("path")]
    assert len(chapters)==expected,(label,len(chapters))
    books.append({"work":label,"downloaded_parts":len(chapters),"expected_parts":expected,"result":"目录章节齐全；文字质量仍待校订"})
for name,expected in [("神圣家族",10),("德意志意识形态",24),("哲学的贫困",4),("政治经济学批判",7)]:
    found=[r for r in data["sources"] if r.get("group")==name and r.get("path")]
    books.append({"work":name,"downloaded_parts":len(found),"expected_parts":expected,"result":"目录页面含题页或序言，不是独立作品数；尚未全量校对"})
data["book_checks"]=books
data["verification"]={"original_corpus_unchanged":True,"original_files_checked":len(current),"all_download_hashes_verified":True,"admitted_new_works":0,"paid_model_requests":0}
save(data)
downloaded=[r for r in data["sources"] if r.get("path")]
counts=Counter(r["kind"] for r in downloaded)
entry_counts=Counter(e["selection"] for e in data["entries"])
lines=["# v0.2.0 材料收集进度", "", "这是本地收集与核对目录，不是已部署知识库。完整清单以 [catalog.json](catalog.json) 为准。", "",
       "## 当前取得的资料", "", f"保存 {len(downloaded)} 个来源文件记录（{len({r['sha256'] for r in downloaded})} 份不同内容）；其中 {counts['directory']} 个目录页、{counts['source_volume']} 册 PDF 原件。网页正文、章节、参考页和图片分开计数，不把网页数叫作品数。", "",
       "| 作品 | 已取得/目录所需页面 | 核对状态 |", "| --- | --- | --- |"]
lines += [f"| {b['work']} | {b['downloaded_parts']}/{b['expected_parts']} | {b['result']} |" for b in books]
lines += ["", f"另已保存 {counts['work_candidate']} 个文章、文件或书信候选页面，以及1857—1858手稿前半的页面。目录队列共有 {len(data['entries'])} 个去重URL，含章节、编者材料和其他作者；不是马克思作品总数。", "", "## 这批检查发现的问题", "",
          "- 五册PDF都有不同程度OCR错误。原件保留作图像参考，提取稿未批准作正文。版权页、首中尾抽查和图像样本见清单的 checks 与 review_note。",
          "- 资本论目录25/21/52章齐全；部分公式是图片。原图已保存并回填提取稿原位置，公式文字化与表格关系尚未处理。",
          "- 第三卷第4章是恩格斯增补，源网页还存在疑似错字和公式数字缺失，已明确标注。",
          "- 年表和编者前言单列参考；神圣家族的恩格斯执笔章节、德意志意识形态中的可能代拟及校订关系单列说明。",
          "- 两篇普法战争宣言、政治经济学批判序言与已有知识源重叠，已关联到现有文件，不作为第二套正文导入。",
          "- 原网页保留原始字节与哈希，提取稿另存。未做逐字全量校对，未把目录覆盖当作全文质量通过。", "", "## 尚未收齐", ""]
lines += [f"- **{g['item']}**：{g['status']} [来源]({g['source']})" for g in data["gaps"]]
lines += ["", "## 文件怎么查看", "", "- `catalog.json`：来源地址、原始文件、章节关系、选择理由、抽查结论、重复关联和缺口。",
          "- `sources/`：原始文件；哈希文件名用于去重，书名和章节在清单里。",
          "- `drafts/`：尚未完成校订的Markdown提取稿，不能直接建库。",
          "- `checks/`：PDF抽查页文字与图像。",
          "- 本目录全部由Git忽略，不随应用打包；应用代码、用户数据和原有24个语料文件未改。没有调用付费模型。", ""]
(ROOT/"README.md").write_text("\n".join(lines),encoding="utf-8")
print(json.dumps({"downloaded_records":len(downloaded),"counts":dict(counts),"entry_counts":dict(entry_counts),"books":books,"verification":data["verification"]},ensure_ascii=False),flush=True)
