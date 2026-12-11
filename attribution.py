# -*- coding: utf-8 -*-
"""来源与人称：她说的、他说的，必须分得清。

指代映射（对她而言）：
  你 / 他 / 爹   → 指对方（他）
  我 / 自己      → 指她
规矩：任何"你说过/他说过/我说过/我说过…"都要能对回原话；对不上就不许说。
"""
import re

HIS_MARKS = ("你说过", "你说", "你答应", "你讲过", "你提过", "你让我", "你要我",
             "他说过", "他答应", "他讲过", "爹说过", "爹答应")
HER_MARKS = ("我说过", "我答应", "我讲过", "我提过", "我跟你讲", "我写过")
REVERSED = (("你说", "我说"), ("你说过", "我说过"), ("你答应", "我答应"))


def _bigrams(s):
    s = "".join(ch for ch in str(s or "") if "\u4e00" <= ch <= "\u9fa5")
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) >= 2 else set()


WEAK = {"以后", "给你", "给我", "时候", "现在", "我们", "一个", "这个",
        "那个", "什么", "还是", "就是", "不是", "可以", "知道"}


def _has(text, quotes):
    """她说的话能不能对回原话：前缀命中，或共用词够多（允许近义复述）。"""
    t = re.sub(r"[（(][^）)]{0,20}[）)]", "", str(text or ""))
    tb = _bigrams(t)
    for q in quotes:
        q = str(q or "").strip()
        if len(q) < 4:
            continue
        if any(q[:n] in t for n in (12, 10, 8, 6, 4) if len(q) >= n):
            return True
        common = tb & _bigrams(q)
        if not common:
            continue
        if len(common) >= 2:
            return True
        score = 2 if (common - WEAK) else 1
        if score >= 2:
            return True
    return False


QUESTION_SAFE = ("这算你答应我的吗", "算你答应我的吗", "你答应我的吗", "这算不算")


VAGUE = ("你说过了", "你说过的", "你说过", "我说过了", "我说过的", "你说呢", "你说的对")


def check(text, his_quotes, her_quotes):
    t = str(text or "")
    _vague = t.strip("。！？，,.!? ")
    # "你说的啊/你说的嘛"这种没带内容的，不算引用错误
    if "你说的" in t and not re.search(r"你说的[\u4e00-\u9fa5]{2,}", t):
        return True, ""
    if _vague in ("你说过", "你说过了", "你说过的", "我说过", "我说过了", "我说过的",
                  "你答应过", "你答应我的", "你答应我了", "我答应过") \
            and "｜" not in t:
        return True, ""   # “你说过了”这种没带内容的，不算引用错误
    if any(k in t for k in QUESTION_SAFE) and "｜" not in t:
        return True, ""   # 她在问他"这算不算"，不是声称自己答应过
    for m in HIS_MARKS:
        if m in t and not _has(t, his_quotes):
            return False, "把他的话算成有来源，但其实没说过：%s" % m
    for m in HER_MARKS:
        if m in t and not _has(t, her_quotes):
            return False, "把她的话说成说过，但其实没说过：%s" % m
    return True, ""


def tag(owner, source, text):
    return {"owner": str(owner), "source": str(source)[:80], "text": str(text)[:200]}


def label(text, owner):
    if not text:
        return ""
    who = "他说的" if owner in ("他", "he", "user") else "我说的"
    return "【" + who + "】" + str(text)
