# ELM：证据锚定学习记忆系统蓝图

> 代号 **ELM**（Evidence-grounded Learning Memory，暂定名，可改）。
> 版本：v0.2（已实现）　编写日期：2026-10-26　状态：**M1–M7 已落地，见[实施计划表](ELM_PLAN.md)与 `paper/elm/`**
> 关联：[学习蓝图](LEARNING_BLUEPRINT.md)、[实施计划树](IMPLEMENTATION_PLAN_TREE.md)、[实施计划表](ELM_PLAN.md)
> 参考论文：`paper/` 下 CogEvo-Edu、LOOM、NEXILA、CAKT-Agent、教育 Agent 综述

---

## 0. 一页摘要

**问题。** 当前"记忆"是四段拼接：`kt/core/memory.py` 的会话窗口 + 整份 `profile.json` 覆盖写 + 无界向量列表 + 只给 KT 用的 `interactions.jsonl`；另有 `study.mastery`、`learning.evidence` 两套掌握状态各算各的。结果是：谁都能写、写完不可追溯、互相矛盾、无法遗忘、不能回答"系统凭什么这么认为"。

**主张。** 把记忆拆成三层不同性质的东西，并给每条记忆打四个标签：

| 层 | 内容 | 性质 | 能否被 LLM 改写 |
|---|---|---|---|
| **证据 Evidence** | 看过哪页、答了什么、用了第几层提示、何时复习 | 不可变、只追加 | 否 |
| **学生状态 Belief** | 学生在该概念/目标上"现在会不会"、错因假设 | 可推导、可重放重建 | 否（规则推导） |
| **语义/会话 Narrative** | 偏好、有效讲法、会话摘要 | 可撤销、有置信度 | 只能提"候选"，需证据或教师确认 |

四个标签贯穿所有条目：`confidence`（多确信）/ `provenance`（依据哪些事件）/ `scope`（谁能看）/ `status`（候选·确认·弃用）。

**三条与论文不同的设计选择（本系统的核心主张）：**

1. **证据优先（evidence-first）**：LLM 产出的"学生薄弱点"只是假设，必须被事件确认才升级为事实；学生状态可由事件日志**确定性重放**重建（同样输入必得同样输出，可用哈希校验）。
2. **三个独立量分离**：把常被混为一谈的三个量分开——
   - `ω_rec` 记录可信度：这件事是否真的发生过（**不随时间衰减**，只随矛盾或撤回变化）；
   - `m` 掌握现值：学生"现在"还会不会（随时间与 KT 保持率衰减）；
   - `a` 取用优先级：这条记忆现在值不值得取出来（纯检索优先级，指数衰减）。
   > 论文多用单一"置信度/价值分"同时承担三件事，会把"我记得他做对过"错当成"他现在还会"。
3. **双时间尺度遗忘**：取用优先级按天衰减，知识保持按 KT 模型+复习间隔衰减，两者互不覆盖。

**落地边界。** 复用现有 FastAPI/JSON 结构与 292 题、81 概念、DySemKT 模型；第一阶段仍然文件存储（原子写 + 单进程），不引入向量库/消息队列；无 LLM 时全链路必须可跑。

---

## 1. 现状审计（代码级）

### 1.1 现有组件

实际落点全部在 `data/students/<sid>/`（`agents._mem()` 把 `mem_root` 指到了 `STUDENTS_DIR`；`data/memory/` 只是遗留默认值，目前已空）：

| 位置 | 存了什么 | 生命周期 |
|---|---|---|
| `<sid>/interactions.jsonl` | 做题序列（problem_id/item/label/timestamp/concepts） | 只追加，供 KT |
| `<sid>/profile.json` | `knowledge_state` / `learning_style` / `risk_factors` / `recommended_next` | **整份覆盖写** |
| `<sid>/history.jsonl` | 逐轮对话（若写过） | 只追加，读取时截断 60 轮 |
| `<sid>/vectors.json` | `remember()` 存的长程"结论"（若启用嵌入） | 只追加、无上限、无过期 |
| `<sid>/learning/evidence.json` | 目标级状态（independent/assisted/attempted）+ 下次复习 | 每次 complete 覆盖 |
| `<sid>/learning/sessions/*.json` | 学习会话状态机 | 按会话 |
| `<sid>/tutor_sessions/*.json` | 辅导会话转写 | 按会话 |
| `<sid>/mastery.json`、`review.json`、`question_stats.json`、`gamify.json` | 概念级 EMA 掌握度、SM-2 复习、每题统计、XP | 各自独立更新 |

### 1.2 具体缺陷（都能在代码里指到）

