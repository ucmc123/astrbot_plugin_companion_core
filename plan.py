# -*- coding: utf-8 -*-
"""虚日程：宽松五段，自己推进，聊天里能改。

只写"做什么"，不写细节——少一点具体，就不假。
"""
import json
import os

from . import events as _events
import time
from datetime import datetime

DEFAULT_SLOTS = (
    ("08:30", "起来，吃点东西"),
    ("12:30", "午饭，随便弄点"),
    ("15:00", "看会儿书或者发呆"),
    ("19:00", "晚饭，收拾一下"),
    ("22:30", "准备睡了"),
)


def set_slots(rows):
    """面板里改的一天几段：["08:30 起床", "12:30 午饭"]。"""
    global DEFAULT_SLOTS
    out = []
    for r in rows or []:
        t = str(r).strip()
        if len(t) >= 6 and " " in t:
            at, what = t.split(" ", 1)
            out.append((at.strip(), what.strip()))
    if out:
        DEFAULT_SLOTS = tuple(out)
    return DEFAULT_SLOTS


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _path(data_dir):
    return os.path.join(data_dir, "plan", "%s.json" % _today())


def load(data_dir):
    try:
        return json.load(open(_path(data_dir), encoding="utf-8"))
    except Exception:
        return {}


def ensure(data_dir):
    """当天没有就生成一份；有就原样返回。"""
    plan = load(data_dir)
    if plan.get("day") == _today():
        return plan
    plan = {"day": _today(), "slots": [
        {"at": at, "what": what, "done": False} for at, what in DEFAULT_SLOTS
    ]}
    save(data_dir, plan)
    return plan


def save(data_dir, plan):
    p = _path(data_dir)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(plan, fh, ensure_ascii=False, indent=1)


def advance(data_dir):
    """把日程对齐到"现在"：最后一段已到点的算在做，之前的算落幕。
    返回刚刚开始的那一段（换段的时候才记一条事件）。"""
    plan = ensure(data_dir)
    now = datetime.now().strftime("%H:%M")
    slots = plan.get("slots", [])
    active = -1
    for i, sl in enumerate(slots):
        if str(sl.get("at") or "") <= now:
            active = i
    changed = ""
    for i, sl in enumerate(slots):
        should_done = i < active
        if sl.get("done") != should_done:
            sl["done"] = should_done
    if active >= 0:
        cur = slots[active]
        if not cur.get("started"):
            cur["started"] = True
            changed = str(cur.get("what") or "")
    save(data_dir, plan)
    if changed:
        try:
            _events.add(data_dir, "按日程做了：" + changed, "日程")
        except Exception:
            pass
    return changed


def text(data_dir):
    """给材料的一段：这会儿在干嘛 + 接下来两件。"""
    plan = ensure(data_dir)
    now = datetime.now().strftime("%H:%M")
    doing, left = "", []
    for sl in plan.get("slots", []):
        if not sl.get("done") and str(sl.get("at", "")) <= now and not doing:
            doing = str(sl.get("what") or "")
        elif not sl.get("done"):
            left.append(str(sl.get("what") or ""))
    done = [str(sl.get("what")) for sl in plan.get("slots", []) if sl.get("done")]
    out = ""
    if done:
        out += "【已经落幕】" + "；".join(done[-3:]) + "\n"
    if doing:
        out += "【这会儿我在做的】" + doing + "\n"
    if left:
        out += "【接下来】" + "；".join(left[:2]) + "\n"
    return out


def edit(data_dir, said):
    """聊天里改：说到哪一段，就把那一段换掉。返回改后的句子或空。"""
    plan = ensure(data_dir)
    t = str(said or "")
    if not t:
        return ""
    if any(k in t for k in ("晚饭", "晚上吃", "今晚吃")):
        target, new = "19:00", "晚饭：" + t[:20]
    elif any(k in t for k in ("午饭", "中午吃")):
        target, new = "12:30", "午饭：" + t[:20]
    elif any(k in t for k in ("早饭", "早上吃")):
        target, new = "08:30", "早饭：" + t[:20]
    else:
        return ""
    for sl in plan.get("slots", []):
        if sl.get("at") == target and not sl.get("done"):
            sl["what"] = new
            save(data_dir, plan)
            return new
    return ""



def status_of(data_dir):
    """每段现在的状态：已落幕 / 在做 / 还没到，并带她自己的一句话。"""
    plan = ensure(data_dir)
    now = datetime.now().strftime("%H:%M")
    out = []
    slots = plan.get("slots", [])
    # 找出最后一个"已到点且没做完"的段，只有它是"这会儿在做"
    doing_idx = -1
    for i, sl in enumerate(slots):
        if not sl.get("done") and str(sl.get("at") or "") <= now:
            doing_idx = i
    for i, sl in enumerate(slots):
        at = str(sl.get("at") or "")
        what = str(sl.get("what") or "")
        if sl.get("done") or (at <= now and i != doing_idx):
            st = "已经落幕"
        elif i == doing_idx:
            st = "这会儿在做"
        else:
            st = "还没到"
        out.append({"at": at, "what": what, "state": st, "say": str(sl.get("say") or "")})
    return out


def say_line(data_dir):
    """材料里的一句话：她在做什么（带状态）。"""
    rows = status_of(data_dir)
    doing = [r for r in rows if r["state"] == "这会儿在做"]
    if doing:
        return "【我正在做的】" + doing[0]["what"] + "\n"
    nxt = [r for r in rows if r["state"] == "还没到"]
    if nxt:
        return "【接下来要做】" + nxt[0]["what"] + "\n"
    return ""
