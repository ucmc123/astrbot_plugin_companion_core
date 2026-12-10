# -*- coding: utf-8 -*-
"""说说：开关、额度、只写本子（qq 模式留接口）。"""
import json
import os
import time
from datetime import datetime


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def due(data_dir, cfg):
    cfg = cfg or {}
    if not cfg.get("enabled", True):
        return False
    p = os.path.join(data_dir, "notes_state.json")
    try:
        st = json.load(open(p, encoding="utf-8"))
    except Exception:
        st = {}
    day = _today()
    if st.get("day") != day:
        st = {"day": day, "n": 0, "last": 0}
    if int(st.get("n", 0)) >= int(cfg.get("max_per_day", 2)):
        return False
    if time.time() - float(st.get("last") or 0) < int(cfg.get("min_gap_minutes", 180)) * 60:
        return False
    return True


def post(data_dir, cfg, text):
    cfg = cfg or {}
    body = str(text or "").strip()[: int(cfg.get("max_chars", 120))]
    if body:
        body = "（我写的）" + body
    if not body:
        return ""
    if cfg.get("require_approval"):
        pp = os.path.join(data_dir, "notes_pending.jsonl")
        with open(pp, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.time(), "text": body}, ensure_ascii=False) + "\n")
        return ""
    p = os.path.join(data_dir, "notes", _today() + ".md")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write("- " + body + "\n")
    sp = os.path.join(data_dir, "notes_state.json")
    try:
        st = json.load(open(sp, encoding="utf-8"))
    except Exception:
        st = {}
    st["day"] = _today()
    st["n"] = int(st.get("n", 0)) + 1
    st["last"] = time.time()
    json.dump(st, open(sp, "w", encoding="utf-8"), ensure_ascii=False)
    return body