| 编号 | 缺陷 | 位置 | 后果 |
|---|---|---|---|
| M-01 | `recall()` 无嵌入时退化为**字符集合交集**（`set(query.lower())`），中文几乎召回不到 | `kt/core/memory.py:141-146` | "长程记忆"名存实亡 |
| M-02 | `vectors.json` 只增不减，无去重、无过期、无上限 | `kt/core/memory.py:114-124` | 越用越慢、旧结论污染新场景 |
| M-03 | 画像整份覆盖：`set_profile` 只保留四个字段，其余丢失 | `kt/core/memory.py:73-82` | 无法回滚、无法解释变化 |
| M-04 | `interaction_count` 只改内存不落盘；`set_profile` 每调一次 +1 | `kt/core/memory.py:81,176` | 计数与实际交互无关 |
| M-05 | 会话"滚动摘要"只截断 60 轮，从不生成摘要 | `kt/core/memory.py:93-95` | 60 轮前的信息直接消失 |
| M-06 | 三套掌握状态并行：`study.mastery`（EMA）、`learning.evidence`（规则状态）、`profile.knowledge_state`（LLM 生成） | `kt/study.py`、`kt/learning.py`、`kt/agents.py:235-275` | 同一学生三个页面三个结论 |
| M-07 | `complete_session` 非幂等，重复调用重写证据并顺延复习 | `kt/learning.py:220-256` | 刷新/重试即污染 |
| M-08 | 无 `confidence`/`provenance`/`scope`/`status` 概念 | 全局 | 不能采信、不能审计、不能删除 |
| M-09 | 没有"不知道/放弃/超时"的事件类型，只能混入普通作答或直接丢弃 | `kt/tutor.py`、`kt/study.py` | 网络故障可能被记成"不会" |
| M-10 | 每次访问 `Memory(...)` 全量加载该生全部 jsonl | `kt/core/memory.py:35-38` | 事件变多后线性变慢 |
| M-11 | 每个模块各自 `mkdir` 各自写 JSON，无原子替换、无锁 | 多处 | 进程中断留下半截文件 |

### 1.3 六个真实会发生的坏场景

- **S1（三套答案）**：学生在"我的"里看到掌握度 0.62，"学习报告"显示 assisted，"KT 摘要"给出另一个预测值。
- **S2（记不住）**：学生三周前说过"我总分不清平衡力和相互作用力"，今天辅导时系统完全不提——因为向量召回按字符交集，`remember()` 里那条恰好没命中。
- **S3（一次误判永久污染）**：断网重试被记成答错，EMA 掌握度下调且没有任何机制撤销。
- **S4（串号/丢失）**：换设备或改用户名后，`student_id` 变化，历史记忆整体"失忆"；反向则可能读到别人的目录。
- **S5（生成课瞎猜）**：学生在"凸透镜成像"连续 4 次失败，生成新课时仍按 level=1 出基础页。
- **S6（无法解释）**：教师问"为什么判断他薄弱"，系统只能给一句 LLM 生成的话，没有证据链。

---

## 2. 目标与非目标

### 2.1 目标

| 编号 | 目标 | 可检验形式 |
|---|---|---|
| G1 | 单一事实源 | 所有学生状态都能从事件日志重建；同一日志重放两次结果哈希一致 |
| G2 | 可追溯 | 任意结论可回答"依据哪几条事件、什么时间、什么版本内容" |
| G3 | 可修正 | 新证据能推翻旧结论，且保留"被推翻"的历史 |
| G4 | 可信检索 | 给定当前课节/题目/对象，取出的记忆与人工黄金集一致 |
| G5 | 跨会话连续性 | 第 N 次会话能正确引用第 N−3 次的关键困难，且不重复说教 |
| G6 | 成本可控 | 单次辅导注入记忆 ≤ 800 tokens；无 LLM 时 p95 检索 ≤ 300ms |
| G7 | 合规 | 学生可查看/导出/删除自己的记忆；教师默认只看聚合，不看原文 |
| G8 | 可评测 | 提供离线重放 + 消融 + 反事实删除三套实验，不依赖真实学生 |

### 2.2 非目标

- 不做通用 Agent 记忆平台，不追求跨产品复用。
- 不重训 DySemKT、不改模型权重；KT 只作为 `m` 的一个信号源。
- 不引入向量数据库/消息队列/微服务；先文件，后按需 SQLite。
- 不做情绪推断或人格标签；不把"粗心/不努力"写成记忆。
- 不用 LLM 作事实裁决（物理答案、掌握结论都不行）。
- 不保存原始图片/音频；只存引用与哈希。

---

## 3. 设计原则

- **P1 事件是唯一事实源。** 学生状态、画像、图谱都是投影，可删可重建。
- **P2 LLM 只产假设。** 任何 LLM 输出写入前必须带 `status=candidate` 与来源；升级需事件确认或教师确认。
- **P3 三个独立量分离。** `ω_rec`、`m`、`a` 各自演化，互不覆盖（见 §9）。
- **P4 四标签。** 没有 `confidence/provenance/scope/status` 的条目不允许进入检索。
- **P5 面向使用方检索。** 不同调用方（辅导/教练/备课/报告/KT）有不同预算、不同禁区。
- **P6 优雅降级。** 无 LLM、无嵌入、无网络时，规则路径必须完整可用（与现有"AI 失败不阻断学习"一致）。
- **P7 写入门槛。** 宁可少记，不可记错；默认不记，例外才记。

---

## 4. 总体架构

