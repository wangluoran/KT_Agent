# 出题与复习系统重建设计（基于 ELM）

> 版本：v0.1　日期：2026-10-26　状态：设计 + Q1 启动
> 关联：[ELM 蓝图](ELM_BLUEPRINT.md)、[ELM 计划](ELM_PLAN.md)
> 默认决策：生成题必须过校验与 LLM 评审；复习按概念级；旧接口保留兼容；共享已验证题库 + 同 family 变式。

---

## 实施状态（2026-10-26）

- Q1 已完成：`kt/questions/` 校验/去重/答案均衡/审计。
- Q2 已完成（首批）：`kt/questions/planner.py` 读 ELM beliefs/facts/episodes + 先修图，
  `study.plan` 返回 `planner.targets` 与每题 `planner_reason`；旧逻辑保留兜底。
- Q3 已完成（首批）：`kt/review/scheduler.py` 概念级间隔 + `review_schedule.json`；
  `study.plan` 优先概念队列，旧每题 SM-2 一次性迁移为概念 schedule；
  首次学习不排复习；复习失败复活 dormant 错因；`/api/review/queue` 为统一入口。
- 关卡题池修复：`study.plan` 不再只取精确难度层，改用全概念题池 + 难度偏好；`pool_all` 跨层复用，「换一组」强制补题。
- Q4 首批已完成：闯关页新增「今日计划」卡片（调用无 concept 的 `/api/study/plan`），
  题干上方显示 `planner_reason`；`/api/learning/reviews` 并入概念队列；
  `kt/questions/pipeline.py` 候选→校验→发布；教师端「题目候选」可按错因生成、发布/拒绝；
  `scripts/q4_eval.py` 产出[评测报告](reports/review/q4_eval.md)。
  跨章节题库：42/44 对生成 83 道，已全部发布；题库 292 → 375，多概念题 9 → 92。
  图谱重建后 65 条跨章节边；综合目标可选中双概念题。
  已完成：family/context/status/provenance 回填（备份 `backups/questions_pre_meta_*`）；
  `QUESTION_V2=0` / `REVIEW_V2=0` 回滚开关。
  剩余：真实浏览器验收、2 对概念未生成、综合题人工抽查。

---

## 0. 先说清“知识图谱”到底用在哪

现状核查（2026-10-26）：

| 图 | 规模 | 实际用途 | 没用在 |
|---|---|---|---|
| 全局 `knowledge_graph.json` | 373 节点 / 316 边，其中 304 条是 `考察`（题目→概念）、12 条 `相似/相邻` | `/api/graph` 展示；预测/解释 prompt 的子图；辅导 `query_graph` 工具；`recommend_student` 找候选 | `study.plan`、复习调度、ELM 出题 |
| ELM 每生派生索引 | 3–22 节点，边 4–163 | `elm.bundle` 的一跳扩展 | 出题、复习；仿真中无增益 |

结论：

1. 全局图本质是**题目—概念倒排索引**，不是概念先修图；先修关系在 `courses.json`，不在图里。
2. 出题与复习没有读图，所以“知识图谱”在核心学习链路里目前是旁路。
3. 前端没有图谱入口，用户看不到是正常的。

重建后图的定位：

- **概念先修图**：由 `courses.json` 的 `prereqs` + 题库共现 + 错因关联重建，供出题规划与复习排序；
- **题目—概念索引**：保留，但不再叫“知识图谱”，只做检索与覆盖统计；
- **ELM 派生索引**：保留，作为记忆检索的一跳扩展，默认不参与出题决策。

---

## 1. 现状问题（摘要）

### 出题

- 生成只给“概念 + 难度”，不读 ELM 的 m/status/错因/最近情节；
- 生成题直接进池/进全局题库，无审核状态、无 provenance；
- 校验弱：选项重复、答案位置偏置（191 道生成题 A/B 占 76%）、无数值校验、无跨池语义去重；
- 难度来自 LLM 自报，未校准；覆盖 23/81 概念；
- 学生端接口仍可能拿到 `answer`。

### 复习

- 两套并行：每题 SM-2（`study.review`）+ 每目标固定 2 天（`learning.evidence.next_review`）；
- 首次学习也排复习；复习重出原题，不是新情境；
- `study.answer` 不标 `is_review`，ELM 无法产生 `retained` 证据；
- 目标复习覆盖写、不幂等；错因事实不参与复习；无负荷控制。

