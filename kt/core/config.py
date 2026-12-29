"""多提供商模型配置：让用户在 UI 里配置 Provider / Base URL / API Key / 模型名。

Key 存到应用自己的 data/model_config.json（项目内），可用内存缓存；绝不写明文到代码。
本模块同时提供 OpenAI 兼容 chat completions 客户端（Python 标准库 urllib，零第三方依赖），
因而对 OpenAI / DeepSeek / SiliconFlow / OpenRouter / 自定义端点均适用。
"""
from __future__ import annotations

import http.client
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from kt.storage import StatePath as Path
from kt.storage import StorageUnavailable

from kt.paths import PROJECT_ROOT

CONFIG_PATH = PROJECT_ROOT / "data" / "model_config.json"
ENV_PATH = PROJECT_ROOT / ".env"


def _host_is_local(base_url: str) -> bool:
    """判断端点是否为本地/内网（此类端点通常无需 API Key，如 vLLM/Ollama）。"""
    import ipaddress
    try:
        host = (urllib.parse.urlparse(base_url or "").hostname or "").strip()
    except StorageUnavailable:
        raise
    except Exception:  # noqa: BLE001
        return False
    if not host:
        return False
    if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback
    except ValueError:
        return host.endswith(".local")


@dataclass
class ModelConfig:
    provider: str = "openai"        # openai / deepseek / anthropic / gemini / siliconflow / custom
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    model: str = "gpt-4o-mini"
    client_type: str = "openai"     # openai 兼容端点
    temperature: float = 0.7
    enabled: bool = True
    # ── 嵌入（向量）配置：独立于对话模型 ──
    emb_base_url: str = "https://api.siliconflow.cn/v1"
    emb_api_key: str = ""
    emb_model: str = "BAAI/bge-m3"
    emb_enabled: bool = False
    rerank_url: str = ""
    rerank_api_key: str = field(default="", repr=False)
    rerank_model: str = "Qwen/Qwen3-Reranker-0.6B"