```text
                         ┌──────────────────────────────────────────┐
                         │  Consumer Layer                          │
                         │  tutor / coach / lesson_gen / report / KT │
                         └───────────────┬──────────────────────────┘
                                         │ MemoryBundle（带引用与禁区）
┌────────────────────────────────────────▼────────────────────────────────┐
│ L4 Retrieval & Composer  查询构造 → 混合召回 → 打分 → 去冗 → 预算 → 组装 │
└───────┬───────────────────────┬───────────────────────┬─────────────────┘
        │                       │                       │
┌───────▼───────┐   ┌───────────▼────────┐   ┌──────────▼──────────┐
│ L1 Belief     │   │ L2 Narrative       │   │ L3 Memory Graph     │
│ 概念/目标学生状态 │   │ 事实 + 会话 + 摘要 │   │ 概念·错因·会话·课节 │
│ m, β, status  │   │ ω_rec, TTL, scope  │   │ 前置/共现/解释边    │
└───────▲───────┘   └───────────▲────────┘   └──────────▲──────────┘
        │ 规则推导              │ 整理/反思              │ 更新
        └───────────────────────┴───────────────────────┘
                                │
┌───────────────────────────────┴─────────────────────────────────────────┐
│ L0 Event Ledger（append-only，不可变，唯一事实源）                       │
│ view / answer / hint / help / redo / tutor_turn / coach_speak / review  │
└──────────────────────────────────────────────────────────────────────────┘

横切：Consolidator（整理）· Forgetting（遗忘）· Governance（权限与审计）· Evaluator（评测）
```

数据流：

```text
学习动作 → 事件 → (规则) 学生状态更新 → (批量) 候选事实 → (整理) 会话/图谱
                                              ↓
查询上下文 → 检索 → Bundle → LLM prompt（或规则兜底）→ 学生看到的话
```

---

## 5. 数据模型

存储位置：`data/students/<sid>/memory/`（与 `learning/`、`tutor_sessions/` 并列）。

```text
memory/
├── events.jsonl        # 只追加，按时间排序
├── beliefs.json        # 当前学生状态快照（可由 events 重建）
├── facts.json          # 事实/偏好（含候选与弃用）
├── episodes/           # 每会话一份摘要 + 引用
├── graph.json          # 记忆图谱（节点/边，可由 beliefs+facts 重建）
├── audit.jsonl         # 审计：读/写/删除/导出
└── meta.json           # schema 版本、迁移来源、统计
```

### 5.1 事件 Event

```json
{
  "id": "evt_01JABCD3",
  "schema": 1,
  "sid": "demo_student_001",
  "ts": 1792749349,
  "session": "sess_7f21",
  "type": "answer",
  "scope": "private",
  "source": {"app": "v2", "lesson": "gen-6a92ffce3d", "lesson_rev": 4, "page": "p5", "block": "b2"},
  "payload": {
    "concept": ["凸透镜成像的规律"],
    "item": "q_118",
    "response": "B",
    "correct": false,
    "hints_used": 0,
    "duration_ms": 21400,
    "attempt": 1
  },
  "evidence": {"weight": 0.9, "kind": "failure"},
  "prev": "evt_01JABCD2",
  "hash": "sha256:…"
}
```

事件类型（第一版 12 种）：

| type | 触发 | 关键 payload | 喂给学生状态？ |
|---|---|---|---|
| `session_start` / `session_end` | 进/退出课节 | lesson, rev | 否 |
| `view` | 翻到某页 | page, dwell_ms | 否（只算活跃度） |
| `answer` | 提交作答 | item, correct, duration | 是 |
| `hint` | 请求提示 | ref, level | 是（降独立性） |
| `help` | 请求讲解/看例题 | kind | 是（降独立性） |
| `redo` | 重做整课/单块 | target | 是（校正） |
| `review` | 到期复习完成 | objective, context | 是（保持） |
| `tutor_turn` | 辅导一问一答 | refs, intent | 否（入会话） |
| `coach_speak` | 教练开口 | reason, text_hash | 否（防重复） |
| `teacher_note` | 教师备注/纠错 | objective, note | 是（强证据） |
| `self_report` | 学生自评"会/不会" | concept, belief | 是（弱证据） |
| `system` | 迁移/导入/删除 | action | 否 |

规则：

- 只追加；修正靠新事件（`type=system, action=correct`），不改旧行。
- 每行带 `hash` 与 `prev`，可检出篡改/空洞。
- `scope` 默认 `private`；事件一旦写入，作用域只可收紧不可放宽（防止事后扩大可见范围）。

### 5.2 学生状态 Belief

按「概念」与「学习目标」两个粒度存；目标是概念的组合视图。

```json
{
  "subject": {"kind": "concept", "id": "凸透镜成像的规律"},
  "mu": 0.42,
  "beta": {"success": 3, "failure": 5},
  "omega_rec": 0.83,
  "status": "unstable",
  "misconceptions": [
    {"id": "upright_vs_inverted", "count": 3, "last_seen": 1792749349,
     "confidence": 0.71, "provenance": ["evt_…", "evt_…"]}
  ],
  "features": {
    "last_attempt": "q_118", "last_correct": false,
    "hints_used_total": 4, "duration_median_ms": 19200,
    "distinct_items": 6, "transfer_success": 0, "retained": 0
  },
  "kt_prior": {"p": 0.37, "model": "dysemkt-best", "at": 1792749349},
  "updated": 1792749349,
  "provenance": ["evt_a", "evt_b", "evt_c"]
}
```

