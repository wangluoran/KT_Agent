"""语音与视觉代理：SiliconFlow ASR / TTS / 视觉模型。

密钥只从项目 .env 读取，不下发前端、不写日志、不拼进错误信息。
"""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import httpx

from kt.paths import PROJECT_ROOT

ENV_PATH = PROJECT_ROOT / ".env"


class VoiceError(RuntimeError):
    """语音/视觉服务失败；message 可安全返回给前端。"""


def _read_env() -> dict[str, str]:
    env: dict[str, str] = {}
    if not ENV_PATH.exists():
        return env
    for line in ENV_PATH.read_text("utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def _clean_for_speech(text: str, limit: int = 800) -> str:
    s = str(text or "").strip()
    s = re.sub(r"```[\s\S]*?```", " ", s)
    s = re.sub(r"[*_`#>~]", "", s)
    s = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[: limit - 1].rstrip("，。；、 ") + "…"
    return s


VOICE_PRESETS = (
    ("anna", "女声 · 稳重", "female"),
    ("claire", "女声 · 温柔", "female"),
    ("alex", "男声 · 稳重", "male"),
    ("benjamin", "男声 · 低沉", "male"),
)


class VoiceService:
    def __init__(self):
        env = _read_env()
        self.api_key = env.get("SILICONFLOW_API_KEY", "").strip()
        self.base_url = (env.get("SILICONFLOW_BASE_URL")
                         or "https://api.siliconflow.cn/v1").rstrip("/")
        self.asr_model = env.get("ASR_MODEL") or "FunAudioLLM/SenseVoiceSmall"
        self.tts_model = env.get("TTS_MODEL") or "fnlp/MOSS-TTSD-v0.5"
        self.tts_voice = env.get("TTS_VOICE") or "fnlp/MOSS-TTSD-v0.5:alex"
        self.vision_model = env.get("VISION_MODEL") or "Qwen/Qwen3-VL-8B-Instruct"
        self.coach_model = env.get("COACH_MODEL") or "Qwen/Qwen3-8B"

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def voices(self) -> list[dict]:
        return [
            {"id": f"{self.tts_model}:{key}", "key": key, "label": label, "gender": gender}
            for key, label, gender in VOICE_PRESETS
        ]

    def _resolve_voice(self, voice: str = "") -> str:
        v = (voice or self.tts_voice).strip()
        if v and ":" not in v:
            v = f"{self.tts_model}:{v}"
        allowed = {x["id"] for x in self.voices()}
        return v if v in allowed else self.tts_voice

    def status(self) -> dict:
        return {
            "configured": self.configured,
            "asr_model": self.asr_model,
            "tts_model": self.tts_model,
            "tts_voice": self.tts_voice,
            "voices": self.voices(),
            "vision_model": self.vision_model,
            "vision_configured": bool(self.api_key and self.vision_model),
            "coach_model": self.coach_model,
        }

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise VoiceError("语音服务未配置：请在 .env 中设置 SILICONFLOW_API_KEY")
        return {"Authorization": f"Bearer {self.api_key}"}

    def transcribe(self, data: bytes, filename: str = "voice.webm",
                   content_type: str = "audio/webm") -> str:
        if not data:
            raise VoiceError("没有收到录音")
        if len(data) > 12 * 1024 * 1024:
            raise VoiceError("录音超过 12MB，请缩短后再试")
        try:
            with httpx.Client(timeout=90.0) as client:
                r = client.post(
                    self.base_url + "/audio/transcriptions",
                    headers=self._headers(),
                    data={"model": self.asr_model},
                    files={"file": (filename or "voice.webm", data,
                                    content_type or "audio/webm")},
                )
        except httpx.HTTPError as e:
            raise VoiceError(f"语音识别连接失败：{type(e).__name__}") from e
        if r.status_code >= 400:
            raise VoiceError(f"语音识别失败（HTTP {r.status_code}）")
        try:
            obj = r.json()
        except ValueError as e:
            raise VoiceError("语音识别返回格式异常") from e
        text = str(obj.get("text") or "").strip()
        if not text:
            raise VoiceError("没有识别到说话内容，请靠近麦克风再试一次")
        return text

    def speak(self, text: str, voice: str = "") -> bytes:
        say = _clean_for_speech(text)
        if not say:
            raise VoiceError("没有可朗读的文字")
        payload = {
            "model": self.tts_model,
            "input": say,
            "voice": self._resolve_voice(voice),
            "response_format": "mp3",
        }
        try:
            with httpx.Client(timeout=90.0) as client:
                r = client.post(
                    self.base_url + "/audio/speech",
                    headers={**self._headers(), "Content-Type": "application/json"},
                    content=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                )
        except httpx.HTTPError as e:
            raise VoiceError(f"语音合成连接失败：{type(e).__name__}") from e
        if r.status_code >= 400:
            raise VoiceError(f"语音合成失败（HTTP {r.status_code}）")
        if not r.content:
            raise VoiceError("语音合成没有返回音频")
        return r.content

    def chat_text(self, messages: list[dict], model: str = "", max_tokens: int = 1200,
                  temperature: float = 0.5, timeout: float = 30.0,
                  enable_thinking: bool = False) -> str:
        """SiliconFlow 文本推理；用于理理的短对话和观察决策。"""
        if not self.configured:
            raise VoiceError("语言模型未配置")
        payload = {
            "model": (model or self.coach_model).strip(),
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "enable_thinking": bool(enable_thinking),
        }
        try:
            with httpx.Client(timeout=timeout) as client:
                r = client.post(
                    self.base_url + "/chat/completions",
                    headers={**self._headers(), "Content-Type": "application/json"},
                    content=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                )
        except httpx.HTTPError as e:
            raise VoiceError(f"语言模型连接失败：{type(e).__name__}") from e
        if r.status_code >= 400:
            raise VoiceError(f"语言模型失败（HTTP {r.status_code}）")
        try:
            obj = r.json()
            content = obj["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise VoiceError("语言模型返回格式异常") from e
        out = str(content or "").strip()
        if not out:
            raise VoiceError("语言模型没有返回内容")
        return out

    def describe_screen(self, image_data_url: str, prompt: str = "") -> str:
        """用视觉模型读一帧屏幕；只返回与学习有关的简短描述。"""
        if not self.configured:
            raise VoiceError("视觉观察未配置")
        img = str(image_data_url or "").strip()
        if not img.startswith("data:image/"):
            raise VoiceError("屏幕帧格式不正确")
        if len(img) > 4 * 1024 * 1024:
            raise VoiceError("屏幕帧过大")
        ask = prompt or (
            "你在观察一个初中生学习物理的屏幕。用 1-2 句中文描述：学生当前在做什么、"
            "屏幕上与物理学习有关的关键内容、是否像卡住了。不要识别人名、账号或其他隐私；"
            "如果画面与学习无关，只回答“未看到学习内容”。"
        )
        payload = {
            "model": self.vision_model,
            "messages": [
                {"role": "system", "content": "你是课堂观察子智能体，只描述与学习有关的信息，不评价隐私。"},
                {"role": "user", "content": [
                    {"type": "text", "text": ask},
                    {"type": "image_url", "image_url": {"url": img}},
                ]},
            ],
            "temperature": 0.2,
            "max_tokens": 260,
        }
        try:
            with httpx.Client(timeout=60.0) as client:
                r = client.post(
                    self.base_url + "/chat/completions",
                    headers={**self._headers(), "Content-Type": "application/json"},
                    content=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                )
        except httpx.HTTPError as e:
            raise VoiceError(f"视觉观察连接失败：{type(e).__name__}") from e
        if r.status_code >= 400:
            raise VoiceError(f"视觉观察失败（HTTP {r.status_code}）")
        try:
            obj = r.json()
            content = obj["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise VoiceError("视觉观察返回格式异常") from e
        return str(content or "").strip()


def image_bytes_to_data_url(data: bytes, mime: str = "image/jpeg") -> str:
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