### 状态

- `study.mastery`、`learning.evidence`、ELM `beliefs` 三套状态；出题/复习只读前两套，ELM 只被写事件。

---

## 2. 目标与非目标

**目标**

1. 出题有依据：每道题能回答“为什么给这个学生这道题”。
2. 复习按概念：到期对象是概念/目标，题目只是证据载体。
3. 单一事实源：ELM 的 beliefs/facts/episodes 是唯一读口，旧状态降为视图。
4. 内容可控：生成题先候选、再校验/评审、最后发布；可追溯。
5. 可评测：回放、覆盖率、重复率、答案均衡、复习负荷、延迟测试。

**非目标**

- 不做通用题库平台；不重训 KT；不引入向量数据库；
- 不追求“AI 自动出整套教材”；生成题默认不直接面向学生。

---

## 3. 题目模型

```json
{
  "id": "q_...",
  "text": "题干",
  "options": ["...", "...", "...", "..."],
  "answer": "A",
  "explanation_ok": "...",
  "explanation_bad": "...",
  "concept_ids": ["凸透镜成像的规律"],
  "family_id": "lens.image.upright",
  "context_id": "camera|projector|magnifier|...",
  "transfer_level": "practice|transfer|retention",
  "target_misconceptions": ["option:B"],
  "difficulty": 0.42,
  "difficulty_source": "llm|calibrated|teacher",
  "status": "candidate|verified|published|retired",
  "provenance": {
    "generator": "qgen@v2",
    "model": "deepseek-chat",
    "prompt_version": "2026-10-q1",
    "created_at": 1790000000,
    "created_by": "teacher|system"
  },
  "validation": {
    "ok": true,
    "checks": ["options_unique", "answer_in_options", "no_all_of_above", "numeric_ok"],
    "position": "B",
    "duplicate_of": null
  }
}
```

规则：

- `candidate` 只能被老师/评审看到；学生只抽 `verified|published`。
- `family_id` 表示同一技能；`context_id` 表示表面情境。复习必须换 `context_id`。
- `answer` 统一存字母；选项文本进 `options`。
- 生成时不保证答案位置；插入题库前按 id 哈希做确定性均衡。

---

## 4. 出题流水线

```text
ELM bundle(planner)
  → 目标选择（弱概念 / unstable / 活跃错因 / 到期复习 / 先修缺口）
  → 生成规格（概念、family、目标难度、错因、情境、数量）
  → LLM 候选
  → 校验器（结构/物理/数值/禁用内容）
  → 去重（精确 + 语义）
  → LLM 评审（可选教师复核）
  → 入库 candidate → verified/published
```

### 4.1 目标选择

输入：`elm.beliefs`、`elm.facts`、`elm.episodes`、`elm.bundle`、课程先修图、到期队列。

打分：

```text
priority = 0.35·weakness(m) + 0.25·instability + 0.20·misconception
         + 0.10·prereq_gap + 0.10·review_due - 0.15·recent_repeat
```

输出每项带 `reason` 与证据 id。

### 4.2 生成规格

- 难度目标：`m + 0.10 ~ 0.20`（不稳定时取下界）；
- 错因目标：从活跃 fact 取 `misconception_id`，要求干扰项覆盖该错因；
- 情境：避开该生最近 3 次 `context_id`；
- 数量：每次 3–5 题，family 不重复。

### 4.3 校验

必须全过：

- 4 个选项、互不重复、无“以上都对/都不对”；
- 答案在选项内，字母/文本归一化一致；
- 题干与选项非空；无答案泄露；
- 数值题用 `kt/calculator.py` 复核；
- 概念在白名单内；
- 与已有题目相似度 < 阈值（精确重复 0，语义重复 < 0.9）；
- 答案位置分布均衡（每 20 题 A/B/C/D 各约 5）。

### 4.4 发布

- `candidate` → 校验 + LLM 评审 → `verified`；
- 教师可批量 `published`；
- 学生端只读 `published`；生成器缓存只存 `candidate`。

---

## 5. 复习调度

### 5.1 对象

到期对象是**概念**（目标作为视图）。题目只是验证载体。

### 5.2 间隔

```text
base = {unstable: 1d, attempted: 2d, assisted: 3d,
        independent: 7d, transferred: 16d, retained: 35d}

adjust = 1.0
  - 最近一次用了提示：×0.6
  - 最近一次失败：×0.5
  - 连续两次独立成功：×1.3
  - 有活跃错因：×0.7

interval = clamp(base × adjust, 1, 60) 天
due = last_evidence + interval
```

