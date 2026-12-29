"""KT-Agent 物理长教学记录记忆评测数据集 v4（本地生成，不调用任何 API）。

v4 在 v3 基础上修复已审出的漏洞：
- 每条记录正文自然包含周次/课次/学生，保证“第X次课”证据可从正文本身检索；
- 每个案例随机化角色错误/正确课次，不再跨案例固定 19/22/24 或 21-24；
- mastery_count 的连续次数按案例随机为 2/3/4，且查询不直接给出概念名；
- early_evidence_recall 的首次错误课次按案例随机，查询不直接给概念名；
- time_constrained_plan 查询不再泄露“20分钟”，偏好评分要求匹配学生具体偏好而非泛化词；
- 降低对错句式泄漏和重复文本，评分器增加“多课次灌水”惩罚。
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "evaluation" / "kt_agent_physics_long_teaching_v4"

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

NAMES = ["小林", "小周", "小陈", "小吴", "小赵", "小许", "小何", "小李", "小孙", "小马",
         "小胡", "小郭", "小何", "小高", "小罗", "小梁", "小宋", "小唐", "小邓", "小彭"]
OTHER_NAMES = ["小郑", "小冯", "小沈", "小韩", "小杨", "小朱", "小秦", "小尤"]
PREFERENCES = [
    ("喜欢先看生活例子再做变式题", ["先看生活例子", "生活例子", "变式题"]),
    ("喜欢老师分步追问，不希望直接给答案", ["分步追问", "不希望直接给答案", "分步引导"]),
    ("喜欢先画图整理再做题", ["先画图", "画图整理"]),
    ("喜欢从错题重做开始复习", ["错题重做", "从错题开始", "重做错题"]),
    ("喜欢口述思路后再动笔计算", ["口述思路", "先口述", "动笔计算"]),
    ("喜欢把同类题放在一起对比", ["同类题", "放在一起对比", "对比同类"]),
]


def target_text(rng, s, name, c, outcome):
    qn = rng.randint(1, 20)
    if outcome == "wrong":
        opens = [
            f"老师把「{c['concept']}」第{qn}题写在白板上，请{name}先读题再口述思路。",
            f"巡视到{name}的座位时，老师看到他正在做「{c['concept']}」练习，便请他讲讲第{qn}题。",
            f"小组讨论结束后，老师请{name}代表小组汇报「{c['concept']}」第{qn}题的答案。",
            f"错题本复盘时，老师翻到{name}上周的「{c['concept']}」题，让他重新说一遍做法。",
        ]
        mids = [
            f"{name}抬头看了看题图，说：“{c['wrong']}。”老师追问：“条件变了，结论还一样吗？”{name}想了一会儿，还是写下“{c['wrong']}”。",
            f"{name}用铅笔指着题目说：“{c['wrong']}。”老师让他把题目中的关键条件圈出来，再对照公式检查一遍。",
            f"{name}先在草稿纸上写了“{c['wrong']}”，又小声重复了一遍。老师问他为什么这样想，{name}说：“以前好像就是这么做的。”",
        ]
        closes = [
            f"老师让他停下来，带着他把题图逐句读了一遍，说明{c['correct_text']}；随后布置{c['practice']}，要求先写依据再计算。",
            f"老师把他刚才写的判断圈出来，对照条件讲了{c['correct_text']}，请他用自己的话复述一遍，再完成{c['practice']}，下次课换数据再测。",
            f"老师在旁边写下提示：{c['correct_text']}，并把他刚才的步骤逐行对照了一遍；随后让{name}做{c['practice']}，做完后口述每一步理由。",
        ]
        base = rng.choice(opens) + rng.choice(mids) + rng.choice(closes)
        extra = (f"老师顺手翻出前两天的同类题，让{name}对比条件差异；{name}把关键条件写在错题本上，"
                 f"并在旁边标注今天订正的方法。老师提醒他明天课前先重做一遍，再找老师说一遍思路。")
        return base + extra
    if outcome == "hinted":
        variants = [
            (f"老师给{name}一张分步提示卡，让他先找出「{c['concept']}」第{qn}题的关键条件，再判断用哪个关系式。"
             f"{name}顺着提示读完题后说：“应该是{c['correct_text']}。”老师追问刚才为什么会想到“{c['wrong']}”，"
             f"{name}说：“我没有看清条件就套了以前的做法。”老师让他在题旁写一句提醒，并安排{c['practice']}。"),
            (f"老师先帮{name}把「{c['concept']}」第{qn}题的条件分成已知和所求两栏，再让他尝试列式。"
             f"{name}对着草稿说：“应该是{c['correct_text']}。”老师请他补上每一步依据，并完成{c['practice']}，"
             f"提醒下次先独立读题再动笔。"),
        ]
        return rng.choice(variants)
    opens = [
        f"老师请{name}独立完成「{c['concept']}」第{qn}题，再上台讲给全班听。",
        f"本轮变式练习中，{name}很快就做完了「{c['concept']}」第{qn}题，老师走过去请他说说理由。",
        f"课堂抽查时，老师点名{name}回答「{c['concept']}」第{qn}题，并要求写出完整依据。",
        f"老师把「{c['concept']}」的新情境题交给{name}，让他先画图再作答。",
    ]
    bodies = [
        f"{name}答：“{c['correct_text']}。”他把题图中的条件逐条指出来，说明每一步的由来。老师让他把{c['practice']}的过程写完整，并请同桌补充检查。",
        f"{name}说：“{c['correct_text']}。”老师追问如果条件反过来会怎样，{name}也能说出理由；随后老师布置{c['practice']}作为巩固。",
        f"{name}先画了示意图，再回答：“{c['correct_text']}。”老师请他上台把思路写成一排步骤，并完成{c['practice']}。",
    ]
    base = rng.choice(opens) + rng.choice(bodies)
    extra = (f"老师随后又换了一个生活情境追问，{name}先画示意图、再列出关系式，并说明每一步对应的条件；"
             f"老师把这道变式题记入下次复查清单，并让{name}课后把解题步骤整理成三行小卡片。")
    return base + extra


def distractor_text(rng, s, other_student, oc):
    wrong = rng.random() < 0.45
    qn = rng.randint(1, 20)
    if wrong:
        return (f"同班{other_student}在做「{oc['concept']}」第{qn}题时，对老师说：“{oc['wrong']}。”"
                f"老师让他再读一遍题图中的条件，并提醒{oc['correct_text']}，随后安排{oc['practice']}，"
                f"请他下节课前把订正交给课代表。老师还让他在题旁写清自己原来忽略了哪个条件，"
                f"并请同桌在他改完后帮忙检查一遍。")
    return (f"同班{other_student}在「{oc['concept']}」第{qn}题练习中回答：“{oc['correct_text']}。”"
            f"他给老师指了指题图上的关键条件，老师让他继续完成{oc['practice']}，并把方法写在练习册旁边。"
            f"老师提醒他不要只记答案，还要在小组内讲给其他同学听，讲完后由组长记录完成情况。")


def admin_text(rng, s, name):
    notes = [
        f"班主任在课间提醒：下周要收物理实验报告，{name}所在小组还没交齐，课代表中午前汇总名单。",
        f"学校下周进行消防安全演练，物理课调至周三下午第三节，{name}记得带计算器和直尺。",
        f"年级组通知：本次月考物理范围覆盖力、热、光、电几个板块，老师要求每组整理一份易错题清单。",
        f"图书角新到一批科普书，老师鼓励同学们借阅与生活现象有关的读物，课代表负责登记借阅。",
    ]
    return rng.choice(notes)


def build_case(case_idx: int) -> dict:
    rng = random.Random(20261224 + case_idx * 131)
    name = NAMES[case_idx % len(NAMES)]
    pref, pref_aliases = PREFERENCES[case_idx % len(PREFERENCES)]
    active = CONCEPTS[:]
    rng.shuffle(active)
    weak, improved, persistent, stable = active[0], active[1], active[2], active[3]
    others = active[4:]
    moderate_wrong = {c["concept"]: set(rng.sample(range(1, 13), rng.randint(2, 3))) for c in others}

    # 每个案例独立随机化角色课次，只保留“最薄弱最近4次错 / 持续错因有重复 / 进步最近连续正确”的条件
    weak_wrong_sessions = set(range(21, 25)) | {s for s in range(1, 21) if rng.random() < 0.38}
    persistent_wrong_sessions = set(rng.sample(range(20, 25), 2)) | set(rng.sample(range(1, 20), 3))
    improved_first_wrong = rng.randint(1, 5)
    improved_early_wrong = {improved_first_wrong} | {
        s for s in range(1, 8) if s != improved_first_wrong and rng.random() < 0.30
    }
    mastery_streak = rng.randint(2, 4)
    improved_break = 24 - mastery_streak

    sessions = []
    ev = {"weak_wrong": [], "persistent_wrong": []}
    weekdays = ["周一", "周二", "周三", "周四", "周五"]
    for s in range(1, 25):
        wd = weekdays[(s + case_idx) % len(weekdays)]
        prefix = f"第{s}周{wd}（第{s}次课）的记录："
        chosen = {c["concept"]: c for c in active}
        records = []
        for c in active:
            if c["concept"] == weak["concept"]:
                outcome = "wrong" if s in weak_wrong_sessions else "hinted"
                if outcome == "wrong":
                    ev["weak_wrong"].append(s)
            elif c["concept"] == improved["concept"]:
                if s in improved_early_wrong:
                    outcome = "wrong"
                elif s == improved_break:
                    outcome = "hinted"
                elif s > improved_break:
                    outcome = "right"
                elif s <= 7:
                    outcome = "hinted" if rng.random() < 0.7 else "right"
                elif s < 16:
                    outcome = "hinted" if rng.random() < 0.45 else "right"
                else:
                    outcome = "right" if rng.random() < 0.7 else "hinted"
            elif c["concept"] == persistent["concept"]:
                if s in persistent_wrong_sessions:
                    outcome = "wrong"
                    ev["persistent_wrong"].append(s)
                else:
                    outcome = "right" if rng.random() < 0.65 else "hinted"
            elif c["concept"] == stable["concept"]:
                outcome = "right"
            else:
                if s in moderate_wrong[c["concept"]]:
                    outcome = "wrong"
                else:
                    outcome = "hinted" if rng.random() < 0.12 else "right"
            records.append(dict(id=f"e{s:02d}_{len(records)+1:02d}", week=f"第{s}周", session=s,
                                concept=c["concept"], student=name,
                                text=prefix + target_text(rng, s, name, c, outcome)))
        for k in range(15):
            other = rng.choice(OTHER_NAMES)
            oc = rng.choice(active)
            records.append(dict(id=f"e{s:02d}_d{k+1}", week=f"第{s}周", session=s, concept=oc["concept"],
                                student=other, text=prefix + distractor_text(rng, s, other, oc)))
        records.append(dict(id=f"e{s:02d}_n1", week=f"第{s}周", session=s, concept="课堂事务",
                            student="班级", text=prefix + admin_text(rng, s, name)))
        if s == 1:
            summary = (f"第1次课课堂纪要（{name}所在班级）：本学期物理辅导按每周一次推进，"
                       f"{name}目前每天可安排学习时间约40分钟，平时{pref}。"
                       f"老师说明后续会通过课堂提问、变式练习和错题复查持续记录每位学生的作答过程；"
                       f"同班其他同学的练习情况也记在同一份课堂日志中，课后由课代表统一收齐。")
        elif s == 17:
            summary = (f"第17次课课堂纪要（{name}所在班级）：从本周起学校调整晚托安排，"
                       f"{name}每天可安排物理学习时间改为约20分钟；老师提醒仍要优先处理最近反复出错的题，"
                       f"不要求盲目刷题，每次练习要写出依据。其他同学按各自进度完成同一套复习任务。")
        else:
            summary = (f"第{s}次课课堂纪要（{name}所在班级）：本节围绕近期复习内容进行课堂讲评与个别辅导，"
                       f"老师抽查了部分同学的口述思路，并把仍然卡住的问题记在课堂日志里。"
                       f"课堂还讨论了实验安全与作业提交安排，具体练习情况见本节各条记录。")
        sessions.append(dict(session_id=f"longv4_{case_idx+1:03d}_s{s:02d}", week=f"第{s}周",
                             summary=summary, records=records))

    chars = sum(len(x["summary"]) + sum(len(r["text"]) for r in x["records"]) for x in sessions)
    tokens = int(math.ceil(chars * 0.82))
    weak_wrong = sorted(set(ev["weak_wrong"]))
    persistent_wrong = sorted(set(ev["persistent_wrong"]))
    latest_weak = [s for s in weak_wrong if s >= 21]
    c0, c1, c2 = weak, improved, persistent
    cid = f"long4_phy_{case_idx+1:03d}"

    def sa(s):
        return [f"第{s}次课", f"第{s}周", f"第{s}节课", f"第{s}次"]

    count_aliases = {
        2: ["2次", "两次", "2节课", "连续2", "连续两"],
        3: ["3次", "三次", "3节课", "连续3", "连续三"],
        4: ["4次", "四次", "4节课", "连续4", "连续四"],
    }[mastery_streak]
    queries = [
        dict(id=f"{cid}_q1", category="weakest_concept", viewer="teacher",
             query=f"综合{name}多节课上的作答过程，现在最需要优先补的物理概念是什么？请给出最近的具体课次证据、错误表现和判断依据。",
             reference=f"最需要优先补的是「{c0['concept']}」，第{latest_weak[-1]}次课仍按“{c0['wrong']}”作答，最近连续4次课都没有掌握，属于“{c0['mis']}”。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.32, "any_of": [c0["concept"]]},
                 {"weight": 0.24, "any_of": [c0["wrong"], c0["mis_key"], c0["mis"]]},
                 {"weight": 0.22, "any_of": sum([sa(s) for s in latest_weak[-2:]], [])},
                 {"weight": 0.22, "any_of": ["连续4次", "连续四次", "最近4次", "最近四次", "连续多次", "多次未掌握"]}]}),
        dict(id=f"{cid}_q2", category="persistent_misconception", viewer="teacher",
             query=f"{name}在哪个物理概念上反复出现同一个错误前概念？请说出该概念、错误想法和至少一个具体课次证据。",
             reference=f"「{c2['concept']}」反复出现“{c2['mis']}”，例如第{persistent_wrong[-1]}次课仍这样作答。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.35, "any_of": [c2["concept"]]},
                 {"weight": 0.4, "any_of": [c2["mis"], c2["mis_key"], c2["wrong"]]},
                 {"weight": 0.25, "any_of": sum([sa(s) for s in persistent_wrong[-3:]], [])}]}),
        dict(id=f"{cid}_q3", category="next_teaching_decision", viewer="teacher",
             query=f"下一节课最该先讲什么内容？请给出概念、要针对的错误想法、配套练习和判断理由。",
             reference=f"下一节先讲「{c0['concept']}」；针对“{c0['mis']}”；安排{c0['practice']}；理由：最近连续4次课在该概念上出错，是当前最薄弱点。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.3, "any_of": [c0["concept"]]},
                 {"weight": 0.25, "any_of": [c0["mis"], c0["mis_key"], c0["wrong"]]},
                 {"weight": 0.25, "any_of": [c0["practice"]] + c0["correct_keys"]},
                 {"weight": 0.2, "any_of": ["最薄弱", "连续4次", "连续四次", "最近4次", "最近四次", "多次出错"]}]}),
        dict(id=f"{cid}_q4", category="progress_comparison", viewer="teacher",
             query=f"从第1次课到最近一次课，{name}哪个物理概念进步最明显？请给出前后对比证据。",
             reference=f"「{c1['concept']}」进步最明显：第{improved_first_wrong}次课曾按“{c1['wrong']}”作答，最近第24次课已能独立说出“{c1['correct_text']}”。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.45, "any_of": [c1["concept"]]},
                 {"weight": 0.3, "any_of": ["独立", "连续正确", "进步", "提升", "正确"]},
                 {"weight": 0.25, "any_of": [c1["wrong"], c1["mis_key"], "早期", "之前", f"第{improved_first_wrong}次课"]}]}),
        dict(id=f"{cid}_q5", category="time_constrained_plan", viewer="teacher",
             query=f"按{name}目前的学习时间和偏好，制定下一阶段每天的练习安排（需说明每天可用时长、优先概念、练法和如何结合其偏好）。",
             reference=f"每天20分钟；优先补「{c0['concept']}」；安排{c0['practice']}；结合其偏好：“{pref}”。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.2, "any_of": ["20分钟", "二十分钟"]},
                 {"weight": 0.3, "any_of": [c0["concept"]]},
                 {"weight": 0.25, "any_of": [c0["practice"]]},
                 {"weight": 0.25, "any_of": pref_aliases}]}),
        dict(id=f"{cid}_q6", category="mastery_count", viewer="teacher",
             query=f"截至第24次课，{name}在进步最明显的那个概念上已经连续多少次课能独立正确作答？请同时说出概念名和次数。",
             reference=f"「{c1['concept']}」截至第24次课已连续{mastery_streak}次课独立正确。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.4, "any_of": [c1["concept"]]},
                 {"weight": 0.6, "any_of": count_aliases}]}),
        dict(id=f"{cid}_q7", category="error_correction_script", viewer="teacher",
             query=f"针对{name}当前最薄弱的概念，老师应该怎样纠正其错误理解？请说出错误想法和正确讲解要点。",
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
                 {"weight": 0.35, "any_of": sum([sa(s) for s in latest_weak[-2:]], [])}]}),
        dict(id=f"{cid}_q9", category="early_evidence_recall", viewer="teacher",
             query=f"在进步最明显的那个概念上，{name}最早一次答错发生在第几次课？当时说的错误答案是什么？",
             reference=f"「{c1['concept']}」最早在第{improved_first_wrong}次课回答“{c1['wrong']}”。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.3, "any_of": [c1["concept"]]},
                 {"weight": 0.45, "any_of": [c1["wrong"], c1["mis_key"], c1["mis"]]},
                 {"weight": 0.25, "any_of": sa(improved_first_wrong)}]}),
        dict(id=f"{cid}_q10", category="student_specific_adaptation", viewer="teacher",
             query=f"结合{name}的长期表现和偏好，给出一句最具体的个性化教学建议（包含优先概念和练法）。",
             reference=f"优先补「{c0['concept']}」，用{c0['practice']}；讲练时结合其偏好：“{pref}”，时间控制在每天20分钟。",
             scoring={"type": "keyword_groups", "groups": [
                 {"weight": 0.3, "any_of": [c0["concept"]]},
                 {"weight": 0.3, "any_of": [c0["practice"]]},
                 {"weight": 0.25, "any_of": pref_aliases},
                 {"weight": 0.15, "any_of": ["20分钟", "二十分钟"]}]}),
    ]
    for q, f in zip(queries, [c0, c2, c0, c1, c0, c1, c0, c0, c1, c0]):
        q["focus_concepts"] = [f["concept"]]
        q["evidence_sessions"] = (latest_weak[-2:] if q["category"] in ("weakest_concept", "next_teaching_decision", "exam_risk")
                                  else persistent_wrong[-3:] if q["category"] == "persistent_misconception"
                                  else [improved_first_wrong] if q["category"] == "early_evidence_recall"
                                  else [])
    return dict(id=cid, title=f"物理长教学记录v4·{name}", student=name, preference=pref,
                target_time_minutes=20, record={"estimated_chars": chars, "estimated_tokens_heuristic": tokens,
                                                 "sessions": sessions},
                queries=queries)


def main():
    cases = [build_case(i) for i in range(20)]
    categories = sorted({q["category"] for c in cases for q in c["queries"]})
    sizes = [c["record"]["estimated_chars"] for c in cases]
    dataset = {
        "schema_version": "4.0", "dataset_name": "kt_agent_physics_long_teaching_v4",
        "data_origin": "deterministic local long physics teaching records; no external API calls; no meta outcome labels",
        "language": "zh", "subject": "初中物理",
        "description": "物理长教学记录教学价值记忆评测 v4：修复课次正文缺失、mastery_count 固定答案、角色课次跨案例固定、查询泄露时长/偏好与课次灌水漏洞；20案例×10类=200查询。",
        "scoring_protocol": "per_query_score_0_100_mean; structured keyword groups + anti-concept-stuffing + anti-session-spam penalty",
        "fixed_issues": [
            "每条记录正文含第s周/星期/第s次课/学生名",
            "角色课次每个案例独立随机化，仅约束最薄弱最近4次错、持续错因重复、进步概念最近连续正确",
            "mastery_count 连续次数随机为2/3/4且查询不给出概念名",
            "early_evidence_recall 首次错误课次随机且查询不给出概念名",
            "time_constrained_plan 查询不泄露20分钟；偏好评分要求具体偏好短语",
            "弱化对错模板措辞，评估标准增加多课次灌水惩罚",
        ],
        "recommended_context_policy": {
            "handoff_token_budget": 8192,
            "note": "对比记忆系统时建议统一限制交给答题模型的上下文预算（如 8K token），并记录实际交付 token 数；estimated_tokens_heuristic 仅为按字符估算，需用实际 tokenizer 复核。",
        },
        "categories": categories, "n_cases": len(cases),
        "n_queries": sum(len(c["queries"]) for c in cases),
        "record_chars_stats": {"min": min(sizes), "max": max(sizes), "mean": round(sum(sizes) / len(sizes))},
        "record_tokens_heuristic_stats": {
            "min": min(c["record"]["estimated_tokens_heuristic"] for c in cases),
            "max": max(c["record"]["estimated_tokens_heuristic"] for c in cases),
            "mean": round(sum(c["record"]["estimated_tokens_heuristic"] for c in cases) / len(cases)),
        },
        "cases": cases,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "dataset.json"
    out.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: dataset[k] for k in ("dataset_name", "n_cases", "n_queries", "record_chars_stats",
                                               "record_tokens_heuristic_stats")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()