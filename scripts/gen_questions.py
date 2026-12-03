"""用 LLM 按知识点批量生成初中物理选择题并入库。

- 依据 data/content/courses.json 的知识点，为每个知识点生成 N 道选择题。
- 校验：题干/选项/答案/解析齐全，答案归一化为选项文本。
- 可断点续跑：已有 >= per 道的知识点自动跳过。
- 逐题入库（QuestionBank.add 落盘）。

用法：
    python scripts/gen_questions.py --module "八上·机械运动" --per 4     # 只生成某模块
    python scripts/gen_questions.py --limit 5 --per 4                    # 只做前 5 个知识点
    python scripts/gen_questions.py --concept "光的反射" --per 4
    python scripts/gen_questions.py                                       # 全部（耗时/花费较大）

注意：依赖已配置的对话模型（.env 的 API_KEY / BASE_URL / MODEL）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kt.core.config import ConfigStore, LLMClient  # noqa: E402
from kt.knowledge.bank import QuestionBank  # noqa: E402

COURSE = ROOT / "data" / "content" / "courses.json"

SYS = ("你是资深初中物理教师，命制贴合人教版的单项选择题。"
       "只输出 JSON 数组，不要多余文字。每题字段："
       "text(题干), options(4 个选项的字符串数组), answer(正确选项在数组中的序号 0-3 的整数), "
       "explanation(解析，说明考点与理由), difficulty(0-1 的难度数字，0.3~0.8)。")


def _extract_array(s: str):
    """从模型输出里稳健地取出 JSON 数组（兼容代码围栏/对象包裹/前后缀文字）。"""
    s = (s or "").strip()
    if not s:
        return None
    if s.startswith("```"):
        s = "\n".join(s.splitlines()[1:])
        if s.rstrip().endswith("```"):
            s = s.rstrip()[:-3]
    try:
        obj = json.loads(s)
        if isinstance(obj, list):
            return obj
        if isinstance(obj, dict):
            for v in obj.values():
                if isinstance(v, list):
                    return v
    except Exception:  # noqa: BLE001
        pass
    i = s.find("[")
    if i < 0:
        return None
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "[":
            depth += 1
        elif s[j] == "]":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(s[i:j + 1])
                except Exception:  # noqa: BLE001
                    return None
    return None


def _validate(arr, concept: str) -> list[dict]:
    valid = []
    for it in (arr or []):
        if not isinstance(it, dict):
            continue
        text = (it.get("text") or it.get("question") or "").strip()
        opts = [str(o).strip() for o in (it.get("options") or []) if str(o).strip()]
        if not text or len(opts) < 2:
            continue
        ans = it.get("answer")
        answer = ""
        if isinstance(ans, int) and 0 <= ans < len(opts):
            answer = opts[ans]
        elif isinstance(ans, str):
            a = ans.strip()
            if len(a) == 1 and a.upper() in "ABCD" and "ABCD".index(a.upper()) < len(opts):
                answer = opts["ABCD".index(a.upper())]
            elif a in opts:
                answer = a
            else:
                try:
                    k = int(a)
                    if 0 <= k < len(opts):
                        answer = opts[k]
                except ValueError:
                    answer = ""
        if not answer:
            continue
        try:
            diff = float(it.get("difficulty") or 0.5)
        except (TypeError, ValueError):
            diff = 0.5
        valid.append({"text": text, "options": opts, "answer": answer,
                      "explanation": str(it.get("explanation") or "").strip(),
                      "concepts": [concept], "difficulty": max(0.0, min(1.0, diff)),
                      "source": "llm-gen"})
    return valid


def _gen_for_concept(cli: LLMClient, concept: str, per: int) -> list[dict]:
    base = [{"role": "system", "content": SYS},
            {"role": "user", "content": f"请就初中物理知识点「{concept}」生成 {per} 道单项选择题，"
                                        f"直接输出 JSON 数组（顶层为数组），不要任何解释文字。"}]
    for trial in range(3):
        try:
            out = cli.chat(base, temperature=0.6, max_tokens=3000)
        except Exception as e:  # noqa: BLE001
            print(f"    [调用失败 {trial+1}] {e}")
            continue
        valid = _validate(_extract_array(out), concept)
        if valid:
            return valid
        print(f"    [重试 {trial+1}] 返回无法解析或为空")
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--concept", default="")
    ap.add_argument("--module", default="")
    ap.add_argument("--per", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    store = ConfigStore()
    if not store.configured():
        print("对话模型未配置（.env 缺 API_KEY）或无 key 的端点非内网，无法生成。")
        return 1
    cli = LLMClient(store.data)
    course = json.loads(COURSE.read_text("utf-8"))
    concepts = course["concepts"]
    if args.concept:
        concepts = [c for c in concepts if c["name"] == args.concept]
    elif args.module:
        concepts = [c for c in concepts if c.get("module") == args.module]
    if args.limit:
        concepts = concepts[:args.limit]

    bank = QuestionBank()
    existing: dict[str, int] = {}
    for q in bank.list():
        for c in (q.get("concepts") or []):
            existing[c] = existing.get(c, 0) + 1

    total_added = 0
    for i, c in enumerate(concepts, 1):
        name = c["name"]
        have = existing.get(name, 0)
        if have >= args.per:
            print(f"[{i}/{len(concepts)}] 跳过 {name}（已有 {have} 题）")
            continue
        need = args.per - have
        print(f"[{i}/{len(concepts)}] 生成 {need} 题：{name} …", flush=True)
        items = _gen_for_concept(cli, name, need)
        added = 0
        if items:
            r = bank.import_batch(items)
            added = r.get("added", 0)
        total_added += added
        print(f"    -> 入库 {added} 题（累计 {len(bank.list())}）", flush=True)

    print(f"完成：本次新增 {total_added} 题，题库共 {len(bank.list())} 题。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
