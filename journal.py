# -*- coding: utf-8 -*-
"""日记 / 梦 / 自我。

规矩（2026-12-10 他说的）：
· 日记是她的记忆：第一人称写，并且拆成一件事一条，进记忆池（L1），能被她"提起"
· 自我是会长的：不是静态人设表，是把"被指出过的、自己想通的"记上一两句，会过期
· 梦不是事实：只留感觉，不许当"真的发生过"讲
"""
import json
import os
import time
from datetime import datetime


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _path(data_dir, kind):
    return os.path.join(data_dir, kind, _today() + ".md")


def _write(data_dir, kind, text):
    p = _path(data_dir, kind)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(str(text).strip() + "\n")
    return p


def diary(data_dir, rows, model_text=""):
    """第一人称写一篇，并把其中 1~3 句"一件事"写进 facts（L1）。"""
    said = [str(r.get("text") or "") for r in rows if r.get("role") == "user"][-8:]
    mine = [str(r.get("text") or "") for r in rows if r.get("role") != "user"][-8:]
    if model_text.strip():
        body = "【对爹说】" + model_text.strip()
    else:
        first = said[0][:30] if said else ""
        last = mine[-1][:30] if mine else ""
        body = ("【对爹说】今天他说了「%s」，我回他「%s」。就这样过了一天。"
                % (first, last))
    _write(data_dir, "diary", body)
    # 拆成一件事一条，进记忆池（L1，未确认）
    facts = os.path.join(data_dir, "facts.jsonl")
    n = 0
    for s in said[-3:]:
        if len(s) < 6:
            continue
        rec = {"what": "今天他说：" + s[:50], "quote": s[:80], "kind": "日记",
               "state": "uncertain", "day": _today(), "ts": time.time(),
               "w": 1.0, "hits": 0}
        with open(facts, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        n += 1
    return body, n


def dream(data_dir, text=""):
    """梦：只留感觉，标明不是真的。"""
    body = text.strip() or "梦见窗外面一直有光，走不到头，醒来只记得心口有点闷。"
    _write(data_dir, "dream", body + "\n（这是梦，不是真的发生过。）")
    # 梦影响心情：写一条 mood 痕迹，供状态层读
    try:
        with open(os.path.join(data_dir, "dream_mood.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.time(), "feel": -0.2, "why": "做了个闷梦"},
                                ensure_ascii=False) + "\n")
    except Exception:
        pass
    return body


def self_update(data_dir, line):
    """自我：把"想通的/被指出过的"记一句，最多留 5 句，旧的会过期。"""
    p = os.path.join(data_dir, "self.md")
    old = []
    try:
        old = [x.strip() for x in open(p, encoding="utf-8").read().splitlines() if x.strip()]
    except Exception:
        old = []
    line = str(line).strip()[:60]
    if not line or line in old:
        return ""
    old = (old + ["- " + line])[-5:]
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("\n".join(old) + "\n")
    return line


def self_text(data_dir):
    try:
        return open(os.path.join(data_dir, "self.md"), encoding="utf-8").read().strip()
    except Exception:
        return ""


def self_note(data_dir, text):
    p = os.path.join(data_dir, "self_reminder.json")
    rec = {"text": str(text)[:80], "ts": time.time()}
    json.dump(rec, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    return rec


def self_reminder(data_dir, hours=12):
    p = os.path.join(data_dir, "self_reminder.json")
    try:
        rec = json.load(open(p, encoding="utf-8"))
    except Exception:
        return ""
    if time.time() - float(rec.get("ts") or 0) > hours * 3600:
        return ""
    return str(rec.get("text") or "")



def derive(raw):
    """解析模型给的 JSON：{"recall": "...", "feel": "闷|亮|平", "intent": "..."}"""
    t = str(raw or "").strip()
    if not t:
        return {}
    if "```" in t:
        t = t.split("```")[1] if len(t.split("```")) > 1 else t
        t = t.replace("json", "", 1).strip()
    try:
        d = json.loads(t)
    except Exception:
        start, end = t.find("{"), t.rfind("}")
        if start < 0 or end < 0:
            return {}
        try:
            d = json.loads(t[start:end + 1])
        except Exception:
            return {}
    out = {}
    for k in ("recall", "feel", "intent"):
        v = str(d.get(k) or "").strip()
        if v:
            out[k] = v[:40]
    return out



HEAVY_WORDS = ("死", "哭醒", "追", "掉下去", "找不回", "一个人", "黑", "疼")
_SHARED = "dream_shared.json"


def dream_save(data_dir, text, day=None):
    """存一段梦（带日期），供之后 1~2 天当由头。"""
    import json as _j
    day = day or _today()
    p = os.path.join(data_dir, "last_dream.json")
    try:
        _j.dump({"day": day, "text": str(text)[:400]},
                open(p, "w", encoding="utf-8"), ensure_ascii=False)
    except Exception:
        pass
    return day


def _is_heavy(text):
    t = str(text or "")
    return sum(1 for w in HEAVY_WORDS if w in t) >= 2


def dream_line(data_dir, max_days=2):
    """材料里的梦：带日期标签；太沉或太旧不给；说过一次不再给。"""
    import json as _j
    import time as _t
    from datetime import datetime as _dt
    p = os.path.join(data_dir, "last_dream.json")
    try:
        d = _j.load(open(p, encoding="utf-8"))
    except Exception:
        return ""
    day = str(d.get("day") or "")
    text = str(d.get("text") or "").strip()
    if not day or not text or _is_heavy(text):
        return ""
    try:
        delta = (_dt.now().date() - _dt.strptime(day, "%Y-%m-%d").date()).days
    except Exception:
        return ""
    if delta > max_days:
        return ""
    try:
        sh = _j.load(open(os.path.join(data_dir, _SHARED), encoding="utf-8"))
    except Exception:
        sh = {}
    if str(sh.get("day")) == day and sh.get("said"):
        return ""
    label = "昨晚" if delta == 1 else ("前天夜里" if delta == 2 else "今天凌晨")
    return "【%s的梦（不是真的发生过，只是梦）】%s\n" % (label, text[:120])


def dream_mark_shared(data_dir):
    import json as _j
    p = os.path.join(data_dir, "last_dream.json")
    try:
        d = _j.load(open(p, encoding="utf-8"))
        day = str(d.get("day") or "")
    except Exception:
        return
    try:
        _j.dump({"day": day, "said": True},
                open(os.path.join(data_dir, _SHARED), "w", encoding="utf-8"), ensure_ascii=False)
    except Exception:
        pass



def day_rollup(data_dir, rows, day=None):
    """把今天的对话压成两行，写进 history/YYYY-MM-DD.md（跨天连续性用）。"""
    import os as _os
    day = day or _today()
    if not rows:
        return ""
    his = [str(r.get("text") or "") for r in rows if r.get("role") == "user" and str(r.get("text") or "").strip()]
    her = [str(r.get("text") or "") for r in rows if r.get("role") != "user" and str(r.get("text") or "").strip()]
    if not his and not her:
        return ""
    bits = []
    if his:
        bits.append("他说：" + "／".join(x[:18] for x in his[:2]) + ("…" if len(his) > 2 else ""))
    if her:
        bits.append("我说：" + "／".join(x[:18] for x in her[:2]) + ("…" if len(her) > 2 else ""))
    line = "；".join(bits)
    d = _os.path.join(data_dir, "history")
    _os.makedirs(d, exist_ok=True)
    with open(_os.path.join(d, day + ".md"), "w", encoding="utf-8") as fh:
        fh.write(line + "\n")
    return line


def last_rollup(data_dir, days=3):
    """最近一次聊过的那天（不是今天），返回"上次聊到：…"。"""
    import os as _os
    from datetime import datetime as _dt, timedelta as _td
    d = _os.path.join(data_dir, "history")
    if not _os.path.isdir(d):
        return ""
    today = _today()
    for i in range(1, days + 2):
        day = (_dt.now() - _td(days=i)).strftime("%Y-%m-%d")
        p2 = _os.path.join(d, day + ".md")
        if _os.path.exists(p2):
            txt = open(p2, encoding="utf-8").read().strip()
            if txt:
                label = "昨天" if i == 1 else ("%d 天前" % i)
                return "【%s聊到】%s\n" % (label, txt[:80])
    return ""