class ConfigStore:
    """持久化 + 运行时缓存模型配置。"""

    def __init__(self, path: Path = CONFIG_PATH):
        self.path = Path(path)
        self.data: ModelConfig = ModelConfig()
        self._load()
        self._load_env()

    def _load(self):
        if self.path.exists():
            raw = json.loads(self.path.read_text("utf-8"))
            for k, v in raw.items():
                if hasattr(self.data, k):
                    setattr(self.data, k, v)

    def _load_env(self):
        """从项目 .env 读取配置（机密字段如 EMB_API_KEY 优先取环境变量，其次取 .env）。

        .env 是应用自己的本地配置，承载对话/嵌入的 base_url、model 与 api_key。
        不把 key 写入 model_config.json（那里的 key 字段仍走运行时 set_key/set_emb_key）。
        """
        env: dict[str, str] = {}
        lines = ENV_PATH.read_text("utf-8", errors="ignore").splitlines() if ENV_PATH.exists() else []
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
        if env.get("EMB_API_KEY"):
            self.data.emb_api_key = os.environ.get("EMB_API_KEY") or env["EMB_API_KEY"]
            self.data.emb_enabled = True
        if env.get("EMB_BASE_URL"):
            self.data.emb_base_url = env["EMB_BASE_URL"]
        if env.get("EMB_MODEL"):
            self.data.emb_model = env["EMB_MODEL"]
        if env.get("BASE_URL"):
            self.data.base_url = env["BASE_URL"]
        if env.get("MODEL"):
            self.data.model = env["MODEL"]
        # 对话 key：支持从 .env 持久化（优先环境变量），避免重启后丢失
        chat_key = env.get("API_KEY") or env.get("CHAT_API_KEY") or env.get("OPENAI_API_KEY")
        if chat_key:
            self.data.api_key = os.environ.get("API_KEY") or chat_key
        rerank_url = os.environ.get("ELM_RERANK_URL", env.get("ELM_RERANK_URL"))
        if rerank_url is None:
            self.data.rerank_url = self.data.rerank_url or (
                "https://api.siliconflow.cn/v1/rerank" if env.get("SILICONFLOW_API_KEY")
                or os.environ.get("SILICONFLOW_API_KEY") else ""
            )
        else:
            self.data.rerank_url = rerank_url
        self.data.rerank_api_key = os.environ.get("ELM_RERANK_API_KEY", env.get("ELM_RERANK_API_KEY", ""))
        if self.data.rerank_url.rstrip("/") == "https://api.siliconflow.cn/v1/rerank":
            self.data.rerank_api_key = self.data.rerank_api_key or (
                os.environ.get("SILICONFLOW_API_KEY") or env.get("SILICONFLOW_API_KEY", "")
            )
        self.data.rerank_model = os.environ.get(
            "ELM_RERANK_MODEL", env.get("ELM_RERANK_MODEL", self.data.rerank_model)
        )

    def save(self, cfg: dict) -> ModelConfig:
        for k, v in cfg.items():
            if hasattr(self.data, k):
                setattr(self.data, k, v)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({
            "provider": self.data.provider, "base_url": self.data.base_url,
            "model": self.data.model, "client_type": self.data.client_type,
            "temperature": self.data.temperature, "enabled": self.data.enabled,
            "emb_base_url": self.data.emb_base_url, "emb_model": self.data.emb_model,
            "emb_enabled": self.data.emb_enabled,
            # api_key / emb_api_key 不落盘；见 set_key / set_emb_key 说明
        }, ensure_ascii=False, indent=1), "utf-8")
        return self.data

    def set_key(self, key: str):
        """运行时设置对话 key：内存生效 + 持久化到 .env（gitignored），重启不丢。"""
        self.data.api_key = key
        self._write_env({"API_KEY": key})

    def set_emb_key(self, key: str):
        """运行时设置嵌入 key：内存生效 + 持久化到 .env，重启不丢。"""
        self.data.emb_api_key = key
        self._write_env({"EMB_API_KEY": key})

    def _write_env(self, updates: dict[str, str]) -> None:
        """把键值写入 .env（保留其它行，存在则更新，不存在则追加）。绝不写入 model_config.json。"""
        if not updates:
            return
        lines: list[str] = []
        if ENV_PATH.exists():
            lines = ENV_PATH.read_text("utf-8", errors="ignore").splitlines()
        seen: set[str] = set()
        out: list[str] = []
        for line in lines:
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k = s.split("=", 1)[0].strip()
                if k in updates:
                    out.append(f"{k}={updates[k]}")
                    seen.add(k)
                    continue
            out.append(line)
        for k, v in updates.items():
            if k not in seen:
                out.append(f"{k}={v}")
        try:
            ENV_PATH.write_text("\n".join(out) + "\n", "utf-8")
        except StorageUnavailable:
            raise
        except Exception:  # noqa: BLE001
            pass

    def configured(self) -> bool:
        # 无 key 时仅内网/本地 OpenAI 兼容端点视为可用（如 vLLM）；公网端点无 key 视为未配置。
        if not self.data.enabled:
            return False
        if self.data.api_key:
            return True
        return _host_is_local(self.data.base_url)

    def emb_ready(self) -> bool:
        if not self.data.emb_enabled:
            return False
        if self.data.emb_api_key:
            return True
        # 允许无 key 的内网 embedding 端点
        return self.data.emb_base_url != "https://api.siliconflow.cn/v1"

    def public(self) -> dict:
        """给前端看的安全配置（不含 key）。"""
        return {
            "provider": self.data.provider, "base_url": self.data.base_url,
            "model": self.data.model, "client_type": self.data.client_type,
            "temperature": self.data.temperature, "enabled": self.data.enabled,
            "configured": self.configured(),
            "emb_base_url": self.data.emb_base_url, "emb_model": self.data.emb_model,
            "emb_enabled": self.data.emb_enabled, "emb_ready": self.emb_ready(),
        }