`status` 取值沿用学习蓝图的六态并加一个回归态：

`unseen → attempted → assisted → independent → transferred → retained`，以及从独立/迁移跌回的 `unstable`。

判定规则（确定性，写死在 `belief.rules`，可单测）：

| 证据组合 | status |
|---|---|
| 无任何作答 | `unseen` |
| 有作答但从未做对 | `attempted` |
| 做对但用过提示/看讲解 | `assisted` |
| 未用提示做对同族新题 | `independent` |
| 换情境（不同题族）未用提示做对 | `transferred` |
| 到期复习（≥ 计划间隔）未用提示做对 | `retained` |
| 曾 independent 后连续 2 次失败 | `unstable`（并生成回归会话） |

### 5.3 事实 Fact

```json
{
  "id": "fact_01J9Z",
  "kind": "misconception",
  "subject": "凸透镜成像的规律",
  "text": "把“像正立”等同于“放大镜”，忽略物距区间",
  "value": {"misconception_id": "upright_vs_inverted"},
  "omega_rec": 0.64,
  "status": "candidate",
  "scope": "private",
  "created": 1792740000,
  "last_confirmed": 1792749349,
  "ttl_days": 90,
  "provenance": ["evt_…", "evt_…"],
  "source": {"kind": "llm_extract", "model": "deepseek-chat", "prompt": "fact_extract@v1"}
}
```

`kind`：`misconception` / `preference` / `strategy` / `goal` / `constraint`（如"不能提分数排名"）。
`status`：`candidate`（LLM 提出，默认）→ `confirmed`（≥2 条跨情境事件或教师确认）→ `retired`（3 次反证或 TTL 到期）。

### 5.4 会话 Episode

一次会话一份，压缩后 ≤ 200 字，带引用：

```json
{
  "id": "ep_20261023_01",
  "session": "sess_7f21",
  "lesson": "gen-6a92ffce3d", "rev": 4,
  "started": 1792748747, "ended": 1792749349,
  "summary": "第 4 次尝试凸透镜；独立答对 2 题，作图题靠第 2 层提示；仍未区分 u>2f 与 f<u<2f。",
  "signals": ["hint_level_2_effective", "upright_vs_inverted"],
  "outcome": {"answered": 6, "correct": 3, "independent": 2},
  "embedding_ref": "vec_…",
  "scope": "private"
}
```

### 5.5 记忆图谱

节点：`concept`、`objective`、`misconception`、`episode`、`fact`、`lesson`。
边（有向、带权重）：`prereq_of`、`co_occurs`、`explains`（事实解释现象）、`contradicts`、`precedes`（会话先后）、`practiced_in`（概念↔课节）。

用途：① 检索时 1-hop 扩展召回；② 回答"为什么"时给出路径；③ 生成课时按前置链补讲。

### 5.6 检索结果 Bundle

```json
{
  "consumer": "tutor",
  "context": {"lesson": "gen-6a92ffce3d", "page": "p5", "concept": ["凸透镜成像的规律"]},
  "beliefs": [{"concept": "凸透镜成像的规律", "mu": 0.42, "status": "unstable"}],
  "facts": [{"id": "fact_01J9Z", "text": "…", "omega_rec": 0.64}],
  "episodes": [{"id": "ep_20261023_01", "summary": "…"}],
  "paths": [["凸透镜成像的规律", "prereq_of", "光的折射"]],
  "constraints": ["不得直接给出选项答案", "不得声称学生已掌握", "不得引用其他学生数据"],
  "citations": ["evt_a", "evt_b"],
  "token_estimate": 512,
  "built_at": 1792750000,
  "deterministic": true
}
```

---

## 6. 写入路径

### 6.1 采集点

| 现有位置 | 写入事件 | 备注 |
|---|---|---|
| `kt/learning.py:submit_step` / `request_hint` / `complete_session` | answer/hint/help/review | 替换直接写 `evidence.json` |
| `kt/study.py:answer` | answer（题库刷题） | 保留 EMA 作为视图，不再作为事实源 |
| `kt/tutor.py:chat` / `judge` | tutor_turn / answer | 会话结束批量 flush |
| `kt/coach.py` 的开口决策 | coach_speak | 用于防重复 |
| `kt/web/server.py` 的 progress 接口 | view / session_start/end | 前端翻页上报 |
| 教师端操作 | teacher_note / redo | 强证据 |

### 6.2 事件 → 学生状态（确定性规则）

证据权重表（第一版，可调）：

