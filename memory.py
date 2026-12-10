# -*- coding: utf-8 -*-
"""记忆模块：三级（L1 不确定 / L2 稳定 / L3 过庭）+ 确认制 + 两处注入。

给用户端的默认行为（零操作）：
  他说的话 → 疑承诺 → 问她"算不算" → 她认 → L2 → 注入（≤2 条）
  可选高级：开 court，她按字据过庭 → L3

文件（都在插件 data/ 下）：
  raw/YYYY-MM-DD.jsonl   原始对话（永不删）
  confirm.jsonl          待确认
  recall.jsonl           L2/L3（带原话）
  schedule.jsonl         有 due 的事
"""
import json
import os

from . import events as _events
import re
import time
from datetime import datetime

HER_PROMISE = ("以后我会", "我不再", "我记着要", "我答应你")
PROMISE = ("以后", "将来", "到时候", "我会", "答应你", "一定", "等你", "陪你", "带你")
DUE = ("今天", "明天", "今晚", "待会", "一会儿", "中午", "晚上", "早上")


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def _load(d, name):
    p = os.path.join(d, name)
    if not os.path.exists(p):
        return []
    out = []
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def _save(d, name, rows):
    with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def _same(a, b):
    ga = set(re.findall(r"[\u4e00-\u9fa5]{2}", str(a or "")))
    gb = set(re.findall(r"[\u4e00-\u9fa5]{2}", str(b or "")))
    return bool(ga and gb and len(ga & gb) >= 3)


class Memory:
    def __init__(self, data_dir, cfg=None):
        self.d = data_dir
        self.cfg = cfg or {}

    # ---------- 入口 ----------
    def intake(self, said, who="他"):
        """他一句话：有 due 进日程；疑承诺进待确认。"""
        t = str(said or "").strip()
        if len(t) < 6 or "？" in t or "?" in t:
            return None
        is_short = any(k in t for k in DUE) and not any(k in t for k in ("以后", "将来", "到时候"))
        if is_short:
            rows = _load(self.d, "schedule.jsonl")
            rows.append({"ts": time.time(), "day": _today(), "what": t[:60],
                         "who": "他", "due_hint": next(k for k in DUE if k in t)})
            _save(self.d, "schedule.jsonl", rows)
            return "schedule"
        if who == "我" and any(k in t for k in HER_PROMISE):
            self.remember(t[:60], evidence=t[:60], level="L1", say="她承诺")
            return "her_promise"
        if not any(k in t for k in PROMISE):
            return None
        # 2026-12-10：默认直接记下来（不问“算不算”），想用确认制才走 ask
        if str((self.cfg or {}).get("confirm_mode", "auto")) != "ask":
            self.remember(t[:60], evidence=t[:60], level="L1", say="他承诺")
            return "auto_remember"
        rows = _load(self.d, "confirm.jsonl")
        rows.append({"ts": time.time(), "day": _today(), "what": t[:60],
                     "who": "他", "state": "pending"})
        _save(self.d, "confirm.jsonl", rows)
        return "confirm"

    def pending(self, hours=None):
        hours = int((self.cfg or {}).get("confirm_hours", 12)) if hours is None else hours
        for r in _load(self.d, "confirm.jsonl"):
            if r.get("state") == "pending" and time.time() - float(r.get("ts") or 0) < hours * 3600:
                return r
        return None

    def confirm_block(self):
        if str((self.cfg or {}).get("confirm_mode", "auto")) != "ask":
            return ""
        c = self.pending()
        if not c:
            return ""
        return ("【要问他的一件事】他刚说：「" + str(c.get("what"))[:50] + "」\n"
                "你要先问他一句：这算你答应我的吗？（只问这一句，别自己下结论，也别说\"算\"）\n")

    def answer(self, text):
        """她回"算/不算"。"""
        t = str(text or "").strip()
        if not t.startswith(("算", "不算")):
            return None
        c = self.pending()
        if not c:
            return None
        rows = _load(self.d, "confirm.jsonl")
        yes = t.startswith("算") and not t.startswith("不算")
        for r in rows:
            if r.get("ts") == c.get("ts") and r.get("what") == c.get("what"):
                r["state"] = "confirmed" if yes else "rejected"
                r["answer"] = t[:60]
        _save(self.d, "confirm.jsonl", rows)
        if not yes:
            return "no"
        self.remember(str(c.get("what"))[:60], evidence=str(c.get("what"))[:60])
        return "yes"

    # ---------- 入册（同一件事只一条） ----------
    def remember(self, what, evidence="", level="L2", say=""):
        rows = _load(self.d, "recall.jsonl")
        for r in rows:
            if _same(r.get("what"), what):
                qs = list(r.get("quotes") or [])
                if what and what not in qs:
                    qs.append(what)
                r["quotes"] = qs[-5:]
                r["w"] = min(10.0, float(r.get("w") or 2.0) + 0.2)
                r["last"] = time.time()
                if evidence:
                    r["evidence"] = evidence
                _save(self.d, "recall.jsonl", rows)
                return r
        rec = {"what": what, "evidence": evidence, "level": level, "say": say,
               "day": _today(), "ts": time.time(), "ts_in": time.time(),
               "w": 2.5 if level == "L3" else 2.0, "hits": 0, "last": 0}
        rows.append(rec)
        _save(self.d, "recall.jsonl", rows)
        try:
            _events.add(self.d, "记住了一件事：" + str(what)[:24], "记忆")
        except Exception:
            pass
        return rec

    # ---------- 注入 ----------
    def block(self, limit=None):
        limit = int((self.cfg or {}).get("inject_max", 2)) if limit is None else limit
        """L3 优先、L2 补位；一句话一条，不列编号。"""
        rows = [r for r in _load(self.d, "recall.jsonl")
                if float(r.get("w") or 0) >= 0.8 and r.get("level") in ("L2", "L3")]
        if not rows:
            return ""
        rows.sort(key=lambda r: (r.get("level") != "L3", -float(r.get("w") or 0)))
        out = []
        for r in rows[:limit]:
            who = "【他说的】" if str(r.get("owner") or r.get("who") or "他") == "他" else "【我说的】"
            out.append("【我记着的一件事】" + who + str(r.get("what"))[:46] + "。")
        return "\n".join(out) + "\n"

    # ---------- 想起（发呆/主动） ----------
    def fake_count(self):
        """今天被删空/被判编的次数（照鱼：≥3 就不许想起）。"""
        return len([r for r in _load(self.d, "fake.jsonl")
                    if str(r.get("day")) == _today()])

    def mark_fake(self, text=""):
        rows = _load(self.d, "fake.jsonl")
        rows.append({"ts": time.time(), "day": _today(), "text": str(text)[:40]})
        _save(self.d, "fake.jsonl", rows[-50:])

    def pick(self, week_max=2, daily_gain_hours=24):
        """按权重随机抽一条；同一条 24h 内不重复加权，一周最多抽 2 次。"""
        self._pick_limits = {"week": week_max, "day_gain_h": daily_gain_hours}
        if self.fake_count() >= 3:
            return ""   # 今天糊弄/编太多次，不许"想起"
        rows = [r for r in _load(self.d, "recall.jsonl")
                if float(r.get("w") or 0) >= 0.8 and int(r.get("week_hits") or 0) < 2]
        if not rows:
            return ""
        total = sum(float(r.get("w") or 1) for r in rows)
        x = (time.time() * 1000) % total
        acc = 0.0
        for r in rows:
            acc += float(r.get("w") or 1)
            if x <= acc:
                r["hits"] = int(r.get("hits") or 0) + 1
                _now = time.time()
                _wk = [t0 for t0 in (r.get("pick_ts") or []) if _now - float(t0) < 7 * 86400]
                if len(_wk) < 2:
                    _wk.append(_now)
                    r["pick_ts"] = _wk
                    # 24 小时内不重复加权
                    if _now - float(r.get("gain_ts") or 0) > 24 * 3600:
                        r["w"] = min(10.0, float(r.get("w") or 1) + 0.2)
                        r["gain_ts"] = _now
                r["last"] = _now
                r["week_hits"] = int(r.get("week_hits") or 0) + 1
                _save(self.d, "recall.jsonl", rows)
                try:
                    import json as _j
                    _j.dump({"ts": _now, "what": r.get("what")},
                            open(os.path.join(self.d, "remember_last.json"), "w",
                                 encoding="utf-8"), ensure_ascii=False)
                except Exception:
                    pass
                return str(r.get("what"))[:50]
        return ""

    def decay(self, half_life_days=None):
        half_life_days = int((self.cfg or {}).get("half_life_days", 180)) if half_life_days is None else half_life_days
        """想不起来会变淡。"""
        rows = _load(self.d, "recall.jsonl")
        now = time.time()
        for r in rows:
            days = (now - float(r.get("last") or r.get("ts_in") or now)) / 86400.0
            base = float(r.get("w") or 1)
            r["w"] = max(0.2, base * (0.5 ** (days / half_life_days)))
        _save(self.d, "recall.jsonl", rows)


