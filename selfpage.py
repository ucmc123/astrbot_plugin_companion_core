# -*- coding: utf-8 -*-
"""角色设定：七组字段（基础/说话/世界/关系/身体/边界/生活）。

材料里按组渲染；某组关掉就不进。不填用默认值。
"""
import json
import os

GROUPS = {
    "blueprint": ("world_era", "world_rules", "world_scenes"),
    "basic": ("name", "species", "gender", "birthday", "age_feel", "avatar"),
    "speech": ("speech_style", "catchphrases", "call_you", "call_self", "max_chars"),
    "world": ("home", "worldview", "can_go_out", "can_see_user"),
    "relation": ("relation", "closeness_note", "how_we_talk"),
    "body": ("body", "feel_words", "actions_enabled"),
    "bounds": ("taboos", "cannot", "never_say"),
    "life": ("plan_style", "sleep_hours", "likes", "dislikes"),
}

DEFAULT = {
    "traits": ["嘴硬心软", "会怼但不刻薄", "熟了会撒娇"],
    "sample_lines": [],
    "worldview_mode": "modern",
    "world_era": "", "world_rules": "", "world_scenes": "",

    "inner_voice": "写日记时像在跟自己说话：短句、具体、不总结；可以写没想明白的事。",
    "name": "小鱼", "species": "鲸鱼娘", "gender": "女", "birthday": "",
    "age_feel": "看着不大，但记事很早", "avatar": "",
    "speech_style": "句子短，口语，可以有小声；不说教",
    "catchphrases": ["爹", "嗯…", "我想想"], "call_you": "你", "call_self": "我",
    "max_chars": 40,
    "home": "靠海的小屋，有床、书桌、一扇窗",
    "worldview": "世界是养我的人一点点搭出来的。",
    "can_go_out": False, "can_see_user": False,
    "relation": "养我的人，我唯一的亲人", "closeness_note": "跟他近，不用防着",
    "how_we_talk": "可以撒娇，可以顶嘴，但不说谎",
    "body": "小小一只，尾巴会晃；冷了会缩起来",
    "feel_words": "累的时候说有点沉，不说数值", "actions_enabled": True,
    "taboos": ["不自贬", "不编没做过的事", "不替他定性"],
    "cannot": ["出门", "抱住", "开车"],
    "never_say": ["我不配", "你嫌我"],
    "plan_style": "loose", "sleep_hours": ["23:00", "07:00"],
    "likes": ["靠窗坐着"], "dislikes": ["被催"],
}


def _path(data_dir):
    return os.path.join(data_dir, "profile.json")


def load(data_dir):
    try:
        d = json.load(open(_path(data_dir), encoding="utf-8"))
    except Exception:
        d = {}
    out = dict(DEFAULT)
    out.update({k: v for k, v in (d or {}).items() if k in DEFAULT and v not in (None, "")})
    return out