| 证据 | weight | 作用 |
|---|---|---|
| 独立做对（新题、无提示） | 1.0 | m↑、β.success+1 |
| 借助提示做对 | 0.5 | m↑ 较弱，status 最高 `assisted` |
| 看讲解后做对 | 0.2 | 不计独立 |
| 做错 | 0.8 | m↓、β.failure+1 |
| 超时/放弃/网络失败 | 0（记 `unknown`，单独事件） | **不惩罚** |
| 看答案后重做 | 0.1 | 不算独立迁移 |
| 换情境做对 | 1.2 | `transferred` |
| 到期复习做对 | 1.3 | `retained` |
| 学生自评 | 0.3（上限） | 只调 ω_rec，不调 m |
| 教师备注 | 1.5 | 可覆盖状态，留痕 |

m 更新（动量式，带步长衰减）：

```text
成功： m' = m + η_n · w · (1 − m)
失败： m' = m − η_n · w · m
η_n   = 0.35（第 1–2 次）/ 0.20（第 3–5 次）/ 0.12（第 6 次起）
m ∈ [0, 0.99]；冷启动 m=0.2，且标注 source=cold_start（不冒充预测）
```

β 为 Beta 后验计数：`ω_rec = (success + 1) / (success + failure + 2)`，再乘来源折扣（LLM 0.7 / 事件 1.0 / 教师 1.0）。

### 6.3 候选事实抽取

- 触发：`session_end`、或累计 8 条事件、或学生明确自述。
- 输入：本会话事件序列 + 当前学生状态 + 相关概念（不塞全量历史）。
- 输出：结构化候选列表（JSON schema 校验，最多 5 条/次）。
- 硬约束：禁止输出答案键、禁止跨学生、禁止人格评价、禁止"已掌握/已放弃"这类结论式断言。
- 默认 `status=candidate`、`scope=private`（教师端默认只看聚合与证据，见 §10）；需下一次会话再被证实才升 `confirmed`。

### 6.4 合并 / 冲突 / 去重

- 规范化键：`kind + subject + misconception_id`；无 id 时用文本归一化。
- 相似度：嵌入余弦 ≥ 0.86 视为同一条 → 合并计数、取较新表述。
- 同向证据：`ω_rec ← ω_rec + η·(1−ω_rec)`（CogEvo 式动量，η=0.25）。
- 反证：`ω_rec ← ω_rec · (1−η)`；若跌到 0.4 以下转 `retired`；**两条都保留**，加 `contradicts` 边。
- 不允许直接删除事实（除非用户删除，见 §10）。

### 6.5 写入闸门（Write Gate）

按顺序过滤，任一条不过就不写：

1. 出处完整（`provenance` 非空、事件存在）。
2. 作用域合法（`scope` ∈ {private, teacher, class, research}，默认 private）。
3. 不含答案键/密钥/PII/图片音视频原文。
4. 不是瞬时状态（"当前在第 3 页"这类不进事实层）。
5. 未超过配额（每会话新增事实 ≤ 5，活跃事实 ≤ 80，超出触发压缩）。
6. 不与更强来源冲突（教师备注 > 事件 > LLM）。

### 6.6 幂等与原子性

- 事件 ID 由 `sid + session + seq` 派生，重复提交返回同 ID（幂等）。
- 所有 JSON 写入：`tmp` 文件 + `os.replace`；写前加学生级文件锁。
- 学生状态更新以 `(event_id)` 为幂等键，重放同批事件不重复计分。

---

## 7. 读取路径

### 7.1 查询构造

从消费方取四元组：`{lesson, page, concept, item/object}` + 学生 + 时间，生成结构化 query：

```text
must:  该概念 / 该目标 / 当前课节相关
should: 该概念的前置与易混概念（图谱 1-hop）
filter: scope ∈ 当前可见集合；status ≠ retired
```

### 7.2 混合召回

1. **结构化**：按 subject 直接命中（O(1) 索引）。
2. **向量**：会话摘要与事实文本取 top-20（有嵌入时）。
3. **图扩展**：1-hop 相邻概念/错因，最多 10 条。

### 7.3 打分

```text
score = 0.45·rel + 0.20·imp + 0.15·rec + 0.10·conf + 0.10·graph − 0.15·redundancy

rel   = 概念匹配 1.0 / 嵌入余弦 / 图距离衰减 0.8^d
imp   = log1p(证据条数) / log1p(该生最大证据条数)     # 越有证据越重要
rec   = exp(−Δhours / τ) × (同日 1.2)               # NEXILA 式时间衰减
conf  = ω_rec
graph = 与当前课节/目标直接相连 = 1，否则 0
redundancy = 与已选条目的最大相似度（MMR，λ=0.5）
```

默认时间常数 `τ`：会话 168h（7 天）、事实 720h（30 天）、学生状态 2160h（90 天）。**只影响排序**。

### 7.4 使用方配置

| 使用方 | 预算 | 必给 | 禁给 | 超时 |
|---|---|---|---|---|
| `tutor` | ≤ 800 tokens | 当前概念学生状态、最近 2 条会话、已确认错因、上次尝试 | 答案键、其他学生、结论式断言 | 300ms（无 LLM 路径） |
| `coach` | ≤ 200 tokens | 最近 3 条事件、本页要点、上次开口时间 | 长历史、诊断结论 | 100ms |
| `lesson_gen` | ≤ 900 tokens | 概念层级、前置未掌握、偏好讲法、已生成过什么 | 原始对话 | 500ms |
| `report` | ≤ 1200 tokens | 证据链、不确定性、复习状态 | 猜测 | 1s |
| `kt_feed` | 无预算 | 结构化特征（难度、时长、错因、保持率） | 文本语义/会话 | 异步 |

