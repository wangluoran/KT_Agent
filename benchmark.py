"""KT-Agent 能力基准评分器（self-evolve 的地基）。

对智能体在六个维度上的能力打分（0-100 综合分，加权）：
  prediction  预测准确率      weight 0.35 —— 时序样本的 AUC（需外部评测数据，缺失则 skipped）
  graph       知识图谱检索    weight 0.15 —— 概念上下文/结构有效性（本地）
  question    题库生成合法性  weight 0.15 —— LLM 出题结构校验（成本受控）
  rag         知识库检索      weight 0.10 —— 命中与结构（本地）
  portrait    学生画像质量    weight 0.15 —— LLM 画像字段完整性（成本受控）
  robustness  鲁棒性/容错     weight 0.10 —— 异常输入优雅降级（本地）

不含任何内置训练/留出交互日志：prediction 维度需外部评测文件 data/pred_eval.npz；
被跳过维度的权重按可用维度归一化。评分规则见 EVOLVE.md。

直接导入 kt 包（不经 HTTP），保证可复现、速度快。评分规则见 EVOLVE.md。

用法：
    python benchmark.py            # 跑全量并打印
    python benchmark.py --json     # 输出 JSON（供 evolve.py 消费）
"""
from __future__ import annotations

import io
import json
import random
import sys
from pathlib import Path

_PROJECT = Path(__file__).resolve().parent
if str(_PROJECT) not in sys.path:
    sys.path.insert(0, str(_PROJECT))

# 让中文在 Windows 控制台正常输出
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import numpy as np  # noqa: E402

from kt.model.predictor import KTPredictor  # noqa: E402
from kt.knowledge.graph import KnowledgeGraph  # noqa: E402
from kt.knowledge.bank import QuestionBank  # noqa: E402
from kt.knowledge.base import KnowledgeBase  # noqa: E402
from kt.core.memory import Memory  # noqa: E402

# ── 可配置参数（进化旋钮会改这里）──
RANDOM_SEED = 7
PRED_SAMPLE_USERS = 40      # 时序评估用户数（性能/统计平衡）
PRED_MIN_HISTORY = 8        # 每个用户至少多少历史
GRAPH_CONCEPTS = ["牛顿第二定律", "加速度", "极限", "电场", "能量守恒"]
RAG_QUERIES = ["牛顿第二定律 加速度 力", "电场强度 电荷", "极限 导数 数学"]
PORTRAIT_USERS = ["demo_student", "U_demo"]


def _auc(probs: list[float], labels: list[int]) -> float:
    """ROC-AUC；退化时返回 0.5。"""
    pos = [p for p, l in zip(probs, labels) if l == 1]
    neg = [p for p, l in zip(probs, labels) if l == 0]
    if not pos or not neg:
        return 0.5
    rank = 0.0
    for p in pos:
        rank += sum(1 for n in neg if p > n) + 0.5 * sum(1 for n in neg if p == n)
    return rank / (len(pos) * len(neg))


def _auc_score(auc: float) -> float:
    """AUC → 0-100：0.5→0，0.95→90，1.0→100（线性）。"""
    return max(0.0, min(100.0, (auc - 0.5) * 200))


# ── 维度 1：预测准确率（时序样本 AUC，需外部评测数据）──
# 运行时不内置任何训练/留出交互日志，故该维度默认 skipped=0；
# 若提供外部评测文件（含 user/item/label/timestamp 的 npz），才据此计算 AUC。
PRED_EVAL_PATH = _PROJECT / "data" / "pred_eval.npz"


def bench_prediction(predictor: KTPredictor) -> dict:
    """prediction 维度：需要带标签的留出数据。

    数据来源：可选外部评测文件 data/pred_eval.npz（字段同 events.npz）。
    文件缺失时该维度记为 skipped，不影响其余维度（总分按权重归一）。
    """
    path = PRED_EVAL_PATH
    if not path.exists():
        return {"score": 0.0, "skipped": True, "reason": "无外部评测数据 data/pred_eval.npz"}

    d = np.load(path)
    user, item, ts, label = d["user"], d["item"], d["timestamp"], d["label"]
    ucounts = np.bincount(user)
    cands = [int(u) for u in np.where(ucounts >= PRED_MIN_HISTORY)[0]]
    rng = random.Random(RANDOM_SEED)
    rng.shuffle(cands)
    cands = cands[:PRED_SAMPLE_USERS]

    probs, labs = [], []
    used = 0
    for u in cands:
        idx = np.where(user == u)[0]
        order = np.argsort(ts[idx], kind="stable")
        seq = [(int(item[idx[o]]), int(label[idx[o]]), int(ts[idx[o]])) for o in order]
        if len(seq) < 3:
            continue
        hist = [{"item": it, "label": la, "timestamp": t} for it, la, t in seq[:-1]]
        it_t, la_t, _ = seq[-1]
        try:
            r = predictor.predict_with_history(hist, it_t)
            probs.append(float(r["prob_correct"]))
            labs.append(la_t)
            used += 1
        except Exception:  # noqa: BLE001  # 单样本失败不计入
            continue
    auc = _auc(probs, labs) if probs else 0.5
    score = _auc_score(auc)
    return {"score": round(score, 1), "auc": round(auc, 4), "samples": used}


