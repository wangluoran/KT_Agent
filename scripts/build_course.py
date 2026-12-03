"""构建初中物理课程知识体系（关卡地图 DAG）→ data/content/courses.json。

按人教版/课标顺序：模块内线性先修（上一个知识点是下一个的先修），
各模块相互独立（首知识点无先修）→ 形成多条并行关卡线，解锁自然。
可反复运行覆盖；教师后续可在教师端编辑。
"""
from __future__ import annotations

import json
from pathlib import Path

CONTENT = Path(__file__).resolve().parent.parent / "data" / "content"
OUT = CONTENT / "courses.json"

MODULES: dict[str, list[str]] = {
    "八上·机械运动": ["长度和时间的测量", "运动的描述", "运动的快慢", "测量平均速度"],
    "八上·声现象": ["声音的产生与传播", "声音的特性", "噪声的危害和控制", "声的利用"],
    "八上·物态变化": ["温度", "熔化和凝固", "汽化和液化", "升华和凝华"],
    "八上·光现象": ["光的直线传播", "光的反射", "平面镜成像", "光的折射", "光的色散"],
    "八上·透镜及其应用": ["透镜", "生活中的透镜", "凸透镜成像的规律", "眼睛和眼镜"],
    "八上·质量与密度": ["质量", "密度", "测量物质的密度"],
    "八下·力": ["力", "弹力", "重力"],
    "八下·运动和力": ["牛顿第一定律", "二力平衡", "摩擦力"],
    "八下·压强": ["压强", "液体的压强", "大气压强", "流体压强与流速的关系"],
    "八下·浮力": ["浮力", "阿基米德原理", "物体的浮沉条件及应用"],
    "八下·功和机械能": ["功", "功率", "动能和势能", "机械能及其转化"],
    "八下·简单机械": ["杠杆", "滑轮", "机械效率"],
    "九年级·内能": ["分子热运动", "内能", "比热容"],
    "九年级·内能的利用": ["热机", "热机的效率", "能量的转化和守恒"],
    "九年级·电流和电路": ["电荷", "电流", "电路", "串联和并联"],
    "九年级·电压 电阻": ["电压", "电阻", "变阻器"],
    "九年级·欧姆定律": ["电阻上的电流与电压的关系", "欧姆定律", "电阻的测量"],
    "九年级·电功率": ["电能 电功", "电功率", "测量小灯泡的电功率", "焦耳定律"],
    "九年级·电与磁": ["磁现象 磁场", "电生磁", "电磁铁", "磁生电"],
    "九年级·信息的传递": ["信息的传递"],
    "九年级·能源": ["能源与可持续发展"],
}


def build() -> dict:
    concepts = []
    for module, names in MODULES.items():
        prev = None
        for name in names:
            concepts.append({"name": name, "module": module,
                             "prereqs": [prev] if prev else []})
            prev = name
    return {"title": "初中物理", "concepts": concepts}


if __name__ == "__main__":
    course = build()
    CONTENT.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(course, ensure_ascii=False, indent=1), "utf-8")
    print(f"已写出 {OUT}")
    print(f"模块数={len(MODULES)} 知识点数={len(course['concepts'])}")