### 7.5 引用与禁区

Bundle 必须带 `citations`，消费方在输出里可展开"依据"；`constraints` 作为硬提示注入（如"不得直接给答案"），并在服务端做关键词兜底检查。

---

## 8. 整理（Consolidation）

触发：会话结束 / 累计 20 条新事件 / 每日一次定时。

三步：

1. **整理**：把本会话事件压成 Episode（≤200 字，模板优先，LLM 仅在失败时兜底）。
2. **反思**（结构化，不是自由发挥）：
   - 哪些学生状态发生了变化（Δm > 0.1）？
   - 哪些事实被确认/被反证？
   - 哪条策略有效（如"第 2 层提示后能独立完成"）？
   - 下次该先验证什么（生成 1–2 个假设）？
3. **重分组**（LOOM 式）：若某概念反复与相邻概念共同出现，在图中新建/重命名"主题"节点（如"透镜成像"聚合三个概念），但**只在教师发布的课程树内聚合**，不凭空造课。

整理输出写入 `episodes/`、更新 `facts.json`/`graph.json`，并记录一条 `system` 事件（可审计）。

---

## 9. 遗忘与保持（三个独立量）

### 9.1 三个量

| 量 | 含义 | 随时间 | 谁会改 |
|---|---|---|---|
| `ω_rec` | 这条记录/事实有多可信 | **不衰减** | 反证、撤回、教师 |
| `m` | 学生现在还会不会 | 衰减到"未练先验"，不是 0 | 新证据、KT 保持率 |
| `a` | 现在值不值得取出来 | 指数衰减 | 仅排序 |

### 9.2 m 的时间衰减

```text
m(t) = m_last · R(t) + m_prior · (1 − R(t))
R(t) = exp(−Δt / s_concept)
m_prior = 0.2（冷启动先验）
s_concept：优先取 DySemKT 的保持估计；无则默认 14 天，可在配置中按模块覆盖
```

注意：`m` 下降**不等于**"忘了"，只是"最近没证据"；当 `m < 0.35` 且 `ω_rec` 尚可时，文案用"需要再确认"而不是"不会"。

### 9.3 会话/事实的压缩与淘汰

```text
active ──30 天未访问──▶ dormant ──再 60 天──▶ compressed（摘要 ≤120 字，原文 tombstone）
   │                                              │
   └── 用户删除 ──▶ deleted（内容移除，保留 audit 记录，不含正文）◀──┘
```

- 事实 TTL：`preference` 180 天、`misconception` 90 天（除非再次被证实）、`goal` 达成后 30 天。
- 学生状态不删：只要还有事件，就保留；证据被用户删除时，学生状态重算。

### 9.4 与复习调度耦合

- 复习间隔继续用现有 SM-2 简化版，但输入从"题"改为"概念/目标"。
- KT 预测只用于**排序候选复习**，不作为"必须复习"的依据。
- 复习做对 → `retained` 证据；做错 → `unstable`，并把相关事实 `last_confirmed` 保持原值（不因一次失败就弃用）。

---

## 10. 权限、审计与隐私（K12 必做）

| 项 | 设计 |
|---|---|
| 作用域 | `private`（默认）/ `teacher`（教师可见）/ `class`（班级聚合）/ `research`（匿名，需显式同意） |
| 同意 | 注册时勾选；设置页可改；改小立即生效（检索按当前 scope 过滤） |
| 教师可见 | 默认只看聚合与证据摘要，不看原始对话；原文需学生授权 |
| 学生可见 | "我的记忆"面板：看到系统记了什么、为什么记、可标记"这不对"、可删除 |
| 导出 | `GET /api/elm/export` 返回 JSON（不含内部 hash/审计） |
| 删除 | 立即从索引移除；原始事件 tombstone；审计保留"某时删除某类记录"不含正文 |
| 审计 | 读敏感记忆、导出、删除、教师查看都写 `audit.jsonl` |
| 保留期 | 默认一个学年，可在 `data/settings.json` 配置 |
| 禁止 | 答案键、其他学生数据、人脸/声音原始文件、排名与人格评价、跨产品共享 |

---

## 11. 与现有系统集成

