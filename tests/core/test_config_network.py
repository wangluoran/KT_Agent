"""LLM 网络错误应转为可展示的 RuntimeError，而不是 500/SSL 栈。"""
from __future__ import annotations

import ssl
import json
import urllib.error

import pytest

from kt.core.config import LLMClient, ModelConfig


def test_chat_ssl_eof_is_wrapped(monkeypatch):
    client = LLMClient(ModelConfig(base_url="https://example.invalid/v1", api_key="x", model="m"))

    def boom(*a, **k):
        raise urllib.error.URLError(ssl.SSLEOFError(8, "EOF occurred"))

    monkeypatch.setattr("kt.core.config.urllib.request.urlopen", boom)
    with pytest.raises(RuntimeError, match="模型连接中断"):
        client.chat([{"role": "user", "content": "hi"}])


def test_chat_stream_ssl_eof_is_wrapped(monkeypatch):
    client = LLMClient(ModelConfig(base_url="https://example.invalid/v1", api_key="x", model="m"))

    def boom(*a, **k):
        raise urllib.error.URLError(ssl.SSLEOFError(8, "EOF occurred"))

    monkeypatch.setattr("kt.core.config.urllib.request.urlopen", boom)
    with pytest.raises(RuntimeError, match="模型连接中断"):
        list(client.chat_stream([{"role": "user", "content": "hi"}]))
from kt.core.config import LLMClient


def test_llm_response_parser_accepts_stream_and_non_stream_shapes():
    assert LLMClient._response_text({"choices": [{"delta": {"content": "hello"}}]}) == "hello"
    assert LLMClient._response_text({"choices": [{"message": {"content": "hello"}}]}) == "hello"
    assert LLMClient._response_text({"choices": [{"message": {"content": [
        {"type": "text", "text": "hello"}, {"type": "text", "text": " world"}
    ]}}]}) == "hello world"


def test_chat_retries_empty_sse_as_non_stream_json(monkeypatch):
    client = LLMClient(ModelConfig(base_url="https://example.invalid/v1", api_key="x", model="m"))
    monkeypatch.setattr(client, "chat_stream", lambda *a, **k: iter(()))

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"choices":[{"message":{"content":"{\\"issues\\":[]}"}}]}'

    def urlopen(req, timeout):
        sent = json.loads(req.data)
        assert sent["stream"] is False
        return Response()

    monkeypatch.setattr("kt.core.config.urllib.request.urlopen", urlopen)
    assert client.chat([{"role": "user", "content": "review"}]) == '{"issues":[]}'


def test_chat_reports_when_stream_and_json_completion_are_both_empty(monkeypatch):
    client = LLMClient(ModelConfig(base_url="https://example.invalid/v1", api_key="x", model="m"))
    monkeypatch.setattr(client, "chat_stream", lambda *a, **k: iter(()))

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"choices":[{"message":{"content":""},"finish_reason":"length"}]}'

    monkeypatch.setattr("kt.core.config.urllib.request.urlopen", lambda *a, **k: Response())
    with pytest.raises(RuntimeError, match="finish_reason=length"):
        client.chat([{"role": "user", "content": "review"}])

