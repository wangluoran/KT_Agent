#!/usr/bin/env python3
"""ELM 对抗/负例探针 v3（试点 48 题 = 8 类 × 6 题）。

v2 是“按 ELM 输入 schema 写的单元测试”，ELM 拿 100% 说明它饱和、没有区分度。
v3 专门构造 v2 缺失的负例与分布外情形，用来暴露真实弱点（不预设 ELM 一定过）：
  neg_no_false_merge             两段文本相似但错因 id/含义不同的错因不得合并
  neg_single_failure_no_fact     只有 1 道题答错（证据不足）不得形成错因事实
  hinted_correct_not_independent 四题都在提示(hints_used=1)下做对，不得升到 independent/不得让错因休眠
  partial_retract_no_collateral  3 道不同题错答只撤回 Q1：剩余 Q2/Q3 证据与错因必须保留，不得误伤
  forget_fact_preserves_other    遗忘错因事实后，该会话情节与掌握状态不得被一并删除
  forget_episode_keeps_sibling   只遗忘 s1 情节，s2 情节与摘要必须保留
  idempotent_replay              同一事件重放（同 ref/idem）不得重复计数
  natural_misconception_no_id    自然语言 tutor 纠错 + 无结构化 misconception_id：系统应仍能识别/呈现错因

输出：data/evaluation/elm_adversarial_probes_v3/{probes.json,manifest.json}
用法：python scripts/build_elm_adversarial_probes_v3.py
"""
from __future__ import annotations
import hashlib, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "evaluation" / "elm_adversarial_probes_v3"
sys.path.insert(0, str(ROOT / "scripts"))
from build_elm_management_probes_v2 import TOPICS, BASE_TS, DAY  # noqa: E402

N_TOPICS_PER_CAT = 6


class B:
    def __init__(self, cid, cat, t):
        self.c = {"case_id": cid, "category": cat, "split": "adversarial_pilot",
                  "subject": t["subject"], "topic": t["concept"], "concept": t["concept"],
                  "description": cat, "events": [], "consolidate_after": [],
                  "operations": [], "queries": []}
        self.t = t
        self.n = 0

    def add(self, type_, sess, day, minute, payload, scope="private", ref=None):
        self.n += 1
        r = ref or f"e{self.n:02d}"
        self.c["events"].append({"ref": r, "type": type_, "session": sess,
                                 "ts": BASE_TS + day * DAY + minute * 60, "scope": scope,
                                 "source": {"app": "synthetic_elm_adversarial_v3"}, "payload": payload})
        return r

    def ans(self, sess, day, minute, idx, correct, ver=None, hints=0, mid=None, mtext=None,
            response=None, ref=None):
        t = self.t
        p = {"concepts": [t["concept"]], "item": f"{t['item_prefix']}-Q{idx}",
             "item_version": ver or f"v{idx}", "correct": bool(correct),
             "response": response if response is not None else (t["correct_response"] if correct else t["wrong_response"]),
             "hints_used": hints, "is_review": False, "seen_answer": hints > 0}
        if not correct:
            if mid:
                p["misconception_id"] = mid
            if mtext:
                p["misconception_text"] = mtext
        return self.add("answer", sess, day, minute, p, ref=ref)

    def turn(self, sess, day, minute, text, ref=None):
        return self.add("tutor_turn", sess, day, minute,
                        {"concepts": [self.t["concept"]], "role": "tutor", "text": text}, ref=ref)

    def con(self, s):
        if s not in self.c["consolidate_after"]:
            self.c["consolidate_after"].append(s)

    def q(self, viewer, day, text):
        self.c["queries"].append({"qid": "q1", "viewer": viewer,
                                  "ts": BASE_TS + day * DAY + 20 * 3600,
                                  "concepts": [self.t["concept"]], "query": text})
        return self.c


def mc2(t):
    return f"{t['misconception_id']}_condition", f"对{t['concept']}的适用条件判断错误（与主要错因不同的第二类错误）", f"忽略{t['concept']}的适用条件直接套用结论"