def _np_extract(self, rows, day=None):
    day = day or _today()
    n = 0
    for text in rows:
        t = str(text or "").strip()
        if len(t) < 6 or not any(k in t for k in PROMISE):
            continue
        rec = {"what": t[:60], "quote": t[:80], "state": "uncertain",
               "day": day, "ts": time.time(), "w": 1.0, "hits": 0}
        with open(os.path.join(self.d, "facts.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        n += 1
    return n


def _np_promote(self):
    p = os.path.join(self.d, "facts.jsonl")
    if not os.path.exists(p):
        return 0
    rows = [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]
    changed = 0
    for a in rows:
        if a.get("state") != "uncertain":
            continue
        ga = set(re.findall(r"[\u4e00-\u9fa5]{2}", str(a.get("what"))))
        days = {str(a.get("day"))}
        for b in rows:
            if b is a:
                continue
            if len(ga & set(re.findall(r"[\u4e00-\u9fa5]{2}", str(b.get("what"))))) >= 3 \
                    and str(b.get("day")) != str(a.get("day")):
                days.add(str(b.get("day")))
        if len(days) >= 2:
            a["state"] = "stable"
            changed += 1
    with open(p, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return changed


def _np_due(self):
    p = os.path.join(self.d, "schedule.jsonl")
    if not os.path.exists(p):
        return ""
    now = time.time()
    out = []
    for r in [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]:
        if r.get("done"):
            continue
        ts = float(r.get("ts") or 0)
        if now - ts > 4 * 3600:
            out.append(str(r.get("what"))[:40])
    return ("【到点该说的事】" + "；".join(out[:2])) if out else ""


Memory._np_extract = _np_extract
Memory._np_promote = _np_promote
Memory._np_due = _np_due



RMB_KEYS = ("记着", "记住了", "记下了", "我记着", "记着呢")


def is_remember_saying(text):
    return any(k in str(text or "") for k in RMB_KEYS)


def remember_from_reply(self, her_text, his_last=""):
    """她说"记着了" → 真记一条（她的话 + 他上一句当证据）。"""
    if not is_remember_saying(her_text):
        return None
    what = str(her_text)[:60]
    return self.remember(what, evidence=str(his_last or "")[:80], level="L2", say="她记着")


Memory.remember_from_reply = remember_from_reply
