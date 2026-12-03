from types import SimpleNamespace

import pytest

from kt.lesson_gen import LessonGenerator, _coerce_page, _extract_json


def generator(monkeypatch, tmp_path, outputs):
    monkeypatch.setattr("kt.lesson_gen.GENERATED_DIR", tmp_path)
    responses = iter(outputs)
    class Client:
        def chat(self, *args, **kwargs):
            result = next(responses)
            if isinstance(result, Exception):
                raise result
            return result
    return LessonGenerator(SimpleNamespace(_client=lambda: Client()))


def draft(gen):
    return gen.draft_page({"title": "折射", "pages": [{"title": "观察"}]},
                          {"title": "观察", "blocks": ["paragraph"]}, 0, "光的折射")


def test_connection_failure_is_not_reported_as_structure_error(monkeypatch, tmp_path):
    gen = generator(monkeypatch, tmp_path, [RuntimeError("模型连接中断（TimeoutError）")] * 2)
    with pytest.raises(RuntimeError, match="模型请求失败.*TimeoutError"):
        draft(gen)


def test_http_error_is_not_retried_as_format_error(monkeypatch, tmp_path):
    gen = generator(monkeypatch, tmp_path, [RuntimeError("LLM HTTP 401: unauthorized")])
    with pytest.raises(RuntimeError, match="模型请求失败.*401"):
        draft(gen)


def test_malformed_response_retries_and_accepts_wrapped_page(monkeypatch, tmp_path):
    gen = generator(monkeypatch, tmp_path, ['{"blocks":["not a block"]}',
        '{"page":{"blocks":[{"type":"paragraph","text":"光从空气斜射入水中传播方向改变。"}]}}'])
    page = draft(gen)
    assert page["title"] == "观察"
    assert page["blocks"][0]["type"] == "paragraph"


def test_all_invalid_responses_report_structure_error(monkeypatch, tmp_path):
    gen = generator(monkeypatch, tmp_path, ['{"blocks":[]}', 'not json'])
    with pytest.raises(RuntimeError, match="未按结构返回"):
        draft(gen)


def test_json_extraction_ignores_trailing_prose_and_invalid_braces():
    assert _extract_json('说明 {不是JSON} ```json\n{"blocks":[]}\n``` 附注 {结束}') == {"blocks": []}
    assert _coerce_page({"blocks": [{"type": "unsupported"}]}) is None
