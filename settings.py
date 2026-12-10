# -*- coding: utf-8 -*-
"""聊天里改设定：发「设定 生日 10-30」就改，不用开面板。

支持：名字/物种/性别/生日/称呼/自称/口头禅/城市/拆条/动作
拆条与动作写进 overrides.json（运行时覆盖 cfg）。
"""
import json
import os

from . import selfpage

FIELDS = {
    "名字": "name", "物种": "species", "性别": "gender", "生日": "birthday",
    "称呼": "call_you", "自称": "call_self", "口头禅": "catchphrases",
    "说话": "speech_style", "住处": "home", "世界观": "worldview",
}

HELP = ("可以这样改：设定 名字 大肥鱼／设定 生日 10-30／设定 口头禅 爹、嗯…／"
        "设定 称呼 爹／设定 城市 泉州／设定 拆条 2／设定 动作 关")


def _ov_path(data_dir):
    return os.path.join(data_dir, "overrides.json")


def overrides(data_dir):
    try:
        return json.load(open(_ov_path(data_dir), encoding="utf-8"))
    except Exception:
        return {}


def _save_ov(data_dir, d):
    os.makedirs(data_dir, exist_ok=True)
    json.dump(d, open(_ov_path(data_dir), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def apply(data_dir, text):
    """返回 (处理后的回复, 是否已处理)。"""
    t = str(text or "").strip()
    if not t.startswith(("设定", "设置")):
        return "", False
    body = t[2:].strip()
    if not body:
        return HELP, True
    parts = body.split(None, 1)
    key = parts[0]
    val = parts[1].strip() if len(parts) > 1 else ""
    # 2026-12-10：不带空格也能认（“设定 拆条2”）
    if val == "":
        for _k in list(FIELDS.keys()) + ["城市", "city", "拆条", "split", "动作", "actions"]:
            if body.startswith(_k) and len(body) > len(_k):
                key, val = _k, body[len(_k):].strip()
                break

    if key in FIELDS:
        f = FIELDS[key]
        if f == "catchphrases":
            val = [x for x in val.replace("，", "、").replace(",", "、").split("、") if x]
        selfpage.save(data_dir, {f: val})
        return "（点头）记住了：%s = %s" % (key, val if not isinstance(val, list) else "、".join(val)), True

    ov = overrides(data_dir)
    if key in ("城市", "city"):
        ov["location"] = {"city": val, "enabled": True}
        _save_ov(data_dir, ov)
        return "记住了：我这边是%s。" % val, True
    if key in ("拆条", "split"):
        try:
            n = max(1, min(5, int(val)))
        except Exception:
            return "拆条要给个数字（1~5）", True
        ov["split"] = {"max_parts": n}
        _save_ov(data_dir, ov)
        return "记住了：一次最多发%d条。" % n, True
    if key in ("导出", "export"):
        import shutil
        dst = os.path.join(data_dir, "export")
        os.makedirs(dst, exist_ok=True)
        import time as _t
        out = os.path.join(dst, "backup_%s.zip" % _t.strftime("%m%d_%H%M"))
        shutil.make_archive(out[:-4], "zip", data_dir)
        return "导出好了：" + os.path.basename(out), True
    if key in ("清空", "reset"):
        return "清空会删掉所有记录，我不自己做；你确认的话把 data 目录整个备份后删掉。", True
    if key in ("动作", "actions"):
        on = str(val) not in ("关", "off", "0", "不要", "false")
        ov["actions"] = {"enabled": on}
        _save_ov(data_dir, ov)
        return "记住了：动作%s。" % ("开着" if on else "关了"), True

    return HELP, True
