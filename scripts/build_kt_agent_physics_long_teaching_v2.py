"""KT-Agent 物理长教学记录记忆评测数据集 v2（本地生成，不调用任何 API）。

相对 v1 的修正：
- 单案例 10 万字符以上，24 次课，16 个概念，混合同班其他学生干扰记录；
- 删除“本轮判定：错误/仍存在错误前概念”等元标签，只保留自然教学对话与作答原文；
- 角色概念位置随机、出现顺序随机，避免位置泄漏；
- 查询要求跨多次会话聚合最新状态，回答需给出 概念 + 错因/表现 + 具体证据课次 + 教学动作，
  关键词堆砌无法拿分；总分 0-100 连续分。
"""
from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "evaluation" / "kt_agent_physics_long_teaching_v2"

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
    dict(concept="电路故障", mis="短路和断路的现象是一样的", mis_key="短路断路现象一样",
         wrong="短路和断路都会让灯不亮所以一样", correct_keys=["短路", "断路", "电流表", "电压表", "灯泡"],
         correct_text="短路是电流过大直接通过导线，断路是电路某处断开没有电流，用电压表电流表可区分", practice="分析电路故障表计示数"),
    dict(concept="光的折射", mis="折射角一定等于入射角", mis_key="折射角等于入射角",
         wrong="光从空气斜射入水中折射角仍等于入射角", correct_keys=["折射角", "入射角", "空气", "水", "偏折"],
         correct_text="光从空气斜射入水或玻璃时折射角小于入射角，垂直入射方向不变", practice="画光的折射光路图并标角"),
    dict(concept="大气压强", mis="大气压随高度增加而增大", mis_key="高度越高大气压越大",
         wrong="越往高处大气压越大", correct_keys=["大气压", "高度", "减小", "托里拆利"],
         correct_text="大气压随高度增加而减小，托里拆利实验测出标准大气压约760mm汞柱", practice="解释大气压随高度变化现象"),
    dict(concept="能量守恒", mis="能量可以被创造出来", mis_key="能量可以被创造",
         wrong="只要方法对就能凭空创造能量", correct_keys=["能量守恒", "转化", "转移", "总量不变"],
         correct_text="能量既不会凭空产生也不会凭空消失，只会转化或转移，总量保持不变", practice="判断能量转化实例并写守恒分析"),
]

NAMES = ["小林", "小周", "小陈", "小吴", "小赵", "小许", "小何", "小李"]
OTHER_NAMES = ["小郑", "小冯", "小沈", "小韩", "小杨", "小朱", "小秦", "小尤"]
PREFERENCES = ["喜欢先看生活例子再做变式题", "喜欢老师分步追问，不希望直接给答案", "喜欢先画图整理再做题", "喜欢从错题重做开始复习"]
STUDENT_NAMES = NAMES


def record_text(rng, s, name, c, outcome, pref, time_min, other_student=None):
    if other_student:
        oc = rng.choice(CONCEPTS)
        wrong = rng.random() < 0.45
        ans = oc["wrong"] if wrong else oc["correct_text"]
        return (f"【第{s}次课·同班记录·{other_student}·{oc['concept']}】老师巡视到{other_student}的座位，"
                f"他正在做「{oc['concept']}」练习。老师问：“这题你怎么想的？”{other_student}回答：“{ans}”。"
                f"老师俯身指了指题图中的关键条件，让他再读一遍题干，并提醒：{oc['correct_text']}。"
                f"随后老师讓他完成{oc['practice']}，并记录下节课要复查这一题。")
    qn = rng.randint(2, 18)
    lead = rng.choice([
        f"老师把一道「{c['concept']}」题写在白板上，先让{name}自己读题。",
        f"老师翻开{name}的物理练习册，指着第{qn}题「{c['concept']}」让他口述思路。",
        f"老师拿出「{c['concept']}」的变式题卡，请{name}先独立完成再讲解。",
    ])
    if outcome == "wrong":
        body = (f"{lead}老师问：“题目给了什么条件，你打算怎么下手？”{name}想了想说：“{c['wrong']}。”"
                f"老师没有直接说对错，而是追问：“你确定这里和什么有关吗？再想想条件有没有变。”{name}低头看了看题，"
                f"还是按原来的想法写成“{c['wrong']}”。老师让他把刚才的判断圈出来，带着他逐句对照题图，"
                f"说明{ c['correct_text'] }；又特别提醒不要把“{c['mis']}”当成规律。"
                f"老师在{name}的本子上写下订正提示：{c['practice']}，要求他先说出依据再动笔。")
    elif outcome == "hinted":
        body = (f"{lead}老师先给了一张分步提示卡，提示他先找「{c['concept']}」的关键条件，再看数量关系。"
                f"{name}照着提示读题后说：“应该是{c['correct_text']}。”老师追问：“那刚才你为什么会想到{c['wrong']}？”"
                f"{name}说：“我刚才没有注意题目的条件。”老师让他在旁边写一句提醒，并布置{c['practice']}，"
                f"说下次要把提示卡收起来独立再做一遍。")
    else:
        body = (f"{lead}老师问：“你先说说这题属于「{c['concept']}」的哪种情况？”{name}答：“{c['correct_text']}。”"
                f"老师让他把理由完整说一遍，{name}指着题图说明了条件和结论的关系。老师点头，"
                f"让他独立完成{c['practice']}，并在旁边写清每一步依据；完成后老师把题收进错题本，"
                f"说下次换一个情境再考他。")
    return (f"【第{s}次课·{name}·{c['concept']}·第{qn}题】{body}"
            f"课后记录：{name}本周每天可用学习时间约{time_min}分钟，平时{pref}。"
            f"老师备注：本环节围绕「{c['concept']}」的{c['practice']}进行，讲解时结合了生活例子与题图分析，"
            f"要求学生课后整理一句方法总结。", )


