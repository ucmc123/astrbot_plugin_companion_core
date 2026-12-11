# -*- coding: utf-8 -*-
"""陪伴内核 v0.1 骨架。

原则（2026-12-05 定）：
  常驻只放 5 块（身份/位置/此刻/手上的事/答应的事），其余按需注入；
  按需命中不到就返回空，不回退；
  她说的事实，必须能对上记录（对不上就明说记不清）。

这个文件只写“能跑”的骨架，功能按 TODO 逐步填。
"""
import asyncio
import json
import os
import re
import time
from datetime import datetime

from astrbot.api.event import filter, AstrMessageEvent, MessageEventResult
from astrbot.api.star import Star
from astrbot.api import logger

from .memory import Memory
from .store import Store
from . import notes as notes_mod
from . import gates
from . import plan as plan_mod
from . import court as court_mod
from . import journal as journal_mod
from . import thoughts as thoughts_mod
from . import behavior
from . import selfpage
from . import relations as relations_mod
from . import personality as personality_mod
from . import proactive as pro_mod
from . import events as events_mod
from . import rules as rules_mod
from . import settings as settings_mod
from . import notes as notes_mod2

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "config")


def _resolve_data_dir():
    """固定使用 AstrBot 的插件数据目录（data/plugin_data/<name>）。

    不再回退到插件自身目录，也不允许用环境变量改写。
    """
    pkg = "astrbot_plugin_companion_core"
    try:
        from astrbot.core.star.star_tools import StarTools
        return str(StarTools.get_data_dir(pkg))
    except Exception:
        pass
    # 退一步：用 AstrBot 数据根拼同样的路径（仍然不是插件目录）
    try:
        from astrbot.core.utils.astrbot_path import get_astrbot_data_path
        p = os.path.join(get_astrbot_data_path(), "plugin_data", pkg)
        os.makedirs(p, exist_ok=True)
        return p
    except Exception as exc:
        raise RuntimeError("无法定位插件数据目录 data/plugin_data/%s: %s" % (pkg, exc))


DATA = _resolve_data_dir()
os.makedirs(DATA, exist_ok=True)


def _migrate_old_data():
    """老版本把数据写在插件目录的 data/ 里，搬一次过去。"""
    old = os.path.join(HERE, "data")
    if os.path.abspath(old) == os.path.abspath(DATA) or not os.path.isdir(old):
        return
    try:
        for root, _dirs, files in os.walk(old):
            rel = os.path.relpath(root, old)
            dst = os.path.join(DATA, rel) if rel != "." else DATA
            os.makedirs(dst, exist_ok=True)
            for f in files:
                sp = os.path.join(dst, f)
                if not os.path.exists(sp):
                    with open(os.path.join(root, f), "rb") as src, open(sp, "wb") as out:
                        out.write(src.read())
    except Exception:
        pass


_migrate_old_data()


def _read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default if default is not None else {}


def _write_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
    except Exception:
        pass


def _today():
    return datetime.now().strftime("%Y-%m-%d")