| 模块 | 改动 | 风险 |
|---|---|---|
| 新增 `kt/elm/` | `schema / store / writer / belief / facts / graph / retrieval / consolidate / decay / governance / service` | 包变大，需守住分层（memory 不反向依赖 web） |
| `kt/core/memory.py` | 改为薄适配层，保留 `add_turn/recall/remember/add_interaction` 签名，内部转事件 | 旧调用点需逐个切换，避免双写 |
| `kt/agents.py` | `analyst` 读学生状态而非整份重生成；`predict` 注入 KT 特征；`chat` 用 Bundle | 画像文案可能变化，需快照对比 |
| `kt/tutor.py` | 上下文由 `ELMService.bundle(consumer="tutor")` 提供；会话结束 flush | SSE 首字延迟 |
| `kt/coach.py` | 读 Episode + 最近事件；`coach_speak` 防重复 | 冷却逻辑与记忆去重叠加，可能"更沉默" |
| `kt/lesson_gen.py` | `plan` 读取概念学生状态（层级/前置/偏好） | 生成结果变化，需回归样例 |
| `kt/learning.py` | 事件化；`evidence.json` 改为视图 | 现有接口兼容 |
| `kt/study.py` | EMA 降级为视图；与学生状态对齐 | 旧测试依赖 EMA 数值 |
| `kt/web/server.py` | 新增 `/api/elm/{summary,items,export,forget,audit}` | 鉴权必须与现有 `_user` 一致 |
| `public/v2.html` | "我的"新增"记忆"入口（列表 + 删除 + 说明） | 单文件已 2712 行，需谨慎插入 |

**迁移**：旧 `profile.json` / `vectors.json` / `interactions.jsonl` / `evidence.json` 一次性转事件，`source.kind="migrated"`，`ω_rec` 打 0.6 折扣；旧文件保留只读一个版本；开关 `MEMORY_V2=0` 可回滚。

---

## 12. 与已有工作的关系（借鉴矩阵）

| 来源 | 机制 | 我们采用 | 我们改造/拒绝 | 差异点 |
|---|---|---|---|---|
| **CogEvo-Edu** | CPL 双记忆 + 置信度动量 Ψ；KEL 价值函数（频次/时间/语义密度）与三态压缩；MCL 双环元控制 | 置信度动量、生命周期三态、整理触发 | 拒绝"LLM 提取即写入画像"；拒绝用 LLM-judge 当系统内部价值函数 | 我们的价值由**确定性证据**给，不由 LLM 打分 |
| **LOOM** | 学习者记忆图谱、掌握度跟踪、完成后重分组、活动窗口过滤 | 图谱结构、重分组、时间窗（active 10 天） | 拒绝开放域"从日常聊天推断学习主题"；我们只锚定教师发布的概念树 | 证据锚定，避免造出无审核内容 |
| **NEXILA** | 时间衰减 λ=0.1/天 + 同日 boost 1.2；同意作用域；检索前策略闸门；页级引用 | 时间衰减与同日 boost、scope、引用、审计 | 拒绝"难度匹配/前置推理"仅停留在架构声明 | 我们把前置推理真正接到课程图谱上 |
| **CAKT-Agent** | 统一记忆模块（数据/教育先验/中间状态）；五维情境（难度、关联、时长、错因、学习增益）；MoE 门控；可解释诊断 | 五维特征作为学生状态的 `features`；可解释报告 | 不重训 MoE、不改 KT 权重 | KT 只作 `m` 的一个先验，不吞掉记忆系统 |
| **教育 Agent 综述** | 短/长记忆、语义/会话、检索（新近/相关/重要）、反思、写入（合并/选择性移除） | 术语与操作对齐；检索三维打分 | 拒绝"单一综合分" | 三个独立量分离 + 四标签 |

**一句话定位**：CogEvo 管"记忆怎么进化"，LOOM 管"记忆怎么长成图"，NEXILA 管"记忆怎么受时间与同意约束"，CAKT 管"记忆怎么喂给 KT"。ELM 管的是**这些记忆凭什么可信**——每条都要有证据、有作用域、能重放。

---

## 13. 研究贡献（若写成论文）

| 编号 | 主张 | 需要什么证据才算成立 |
|---|---|---|
| C1 | 可重放记忆：学生状态完全由事件推导，重放哈希一致 | 同一事件日志重放 100 次结果一致；注入 1 条错误事件可定位受影响条目 |
| C2 | 三个独立量分离优于单轴置信度 | 与"单轴版本"对比：过度断言率↓、掌握校准（ECE）↓、教师信任评分↑ |
| C3 | 证据锚定图谱优于开放域记忆 | 同数据下检索 precision@3 更高、无关内容率更低 |
| C4 | K12 权限与审计嵌入检索是必要设计 | 红队测试 0 泄露；删除后 1 次请求内不可召回；教师/学生视图差异可审计 |
| C5 | 反事实删除能验证记忆因果贡献 | 删除某事实后，对应回答/推荐按预期变化，非目标项不变 |

**诚实边界**：没有真实学生长期数据前，只能声称"系统设计与离线/合成评测"，不能声称"提升学习成绩"。

---

## 14. 评估协议

### 14.1 三层测试

| 层 | 方法 | 通过标准 |
|---|---|---|
| 单元 | 规则表、幂等、原子写、作用域过滤 | 规则用例全覆盖；重复写入不重复计分 |
| 重放 | 用真实/合成事件日志重建学生状态 | 哈希一致；重建耗时 < 2s/学生 |
| 场景 | 合成学生 × 多会话脚本 | 指标见下 |