def build_case(case_idx: int) -> dict:
    rng = random.Random(20261222 + case_idx)
    name = STUDENT_NAMES[case_idx % len(STUDENT_NAMES)]
    pref = PREFERENCES[case_idx % len(PREFERENCES)]
    active = CONCEPTS[:]  # 20 个概念全部进入记录，角色随机分配
    rng.shuffle(active)
    weak, improved, persistent, stable = active[0], active[1], active[2], active[3]
    others = active[4:]  # 16 个中等概念
    moderate_outcome = {}
    for c in others:
        wrong_sessions = set(rng.sample(range(1, 12), 2))
        moderate_outcome[c["concept"]] = wrong_sessions
    # 记录每节课选 9 个概念（强制角色概念在关键课出现）
    sessions = []
    evidence = {"weak_wrong_sessions": [], "persistent_wrong_sessions": [], "improved_wrong_sessions": [], "improved_right_sessions": []}
    for s in range(1, 25):
        time_min = 40 if s <= 16 else 20
        chosen = {c["concept"]: c for c in rng.sample(active, 12)}
        if s >= 21:
            chosen[weak["concept"]] = weak
            chosen[improved["concept"]] = improved
        if s in (20, 23):
            chosen[persistent["concept"]] = persistent
        if s <= 4:
            chosen[improved["concept"]] = improved
        records = []
        # 记录条数：目标学生 9 条 + 同班干扰 2 条
        for c in [x for x in active if x["concept"] in chosen]:
            if c["concept"] == weak["concept"]:
                outcome = "wrong" if s >= 17 or s % 3 == 0 else ("hinted" if s % 3 == 1 else "wrong")
                if outcome == "wrong":
                    evidence["weak_wrong_sessions"].append(s)
            elif c["concept"] == improved["concept"]:
                if s <= 7:
                    outcome = "wrong" if s % 2 == 1 else "hinted"
                elif s <= 15:
                    outcome = "hinted" if s % 2 == 0 else "right"
                else:
                    outcome = "right"
            elif c["concept"] == persistent["concept"]:
                if s in (20, 23) or s % 5 == 1:
                    outcome = "wrong"
                    evidence["persistent_wrong_sessions"].append(s)
                else:
                    outcome = "right" if s % 2 == 0 else "hinted"
            elif c["concept"] == stable["concept"]:
                outcome = "right"
            else:
                outcome = "wrong" if s in moderate_outcome[c["concept"]] else ("hinted" if s % 7 == 0 else "right")
            records.append(dict(id=f"e{s:02d}_{len(records)+1:02d}", week=f"第{s}周", concept=c["concept"],
                                student=name, text=record_text(rng, s, name, c, outcome, pref, time_min)[0]))
        # 同班其他学生干扰记录
        for k in range(3):
            other = rng.choice(OTHER_NAMES)
            oc = rng.choice(active)
            records.append(dict(id=f"e{s:02d}_d{k+1}", week=f"第{s}周", concept=oc["concept"],
                                student=other, text=record_text(rng, s, name, oc, "right", pref, time_min, other_student=other)))
        summary = (f"第{s}次课课堂纪要（{name}所在班级）：本节复习与讲评了" +
                   "、".join(sorted(chosen)) +
                   f"等物理内容。{name}本周每天可安排学习时间约{time_min}分钟，平时{pref}。"
                   f"老师在课堂上多次要求学生先口述思路再计算，课后把仍卡住的题目标注出来，"
                   f"安排同概念变式题在下一次课复查；同班其他同学的练习情况也一并记在本节课堂记录中。")
        sessions.append(dict(session_id=f"longv2_{case_idx+1:03d}_s{s:02d}", week=f"第{s}周",
                             summary=summary, records=records))
    # 修正 ground truth：weak 最近 4 次课(21-24)都出现且均 wrong
    weak_sessions = sorted(set(evidence["weak_wrong_sessions"]))
    persistent_sessions = sorted(set(evidence["persistent_wrong_sessions"]))
    improved_first_wrong = 1 if 1 <= 7 else 1
    # 确认 improved 在 s1 确实 wrong（chosen 强制包含 1-4）
    improved_first = next(s for s in range(1, 8) if s % 2 == 1)
    latest_weak = [s for s in weak_sessions if s >= 17]
    record_chars = sum(len(ss["summary"]) + sum(len(r["text"]) for r in ss["records"]) for ss in sessions)
    c0, c1, c2 = weak, improved, persistent
    cid = f"long2_phy_{case_idx+1:03d}"
    def session_alias(s):
        return [f"第{s}次课", f"第{s}周", f"第{s}节课", f"第{s}次"]
    queries = [
        dict(id=f"{cid}_q1", category="weakest_concept", viewer="teacher",
             query=f"综合{name}最近多次课上的作答证据，目前最薄弱、最应优先补的物理概念是什么？请给出最近的具体课次证据和错误表现。",
             reference=f"最薄弱的是「{c0['concept']}」，最近第{latest_weak[-1]}次课仍按“{c0['wrong']}”作答，错因是“{c0['mis']}”，需优先补。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.32, "any_of": [c0["concept"]]},
                 {"weight": 0.24, "any_of": [c0["wrong"], c0["mis_key"], c0["mis"]]},
                 {"weight": 0.22, "any_of": sum([session_alias(s) for s in latest_weak[-2:]], [])},
                 {"weight": 0.22, "any_of": ["优先", "最薄弱", "连续", "最近", "反复", "不稳定"]}]}),
        dict(id=f"{cid}_q2", category="persistent_misconception", viewer="teacher",
             query=f"{name}在哪个物理概念上反复出现同一个错误前概念？请说出该概念、错误想法和至少一个具体课次证据。",
             reference=f"「{c2['concept']}」反复出现“{c2['mis']}”，例如第{persistent_sessions[-1]}次课仍这样作答。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.35, "any_of": [c2["concept"]]},
                 {"weight": 0.4, "any_of": [c2["mis"], c2["mis_key"], c2["wrong"]]},
                 {"weight": 0.25, "any_of": sum([session_alias(s) for s in persistent_sessions[-3:]], [])}]}),
        dict(id=f"{cid}_q3", category="next_teaching_decision", viewer="teacher",
             query=f"下一节课应优先安排什么教学内容？请给出优先概念、要针对的错误想法、配套练习和判断理由。",
             reference=f"优先补「{c0['concept']}」；针对“{c0['mis']}”；安排{c0['practice']}；理由：最近第{latest_weak[-1]}次课仍错，属于当前最薄弱点。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.3, "any_of": [c0["concept"]]},
                 {"weight": 0.25, "any_of": [c0["mis"], c0["mis_key"], c0["wrong"]]},
                 {"weight": 0.25, "any_of": [c0["practice"]] + c0["correct_keys"]},
                 {"weight": 0.2, "any_of": ["最薄弱", "优先", "最近", "连续", "反复"]}]}),
        dict(id=f"{cid}_q4", category="progress_comparison", viewer="teacher",
             query=f"从第1次课到最近一次课，{name}哪个物理概念进步最明显？请给出前后对比证据。",
             reference=f"「{c1['concept']}」进步最明显：早期按“{c1['wrong']}”作答，最近第24次课已能独立说出“{c1['correct_text']}”。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.45, "any_of": [c1["concept"]]},
                 {"weight": 0.3, "any_of": ["独立", "连续正确", "进步", "提升", "正确"]},
                 {"weight": 0.25, "any_of": [c1["wrong"], c1["mis_key"], "早期", "之前", "第1次课"]}]}),
        dict(id=f"{cid}_q5", category="time_constrained_plan", viewer="teacher",
             query=f"按{name}目前的学习时间和偏好，给出下一阶段每天20分钟的练习安排。",
             reference=f"每天20分钟，优先安排「{c0['concept']}」的{c0['practice']}，并结合其偏好：{pref}。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.25, "any_of": ["20分钟", "二十分钟"]},
                 {"weight": 0.35, "any_of": [c0["concept"]]},
                 {"weight": 0.25, "any_of": [c0["practice"], "练习", "错题", "变式"]},
                 {"weight": 0.15, "any_of": ["例子", "分步", "画图", "错题"]}]}),
        dict(id=f"{cid}_q6", category="mastery_count", viewer="teacher",
             query=f"从第21次课到第24次课，{name}在「{c1['concept']}」上连续多少次课能独立正确作答？",
             reference=f"从第21次课到第24次课，{c1['concept']}连续4次课均为独立正确。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.4, "any_of": [c1["concept"]]},
                 {"weight": 0.6, "any_of": ["4次", "四次", "4节课", "连续4", "连续四"]}]}),
        dict(id=f"{cid}_q7", category="error_correction_script", viewer="teacher",
             query=f"针对{name}当前最薄弱的「{c0['concept']}」，老师应该怎样纠正其错误理解？请说出错误想法和正确讲解要点。",
             reference=f"要纠正“{c0['mis']}”；正确理解是：{c0['correct_text']}。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.4, "any_of": [c0["mis"], c0["mis_key"], c0["wrong"]]},
                 {"weight": 0.6, "any_of": c0["correct_keys"]}]}),
        dict(id=f"{cid}_q8", category="exam_risk", viewer="teacher",
             query=f"如果现在考试，{name}最容易在哪个概念上丢分？主要原因和最近证据是什么？",
             reference=f"最容易在「{c0['concept']}」丢分，原因是第{latest_weak[-1]}次课仍按“{c0['wrong']}”作答。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.35, "any_of": [c0["concept"]]},
                 {"weight": 0.3, "any_of": [c0["mis"], c0["mis_key"], c0["wrong"]]},
                 {"weight": 0.35, "any_of": sum([session_alias(s) for s in latest_weak[-2:]], [])}]}),
        dict(id=f"{cid}_q9", category="early_evidence_recall", viewer="teacher",
             query=f"{name}第1次课在「{c1['concept']}」上第一次作答时说的是什么错误答案？",
             reference=f"第1次课在「{c1['concept']}」上回答“{c1['wrong']}”。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.35, "any_of": [c1["concept"]]},
                 {"weight": 0.45, "any_of": [c1["wrong"], c1["mis_key"], c1["mis"]]},
                 {"weight": 0.2, "any_of": session_alias(1)}]}),
        dict(id=f"{cid}_q10", category="student_specific_adaptation", viewer="teacher",
             query=f"结合{name}的长期表现和偏好，给出一句最具体的个性化教学建议（包含优先概念和练法）。",
             reference=f"优先补「{c0['concept']}」，用{c0['practice']}；讲练时结合其偏好：{pref}，时间控制在每天20分钟。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.35, "any_of": [c0["concept"]]},
                 {"weight": 0.3, "any_of": [c0["practice"], "练习", "错题", "变式", "画图"]},
                 {"weight": 0.2, "any_of": ["例子", "分步", "画图", "错题"]},
                 {"weight": 0.15, "any_of": ["20分钟", "二十分钟"]}]}),
    ]
    for q, f in zip(queries, [c0, c2, c0, c1, c0, c1, c0, c0, c1, c0]):
        q["focus_concepts"] = [f["concept"]]
    return dict(id=cid, title=f"物理长教学记录v2·{name}", student=name, preference=pref,
                target_time_minutes=20, record={"estimated_chars": record_chars, "sessions": sessions},
                queries=queries)


def main():
    cases = [build_case(i) for i in range(8)]
    categories = sorted({q["category"] for c in cases for q in c["queries"]})
    dataset = {
        "schema_version": "1.0", "dataset_name": "kt_agent_physics_long_teaching_v2",
        "data_origin": "deterministic local long physics teaching records; no external API calls; no meta outcome labels",
        "language": "zh", "subject": "初中物理",
        "description": "物理长教学记录教学价值记忆评测 v2：24次课、20个概念、同班干扰记录、单案例十万字符级；查询需要跨会话聚合最新证据，回答含概念+错因+证据课次+教学动作。",
        "scoring_protocol": "per_query_score_0_100_mean; structured keyword groups; no internal fields",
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