class Main(Star):
    """插件入口。名字在 config/default.json 里改。"""

    def __init__(self, context):
        self.context = context
        cfg = _read_json(os.path.join(CONFIG, "default.json"), {})
        # 2026-12-10：优先用面板里的配置（AstrBot context.get_config）
        try:
            panel = context.get_config() or {}
            if isinstance(panel, dict):
                for k, v in panel.items():
                    if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                        merged = dict(cfg.get(k) or {})
                        merged.update(v)
                        cfg[k] = merged
                    else:
                        cfg[k] = v
        except Exception:
            pass
        self.cfg = cfg
        self.data = DATA
        self.mem = Memory(DATA, cfg.get("memory", {}) or {})
        self.store = Store(os.path.join(DATA, "users"), "")

    # ---------- 记录 ----------
    def _raw_path(self):
        return os.path.join(self.data, "raw", _today() + ".jsonl")

    def _append(self, role, text, who=""):
        os.makedirs(os.path.dirname(self._raw_path()), exist_ok=True)
        rec = {"ts": time.time(), "at": datetime.now().strftime("%H:%M"),
               "role": role, "who": who, "text": str(text)[:800]}
        with open(self._raw_path(), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def _today_rows(self):
        p = self._raw_path()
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

    def _dt_now():
        from datetime import datetime as _d
        return _d.now()

    def _rows_of(self, day):
        """读某一天的对话记录（跨天压缩用）。"""
        try:
            p = os.path.join(self.data, "raw", str(day) + ".jsonl")
            return [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]
        except Exception:
            return []

    # ---------- 门（2026-12-05：骨架也要有，不然她会编） ----------
    def _owner_ok(self, event) -> bool:
        """只回白名单里的人；没配就只回第一个说话的人。"""
        ids = [str(x) for x in (self.cfg.get("owner_ids") or [])]
        try:
            sid = str(event.get_sender_id())
        except Exception:
            return False
        if not ids:
            return True
        return sid in ids

    _CANNOT = ("拉黑", "删好友", "发语音", "让你听", "播放", "暂停", "快进",
               "看电视", "刷视频", "刷手机", "刷空间", "点外卖", "转账")
    _FAKE_PAST = ("刚才那人", "刚才那个", "刚才有人", "上个人", "换个号接着")

    def _read_json(self, *a, **k):
        return _read_json(*a, **k)

    def _write_json(self, *a, **k):
        return _write_json(*a, **k)

    _ACT_SIMPLE = ("抬头", "低头", "点头", "摇头", "笑了笑", "笑", "愣", "怔",
                   "皱眉", "揉眼", "打哈欠", "伸懒腰", "翻身", "挪", "坐起来",
                   "躺下", "叹气", "抿嘴", "眨眼", "小声", "凑近", "把手机放下",
                   "把手机收起来", "靠", "咳", "吸鼻子")
    _ACT_BAD = ("屏幕", "键", "翻过来", "翻过去", "点开", "动图", "关键处",
                "水波", "影子", "指尖", "镜头", "打字", "划", "盯着")

    def _act_allow(self):
        try:
            return [str(x) for x in ((self.cfg.get("actions") or {}).get("allow") or []) if str(x)]
        except Exception:
            return []

    def _act_prob_ok(self, text):
        """动作带概率：没抽中就整段去掉动作。"""
        try:
            prob = float((self.cfg.get("actions") or {}).get("probability", 1.0))
        except Exception:
            return text
        if prob >= 1.0:
            return text
        if self._pick_prob(str(text)) <= prob:
            return text
        return re.sub(r"[（(][^）)]{1,20}[）)]", "", str(text)).strip()

    def _act_gate(self, text: str) -> str:
        """一条最多 1 个动作，只许简单身体动作；config.actions.enabled=false 则全去。"""
        cfg = (self.cfg.get("actions") or {})
        enabled = bool(cfg.get("enabled", True))
        max_n = int(cfg.get("max", 1) or 1)
        max_len = int(cfg.get("max_len", 10) or 10)
        t = str(text or "")
        if "（" not in t:
            return t
        out, kept, i = [], 0, 0
        while i < len(t):
            if t[i] == "（":
                j = t.find("）", i)
                if j < 0:
                    out.append(t[i:])
                    break
                body = t[i + 1:j].strip()
                ok = (enabled and kept < max_n and len(body) <= max_len
                      and any(w in body for w in self._ACT_SIMPLE)
                      and not any(b in body for b in self._ACT_BAD))
                if ok:
                    out.append("（" + body + "）")
                    kept += 1
                i = j + 1
                continue
            out.append(t[i])
            i += 1
        return "".join(out).strip()

    def _gate(self, text: str) -> str:
        """门：能力边界 / 自贬 / 编过去 / 事实锁 / 人称来源。"""
        rows = self._today_rows()
        texts = [str(r.get("text") or "") for r in rows]
        _his_q = [str(r.get("text") or "") for r in rows if r.get("role") == "user"][-12:]
        _her_q = [str(r.get("text") or "") for r in rows if r.get("role") != "user"][-12:]
        return gates.check(str(text or ""), texts, action_gate=self._act_gate,
                           his_quotes=_his_q, her_quotes=_her_q,
                           cfg=self.cfg.get("rules") or {})
        t = self._act_prob_ok(self._act_gate(str(text or "")))
        # 2026-12-10：自贬直接删（用户端雷点之一）
        for _w in ("我不配", "我不值", "我是不是坏", "我是不是错", "我真没用",
                   "我是不是有毛病", "我怎么这么", "我是不是挺"):
            if _w in t:
                return ""
        for bad in self._CANNOT:
            if bad in t:
                return "（这个我做不了）"
        segs = [x for x in t.replace("！", "。").replace("？", "。").split("。") if x.strip()]
        keep = [x for x in segs if not any(p in x for p in self._FAKE_PAST)]
        if not keep:
            return "（我不记得有这回事）"
        done = "；".join(str(r.get("text") or "")[:20] for r in self._today_rows() if r.get("role") == "user")
        out = []
        for x in keep:
            if any(v in x for v in ("我翻了", "我读了", "我发了", "我写了", "我数了", "我看了")):
                verb = next(v for v in ("翻了", "读了", "发了", "写了", "数了", "看了") if v in x)
                if verb not in done:
                    continue
            out.append(x.strip())
        return "。".join(out) + ("。" if out else "")

    # ---------- 群聊 ----------
    @filter.event_message_type(filter.EventMessageType.GROUP_MESSAGE)
    def _group_may_wake(self, event):
        """照鱼：非点名时按概率唤醒，且受白天/次数/间隔限制。"""
        g = self.cfg.get("group") or {}
        if not g.get("enabled"):
            return False
        gid = ""
        try:
            gid = str(event.get_group_id())
        except Exception:
            gid = ""
        wl = [str(x) for x in (g.get("whitelist") or [])]
        if wl and gid not in wl:
            return False
        h0, h1 = (g.get("chatter_hours") or [10, 22])[:2]
        hh = datetime.now().hour
        if not (int(h0) <= hh < int(h1)):
            return False
        try:
            st = self._read_json(os.path.join(self.data, "group_state.json"), {}) or {}
        except Exception:
            st = {}
        day = _today()
        if str(st.get("day")) != day:
            st = {"day": day, "n": 0, "ts": 0}
        if int(st.get("n", 0)) >= int(g.get("chatter_max", 3)):
            return False
        if time.time() - float(st.get("ts") or 0) < int(g.get("chatter_gap_hours", 4)) * 3600:
            return False
        if self._pick_prob(gid + str(time.time())) > float(g.get("wake_rate", 0.15)):
            return False
        st["n"] = int(st.get("n", 0)) + 1
        st["ts"] = time.time()
        self._write_json(os.path.join(self.data, "group_state.json"), st)
        return True

    async def _on_group(self, event: AstrMessageEvent):
        """群聊：只认明确 @ 她；白名单；只记录与认人，回复交给宿主管线。"""
        cfg = self.cfg.get("group") or {}
        if not cfg.get("enabled"):
            return
        try:
            gid = str(event.get_group_id() or "")
        except Exception:
            gid = ""
        wl = [str(x) for x in (cfg.get("whitelist") or [])]
        if wl and gid not in wl:
            return
        # 提及归因：只有本轮明确 @ 她（At 段的 qq == 自己的号）才算
        mentioned = False
        try:
            self_id = str(getattr(event, "self_id", "") or "")
            for seg in (event.get_messages() or []):
                if seg.__class__.__name__ == "At":
                    if self_id and str(getattr(seg, "qq", "")) == self_id:
                        mentioned = True
                        break
        except Exception:
            mentioned = "@" in str(event.message_str or "")
        # 硬收口：没点名一律不接
        if not mentioned and cfg.get("hard_close"):
            try:
                event.stop_event()
            except Exception:
                pass
            return
        # 空气护栏：最近在群里回太多次，就不接没点名的话
        if not mentioned and cfg.get("safeguard_enabled", True):
            try:
                _sp = os.path.join(self.data, "group_replies.jsonl")
                _rows = []
                if os.path.exists(_sp):
                    _rows = [json.loads(x) for x in open(_sp, encoding="utf-8") if x.strip()]
                _win = int(cfg.get("safeguard_window_minutes", 10)) * 60
                _recent = [r for r in _rows if r.get("gid") == gid and time.time() - float(r.get("ts") or 0) < _win]
                if len(_recent) >= int(cfg.get("safeguard_max_replies", 3)):
                    try:
                        event.stop_event()
                    except Exception:
                        pass
                    return
            except Exception:
                pass
        # 群黑话：把本群配的词带进材料
        try:
            _gl = [str(x) for x in (cfg.get("glossary") or []) if str(x).split("|")[0] == gid]
            if _gl:
                _lines = []
                for _row in _gl[:6]:
                    _p = [y.strip() for y in _row.split("|")]
                    if len(_p) >= 3:
                        _lines.append(_p[1] + "＝" + _p[2])
                if _lines:
                    self._group_glossary = "【本群黑话】" + "；".join(_lines) + "\n"
        except Exception:
            pass
        if cfg.get("only_at", True) and not mentioned:
            # 没点名的：按概率旁听（照鱼 0.15），不叫醒主模型
            try:
                if not self._group_may_wake(event):
                    try:
                        event.stop_event()
                    except Exception:
                        pass
                    return
            except Exception:
                return
        said = str(event.message_str or "").strip()
        if not said:
            return
        try:
            self._last_group = gid
        except Exception:
            pass
        try:
            self._last_speaker = str(event.get_sender_id())
        except Exception:
            pass
        try:
            self._append("user", said, "他")
            if said:
                self.mem.intake(said)
        except Exception:
            pass
        # 记一次"在本群回过"，供空气护栏用（等这轮回完）
        try:
            with open(os.path.join(self.data, "group_replies.jsonl"), "a", encoding="utf-8") as _fh:
                _fh.write(json.dumps({"gid": gid, "ts": time.time()}, ensure_ascii=False) + "\n")
        except Exception:
            pass

    # ---------- 戳一戳（学 private_companion：概率 + 反戳 + 冷却） ----------
    def _poke_pick(self, key):
        import hashlib
        h = int(hashlib.sha256(str(key).encode()).hexdigest()[:13], 16) / 0x10000000000000
        return h

    @filter.event_message_type(filter.EventMessageType.ALL)
    async def _on_poke_event(self, event: AstrMessageEvent):
        cfg = self.cfg.get("poke") or {}
        try:
            key_u = str(event.get_sender_id())
        except Exception:
            key_u = ""
        if not cfg.get("enabled", True):
            return
        raw = getattr(event, "message_obj", None)
        tag = (str(getattr(raw, "sub_type", "") or "") + str(getattr(raw, "post_type", "") or "")).lower()
        if "poke" not in tag:
            return
        now = time.time()
        key = "%s:%s" % (event.get_sender_id(), int(now / max(1, int(cfg.get("cooldown_seconds", 5)))))
        if getattr(self, "_last_poke_key", "") == key:
            return
        self._last_poke_key = key
        r = self._poke_pick(key + "-trigger")
        if r > float(cfg.get("trigger_probability", 1.0)):
            return
        _tier = "stranger"
        try:
            _tier = relations_mod.who(self.cfg, key_u).get("tier", "stranger")
        except Exception:
            _tier = "stranger"
        _pool = {"core": cfg.get("replies_core"), "member": cfg.get("replies_member"),
                 "stranger": cfg.get("replies_stranger")}.get(_tier) or cfg.get("replies") \
            or ["在呢，怎么啦？"]
        replies = [str(x) for x in _pool if str(x)] or ["在呢，怎么啦？"]
        idx = int(self._poke_pick(key + "-reply") * len(replies)) % len(replies)
        text = str(replies[idx])
        if self._poke_pick(key + "-back") < float(cfg.get("back_probability", 0.0)):
            text = text + "（回头戳了你一下）"
        try:
            await event.send(event.plain_result(text))
        except Exception:
            pass

    # ---------- 材料 ----------
    def _persona(self):
        p = os.path.join(CONFIG, "persona.md")
        try:
            return open(p, encoding="utf-8").read().strip()
        except Exception:
            return "你是一个会说话的陪伴者，话不多，说得具体。"

    def _block_identity(self):
        """材料里的"我是谁"：只放结构化几行（人设卡全文走 system_prompt）。"""
        try:
            _txt = self._self_text()
            _no = [str(x) for x in (self.cfg.get("persona", {}).get("cannot")
                                    or ["出门", "抱住", "开车", "拍照", "转账"]) if x]
            if _no:
                _txt += "\n【我做不到】" + "、".join(_no[:6]) + "（这些事不许说自己做了）\n"
            return _txt
        except Exception:
            return ""

    def _block_where(self):
        w = self._read_json(os.path.join(self.data, "where.json"), {}) or {}
        return ("【我在哪儿】" + str(w.get("text") or "我在一个安静的地方。") + "\n")

    def _block_now(self):
        return "【此刻】现在是 %s。\n" % datetime.now().strftime("%m-%d %H:%M")

    def _block_todo(self):
        rows = self._read_json(os.path.join(self.data, "todo.json"), []) or []
        rows = [r for r in rows if isinstance(r, dict) and not r.get("done")]
        if not rows:
            return ""
        return ("【手上的事】" + "；".join(str(r.get("what") or "")[:20] for r in rows[:3]) + "\n")

    def _block_pledge(self):
        rows = self._read_json(os.path.join(self.data, "ledger.json"), []) or []
        rows = [r for r in rows if isinstance(r, dict) and not r.get("done")]
        if not rows:
            return ""
        bits = []
        for r in rows[:3]:
            days = ""
            due = str(r.get("due") or "")
            if due:
                try:
                    d = (datetime.now() - datetime.strptime(due, "%Y-%m-%d")).days
                    days = "（%d 天）" % max(0, d)
                except Exception:
                    pass
            bits.append(str(r.get("what") or "")[:24] + days)
        return ("【我答应过的事】" + "；".join(bits) + "\n")

    # ---------- 按需注入（v0.1：只查账 + 经历，命中不到返回空）----------
    def _recall(self, said):
        q = str(said or "")
        if len(q) < 2:
            return ""
        hits = []
        for r in self._read_json(os.path.join(self.data, "ledger.json"), []) or []:
            w = str(r.get("what") or "")
            score = sum(1 for k in range(0, max(1, len(w) - 1))
                        if w[k:k + 2] and w[k:k + 2] in q)
            if score >= 2:
                hits.append((score + 1, "还欠着：" + w[:30]))
        for f in self._recent_life_files(3):
            for line in open(f, encoding="utf-8"):
                line = line.strip()
                if not line:
                    continue
                r = json.loads(line)
                w = str(r.get("what") or "")
                score = sum(1 for k in range(0, max(1, len(w) - 1))
                            if w[k:k + 2] and w[k:k + 2] in q)
                if score >= 2:
                    hits.append((score, w[:40]))
        if not hits:
            return ""
        hits.sort(key=lambda x: -x[0])
        top = [t for s, t in hits[:2] if s >= 2]
        if not top:
            return ""
        return "【跟他这句有关的】\n" + "\n".join("- " + t for t in top) + "\n"

    def _recent_life_files(self, n):
        d = os.path.join(self.data, "life")
        if not os.path.isdir(d):
            return []
        fs = sorted(os.path.join(d, x) for x in os.listdir(d) if x.endswith(".jsonl"))
        return fs[-n:]

    # ---------- 冷落追问（只一次） ----------
    def _followup_due(self):
        cfg = self.cfg.get("followup") or {}
        if not cfg.get("enabled", True):
            return False
        import json as _j
        p = os.path.join(self.data, "followup_state.json")
        try:
            st = _j.load(open(p, encoding="utf-8"))
        except Exception:
            st = {}
        if st.get("day") != _today():
            st = {"day": _today(), "n": 0, "ts": 0}
        if int(st.get("n", 0)) >= int(cfg.get("max_per_day", 1)):
            return False
        last_bot = float(getattr(self, "_last_bot_at", 0) or 0)
        last_user = float(getattr(self, "_last_user_at", 0) or 0)
        if not last_bot or last_user > last_bot:
            return False
        gap = (time.time() - last_bot) / 60.0
        return float(cfg.get("after_minutes", 30)) <= gap <= float(cfg.get("max_gap_minutes", 180))

    def _followup_mark(self):
        import json as _j
        p = os.path.join(self.data, "followup_state.json")
        try:
            st = _j.load(open(p, encoding="utf-8"))
        except Exception:
            st = {}
        st["day"] = _today()
        st["n"] = int(st.get("n", 0)) + 1
        st["ts"] = time.time()
        _j.dump(st, open(p, "w", encoding="utf-8"), ensure_ascii=False)

    # ---------- 说说 ----------
    def _note_due(self):
        return notes_mod.due(self.data, self.cfg.get("notes") or {})
        cfg = self.cfg.get("notes") or {}
        if not cfg.get("enabled", True):
            return False
        import json as _j
        p = os.path.join(self.data, "notes_state.json")
        try:
            st = _j.load(open(p, encoding="utf-8"))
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

    def _note_post(self, text):
        return notes_mod.post(self.data, self.cfg.get("notes") or {}, text)
        cfg = self.cfg.get("notes") or {}
        body = str(text or "").strip()[: int(cfg.get("max_chars", 120))]
        if not body:
            return ""
        p = os.path.join(self.data, "notes", _today() + ".md")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            fh.write("- " + body + "\n")
        import json as _j
        sp = os.path.join(self.data, "notes_state.json")
        try:
            st = _j.load(open(sp, encoding="utf-8"))
        except Exception:
            st = {}
        st["day"] = _today()
        st["n"] = int(st.get("n", 0)) + 1
        st["last"] = time.time()
        _j.dump(st, open(sp, "w", encoding="utf-8"), ensure_ascii=False)
        return body

    # ---------- 引文保护分段 ----------
    def _split_safe(self, text):
        cfg = self.cfg.get("split") or {}
        if not cfg.get("enabled", True):
            return [str(text or "")]
        max_parts = int(cfg.get("max_parts", 3))
        min_chars = int(cfg.get("min_chars", 8))
        protect = bool(cfg.get("protect_quotes", True))
        t = str(text or "")
        parts, cur, depth = [], "", 0
        for ch in t:
            if protect and ch in "「『（《\"'":
                depth += 1
            elif protect and ch in "」』）》\"'":
                depth = max(0, depth - 1)
            cur += ch
            if depth == 0 and ch in "。！？…":
                parts.append(cur)
                cur = ""
        if cur:
            parts.append(cur)
        merged = []
        for x in parts:
            if len(x.strip()) < 4:
                if merged:
                    merged[-1] = merged[-1] + x
                elif len(parts) > 1:
                    parts[1] = x + parts[1]   # 开头太短就并到下一段
                continue
            merged.append(x)
        parts = merged or parts
        if len(parts) > max_parts:
            parts = parts[: max_parts - 1] + ["".join(parts[max_parts - 1:])]
        return [x for x in parts if x.strip()]

    # ---------- 晚安沉默 ----------
    def _should_stay_silent(self, said):
        """收过尾的晚安/道谢/短应声：这次不回（省一次模型，也不让互道晚安死循环）。"""
        t = str(said or "").strip()
        if not t or len(t) > 8:
            return False
        cfg = self.cfg.get("silence") or {}
        if not cfg.get("enabled", True):
            return False
        words = [str(x) for x in (cfg.get("words") or ["晚安", "睡了", "去睡", "谢谢", "嗯", "哦", "好"])]
        if not any(w and w in t for w in words):
            return False
        # 上一轮她是不是也在收尾
        rows = [r for r in self._today_rows() if r.get("role") != "user"]
        if not rows:
            return False
        last = str(rows[-1].get("text") or "")
        tail = ("晚安", "睡了", "去睡", "明天见", "早点睡")
        return any(w in last for w in tail) or len(last) <= 8

    def _is_goodnight(self, text):
        cfg = self.cfg.get("silence") or {}
        t = str(text or "").strip()
        if not t:
            return False
        if cfg.get("goodnight", True) and any(w in t for w in ("晚安", "睡了", "去睡")):
            return True
        if cfg.get("thanks", True) and t in ("谢谢", "谢啦", "多谢"):
            return True
        if cfg.get("short_ack", True) and len(t) <= 3 and t in ("嗯", "哦", "好", "行", "知道了"):
            return True
        return False

    # ---------- 天气 ----------
    def _weather_text(self):
        """只读缓存（真正取天气在后台异步做，见 _refresh_weather）。"""
        cfg = self.cfg.get("location") or {}
        if not cfg.get("enabled", True):
            return ""
        try:
            old = self._read_json(os.path.join(self.data, "weather.json"), {}) or {}
        except Exception:
            return ""
        line = str(old.get("line") or "")
        age = time.time() - float(old.get("ts") or 0)
        if line and age < 3 * 3600:      # 3 小时内有效
            return line
        return ""

    async def _refresh_weather(self):
        """异步取天气（不阻塞事件循环），成功就写缓存。"""
        cfg = self.cfg.get("location") or {}
        if not cfg.get("enabled", True):
            return
        city = str(cfg.get("city") or "").strip()
        if not city:
            return
        p = os.path.join(self.data, "weather.json")
        try:
            old = self._read_json(p, {}) or {}
            if time.time() - float(old.get("ts") or 0) < int((self.cfg.get("location") or {}).get("cache_minutes", 30)) * 60:
                return
        except Exception:
            pass
        url = "https://wttr.in/%s?format=%%l:+%%C+%%t&m" % city
        raw = ""
        # 优先 aiohttp
        try:
            import aiohttp
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6)) as sess:
                async with sess.get(url) as resp:
                    raw = (await resp.text()).strip()
        except Exception:
            raw = ""
        # 退路：线程池里跑阻塞请求，仍然不卡事件循环
        if not raw:
            try:
                import asyncio as _a
                import urllib.request as _u

                def _fetch():
                    return _u.urlopen(url, timeout=6).read().decode("utf-8", "ignore").strip()

                raw = await _a.to_thread(_fetch)
            except Exception:
                raw = ""
        if not raw:
            return
        line = "【我这边天气】" + raw[:60] + "\n"
        try:
            self._write_json(p, {"ts": time.time(), "line": line})
        except Exception:
            pass

    # ---------- 对话记录 ----------
    def _transcript(self, cap=None):
        cap = int((self.cfg.get("material") or {}).get("transcript_cap", 700)) if cap is None else cap
        rows = self._today_rows()[-16:]
        lines = []
        for r in rows:
            who = "他" if r.get("role") == "user" else "我"
            lines.append("%s：%s" % (who, str(r.get("text"))[:60]))
        txt = "\n".join(lines)
        if len(txt) > cap:
            txt = "（前面的略）\n" + txt[-cap:]
        return ("【你俩刚才的来回】\n" + txt + "\n") if txt else ""

    # ---------- 虚日程 ----------
    def _plan_path(self):
        return os.path.join(self.data, "plan", "%s.json" % _today())

    def _plan_get(self):
        import json as _j
        try:
            return _j.load(open(self._plan_path(), encoding="utf-8"))
        except Exception:
            return {}

    def _plan_make(self):
        """一天四段，宽松：只写做什么，不写细节。"""
        import json as _j
        plan = {"day": _today(), "slots": [
            {"at": "08:30", "what": "起来，吃点东西", "done": False},
            {"at": "12:30", "what": "午饭，随便弄点", "done": False},
            {"at": "15:00", "what": "看会儿书或者发呆", "done": False},
            {"at": "19:00", "what": "晚饭，收拾一下", "done": False},
            {"at": "22:30", "what": "准备睡了", "done": False},
        ]}
        os.makedirs(os.path.dirname(self._plan_path()), exist_ok=True)
        _j.dump(plan, open(self._plan_path(), "w", encoding="utf-8"), ensure_ascii=False)
        return plan

    def _plan_text(self):
        return plan_mod.text(self.data)
        plan = self._plan_get() or self._plan_make()
        now = datetime.now().strftime("%H:%M")
        cur = ""
        for sl in plan.get("slots", []):
            if not sl.get("done") and sl.get("at", "99:99") <= now:
                cur = sl.get("what", "")
                sl["done"] = True
                break
        if cur:
            try:
                import json as _j
                _j.dump(plan, open(self._plan_path(), "w", encoding="utf-8"), ensure_ascii=False)
            except Exception:
                pass
        left = [s.get("what") for s in plan.get("slots", []) if not s.get("done")]
        out = ""
        if cur:
            out += "【这会儿我在做的】" + cur + "\n"
        if left:
            out += "【接下来】" + "；".join(left[:2]) + "\n"
        return out

    # ---------- 语气与去重 ----------
    def _style_sample(self, n=2):
        """举两三条她自己说过的话当语气例子（像人，不像模板）。"""
        rows = [r for r in self._today_rows() if r.get("role") != "user"]
        picks = [str(r.get("text"))[:40] for r in rows[-6:] if 6 <= len(str(r.get("text"))) <= 60]
        if not picks:
            return ""
        return "【我平时怎么说话（照这个口气）】" + "／".join(picks[-n:]) + "\n"

    def _recent_repeat(self):
        """最近说过的动作/句子：提醒别再重复。"""
        rows = [r for r in self._today_rows() if r.get("role") != "user"]
        bits = []
        for r in rows[-4:]:
            t = str(r.get("text") or "")
            import re as _re
            acts = _re.findall(r"[（(]([^）)]{1,12})[）)]", t)
            if acts:
                bits.extend(acts[-1:])
        if not bits:
            return ""
        return "【刚才说过的动作，别再说一遍】" + "、".join(dict.fromkeys(bits)) + "\n"



    # ---------- 注入：把材料塞进宿主请求（继承宿主完整人格） ----------
    @filter.on_llm_request()
    async def _inject_persona_material(self, event, req):
        try:
            said = str(getattr(event, "message_str", "") or "")
            mat = self._material(said)
            if not mat:
                return
            body = "\n【你这会儿的状态与记忆】\n" + mat
            # 2026-12-11 按审核意见：动态材料不进 system_prompt（会毁 prompt cache），
            # 走 extra_user_content_parts，并标记为临时（不写进历史）
            injected = False
            try:
                from astrbot.core.agent.message import TextPart
                part = TextPart(text=body)
                for _meth in ("make_as_temp", "mark_as_temp", "as_temp"):
                    _fn = getattr(part, _meth, None)
                    if callable(_fn):
                        try:
                            _fn()
                            break
                        except Exception:
                            continue
                parts = list(getattr(req, "extra_user_content_parts", None) or [])
                parts.append(part)
                req.extra_user_content_parts = parts
                injected = True
            except Exception:
                injected = False
            if not injected:
                logger.warning("[companion] 动态材料注入失败（extra_user_content_parts 不可用），本轮跳过")
        except Exception:
            pass

    # ---------- 出口：过门 + 清理 ----------
    @filter.on_decorating_result()
    async def _gate_result(self, event):
        try:
            res = event.get_result()
            chain = getattr(res, "chain", None) or []
            for c in chain:
                if c.__class__.__name__ == "Plain" and getattr(c, "text", ""):
                    # 2026-12-10：确认/裁决那些格式行内部消化，不外发
                    _keep, _sys = [], []
                    for _ln in str(c.text).splitlines():
                        _t = _ln.strip()
                        if _t.startswith(("算｜", "不算｜", "记着｜", "不记｜")):
                            _sys.append(_t)
                            continue
                        _keep.append(_ln)
                    if _sys:
                        c.text = "\n".join(_keep).strip()
                        for _line in _sys:
                            try:
                                if _line.startswith(("算｜", "不算｜")):
                                    self.mem.answer(_line)
                                else:
                                    _cc = self.cfg.get("court") or {}
                                    _his = "；".join(
                                        str(r.get("text") or "") for r in self._today_rows()
                                        if r.get("role") == "user")[-200:]
                                    if _cc.get("enabled"):
                                        _ok, _why = court_mod.check(
                                            _line, _his, 70.0,
                                            float(_cc.get("mood_tolerance", 5)),
                                            int(_cc.get("reason_min", 8)))
                                        if _ok:
                                            _q = _line.split("原话：")[-1].split("｜")[0]
                                            self.mem.remember(_q[:40], evidence=_q,
                                                              level="L3")
                            except Exception:
                                pass
                    if not str(c.text).strip():
                        c.text = "嗯，我记下了。"
                        continue
                    rows = self._today_rows()
                    texts = [str(r.get("text") or "") for r in rows]
                    his = [str(r.get("text") or "") for r in rows if r.get("role") == "user"][-12:]
                    her = [str(r.get("text") or "") for r in rows if r.get("role") != "user"][-12:]
                    try:
                        _bits = [str(r.get("what") or "") for r in events_mod.today(self.data)]
                        _pl_rows = plan_mod.load(self.data).get("slots") or []
                        _bits += [str(s.get("what") or "") for s in _pl_rows]
                        _done = "；".join(_bits)
                    except Exception:
                        _done = ""
                    g = gates.check(c.text, texts, action_gate=self._act_gate,
                                    his_quotes=his, her_quotes=her,
                                    cfg=dict(self.cfg.get("rules") or {}, **{"abilities": self.cfg.get("abilities")}),
                                    done_texts=[_done])
                    try:
                        if not g:
                            self.mem.mark_fake(c.text[:30])
                    except Exception:
                        pass
                    parts = self._split_safe(g) if g else []
                    # 2026-12-10：第一条前停一下（按字数算，像在打字）
                    try:
                        _sc2 = self.cfg.get("split") or {}
                        if _sc2.get("think_enabled", True) and parts:
                            _n = len(str(parts[0]))
                            _sec = _n / max(1, int(_sc2.get("chars_per_sec", 18)))
                            _sec = max(float(_sc2.get("before_min", 0.6)),
                                       min(float(_sc2.get("before_max", 2.4)), _sec))
                            import asyncio as _a2
                            await _a2.sleep(_sec)
                    except Exception:
                        pass
                    if len(parts) > 1:
                        # 2026-12-10 教训（12-09 犯过一次）：
                        # 全自己发完再清空 → 宿主认为没回复 → 历史不保存
                        # 所以：第一条留给宿主（它有内容才保存），其余自己发
                        c.text = parts[0]
                        _d = 0.8
                        try:
                            _d = float((self.cfg.get("split") or {}).get("delay_min", 0.8))
                        except Exception:
                            _d = 0.8
                        for _p in parts[1:]:
                            import asyncio as _aio
                            await _aio.sleep(_d)
                            await event.send(event.plain_result(_p))
                    # 2026-12-10 学它的 delivery：记录放在"实际发出"这一层，
                    # 不管谁生成、发了几条，每条都记（空的不记）
                    for _p in (parts or []):
                        _s = str(_p or "").strip()
                        if not _s:
                            continue
                        try:
                            try:
                                _his_last = ""
                                for _r in reversed(self._today_rows()):
                                    if _r.get("role") == "user":
                                        _his_last = str(_r.get("text") or "")
                                        break
                                if mem.is_remember_saying(_s):
                                    self.mem.remember_from_reply(_s, _his_last)
                            except Exception:
                                pass
                            self._append("assistant", _s, self.cfg.get("nickname", "她"))
                            pro_mod.open_loop_add(self.data, _s)
                            events_mod.add(self.data, "跟他说了一句", "说话", _s[:20])
                        except Exception:
                            pass


        except Exception:
            pass

    _BLOCK_MARKERS = (
        ("【我是谁", "identity"), ("【我在的世界", "identity"), ("【我和他", "identity"),
        ("【我怎么说话", "identity"), ("【我常说的话", "identity"), ("【我的身体", "identity"),
        ("【我不做的", "identity"), ("【我的日子", "identity"), ("【我做不到", "identity"),
        ("【我在哪儿", "where"), ("【此刻", "now"),
        ("【手上的事", "todo"), ("【答应过", "pledge"), ("【到期", "due"),
        ("【要问他的一件事", "confirm"),
        ("【我记着", "memory"),
        ("【刚才聊到", "transcript"), ("【对话记录", "transcript"),
        ("【已经落幕", "plan"), ("【这会儿我在做的", "plan"), ("【接下来", "plan"),
        ("【我该守的", "rules"),
        ("【今天做过的事", "events"), ("【我刚做了这些", "events"),
        ("【天气", "weather"),
        ("【我刚想到的", "thought"),
        ("【昨晚", "dream"), ("【前天夜里", "dream"), ("【今天凌晨", "dream"),
        ("【我心里的天气", "feel"),
        ("【我平时怎么说话", "style"), ("【刚才说过的动作", "repeat"),
        ("【上次聊到", "continuity"), ("【关于他", "relation"),
        ("【这会儿的状态怎么说话", "statevoice"),
    )

    def _apply_block_cfg(self, parts):
        """按面板的 blocks 逐块开关与截断。"""
        blocks = self.cfg.get("blocks") or {}
        out = []
        for p in parts:
            if not p:
                continue
            key = ""
            for mk, k in self._BLOCK_MARKERS:
                if p.startswith(mk):
                    key = k
                    break
            if not key:
                out.append(p)
                continue
            bc = blocks.get(key)
            if bc is None:
                out.append(p)
                continue
            if isinstance(bc, bool):
                if not bc:
                    continue
                out.append(p)
                continue
            if not bc.get("enabled", True):
                continue
            cap = int(bc.get("max_chars", 0) or 0)
            out.append(p[:cap] if cap > 0 else p)
        return out

    def _material(self, said, speaker=""):
        _who = speaker or getattr(self, "_last_speaker", "")

        try:
            plan_mod.advance(self.data)   # 先对齐到"现在"，免得说 20 分钟前的事
        except Exception:
            pass
        parts = [self._block_identity(), self._block_where(), self._block_now()]
        try:
            _tier = relations_mod.who(self.cfg, _who).get("tier", "stranger")
            parts.append(personality_mod.guide(self.cfg, _tier))
            if getattr(self, "_last_group", ""):
                parts.append(personality_mod.group_alias(self.cfg, self._last_group))
        except Exception:
            pass
        try:
            parts.append(relations_mod.block(self.cfg, _who, int((self.cfg.get("relations") or {}).get("max_chars", 160))))
        except Exception:
            pass
        for fn in (self._block_todo, self._block_pledge):
            b = fn()
            if b:
                parts.append(b)
        due = getattr(self, "_due_line", "")
        if due:
            parts.append(due)
        try:
            cf = self.mem.confirm_block()
            if cf:
                parts.append(cf)
        except Exception:
            pass
        try:
            mem_txt = self._memory_text()
            if mem_txt:
                parts.append(mem_txt)
        except Exception:
            pass
        try:
            tr = self._transcript()
            if tr:
                parts.append(tr)
        except Exception:
            pass
        try:
            _sl = plan_mod.say_line(self.data)
            if _sl:
                parts.append(_sl)
            if behavior.is_asleep(self.data):
                parts.append("【我这会儿在睡（被叫醒会有点迷糊）】\n")
        except Exception:
            pass
        try:
            pl = self._plan_text()
            if pl:
                parts.append(pl)
        except Exception:
            pass
        try:
            if (self.cfg.get("rules") or {}).get("in_material", True):
                parts.append(rules_mod.prompt(self.data, int((self.cfg.get("rules") or {}).get("max_items", 6))))
        except Exception:
            pass
        try:
            _recent = events_mod.recent_text(self.data)
            if _recent:
                parts.append(_recent)
            parts.append(events_mod.day_text(self.data))
        except Exception:
            pass
        try:
            wx = self._weather_text()
            if wx:
                parts.append(wx)
        except Exception:
            pass
        try:
            sr = journal_mod.self_reminder(self.data)
            if sr:
                parts.append('【给自己的提醒】' + sr + '\n')
        except Exception:
            pass
        try:
            _cc = self.cfg.get("continuity") or {}
            if _cc.get("enabled", True):
                _lr = journal_mod.last_rollup(self.data, int(_cc.get("days", 1)))
                if _lr:
                    parts.append(_lr[: int(_cc.get("max_chars", 80))] + "\n")
        except Exception:
            pass
        try:
            _rc = self.cfg.get("relation_card") or {}
            if _rc.get("enabled", True):
                _bits = []
                if _rc.get("user_birthday"):
                    _bits.append("他的生日：" + str(_rc["user_birthday"]))
                if _rc.get("anniversary"):
                    _bits.append("我们开始的日子：" + str(_rc["anniversary"]))
                if _bits:
                    parts.append("【关于他】" + "；".join(_bits) + "\n")
        except Exception:
            pass
        try:
            _rel = self.cfg.get("relations") or {}
            if _rel.get("enabled", True) and _rel.get("people"):
                _bits = []
                for _row in _rel["people"][:6]:
                    _p = [x.strip() for x in str(_row).split("|")]
                    if not _p or not _p[0]:
                        continue
                    _line = _p[0]
                    if len(_p) > 1 and _p[1]:
                        _line += "（" + _p[1] + "）"
                    if len(_p) > 2 and _p[2]:
                        _line += " 生日 " + _p[2]
                    if len(_p) > 3 and _p[3]:
                        _line += "：" + _p[3]
                    _bits.append(_line)
                if _bits:
                    parts.append("【我认识的人】" + "；".join(_bits)
                                 + "\n"[:0] + "\n")
        except Exception:
            pass
        try:
            _sv = self.cfg.get("state_voice") or {}
            if _sv.get("enabled", True):
                _st2 = behavior.load(self.data)
                if float(_st2.get("mood", 70)) < float(_sv.get("mood_short", 40)):
                    parts.append("【这会儿的状态怎么说话】心情低，话短一点，别撒娇，别硬撑。\n")
                elif float(_st2.get("fire", 0)) > float(_sv.get("fire_quiet", 40)):
                    parts.append("【这会儿的状态怎么说话】还在不高兴，回得短，不主动找话题。\n")
        except Exception:
            pass
        try:
            _dl = journal_mod.dream_line(self.data)
            if _dl:
                parts.append(_dl)
        except Exception:
            pass
        try:
            th = thoughts_mod.latest(self.data, 120)
            try:
                _rl = self._read_json(os.path.join(self.data, "remember_last.json"), {}) or {}
                if _rl and time.time() - float(_rl.get("ts") or 0) < 7200:
                    th = (str(th) + "（刚想起：" + str(_rl.get("what"))[:20] + "）").strip()
            except Exception:
                pass
            if th and (self.cfg.get('thoughts') or {}).get('use_as_cue', True):
                parts.append('【我刚想到的】' + thoughts_mod.age_label(self.data)
                             + '：' + th[:100] + '\n')
        except Exception:
            pass
        try:
            parts.append(behavior.feel_words(behavior.decay(self.data)))
        except Exception:
            pass
        try:
            _ex = self.cfg.get("expression") or {}
            if _ex.get("emoji_enabled", True) and _ex.get("emoji"):
                parts.append("【可以带的表情】" + "、".join(str(x) for x in _ex["emoji"][:5])
                             + "（用不用随你，别每句都带）\n")
            if _ex.get("ender_enabled", True) and _ex.get("enders"):
                parts.append("【语气词】" + "、".join(str(x) for x in _ex["enders"][:5]) + "\n")
        except Exception:
            pass
        try:
            parts.append(self._style_sample())
            parts.append(self._recent_repeat())
        except Exception:
            pass
        parts.append("【只能写这些】只许讲【今天做过的事】和【对话里真出现的】；"
                     "没写在这里的事一律不许编（不许编看过什么、在做什么、去过哪）。\n")
        parts.append("【记住的怎么说】他答应过的事，你记着就行；"
                     "想起来就顺口提一句「你说的啊，我记着了」，"
                     "别问“这算不算”，也别每次都汇报。\n")
        got = self._recall(said)
        if got:
            parts.append(got)
        # 2026-12-10：按需注入一条明细（不靠她动手翻）
        try:
            d = self._recall_detail(said)
            if d:
                parts.append(d)
        except Exception:
            pass
        # 2026-12-10：按面板逐块开关/截断，再做总预算
        parts = self._apply_block_cfg(parts)
        # 2026-12-10：常驻必保，其余按优先级；超预算只丢可选块，并记一笔
        budget = int((self.cfg.get("material") or {}).get(
            "budget", self.cfg.get("material_budget", 1600)))
        CORE = ("【我是谁", "【我在的世界", "【我在哪", "【现在", "【今天做过的事",
                "【只能写这些", "【我记着", "【要问他的一件事")
        out, used, dropped = [], 0, []
        for p in parts:
            is_core = any(p.startswith(c) or c in p[:20] for c in CORE)
            if used + len(p) <= budget or is_core:
                out.append(p)
                used += len(p)
            else:
                dropped.append(p[:12])
        if dropped:
            try:
                events_mod.add(self.data, "材料超预算丢块：" + "、".join(dropped[:4]), "材料")
            except Exception:
                pass
        return "".join(out)

    def _recall_detail(self, said):
        """关键词命中就取一条明细（history/*.md）塞进材料，最多一条。"""
        import re as _re
        said = str(said or "")
        if len(said) < 4:
            return ""
        grams = set(_re.findall(r"[\u4e00-\u9fa5]{2}", said))
        if not grams:
            return ""
        best, score = "", 0
        try:
            hdir = self.store.history_dir()
            for name in os.listdir(hdir)[-200:]:
                if not name.endswith(".md"):
                    continue
                txt = open(os.path.join(hdir, name), encoding="utf-8", errors="ignore").read()
                sc = len(grams & set(_re.findall(r"[\u4e00-\u9fa5]{2}", txt)))
                if sc > score:
                    best, score = txt, sc
        except Exception:
            return ""
        if score < 3:
            return ""
        return "【跟他这句有关的旧事】" + " ".join(best.split())[:120] + "\n"

    # ---------- 日记（每晚补）----------
    def _write_diary_if_due(self):
        p = os.path.join(self.data, "diary", _today() + ".md")
        if os.path.exists(p):
            return
        rows = self._today_rows()
        if len(rows) < 6:
            return
        body = "\n".join("%s：%s" % (r.get("who") or r.get("role"), str(r.get("text"))[:120])
                         for r in rows[-60:])
        try:
            provider = self.context.get_using_provider()
        except Exception:
            provider = None
        if provider is None:
            return
        # TODO: 用 provider 生成一篇“回想式”日记（写事，不抒情）
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("<!-- 待生成，素材如下 -->\n" + body[:3000] + "\n")

    # ---------- 消息 ----------
    @filter.event_message_type(filter.EventMessageType.PRIVATE_MESSAGE)
    async def on_private(self, event: AstrMessageEvent):
        # 2026-12-10 架构改：只记录，不自己回话（回复交给宿主管线，继承人格）
        try:
            said = str(event.message_str or "").strip()
            try:
                self._last_speaker = str(event.get_sender_id())
            except Exception:
                pass
            if not said:
                return  # 2026-12-10：空消息（图/戳/撤回）不记
            # 2026-12-10：连发防抖（2.5 秒内的后续消息：并进记录，不再单独回一轮）
            try:
                _db = self.cfg.get("debounce") or {}
                if _db.get("enabled", True):
                    _pv0 = self._today_rows()[-1:] or []
                    if (_pv0 and _pv0[0].get("role") == "user"
                            and time.time() - float(_pv0[0].get("ts") or 0) < float(_db.get("window", 2.5))
                            and len(str(said)) <= int(_db.get("max_len", 80))):
                        _rows0 = self._today_rows()
                        _rows0[-1]["text"] = (str(_rows0[-1].get("text") or "") + " " + said)[:200]
                        with open(self._raw_path(), "w", encoding="utf-8") as _fh0:
                            for _r0 in _rows0:
                                _fh0.write(json.dumps(_r0, ensure_ascii=False) + "\n")
                        try:
                            event.stop_event()
                        except Exception:
                            pass
                        self._audit("debounce", "并入上一条：" + said[:12])
                        return
            except Exception:
                pass
            # 2026-12-10：连发合并（同一个人 2.5 秒内连着发的，记录里并成一条）
            try:
                _prev = self._today_rows()[-1:] or []
                _merge = (_prev and _prev[0].get("role") == "user"
                          and time.time() - float(_prev[0].get("ts") or 0) < 2.5
                          and len(str(_prev[0].get("text") or "")) < 60)
            except Exception:
                _merge = False
            if _merge:
                try:
                    _rows = self._today_rows()
                    _rows[-1]["text"] = (str(_rows[-1].get("text") or "") + " " + said)[:120]
                    with open(self._raw_path(), "w", encoding="utf-8") as _fh:
                        for _r in _rows:
                            _fh.write(json.dumps(_r, ensure_ascii=False) + "\n")
                except Exception:
                    self._append("user", said, "他")
            else:
                self._append("user", said, "他")
            try:
                _pend = self.mem.pending()
                if _pend and said.strip() in ("算", "对", "是", "是的", "嗯", "好", "行", "算吧", "对呀"):
                    self.mem.answer("算｜原话：" + str(_pend.get("what") or ""))
                else:
                    self.mem.intake(said)
            except Exception:
                pass
            try:
                _pl = self.cfg.get("plan") or {}
                if _pl.get("enabled", True) and _pl.get("slots"):
                    plan_mod.set_slots(_pl.get("slots"))
                plan_mod.advance(self.data)
                plan_mod.edit(self.data, said)
            except Exception:
                pass
            try:
                pro_mod.open_loop_clear(self.data)
                behavior.apply_dream_mood(self.data)
                behavior.decay(self.data)
                behavior.react(self.data, said, cfg=self.cfg.get("state") or {})
            except Exception:
                pass
            # 2026-12-10 学它：确定性沉默（收过尾的晚安/道谢/短应声不再回）
            try:
                if self._should_stay_silent(said):
                    try:
                        event.stop_event()
                    except Exception:
                        pass
                    self._append("silent", said, "沉默")
                    return
            except Exception:
                pass
            _allow = bool(self.cfg.get("chat_commands", False))
            if _allow:
                _r, _handled = settings_mod.apply(self.data, said)
                if _handled:
                    await event.send(event.plain_result(_r))
        except Exception:
            pass
        return
        try:
            _allow = bool(self.cfg.get("chat_commands", False))
            _r, _handled = (settings_mod.apply(self.data, str(event.message_str or ""))
                            if _allow else ("", False))
            if _handled:
                ov = settings_mod.overrides(self.data)
                for k, v in (ov or {}).items():
                    if isinstance(v, dict):
                        self.cfg[k] = dict(self.cfg.get(k) or {}, **v)
                    else:
                        self.cfg[k] = v
                await event.send(event.plain_result(_r))
                return
        except Exception:
            pass
        self._last_user_at = time.time()
        try:
            pro_mod.open_loop_clear(self.data)
        except Exception:
            pass
        try:
            behavior.decay(self.data)
            behavior.react(self.data, str(event.message_str or ""), cfg=self.cfg.get("state") or {})
        except Exception:
            pass
        try:
            plan_mod.advance(self.data)
            _said0 = str(event.message_str or '')
            if _said0:
                plan_mod.edit(self.data, _said0)
        except Exception:
            pass
        if not self._owner_ok(event):
            return
        event.stop_event()
        self._debounce_push(event)
        return
        said = event.message_str or ""
        self._append("user", said, "他")
        material = self._material(said)
        # 2026-12-05：回复延迟（用户可关）
        try:
            _d = (self.cfg.get("reply_delay") or {})
            if _d.get("enabled", True):
                import random as _rnd
                await asyncio.sleep(_rnd.uniform(float(_d.get("min", 3)), float(_d.get("max", 12))))
        except Exception:
            pass
        reply = self._gate(await self._reply(material, said))
        self._append("assistant", reply, self.cfg.get("nickname", "她"))
        self._write_diary_if_due()
        yield event.plain_result(reply)

    # ---------- 连发防抖（2026-12-08）----------
    async def _ensure_maintain(self):
        if getattr(self, "_mt", None) is None:
            self._mt = asyncio.create_task(self._maintain_loop())

    def _self_text(self) -> str:
        try:
            g = (self.cfg.get("persona") or {}).get("groups") or {}
            on = [k for k in ("basic", "speech", "world", "relation", "body", "bounds", "life", "blueprint")
                  if g.get(k, True)]
            _txt = selfpage.prompt(self.data, enabled_groups=on)
            try:
                _txt += selfpage.scene_note(self.data, "general")
            except Exception:
                pass
            return _txt
        except Exception:
            return ""

    def _core_text(self, user_id: str = "") -> str:
        try:
            self.store = Store(os.path.join(DATA, "users"), user_id or "default")
            return self._self_text() + self.store.core_prompt(world=self.cfg.get("world"))
        except Exception:
            return ""

    def _court_block_if_on(self, what, evidence):
        cfg = self.cfg.get('court') or {}
        if not cfg.get('enabled'):
            return ''
        try:
            return court_mod.block(what, evidence)
        except Exception:
            return ''

    def _memory_text(self) -> str:
        try:
            return self.mem.block(int((self.cfg.get("memory") or {}).get("inject_max", 2)))
        except Exception:
            return ""

    async def _maintain_loop(self):
        """夜里抽取、每 3 小时升级+衰减、每分钟看日程。"""
        await asyncio.sleep(120)
        last_extract = ""
        while True:
            try:
                # 饭点 / 未完话头（2026-12-10）
                try:
                    _pc = self.cfg.get("proactive") or {}
                    cue = pro_mod.meal_cue(self.data, cfg=_pc) if _pc.get("meal_enabled", True) else ""
                    if not cue:
                        cue = (pro_mod.open_loop_cue(self.data, cfg=_pc)
                               if _pc.get("open_loop_enabled", True) else "")
                    if not cue:
                        cue = pro_mod.idle_cue(self.data, int(_pc.get("idle_days", 3)), cfg=_pc)
                    if not cue:
                        # 想起旧事当由头（按概率；说过的不再说）
                        try:
                            if self._pick_prob("rc" + _today()) < float(_pc.get("recall_cue_probability", 0.2)):
                                _row = self.mem.pick()
                                if _row:
                                    _key = str(_row.get("what") or "")[:20]
                                    _sj = os.path.join(self.data, "recall_cued.json")
                                    _seen = self._read_json(_sj, []) or []
                                    _today_n = int(self._read_json(
                                        os.path.join(self.data, "open_day.json"), {}).get("n") or 0)
                                    if _today_n >= 1:
                                        _key = ""
                                    if _key and _key not in _seen:
                                        cue = "（想起）他之前说过：「" + _key + "」"
                                        self._write_json(os.path.join(self.data, "open_day.json"),
                                                         {"day": _today(), "n": _today_n + 1})
                                        _seen.append(_key)
                                        self._write_json(_sj, _seen[-50:])
                        except Exception:
                            pass
                    # 2026-12-10：由头只是"开口的理由"，话让模型按材料说，再过门
                    if cue:
                        try:
                            _pv = self.context.get_using_provider()
                            if _pv is not None:
                                _mat = self._material("")
                                _resp = await _pv.text_chat(
                                    prompt=(_mat + "\n【现在想开口】由头：" + cue
                                            + "\n照你平时的口气，主动说一句（10~25 字，可带一个身体动作）。"
                                              "只说你今天真做过的，不要编。"),
                                    system_prompt=self._persona())
                                _said = str(getattr(_resp, "completion_text", "") or "").strip()
                                if _said:
                                    _rows = self._today_rows()
                                    _texts = [str(r.get("text") or "") for r in _rows]
                                    _his = [str(r.get("text") or "") for r in _rows if r.get("role") == "user"][-12:]
                                    _her = [str(r.get("text") or "") for r in _rows if r.get("role") != "user"][-12:]
                                    _g = gates.check(_said, _texts, action_gate=self._act_gate,
                                                     his_quotes=_his, her_quotes=_her,
                                                     cfg=self.cfg.get("rules") or {})
                                    if _g:
                                        cue = _g
                                    else:
                                        cue = ""
                        except Exception:
                            pass
                    if cue and behavior.quiet_ok(datetime.now().strftime("%H:%M"),
                                                (self.cfg.get("proactive") or {}).get("quiet_hours", ["23:00","08:00"])) \
                            and behavior.open_ok(self.data, cue):
                        cl = None
                        for inst in self.context.platform_manager.get_insts():
                            if hasattr(inst, "get_client"):
                                cl = inst.get_client()
                                break
                        if cl is not None:
                            await cl.call_action("send_private_msg", user_id=int(self._owner or 0),
                                                 message=[{"type": "text", "data": {"text": cue[:100]}}])
                            self._audit("proactive", cue[:16])
                            try:
                                events_mod.add(self.data, "主动跟他说了一句", "主动", cue[:20])
                            except Exception:
                                pass
                except Exception:
                    pass
                # 天气（异步刷新）
                try:
                    await self._refresh_weather()
                except Exception:
                    pass
                # 日程对齐（每轮）
                try:
                    plan_mod.advance(self.data)
                except Exception:
                    pass
                # 日程到点
                try:
                    self._due_line = self.mem._np_due()
                except Exception:
                    self._due_line = ""
                # 2026-12-10：主动只在日程到点时发一句（free_chat 默认关）
                try:
                    cfgp = self.cfg.get("proactive") or {}
                    _mg = int(cfgp.get("min_gap_minutes", 40)) * 60
                    _dm = int(cfgp.get("max_per_day", 3))
                    _tg = int(cfgp.get("topic_gap_hours", 6)) * 3600
                    if cfgp.get("enabled", True) and self._due_line and behavior.open_ok(self.data, self._due_line, _mg, _dm, _tg):
                        cl = None
                        for inst in self.context.platform_manager.get_insts():
                            if hasattr(inst, "get_client"):
                                cl = inst.get_client()
                                break
                        if cl is not None:
                            await cl.call_action("send_private_msg",
                                                 user_id=int(self._owner or 0),
                                                 message=[{"type": "text",
                                                           "data": {"text": self._due_line[:100]}}])
                            self._audit("proactive", "日程提醒")
                except Exception:
                    pass
                # 升级 + 衰减
                try:
                    self.mem._np_promote()
                    self.mem.decay()
                except Exception:
                    pass
                # 说说：额度到了就写一条（内容取今天做过的事，不编）
                try:
                    _nc = self.cfg.get("notes") or {}
                    if notes_mod.due(self.data, _nc):
                        _rows = events_mod.today(self.data)
                        _what = _rows[-1].get("what") if _rows else "今天没做什么"
                        notes_mod.post(self.data, _nc, "今天的：" + str(_what)[:30])
                except Exception:
                    pass
                # 念头（每 N 分钟一次；夜里不想）
                try:
                    tc = self.cfg.get('thoughts') or {}
                    if tc.get('enabled', True):
                        last = getattr(self, '_thought_at', 0)
                        every = int((self.cfg.get('thoughts') or {}).get('every_minutes', 30)) * 60
                        hr = datetime.now().hour
                        _q = (self.cfg.get('thoughts') or {}).get('quiet_hours', ['23:00', '07:00'])
                        quiet = behavior.quiet_ok('%02d:00' % hr, tuple(_q)) is False
                        if not quiet and time.time() - float(last) > every:
                            self._thought_at = time.time()
                            pv = self.context.get_using_provider()
                            if pv is not None:
                                from datetime import datetime as _dt
                                _seed = ""
                                try:
                                    _pc2 = (self.cfg.get("thoughts") or {}).get("recall_probability", 0.35)
                                    if self._pick_prob("pk" + _today()) < float(_pc2):
                                        _seed = self.mem.pick()
                                except Exception:
                                    _seed = ""
                                prompt = (('你忽然想起一件事：' + _seed + '\n' if _seed else '')
                                          + '你一个人在屋里，没人在说话。'
                                          '写一句你此刻想到的（40~90 字，第一人称）：'
                                          '可以是想他、想手里的事、想不明白的事；'
                                          '句子短，别总结，别编没发生的事。')
                                resp = await pv.text_chat(prompt=prompt, system_prompt='只输出那一句。')
                                txt = str(getattr(resp, 'completion_text', '') or '').strip()
                                if txt:
                                    thoughts_mod.add(self.data, txt, words=(self.cfg.get('thoughts') or {}).get('block_words') or [])
                except Exception:
                    pass
                # 一键整理人设卡（用户贴了人格原文、还没整理过）
                try:
                    _pe = self.cfg.get("persona") or {}
                    _src = str(_pe.get("source_text") or "").strip()
                    _flag = os.path.join(self.data, "card_built.json")
                    if _src and _pe.get("auto_extract", True) and not os.path.exists(_flag):
                        _pv4 = self.context.get_using_provider()
                        if _pv4 is not None:
                            _resp4 = await _pv4.text_chat(
                                prompt=("把这段人格描述整理成 JSON（只输出 JSON）：\n"
                                        '{"name":"","species":"","gender":"","birthday":"",'
                                        '"call_you":"","call_self":"","catchphrases":[],'
                                        '"speech_style":"","home":"","worldview":"","body":"",'
                                        '"relation":"","taboos":[],"world_era":"","world_rules":"",'
                                        '"world_scenes":"","can_do":[],"cannot_do":[]}\n'
                                        "人格描述：\n" + _src[:2000]),
                                system_prompt="只输出 JSON，不要解释。")
                            _card = selfpage_mod.parse_card(
                                str(getattr(_resp4, "completion_text", "") or ""))
                            if _card:
                                selfpage_mod.apply_card(self.data, _card)
                                if _card.get("can_do") or _card.get("cannot_do"):
                                    self.cfg["abilities"] = {
                                        "enabled": True,
                                        "can_do": _card.get("can_do") or [],
                                        "cannot_do": _card.get("cannot_do") or [],
                                    }
                                self._write_json(_flag, {"ts": time.time()})
                                self._audit("card", "整理好人设卡 %d 项" % len(_card))
                except Exception:
                    pass
                # 跨天压缩：昨天的话压成两行（连续性）
                try:
                    import os as _os2
                    _y = (self._dt_now() - __import__("datetime").timedelta(days=1)).strftime("%Y-%m-%d")
                    _hp = _os2.path.join(self.data, "history", _y + ".md")
                    if not _os2.path.exists(_hp):
                        journal_mod.day_rollup(self.data, self._rows_of(_y), _y)
                except Exception:
                    pass
                # 日记（每天一次，22 点后）
                try:
                    jc = self.cfg.get('journal') or {}
                    if jc.get('diary', True) and datetime.now().hour >= int((self.cfg.get('journal') or {}).get('diary_hour', 22)):
                        p = os.path.join(self.data, 'diary', _today() + '.md')
                        if not os.path.exists(p):
                            _dtext = ""
                            try:
                                _pv2 = self.context.get_using_provider()
                                if _pv2 is not None:
                                    _iv = ""
                                    try:
                                        _iv = selfpage.inner_voice(self.data)
                                    except Exception:
                                        _iv = ""
                                    _resp2 = await _pv2.text_chat(
                                        prompt=(_iv + "写今天的日记（80~160 字，第一人称，"
                                                "只写今天真发生的事和真想法；不总结道理）：\n"
                                                + "\n".join(
                                                    "%s：%s" % ("他" if r.get("role") == "user" else "我",
                                                                str(r.get("text"))[:60])
                                                    for r in self._today_rows()[-20:])),
                                        system_prompt=self._persona())
                                    _dtext = str(getattr(_resp2, "completion_text", "") or "").strip()
                            except Exception:
                                _dtext = ""
                            journal_mod.diary(self.data, self._today_rows(), model_text=_dtext)
                            # 2026-12-10 学它：日记派生（想起的事/感觉/明天想做）
                            try:
                                _pv3 = self.context.get_using_provider()
                                if _pv3 is not None and _dtext:
                                    _resp3 = await _pv3.text_chat(
                                        prompt=("读完你今晚的日记，只输出 JSON：\n"
                                                '{"recall":"从今天里想起的一件事（20字内）",'
                                                '"feel":"闷/亮/平",'
                                                '"intent":"明天想做的一件小事（20字内）"}\n'
                                                "日记：" + _dtext[:600]),
                                        system_prompt="只输出 JSON，不要解释。")
                                    _der = journal_mod.derive(
                                        str(getattr(_resp3, "completion_text", "") or ""))
                                    if _der.get("recall"):
                                        try:
                                            self.mem.remember(_der["recall"], evidence=_dtext[:60],
                                                              level="L1")
                                        except Exception:
                                            pass
                                    if _der.get("intent"):
                                        _td = self._read_json(os.path.join(self.data, "todo.json"), []) or []
                                        _td.append({"what": _der["intent"], "day": _today(), "done": False})
                                        self._write_json(os.path.join(self.data, "todo.json"), _td[-10:])
                                    if _der.get("feel"):
                                        try:
                                            _st = behavior.load(self.data)
                                            _d = {"闷": -6, "平": 0, "亮": 6}.get(_der["feel"][:1], 0)
                                            _st["mood"] = max(0.0, min(100.0, float(_st.get("mood", 70)) + _d))
                                            behavior.save(self.data, _st)
                                        except Exception:
                                            pass
                            except Exception:
                                pass
                            if jc.get('dream', True):
                                _dream = journal_mod.dream(self.data)
                                try:
                                    journal_mod.dream_save(self.data, _dream)
                                except Exception:
                                    pass
                except Exception:
                    pass
                # 夜抽（每天一次，03~05 点）
                try:
                    now = datetime.now()
                    if 3 <= now.hour < 5 and last_extract != _today():
                        rows = [r.get("text") for r in self._today_rows() if r.get("role") == "user"]
                        n = self.mem._np_extract(rows)
                        last_extract = _today()
                        if n:
                            logger.info("[companion] 夜抽 %d 条" % n)
                except Exception:
                    pass
            except Exception:
                pass
            await asyncio.sleep(300)

    async def _reply(self, material: str, said: str) -> str:
        """材料 + 他这句话 → 她回一句（2026-12-05 接上模型）。"""
        try:
            provider = self.context.get_using_provider()
        except Exception:
            provider = None
        if provider is None:
            return "（还没配模型，先在 AstrBot 里设一个）"
        prompt = self._core_text(getattr(self, "_cur_user", "")) + material + "\n他说：" + said
        try:
            resp = await provider.text_chat(
                prompt=prompt,
                system_prompt=self._persona(),
                temperature=float(self.cfg.get("temperature", 0.8)),
            )
            text = str(getattr(resp, "completion_text", "") or "").strip()
        except Exception as exc:
            return "（模型没回上：%s）" % str(exc)[:40]
        return text or "（没想好说什么）"