class LLMClient:
    """最小 OpenAI 兼容 chat completions 客户端（含流式 SSE）。"""

    def __init__(self, cfg: ModelConfig):
        self.cfg = cfg

    def _url(self) -> str:
        base = self.cfg.base_url.rstrip("/")
        return base + "/chat/completions"

    def _headers(self):
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.cfg.api_key}",
        }

    def _payload(self, messages, stream=False, response_format=None, temperature=None):
        p = {
            "model": self.cfg.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.cfg.temperature,
            "stream": stream,
        }
        if response_format:
            p["response_format"] = response_format
        return p

    def chat(self, messages, temperature=None, response_format=None, max_tokens: int | None = None,
             timeout: int = 30, reasoning_effort: str | None = None,
             enable_thinking: bool | None = None) -> str:
        """非流式调用兼容层：服务端禁用非流式时，内部走 SSE 聚合。

        该供应商分组要求 stream=true；这里把 chat_stream 的 delta 拼成完整文本，
        调用方仍然拿到普通字符串。
        """
        parts = []
        try:
            for chunk in self.chat_stream(
                    messages, temperature=temperature,
                    response_format=response_format, max_tokens=max_tokens,
                    timeout=timeout, reasoning_effort=reasoning_effort,
                    enable_thinking=enable_thinking):
                parts.append(chunk)
        except RuntimeError:
            raise
        except StorageUnavailable:
            raise
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"模型流式请求失败（{type(e).__name__}）") from e
        text = "".join(parts).replace("\ufeff", "").strip()
        if not text:
            # A few OpenAI-compatible gateways accept the SSE request but send
            # an empty stream. Retry once through ordinary JSON completion so
            # a proxy's broken streaming path does not block lesson review.
            try:
                text = self._chat_non_stream(
                    messages, temperature=temperature, response_format=response_format,
                    max_tokens=max_tokens, timeout=timeout,
                    reasoning_effort=reasoning_effort, enable_thinking=enable_thinking,
                ).strip()
            except StorageUnavailable:
                raise
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(f"模型流式响应为空，普通请求重试失败：{str(exc)[:180]}") from exc
        if not text:
            raise RuntimeError("模型流式与普通请求均未返回正文")
        return text

    def _chat_non_stream(self, messages, temperature=None, response_format=None,
                         max_tokens: int | None = None, timeout: int = 30,
                         reasoning_effort: str | None = None,
                         enable_thinking: bool | None = None) -> str:
        payload = self._payload(messages, stream=False, response_format=response_format,
                                temperature=temperature)
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if reasoning_effort:
            payload["reasoning_effort"] = reasoning_effort
        if enable_thinking is not None:
            payload["enable_thinking"] = enable_thinking
        req = urllib.request.Request(
            self._url(), data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(), method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:240]
            raise RuntimeError(f"LLM HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"普通请求连接失败（{type(exc).__name__}）") from exc
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError("普通请求返回的不是 JSON") from exc
        text = self._response_text(obj).strip()
        if not text:
            choices = obj.get("choices") if isinstance(obj, dict) else None
            finish = (choices[0].get("finish_reason") if choices and isinstance(choices[0], dict)
                      else "unknown")
            raise RuntimeError(f"普通请求也没有正文（finish_reason={finish or 'unknown'}）")
        return text

    def chat_stream(self, messages, temperature=None, response_format=None,
                    max_tokens: int | None = None, timeout: int = 180,
                    reasoning_effort: str | None = None,
                    enable_thinking: bool | None = None):
        """流式：yield 文本增量。使用 http.client，避免 urllib 被网关断流。"""
        payload = self._payload(messages, stream=True, temperature=temperature,
                                response_format=response_format)
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if reasoning_effort:
            payload["reasoning_effort"] = reasoning_effort
        if enable_thinking is not None:
            payload["enable_thinking"] = enable_thinking
        body = json.dumps(payload).encode("utf-8")
        u = urllib.parse.urlsplit(self._url())
        host, port = u.hostname, u.port or (443 if u.scheme == "https" else 80)
        path = u.path + (("?" + u.query) if u.query else "")
        headers = {
            "Host": f"{host}:{port}",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.cfg.api_key}",
            "Accept": "text/event-stream",
            "Content-Length": str(len(body)),
        }
        cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
        conn = cls(host, port, timeout=timeout,
                   context=ssl.create_default_context()) if u.scheme == "https" else cls(host, port, timeout=timeout)
        try:
            conn.request("POST", path, body=body, headers=headers)
            resp = conn.getresponse()
            if resp.status >= 400:
                detail = resp.read().decode("utf-8", "ignore")[:300]
                raise RuntimeError(f"LLM HTTP {resp.status}: {detail}")
            buf = ""
            deadline = time.monotonic() + max(1, int(timeout))
            for raw in resp:
                if time.monotonic() > deadline:
                    raise RuntimeError("模型响应超时")
                text = raw.decode("utf-8", "ignore")
                buf += text
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    line = line.strip()
                    data = line[5:].strip() if line.startswith("data:") else line
                    if data == "[DONE]":
                        return
                    try:
                        obj = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    content = self._response_text(obj)
                    if content:
                        yield content
            # Some OpenAI-compatible gateways ignore stream=true and return one
            # regular JSON completion. Parse the final unterminated line too.
            tail = buf.strip()
            if tail:
                if tail.startswith("data:"):
                    tail = tail[5:].strip()
                if tail != "[DONE]":
                    try:
                        content = self._response_text(json.loads(tail))
                    except (json.JSONDecodeError, TypeError, ValueError):
                        content = ""
                    if content:
                        yield content
            resp.close()
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as e:
            raise RuntimeError(f"模型连接中断（{type(e).__name__}），请稍后重试") from e
        finally:
            try:
                conn.close()
            except StorageUnavailable:
                raise
            except Exception:  # noqa: BLE001
                pass

    @staticmethod
    def _response_text(obj) -> str:
        """Extract text from common OpenAI-compatible stream and JSON shapes."""
        if not isinstance(obj, dict):
            return ""
        choices = obj.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            return ""
        choice = choices[0]
        payload = choice.get("delta") or choice.get("message") or {}
        if isinstance(payload, str):
            return payload
        if not isinstance(payload, dict):
            return ""
        content = payload.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "".join(str(part.get("text") or "") for part in content
                           if isinstance(part, dict))
        return str(payload.get("text") or "")


if __name__ == "__main__":
    store = ConfigStore()
    print("public:", store.public())
    print("configured:", store.configured())
