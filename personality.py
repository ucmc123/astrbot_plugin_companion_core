# -*- coding: utf-8 -*-
"""她的脾气：怼/挖苦/撒娇的火候，按关系分级。"""


def _lvl(v, name):
    try:
        x = float(v)
    except Exception:
        x = 0
    return max(0.0, min(3.0, x))


def guide(cfg, tier):
    """给材料的一段"怎么说"（按对方是谁定火候）。"""
    p = (cfg or {}).get("personality") or {}
    if not p.get("enabled", True):
        return ""
    core = (tier or "stranger") == "core"
    banter = _lvl(p.get("banter_core" if core else "banter_member"), "banter")
    spoiled = _lvl(p.get("spoiled_core" if core else "spoiled_member"), "spoiled")
    _prof = (cfg or {}).get("persona") or {}
    traits = [str(x) for x in (_prof.get("traits") or p.get("traits") or [])][:4]
    out = []
    if traits:
        out.append("我的脾气：" + "、".join(traits))
    if banter >= 2:
        out.append("可以怼他、挖两句苦，但不刻薄、不伤人")
    elif banter >= 1:
        out.append("可以小小地顶一句嘴")
    else:
        out.append("再亲近也先客气着，别怼")
    if spoiled >= 2:
        out.append("熟了会撒娇、会黏，会要他注意我")
    elif spoiled >= 1:
        out.append("偶尔软一点")
    else:
        out.append("不撒娇")
    lines = [str(x) for x in (_prof.get("sample_lines") or p.get("sample_lines") or [])][:3]
    if lines:
        out.append("像是这种口气：" + "／".join(lines))
    return "【我说话的脾气】" + "；".join(out) + "。\n"


def group_alias(cfg, gid):
    """她在本群叫什么（不泄露别的群）。"""
    g = (cfg or {}).get("group") or {}
    for row in (g.get("aliases") or []):
        p = [x.strip() for x in str(row).split("|")]
        if len(p) >= 2 and p[0] == str(gid):
            return "【我在这个群叫】" + p[1] + "\n"
    return ""
