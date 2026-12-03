"""Repair existing refraction diagrams, re-review and publish a new revision.

The previous published revision is preserved by GenerationRuntime._publish.
"""
from __future__ import annotations

import copy
import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kt.core.config import ConfigStore, LLMClient
from kt.lesson_gen import GENERATED_DIR, clean_block
from kt.runtime import GenerationRuntime, check_lesson


def main():
    path = GENERATED_DIR / "gen-6d004e904b.json"
    original = json.loads(path.read_text("utf-8"))
    lesson = copy.deepcopy(original["lesson"])
    if lesson.get("concept") != "光的折射" or len(lesson["pages"]) != 6:
        raise ValueError("Unexpected lesson; refusing to change unrelated content")
    changes = []
    for pi in range(1, 6):
        page = lesson["pages"][pi]
        for bi, block in enumerate(page["blocks"]):
            if block.get("type") not in ("figure", "illustration"):
                continue
            direction = "water_to_air" if pi == 3 else "air_to_water"
            caption = ("光从水斜射入空气：折射光线远离法线，折射角大于入射角。"
                       if direction == "water_to_air" else
                       "光从空气斜射入水：折射光线靠近法线，折射角小于入射角。")
            page["blocks"][bi] = clean_block({"type": "figure", "skill": "optics.refraction",
                "params": {"direction": direction, "angle": 40}, "caption": caption})
            changes.append({"page_index": pi, "block_index": bi, "type": "figure",
                            "reason": "使用有虚线法线和角度标记的折射定律模板，替换不完整光路图"})
    # Keep the introduction concrete rather than showing a misleading coordinate sketch.
    for bi, block in enumerate(lesson["pages"][0]["blocks"]):
        if block.get("type") == "illustration":
            lesson["pages"][0]["blocks"][bi] = {"type": "steps", "items": [
                {"title": "准备", "text": "把一根直筷子斜插入透明水杯，杯中装半杯水。"},
                {"title": "观察", "text": "从水面上方斜看，观察筷子在水面处是否看起来弯折，再取出筷子确认它仍是直的。"}]}
    lesson["pages"][2]["blocks"][3]["text"] = (
        "比较空气和水中的光线与法线的夹角：空气中的角较大，水中的角较小。"
        "所以空气斜射入水时折射光线靠近法线；水斜射入空气且发生折射时，折射光线远离法线。")
    lesson["pages"][3]["blocks"][0]["text"] = (
        "光从空气斜射入水时，折射光线靠近法线。反过来，光从水斜射入空气且发生折射时，"
        "折射光线远离法线，折射角大于入射角。岸上的人看水中的鱼，光从鱼所在的水中射入空气，"
        "在水面处发生折射，所以鱼看起来比实际位置浅。")
    for bi, block in enumerate(lesson["pages"][4]["blocks"]):
        if block.get("type") == "question" and "50" in block.get("stem", ""):
            edited = copy.deepcopy(block)
            edited["stem"] = edited["stem"].replace("观察上图光路：", "考虑另一束从空气斜射入水的光：")
            lesson["pages"][4]["blocks"][bi] = clean_block(edited)
    compare = lesson["pages"][5]["blocks"][2]
    compare["left"]["note"] = "光从空气斜射入水中，折射角小于入射角。"
    compare["right"]["note"] = "光从水斜射入空气且发生折射时，折射角大于入射角。"
    lesson["pages"][5]["blocks"][3]["text"] = (
        "空气斜射入水，折射光线靠近法线；水斜射入空气且发生折射时，折射光线远离法线。"
        "垂直入射时方向不变。沿原折射光线反向射回，光会沿原入射光线反向射出。")
    config = ConfigStore()
    runtime = GenerationRuntime.__new__(GenerationRuntime)
    runtime.agent = SimpleNamespace(_client=lambda: LLMClient(config.data))
    runtime._lock = threading.RLock()
    runtime.review_mode = "llm"
    print("Rechecking the repaired lesson with actual diagram sources", flush=True)
    issues = check_lesson(lesson)
    ai_issues, error = runtime._llm_review(lesson)
    if error:
        raise RuntimeError("Review failed: " + error)
    issues = runtime._merge_issues(issues, ai_issues)
    if any(i["severity"] == "error" for i in issues):
        print(json.dumps({"published": False, "issues": issues}, ensure_ascii=True), flush=True)
        sys.exit(1)
    revision = runtime._publish(lesson, issues, changes)
    print(json.dumps({"published": True, "revision": revision, "issues": issues}, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    main()