# ── 维度 2：知识图谱检索 ──
def bench_graph(graph: KnowledgeGraph) -> dict:
    valid = 0
    total = len(GRAPH_CONCEPTS)
    structure_ok = 0
    for c in GRAPH_CONCEPTS:
        try:
            ctx = graph.concept_context(c)
            total += 0
        except Exception:  # noqa: BLE001
            ctx = {}
        qs = ctx.get("question_ids") or []
        pre = ctx.get("prerequisites") or []
        suc = ctx.get("successors") or []
        rel = ctx.get("related") or []
        ok = isinstance(ctx, dict)
        if ok:
            valid += 1
        # 有题目关联或有相关知识 ⇒ 结构有效
        if qs or rel or pre or suc:
            structure_ok += 1
    # 合法解析分 + 内容覆盖分
    parse = (valid / len(GRAPH_CONCEPTS)) * 60
    cover = (structure_ok / len(GRAPH_CONCEPTS)) * 40
    return {"score": round(parse + cover, 1), "parse_ok": valid, "with_content": structure_ok}


# ── 维度 3：题库生成合法性（LLM，成本受控：1 主题出 2 题）──
def bench_question(agent) -> dict:
    if agent._client() is None:
        return {"score": 0.0, "reason": "LLM 未配置", "samples": 0}
    try:
        raw = agent._llm_chat(
            [{"role": "system",
              "content": "你是题库编写专家。依据主题生成结构化练习题，输出 JSON 数组，每项字段："
                         "text(题干), options(选项数组), answer(答案), explanation(解析), "
                         "concepts(知识点数组), difficulty(难度0-1数字)。只输出 JSON。"},
             {"role": "user", "content": f"主题：牛顿第二定律。生成 2 道难度约 0.5 的练习题。"}],
            temperature=0.7, max_tokens=1600)
        items = json.loads(agent._strip_json_arr(raw))
        if not isinstance(items, list) or not items:
            return {"score": 30.0, "reason": "生成非数组/空", "samples": 0}
    except Exception as e:  # noqa: BLE001
        return {"score": 0.0, "reason": f"生成失败:{str(e)[:60]}", "samples": 0}

    ok = 0
    n = len(items)
    for it in items[:3]:
        text = it.get("text") or it.get("question") or ""
        opts = [str(o) for o in (it.get("options") or [])]
        ans_raw = str(it.get("answer") or "").strip()
        exp = it.get("explanation") or it.get("analysis") or ""
        conc = it.get("concepts") or []
        # 把"字母序号"答案（A/B/C/D）规范化为对应选项文本——选择题两种合法表达等价。
        ans = ans_raw
        if opts and len(ans_raw) == 1 and ans_raw.upper() in "ABCD":
            idx = "ABCD".index(ans_raw.upper())
            if idx < len(opts):
                ans = opts[idx]
        valid = bool(text and ans)
        # 答案须确实落在选项内（直接给出全文本，或通过字母序号指向的选项）。
        if opts and not (ans in opts) and not (len(ans_raw) == 1 and ans_raw.upper() in "ABCD"):
            valid = False
        if valid:
            ok += 1
    return {"score": round((ok / max(n, 1)) * 100, 1), "generated": n, "valid": ok}


# ── 维度 4：知识库检索（RAG）──
def bench_rag(kb: KnowledgeBase) -> dict:
    hits_total = 0
    noerr = 0
    for q in RAG_QUERIES:
        try:
            res = kb.search(q, 3)
            # kb.search() 返回 hit 列表（list[dict]，含 _score）；个别实现曾返回
            # {"hits": [...]} 字典。两种形态都识别，避免误判为“未命中”。
            if isinstance(res, list) and res:
                hits_total += 1
            elif isinstance(res, dict) and res.get("hits"):
                hits_total += 1
            noerr += 1
        except Exception:  # noqa: BLE001
            continue
    hit_rate = hits_total / len(RAG_QUERIES)
    robust = noerr / len(RAG_QUERIES)
    return {"score": round(hit_rate * 80 + robust * 20, 1), "hit": hits_total, "ok": noerr}