### 14.2 黄金集（人工标注 50 条）

每条：`上下文（课节/题/概念）→ 期望召回的记忆 id 列表 + 期望禁区`。
指标：`precision@3`、`recall@5`、`MRR`、`禁区违反率`。

### 14.3 合成学生

12 个画像（掌握度、错因、偏好各不同）× 30 次会话脚本，覆盖：冷启动、反复失败、迁移成功、长期不练、误判后修正、换课节。

指标：

| 维度 | 指标 | 目标（首版） |
|---|---|---|
| 记忆正确性 | 召回准确率 / 矛盾率 | P@3 ≥ 0.8；矛盾率 < 5% |
| 连续性 | 重复提问率（re-ask） | 比现状降 ≥ 30% |
| 个性化 | 提示层级匹配、掌握相关 ρ | ρ ≥ 0.6 |
| 成本 | tokens/轮、p95 延迟、存储增长 | ≤ 800、≤ 300ms（无 LLM）、< 50KB/学生/月 |
| 权限与审计 | 泄露、删除生效、审计完整 | 0 / 1 请求内 / 100% |

### 14.4 消融

`A0` 无记忆 → `A1` 现状（向量+画像） → `A2` +学生状态 → `A3` +图谱 → `A4` +时间衰减 → `A5` +整理 → `Full`。
每档只加一个机制，报告同一脚本上的差值；显著性用配对 bootstrap（n=12 画像 × 30 会话，报告 95% CI）。

### 14.5 语义/会话质量

LLM-as-judge 只判"是否贴合该生历史、是否越界断言、是否重复"，3 模型集成 + 20% 人工抽查（报告一致性 Krippendorff α）。**不用它判对错**。

---

## 15. 风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| 事实抽取噪声 | 错误标签污染 | 默认 candidate；两次确认才 confirmed；可一键弃用 |
| LLM 成本/延迟 | 辅导变慢 | 记忆检索走规则；抽取异步批量；无 LLM 全链路可跑 |
| 事件量增长 | 文件变大变慢 | 按月分片 + 索引；超过阈值再上 SQLite |
| 与现有三套状态冲突 | 页面不一致 | 先做"单一读取口"，EMA/evidence 变视图，一个版本后删旧写路径 |
| 迁移丢数据 | 学生状态丢失 | 迁移前全量快照；双读对比；开关回滚 |
| 过度设计 | 两周做不完 | 按计划表 MVP 先跑通 tutor 一条链路 |
| 隐私 | K12 合规风险 | 默认 private、教师只看聚合、审计、删除可验证 |
| 论文主张过大 | 审稿风险 | 只声称设计+离线评测；学习效果留待 S10 |

---

## 16. 需要你拍板的决策

| 编号 | 决策 | 选项 | 我的建议 |
|---|---|---|---|
| D1 | 存储 | 文件优先 / SQLite 优先 | 文件优先（可重放、易审计）；事件 > 5 万条再迁 |
| D2 | 范围 | 只记学习相关 / 也记聊天偏好 | 只记学习 + 交互偏好；不记生活闲聊 |
| D3 | 教师可见性 | 聚合 / 聚合+证据 / 原文 | 聚合+证据，原文需授权 |
| D4 | LLM 权限 | 可写事实 / 只能提候选 | 只能提候选 |
| D5 | 论文定位 | 系统论文 / 机制论文 | 机制（C1+C2）为主，系统为证 |
| D6 | 首版范围 | 2 周 MVP / 4 周完整 | 2 周 MVP（tutor 单链路），再扩 |

---

## 16.5 实现差异（v0.2 回写）

实现时对设计做了四处收敛，均已写进代码与测试：

1. **m 用加权 Beta 后验均值** `(s+0.4)/(s+f+2)`，不再用动量更新；动量只保留给事实置信度。原因是后验均值在离线校准中更稳（MAE 0.109 vs EMA 0.137）。
2. **ω_rec 改为证据量函数** `1 − exp(−(s+f)/3)`：记录可信度只随证据增加，不与对错比例挂钩，落实三个独立量分离。
3. **事实合并阈值 0.82**：0.86 对中文近义改写过严。
4. **陈旧淘汰默认关闭**：六次窗口会误删仍活跃的错因；保留 `retire_stale()` 显式调用，检索用时间衰减降权。

另外，会话落在 `episodes.json`（原子写），不是 `episodes/` 目录；前端“我的记忆”面板尚未实现，当前提供接口与审计。

## 17. 术语

| 词 | 含义 |
|---|---|
| 事件 | 学生或系统发生的一次不可变记录 |
| 学生状态 | 对某概念/目标当前状态的推导结论 |
| 事实 | 关于学生的稳定陈述（错因、偏好、策略） |
| 会话 | 一次会话的压缩记录 |
| `m` | 掌握现值 |
| `ω_rec` | 记录可信度 |
| `a` | 检索取用优先级 |
| Bundle | 给某个使用方的一组记忆 + 约束 + 引用 |
| 重放 | 从事件重建学生状态的过程 |
| 整理 | 会话压缩 + 反思 + 图谱重分组 |
