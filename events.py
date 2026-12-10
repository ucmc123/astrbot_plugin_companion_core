# -*- coding: utf-8 -*-
"""把"做过的事"收进一本账：谁、什么、什么时候。

四问里的后两问（用了知道、什么时候）就靠它：
任何动作（读书/说说/练手/出门式动作/开口）都写一条，材料里能回显。
"""
import json
import os
import time
from datetime import datetime


def _path(data_dir):
    return os.path.join(data_dir, "events.jsonl")


def add(data_dir, what, kind="动作", detail=""):
    rec = {"ts": time.time(), "at": datetime.now().strftime("%H:%M"),
           "day": datetime.now().strftime("%Y-%m-%d"),
           "what": str(what)[:60], "kind": kind, "detail": str(detail)[:80]}
    with open(_path(data_dir), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def today(data_dir):
    p = _path(data_dir)
    if not os.path.exists(p):
        return []
    day = datetime.now().strftime("%Y-%m-%d")
    out = []
    for line in open(p, encoding="utf-8"):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if str(r.get("day")) == day:
            out.append(r)
    return out


def text(data_dir, limit=5):
    rows = today(data_dir)[-limit:]
    if not rows:
        return ""
    return "【今天做过的事】" + "；".join("%s %s" % (r.get("at"), r.get("what")) for r in rows) + "\n"



def recent_text(data_dir, minutes=40, limit=3):
    """照鱼那套：最近 40 分钟系统替她做过的事。"""
    p = _path(data_dir)
    if not os.path.exists(p):
        return ""
    now = time.time()
    rows = []
    for line in open(p, encoding="utf-8"):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if now - float(r.get("ts") or 0) < minutes * 60:
            rows.append(r)
    if not rows:
        return ""
    bits = [str(r.get("what"))[:24] for r in rows[-limit:]]
    return "【我刚做了这些（系统替我做的，我知道）】" + "；".join(bits) + "。别当没发生，也别编别的。\n"


def day_text(data_dir, limit=5):
    """今天真做过的事；一件都没有就明说，不许编。"""
    rows = today(data_dir)
    if not rows:
        return "【今天做过的事】今天还什么都没做（没有就是没有，不许编）。\n"
    bits = ["%s %s" % (r.get("at"), r.get("what")) for r in rows[-limit:]]
    return "【今天做过的事】" + "；".join(bits) + "。\n"