### 5.3 复习题

- 从同 `family_id` 选 `context_id` 不同的题；
- 没有现成题时触发生成（`transfer_level=retention`）；
- 复习事件必须带 `is_review=true`、`family_id`、`context_id`、`hints_used`。

### 5.4 结果

- 无提示、新情境、正确 → `retained` 证据；
- 失败 → `unstable`，复活 dormant 错因，间隔重置为 1 天；
- 用了提示 → 最多 `assisted`，间隔×0.6。

### 5.5 统一队列

`review_queue(sid)` 返回：

```json
{"items": [{"concept": "...", "due": 179..., "reason": "due|unstable|misconception",
            "family_id": "...", "suggested_context": "...", "priority": 0.82}]}
```

旧 `/api/study/review` 与 `/api/learning/reviews` 改为读它；保留返回结构，内部不再各自计算。

---

## 6. 接口

| 接口 | 变化 |
|---|---|
| `GET /api/study/plan` | 内部改用 ELM planner；返回每题 `reason`/`family_id`/`is_review` |
| `POST /api/study/answer` | 写入 `is_review`、`family_id`、`context_id`；复习结果驱动 ELM |
| `GET /api/study/review` | 读统一 `review_queue`，保留旧字段 |
| `GET /api/learning/reviews` | 改为统一队列的目标视图 |
| `POST /api/questions/generate` | 新增：按学生/概念生成 candidate（教师或系统） |
| `POST /api/questions/{id}/review` | 新增：教师审核 candidate |
| `GET /api/questions/audit` | 新增：重复率/答案分布/覆盖率 |

旧 `/api/bank/generate` 保留，但改为写 candidate，不再直接入 published 题库。

---

## 7. 迁移

1. 题库 292 题补 `family_id/context_id/status/provenance`，默认 `published`（历史内容）；
2. 生成池 191 题补字段，默认 `candidate`，未审核的不再被学生抽到；
3. `study.mastery` / `learning.evidence` 改为 ELM 视图，停止双写；
4. 旧 SM-2 数据保留只读，不再更新；复习队列从 ELM 重建；
5. 回滚开关 `QUESTION_REVIEW_V2=0`。

---

## 8. 分阶段与验收

| 阶段 | 内容 | 验收 |
|---|---|---|
| **Q1** | 题目模型、校验器、去重、答案均衡、审计脚本 | 生成题 100% 过校验；跨池重复 0；A/B/C/D 分布接近 25%；给出 292+191 题审计报告 |
| Q2 | ELM 出题规划器、生成规格、candidate 流水线 | 每题有 reason；弱概念覆盖提升；family 不重复 |
| Q3 | 概念级复习调度、统一队列、复习用新情境 | 首次学习不产生复习；到期按风险排序；retained 证据可产生 |
| Q4 | 接口/前端接入、迁移、回放评测 | 旧接口兼容；复习负荷可控；延迟测试/迁移测试 |

预估：Q1 2–3 人日，Q2 3 人日，Q3 3 人日，Q4 2 人日。

---

## 9. 与图谱的关系（详见[知识图谱蓝图](KNOWLEDGE_GRAPH_BLUEPRINT.md)）

- Q2 重建 `concept_graph`：节点=概念，边=`prereq_of`（courses.json）、`co_occurs`（题库共现）、`misconception_of`（ELM 事实）；
- 出题规划用先修边找“缺口”，用共现边找“相邻概念”；
- 复习排序用先修边（前置未稳先复习前置）；
- 题目—概念 `考察` 边只做覆盖统计，不再对外称“知识图谱”；
- 前端增加“学习地图”入口时，展示概念先修图，不展示题目索引。

---

## 10. 风险

| 风险 | 缓解 |
|---|---|
| 生成题物理错误 | 校验器 + LLM 评审 + 教师抽审；数值题用计算器复核 |
| 复习负荷过大 | 每日上限（默认 12 题）、按 priority 截断、允许推迟 |
| 旧接口调用方 | 保留字段与路径，内部切换；开关回滚 |
| 状态双写残留 | Q3 前完成视图化，加一致性测试 |
| 图谱质量差 | 先修边只来自教师课程表；共现边权重需阈值与人工抽检 |
