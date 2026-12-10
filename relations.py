# -*- coding: utf-8 -*-
"""谁在说话：主人 / 成员 / 陌生人（照它的关系分层）。"""


def _people(cfg):
    r = (cfg or {}).get("relations") or {}
    core = r.get("core") or {}
    out = []
    if core.get("qq"):
        out.append({"qq": str(core.get("qq")), "name": str(core.get("name") or ""),
                    "call": str(core.get("call") or ""), "note": str(core.get("note") or ""),
                    "tier": "core"})
    for row in (r.get("members") or []):
        p = [x.strip() for x in str(row).split("|")]
        if not p or not p[0]:
            continue
        out.append({"qq": p[0], "name": (p[1] if len(p) > 1 else ""),
                    "call": (p[2] if len(p) > 2 else ""),
                    "note": (p[3] if len(p) > 3 else ""), "tier": "member"})
    return out


def who(cfg, qq):
    """返回这个人是谁（含分级）；不认识的返回陌生人。"""
    qq = str(qq or "")
    for p in _people(cfg):
        if p["qq"] == qq:
            return p
    return {"qq": qq, "name": "", "call": "", "note": "", "tier": "stranger"}


def block(cfg, qq, max_chars=160):
    """材料里"眼前这个人"那一段。"""
    p = who(cfg, qq)
    if p["tier"] == "core":
        line = "【眼前这个人】是最亲近的人"
        if p.get("call"):
            line += "，叫他" + p["call"]
        if p.get("name"):
            line += "，他叫" + p["name"]
        if p.get("note"):
            line += "；" + p["note"]
        return line + "。\n"
    if p["tier"] == "member":
        line = "【眼前这个人】是认识的人"
        if p.get("name"):
            line += "，叫" + p["name"]
        if p.get("call"):
            line += "，称呼他" + p["call"]
        if p.get("note"):
            line += "；" + p["note"]
        return line + "（不是最亲近的那个，别太黏）。\n"
    return "【眼前这个人】不认识。客气一点，别太亲近，也别问隐私。\n"
