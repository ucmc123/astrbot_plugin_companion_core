# -*- coding: utf-8 -*-
"""行为层：状态（衰减/事件）、体感词、开口闸、认错。

给用户端的默认都很轻：
  精力每小时回一点；心情往 70 靠；被夸 +2、被指出 -3
  火：只有明确被骂才涨（玩笑/昵称不算），对主人 ×0.3，每小时 -6
  亲密：每天没说话 -1、被骂 -4；掉不出阶段（80/60/40）
"""
import json
import os
import re
import time
from datetime import datetime

FEEL_GOOD = ("心里亮堂", "松快", "暖", "踏实", "有点高兴")
FEEL_MID = ("还好", "平平的", "没什么起伏")
FEEL_LOW = ("有点闷", "提不起劲", "心口发沉")
JOKE = ("开玩笑", "逗你", "哈哈", "骗你的")
NICK = ("笨蛋", "傻瓜", "傻鱼", "小笨蛋", "傻闺女")
NAG = ("不许", "别", "你错了", "你又", "怎么又", "说错了", "记错了")


def _path(data_dir):
    return os.path.join(data_dir, "state.json")


def load(data_dir):
    try:
        return json.load(open(_path(data_dir), encoding="utf-8"))
    except Exception:
        return {"mood": 70.0, "energy": 80.0, "fire": 0.0,
                "closeness": 60.0, "ts": time.time(), "last_talk": 0}


def save(data_dir, st):
    st["ts"] = time.time()
    json.dump(st, open(_path(data_dir), "w", encoding="utf-8"), ensure_ascii=False)


def decay(data_dir, is_owner=True):
    """按时间流逝衰减：精力回、火降、心情回归、亲密按天掉。"""
    st = load(data_dir)
    now = time.time()
    hours = max(0.0, (now - float(st.get("ts") or now)) / 3600.0)
    st["energy"] = min(100.0, float(st.get("energy", 80)) + 4.0 * hours)
    st["fire"] = max(0.0, float(st.get("fire", 0)) - 6.0 * hours)
    mood = float(st.get("mood", 70))
    st["mood"] = mood + (70.0 - mood) * min(1.0, 0.08 * hours)
    days = (now - float(st.get("last_talk") or now)) / 86400.0
    if days >= 1:
        st["closeness"] = max(30.0, float(st.get("closeness", 60)) - 1.0 * int(days))
        st["last_talk"] = now
    save(data_dir, st)
    return st


def react(data_dir, said, is_owner=True, cfg=None):
    """他那句话让她状态怎么动。"""
    st = load(data_dir)
    t = str(said or "")
    joke = any(w in t for w in JOKE)
    nick = any(w in t for w in NICK)
    praise = any(w in t for w in ("好闺女", "乖", "喜欢你", "想你了", "厉害"))
    blame = (any(w in t for w in ("你错了", "说错了", "记错了", "你怎么"))
             and not joke)
    cfg = cfg or {}
    if praise:
        st["mood"] = min(100.0, float(st.get("mood", 70)) + float(cfg.get("praise_bonus", 2)))
        st["closeness"] = min(100.0, float(st.get("closeness", 60)) + 0.5)
    if blame:
        inc = 12.0 * (float(cfg.get("owner_fire_ratio", 0.3)) if is_owner else 1.0)
        if nick:
            inc *= 0.3
        st["fire"] = min(100.0, float(st.get("fire", 0)) + inc)
        st["mood"] = max(0.0, float(st.get("mood", 70)) - float(cfg.get("blame_penalty", 3)))
        st["closeness"] = max(30.0, float(st.get("closeness", 60)) - 4)
    st["last_talk"] = time.time()
    save(data_dir, st)
    return st


def feel_words(st):
    """给她的体感（不给数值）。"""
    mood = float(st.get("mood", 70))
    fire = float(st.get("fire", 0))
    close = float(st.get("closeness", 60))
    if fire >= 40:
        head = "心里有点火"
    elif mood >= 80:
        head = "心里亮堂"
    elif mood >= 60:
        head = "还好"
    else:
        head = "有点闷"
    tail = "跟他很近" if close >= 80 else ("跟他还行" if close >= 60 else "跟他有点远")
    return "【我心里的天气】%s；%s。\n" % (head, tail)


# ---------- 开口闸 ----------
def quiet_ok(now_hhmm, quiet=("23:00", "08:00")):
    """免打扰时段：在里面就不开口。"""
    try:
        a, b2 = str(quiet[0]), str(quiet[1])
    except Exception:
        return True
    t = str(now_hhmm)
    if a <= b2:
        return not (a <= t < b2)
    return not (t >= a or t < b2)


def open_ok(data_dir, text, min_gap=40 * 60, day_max=6, topic_gap=6 * 3600):
    p = os.path.join(data_dir, "open_log.jsonl")
    rows = []
    try:
        rows = [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]
    except Exception:
        rows = []
    now = time.time()
    today = datetime.now().strftime("%Y-%m-%d")
    if sum(1 for r in rows if str(r.get("day")) == today) >= day_max:
        return False
    if rows and now - float(rows[-1].get("ts") or 0) < min_gap:
        return False
    keys = set(re.findall(r"[\u4e00-\u9fa5]{2}", str(text or "")))
    for r in rows:
        if now - float(r.get("ts") or 0) > topic_gap:
            continue
        if len(keys & set(r.get("keys") or [])) >= 4:
            return False
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": now, "day": today, "text": str(text)[:40],
                             "keys": list(keys)[:20]}, ensure_ascii=False) + "\n")
    return True


# ---------- 认错 ----------
def apology_needed(said):
    t = str(said or "")
    return any(w in t for w in NAG)


def apology_text():
    return "（低头）是我说错了，我认。下次我说之前先想清楚。"



def apply_dream_mood(data_dir):
    """把昨晚梦留下的感觉并进心情（只并一次，一天最多一次）。"""
    import json as _j
    from datetime import datetime as _dt
    p = os.path.join(data_dir, "dream_mood.jsonl")
    if not os.path.exists(p):
        return None
    day = _dt.now().strftime("%Y-%m-%d")
    st = load(data_dir)
    if str(st.get("dream_day")) == day:
        return None
    try:
        rows = [_j.loads(x) for x in open(p, encoding="utf-8") if x.strip()]
    except Exception:
        return None
    if not rows:
        return None
    feel = float(rows[-1].get("feel") or 0)
    st["mood"] = max(0.0, min(100.0, float(st.get("mood", 70)) + feel * 10))
    st["dream_day"] = day
    save(data_dir, st)
    return feel



def is_asleep(data_dir, quiet=("23:00", "07:00"), low_energy=35):
    """她睡没睡：安静时段且精力低，或在安静时段里。"""
    from datetime import datetime as _dt
    st = load(data_dir)
    hhmm = _dt.now().strftime("%H:%M")
    a, b2 = quiet[0], quiet[1]
    in_quiet = (a <= hhmm < b2) if a <= b2 else (hhmm >= a or hhmm < b2)
    if in_quiet:
        return True
    return float(st.get("energy", 80)) < float(low_energy)


def wake_up(data_dir, delta=15.0):
    """被叫醒：精力回一点，心情略降（被打断）。"""
    st = load(data_dir)
    st["energy"] = min(100.0, float(st.get("energy", 80)) + float(delta))
    st["mood"] = max(0.0, float(st.get("mood", 70)) - 2)
    save(data_dir, st)
    return st
