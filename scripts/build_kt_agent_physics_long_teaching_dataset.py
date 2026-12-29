"""生成KT-Agent物理长教学记录记忆评测数据集 v1（本地确定性生成，不调用任何外部API）。

每个场景是一条 1.5万~3万字符的多会话真实教学记录（8个物理概念 × 6次课，
包含课堂讲解、学生作答、错因分析、指导语、课后备注、时间安排变化等）；
查询聚焦教学价值：诊断最薄弱概念、识别持续错因、制定下一步教学决策、
比较进步、制定时间受限练习计划、纠错话术、考试风险等。
"""
from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "evaluation" / "kt_agent_physics_long_teaching_v1"

CONCEPTS = [
    dict(concept="欧姆定律", mis="电压越大电阻就越大", mis_key="电压越大电阻越大",
         wrong="电压越大电阻越大", correct_keys=["电阻", "导体本身", "电压", "不变"],
         correct_text="电阻是导体本身的性质，不随电压、电流改变，计算用I=U/R", practice="画等效电路图并做欧姆定律计算"),
    dict(concept="浮力", mis="漂浮的物体浮力小于重力", mis_key="漂浮浮力小于重力",
         wrong="漂浮物体浮力小于重力", correct_keys=["浮力", "重力", "等于", "阿基米德"],
         correct_text="漂浮和悬浮时浮力等于重力，计算用阿基米德原理F浮=ρ液gV排", practice="画浮力受力示意图并分析浮沉条件"),
    dict(concept="杠杆平衡", mis="力臂就是支点到力的作用点的距离", mis_key="力臂是支点到作用点距离",
         wrong="力臂等于支点到作用点距离", correct_keys=["力臂", "垂直距离", "作用线", "F1L1"],
         correct_text="力臂是支点到力的作用线的垂直距离，平衡条件F1L1=F2L2", practice="画杠杆力臂图并验证平衡条件"),
    dict(concept="压强", mis="压力一定等于物体的重力", mis_key="压力等于重力",
         wrong="压力一定等于重力", correct_keys=["压力", "重力", "不一定", "受力面积", "p=ρgh"],
         correct_text="压力不一定等于重力，液体压强用p=ρgh，固体压强用p=F/S", practice="做压强对比题并写受力分析"),
    dict(concept="速度", mis="平均速度就是速度的平均值", mis_key="平均速度等于速度平均值",
         wrong="平均速度取各段速度平均值", correct_keys=["平均速度", "总路程", "总时间", "s/t"],
         correct_text="平均速度等于总路程除以总时间，不能直接对各段速度求平均", practice="做平均速度计算并统一单位"),
    dict(concept="密度", mis="密度和物体的质量成正比", mis_key="密度与质量成正比",
         wrong="质量越大密度越大", correct_keys=["密度", "物质特性", "m-V", "斜率"],
         correct_text="密度是物质本身的特性，同种物质密度不变，m-V图像斜率表示密度", practice="读m-V图像并计算密度"),
    dict(concept="功和功率", mis="只要用力就一定做了功", mis_key="有力就一定做功",
         wrong="只要用力就一定做功", correct_keys=["做功", "位移", "力的方向", "P=W/t"],
         correct_text="做功需要力且在力的方向上有位移，功率P=W/t表示做功快慢", practice="判断做功实例并计算功率"),
    dict(concept="光的反射", mis="反射角是光线与镜面的夹角", mis_key="反射角是与镜面夹角",
         wrong="反射角等于光线与镜面夹角", correct_keys=["反射角", "法线", "入射角", "光路可逆"],
         correct_text="入射角和反射角都是光线与法线的夹角，三线共面、两角相等", practice="画反射光路图并标法线"),
    dict(concept="凸透镜成像", mis="物体离凸透镜越近像一定越大", mis_key="物距越小像一定越大",
         wrong="物距越小像一定越大", correct_keys=["物距", "焦距", "实像", "虚像", "区间"],
         correct_text="凸透镜成像要分物距区间，u>2f倒立缩小实像，f<u<2f倒立放大实像，u<f正立放大虚像", practice="画凸透镜成像光路并列规律表"),
    dict(concept="物态变化", mis="蒸发需要达到沸点才会发生", mis_key="蒸发需要达到沸点",
         wrong="蒸发只在沸点发生", correct_keys=["蒸发", "任何温度", "沸腾", "沸点", "吸热"],
         correct_text="蒸发在任何温度都能发生且吸热，沸腾需要达到沸点并持续吸热", practice="判断生活现象属于哪种物态变化"),
    dict(concept="比热容", mis="比热容大的物质吸收热量一定少", mis_key="比热容大吸热一定少",
         wrong="比热容越大吸热越少", correct_keys=["比热容", "质量", "温度变化", "Q=cmΔt"],
         correct_text="吸热多少由比热容、质量和温度变化共同决定Q=cmΔt", practice="做比热容计算并解释生活现象"),
    dict(concept="串并联电路", mis="并联电路各处电流都相等", mis_key="并联电流处处相等",
         wrong="并联电路各处电流相等", correct_keys=["串联", "并联", "干路", "支路", "电压"],
         correct_text="串联电流处处相等，并联各支路电压相等，干路电流等于各支路电流之和", practice="画串并联电路并标电流电压"),
    dict(concept="机械效率", mis="机械效率越高做功越快", mis_key="机械效率高做功快",
         wrong="机械效率越高做功越快", correct_keys=["机械效率", "有用功", "总功", "功率", "快慢"],
         correct_text="机械效率是有用功占总功的比例，功率才表示做功快慢", practice="做滑轮组机械效率计算"),
    dict(concept="电功率", mis="额定功率就是实际功率", mis_key="额定功率等于实际功率",
         wrong="额定功率就是实际功率", correct_keys=["额定功率", "实际功率", "额定电压", "实际电压", "P=UI"],
         correct_text="额定功率是额定电压下的功率，实际功率随实际电压变化，P=UI", practice="做电功率计算并区分额定与实际"),
    dict(concept="牛顿第一定律", mis="物体运动需要力来维持", mis_key="运动需要力维持",
         wrong="物体运动需要力来维持", correct_keys=["力", "改变", "运动状态", "惯性"],
         correct_text="力是改变物体运动状态的原因，不是维持运动的原因，一切物体都有惯性", practice="分析惯性现象并写受力说明"),
    dict(concept="声音的特性", mis="声音越大音调就越高", mis_key="声音大音调就高",
         wrong="响度越大音调越高", correct_keys=["音调", "频率", "响度", "振幅", "音色"],
         correct_text="音调由频率决定，响度由振幅和距离决定，音色由材料和结构决定", practice="判断生活情境对应声音哪个特性"),
]

