import math
import xml.etree.ElementTree as ET

import pytest

from kt.lesson_gen import clean_block
from kt.refraction import geometry, render
from kt.runtime import _compact_lesson, GenerationRuntime


@pytest.mark.parametrize("direction", ["air_to_water", "water_to_air"])
def test_refraction_has_correct_geometry_and_visible_labels(direction):
    spec = {"direction": direction, "angle": 40}
    g = geometry(spec)
    assert math.isclose(g["n1"] * math.sin(math.radians(g["incident_angle"])),
                        g["n2"] * math.sin(math.radians(g["refracted_angle"])))
    assert (g["refracted_angle"] < g["incident_angle"]) == (direction == "air_to_water")
    root = ET.fromstring(render(spec))
    normal = next(e for e in root.iter() if e.get("aria-label") == "法线")
    assert normal.get("stroke-dasharray")
    assert normal.get("marker-end") is None
    labels = "".join(root.itertext())
    assert all(label in labels for label in ("空气", "水", "入射光线", "折射光线", "i=", "r="))


def test_review_keeps_rendered_figure_and_illustration_geometry():
    block = clean_block({"type": "figure", "skill": "optics.refraction",
                         "params": {"direction": "water_to_air", "angle": 40}, "caption": "水进入空气"})
    shape = {"s": "ray", "x1": 10, "y1": 20, "x2": 50, "y2": 60, "label": "入射光线"}
    lesson = {"pages": [{"blocks": [block, {"type": "illustration", "shapes": [shape]}]}]}
    output = _compact_lesson(lesson)["pages"][0]["blocks"]
    assert output[0]["caption"] == "水进入空气"
    assert output[0]["svg"] == block["svg"]
    assert output[0]["spec"]["direction"] == "water_to_air"
    assert output[1]["shapes"] == [shape]


def test_real_review_request_includes_figure_source():
    from types import SimpleNamespace
    block = clean_block({"type": "figure", "skill": "optics.refraction", "caption": "空气进入水"})
    class Client:
        def chat(self, messages, **kwargs):
            assert kwargs["timeout"] == 60
            assert "<svg" in messages[1]["content"]
            assert "空气进入水" in messages[1]["content"]
            assert "optics.refraction" in messages[1]["content"]
            return '{"issues":[]}'
    runtime = GenerationRuntime.__new__(GenerationRuntime)
    runtime.agent = SimpleNamespace(_client=lambda: Client())
    assert runtime._llm_review({"level": 1, "pages": [{"blocks": [block]}]}) == ([], "")


def test_lesson_review_does_not_repeat_identical_failed_call_internally():
    from types import SimpleNamespace

    class Client:
        calls = 0

        def chat(self, messages, **kwargs):
            self.calls += 1
            raise RuntimeError("模型未返回内容")

    client = Client()
    runtime = GenerationRuntime.__new__(GenerationRuntime)
    runtime.agent = SimpleNamespace(_client=lambda: client)
    issues,error = runtime._llm_review({"level": 1, "pages": []})
    assert issues == [] and '模型未返回内容' in error
    assert client.calls == 1


def test_large_review_is_batched_with_original_page_numbers():
    import json
    from types import SimpleNamespace
    requests=[]
    class Client:
        def chat(self,messages,**kwargs):
            requests.append(messages[1]['content'])
            page=len(requests)
            return json.dumps({'issues':[{'page':page,'block':1,'severity':'warn','reason':'check'}]})
    runtime=GenerationRuntime.__new__(GenerationRuntime)
    runtime.agent=SimpleNamespace(_client=lambda:Client())
    lesson={'pages':[{'blocks':[{'type':'figure','svg':'<svg>'+('x'*10000)+'</svg>'}]} for _ in range(3)]}
    issues,error=runtime._llm_review(lesson)
    assert not error and len(requests)==3
    assert [issue['page_index'] for issue in issues]==[0,1,2]
    assert all('<svg>' in request for request in requests)


def test_review_does_not_accept_unrelated_json_as_approval():
    from types import SimpleNamespace
    runtime=GenerationRuntime.__new__(GenerationRuntime)
    runtime.agent=SimpleNamespace(_client=lambda:SimpleNamespace(chat=lambda *a,**k:'{}'))
    assert runtime._llm_review({'pages':[]})[1]
