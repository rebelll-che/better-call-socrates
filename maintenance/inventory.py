"""Build a provisional per-page queue from saved directories, without guessing authors."""
import re
from collections import Counter

from collect import load, save

PATTERN = re.compile(r"/chinese/marx-engels(?:-2)?/\d+(?:-\d)?/index.htm$")
OWN = re.compile(r"^(?:卡[·・.。]?\s*)?马克思")
JOINT = re.compile(r"^(?:弗[·・.。]?\s*)?恩格斯(?:和|与|、)(?:卡[·・.。]?\s*)?马克思")
ENGELS = re.compile(r"^(?:弗[·・.。]?\s*)?恩格斯")


def classify(title):
    label = re.sub(r"^\d+[.．、]?\s*", "", title.split("…")[0].strip())
    if "生平事业年表" in label:
        return "editorial_reference", "编者编写的年表，不是人物本人著作。"
    if "致" in label and not (OWN.match(label) or JOINT.match(label)):
        if "马克思" in label.split("致", 1)[0]:
            return "needs_review", "发信者姓名仍需核实，不能因姓马克思就判作本人。"
        return "not_selected", "目录未标为马克思发信；代笔、见证材料等例外需另核。"
    if OWN.match(label) or JOINT.match(label):
        return "candidate", "目录明示马克思本人或共同署名；仍需核正文、版本及重复。"
    if ENGELS.match(label):
        return "not_selected", "目录标为恩格斯独作；共著书中的章节另按全书保留并注明作者。"
    return "needs_review", "章节、附录或归属未在题名明确，不自动猜作者。"


def main():
    data = load()
    entries = {}
    for source in data["sources"]:
        if source["kind"] != "directory" or not PATTERN.search(source["url"]):
            continue
        base = source["url"].rsplit("/",1)[0]+"/"
        for link in source.get("links", []):
            url = link["url"]
            if not url.startswith(base) or url==source["url"]:
                continue
            title = link["title"].split("…")[0].strip()
            if url in entries:
                if title not in entries[url]["directory_titles"]:
                    entries[url]["directory_titles"].append(title)
                continue
            action, reason = classify(title)
            entries[url] = {"url":url,"directory":source["url"],"directory_titles":[title],"selection":action,"reason":reason}
    # These ranges are taken from the already-read directory, not inferred URL discovery.
    ranges = [("/marx-engels/02/",1,10,"神圣家族", "共著全书，章节按目录分别署名。"),
              ("/marx-engels/03/",2,25,"德意志意识形态", "共著手稿按该版本编排；不含其后恩格斯独作。"),
              ("/marx-engels/04/",11,14,"哲学的贫困", "同一作品题页、序言及两章。"),
              ("/marx-engels/13/",1,7,"政治经济学批判", "完整作品，已有序言在最终整理时仅保留一次。")]
    for entry in entries.values():
        for marker,start,end,work,note in ranges:
            if marker in entry["url"]:
                match = re.search(r"/(\d+)\.htm$",entry["url"])
                if match and start<=int(match[1])<=end:
                    entry.update(selection="candidate",work=work,reason=note)
        if "/marx-engels-2/30/" in entry["url"] and not any(x in entry["directory_titles"][0] for x in ["说明","凡例","索引","注释","目录"]) and not entry["url"].endswith("/000b.htm"):
            entry.update(selection="candidate",work="1857—1858年经济学手稿（前半及相关文本）",reason="二版30卷正文；后半仍须31卷补齐，不能计为整部齐全。")
        if entry["url"].endswith("/marx-engels-2/30/000b.htm"):
            entry.update(selection="editorial_reference",reason="编者前言，不是马克思正文。")
        if entry["url"].endswith("/marx-engels/03/025.htm"):
            entry["reason"]="注154说明该章可能由赫斯起草、魏德迈抄写、马克思和恩格斯校订；按参与校订收集，不能称马克思亲笔。"
    data["entries"] = list(entries.values())
    data["inventory_note"] = "此表计目录中的页面，不是作品数。candidate只是待核对收集项；not_selected仅排除当前自动采集，不排除核实代笔或合作后调整。无链接目录项及MEGA未上网文献仍需补。"
    save(data)
    print(dict(Counter(r["selection"] for r in data["entries"])))


if __name__ == "__main__":
    main()