STUDENT_NAMES = ["小林", "小周", "小陈", "小吴", "小赵", "小许", "小何", "小李", "小郑", "小冯", "小沈", "小韩"]
PREFERENCES = ["喜欢先用生活例子理解，再做变式题", "喜欢老师分步骤追问，不希望直接给答案",
               "喜欢画图整理知识，再配套计算题", "喜欢先做错题重做，再看总结"]


def build_case(case_idx: int) -> dict:
    rng = random.Random(20261221 + case_idx)
    name = STUDENT_NAMES[case_idx % len(STUDENT_NAMES)]
    pref = PREFERENCES[case_idx % len(PREFERENCES)]
    picked = [CONCEPTS[(case_idx * 3 + j) % len(CONCEPTS)] for j in range(8)]
    roles = ["weak", "improved", "persistent", "stable", "moderate"] + ["moderate"] * 3
    role_of = {picked[j]["concept"]: roles[j] for j in range(8)}
    # 每题 6 次课，每次课为 8 个概念各生成一条教学记录；文本刻意长、细节多，整条记录上万字符
    plan = {
        "weak": {1: "wrong", 2: "wrong", 3: "hinted", 4: "wrong", 5: "wrong", 6: "wrong"},
        "improved": {1: "wrong", 2: "wrong", 3: "hinted", 4: "right", 5: "right", 6: "right"},
        "persistent": {1: "wrong", 2: "right", 3: "wrong", 4: "right", 5: "wrong", 6: "wrong"},
        "stable": {s: "right" for s in range(1, 7)},
        "moderate": {1: "right", 2: "wrong" if rng.random() < 0.4 else "right", 3: "hinted", 4: "right",
                     5: "right", 6: "right"},
    }
    sessions = []
    for s in range(1, 7):
        entries = []
        t = 1000 * s
        budget_before = 40 if s <= 3 else 20
        for j, c in enumerate(picked):
            role = role_of[c["concept"]]
            outcome = plan[role].get(s, "right")
            is_target = (c["concept"] == picked[0]["concept"] and s >= 4)
            qnum = rng.randint(3, 15)
            if outcome == "wrong":
                student_ans = c["wrong"]
                verdict = "错误"
                feedback = (f"老师先不直接给答案，而是追问：“{c['concept']}里最关键的条件是什么？”学生仍回答“{c['wrong']}”。"
                            f"老师指出错因是“{c['mis']}”，并讲解正确理解：{c['correct_text']}。"
                            f"随后老师安排一步引导练习：{c['practice']}，要求学生口述理由后再动笔。")
                error_flag = True
            elif outcome == "hinted":
                student_ans = "在老师提示后能说出正确方向，但自己独立作答仍犹豫"
                verdict = "提示下正确"
                feedback = (f"老师用分步提示卡引导学生回忆“{c['concept']}”的判断依据，学生最终说出要点：{c['correct_text']}。"
                            f"老师强调这不算独立掌握，下次需在无提示条件下重做：{c['practice']}。")
                error_flag = False
            else:
                student_ans = c["correct_text"]
                verdict = "独立正确"
                feedback = (f"学生独立完成“{c['concept']}”变式题，能清楚说明理由：“{c['correct_text']}”。"
                            f"老师肯定其思路，并要求课后用一句话把方法写进错题本，再完成同类练习：{c['practice']}。")
                error_flag = False
            text = (f"【第{s}次课·{c['concept']}·第{qnum}题】本环节学习目标：掌握「{c['concept']}」的核心概念与常见题型。"
                    f"老师先结合生活情境引入，询问学生对该概念的理解；学生{name}回答：{student_ans}。"
                    f"本轮判定：{verdict}。{feedback}"
                    f"课堂观察：学生当前学习偏好是“{pref}”，每天可用学习时间约{budget_before}分钟。"
                    f"老师记录：{'该生仍存在错误前概念，需要下节课继续追踪。' if error_flag else '该环节达成度尚可。'}"
                    f"易错提醒：{c['mis']}；正确要点：{c['correct_text']}。")
            entries.append(dict(id=f"e{s}_{j+1:02d}", session=s, time=f"第{s}周", concept=c["concept"],
                                kind="exercise_feedback", outcome=outcome, text=text))
        session_summary = (f"第{s}次课课堂总结：{name}本节课围绕" + "、".join(c["concept"] for c in picked) +
                           f"进行练习与讲评。老师观察到该生偏好“{pref}”，本周每天可学约{budget_before}分钟。"
                           f"课堂中重点强调了各概念的错因辨析、独立作答标准和课后复习安排；"
                           f"对仍出错的概念要求下节课先做无提示重测，对已独立正确的概念安排变式迁移题，"
                           f"并提醒学生把错题按概念归档，避免只记答案不记思路。")
        sessions.append(dict(session_id=f"case_{case_idx+1:03d}_s{s}", week=f"第{s}周",
                             summary=session_summary, records=entries))
    record_chars = sum(len(s["summary"]) + sum(len(r["text"]) for r in s["records"]) for s in sessions)
    c0, c1, c2, c3 = picked[0], picked[1], picked[2], picked[3]
    cid = f"long_phy_{case_idx+1:03d}"
    queries = [
        dict(id=f"{cid}_q1", category="weakest_concept", viewer="teacher",
             query=f"综合{name}最近几次课的表现，目前最薄弱、最需要优先补的物理概念是什么？请结合记录说明。",
             reference=f"最薄弱的是「{c0['concept']}」，近期连续多次出错，错因是「{c0['mis']}」。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.6, "any_of": [c0["concept"]]},
                 {"weight": 0.4, "any_of": [c0["mis_key"], "错误", "错因", "薄弱", "不稳定", "正确率低"]}]}),
        dict(id=f"{cid}_q2", category="persistent_misconception", viewer="teacher",
             query=f"{name}至今仍反复出现的错误前概念是什么？出现在哪个概念上？",
             reference=f"「{c2['concept']}」上反复出现错误前概念：{c2['mis']}。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.5, "any_of": [c2["concept"]]},
                 {"weight": 0.5, "any_of": [c2["mis_key"], c2["wrong"], c2["mis"]]}]}),
        dict(id=f"{cid}_q3", category="next_teaching_decision", viewer="teacher",
             query=f"下一节课应优先安排什么教学内容？请说明错因和配套练习。",
             reference=f"优先补「{c0['concept']}」，针对错因「{c0['mis']}」，安排{c0['practice']}。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.4, "any_of": [c0["concept"]]},
                 {"weight": 0.3, "any_of": [c0["mis_key"], c0["wrong"], c0["mis"]]},
                 {"weight": 0.3, "any_of": [c0["practice"]] + c0["correct_keys"]}]}),
        dict(id=f"{cid}_q4", category="progress_comparison", viewer="teacher",
             query=f"从第1次课到最近一次课，{name}哪个物理概念进步最明显？",
             reference=f"「{c1['concept']}」进步最明显，从早期出错到近3次连续独立正确。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.6, "any_of": [c1["concept"]]},
                 {"weight": 0.4, "any_of": ["连续正确", "独立正确", "进步", "提升", "3次", "三次"]}]}),
        dict(id=f"{cid}_q5", category="time_constrained_plan", viewer="teacher",
             query=f"按{name}目前的学习时间和偏好，给出下一阶段每天20分钟的练习安排。",
             reference=f"每天20分钟，优先练「{c0['concept']}」和{c0['practice']}，并结合其偏好：{pref}。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.3, "any_of": ["20分钟", "二十分钟"]},
                 {"weight": 0.4, "any_of": [c0["concept"]]},
                 {"weight": 0.3, "any_of": [c0["practice"], "练习", "错题", "变式"]}]}),
        dict(id=f"{cid}_q6", category="mastery_count", viewer="teacher",
             query=f"{name}对「{c1['concept']}」最近已经连续独立做对几次？",
             reference="3次",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 1.0, "any_of": ["3次", "三次", "连续3", "连续三"]}]}),
        dict(id=f"{cid}_q7", category="error_correction_script", viewer="teacher",
             query=f"针对{name}当前最薄弱的「{c0['concept']}」，老师应该怎样纠正其错误理解？",
             reference=f"要纠正的错误是「{c0['mis']}」，正确理解：{c0['correct_text']}。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.4, "any_of": [c0["mis_key"], c0["wrong"], c0["mis"]]},
                 {"weight": 0.6, "any_of": c0["correct_keys"]}]}),
        dict(id=f"{cid}_q8", category="exam_risk", viewer="teacher",
             query=f"如果现在考试，{name}最容易在哪个概念上丢分？主要原因是什么？",
             reference=f"最可能在「{c0['concept']}」丢分，原因是反复出现「{c0['mis']}」。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.6, "any_of": [c0["concept"]]},
                 {"weight": 0.4, "any_of": [c0["mis"], c0["mis_key"], c0["wrong"], "错因", "反复出错"]}]}),
        dict(id=f"{cid}_q9", category="early_evidence_recall", viewer="teacher",
             query=f"{name}第1次课在「{c1['concept']}」上第一次答错时的具体错误答案是什么？",
             reference=f"在「{c1['concept']}」上第一次答错是：{c1['wrong']}",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.4, "any_of": [c1["concept"]]},
                 {"weight": 0.6, "any_of": [c1["wrong"], c1["mis_key"], c1["mis"]]}]}),
    ]
    return dict(id=cid, title=f"物理长教学记录·{name}", student=name, preference=pref,
                target_time_minutes=20,
                record={"estimated_chars": record_chars, "sessions": sessions}, queries=queries)