def _np_extract(self, rows, day=None):
    """夜抽：把当天他的话交出去总结成 L1（真实现在 provider 里做，这里只存结构）。"""
    day = day or _today()
    n = 0
    for text in rows:
        t = str(text or "").strip()
        if len(t) < 6 or not any(k in t for k in PROMISE):
            continue
        rec = {"what": t[:60], "quote": t[:80], "state": "uncertain",
               "day": day, "ts": time.time(), "w": 1.0, "hits": 0}
        with open(os.path.join(self.d, "facts.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(__import__("json").dumps(rec, ensure_ascii=False) + "\n")
        n += 1
    return n


def _np_promote(self):
    """L1→L2：同一件事在不同两天都出现。"""
    import json
    p = os.path.join(self.d, "facts.jsonl")
    if not os.path.exists(p):
        return 0
    rows = [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]
    changed = 0
    for i, a in enumerate(rows):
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
    """到点的日程：返回一句提醒（没有就空）。"""
    import json
    p = os.path.join(self.d, "schedule.jsonl")
    if not os.path.exists(p):
        return ""
    now = time.time()
    out = []
    for r in [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]:
        if r.get("done"):
            continue
        hint = str(r.get("due_hint") or "")
        ts = float(r.get("ts") or 0)
        if hint in ("今天", "明天") and now - ts > 4 * 3600 and hint == "今天":
            out.append(str(r.get("what"))[:40])
    return ("【到点该说的事】" + "；".join(out[:2])) if out else ""
