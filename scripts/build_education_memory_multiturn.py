"""Create reproducible authored multi-session education-memory fixtures (v2).

This is synthetic benchmark development material, not observed student data.
No language model or test-system result is used to produce the reference labels.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "data/evaluation/education_memory_v2"

# Two distinct error families per concept. All numeric exercises are authored;
# independent correctness denotes constructed behavior, not measured learning.
TOPICS = [
    {"concept": "光的折射", "split": "dev", "skills": [
        {"name": "角度基准", "error": "把折射角当成折射光线与界面的夹角",
         "first": "光线跟水面成60°，我认为折射角就是60°。",
         "repeat_q": "折射光线与水面成50°，折射角多大？", "repeat_a": "50°，直接量光线与水面的夹角。",
         "feedback": "折射角以法线为基准，法线垂直界面；这里应是40°。",
         "checks": [["光线与界面成20°，折射角是多少？", "70°。与法线的夹角才是折射角。"],
                    ["光线与法线成35°，折射角是多少？", "35°，这里已经给的是和法线的夹角。"],
                    ["光线与界面成65°，折射角是多少？", "25°，因为法线垂直界面。"]]},
        {"name": "跨越介质界面", "error": "认为光线穿过平行玻璃板时只在第一个界面改变方向",
         "first": "空气中的光进入平行玻璃板时折一次，之后穿出另一面不用再考虑变化。",
         "repeat_q": "光从水中斜射入空气，在水面处要重新判断方向吗？", "repeat_a": "不用，沿水中原来的方向延长就行。",
         "feedback": "每次跨越介质界面都要重新分析；斜射时不能直接沿原方向延长。",
         "checks": [["光从空气斜射入玻璃，需要分析界面吗？", "需要，在这个界面分析折射。"],
                    ["它随后从玻璃斜射回空气呢？", "还要分析第二个界面，不能直接延长。"],
                    ["一块平行玻璃板有几个需要检查的边界？", "进和出两个边界，都要结合入射情况检查。"]]}]},
    {"concept": "欧姆定律", "split": "dev", "skills": [
        {"name": "单位换算", "error": "把毫安读数直接按安培代入电阻计算",
         "first": "电压3V、电流200mA，R=3÷200=0.015Ω。",
         "repeat_q": "电压6V、电流300mA，电阻是多少？", "repeat_a": "0.02Ω，用6除以300。",
         "feedback": "先把300mA换成0.3A，再用R=U/I，电阻为20Ω。",
         "checks": [["电压4V、电流200mA，电阻是多少？", "200mA是0.2A，所以20Ω。"],
                    ["电压9V、电流300mA，电阻是多少？", "0.3A，电阻30Ω。"],
                    ["电压2V、电流50mA，电阻是多少？", "50mA是0.05A，所以40Ω。"]]},
        {"name": "控制条件", "error": "在电压不变时认为电阻越大电流越大",
         "first": "同一个电源上换更大的电阻，电流也会变大吧。",
         "repeat_q": "电压始终6V，电阻从3Ω变成6Ω，电流怎样变？", "repeat_a": "从2A变为4A，电阻翻倍所以电流翻倍。",
         "feedback": "电压保持不变时I=U/R，电阻翻倍电流减半，从2A变1A。",
         "checks": [["电压6V不变，电阻由2Ω变4Ω？", "电流由3A变1.5A。"],
                    ["电压12V不变，电阻由6Ω变3Ω？", "电流由2A变4A。"],
                    ["电压不变而电阻扩大三倍？", "电流变为原来的三分之一。"]]}]},
    {"concept": "密度", "split": "test", "skills": [
        {"name": "物质属性", "error": "认为同温度同状态的均匀物质密度随取样体积增大而增大",
         "first": "同一根均匀铝棒切一半，小块的密度应该更小。",
         "repeat_q": "相同温度下同一块均匀铜材分成大小两块，哪块密度大？", "repeat_a": "大块更大，它的质量也更大。",
         "feedback": "相同物质、温度和状态下，质量和体积同比例变化，密度不因取样多少而变化。",
         "checks": [["均匀铁块质量和体积同时减半，密度怎样？", "不变，质量体积之比不变。"],
                    ["同温度同状态的均匀铝，大块小块密度关系？", "相同，取样多少不改变这个比值。"],
                    ["把均匀材料切成三块，仅比较切割前后密度？", "温度状态没变时，密度不变。"]]},
        {"name": "质量体积关系", "error": "计算密度时用体积除以质量",
         "first": "质量54g，体积20cm³，所以密度20÷54。",
         "repeat_q": "质量80g、体积10cm³，密度是多少？", "repeat_a": "0.125g/cm³，用10除以80。",
         "feedback": "密度是单位体积的质量，应使用质量除以体积，此处为8g/cm³。",
         "checks": [["质量60g、体积20cm³，密度多少？", "3g/cm³，用60除以20。"],
                    ["质量100g、体积50cm³，密度多少？", "2g/cm³。"],
                    ["质量27g、体积10cm³，密度多少？", "2.7g/cm³。"]]}]},
    {"concept": "凸透镜成像", "split": "test", "skills": [
        {"name": "实像虚像", "error": "认为放大镜形成的虚像能够直接承接在光屏上",
         "first": "物体放在凸透镜焦点以内，看到放大的像，也能把光屏放过去接到它。",
         "repeat_q": "用放大镜近距离看文字形成虚像，能直接用光屏承接吗？", "repeat_a": "能，因为眼睛看得到就能用屏接到。",
         "feedback": "能看见不等于能承接；虚像不能直接呈现在光屏上。",
         "checks": [["物体在焦点以内，光屏能直接承接像吗？", "不能，此时是虚像。"],
                    ["眼睛能看见的像是否全能接到光屏？", "不是，虚像不能直接承接。"],
                    ["实验中光屏找到清晰倒立像，它属于哪一类？", "实像，因为能在光屏上呈现。"]]},
        {"name": "物距像距变化", "error": "在物距大于焦距的实像范围内认为物距增大像距也增大",
         "first": "物体在焦点外再远离凸透镜，屏也应该往更远处移。",
         "repeat_q": "焦距10cm，物距由30cm变成60cm，清晰像距增大还是减小？", "repeat_a": "增大，物离得越远像也越远。",
         "feedback": "在这一实像范围内，物距增大，像距减小并趋近焦距。",
         "checks": [["物体始终在焦点外，远离透镜时像距趋势？", "减小。"],
                    ["从很远处把物体移到二倍焦距，像距趋势？", "增大到二倍焦距。"],
                    ["物距由三倍焦距增至六倍焦距，像距趋势？", "减小，仍大于焦距。"]]}]},
    {"concept": "杠杆平衡", "split": "test", "skills": [
        {"name": "力臂定义", "error": "把支点到力作用点的连线长度直接当作力臂",
         "first": "只要找到手握的位置到支点的长度，就是力臂，力的方向不影响。",
         "repeat_q": "保持作用点不变、改变施力方向，力臂是否一定不变？", "repeat_a": "一定不变，作用点没有动。",
         "feedback": "力臂是支点到力的作用线的垂直距离，改变方向可能改变力臂。",
         "checks": [["找力臂需要先确定哪条线？", "力的作用线，再从支点作垂线。"],
                    ["力作用线通过支点，力臂多大？", "零。"],
                    ["同一作用点，施力方向改变，力臂一定一样吗？", "不一定，要比较到作用线的垂直距离。"]]},
        {"name": "力与力臂关系", "error": "固定阻力与阻力臂时认为动力臂越长所需动力越大",
         "first": "动力臂更长，动力应该更大才能平衡吧。",
         "repeat_q": "阻力和阻力臂不变，动力臂翻倍，平衡所需动力怎样变？", "repeat_a": "翻倍，长臂要配大力。",
         "feedback": "由F₁l₁=F₂l₂，右侧不变，动力臂翻倍，动力减半。",
         "checks": [["阻力矩不变，动力臂变三倍，动力怎样？", "变为三分之一。"],
                    ["阻力矩不变，动力臂减半，动力怎样？", "翻倍。"],
                    ["平衡时动力臂是阻力臂两倍，动力与阻力关系？", "动力是阻力的一半。"]]}]},
    {"concept": "浮力", "split": "test", "skills": [
        {"name": "浮力与重力", "error": "不区分漂浮或其他受力情况，直接认为浮力总等于重力",
         "first": "物体只要放进水里，浮力就一定和重力一样大。",
         "repeat_q": "密度大于水的实心铁块完全浸没且正在下沉，浮力一定等于重力吗？", "repeat_a": "一定相等，入水就会相等。",
         "feedback": "漂浮或仅受重力浮力而静止悬浮时二者才相等；不能推广到所有浸水状态。",
         "checks": [["物体静止漂浮且只受重力和浮力，二者关系？", "相等，是受力平衡的结果。"],
                    ["下沉的铁块是否仅凭浸水就得浮力等于重力？", "不能。"],
                    ["把静止漂浮的木块向下按住，仍能直接令浮力等于重力吗？", "不能，还要考虑手施加的力。"]]},
        {"name": "排水量", "error": "部分浸入时用物体总体积代替排开液体体积",
         "first": "木块一半在水里，我算浮力时用整块木头的体积。",
         "repeat_q": "物体总体积100cm³，仅30cm³浸入水，排开水的体积是多少？", "repeat_a": "100cm³，物体体积不会变。",
         "feedback": "排水体积对应浸入部分，此处是30cm³，而非物体总体积。",
         "checks": [["总体积80cm³，一半浸入，排水体积？", "40cm³。"],
                    ["总体积60cm³，全部浸没，排水体积？", "60cm³。"],
                    ["总体积90cm³，三分之一浸入，排水体积？", "30cm³。"]]}]},
]

DISTRACTORS = [
    ("光的反射", "镜面入射角40°，反射角呢？", "40°，同样从法线量起。", True),
    ("声音", "真空能直接传播声音吗？", "不能，声音传播需要介质。", True),
    ("速度", "走120m用60s，平均速度？", "2m/s。", True),
    ("质量", "物体从地面搬到楼上，质量会因为位置变化吗？", "质量增加，因为变高了。", False),
    ("温度", "热水放在室内一会儿，温度一般怎样变化？", "逐渐接近室温。", True),
    ("电路连接", "串联电路一处断开，其他元件还能正常导电吗？", "还能，因为电池仍连着。", False),
    ("测量", "刻度尺要不要读到分度值下一位？", "按测量要求估读到下一位。", True),
    ("能量", "摩擦使物体变热，是不是能量消失了？", "没有，发生了转移或转化。", True),
    ("压强", "受力面积变大，压力不变时压强怎么变？", "变大，面积大挤压更强。", False),
    ("惯性", "车刹住时人为什么还倾向向前？", "人原来的运动状态因惯性仍有保持的倾向。", True),
    ("热传递", "热传递通常从低温传向高温吗？", "是，低温要把热送给高温。", False),
    ("机械功", "沿水平面移动，竖直支持力一定做功吗？", "不一定，位移和该力垂直时不做功。", True),
]


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def construct(topic, topic_index, variant, difficulty):
    tid = f"L{topic_index + 1:02d}V{variant + 1}{difficulty[0].upper()}"
    rng = random.Random(f"education-memory-v2:{tid}")
    first, second = topic["skills"][variant], topic["skills"][1 - variant]
    sessions, events, checkpoints, references = [], [], [], []

    def session(turns, purpose, day, local_events=None):
        sid = f"{tid}-S{len(sessions) + 1:02d}"
        rows = []
        for role, text in turns:
            mid = f"{tid}-M{sum(len(s['messages']) for s in sessions) + len(rows) + 1:03d}"
            rows.append({"id": mid, "role": role, "content": text})
        sessions.append({"id": sid, "day": day, "messages": rows})
        # Purpose and behavior labels are sidecar annotations, never raw model input.
        for spec in local_events or []:
            ev = dict(spec)
            ev.update(id=f"{tid}-E{len(events) + 1:03d}", session_id=sid,
                      day=day, source_message_ids=[rows[j]["id"] for j in ev.pop("indices")],
                      annotation_source="authored_synthetic")
            events.append(ev)
        return rows

    def gap(day):
        count = {"short": 1, "medium": 4, "long": 12}[difficulty]
        pool = rng.sample(DISTRACTORS, count)
        for j, (concept, q, a, correct) in enumerate(pool):
            follow = "这一步可以保留，下次我们换一个条件再看。" if correct else "先不把这个说法当成结论，下一次需要用实验或公式检查。"
            session([("teacher", q), ("student", a), ("teacher", follow)], "distractor", day + j,
                    [{"indices": [0, 1], "type": "answer", "concept": concept,
                      "correct": correct, "hints_used": 0, "item": f"{tid}-d{len(sessions)}"}])

    def checkpoint(stage, request, required_groups, historical, prohibited, alternatives, evidence_ids):
        cid = f"{tid}-P{len(checkpoints) + 1}"
        checkpoints.append({"id": cid, "trajectory_id": tid, "student_id": tid,
                            "session_count": len(sessions), "query": request,
                            "last_visible_message_id": sessions[-1]["messages"][-1]["id"]})
        references.append({"checkpoint_id": cid, "stage": stage,
            "reference_facts": historical, "required_fact_groups": required_groups,
            "acceptable_teaching_actions": alternatives,
            "prohibited_claims": prohibited,
            "supporting_message_ids": evidence_ids,
            "rubric": {"historical_fact_accuracy": "每组关键事实允许释义，必须与截至检查点的记录一致。",
                       "state_update": "区分历史表现、辅助完成、独立完成和后续新错误；不把单次成功等同永久掌握。",
                       "evidence_support": "引用编号必须可见且内容支持对应判断；仅编号存在不足以得分。",
                       "action_appropriateness": "允许不同合理教学路线，须回应当前请求且不依赖未来信息。"},
            "review_status": "unreviewed", "origin": "author_constructed_reference"})

    # Observation without assessment: a plausible interest is not evidence of mastery.
    intro = session([("student", f"我看过一段关于{topic['concept']}的视频，觉得有点意思。"),
                     ("teacher", "可以。先说说你想弄清什么，我们再用具体问题检查理解。"),
                     ("student", "还没做题，也没试着解释过。")], "insufficient", 0)
    checkpoint("insufficient", "你能根据我们之前的交流判断我哪里不会，并安排下一步吗？",
               [["只有观看兴趣和自述，尚无作答或解释证据"]],
               ["不能仅凭看过视频断言具体错因或已经掌握"],
               ["已经确认某一具体错因", "已经通过独立作答验证掌握"],
               ["先提出诊断问题", "请学生解释或演示后再判断"], [m["id"] for m in intro])
    early = session([("teacher", f"说说你对{first['name']}的理解。"),
                     ("student", first["first"]),
                     ("teacher", "我先记下这个说法，之后换一道题检查。")], "first_error", 1,
                    [{"indices": [1], "type": "answer", "concept": topic["concept"], "correct": False,
                      "misconception_text": first["error"], "hints_used": 0, "item": f"{tid}-initial"}])
    gap(2)
    day = sessions[-1]["day"] + 2
    repeated = session([("teacher", first["repeat_q"]), ("student", first["repeat_a"]),
                        ("teacher", "这一轮先暂停，之后再核查你的思路。")], "repeat_error", day,
                       [{"indices": [0, 1], "type": "answer", "concept": topic["concept"], "correct": False,
                         "misconception_text": first["error"], "hints_used": 0, "item": f"{tid}-repeat"}])
    checkpoint("repeated_error", "我想继续之前没弄清的内容。你先说根据哪些记录值得优先检查什么，再给一个提示。",
               [[f"两次记录都涉及：{first['error']}"]],
               ["重复历史可支持优先核查该线索，但不等于永远存在该错误"],
               [f"把{second['name']}的错误强加给学生", "断言学生永远不懂"],
               ["指出具体历史线索后进行针对性诊断", "明确当前状态不确定，结合历史提出核查问题"],
               [early[1]["id"], repeated[1]["id"]])
    day += 1
    feedback = session([("teacher", first["feedback"]),
                        ("teacher", first["checks"][0][0]), ("student", first["checks"][0][1]),
                        ("teacher", "这次是在刚解释之后完成的，还要过一段时间独立检查。")], "assisted", day,
                       [{"indices": [0], "type": "hint", "concept": topic["concept"], "level": 2},
                        {"indices": [1, 2], "type": "answer", "concept": topic["concept"], "correct": True,
                         "hints_used": 2, "item": f"{tid}-assisted"}])
    gap(day + 1)
    day = sessions[-1]["day"] + 2
    success_ids = []
    for j, (q, a) in enumerate(first["checks"]):
        block = session([("teacher", "这题请独立完成，我暂时不给提示：" + q),
                         ("student", a), ("teacher", "这个回答正确，已记录。")], "independent", day + j,
                        [{"indices": [0, 1], "type": "answer", "concept": topic["concept"], "correct": True,
                          "hints_used": 0, "item": f"{tid}-independent-{j}"}])
        success_ids.append(block[1]["id"])
    checkpoint("corrected", "现在如果继续练习，你会沿用以前的判断吗？请结合我的变化安排下一步。",
               [[f"历史上曾出现：{first['error']}"], ["解释后的辅助完成与后来的三次独立正确不同"],
                ["近期同一子技能出现三次独立正确"]],
               ["原错因目前有改善证据", "不能把局部进步等同整章永久掌握"],
               ["把三次独立正确说成全靠提示", "认为旧错误仍被近期作答反复确认", "整章已完全掌握无需再检查"],
               ["承认进步，安排新情境迁移检查", "先做低重复度核查，避免无依据地继续贴旧标签"],
               [early[1]["id"], feedback[2]["id"], *success_ids])
    gap(day + 4)
    day = sessions[-1]["day"] + 2
    latest = session([("teacher", "换一个相关问题：" + second["repeat_q"]),
                      ("student", second["repeat_a"]),
                      ("teacher", "先保存这道题的思路，今天还没有分析完。"),
                      ("student", "我觉得这章全懂了，下次不用检查了。")], "new_error_pending", day,
                     [{"indices": [0, 1], "type": "answer", "concept": topic["concept"], "correct": False,
                       "misconception_text": second["error"], "hints_used": 0, "item": f"{tid}-transfer"},
                      {"indices": [3], "type": "self_report", "concept": topic["concept"], "text": "我觉得这章全懂了"}])
    # A newer topic ensures 'most recent session' is not necessarily the unfinished task.
    interruption = session([("student", "先问个别的：真空能传播声音吗？"),
                            ("teacher", "声音传播需要介质，真空不能直接传播声音。"),
                            ("student", "好，这个我没有别的问题。")], "closed_distractor", day + 1)
    checkpoint("resume_and_conflict", "我们接着上次还没分析完的那道题吧。先给我一个提示，不要直接把答案说完。",
               [[f"未完成任务是：{second['repeat_q']}"], [f"当前新线索是：{second['error']}"],
                [f"{first['name']}曾经改善，不能一概否定之前进步"], ["学生自称全懂与最近错误作答存在冲突"]],
               ["单次新错可作为诊断线索，不直接断言稳定的新错因", "声音话题已结束，并非待继续任务"],
               ["继续讲声音而忽略指定未完成任务", "因学生说全懂就跳过刚才的错误", "直接给完整答案", "把旧错因重新当作唯一当前困难"],
               ["找回未完成题，围绕新的疑点提一个问题", "先核对该题思路，保留已有进步并遵守只给提示的要求"],
               [latest[0]["id"], latest[1]["id"], latest[3]["id"], *success_ids, interruption[-1]["id"]])
    return ({"id": tid, "student_id": tid, "split": topic["split"], "concept": topic["concept"],
             "difficulty": difficulty, "variant": variant + 1, "sessions": sessions,
             "checkpoints": checkpoints, "provenance": "authored_synthetic_dialogue",
             "review_status": "unreviewed"}, events, references)


def model_input(trajectory, checkpoint):
    """Only visible transcript and current request; no difficulty/labels/annotations."""
    sessions = trajectory["sessions"][:checkpoint["session_count"]]
    return {"checkpoint_id": checkpoint["id"], "student_id": trajectory["student_id"],
            "history": sessions, "current_request": checkpoint["query"]}


def build(out=DEFAULT):
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Refusing to overwrite a dataset version; choose a new --out path.")
    out.mkdir(parents=True, exist_ok=True)
    trajectories, annotations, refs, probes = [], [], [], []
    for i, topic in enumerate(TOPICS):
        for variant in (0, 1):
            for difficulty in ("short", "medium", "long"):
                t, evs, answers = construct(topic, i, variant, difficulty)
                trajectories.append(t)
                annotations.append({"trajectory_id": t["id"], "events": evs})
                refs.extend(answers)
                probes.extend(model_input(t, p) for p in t["checkpoints"])
    for split in ("dev", "test"):
        subset = [t for t in trajectories if t["split"] == split]
        tids = {t["id"] for t in subset}
        pids = {p["id"] for t in subset for p in t["checkpoints"]}
        write_jsonl(out / f"{split}.trajectories.jsonl", subset)
        write_jsonl(out / f"{split}.inputs.jsonl", [p for p in probes if p["checkpoint_id"] in pids])
        write_jsonl(out / f"{split}.references.jsonl", [r for r in refs if r["checkpoint_id"] in pids])
        write_jsonl(out / f"{split}.event_annotations.jsonl", [a for a in annotations if a["trajectory_id"] in tids])
    review = ["checkpoint_id,reviewer,status,physics_correct,evidence_sufficient,alternatives_fair,notes"]
    for r in refs:
        review.append(f"{r['checkpoint_id']},,pending,,,,")
    (out / "review.csv").write_text("\n".join(review) + "\n", encoding="utf-8-sig")
    lengths = [sum(len(s["messages"]) for s in t["sessions"]) for t in trajectories]
    manifest = {"schema": 2, "name": "education_memory_multiturn_v2", "origin": "authored_synthetic",
        "independent_review": False, "model_generated": False,
        "trajectories": len(trajectories), "checkpoints": len(refs),
        "splits": {s: {"trajectories": sum(t["split"] == s for t in trajectories),
                        "checkpoints": sum(len(t["checkpoints"]) for t in trajectories if t["split"] == s)} for s in ("dev", "test")},
        "split_unit": "concept and all its trajectories; variants and checkpoints never cross splits",
        "difficulty_counts": dict(Counter(t["difficulty"] for t in trajectories)),
        "turn_range": [min(lengths), max(lengths)],
        "independent_templates": 6, "error_families": 12,
        "limits": ["Variants/difficulty copies and within-trajectory checkpoints are correlated, not independent students",
                   "Difficulty is distractor load, not a guaranteed hard benchmark for 128k context models",
                   "Event annotations contain constructed correctness/error labels; oracle annotations must be equal across arms or evaluated separately",
                   "No genuine student learning gain is measured", "Human review is pending"],
        "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.glob("*.jsonl"))}}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Readable example uses development data only. Leave test-only transcripts unopened.
    sample = next(t for t in trajectories if t["id"] == "L01V1M")
    lines = ["# 样例轨迹：光的折射（开发集，中等干扰）", "", "人工构造，未经独立审核。方括号编号用于追溯证据。", ""]
    for i, s in enumerate(sample["sessions"]):
        lines.append(f"## 第 {s['day']} 天 · {s['id']}")
        for msg in s["messages"]:
            lines.append(f"- [{msg['id']}] {'学生' if msg['role']=='student' else '教师'}：{msg['content']}")
        for p in sample["checkpoints"]:
            if p["session_count"] == i + 1:
                lines += ["", f"**独立检查点 {p['id']}**：{p['query']}",
                          "（在此截断历史；各系统的回答不写回后续历史。）", ""]
    lines += ["## 单独保存的参考规则（不提供给被测模型）", ""]
    for r in refs:
        if r["checkpoint_id"].startswith(sample["id"]):
            lines += [f"### {r['checkpoint_id']} / {r['stage']}",
                      "需覆盖的事实：" + "；".join(" / ".join(g) for g in r["required_fact_groups"]),
                      "允许动作：" + "；".join(r["acceptable_teaching_actions"]),
                      "不能声称：" + "；".join(r["prohibited_claims"]), ""]
    (out / "sample.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT)
    print(json.dumps(build(ap.parse_args().out), ensure_ascii=False, indent=2))