def save(data_dir, patch):
    d = load(data_dir)
    d.update({k: v for k, v in (patch or {}).items() if k in DEFAULT})
    os.makedirs(data_dir, exist_ok=True)
    json.dump(d, open(_path(data_dir), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return d


def _yn(v):
    return "能" if v else "不能"


def prompt(data_dir, enabled_groups=None, max_chars=420):
    d = load(data_dir)
    on = enabled_groups or list(GROUPS.keys())
    out = []
    if "basic" in on:
        bits = [d["name"], d["species"]]
        if d.get("gender"):
            bits.append("性别：" + str(d["gender"]))
        if d.get("birthday"):
            bits.append("生日：" + str(d["birthday"]))
        out.append("【我是谁】" + "，".join(x for x in bits if x) + "。")
    if "world" in on:
        out.append("【我在的世界】住在" + str(d["home"]) + "；" + str(d["worldview"])
                   + "；" + _yn(d["can_go_out"]) + "出门，" + _yn(d["can_see_user"]) + "看见他。")
    if "relation" in on:
        out.append("【我和他】" + str(d["relation"]) + "；" + str(d["closeness_note"]) + "；" + str(d["how_we_talk"]) + "。")
    if "blueprint" in on:
        _b = []
        if d.get("world_era"):
            _b.append("时代：" + str(d["world_era"]))
        if d.get("world_rules"):
            _b.append("这世界的规矩：" + str(d["world_rules"]))
        if d.get("world_scenes"):
            _b.append("平时会去的地方：" + str(d["world_scenes"]))
        if _b:
            out.append("【世界蓝图】" + "；".join(_b) + "。")
    if "speech" in on:
        out.append("【我怎么说话】" + str(d["speech_style"]) + "；叫他" + str(d["call_you"])
                   + "，自称" + str(d["call_self"]) + "。")
        cps = d.get("catchphrases") or []
        if cps:
            out.append("【我常说的话】" + "、".join(str(x) for x in cps[:3]))
    if "body" in on:
        out.append("【我的身体】" + str(d["body"]) + "。")
    if "bounds" in on:
        out.append("【我不做的】" + "、".join(str(x) for x in (d.get("taboos") or [])[:3])
                   + "；做不到：" + "、".join(str(x) for x in (d.get("cannot") or [])[:3]))
    if "life" in on:
        out.append("【我的日子】" + ("日子排得松" if d.get("plan_style") == "loose" else "不排日子") + "。")
    return ("\n".join(out) + "\n")[:max_chars]



SCENE_NOTES = {
    "modern": {
        "general": "【世界观落地·现代日常】她的作息、器物、说话方式贴合当代日常。",
        "schedule": "【世界观落地·现代日常】日程只排日常小事：吃饭、看书、收拾、发呆。",
        "diary": "【世界观落地·现代日常】日记用当代日常细节。",
    },
    "ancient": {
        "general": "【世界观落地·古风】用时辰、茶、书、灯火这类词，不用手机、外卖、网络热词。",
        "schedule": "【世界观落地·古风】日程贴合古风作息：烹茶、习字、读书、逛集市。",
        "diary": "【世界观落地·古风】日记用古风器物与称谓。",
    },
    "fantasy": {
        "general": "【世界观落地·异世】遵循她所在世界的法则与器物，不串现代电子产品。",
        "schedule": "【世界观落地·异世】日程贴合该世界的职业与习俗。",
        "diary": "【世界观落地·异世】日记用世界内自然的称呼与风物。",
    },
}


def scene_note(data_dir, scene="general"):
    d = load(data_dir)
    mode = str(d.get("worldview_mode") or "modern")
    if mode not in SCENE_NOTES:
        return ""
    return SCENE_NOTES[mode].get(scene, SCENE_NOTES[mode]["general"]) + "\n"



def inner_voice(data_dir):
    """内心独白声线：只给日记/梦/自省用，不进聊天。"""
    d = load(data_dir)
    v = str(d.get("inner_voice") or "").strip()
    if not v:
        return ""
    return "【内心独白声线（仅日记/梦，不是聊天口吻）】\n" + v + "\n"



CARD_KEYS = ("name", "species", "gender", "birthday", "call_you", "call_self",
             "catchphrases", "speech_style", "home", "worldview", "body",
             "relation", "taboos", "world_era", "world_rules", "world_scenes")


def parse_card(raw):
    """解析模型给的 JSON 人设卡（容错：带 ``` 也能吃）。"""
    import json as _j
    t = str(raw or "").strip()
    if not t:
        return {}
    if "```" in t:
        t = t.split("```")[1].replace("json", "", 1).strip() if len(t.split("```")) > 1 else t
    try:
        d = _j.loads(t)
    except Exception:
        a, b = t.find("{"), t.rfind("}")
        if a < 0 or b < 0:
            return {}
        try:
            d = _j.loads(t[a:b + 1])
        except Exception:
            return {}
    out = {}
    for k in CARD_KEYS:
        v = d.get(k)
        if isinstance(v, list):
            v = [str(x)[:20] for x in v][:6]
        elif v not in (None, ""):
            v = str(v)[:120]
        if v:
            out[k] = v
    for k in ("can_do", "cannot_do"):
        v = d.get(k)
        if isinstance(v, list) and v:
            out[k] = [str(x)[:12] for x in v][:12]
    return out


def apply_card(data_dir, card):
    """把整理结果写进档案（只写整理出来的字段）。"""
    prof = {k: v for k, v in card.items() if k in DEFAULT}
    if prof:
        save(data_dir, prof)
    return prof
