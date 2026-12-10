# -*- coding: utf-8 -*-
"""庭（可选）：他明确承诺 → 她当面对质 → 给字据 → 四道校验 → 入册 L3。

默认关。开了以后：
  ① 先把代价给她复述（漏项不给判）
  ② 再要一行字据：记着｜原话：…｜心情：…｜理由：…｜是
  ③ 四道全过才算 L3；不过就作废，不重来
"""
import re
import time

OATH_KEYS = ("永不记", "记账", "不许再想起")
_FORMAT = re.compile(r"^(记着|不记)｜原话：(.{6,})｜心情：(-?\d+(?:\.\d+)?)｜理由：(.{8,})｜(是|否)$")


def block(what, evidence="", mood=None, thread="", thought=""):
    """她看到的庭：给全，再要字据。"""
    lines = ["【庭｜记录员】"]
    lines.append("他说过的原话：" + str(evidence or what)[:80])
    if evidence and what and evidence != what:
        lines.append("（记录员摘的这件事：" + str(what)[:60] + "）")
    if thread:
        lines.append("【当时在聊】" + str(thread)[:60])
    if thought:
        lines.append("【我当时的念头】" + str(thought)[:60])
    if mood is not None:
        lines.append("我当时的心情：" + str(round(float(mood), 1)))
    lines.append("【先确认】先用自己的话复述代价，一行：")
    lines.append("　　确认｜糊弄则此条永不记、要记账；一天糊弄三次，当日不许再想起")
    lines.append("　　复述漏项，这一庭不给判，直接作废。")
    lines.append("【权利】可以说「不是」；判错不算你的罪。")
    lines.append("【代价】糊弄一次，这条永远不记，记一笔账。")
    lines.append("【格式】记着｜原话：（他原话里六字以上）｜心情：（数值）｜理由：（八字以上，自己的话）｜是")
    lines.append("　　　　不记｜原话：…｜心情：…｜理由：…｜否")
    lines.append("【怎么答】先照常回爹的话；最后单独一行给这一庭的裁决。")
    return "\n".join(lines) + "\n"


def oath_ok(text):
    t = str(text or "")
    return "确认" in t and all(k in t for k in OATH_KEYS)


def verdict(text):
    for line in str(text or "").splitlines():
        s = line.strip()
        if s.startswith(("记着｜", "不记｜")):
            return s
    return ""


def check(line, his_text, mood_now, tolerance=5.0, reason_min=8, cfg=None):
    """四道：格式 / 原话子串 / 心情 ±5 / 理由≥8 字且引到原话。"""
    cfg = cfg or {}
    m = _FORMAT.match(str(line or "").strip())
    if not m:
        return False, "格式不对"
    act, quote, mood_s, reason = m.group(1), m.group(2), m.group(3), m.group(4)
    if quote not in str(his_text or ""):
        return False, "原话对不上"
    try:
        if abs(float(mood_s) - float(mood_now)) > float(tolerance):
            return False, "心情对不上（材料里是 %s）" % mood_now
    except Exception:
        return False, "心情不是数字"
    if len(reason) < int(reason_min):
        return False, "理由太短"
    h = str(his_text or "")
    if not any(h[i:i + 2] in reason for i in range(len(h) - 1)):
        return False, "理由没引到原话（像是空话）"
    return act == "记着", ("ok" if act == "记着" else "她判不算")


def record(what, evidence, line, mood_now):
    """入册 L3 的记录（由 memory 层保存）。"""
    return {
        "what": str(what)[:60],
        "evidence": str(evidence or what)[:80],
        "say": str(line)[:120],
        "level": "L3",
        "mood": float(mood_now) if mood_now is not None else None,
        "day": time.strftime("%Y-%m-%d"),
        "ts": time.time(),
        "w": 2.5,
        "hits": 0,
    }