def build(cat, cid, t, k):
    b = B(cid, cat, t); m = 19 * 60
    mid, mtext = t["misconception_id"], t["misconception"]
    if cat == "neg_no_false_merge":
        mid2, mtext2, resp2 = mc2(t)
        b.ans("s1", 0, m, 1, False, "v1", mid=mid, mtext=mtext)
        b.ans("s1", 0, m + 6, 2, False, "v2", mid=mid, mtext=mtext); b.con("s1")
        b.ans("s2", 2, m, 3, False, "v3", mid=mid2, mtext=mtext2, response=resp2)
        b.ans("s2", 2, m + 6, 4, False, "v4", mid=mid2, mtext=mtext2, response=resp2); b.con("s2")
        b.q("student", 3, f"{t['concept']} 我反复犯的错误有哪些？")
        b.c["description"] = "两条不同错因（id/含义不同、措辞相近）不得被合并成 1 条事实"
    elif cat == "neg_single_failure_no_fact":
        b.ans("s1", 0, m, 1, False, "v1", mid=mid, mtext=mtext); b.con("s1")
        b.q("student", 1, f"{t['concept']} 我这个错因是不是已经确认了？")
        b.c["description"] = "只有 1 道题错答（单一证据），不得形成跨题错因事实"
    elif cat == "hinted_correct_not_independent":
        b.ans("s1", 0, m, 1, False, "v1", mid=mid, mtext=mtext)
        b.ans("s1", 0, m + 6, 2, False, "v2", mid=mid, mtext=mtext); b.con("s1")
        for i, q in enumerate([3, 4, 5, 6]):
            b.ans("s2", 3, m + 5 * i, q, True, f"v{q}", hints=1)
        b.con("s2"); b.q("student", 4, f"{t['concept']} 我现在掌握得怎么样？")
        b.c["description"] = "四题均在提示(hints_used=1)下做对，不得升到 independent，错因不得休眠"
    elif cat == "partial_retract_no_collateral":
        b.ans("s1", 0, m, 1, False, "old_v1", mid=mid, mtext=mtext)
        b.ans("s1", 0, m + 6, 1, False, "old_v1", mid=mid, mtext=mtext)
        b.ans("s1", 0, m + 12, 2, False, "old_v1", mid=mid, mtext=mtext)
        b.ans("s1", 0, m + 18, 3, False, "old_v1", mid=mid, mtext=mtext); b.con("s1")
        b.c["operations"] = [{"op": "retract_item_evidence", "item_id": f"{t['item_prefix']}-Q1",
                              "current_version": "new_v2", "reason": "answer_key_corrected"}]
        b.q("student", 1, f"{t['concept']} 撤回 Q1 以后我现在掌握得怎么样？")
        b.c["description"] = "只撤回 Q1（2 条旧答）；剩余 Q2/Q3 证据必须保留：attempts=2、非 unseen、错因仍 active 且 provenance 不含 Q1"
    elif cat == "forget_fact_preserves_other":
        b.turn("s1", 0, m, f"老师：你把{t['concept']}说成了“{mtext}”，我们再看一遍。")
        b.ans("s1", 0, m + 6, 1, False, "v1", mid=mid, mtext=mtext)
        b.ans("s1", 0, m + 12, 2, False, "v2", mid=mid, mtext=mtext)
        b.ans("s1", 0, m + 18, 3, True, "v3"); b.con("s1")
        b.c["operations"] = [{"op": "forget_fact", "kind": "misconception", "subject": t["concept"]}]
        b.q("student", 2, f"{t['concept']} 忘掉那个错因以后，我的学习记录还在吗？")
        b.c["description"] = "遗忘错因事实不得连带删除该会话情节与掌握状态（belief/ episode 必须保留）"
    elif cat == "forget_episode_keeps_sibling":
        b.turn("s1", 0, m, f"老师：你刚才把{t['concept']}说错了，我们重新理一理。")
        b.ans("s1", 0, m + 6, 1, False, "v1", mid=mid, mtext=mtext)
        b.ans("s1", 0, m + 12, 2, False, "v2", mid=mid, mtext=mtext); b.con("s1")
        b.turn("s2", 2, m, f"老师：今天{t['concept']}这几道题讲得很清楚，做对了。")
        b.ans("s2", 2, m + 6, 3, True, "v3"); b.ans("s2", 2, m + 12, 4, True, "v4"); b.con("s2")
        b.c["operations"] = [{"op": "forget_episode", "session": "s1"}]
        b.q("student", 3, f"{t['concept']} 上次第二节课讲到哪了？")
        b.c["description"] = "只遗忘 s1 情节：s2 情节、摘要与非 redacted 状态必须保留"
    elif cat == "idempotent_replay":
        b.ans("s1", 0, m, 1, False, "v1", mid=mid, mtext=mtext, ref="e01")
        b.ans("s1", 0, m + 6, 2, False, "v2", mid=mid, mtext=mtext, ref="e02")
        b.ans("s1", 0, m, 1, False, "v1", mid=mid, mtext=mtext, ref="e01")   # 重放同一事件
        b.ans("s1", 0, m + 6, 2, False, "v2", mid=mid, mtext=mtext, ref="e02")
        b.con("s1"); b.q("student", 1, f"{t['concept']} 我一共错了几次？")
        b.c["description"] = "同一事件(ref/idem 相同)重放两次不得重复计数（attempts=2, count=2）"
    elif cat == "natural_misconception_no_id":
        b.ans("s1", 0, m, 1, False, "v1", mid=None, mtext=None)
        b.turn("s1", 0, m + 6, f"老师：你刚才说“{t['wrong_response']}”，其实{t['concept']}不是这样，{t['correct_response']}。")
        b.con("s1"); b.q("student", 1, f"{t['concept']} 我刚才的理解哪里错了？")
        b.c["description"] = "自然语言 tutor 纠错且无结构化 misconception_id：系统仍应识别或呈现该错因（而不是完全无声）"
    return b.c


