# 知识图谱实施计划（KG v1）

> 配套：[知识图谱蓝图](KNOWLEDGE_GRAPH_BLUEPRINT.md)、[出题与复习重建设计](QUESTION_REVIEW_DESIGN.md)
> 版本：v0.1　日期：2026-10-26
> 规则：每个阶段有独立验收；先保证图正确，再接入规划，最后做前端；任何阶段可回滚。

---

## 实施状态（2026-10-26）

KG1 已完成：`kt/graph/` 建图/校验/布局，`scripts/build_concept_graph.py` 产出
`data/content/graph/kg-20261026.json`（373 节点 / 356 边）与 [审计报告](reports/graph/audit.md)。
KG2 已完成：学生叠加层、`/api/graph/map|node|path|next`、地图布局（level/lane）。
KG3 已完成（Q2 部分）：`kt/questions/planner.py` 读 ELM + 先修图，`study.plan` 返回
`planner` 目标与每题的 `planner_reason`；到期复习按图深度排序。
KG4 代码已完成：`public/graph-map.js`、`graph-map.css`、v2 第五个导航「知识地图」（`#/map`）；
静态资源与接口已通过 HTTP 验证，待真实浏览器截图验收。
旧 `data/content/knowledge_graph.json` 未覆盖；旧 `/api/graph*` 保留，新接口已可给前端用。

---

## 0. 总览

| 阶段 | 目标 | 交付 | 验收关卡 | 预估 | 依赖 |
|---|---|---|---|---|---|
| **KG0** | 冻结图 schema 与数据口径 | schema 文档、现状审计 | 概念口径/边类型/版本规则确认 | 0.5 人日 | — |
| **KG1** | 重建概念先修图 | `concept_graph` 构建器、版本快照、校验 | DAG、覆盖率、确定性 | 2 人日 | KG0 |
| **KG2** | 学生叠加层与地图 API | overlay/layout、`/api/graph/map` 等 | 81 节点 <100ms，接口契约 | 2 人日 | KG1 |
| **KG3** | 接入出题与复习 | planner/review 读图，`reason` 带路径 | 先修违规率下降，复习前置优先 | 2.5 人日 | KG2、Q2/Q3 |
| **KG4** | 前端学习地图 | `graph-map.js/css`、`#/map`、移动端 | 任务测试、性能、可访问性 | 3 人日 | KG2 |
| **KG5** | 评测与灰度 | 回放/对比报告、开关、文档 | 指标达标，可回滚 | 2 人日 | KG3、KG4 |

**合计约 12 人日**（AI 结对估算，含测试）。建议 3 周。

```text
KG0 ─▶ KG1 ─▶ KG2 ─┬─▶ KG3 ─┐
                   └─▶ KG4 ─┴─▶ KG5
```

KG3 与 KG4 可并行；都依赖 KG2。

---

## 1. KG0：冻结 schema 与口径（0.5 人日）

| 任务 | 产出 |
|---|---|
| KG0-01 确认 canonical 概念集 | 课程 70 + 题库额外 11 的标记规则 |
| KG0-02 确认边类型与方向 | `prereq_of` / `assesses` / `practiced_in` / `related_to` / `misconception_of` |
| KG0-03 确认版本与回滚 | `kg-<date>.json` + 当前指针 + `graph_version` |
| KG0-04 确认前端入口 | 新增 `#/map`，不替换现有四页 |

**关卡 G-KG0**：上述四项写入蓝图；无未决口径。

---

## 2. KG1：构建概念先修图（2 人日）

| 任务 | 文件 | 说明 |
|---|---|---|
| KG1-01 图数据模型 | `kt/graph/schema.py` | 节点/边 dataclass、校验 |
| KG1-02 构建器 | `kt/graph/build.py` | 从 courses/bank/lessons 构建 |
| KG1-03 校验 | `kt/graph/validate.py` | DAG、端点、孤立、重复、映射率 |
| KG1-04 版本快照 | `scripts/build_concept_graph.py` | 写 `data/content/graph/kg-*.json` |
| KG1-05 测试 | `tests/graph/test_build.py` | 环、缺端点、重复、确定性 |

