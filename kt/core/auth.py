"""账号 / 角色 / 班级：本地用户体系。

- data/users.json  用户：用户名 + PBKDF2 加盐哈希密码 + 角色(student/teacher) + 学生绑定的 U_ID
- data/classes.json 班级：教师创建，学生加入
- 会话：内存 token -> 用户名（单进程服务适用；重启后需重新登录）
- 学生注册可选绑定数据集 U_* ID（不强制，可留空）；绑定后仅供画像/预测关联数据集的真实学生记录。
密码绝不存明文；哈希+盐落盘，可审计。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import time
import threading
import uuid
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.paths import DATA
USERS_PATH = DATA / "users.json"
CLASSES_PATH = DATA / "classes.json"
SESSIONS_PATH = DATA / "sessions.json"   # 会话持久化：重启不掉线
SETTINGS_PATH = DATA / "settings.json"   # 注册开关等站点设置

_ITER = 200_000
SESSION_TTL = 30 * 24 * 3600   # 会话有效期 30 天


def _hash_password(password: str, salt: bytes) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITER)
    return dk.hex()


def _new_salt() -> bytes:
    return os.urandom(16)


class Auth:
    def __init__(self, users_path: Path = USERS_PATH, classes_path: Path = CLASSES_PATH,
                 sessions_path: Path = SESSIONS_PATH, settings_path: Path = SETTINGS_PATH):
        self.users_path = Path(users_path)
        self.classes_path = Path(classes_path)
        self.sessions_path = Path(sessions_path)
        self.settings_path = Path(settings_path)
        self.users: list[dict] = []
        self.classes: list[dict] = []
        self.sessions: dict[str, dict] = {}   # token -> {user, created}（落盘持久化）
        self.settings: dict = {"allow_register": True, "phone_pepper": secrets.token_hex(32)}
        self._registration_lock = threading.RLock()
        self._valid_user_ids: set[str] | None = None
        self._load_users()
        self._load_classes()
        self._load_sessions()
        self._load_settings()

    # ── 会话持久化 ──
    def _load_sessions(self):
        raw: dict = {}
        if self.sessions_path.exists():
            try:
                raw = json.loads(self.sessions_path.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                raw = {}
        try:
            legacy_ts = self.sessions_path.stat().st_mtime
        except OSError:
            legacy_ts = time.time()
        now = time.time()
        self.sessions = {}
        changed = False
        for token, val in (raw or {}).items():
            if isinstance(val, str):
                # 旧格式 token -> username：按文件时间补一个创建时间，保留登录态。
                self.sessions[token] = {"user": val, "created": legacy_ts or now}
                changed = True
            elif isinstance(val, dict) and val.get("user"):
                try:
                    created = float(val.get("created") or now)
                except (TypeError, ValueError):
                    created = now
                self.sessions[token] = {"user": str(val["user"]), "created": created}
            else:
                changed = True
        if changed:
            self._save_sessions()

    def _save_sessions(self):
        try:
            self.sessions_path.parent.mkdir(parents=True, exist_ok=True)
            self.sessions_path.write_text(json.dumps(self.sessions, ensure_ascii=False), "utf-8")
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            pass

    def _load_settings(self):
        if not self.settings_path.exists():
            self._save_settings()
            return
        try:
            raw = json.loads(self.settings_path.read_text("utf-8"))
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            raw = {}
        if isinstance(raw, dict):
            self.settings["allow_register"] = bool(raw.get("allow_register", True))
            pepper = raw.get("phone_pepper")
            if isinstance(pepper, str) and len(pepper) == 64:
                self.settings["phone_pepper"] = pepper
        if not self.settings.get("phone_pepper"):
            self.settings["phone_pepper"] = secrets.token_hex(32)
        self._save_settings()

    def _save_settings(self):
        try:
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            self.settings_path.write_text(
                json.dumps(self.settings, ensure_ascii=False, indent=1), "utf-8")
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            pass

    def registration_enabled(self) -> bool:
        return bool(self.settings.get("allow_register", True))

    def set_registration(self, allow: bool) -> dict:
        self.settings["allow_register"] = bool(allow)
        self._save_settings()
        return {"ok": True, "allow_register": self.registration_enabled()}

    # ── 持久化 ──
    def _load_users(self):
        if self.users_path.exists():
            try:
                self.users = json.loads(self.users_path.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                self.users = []
        else:
            self.users = []
            # 内置一个管理员/教师账号
            self._seed_teacher()

    def _load_classes(self):
        if self.classes_path.exists():
            try:
                self.classes = json.loads(self.classes_path.read_text("utf-8"))
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                self.classes = []
        else:
            self.classes = []

    def _save_users(self):
        self.users_path.parent.mkdir(parents=True, exist_ok=True)
        self.users_path.write_text(json.dumps(self.users, ensure_ascii=False, indent=1), "utf-8")

    def _save_classes(self):
        self.classes_path.parent.mkdir(parents=True, exist_ok=True)
        self.classes_path.write_text(json.dumps(self.classes, ensure_ascii=False, indent=1), "utf-8")

    def _seed_teacher(self):
        salt = _new_salt()
        self.users.append({
            "username": "admin", "role": "teacher",
            "salt": salt.hex(), "hash": _hash_password("admin123", salt),
            "user_id": "", "name": "管理员", "classes": [], "created": "",
        })
        self._save_users()
        print("已创建内置教师账号 admin / admin123（请尽快修改）")

    # ── 数据集 U_ID 校验 ──
    def set_valid_user_ids(self, ids: set[str]):
        self._valid_user_ids = set(ids)

    def user_id_valid(self, uid: str) -> bool:
        return bool(self._valid_user_ids) and uid in self._valid_user_ids

    # ── 注册 / 登录 ──
    def register(self, username: str, password: str, role: str, uid: str = "", name: str = "") -> dict:
        username = (username or "").strip()
        if not username or len(username) < 2:
            return {"ok": False, "msg": "用户名至少 2 个字符"}
        if any(u["username"] == username for u in self.users):
            return {"ok": False, "msg": "用户名已存在"}
        role = role if role in ("student", "teacher") else "student"
        # 学生 U_ID 仅为自由标签：不再与训练数据集绑定/校验（数据集交互已从运行时剥离）
        if role == "student":
            uid = (uid or "").strip()
        if not password or len(password) < 6:
            return {"ok": False, "msg": "密码至少 6 位"}
        salt = _new_salt()
        self.users.append({
            "username": username, "role": role,
            "salt": salt.hex(), "hash": _hash_password(password, salt),
            "user_id": uid if role == "student" else "",
            "name": (name or "").strip() or username,
            "classes": [], "created": "",
        })
        self._save_users()
        return {"ok": True, "username": username, "role": role, "user_id": uid}

    def _phone_digest(self, phone: str) -> str:
        pepper = bytes.fromhex(self.settings["phone_pepper"])
        return hmac.new(pepper, phone.encode("utf-8"), hashlib.sha256).hexdigest()

    @staticmethod
    def _normalize_phone(phone: str) -> str:
        value = re.sub(r"[\s()-]", "", (phone or "").strip())
        if re.fullmatch(r"1[3-9]\d{9}", value):
            return "+86" + value
        return value

    def get_phone_user(self, phone: str) -> dict | None:
        phone = self._normalize_phone(phone)
        digest = self._phone_digest(phone)
        return next((dict(u) for u in self.users if u.get("phone_hash") == digest), None)

    def register_phone(self, phone: str, name: str, password: str, role: str) -> dict:
        with self._registration_lock:
            phone = self._normalize_phone(phone)
            if not re.fullmatch(r"1[3-9]\d{9}|\+[1-9]\d{7,14}", phone):
                return {"ok": False, "msg": "请输入有效手机号"}
            if len((name or "").strip()) > 80:
                return {"ok": False, "msg": "姓名不能超过 80 个字符"}
            if len(password or "") < 8:
                return {"ok": False, "msg": "密码至少 8 位"}
            if self.get_phone_user(phone):
                return {"ok": False, "msg": "该手机号已注册，请直接登录"}
            internal_id = "P_" + uuid.uuid4().hex
            result = self.register(internal_id, password, role, name=name)
            if not result.get("ok"):
                return result
            user = next(u for u in self.users if u["username"] == internal_id)
            user["phone_hash"] = self._phone_digest(phone)
            self._save_users()
            return {"ok": True, "username": internal_id, "name": user["name"], "role": role}

    def login_phone(self, phone: str, password: str) -> dict:
        phone = self._normalize_phone(phone)
        user = self.get_phone_user(phone)
        if not user:
            return {"ok": False, "msg": "手机号或密码错误"}
        salt = bytes.fromhex(user["salt"])
        if not hmac.compare_digest(_hash_password(password or "", salt), user["hash"]):
            return {"ok": False, "msg": "手机号或密码错误"}
        token = secrets.token_hex(24)
        self.sessions[token] = {"user": user["username"], "created": time.time()}
        self._save_sessions()
        return {"ok": True, "token": token, "username": user["username"],
                "role": user["role"], "user_id": user.get("user_id", ""), "name": user["name"]}

    def login(self, username: str, password: str) -> dict:
        u = self.get_user(username)
        if not u:
            return {"ok": False, "msg": "用户名不存在"}
        salt = bytes.fromhex(u["salt"])
        if not hmac.compare_digest(_hash_password(password, salt), u["hash"]):
            return {"ok": False, "msg": "密码错误"}
        token = secrets.token_hex(24)
        self.sessions[token] = {"user": username, "created": time.time()}
        self._save_sessions()
        return {"ok": True, "token": token, "username": username,
                "role": u["role"], "user_id": u["user_id"], "name": u["name"]}

    def get_user(self, username: str) -> dict | None:
        for u in self.users:
            if u["username"] == username:
                return dict(u)
        return None

    def current(self, token: str) -> dict | None:
        entry = self.sessions.get(token)
        if not entry:
            return None
        if isinstance(entry, str):
            username, created = entry, None
        else:
            username, created = entry.get("user"), entry.get("created")
        if not username:
            return None
        if created and time.time() - float(created) > SESSION_TTL:
            self.sessions.pop(token, None)
            self._save_sessions()
            return None
        return self.get_user(username)

    def logout(self, token: str):
        self.sessions.pop(token, None)
        self._save_sessions()

    def is_teacher(self, user: dict | None) -> bool:
        return bool(user) and user.get("role") in ("teacher", "admin")

    def change_password(self, username: str, old: str, new: str) -> dict:
        u = self.get_user(username)
        if not u:
            return {"ok": False, "msg": "用户不存在"}
        salt = bytes.fromhex(u["salt"])
        if not hmac.compare_digest(_hash_password(old, salt), u["hash"]):
            return {"ok": False, "msg": "原密码错误"}
        if len(new) < 6:
            return {"ok": False, "msg": "新密码至少 6 位"}
        nsalt = _new_salt()
        for x in self.users:
            if x["username"] == username:
                x["salt"] = nsalt.hex()
                x["hash"] = _hash_password(new, nsalt)
        self._save_users()
        return {"ok": True}

    # ── 班级 ──
    def create_class(self, teacher: str, name: str) -> dict:
        if self.get_user(teacher).get("role") != "teacher":
            return {"ok": False, "msg": "仅教师可创建班级"}
        cid = "C_" + uuid.uuid4().hex[:8]
        self.classes.append({"id": cid, "name": (name or "").strip() or cid,
                             "teacher": teacher, "students": [], "created": ""})
        self._save_classes()
        return {"ok": True, "class": self.classes[-1]}

    def list_classes(self) -> list[dict]:
        return [dict(c) for c in self.classes]

    def join_class(self, username: str, cid: str) -> dict:
        u = self.get_user(username)
        if not u or u["role"] != "student":
            return {"ok": False, "msg": "仅学生可加入班级"}
        for c in self.classes:
            if c["id"] == cid:
                if username not in c["students"]:
                    c["students"].append(username)
                    self._save_classes()
                return {"ok": True}
        return {"ok": False, "msg": f"未找到班级 {cid}"}

    def leave_class(self, username: str, cid: str) -> dict:
        for c in self.classes:
            if c["id"] == cid and username in c["students"]:
                c["students"].remove(username)
                self._save_classes()
                return {"ok": True}
        return {"ok": False, "msg": "未找到/不在该班"}

    def class_students(self, cid: str) -> list[dict]:
        for c in self.classes:
            if c["id"] == cid:
                return [self.get_user(s) for s in c["students"] if self.get_user(s)]
        return []

    def resolve_student(self, key: str):
        """按用户名（含邮箱）/ 姓名找学生，姓名重名时要求改用用户名。"""
        key = (key or "").strip()
        if not key:
            return None, "请输入学生账号或姓名"
        u = self.get_user(key)
        if u:
            if u.get("role") != "student":
                return None, "该账号不是学生"
            return u, ""
        matches = [x for x in self.users
                   if x.get("role") == "student" and (x.get("name") or "").strip() == key]
        if len(matches) == 1:
            return matches[0], ""
        if len(matches) > 1:
            return None, "存在多个同名账号，请改填用户名"
        return None, f"未找到学生 {key}"

    def add_class_student(self, cid: str, key: str) -> dict:
        c = next((c for c in self.classes if c["id"] == cid), None)
        if not c:
            return {"ok": False, "msg": "班级不存在"}
        u, msg = self.resolve_student(key)
        if not u:
            return {"ok": False, "msg": msg}
        username = u["username"]
        if username in c["students"]:
            return {"ok": True, "msg": "该学生已在本班", "student": {"username": username, "name": u.get("name") or username}}
        c["students"].append(username)
        self._save_classes()
        return {"ok": True, "student": {"username": username, "name": u.get("name") or username}}

    def remove_class_student(self, cid: str, key: str) -> dict:
        c = next((c for c in self.classes if c["id"] == cid), None)
        if not c:
            return {"ok": False, "msg": "班级不存在"}
        username = (key or "").strip()
        if username not in c["students"]:
            u, _ = self.resolve_student(username)
            username = u["username"] if u else username
        if username not in c["students"]:
            return {"ok": False, "msg": "该学生不在本班"}
        c["students"].remove(username)
        self._save_classes()
        return {"ok": True, "username": username}


if __name__ == "__main__":
    a = Auth()
    a.set_valid_user_ids({"U_1002476", "U_1"})
    print("valid U_1002476:", a.user_id_valid("U_1002476"))
    print("register:", a.register("stu1", "123456", "student", "U_1002476"))
    print("login:", a.login("stu1", "123456")["ok"])
