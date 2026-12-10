# -*- coding: utf-8 -*-
"""门：能力边界 / 自贬 / 编过去 / 说了没做（事实锁）。"""
import re

from . import attribution
from . import cleanup

CANNOT = ("出门", "下楼", "走过去", "抱住", "亲你", "开车", "上班", "上学")
FAKE_PAST = ("刚才我还", "我刚刚去", "我昨天去", "我昨天在", "我出门")
STEMS = ("读", "翻", "看", "发", "写", "数", "练", "归", "整理")
BARE = ("看书", "读书", "翻了", "读了几页", "看了几页", "写了几行", "数了数")
ACTS = ("洗碗", "做饭", "拖地", "扫地", "洗衣服", "洗澡", "买菜", "散步",
        "逛街", "上班", "上学", "上课", "出门", "晒太阳", "浇花", "收拾",
        "翻书", "看书", "写字")
POSE = ("坐着", "躺着", "靠着", "缩着", "趴着", "发呆", "睡着了", "在屋里", "在窗边")
ONGOING = ("还在看", "正在看", "在看书", "在看电影", "刚看完", "还在写", "在写东西", "刚吃过")
HABIT = ("你又", "你总是", "你老是", "你从来不", "你每次", "你老是说", "总是这样")
NUM = __import__("re").compile(r"\d+\s*(度|次|天|小时|点|分钟|岁|年)")
GLOOM = ("没意思", "好累啊没有意义", "想消失", "活着没劲", "空得慌",
         "我不重要", "反正没人", "干脆算了", "没人在乎")
SELF_BAD = ("我不配", "我不值", "我是不是坏", "我是不是错", "我真没用",
            "我是不是有毛病", "我怎么这么", "我是不是挺")

_PAT = re.compile(r"我(?:刚|刚才|刚刚)?(?:又|还)?(" + "|".join(STEMS) + r")")


def check(text, today_texts, action_gate=None, his_quotes=None, her_quotes=None, cfg=None, done_texts=None):
    cfg = cfg or {}
    t = str(text or "")
    if action_gate:
        t = action_gate(t)
    if cfg.get("self_neg", True):
        for w in SELF_BAD:
            if w in t:
                return ""
    ok, why = (attribution.check(t, his_quotes or [], her_quotes or [])
               if cfg.get("attribution", True) else (True, ""))
    if not ok:
        return ""
    if cfg.get("self_neg", True):
        for w in GLOOM:
            if w in t:
                return ""
    _cannot = tuple(str(a) for a in ((cfg.get("abilities") or {}).get("cannot_do") or CANNOT))
    for w in _cannot:
        if w in t:
            return "（这个我做不了）"
    _his_ev = "；".join(str(x) for x in (his_quotes or []))
    _segs0 = [x for x in t.replace("！", "。").replace("？", "。").split("。") if x.strip()]
    _ok_segs = []
    for _x in _segs0:
        # ① 习惯指责：说"你又/总是/老是"、但他的话里没有这类事 → 这句删
        if any(w in _x for w in HABIT) and not any(w in _his_ev for w in ("又", "总是", "老是", "每次")):
            continue
        # ② 数字：报度/次/天/小时，但材料里没有同一个数字 → 这句删
        _nums = NUM.findall(_x)
        if _nums:
            _all = _his_ev + "；" + "；".join(str(x) for x in (done_texts or []))
            if not all(n in _all for n in _nums):
                continue
        _ok_segs.append(_x)
    if _segs0 and not _ok_segs:
        return ""
    t = "。".join(_ok_segs) or t
    seen = "；".join(str(x)[:20] for x in (done_texts if done_texts is not None else today_texts))
    # 照鱼 _today_claim：说了哪类动作，今天就得有哪类记录
    _NEED = (("翻了", "读"), ("读了", "读"), ("发了", "发"),
             ("写了", "写"), ("数了", "数"), ("归了", "整理"))
    segs = [x for x in t.replace("！", "。").replace("？", "。").split("。") if x.strip()]
    keep = []
    for x in segs:
        if any(p in x for p in FAKE_PAST):
            continue
        if not cfg.get("fact_lock", True):
            keep.append(x)
            continue
        _hit = False
        for _act, _need in _NEED:
            if _act in x:
                # 读书类：记录里出现"读"或"翻"都算
                if _need == "读":
                    if not ("读" in seen or "翻" in seen):
                        _hit = True
                        break
                elif _need not in seen:
                    _hit = True
                    break
        if _hit:
            continue
        _ong = next((b for b in ONGOING if b in x), "")
        if _ong and not any(k in seen for k in ("看", "读", "写", "吃")):
            continue
        # 边界：她"在/刚/正"做什么，动词必须能在日程或事件里找到
        _acts = tuple(str(a) for a in ((cfg.get("abilities") or {}).get("can_do") or ACTS))
        _act = next((a for a in _acts if a in x), "")
        _pose = any(p in x for p in POSE)
        if _act and not _pose and re.search(r"我(在|刚|正|又)", x):
            if _act not in seen and not any(_act in str(t0) for t0 in (today_texts or [])):
                continue
        _bare = next((b for b in BARE if b in x), "")
        if _bare and not any(k in seen for k in (_bare[:1], _bare[:2])):
            continue
        m = _PAT.search(x)
        if m:
            _verb = m.group(1)
            _okv = (_verb in seen
                    or (_verb in ("读", "翻") and ("读" in seen or "翻" in seen)))
            if not _okv:
                continue  # 说了做过，但今天没有对应记录
        keep.append(x)
    if not keep:
        try:
            from . import events as _ev
            _ev.add('.', '门删空：' + str(text)[:40], 'gate')
        except Exception:
            pass
        return ""
    return cleanup.clean("。".join(keep))
