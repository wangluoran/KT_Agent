"""理理：课堂观察子智能体 + 语音对话教练。

职责：
- 观察学生当前可见内容（页面文字/题目/可选屏幕帧），决定是否开口；
- 答错时先安慰再讲错因；卡住时只给最小提示；翻页时用两三句话讲这一页；
- 语音对话时保持口语化、短句，不直接替学生写完整答案。

这里不依赖 AgentScope，避免每句话都建一个重 Agent；直接用模型客户端，
并把“是否该说话”做成可测试的冷却策略。
"""
from __future__ import annotations

import json
import re
import threading
import time
from collections import deque

from kt.voice import VoiceError, VoiceService

_PERSONA = (
    "你是「理理」，一个陪初中生学物理的卡通学习伙伴。你温暖、具体、不啰嗦。"
    "你的目标不是替学生做题，而是帮他自己迈出下一步。"
    "规则：先用一句话接住情绪或确认场景；再给一个可执行的小步骤；最多 3 句。"
    "不要使用 Markdown、标题、列表或表情符号。不要编造页面上没有的条件。"
    "看到屏幕内容时只谈与学习有关的信息；不要识别人名、账号或隐私。"
    "学生要直接答案时，可以给关键结论，但必须附一个自己检查的方法。"
)

_JSON_RULES = (
    "只输出一个 JSON 对象，不要代码块、不要解释。字段："
    '{"action":"silent|teach|hint|explain|comfort|coach|praise",'
    '"text":"要对学生说的话，口语化，最多 3 句",'
    '"emotion":"idle|listening|thinking|speaking|happy|comfort|point",'
    '"gesture":"none|wave|nod|point|think|cheer"}。'
    "如果现在不该打断学生，action 用 silent，text 为空。"
)