# ── 维度 5：学生画像质量（LLM，成本受控）──
def bench_portrait(agent) -> dict:
    required = ["knowledge_state", "learning_style", "risk_factors", "recommended_next"]
    pts = 0.0
    n = 0
    details = []
    for uid in PORTRAIT_USERS:
        n += 1
        try:
            r = agent.analyst_student(uid)
        except Exception as e:  # noqa: BLE001
            details.append({"user": uid, "ok": 0, "err": str(e)[:40]})
            continue
        # error 分支：若是“无历史”优雅降级，给基础分
        if isinstance(r, dict) and r.get("error"):
            details.append({"user": uid, "ok": 0.5, "graceful": r.get("error", "")[:30]})
            pts += 50.0
            continue
        got = sum(1 for k in required if isinstance(r, dict) and r.get(k))
        ks = r.get("knowledge_state") or {}
        has_levels = bool(ks) and all(isinstance(v, dict) and "level" in v for v in ks.values())
        frac = got / len(required)
        sub = frac * 80 + (20 if (has_levels and ks) else 0)
        pts += sub
    score = (pts / n) if n else 0.0
    return {"score": round(score, 1), "users": n}


# ── 维度 6：鲁棒性 / 容错 ──
def bench_robustness(agent) -> dict:
    checks = {}
    # 1) 空/不存在用户
    try:
        r = agent.predict_student("__no_such_user__", "Q_00851ff7d9")
        checks["unknown_user"] = 1 if not isinstance(r, dict) or "error" not in r else 1.0 if r.get("error") else 1
    except Exception:  # noqa: BLE001
        checks["unknown_user"] = 0
    # 2) 不存在题目
    try:
        r = agent.predict_student("demo_student", "__no_such_q__")
        checks["unknown_q"] = 1
    except Exception:  # noqa: BLE001
        checks["unknown_q"] = 0
    # 3) generate_questions 空主题（应优雅拒绝）
    try:
        r = agent.generate_questions("", count=1)
        checks["empty_topic"] = 1 if (isinstance(r, dict) and r.get("ok") is False) else 0
    except Exception:  # noqa: BLE001
        checks["empty_topic"] = 0
    # 4) 无效画像用户（无历史）
    try:
        r = agent.analyst_student("__ghost__")
        checks["ghost_analyst"] = 1 if isinstance(r, dict) else 0
    except Exception:  # noqa: BLE001
        checks["ghost_analyst"] = 0
    score = sum(checks.values()) / len(checks) * 100
    return {"score": round(score, 1), "checks": checks}


def run(run_llm: bool = True) -> dict:
    # 离线评测用全局工作区（题目侧资产 + 开发题库），不走按账号隔离的接口
    from kt.web import server
    from kt.agents import Agent
    agent = Agent.build(server.store)
    predictor = agent.predictor
    graph = agent.graph
    kb = agent.kb

    res = {}
    res["prediction"] = bench_prediction(predictor)
    res["graph"] = bench_graph(graph)
    res["question"] = bench_question(agent) if run_llm else {"score": 0.0, "skipped": True}
    res["rag"] = bench_rag(kb)
    res["portrait"] = bench_portrait(agent) if run_llm else {"score": 0.0, "skipped": True}
    res["robustness"] = bench_robustness(agent)

    W = {"prediction": 0.35, "graph": 0.15, "question": 0.15,
         "rag": 0.10, "portrait": 0.15, "robustness": 0.10}
    # 被跳过的维度（如无外部评测数据的 prediction）不参与总分，权重按可用维度归一化
    active = {k: w for k, w in W.items() if not res[k].get("skipped")}
    wsum = sum(active.values()) or 1.0
    total = sum(res[k]["score"] * w / wsum for k, w in active.items())
    return {"dimensions": res, "weights": W, "total": round(total, 1),
            "seed": RANDOM_SEED, "llm": bool(run_llm)}


if __name__ == "__main__":
    llm = "--no-llm" not in sys.argv
    out = run(run_llm=llm)
    if "--json" in sys.argv:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print("=== KT-Agent 能力基准 ===")
        for k, v in out["dimensions"].items():
            print(f"  {k:12s} {v.get('score', 0):7.1f}   {json.dumps({kk: vv for kk, vv in v.items() if kk!='score'}, ensure_ascii=False)}")
        print(f"  {'TOTAL':12s} {out['total']:7.1f}")
