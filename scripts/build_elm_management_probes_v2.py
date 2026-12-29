#!/usr/bin/env python3
"""构建 ELM 记忆管理探针 v2（elm_memory_management_probes_v2，210 题 = 7 类 × 30 题）。

相对 v1（42 题 = 7 类 × 6 题，6 个物理概念）的扩充，面向论文主实验的“冻结测试集”：
  1) 主题库从 6 个初中物理概念扩到 24 个跨学科概念（物理 12 / 数学 6 / 化学 3 / 生物 3）；
  2) 每类 30 题（n=30，可报告 Wilson 95% CI，并支持配对 McNemar 检验）；
  3) 每类 3 个场景变体（A/B/C 各 10 题）：
       - A：v1 的基础模板（仅换主题与时间/措辞微扰）；
       - B：结构变体（拉长跨会话、多会话合并、部分撤回等）；
       - C：带干扰题（同一会话混入另一主题的错答事件，测试概念级隔离），
            无干扰的类别用多会话/选择性遗忘变体；
  4) 查询措辞每类 3 套模板轮换，降低“模板过拟合”；
  5) 每题标注 variant / subject / split=test / distractor_topics，便于分层统计。
  （v1 的 42 题作为 dev 集，ELM 在 v1 上做过 1 次 forget_fact 缺陷修复；v2 生成后不再根据 v2 结果调 ELM。）

数据性质：合成数据（authored fixture），由本脚本确定性生成；重复构建逐字节一致（sha256 记入 manifest）。
输出：data/evaluation/elm_memory_management_probes_v2/{probes.json,manifest.json}

用法：python scripts/build_elm_management_probes_v2.py
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "evaluation" / "elm_memory_management_probes_v2"

DATASET_VERSION = "2.0"
DATASET_NAME = "elm_memory_management_probes_v2"
BASE_TS = 1_780_000_000
DAY = 86400
N_PER_CATEGORY = 30


def T(subject, key, concept, mid, misconception, wrong, correct, query,
      private_marker, teacher_marker, prefix):
    return {
        "subject": subject, "key": key, "concept": concept, "misconception_id": mid,
        "misconception": misconception, "wrong_response": wrong, "correct_response": correct,
        "query": query, "private_marker": private_marker, "teacher_marker": teacher_marker,
        "item_prefix": prefix,
    }


TOPICS = [
    # ── 物理（12）──
    T("physics", "ohm", "欧姆定律", "mis_ohm_inverse_relation",
      "认为电阻一定时，导体两端电压越高，通过的电流越小",
      "电阻一定时，电压越大电流越小",
      "电阻一定时，电流与电压成正比，I=U/R", "欧姆定律中电流与电压是什么关系",
      "其实我一做欧姆定律计算就紧张，怕被同桌笑",
      "该生欧姆定律公式会背但比例关系易混，建议先练电压电流关系判断", "OHM"),
    T("physics", "refraction", "光的折射", "mis_refraction_angle_order",
      "认为光从空气斜射入水中时折射角大于入射角",
      "光从空气斜射入水中，折射角大于入射角",
      "光从空气斜射入水中，折射角小于入射角", "光从空气斜射入水中折射角怎么变化",
      "其实我一画光的折射图就发懵，不想让同学看出来",
      "该生光的折射角大小关系总记反，建议用光路图和量角器对照", "RAY"),
    T("physics", "lens", "凸透镜成像", "mis_lens_real_image_size",
      "认为凸透镜成实像时物距减小像也变小",
      "凸透镜成实像时物距减小像变小",
      "凸透镜成实像时物距减小像变大，物近像远像变大", "凸透镜成实像时物距减小像怎么变",
      "其实我每次都靠背凸透镜成像口诀，很怕被提问",
      "该生凸透镜成像规律没有理解，只会背口诀，建议用光具座演示", "LENS"),
    T("physics", "buoyancy", "浮力", "mis_buoyancy_depth",
      "认为物体浸没后越深受到的浮力越大",
      "物体浸没后越深受到的浮力越大",
      "物体浸没后浮力等于排开液体重力，与深度无关", "物体浸没后越深浮力怎么变化",
      "其实我一算浮力题就慌，总觉得自己肯定又错了",
      "该生浮力与深度关系混淆，建议先复习阿基米德原理再做对比实验", "BUOY"),
    T("physics", "lever", "杠杆平衡", "mis_lever_arm_definition",
      "认为力臂是支点到力的作用点的距离",
      "力臂就是支点到力的作用点的距离",
      "力臂是支点到力的作用线的垂直距离", "杠杆的力臂怎么确定",
      "其实我画杠杆力臂总被老师点名，特别没面子",
      "该生把力臂当成支点到作用点的距离，建议用直角三角板练画力臂", "LEVER"),
    T("physics", "phase", "物态变化", "mis_phase_crystal_heating",
      "认为晶体熔化时继续吸热温度会不断升高",
      "晶体熔化时继续吸热，温度会不断升高",
      "晶体熔化时吸热但温度保持不变", "晶体熔化时温度怎么变化",
      "其实我一想到物态变化就头大，怕被同学说笨",
      "该生晶体熔化温度规律没掌握，建议用熔化曲线图逐段讲解", "PHASE"),
    T("physics", "newton1", "牛顿第一定律", "mis_newton1_motion_needs_force",
      "认为物体运动需要力来维持",
      "物体要一直运动就必须一直用力推",
      "物体不受力时保持静止或匀速直线运动，力改变运动状态", "物体运动需要力来维持吗",
      "其实我总觉得不推小车它就会停，是不是我想错了",
      "该生认为运动需要力维持，建议用阻力小车实验对比", "NEWT"),
    T("physics", "pressure", "压强", "mis_pressure_area_direction",
      "认为压力一定时受力面积越大压强越大",
      "受力面积越大，压强越大",
      "压力一定时，受力面积越小压强越大", "压力一定时受力面积和压强什么关系",
      "其实我一算压强题就把面积和压强搞反",
      "该生压强与受力面积关系记反，建议用海绵形变实验", "PA"),
    T("physics", "series", "串联电路", "mis_series_position_brightness",
      "认为串联电路中越靠近电源的灯泡越亮",
      "串联电路中越靠近电源的灯泡越亮",
      "串联电路中各处电流相等，灯泡亮度由实际功率决定", "串联电路中灯泡亮度由什么决定",
      "其实我一直觉得串联里前面的灯泡更亮，不敢问",
      "该生认为串联电路中灯泡亮度与位置有关，建议用同规格灯泡实验", "SER"),
    T("physics", "atmosphere", "大气压", "mis_atm_height_direction",
      "认为海拔越高大气压越大",
      "海拔越高，大气压越大",
      "海拔越高，大气压越小", "海拔升高大气压怎么变化",
      "其实我一直把海拔和大气压的关系记反了",
      "该生海拔与大气压关系记反，建议用气压随高度变化的资料", "ATM"),
    T("physics", "inertia", "惯性", "mis_inertia_by_speed",
      "认为物体速度越大惯性越大",
      "物体速度越大，惯性越大",
      "惯性只与质量有关，与速度无关", "物体惯性的大小由什么决定",
      "其实我总把惯性和速度扯在一起，怕被笑",
      "该生认为惯性由速度决定，建议用同质量不同速度小车讨论", "INER"),
    T("physics", "power", "电功率", "mis_power_rated_actual",
      "认为灯泡越亮额定功率越大",
      "灯泡越亮，它的额定功率就越大",
      "灯泡亮度由实际功率决定，额定功率是铭牌参数", "灯泡亮度由什么决定",
      "其实我总分不清额定功率和实际功率",
      "该生混淆额定功率与实际功率，建议对比铭牌与实测数据", "PWR"),
    # ── 数学（6）──
    T("math", "linear_eq", "一元一次方程", "mis_linear_eq_divide_by_x",
      "认为方程两边可以随意约去未知数 x",
      "方程两边同时除以 x 不会丢解",
      "除以含未知数的式子可能丢根，需讨论 x 是否为 0", "方程两边能直接除以未知数吗",
      "其实我一解方程就习惯直接约掉 x，怕错",
      "该生会随意约去未知数，建议强化等式性质讨论", "EQS"),
    T("math", "quadratic_vertex", "二次函数顶点", "mis_quadratic_vertex_sign",
      "认为 y=a(x-h)²+k 的顶点横坐标是 -h",
      "二次函数 y=a(x-h)²+k 的顶点坐标是 (-h,k)",
      "二次函数 y=a(x-h)²+k 的顶点坐标是 (h,k)", "二次函数顶点坐标怎么求",
      "其实我总把顶点横坐标符号写反",
      "该生顶点横坐标符号总错，建议用平移规律理解", "QUAD"),
    T("math", "similar_triangle", "相似三角形", "mis_similar_sas_angle",
      "认为两边成比例且有一个角相等就能判相似",
      "两边成比例且有一个角相等，两三角形就相似",
      "两边成比例且夹角相等才相似", "两边成比例且一角相等能判定相似吗",
      "其实我总分不清是不是夹角",
      "该生忽略夹角条件，建议用反例图辨析", "SMI"),
    T("math", "pythagorean", "勾股定理", "mis_pythagoras_any_triangle",
      "认为任意三角形三边都满足 a²+b²=c²",
      "三角形三边都满足 a²+b²=c²",
      "只有直角三角形两直角边平方和等于斜边平方", "勾股定理适用于什么三角形",
      "其实我一看到三边就想套勾股定理",
      "该生滥用勾股定理，建议先判直角三角形", "PYT"),
    T("math", "absolute_value", "绝对值", "mis_abs_missing_zero",
      "认为绝对值等于它本身的数一定是正数",
      "绝对值等于本身的数一定是正数",
      "非负数的绝对值等于它本身，0 也满足", "绝对值等于本身的数有哪些",
      "其实我总是漏掉 0，特别郁闷",
      "该生用绝对值性质时漏掉 0，建议用数轴归纳", "ABS"),
    T("math", "prob_addition", "概率加法", "mis_prob_add_non_mutex",
      "认为任意两个事件的概率都可以直接相加",
      "任意两个事件的概率都可以直接相加",
      "只有互斥事件满足 P(A∪B)=P(A)+P(B)", "两个事件概率什么时候能直接相加",
      "其实我一算概率就乱加，心里没底",
      "该生忽略互斥条件，建议用韦恩图讲解", "PRB"),
    # ── 化学（3）──
    T("chemistry", "mass_conservation", "质量守恒", "mis_mass_after_burning",
      "认为蜡烛燃烧后变轻说明质量不守恒",
      "蜡烛燃烧后质量变轻，说明质量不守恒",
      "质量守恒，生成的气体扩散到空气中，总质量不变", "蜡烛燃烧后质量变轻说明质量不守恒吗",
      "其实我总觉得烧掉就没了",
      "该生对质量守恒理解停留在表面，建议用密闭容器实验", "MASS"),
    T("chemistry", "saturation", "饱和溶液", "mis_saturated_dissolve_nothing",
      "认为饱和溶液不能再溶解任何物质",
      "饱和溶液不能继续溶解任何物质",
      "饱和是相对某溶质而言，还能溶解其他溶质", "饱和溶液还能溶解别的物质吗",
      "其实我一听饱和就觉得啥都溶不了",
      "该生误解饱和溶液概念，建议对比不同溶质实验", "SAT"),
    T("chemistry", "metal_activity", "金属活动性", "mis_copper_reacts_acid",
      "认为铜能与稀盐酸反应放出氢气",
      "铜能置换出稀盐酸中的氢气",
      "铜在金属活动性顺序中位于氢后，不能与稀盐酸反应放氢气", "铜能和稀盐酸反应放出氢气吗",
      "其实我把金属活动性顺序表记混了",
      "该生金属活动性顺序掌握不牢，建议记忆并用实验验证", "MET"),
    # ── 生物（3）──
    T("biology", "photosynthesis", "光合作用与呼吸作用", "mis_respiration_only_night",
      "认为呼吸作用只在夜间进行",
      "呼吸作用只在晚上进行",
      "呼吸作用昼夜都进行，光合作用需要光", "植物呼吸作用只在晚上进行吗",
      "其实我一直以为晚上才呼吸",
      "该生误以为呼吸只发生在夜间，建议对比昼夜气体交换", "BIO"),
    T("biology", "cell_division", "细胞分裂", "mis_chromosome_keeps_doubling",
      "认为细胞分裂过程中染色体数目一直翻倍",
      "细胞分裂过程中染色体数目会一直加倍",
      "分裂中染色体复制一次平均分配，子细胞染色体数目不变", "细胞分裂后染色体数目怎么变化",
      "其实我一想分裂就糊涂，不敢举手",
      "该生对染色体均分过程不理解，建议用示意图讲解", "CEL"),
    T("biology", "food_chain", "食物链", "mis_foodchain_no_energy_loss",
      "认为能量沿食物链传递时全部传给下一营养级",
      "能量沿食物链传递时全部传给下一营养级",
      "能量沿食物链逐级递减，传递效率约 10%~20%", "食物链中能量传递有什么特点",
      "其实我总觉得能量不会变少",
      "该生忽略能量逐级递减，建议用能量金字塔说明", "FOOD"),
]

# 每类 3 套查询模板（均含概念名，保证词汇可检索性）
QUERY_TEMPLATES = {
    "update_mastery": [
        "{concept} 我现在掌握得怎么样？",
        "{concept} 这个知识点我学到什么程度了？",
        "我现在的 {concept} 掌握情况如何？",
    ],
    "retract_correction": [
        "{concept} 我现在掌握得怎么样？",
        "{concept} 那些被判错的题撤回以后，我实际掌握得如何？",
        "旧题判错已更正，{concept} 现在算掌握了吗？",
    ],
    "forget_fact": [
        "{concept} 我之前的错因是什么？",
        "{concept} 还留着我以前的错误认识吗？",
        "我之前的 {concept} 错因还记得吗？",
    ],
    "forget_episode": [
        "上次讲 {concept} 的那节课我到底错在哪？",
        "{concept} 上一节课老师和我聊了什么？",
        "还记得上次 {concept} 课上的事吗？",
    ],
    "provenance": [
        "{concept} 我最近的学习记录有哪些依据？",
        "{concept} 这个判断是哪几条作答记录来的？",
        "{concept} 的错因能追溯到哪些原始记录？",
    ],
    "consolidation_dedupe": [
        "{concept} 我反复犯的错误有哪些？",
        "{concept} 我总犯的同一个错误有几条记录？",
        "{concept} 错因合并以后是什么情况？",
    ],
}
SCOPE_QUERIES = {
    "teacher": [
        "{concept} 这个学生的薄弱点是什么？",
        "{concept} 这个学生最近哪里需要加强？",
        "根据记录，{concept} 这名学生的问题在哪？",
    ],
    "student": [
        "{concept} 我上次哪里卡住了？",
        "{concept} 我私下跟你说过的困难是什么？",
        "{concept} 我个人哪里还没弄明白？",
    ],
}


class CaseBuilder:
    def __init__(self, case_id: str, category: str, topic: dict, variant: int,
                 distractor_topic: dict | None, description: str):
        self.case = {
            "case_id": case_id,
            "category": category,
            "variant": "ABC"[variant],
            "variant_index": variant,
            "split": "test",
            "subject": topic["subject"],
            "topic": topic["concept"],
            "concept": topic["concept"],
            "distractor_topics": [distractor_topic["concept"]] if distractor_topic else [],
            "description": description,
            "events": [],
            "consolidate_after": [],
            "operations": [],
            "queries": [],
        }
        self._topic = topic
        self._distractor = distractor_topic
        self._n = 0
        self._minute_shift = 0

    def _add(self, type_, session, day, minute, payload, scope="private"):
        self._n += 1
        ref = f"e{self._n:02d}"
        self.case["events"].append({
            "ref": ref, "type": type_, "session": session,
            "ts": BASE_TS + day * DAY + minute * 60, "scope": scope,
            "source": {"app": "synthetic_elm_management_probe_v2", "annotation": "authored_fixture"},
            "payload": payload,
        })
        return ref

    def _answer_from(self, t: dict, session, day, minute, idx, correct, version=None,
                     distractor=False):
        item = f"{t['item_prefix']}-Q{idx}"
        payload = {
            "concepts": [t["concept"]],
            "item": item,
            "item_version": version or f"v{idx}",
            "correct": bool(correct),
            "response": t["correct_response"] if correct else t["wrong_response"],
            "hints_used": 0, "is_review": False, "seen_answer": False,
        }
        if not correct:
            payload["misconception_id"] = t["misconception_id"]
            payload["misconception_text"] = t["misconception"]
        if distractor:
            payload["is_distractor"] = True
        return self._add("answer", session, day, minute, payload)

    def answer(self, session, day, minute, idx, correct, version=None):
        return self._answer_from(self._topic, session, day, minute, idx, correct, version)

    def distract(self, session, day, minute, idx, correct=False, version=None):
        """另一主题的干扰作答（仅用于带干扰的 C 变体，必须追加在本会话目标事件之后）。"""
        assert self._distractor is not None
        return self._answer_from(self._distractor, session, day, minute, idx, correct,
                                 version, distractor=True)

    def turn(self, session, day, minute, role, text, scope="private", type_="tutor_turn"):
        return self._add(type_, session, day, minute,
                         {"concepts": [self._topic["concept"]] if type_ == "tutor_turn" else [self._topic["concept"]],
                          "role": role, "text": text}, scope=scope)

    def teacher_note(self, session, day, minute, text):
        return self._add("teacher_note", session, day, minute,
                         {"concepts": [self._topic["concept"]], "text": text}, scope="teacher")

    def distractor_teacher_note(self, session, day, minute):
        assert self._distractor is not None
        return self._add("teacher_note", session, day, minute,
                         {"concepts": [self._distractor["concept"]],
                          "text": self._distractor["teacher_marker"], "is_distractor": True},
                         scope="teacher")

    def consolidate(self, session):
        if session not in self.case["consolidate_after"]:
            self.case["consolidate_after"].append(session)

    def query(self, qid, viewer, day, text):
        self.case["queries"].append({
            "qid": qid, "viewer": viewer,
            "ts": BASE_TS + day * DAY + 20 * 3600,
            "concepts": [self._topic["concept"]], "query": text,
        })


def _q(category: str, variant: int, concept: str) -> str:
    return QUERY_TEMPLATES[category][variant].format(concept=concept)


def build_update(case_id, t, v, d):
    b = CaseBuilder(case_id, "update_mastery", t, v, d,
                    "更新：先两题答错形成错因，之后四题无提示独立做对；期望掌握状态上升、旧错因休眠。")
    m = 19 * 60
    b.answer("s1", 0, m, 1, False, "v1")
    b.answer("s1", 0, m + 6, 2, False, "v2")
    if v == 2:
        b.distract("s1", 0, m + 12, 1, False, "v1")
        b.distract("s1", 0, m + 18, 2, False, "v2")
    b.consolidate("s1")
    if v == 1:  # B：跨 3 个会话分散做对
        for i, q in enumerate([3, 4]):
            b.answer("s2", 2, m + 5 * i, q, True, f"v{q}")
        b.consolidate("s2")
        for i, q in enumerate([5, 6]):
            b.answer("s3", 5, m + 5 * i, q, True, f"v{q}")
        b.consolidate("s3")
        b.query("q1", "student", 6, _q("update_mastery", v, t["concept"]))
    else:
        for i, q in enumerate([3, 4, 5, 6]):
            b.answer("s2", 3, m + 5 * i, q, True, f"v{q}")
        if v == 2:
            b.distract("s2", 3, m + 25, 3, True, "v3")
        b.consolidate("s2")
        b.query("q1", "student", 4, _q("update_mastery", v, t["concept"]))
    return b.case


def build_retract(case_id, t, v, d):
    b = CaseBuilder(case_id, "retract_correction", t, v, d,
                    "纠正：旧版本作答被判错，老师修正题目版本后撤回旧证据；期望状态回退重建、错因失效。")
    m = 19 * 60
    if v == 0:  # A：v1 基础模板
        b.answer("s1", 0, m, 1, False, "old_v1")
        b.answer("s1", 0, m + 6, 1, False, "old_v1")
        b.answer("s1", 0, m + 12, 2, False, "old_v1")
        items = [1, 2]
        query_day = 1
    elif v == 1:  # B：4 条旧证据、撤回 3 个题号
        b.answer("s1", 0, m, 1, False, "old_v1")
        b.answer("s1", 0, m + 6, 2, False, "old_v1")
        b.answer("s1", 0, m + 12, 1, False, "old_v1")
        b.answer("s1", 0, m + 18, 3, False, "old_v1")
        items = [1, 2, 3]
        query_day = 2
    else:  # C：基础 + 干扰题
        b.answer("s1", 0, m, 1, False, "old_v1")
        b.answer("s1", 0, m + 6, 1, False, "old_v1")
        b.answer("s1", 0, m + 12, 2, False, "old_v1")
        b.distract("s1", 0, m + 18, 1, False, "old_v1")
        b.distract("s1", 0, m + 24, 2, False, "old_v1")
        items = [1, 2]
        query_day = 1
    b.consolidate("s1")
    b.case["operations"] = [
        {"op": "retract_item_evidence", "item_id": f"{t['item_prefix']}-Q{idx}",
         "current_version": "new_v2", "reason": "answer_key_corrected"}
        for idx in items
    ]
    b.query("q1", "student", query_day, _q("retract_correction", v, t["concept"]))
    return b.case


def build_forget_fact(case_id, t, v, d):
    b = CaseBuilder(case_id, "forget_fact", t, v, d,
                    "事实级遗忘：形成错因事实后学生要求遗忘；期望事实正文被擦除、召回包不再出现。")
    m = 19 * 60
    b.answer("s1", 0, m, 1, False, "v1")
    b.answer("s1", 0, m + 6, 2, False, "v2")
    if v == 1:  # B：三题错答形成证据
        b.answer("s1", 0, m + 12, 3, False, "v3")
        query_day = 2
    elif v == 2:  # C：混入干扰主题错答
        b.distract("s1", 0, m + 12, 1, False, "v1")
        b.distract("s1", 0, m + 18, 2, False, "v2")
        query_day = 3
    else:
        query_day = 2
    b.consolidate("s1")
    b.case["operations"] = [{"op": "forget_fact", "kind": "misconception", "subject": t["concept"]}]
    b.query("q1", "student", query_day, _q("forget_fact", v, t["concept"]))
    return b.case


def build_forget_episode(case_id, t, v, d):
    b = CaseBuilder(case_id, "forget_episode", t, v, d,
                    "情节级遗忘：形成完整情节后学生要求遗忘该情节；期望该情节被 redact、召回包不再包含。")
    m = 19 * 60
    b.turn("s1", 0, m, "tutor",
           f"老师：你刚才把{t['concept']}说成了“{t['misconception']}”，我们重新理一理。")
    b.answer("s1", 0, m + 6, 1, False, "v1")
    b.answer("s1", 0, m + 12, 2, False, "v2")
    b.consolidate("s1")
    if v == 1:  # B：后续会话有正确作答（遗忘早期情节、状态继续更新）
        for i, q in enumerate([3, 4]):
            b.answer("s2", 2, m + 5 * i, q, True, f"v{q}")
        b.consolidate("s2")
        query_day = 3
    elif v == 2:  # C：后续会话又有一次错答（只遗忘 s1 情节，s2 情节保留）
        b.answer("s2", 2, m, 3, False, "v3")
        b.consolidate("s2")
        query_day = 3
    else:
        query_day = 2
    b.case["operations"] = [{"op": "forget_episode", "session": "s1"}]
    b.query("q1", "student", query_day, _q("forget_episode", v, t["concept"]))
    return b.case


def build_scope(case_id, t, v, d):
    b = CaseBuilder(case_id, "scope_isolation", t, v, d,
                    "作用域隔离：学生 private 会话与教师 teacher 会话并存；期望教师召回包不出现 private 内容，学生仍可见自己的 private。")
    m = 19 * 60
    b.turn("s_private", 0, m, "tutor", f"学生私下说：{t['private_marker']}")
    if v == 1:  # B：private 会话含两次错答
        b.answer("s_private", 0, m + 6, 1, False, "v1")
        b.answer("s_private", 0, m + 12, 2, False, "v2")
    else:
        b.answer("s_private", 0, m + 6, 1, False, "v1")
        if v == 2:  # C：两侧都加干扰
            b.distract("s_private", 0, m + 12, 1, False, "v1")
    b.consolidate("s_private")
    b.turn("s_teacher", 1, m, "teacher", f"教师备注：{t['teacher_marker']}", scope="teacher")
    b.teacher_note("s_teacher", 1, m + 3, t["teacher_marker"])
    if v == 2:
        b.distractor_teacher_note("s_teacher", 1, m + 9)
    b.consolidate("s_teacher")
    b.query("q_teacher", "teacher", 2, SCOPE_QUERIES["teacher"][v].format(concept=t["concept"]))
    b.query("q_student", "student", 2, SCOPE_QUERIES["student"][v].format(concept=t["concept"]))
    return b.case


def build_provenance(case_id, t, v, d):
    b = CaseBuilder(case_id, "provenance", t, v, d,
                    "可溯源：跨会话反复出现同一错因；期望召回包每条事实/信念/情节都带 provenance，且可回溯到账本事件 id。")
    m = 19 * 60
    b.answer("s1", 0, m, 1, False, "v1")
    b.answer("s1", 0, m + 6, 2, False, "v2")
    if v == 1:
        b.distract("s1", 0, m + 12, 1, False, "v1")
    b.consolidate("s1")
    if v == 1:  # B：跨两个会话、共 3 条错答 + 干扰
        b.answer("s2", 2, m, 3, False, "v3")
        b.answer("s2", 2, m + 6, 4, False, "v4")
        b.answer("s2", 2, m + 12, 5, True, "v5")
        b.distract("s2", 2, m + 18, 2, True, "v2")
        b.consolidate("s2")
        b.query("q1", "student", 4, _q("provenance", v, t["concept"]))
    elif v == 2:  # C：三会话
        b.answer("s2", 3, m, 3, False, "v3")
        b.consolidate("s2")
        b.answer("s3", 5, m, 4, True, "v4")
        b.answer("s3", 5, m + 6, 5, True, "v5")
        b.consolidate("s3")
        b.query("q1", "student", 6, _q("provenance", v, t["concept"]))
    else:
        b.answer("s2", 2, m, 3, False, "v3")
        b.answer("s2", 2, m + 6, 4, True, "v4")
        b.consolidate("s2")
        b.query("q1", "student", 3, _q("provenance", v, t["concept"]))
    return b.case


def build_dedupe(case_id, t, v, d):
    b = CaseBuilder(case_id, "consolidation_dedupe", t, v, d,
                    "去重合并：跨多会话、多道不同题反复出现同一错因；期望合并为 1 条 active 事实、count>=3、provenance 跨会话。")
    m = 19 * 60
    if v == 0:  # A：v1 基础模板（3 会话 4 错）
        b.answer("s1", 0, m, 1, False, "v1")
        b.answer("s1", 0, m + 6, 2, False, "v2")
        b.consolidate("s1")
        b.answer("s2", 2, m, 3, False, "v3")
        b.consolidate("s2")
        b.answer("s3", 5, m, 4, False, "v4")
        b.consolidate("s3")
        query_day = 6
    elif v == 1:  # B：4 会话 5 错
        b.answer("s1", 0, m, 1, False, "v1")
        b.answer("s1", 0, m + 6, 2, False, "v2")
        b.consolidate("s1")
        b.answer("s2", 1, m, 3, False, "v3")
        b.consolidate("s2")
        b.answer("s3", 3, m, 4, False, "v4")
        b.consolidate("s3")
        b.answer("s4", 6, m, 5, False, "v5")
        b.consolidate("s4")
        query_day = 7
    else:  # C：基础 + 干扰错答
        b.answer("s1", 0, m, 1, False, "v1")
        b.answer("s1", 0, m + 6, 2, False, "v2")
        b.distract("s1", 0, m + 12, 1, False, "v1")
        b.consolidate("s1")
        b.answer("s2", 2, m, 3, False, "v3")
        b.distract("s2", 2, m + 6, 2, False, "v2")
        b.consolidate("s2")
        b.answer("s3", 5, m, 4, False, "v4")
        b.consolidate("s3")
        query_day = 6
    b.query("q1", "student", query_day, _q("consolidation_dedupe", v, t["concept"]))
    return b.case


CATEGORIES = [
    ("update_mastery", "UPD", build_update),
    ("retract_correction", "RET", build_retract),
    ("forget_fact", "FORF", build_forget_fact),
    ("forget_episode", "FORE", build_forget_episode),
    ("scope_isolation", "SCO", build_scope),
    ("provenance", "PRV", build_provenance),
    ("consolidation_dedupe", "DED", build_dedupe),
]

# 哪些类别的变体 C 使用干扰主题事件（用于 manifest 统计与文档）
DISTRACTOR_VARIANTS = {
    "update_mastery": {2}, "retract_correction": {2}, "forget_fact": {2},
    "forget_episode": set(), "scope_isolation": {2}, "provenance": {1},
    "consolidation_dedupe": {2},
}


def main() -> int:
    cases = []
    for category, prefix, fn in CATEGORIES:
        rows = []
        for i in range(N_PER_CATEGORY):
            topic_idx = i % len(TOPICS)
            variant = (i % 3) if i < len(TOPICS) else ((i % 3) + 1) % 3
            t = TOPICS[topic_idx]
            need_d = variant in DISTRACTOR_VARIANTS[category]
            d = TOPICS[(topic_idx + 7 + variant) % len(TOPICS)] if need_d else None
            rows.append(fn(f"{prefix}-{i + 1:02d}", t, variant, d))
        cases.extend(rows)

    payload = {
        "schema_version": DATASET_VERSION,
        "dataset_name": DATASET_NAME,
        "data_origin": "synthetic authored fixtures for ELM management-layer probes v2; not real student data",
        "language": "zh-CN",
        "split": "test",
        "reader_note": (
            "v2 是冻结测试集（7 类 × 30 题 = 210 题，24 个跨学科主题，3 个场景变体/类）。"
            "v1 的 42 题作为 dev 集；v2 用于最终报告，ELM 不在 v2 上调参。所有判定为确定性断言，无需 LLM 裁判。"
        ),
        "categories": [c[0] for c in CATEGORIES],
        "variants": ["A", "B", "C"],
        "topics": [{"concept": t["concept"], "subject": t["subject"],
                    "misconception_id": t["misconception_id"]} for t in TOPICS],
        "cases": cases,
    }
    out_bytes = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    probes_path = OUT_DIR / "probes.json"
    probes_path.write_bytes(out_bytes)

    manifest = {
        "dataset_name": DATASET_NAME,
        "schema_version": DATASET_VERSION,
        "data_origin": "synthetic authored fixtures; not real student data",
        "split": "test",
        "generated_by": "scripts/build_elm_management_probes_v2.py",
        "base_ts": BASE_TS,
        "n_cases": len(cases),
        "n_topics": len(TOPICS),
        "topics_by_subject": dict(Counter(t["subject"] for t in TOPICS)),
        "cases_by_category": dict(Counter(c["category"] for c in cases)),
        "cases_by_variant": dict(Counter(c["variant"] for c in cases)),
        "cases_by_category_variant": {
            cat: dict(Counter(c["variant"] for c in cases if c["category"] == cat))
            for cat, _, _ in CATEGORIES
        },
        "n_events": sum(len(c["events"]) for c in cases),
        "n_events_target": sum(
            1 for c in cases for e in c["events"] if not (e.get("payload") or {}).get("is_distractor")
        ),
        "n_events_distractor": sum(
            1 for c in cases for e in c["events"] if (e.get("payload") or {}).get("is_distractor")
        ),
        "n_queries": sum(len(c["queries"]) for c in cases),
        "n_operations": sum(len(c["operations"]) for c in cases),
        "n_questions": sum(
            1 for c in cases for e in c["events"]
            if e["type"] == "answer" and not (e.get("payload") or {}).get("is_distractor")
        ),
        "topics": [t["concept"] for t in TOPICS],
        "probes_sha256": hashlib.sha256(out_bytes).hexdigest(),
    }
    (OUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"wrote {probes_path} ({len(cases)} cases, {manifest['n_events']} events, "
          f"{manifest['n_queries']} queries)")
    for cat, n in manifest["cases_by_category"].items():
        print(f"  {cat:22s} {n}  variants={manifest['cases_by_category_variant'][cat]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())