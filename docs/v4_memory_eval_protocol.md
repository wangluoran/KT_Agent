# v4 物理长教学记录记忆评测：统一评测协议（论文版）

本协议用于 `data/evaluation/kt_agent_physics_long_teaching_v4`。核心原则：**所有记忆系统看到同一份原始记录、使用同一交付预算、接受同一答题/评分流程，禁止注入生成脚本中的 gold/outcome 标签。**

## 1. 数据与任务

- 20 个案例 × 10 类查询 = 200 条查询；每个案例 24 次课、20 个概念、15 条/课同班干扰记录、1 条/课课堂事务记录。
- 记录文本本身已带“第X周周X（第X次课）”和说话人，不需要评测器额外补时间戳；课堂纪要是唯一包含学习时长变化（第17次课起 20 分钟）和学生偏好的位置。
- 输出为 0–100 连续分，按 200 题均分，同时报告 10 类均分、按案例聚类 bootstrap 95% CI（2000 次重采样）。

## 2. 统一上下文预算

- 所有系统主表一律使用 **8192 token 交付预算**（只限制交给答题模型的上下文，不限制离线索引大小）。
- 由于不同模型 tokenizer 不同，协议默认用固定启发式估算 `ceil(0.82 × 字符数)`，并在附录报告所用 tokenizer 复核值；所有系统必须使用同一个估算函数，实际交付 token 不得超过预算。
- 不设置 full_ledger 基线。

## 3. 统一入库与输入隔离

- 每案例统一构建 canonical documents：24 条课堂纪要 + 24×36 条记录；每条 document 包含原始文本和 `session/student/concept/kind` 元数据，但不包含 `reference`、`scoring`、任何生成期 outcome 标签。
- 所有系统 receive 同一份 canonical documents；ELM 的适配器使用 `kt/elm/extraction.py` 把课堂文本确定性地转换为结构化事件（scope=`class`，viewer=`teacher`）。提取规则只读取交付文本和公开元数据（`session/student/concept/kind`），不读取 `reference`、`scoring`、`focus_concepts` 或生成期 outcome：
  - 目标学生的作答文本按可审计的措辞线索判定为 `answer` 事件（错误作答/提示协助/独立作答），并从原文引号抽取“错误想法”作为 misconception 候选；
  - 同班其他学生的记录（`student != target_student`）、课堂纪要（`kind=summary`）和课堂事务记录只作为中性 `teacher_note` 保留，不写目标学生的掌握状态；
  - `answer` 事件携带 `correct/hints_used/is_review/item/family`，由 ELM `BeliefStore` 重放为概念级掌握状态；不写任何 gold 标签。
- 禁止根据 `query.id` 或 `focus_concepts` 反向过滤/挑选证据；检索只允许使用 `query.query` 文本（ELM context 中 `concepts=[]`，测试开放查询）。

## 4. 参与对比的系统（按可复现能力如实命名）

| 系统 | 论文中的准确名称 | 说明 |
|---|---|---|
| `bm25` | Raw BM25 record retrieval | 记录级中文 bigram BM25，按 token 预算截断；不使用元数据答案 |
| `recent` | Recent-window baseline | 按时间从新到旧填满 8K token 预算 |
| `elm_offline` | ELM (structured learner-state memory + sparse/keyword hybrid, no external embedding API) | 写结构化 `answer/teacher_note` 事件；查询无显式概念时通过 ELM 自身意图路由汇总已存储的学习状态，并叠加时间偏好排序；无 embedding key 时向量通道诚实降级为 sparse+keyword RRF，不调用任何外部 API |
| `reme_native` | ReMe 0.4.3 file-native layer (no LLM) | 原始记录按会话写成 markdown 笔记；只调用 ReMe `write/search`，不写 gold 标签；search 默认无 embedding 时退化为关键词/BM25 |
| `grepmem_grep` | GrepMem deterministic grep baseline | 原始记录构建 lossless history，调用仓库 `agents.common.grep_history`；因 RL 策略权重未公开，pattern 用查询 bigram 的确定性替代 |

> 当前仓库中 ReMe/GrepMem 旧脚本绑定已删除的 42 题 probes，不得复用旧结果；本 harness 是面向 v4 的无标签重写版本。

## 5. 指标

1. **主指标**：v4 连续总分（0–100）+ 按案例聚类 bootstrap 95% CI。
2. **分类指标**：10 类任务均分。
3. **诊断指标（不替代主指标）**：实际交付 token 数、预算利用率、目标概念是否出现在交付上下文、gold 证据课次是否出现在交付上下文。
4. **公平性审计**：交付上下文不得出现 `reference` 原文或 gold 标签字段；同一案例所有系统输入文档数一致。

## 6. 运行方式（不调用外部 API）

```bash
python scripts/v4_memory_harness.py --limit-cases 1 --systems bm25,recent,elm_offline,reme_native,grepmem_grep --out reports/v4_memory_protocol/pilot.json
```

已移除 full_ledger。ReMe 与 GrepMem 均以无标签原始记录接入；全量对比时默认系统为 `bm25,recent,elm_offline,reme_native,grepmem_grep`。

ELM 适配修复（本仓库已修改）：
- `kt/elm/extraction.py`：确定性课堂记录 → 结构化事件提取；区分目标学生作答、提示协助、错因、中性事务和同班干扰记录；不读取金标。
- `kt/elm/belief.py`：新增 `consecutive_independent`（连续独立正确），提示协助或失败会重置该连续计数，避免把“有提示的成功”误报为独立作答次数。
- `kt/elm/learning_summary.py` + `kt/elm/service.py::_learning_state`：当查询没有显式 concepts/subskills 时，ELM 根据教学意图（薄弱点、反复错因、下一节、进步、考试风险、早期证据、适配等）从事件账本聚合概念状态、早期/近期窗口、首次出错课次和错因，并渲染进 bundle；非聚合查询仍严格按 concepts/subskills 过滤。
- `kt/elm/retrieve.py::render_bundle`：渲染 `[学习状态/概念#i]` 结构化状态行（掌握度、成功/失败、连续独立正确、错因、首次出错课次等），原始证据仍以 `[召回原始证据]` 逐条给出。
- `kt/elm/hybrid.py`：依据查询的时间意图（早期证据/近期诊断）对无 reranker 的融合排序加入小幅时间偏好；不改变通用查询的 RRF 排序。
- 评测时设置 `max_chunks=48`、`max_chars=int(8192/0.82)`，与统一预算对齐；此前 24 块上限导致 ELM 仅交付约 61% 预算。