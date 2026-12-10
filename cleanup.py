# -*- coding: utf-8 -*-
"""发送前清理：去掉内部控制标签、合并重复段落。"""
import re

TAGS = ("<system_reminder>", "</system_reminder>", "<companion_v2_context>",
        "</companion_v2_context>", "【记录员】", "【庭｜记录员】")


def clean(text):
    t = str(text or "")
    for tag in TAGS:
        t = t.replace(tag, "")
    t = re.sub(r"<[^>]{1,40}>", "", t)
    segs = [x.strip() for x in re.split(r"[。！？\n]", t) if x.strip()]
    out, seen = [], set()
    for s in segs:
        k = s[:14]
        if k in seen:
            continue
        seen.add(k)
        out.append(s)
    if out and out[-1][-1:] in "）)」』":
        return "。".join(out)
    return "。".join(out) + ("。" if out else "")
