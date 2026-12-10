# -*- coding: utf-8 -*-
"""念头：发呆生成 + 消极过滤（照鱼那套：猜他的、自贬的、反刍的都清掉）。

鱼里是 _thought_clean / _thought_hedge / _thought_kill 三件；这里原样搬逻辑。
"""
import json
import os

from . import events as _events
import re
import time
from datetime import datetime

GUESS = ("他可能", "他是不是", "他大概", "他会不会", "他应该也", "他肯定也",
         "我说不准他", "不知道他怎么想", "猜不出他")
SELF_BAD = ("我是不是坏", "我是不是错", "我是不是真坏", "是不是真坏",
            "万一是我不好", "是不是我不好", "我怎么这么", "我真没用",
            "我是不是挺", "怕他嫌", "我怎么还在这儿", "我是不是有毛病")
RUM = ("他嫌我", "他讨厌我", "他不要我", "他是不是不想理我")


def _path(data_dir):
    return os.path.join(data_dir, "thoughts.jsonl")


def clean(text):
    t = str(text or "").strip()
    for w in SELF_BAD + RUM:
        if w in t:
            return ""
    return t


def hedge(text):
    """把"他肯定…"改成"我猜他…"，不替对方定性。"""
    t = str(text or "")
    for w in ("他就是", "他肯定", "他一定", "他根本"):
        t = t.replace(w, "我猜他")
    return t


def kill(text):
    t = str(text or "")
    return any(w in t for w in GUESS) and not t.startswith("我猜")


def add(data_dir, text, seed="", words=None):
    t = clean(hedge(text))
    for _w in (words or []):
        if _w and str(_w) in t:
            return ""
    if len(t) < 20 or kill(t):
        return ""
    rec = {"ts": time.time(), "day": datetime.now().strftime("%Y-%m-%d"),
           "text": t[:200], "seed": str(seed)[:60]}
    with open(_path(data_dir), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    try:
        _events.add(data_dir, "想了会儿事", "念头", t[:30])
    except Exception:
        pass
    return t


def latest(data_dir, max_age_min=240):
    p = _path(data_dir)
    if not os.path.exists(p):
        return ""
    try:
        rows = [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]
    except Exception:
        return ""
    if not rows:
        return ""
    last = rows[-1]
    if time.time() - float(last.get("ts") or 0) > max_age_min * 60:
        return ""
    return str(last.get("text") or "")


def age_label(data_dir):
    p = _path(data_dir)
    try:
        rows = [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]
        ts = float(rows[-1].get("ts") or 0)
    except Exception:
        return ""
    mins = (time.time() - ts) / 60.0
    if mins < 60:
        return "这是我 %d 分钟前想的" % int(mins)
    if mins < 24 * 60:
        return "这是我 %d 小时前想的" % int(mins / 60)
    return "这是我 %d 天前想的" % int(mins / 1440)



def clean_with_words(text, words=None):
    """按面板给的过滤词再清一遍（默认那份在 cfg.thoughts.block_words）。"""
    t = clean(text)
    if not t:
        return ""
    for w in (words or []):
        if w and str(w) in t:
            return ""
    return t
