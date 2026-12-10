# -*- coding: utf-8 -*-
"""按用户分目录的常驻材料（soul / profile / memo / todo）。

用户端做法照 astrbot_plugin_memory：
  每次请求只注入一小份；明细存文件，要时才读。
  data/plugin_data/{user_id}/soul.md、profile.md、memo.md、todo.md
"""
import os

_CORE_CAP = 600  # 常驻总字数上限


def _read(path, default=""):
    try:
        return open(path, encoding="utf-8").read().strip() or default
    except Exception:
        return default


def _write(path, text):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    except Exception:
        pass


class Store:
    """一个用户一个目录。"""

    def __init__(self, root, user_id):
        self.dir = os.path.join(root, str(user_id))
        os.makedirs(self.dir, exist_ok=True)

    def path(self, name):
        return os.path.join(self.dir, name)

    # ---- 四个常驻文件 ----
    def soul(self, default=""):
        return _read(self.path("soul.md"), default)

    def set_soul(self, text):
        _write(self.path("soul.md"), str(text)[:400])

    def profile(self):
        return _read(self.path("profile.md"))

    def set_profile(self, text):
        _write(self.path("profile.md"), str(text)[:600])

    def memo(self):
        return _read(self.path("memo.md"))

    def set_memo(self, text):
        _write(self.path("memo.md"), str(text)[:400])

    def todo(self):
        return _read(self.path("todo.md"))

    def set_todo(self, text):
        _write(self.path("todo.md"), str(text)[:400])

    # ---- 明细（不在常驻里） ----
    def history_dir(self):
        d = os.path.join(self.dir, "history")
        os.makedirs(d, exist_ok=True)
        return d

    def save_detail(self, rid, text):
        _write(os.path.join(self.history_dir(), str(rid) + ".md"), text)

    def load_detail(self, rid):
        return _read(os.path.join(self.history_dir(), str(rid) + ".md"))

    # ---- 常驻材料 ----
    def core_prompt(self, call_name="你", world=None):
        world = world or {}
        base = ""
        if world:
            desc = str(world.get("description") or "")
            dev = str(world.get("device") or "QQ")
            base = ("【基础设定】她在用" + dev + "跟他说话。"
                    + ("她住在：" + desc + "。" if desc else "")
                    + ("她出不了门。" if not world.get("can_go_out", False) else "")
                    + ("她看不见他。" if not world.get("can_see_user", False) else "")
                    + "\n")
        return base + self._core_body(call_name)

    def _core_body(self, call_name="你"):
        """只拼这四块，总长不超 600 字。缺的块就空着。"""
        parts = []
        soul = self.soul()
        if soul:
            parts.append("【我是谁】" + soul)
        prof = self.profile()
        if prof:
            parts.append("【眼前这个人】" + prof)
        memo = self.memo()
        if memo:
            parts.append("【我答应过的事】" + memo)
        todo = self.todo()
        if todo:
            parts.append("【我手上没做完的】" + todo)
        out, used = [], 0
        for p in parts:
            if used + len(p) > _CORE_CAP:
                out.append(p[: max(0, _CORE_CAP - used)])
                break
            out.append(p)
            used += len(p)
        return "\n".join(out) + ("\n" if out else "")


    # ---- 关系分层（主人 / 普通成员） ----
    def _rel_path(self):
        return self.path("relations.json")

    def relations(self):
        import json as _j
        try:
            return _j.load(open(self._rel_path(), encoding="utf-8"))
        except Exception:
            return {"core": {}, "members": {}}

    def set_core(self, name="", call="", note=""):
        import json as _j
        d = self.relations()
        d["core"] = {"name": name, "call": call, "note": note}
        _j.dump(d, open(self._rel_path(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    def add_member(self, uid, name="", note=""):
        import json as _j
        d = self.relations()
        d.setdefault("members", {})[str(uid)] = {"name": name, "note": note}
        _j.dump(d, open(self._rel_path(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    def member(self, uid):
        return (self.relations().get("members") or {}).get(str(uid)) or {}