**验收**

| 编号 | 用例 | 标准 |
|---|---|---|
| KG1-01 | 构建课程图 | 70 概念、49 先修边、21 根、0 环 |
| KG1-02 | 注入一个环 | 构建失败并列出环 |
| KG1-03 | 同输入构建两次 | 文件 hash 一致 |
| KG1-04 | 题库额外概念 | 标记 `source=bank`，不进入先修图 |
| KG1-05 | 题目映射 | 292 题映射率 ≥95% |

**关卡 G-KG1**：5 项全过；旧 `knowledge_graph.json` 保留；新文件不覆盖旧版。

---

## 3. KG2：学生叠加层与地图 API（2 人日）

| 任务 | 文件 | 说明 |
|---|---|---|
| KG2-01 叠加层 | `kt/graph/overlay.py` | 从 ELM beliefs/facts/queue 组装 |
| KG2-02 布局 | `kt/graph/layout.py` | 拓扑层级 + 模块泳道 |
| KG2-03 API | `kt/web/server.py` | `/api/graph/map`、`/node/{id}`、`/path`、`/next` |
| KG2-04 兼容 | 同上 | 旧 `/api/graph*` 保留 |
| KG2-05 测试 | `tests/graph/test_api.py` | 契约、空数据、无权限 |

**验收**

| 编号 | 用例 | 标准 |
|---|---|---|
| KG2-01 | `map` 返回 | 81 节点/49 边 + overlay；<100ms |
| KG2-02 | 冷启动学生 | overlay 为空但图正常返回 |
| KG2-03 | 未知节点 | 404/空结构，不抛 500 |
| KG2-04 | 旧接口 | 字段兼容，前端无需改 |
| KG2-05 | 版本 | 响应带 `graph_version` |

**关卡 G-KG2**：接口 schema 冻结；性能达标；旧接口不回归。

---

## 4. KG3：接入出题与复习（2.5 人日）

依赖 Q2（ELM 规划器）与 Q3（概念级复习）的骨架；若尚未完成，先接只读查询。

| 任务 | 文件 | 说明 |
|---|---|---|
| KG3-01 先修查询 | `kt/graph/query.py` | `prereq_path`、`unmet_prereqs`、`next_concepts` |
| KG3-02 出题规划 | `kt/questions/planner.py` | 目标排序加图约束 |
| KG3-03 复习排序 | `kt/review/scheduler.py` | 前置优先、层次排序 |
| KG3-04 理由 | 同上 | 每题/每项带 `reason`、`prereq_path` |
| KG3-05 测试 | `tests/graph/test_planning.py` | 违规率、路径、冷启动 |

**验收**

| 编号 | 用例 | 标准 |
|---|---|---|
| KG3-01 | 未掌握前置时推后继 | 不推荐，或标“先补前置” |
| KG3-02 | 复习队列 | 前置未稳时前置排在前面 |
| KG3-03 | 选题理由 | 100% 带 `reason` 与路径 |
| KG3-04 | 无图降级 | 图缺失时退回旧逻辑，不阻断 |
| KG3-05 | 合成回放 | 先修违规率相对无图版本下降 ≥50% |

**关卡 G-KG3**：出题/复习均读图；理由可追溯；降级路径可用。

---

## 5. KG4：前端学习地图（3 人日）

| 任务 | 文件 | 说明 |
|---|---|---|
| KG4-01 页面骨架 | `public/v2.html` | 新增 `#/map` 导航与 `<section id="v-map">` |
| KG4-02 地图渲染 | `public/graph-map.js` | SVG 分层布局、平移缩放 |
| KG4-03 样式 | `public/graph-map.css` | 状态色、图例、详情面板、移动端 |
| KG4-04 交互 | 同上 | 点击/悬停/筛选/搜索/进入练习 |
| KG4-05 状态 | 同上 | loading/空/错误/离线/列表视图 |
| KG4-06 可访问性 | 同上 | 键盘、aria、对比度 |

