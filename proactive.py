# -*- coding: utf-8 -*-
"""主动的由头：饭点、未完话头、日程到点。只产出"可以说什么"，发送由外层决定。"""
import json
import os
import time
from datetime import datetime

MEALS = (("07:30", "08:30", "早饭", "吃了吗"),
         ("12:00", "13:30", "午饭", "中午吃点什么"),
         ("18:30", "20:00", "晚饭", "今晚吃什么"))


def _state_path(data_dir):
    return os.path.join(data_dir, "proactive_state.json")


def _state(data_dir):
    try:
        return json.load(open(_state_path(data_dir), encoding="utf-8"))
    except Exception:
        return {"day": datetime.now().strftime("%Y-%m-%d"), "meals": [], "open_loop": {}}


def _save(data_dir, st):
    os.makedirs(data_dir, exist_ok=True)
    json.dump(st, open(_state_path(data_dir), "w", encoding="utf-8"), ensure_ascii=False)


def meal_cue(data_dir, now=None, cfg=None):
    """到饭点（窗口内、今天没说过）→ 一句轻的由头。"""
    cfg = cfg or {}
    if not cfg.get("meal", True):
        return ""
    now = now or datetime.now()
    hhmm = now.strftime("%H:%M")
    today = now.strftime("%Y-%m-%d")
    st = _state(data_dir)
    if st.get("day") != today:
        st = {"day": today, "meals": [], "open_loop": st.get("open_loop") or {}}
    for start, end, name, ask in MEALS:
        if start <= hhmm <= end and name not in (st.get("meals") or []):
            st.setdefault("meals", []).append(name)
            _save(data_dir, st)
            return "（想起来）该吃%s了。%s？" % (name, ask)
    _save(data_dir, st)
    return ""


def open_loop_add(data_dir, text):
    """她说了一句等你接的话，记成"未完话头"。"""
    st = _state(data_dir)
    st.setdefault("open_loop", {})["text"] = str(text)[:60]
    st["open_loop"]["ts"] = time.time()
    _save(data_dir, st)


def open_loop_clear(data_dir):
    st = _state(data_dir)
    st.setdefault("open_loop", {})
    st["open_loop"]["text"] = ""
    _save(data_dir, st)


def open_loop_cue(data_dir, hours=6, cfg=None):
    """他半天没接她的话 → 只轻提一次。"""
    cfg = cfg or {}
    if not cfg.get("open_loop", True):
        return ""
    st = _state(data_dir)
    loop = st.get("open_loop") or {}
    text = str(loop.get("text") or "")
    ts = float(loop.get("ts") or 0)
    if not text or time.time() - ts < hours * 3600:
        return ""
    if loop.get("said"):
        return ""
    loop["said"] = True
    _save(data_dir, st)
    return "（想起来）刚才那句「%s」你还没接呢。" % text[:20]



def idle_cue(data_dir, days=3, cfg=None):
    """好几天没聊：轻轻提一句，一天只提一次。"""
    from datetime import datetime as _dt, timedelta as _td
    cfg = cfg or {}
    if not cfg.get("idle_enabled", True):
        return ""
    st = _state(data_dir)
    today = _dt.now().strftime("%Y-%m-%d")
    if str(st.get("idle_day")) == today:
        return ""
    # 找最近一次有 history 的日子
    hd = os.path.join(data_dir, "history")
    if not os.path.isdir(hd):
        return ""
    names = sorted(f[:-3] for f in os.listdir(hd) if f.endswith(".md"))
    if not names:
        return ""
    last = names[-1]
    try:
        gap = (_dt.now().date() - _dt.strptime(last, "%Y-%m-%d").date()).days
    except Exception:
        return ""
    if gap < int(days):
        return ""
    st["idle_day"] = today
    _save(data_dir, st)
    return "（想起来）他有%d天没来了。" % gap