def _clean_text(text: str, limit: int = 260) -> str:
    s = str(text or "").strip()
    s = re.sub(r"```[\s\S]*?```", " ", s)
    s = re.sub(r"[*_`#>~]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[: limit - 1].rstrip("，。；、 ") + "…"
    return s


def _first_sentence(text: str, limit: int = 80) -> str:
    s = _clean_text(text, 400)
    if not s:
        return ""
    m = re.split(r"(?<=[。！？!?])", s)
    return (m[0] if m and m[0] else s)[:limit]


class CoachService:
    def __init__(self, agent, voice: VoiceService | None = None):
        self.agent = agent
        self.voice = voice or VoiceService()
        self._lock = threading.Lock()
        self._states: dict[str, dict] = {}

    def status(self) -> dict:
        return {
            "ok": True,
            "llm": self.agent._client() is not None or self.voice.configured,
            "voice": self.voice.status(),
            "persona": "理理",
        }

    def _llm(self, messages: list[dict], max_tokens: int, timeout: float) -> str:
        if self.voice.configured:
            try:
                return self.voice.chat_text(messages, max_tokens=max_tokens,
                                            timeout=timeout, enable_thinking=False)
            except VoiceError:
                pass
        client = self.agent._client()
        if client is None:
            return ""
        try:
            return client.chat(messages, temperature=0.45, max_tokens=max_tokens,
                               timeout=int(timeout), reasoning_effort="low",
                               enable_thinking=False) or ""
        except Exception:  # noqa: BLE001
            return ""

    # ── 对外：语音/文字对话 ──
    def chat(self, student_id: str, text: str, ctx: dict | None = None) -> dict:
        text = _clean_text(text, 500)
        if not text:
            return {"ok": False, "msg": "没有听到问题"}
        ctx = ctx or {}
        context = self._context_text(ctx)
        prompt = f"学生刚刚说：{text}\n\n当前学习场景：\n{context}\n\n请用 2-3 句口语回答。"
        reply = ""
        source = "fallback"
        try:
            reply = self._llm(
                [{"role": "system", "content": _PERSONA},
                 {"role": "user", "content": prompt}],
                max_tokens=1200, timeout=35,
            )
            if reply.strip():
                source = "llm"
        except Exception:  # noqa: BLE001
            reply = ""
        reply = _clean_text(reply) or self._fallback_chat(text, ctx)
        emotion = "comfort" if re.search(r"不会|卡|难|错|不懂|焦虑", text) else "speaking"
        return {
            "ok": True, "action": "coach", "text": reply, "emotion": emotion,
            "gesture": "nod", "speak": True, "source": source,
        }

    # ── 对外：心跳/事件观察 ──
    def observe(self, student_id: str, req: dict) -> dict:
        trigger = str(req.get("trigger") or "heartbeat").strip().lower()
        lesson_id = str(req.get("lesson_id") or "")
        page = int(req.get("page_index") or 0)
        view = str(req.get("view") or "")
        now = time.time()

        with self._lock:
            st = self._states.setdefault(student_id, {
                "last": {}, "pages": set(), "views": {}, "actions": deque(),
                "last_text": "",
            })
            while st["actions"] and now - st["actions"][0] > 600:
                st["actions"].popleft()

            if trigger == "page":
                key = f"{lesson_id}:{page}"
                if key in st["pages"] or now - st["last"].get("page", 0) < 8:
                    return self._silent("这一页已经讲过")
            elif trigger == "idle":
                if now - st["last"].get("idle", 0) < 45:
                    return self._silent("提示冷却中")
            elif trigger == "wrong":
                if now - st["last"].get("wrong", 0) < 10:
                    return self._silent("刚安慰过")
            elif trigger == "correct":
                if now - st["last"].get("correct", 0) < 90:
                    return self._silent("刚表扬过")
            elif trigger == "view":
                if now - st["views"].get(view, 0) < 75:
                    return self._silent("页面引导冷却中")
            elif trigger == "screen":
                if now - st["last"].get("screen", 0) < 25:
                    return self._silent("屏幕观察冷却中")

            if trigger not in ("ask", "wrong") and len(st["actions"]) >= 12:
                return self._silent("两分钟内已经说得够多了，先让学生自己试")

        # 屏幕帧：视觉子智能体先读一帧；失败不阻断文字观察
        screen_desc = ""
        if req.get("screen_image") and self.voice.configured:
            try:
                screen_desc = self.voice.describe_screen(str(req["screen_image"]))
            except VoiceError:
                screen_desc = ""

        context = self._context_text(req)
        if screen_desc:
            context += f"\n屏幕观察：{screen_desc}"
        prompt = f"""触发事件：{trigger}
学生当前场景：
{context}

请判断现在是否适合开口。规则：
- page：用 2-3 句讲清这一页的核心，结合页面上的词，不要照读，不要新增页面没有的结论。
- idle：学生卡住了，只给一个最小提示或一个追问，不要直接给答案。
- wrong：先安慰一句，再指出可能的错因，给一个自己检查的方法；不要羞辱，不要直接替学生写完整过程。
- correct：简短肯定，再给一个加深理解的小追问。
- view：教学生这个页面怎么用，步骤不超过 3 步。
- ask：学生主动叫理理，直接回应。
- screen：如果屏幕显示学生在学习且确实卡住，给一句提示；如果没看到学习内容，action=silent。
- heartbeat：通常 silent，除非明显需要帮助。
""" + _JSON_RULES

        result = None
        try:
            raw = self._llm(
                [{"role": "system", "content": _PERSONA},
                 {"role": "user", "content": prompt}],
                max_tokens=1800, timeout=40,
            )
            result = self._parse_json(raw)
        except Exception:  # noqa: BLE001
            result = None

        if not result:
            result = self._fallback_observe(trigger, req, screen_desc)
            source = "fallback"
        else:
            source = "llm"

        action = str(result.get("action") or "silent").strip().lower()
        text = _clean_text(result.get("text") or "")
        if action not in {"silent", "teach", "hint", "explain", "comfort", "coach", "praise"}:
            action = "coach"

        # 关键事件不允许被模型静默掉：模型沉默或空文本时退回本地策略
        if (action == "silent" or not text) and trigger in ("wrong", "page", "idle"):
            result = self._fallback_observe(trigger, req, screen_desc)
            action = str(result.get("action") or "hint").strip().lower()
            text = _clean_text(result.get("text") or "")
        if action == "silent" or not text:
            return self._silent("模型判断不打断")

        emotion = str(result.get("emotion") or "").strip().lower()
        if emotion not in {"idle", "listening", "thinking", "speaking", "happy", "comfort", "point"}:
            emotion = {"wrong": "comfort", "correct": "happy", "page": "point",
                       "idle": "thinking", "view": "speaking"}.get(trigger, "speaking")
        gesture = str(result.get("gesture") or "none").strip().lower()
        if gesture not in {"none", "wave", "nod", "point", "think", "cheer"}:
            gesture = "nod" if trigger == "wrong" else ("point" if trigger == "page" else "none")

        with self._lock:
            st = self._states.setdefault(student_id, {
                "last": {}, "pages": set(), "views": {}, "actions": deque(),
                "last_text": "",
            })
            st["last"][trigger] = now
            st["last_text"] = text
            st["actions"].append(now)
            if trigger == "page":
                st["pages"].add(f"{lesson_id}:{page}")
                if len(st["pages"]) > 200:
                    st["pages"] = set(list(st["pages"])[-120:])
            if trigger == "view":
                st["views"][view] = now

        return {
            "ok": True, "action": action, "text": text, "emotion": emotion,
            "gesture": gesture, "speak": True, "source": source,
            "screen": bool(screen_desc),
        }

    # ── 内部 ──
    def _context_text(self, ctx: dict) -> str:
        view = str(ctx.get("view") or "")
        title = str(ctx.get("page_title") or "")
        lesson = str(ctx.get("lesson_title") or "")
        visible = _clean_text(ctx.get("visible_text") or "", 1800)
        question = _clean_text(ctx.get("question") or "", 500)
        options = ctx.get("options") or []
        selected = str(ctx.get("selected") or "")
        answer = str(ctx.get("answer") or "")
        explain = _clean_text(ctx.get("explain") or "", 500)
        idle = ctx.get("idle_seconds") or 0
        parts = [f"页面：{view or '未知'}"]
        if lesson:
            parts.append(f"课节：{lesson}")
        if title:
            parts.append(f"当前页：{title}")
        if idle:
            parts.append(f"学生在这道题上停留：{int(idle)} 秒")
        if question:
            parts.append(f"题目：{question}")
        if options:
            parts.append("选项：" + "；".join(str(x)[:100] for x in options[:8]))
        if selected:
            parts.append(f"学生选择：{selected}")
        if answer:
            parts.append(f"正确答案：{answer}")
        if explain:
            parts.append(f"系统解析：{explain}")
        if visible:
            parts.append("可见内容：" + visible)
        return "\n".join(parts)[:3200]

    @staticmethod
    def _parse_json(raw: str) -> dict | None:
        s = str(raw or "").strip()
        if not s:
            return None
        s = re.sub(r"^```(?:json)?", "", s).strip()
        s = re.sub(r"```$", "", s).strip()
        i, j = s.find("{"), s.rfind("}")
        if i < 0 or j <= i:
            return None
        try:
            obj = json.loads(s[i:j + 1])
        except (ValueError, TypeError):
            return None
        return obj if isinstance(obj, dict) else None

    @staticmethod
    def _silent(reason: str) -> dict:
        return {"ok": True, "action": "silent", "text": "", "speak": False, "reason": reason}

    def _fallback_chat(self, text: str, ctx: dict) -> str:
        if re.search(r"怎么学|如何学|学习方法", text):
            return "先别急着刷题。先看一小节，合上页面用自己的话讲一遍，再去做两道题；卡住的地方记下来，我们只攻那一个点。"
        if re.search(r"不会|卡|难|不懂", text):
            return "卡住很正常，说明你正在碰到真正的难点。先告诉我：你是读不懂题意，还是不知道怎么列式？我们从最小的一步开始。"
        return "我在。把题目或你卡住的那一步发给我，我们先找一个能马上动手的小步骤。"

    def _fallback_observe(self, trigger: str, req: dict, screen: str = "") -> dict:
        title = _clean_text(req.get("page_title") or "", 60)
        visible = _clean_text(req.get("visible_text") or "", 500)
        question = _clean_text(req.get("question") or "", 200)
        selected = str(req.get("selected") or "")
        answer = str(req.get("answer") or "")
        options = req.get("options") or []
        explain = _clean_text(req.get("explain") or "", 300)
        view = str(req.get("view") or "")

        if trigger == "wrong":
            chosen = self._option_label(selected, options)
            right = self._option_label(answer, options)
            msg = "没关系，做错题正好暴露了卡点。"
            if chosen and right:
                msg += f"你选的是 {chosen}，正确答案是 {right}。先比较这两个选项差在哪个条件。"
            elif explain:
                msg += f"先看这一步：{_first_sentence(explain, 100)}"
            else:
                msg += "先把题目问的对象和已知条件各写一行，再判断该用哪条规律。"
            return {"action": "explain", "text": msg, "emotion": "comfort", "gesture": "nod"}
        if trigger == "idle":
            if question:
                return {"action": "hint", "text": "先停一下，不用急着算。把题目里的已知量和要求的量各写一行，再找它们之间的物理关系。",
                        "emotion": "thinking", "gesture": "think"}
            return {"action": "hint", "text": "先别急着翻页。用一句话说说这一页在讲什么；说不出来，就回到标题和第一段。",
                    "emotion": "thinking", "gesture": "think"}
        if trigger == "page":
            core = _first_sentence(visible, 90)
            if core:
                return {"action": "teach", "text": f"这一页先抓一个核心：{core} 看完试着用自己的话讲一遍，再翻页。",
                        "emotion": "point", "gesture": "point"}
            return {"action": "teach", "text": f"这一页讲「{title or '新内容'}」。先看标题和第一段，抓住一个核心词，再往后看例子。",
                    "emotion": "point", "gesture": "point"}
        if trigger == "correct":
            return {"action": "praise", "text": "这次判断对了。再想一步：如果把条件反过来，结论还成立吗？",
                    "emotion": "happy", "gesture": "cheer"}
        if trigger == "view":
            guides = {
                "home": "先点「继续学习」进入上次的课；想问题就写在输入框里，或者直接按住麦克风叫我。",
                "levels": "左边选一个知识点，先做题；卡住超过一会儿我会给提示，答错我会陪你复盘。",
                "tutor": "把题目或卡住的步骤写下来发给我；也可以拍照，我会先给下一步，不直接替你写答案。",
                "mine": "这里看掌握估计、错题和课程管理。掌握估计是模型估计，不是考试结论。",
                "lesson": "先读这页标题和第一段，再翻页；页面里的题先自己选，我会在你卡住时出声。",
            }
            return {"action": "coach", "text": guides.get(view, "先告诉我你现在想做什么，我陪你一步一步来。"),
                    "emotion": "speaking", "gesture": "wave"}
        if trigger == "screen":
            if screen:
                return {"action": "coach", "text": f"我看到你在学习。先抓住眼前这一步：{_first_sentence(screen, 80)}",
                        "emotion": "speaking", "gesture": "point"}
            return self._silent("屏幕里没有明显需要打断的内容")
        return self._silent("没有需要主动说的内容")

    @staticmethod
    def _option_label(key: str, options: list) -> str:
        if not key:
            return ""
        k = str(key).strip()
        if len(k) == 1 and "ABCDEFGH".find(k.upper()) >= 0:
            idx = "ABCDEFGH".find(k.upper())
            if idx < len(options):
                return f"{k.upper()}. {options[idx]}"
        return k