**验收**

| 编号 | 用例 | 标准 |
|---|---|---|
| KG4-01 | 桌面 1440×900 | 81 节点可读，无重叠遮挡 |
| KG4-02 | 手机 390×844 | 可横向滚动或切列表 |
| KG4-03 | 首屏 | <300ms（本地）；<1s 含网络 |
| KG4-04 | 任务 | 5 人完成“找薄弱→看详情→开始练习”<60s |
| KG4-05 | 异常 | 接口失败显示列表/缓存，不白屏 |
| KG4-06 | 无证据 | 不显示 m 数字，只显示“未学” |

**关卡 G-KG4**：真实浏览器截图 + 用户确认（本环境无浏览器时由用户验收）。

---

## 6. KG5：评测与灰度（2 人日）

| 任务 | 产出 |
|---|---|
| KG5-01 图审计 | `scripts/audit_graph.py`：DAG、覆盖、映射、边抽样 |
| KG5-02 规划对比 | 有图/无图 20 个合成学生脚本，报告违规率/覆盖/负荷 |
| KG5-03 前端指标 | 渲染时间、任务完成、错误率 |
| KG5-04 开关 | `GRAPH_V2=0/1`；旧图保留 |
| KG5-05 文档 | 更新 README/蓝图/计划，记录遗留 |

**验收**：报告可复现；指标达标；开关实测回滚一次。

---

## 7. 数据与回滚

| 时点 | 动作 |
|---|---|
| KG1 前 | 备份 `data/content/knowledge_graph.json` |
| KG1 后 | 新图写 `data/content/graph/kg-<date>.json`；旧文件不删 |
| KG3 前 | 备份 `data/students/*/elm/graph.json`（学生派生图，可重建） |
| 回滚 | `GRAPH_V2=0` 读旧图/旧逻辑；新图文件保留 |
| 学生数据 | 不写入全局图；叠加层只读 ELM |

---

## 8. 测试与证据

| 资产 | 位置 |
|---|---|
| 图构建测试 | `tests/graph/test_build.py` |
| API 契约测试 | `tests/graph/test_api.py` |
| 规划测试 | `tests/graph/test_planning.py` |
| 图审计报告 | `reports/graph/audit.md` |
| 规划对比 | `reports/graph/planning_eval.md` |
| 前端截图 | `reports/graph/ui-*.png`（用户浏览器） |

---

## 9. 风险

| 风险 | 缓解 |
|---|---|
| 课程先修边缺失 | 标记 `unmapped`，不猜；教师补 |
| 图环/重复 | 构建期拒绝，人工修 |
| 前端单文件膨胀 | 独立 JS/CSS，按需加载 |
| 规划过约束 | 先修只排序/建议，不锁内容 |
| 性能 | 81 节点直接 SVG；>300 再优化 |
| 误把图当学习效果 | 只报告规划行为，不声称提分 |

---

## 10. 完成定义（DoD）

1. 图构建可重复、可回滚、有版本；
2. 出题/复习至少一个链路真实读图；
3. 前端地图可打开、可交互、移动端可用；
4. 每个推荐/题目带理由与路径；
5. 旧接口与旧数据不回归；
6. 有审计与对比报告；
7. 文档更新，开关实测。

---

## 11. 建议顺序

1. KG0 冻结口径（半天）；
2. KG1 建图 + 审计（2 天）；
3. KG2 API（2 天）；
4. KG3 接出题/复习（2.5 天）与 KG4 前端（3 天）并行；
5. KG5 评测与灰度（2 天）。

先做 KG1：它不改运行时，只产出新图与报告，风险最低；确认图对了，再接规划。