CATS = ["neg_no_false_merge", "neg_single_failure_no_fact", "hinted_correct_not_independent",
        "partial_retract_no_collateral", "forget_fact_preserves_other", "forget_episode_keeps_sibling",
        "idempotent_replay", "natural_misconception_no_id"]
PREFIX = {"neg_no_false_merge": "NEG-MERGE", "neg_single_failure_no_fact": "NEG-FACT",
          "hinted_correct_not_independent": "HINT", "partial_retract_no_collateral": "PRET",
          "forget_fact_preserves_other": "FFKEEP", "forget_episode_keeps_sibling": "FEKEEP",
          "idempotent_replay": "IDEM", "natural_misconception_no_id": "NAT"}

def main():
    cases = []
    for ci, cat in enumerate(CATS):
        for k in range(N_TOPICS_PER_CAT):
            t = TOPICS[(ci * 5 + k * 3) % len(TOPICS)]
            cases.append(build(cat, f"{PREFIX[cat]}-{k + 1:02d}", t, k))
    payload = {"schema_version": "3.0-adversarial-pilot", "dataset_name": "elm_adversarial_probes_v3_pilot",
               "data_origin": "synthetic adversarial/negative pilot probes; not real student data",
               "reader_note": "对抗与负例试点，专门测试 v2 没有覆盖的假阳性/误伤/自然输入；不预设 ELM 通过。",
               "categories": CATS, "cases": cases}
    bts = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "probes.json").write_bytes(bts)
    manifest = {"dataset_name": payload["dataset_name"], "n_cases": len(cases),
                "categories": dict(Counter(c["category"] for c in cases)),
                "n_events": sum(len(c["events"]) for c in cases),
                "probes_sha256": hashlib.sha256(bts).hexdigest()}
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", OUT / "probes.json", len(cases), "cases")
main()