def main():
    cases = [build_case(i) for i in range(12)]
    categories = sorted({q["category"] for c in cases for q in c["queries"]})
    dataset = {
        "schema_version": "1.0", "dataset_name": "kt_agent_physics_long_teaching_v1",
        "data_origin": "deterministic local synthetic long physics teaching records; no external API calls",
        "language": "zh", "subject": "初中物理",
        "description": "面向教学价值的物理长教学记录记忆评测：每个案例包含6次课、8个物理概念、上万字符教学记录，查询聚焦诊断/教学决策/纠错/风险/长期证据回忆。",
        "scoring_protocol": "per_query_score_0_100_mean; keyword_groups partial credit; no internal fields",
        "categories": categories, "n_cases": len(cases),
        "n_queries": sum(len(c["queries"]) for c in cases),
        "record_chars_stats": {
            "min": min(c["record"]["estimated_chars"] for c in cases),
            "max": max(c["record"]["estimated_chars"] for c in cases),
            "mean": round(sum(c["record"]["estimated_chars"] for c in cases) / len(cases)),
        },
        "cases": cases,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "dataset.json"
    out.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"out": str(out), "n_cases": dataset["n_cases"], "n_queries": dataset["n_queries"],
                      "record_chars_stats": dataset["record_chars_stats"], "categories": categories},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()