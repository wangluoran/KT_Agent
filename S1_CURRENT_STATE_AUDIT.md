# S1 现状审计与迁移设计

版本：v1.1  
审计日期：2026-10-19  
G1 状态：**通过**（两个学生账号均确认为测试数据；测试账号统一使用 `__test_` 前缀）  
前置关卡：G0（用户指示“开始实现”，视为认可计划范围）  
审计方式：只读代码、数据清单、静态路由与启动导入检查。  
明确限制：本环境没有浏览器/截图能力，未做视觉与真实设备验收；未读取、未输出任何密钥或完整登录令牌。

关联文档：[实施计划树](IMPLEMENTATION_PLAN_TREE.md)、[产品与技术蓝图](LEARNING_BLUEPRINT.md)、[OpenMAIC 参考分析](OPENMAIC_REFERENCE.md)。

## 1. 审计结论（先看这里）

当前系统不是“空壳”，但也还不是一个可信的学习产品。它有三类资产：

1. **可复用的底座**：统一路径、账号与会话、确定性课节判题、惰性 KT 预测、内容驱动课堂雏形。
2. **必须收敛的重复实现**：三套学生进度、三套判题/评价、两套复习、两套题目结构。
3. **必须先修的阻断问题**：任意人可注册教师、模型配置接口无鉴权、学生可读到题库答案、AI 可写全局题库并覆盖确定性判分、课堂不产生学习证据。

G1 已于 2026-10-19 关闭：现有账号经核实属于测试数据，`admin` 为内置教师账号；后续测试账号统一使用 `__test_` 前缀。现有测试账号不改名、不删除，S5 迁移时按测试资产处理。当前没有已确认真实学生数据。

**最重要的结论：现有代码可以继续运行，但不应在现有 `public/app.html` 上继续堆功能。** 先按计划完成 S2 内容设计、S3 视觉设计、S4 契约，再从 S5 建独立入口实现。

## 2. 现状入口与运行方式

| 入口 | 当前行为 | 定位 |
|---|---|---|
| `python run.py 8000` | 启动 FastAPI，托管 `public/`；日志写 `logs/server.log` | 唯一规范启动方式 |
| `/` | 依次返回 `app.html` → `prototype.html` → `index.html` | 当前默认学生端 |
| `/index.html` | 旧版单页应用：学习、辅导、画像、预测、推荐、计算器、图谱、教师、班级、知识库、题库 | 回滚与教师工具，不是学生主入口 |
| `/prototype.html` | 早期固定五步流程原型（观察→受力图→比较→独立题→小结） | 参考，已被 `app.html` 取代 |
| 任意未知路径 | 回退返回 `index.html`（HTTP 200） | SPA 回退；对 `/api/*` 也会误回 HTML |

静态检查结果：

- 导入 `kt.web.server` 成功，耗时约 **13.18 秒**；注册 API 路由 **77** 条。
- 题库 **284** 题；图谱 **358** 节点 / **293** 边；知识库 **0** 文档 / **0** 片段。
- KT 模型未在启动时加载（`predictor ready = False`），符合惰性加载预期。
- 启动耗时主要来自 `Agent.build()` 中的图谱重建与题库向量刷新（`kt/agents.py:64-78`）。

## 3. 模块依赖图

```text
run.py
└─ kt.web.server
   ├─ kt.agents.Agent
   │  ├─ kt.model.predictor.KTPredictor ── kt.model.vectors
   │  ├─ kt.model.analytics.Analytics
   │  ├─ kt.core.memory.Memory
   │  ├─ kt.knowledge.bank.QuestionBank
   │  ├─ kt.knowledge.base.KnowledgeBase
   │  ├─ kt.knowledge.graph.KnowledgeGraph
   │  └─ kt.core.config.ConfigStore / LLMClient
   ├─ kt.core.auth.Auth
   ├─ kt.curriculum.CurriculumService   ← lessons.json / 课节进度 / 确定性判题
   ├─ kt.learning.LearningService       ← objectives.json / 会话状态机 / 证据 / 复习
   ├─ kt.study.StudyService             ← 题库 / EMA 掌握度 / XP / SM-2
   └─ kt.tutor.TutorService             ← AgentScope / SSE / LLM 判题 / 自动写题库

kt.paths
└─ 唯一路径来源：PROJECT_ROOT / DATA / CONTENT_DIR / STUDENTS_DIR / student_dir()
```

前端调用关系：

- `app.html`：`/api/auth/*`、`/api/curriculum/*`、`/api/learning/lesson/*`、`/api/learning/home`、`/api/learning/reviews`、`/api/tutor/help`。
- `prototype.html`：`/api/learning/objective/*`、`/api/learning/sessions/*`。
- `index.html`：约 40 个接口，覆盖预测、画像、推荐、图谱、知识库、题库、教师报告与辅导。

**关键问题：`app.html` 走的是 `curriculum`（课节进度），`prototype.html` 走的是 `learning`（证据会话），`index.html` 走的是 `study`（掌握度）。三套入口对应三套状态，互不承认。**

## 4. 数据清单与归属

### 4.1 全局内容（教师可写、学生只读）

| 路径 | 内容 | 写入者 | 读取者 | 目标 |
|---|---|---|---|---|
| `data/content/lessons.json` | 1 节课、6 页、3 道题 | 人工/未来教师端 | `curriculum.py` | S5 导入 SQLite，版本化发布 |
| `data/content/objectives.json` | 1 个学习目标、提示阶梯、受力图答案、独立题 | 人工/未来教师端 | `learning.py` | S4 定义目标与证据规则后并入内容库 |
| `data/content/courses.json` | 70 个初中物理知识点 DAG | 脚本/人工 | `study.py` | 作为章节导航与先修建议，不作为上锁条件 |
| `data/content/bank/questions.json` | 284 题，`llm-gen` / `tutor-quiz` | 脚本、教师接口、**Tutor 运行时** | `study`、`bank`、`graph` | 离线导入；运行时禁止 AI 直接写 |
| `data/content/bank/questions.legacy.json` | 14 题旧题 | 归档 | 无 | 仅备份 |
| `data/content/bank/vectors.npy` + `vectors_meta.json` | 题目向量 | 向量化任务 | `predictor` | 可选影子评估资产 |
| `data/content/knowledge_graph.json` | 74 概念 + 284 题节点 | 启动时重建 | 图谱接口、推荐 | 降级为后台/教师工具 |
| `data/content/kb/index.json` + `vectors.json` | 空知识库 | 上传接口 | `tutor` 工具 | 暂缓，不进入首个课节主链路 |

### 4.2 模型与数据集资产（全局只读）

| 路径 | 用途 | 运行时是否必需 |
|---|---|---|
| `model/best.pt`、`config.json`、`metrics.json` | DySemKT 权重 | 否；仅影子预测 |
| `data/question_context.json`、`mappings.json`、`question_text.jsonl` | 内置题语义与 ID 映射 | 预测器构造时读取 |
| `data/question_features.npy`、`global_stats.npy`、`dataset_meta.json` | 预计算特征/统计 | 预测时读取 |
| `data/emb_cache.json` | 嵌入缓存 | 可选 |
| `data/events.npz` | 训练交互日志 | **否**；已从运行时剥离，且被 `.gitignore` 忽略 |
| `data/metadata.json` | 数据集元信息 | 仅参考 |

### 4.3 账号、会话与班级（全局，但含个人信息）

| 路径 | 内容 | 风险 |
|---|---|---|
| `data/users.json` | 3 个账号：`admin`（内置教师）及测试账号；PBKDF2 哈希+盐 | 已按用户确认分类；现有测试账号不改名、不删除 |
| `data/classes.json` | 空 | 低 |
| `data/sessions.json` | 15 个令牌，指向 9 个用户名；其中 `__cq`、`__cq2`、`__lp`、`__probe2`、`__seq`、`s_prof`、`stu1`、`t_prof` 已无对应账号 | 无过期的陈旧令牌；未纳入 `.gitignore` |
| `data/model_config.json` | 模型/端点配置，无密钥 | 端点可被无鉴权接口修改 |

### 4.4 学生私有状态

| 路径模式 | 内容 | 生产者 |
|---|---|---|
| `data/students/<sid>/mastery.json` | 概念 EMA 掌握度 | `study.answer` |
| `data/students/<sid>/review.json` | 按题 SM-2 复习 | `study.answer` |
| `data/students/<sid>/gamify.json` | XP / 连击 / 每日目标 | `study._reward` |
| `data/students/<sid>/interactions.jsonl` | KT 作答交互 | `study.answer`、`agent.record_interaction` |
| `data/students/<sid>/learning/evidence.json` | 目标级证据结论 | `learning.complete_session` |
| `data/students/<sid>/learning/sessions/<id>.json` | 五步会话状态 | `learning.*` |
| `data/students/<sid>/lessons/<lesson>.json` | 课节页码 + 作答 | `curriculum.*` |
| `data/students/<sid>/tutor_sessions/<sid>.json` | 辅导对话转写 | `tutor.*` |
| `data/students/<sid>/profile.json` | 旧画像 | `memory`（历史遗留） |

现有测试数据目录（用户已确认）包含不同类型的学习与辅导状态。**本轮未读取内容正文、未修改、未删除。**

### 4.5 旧路径（工作区已删除，git 中仍存在）

部分旧数据资产已从工作区删除但尚未提交；它们仍可从原 Git 历史恢复，是回滚资产，不得当作“已清理”。

## 5. 重复逻辑盘点

| 能力 | 实现 A | 实现 B | 实现 C | 结论 |
|---|---|---|---|---|
| 课节/学习进度 | `curriculum.py` 页码+答案 | `learning.py` 五步会话 | `study.py` 概念掌握度 | 统一为“导航状态 / 活动状态 / 证据”三类，分开存储 |
| 判题 | `curriculum.judge` 确定性 | `study._judge` 确定性（另一套选项格式） | `tutor.judge_and_record` LLM 判分 | 只保留一个确定性判题服务 |
| 复习 | `study` 按题 SM-2 | `learning` 按目标固定 2 天 | — | 统一为目标级 + 题目级可配置规则 |
| 掌握度 | `study` EMA 百分比 | `learning` 证据状态 | `agent.predict_student` 概率 | 学生端只显示证据状态；概率仅后台影子 |
| 题目结构 | 课节 `options: [["A","文本"]]` | 题库 `options: ["文本"]` | Tutor 生成的字符串数组 | S4 定义唯一 Schema + 迁移器 |
| 内容写入 | 教师接口 | 启动时图谱/向量重建 | Tutor 运行时 `bank.add` | 单一写入通道；运行时只读 |

## 6. 缺陷清单

严重度按计划定义：P0 阻断、P1 严重、P2 一般。

| 编号 | 级别 | 问题 | 证据 | 影响 | 计划修复阶段 |
|---|---|---|---|---|---|
| SEC-01 | P0 | 公开注册接口允许自选 `teacher` 角色 | `kt/web/server.py:339-343`、`kt/core/auth.py:114-135` | 任意访问者可获得教师权限，修改全局内容 | S5 |
| SEC-02 | P0 | `POST /api/config` 无鉴权，可改全局端点/密钥；`/api/config/test` 无鉴权可被用作出站请求 | `kt/web/server.py:227-240`、`263-279` | 可劫持模型端点，后续学生数据可能被发送到攻击者端点 | S5 |
| SEC-03 | P1 | 登录令牌无过期、改密不撤销、登出仅删当前令牌 | `kt/core/auth.py:44-65`、`137-148`、`169-184` | 令牌长期有效；泄露后无法整体失效 | S5 |
| SEC-04 | P1 | 学生可读取题库答案：`/api/questions` 返回 `answer`，`/api/bank` 返回完整题目 | `kt/web/server.py:301-317`、`411-414` | 独立自测可被直接查答案，证据失效 | S5 |
| SEC-05 | P2 | `/api/tutor/stats`、`/api/classes` 无需登录 | `kt/web/server.py:691-693`、`369-371` | 暴露模型名、会话计数、班级列表 | S5 |
| SEC-06 | P2 | `/api/auth/me` 接受 URL 查询参数 `token` | `kt/web/server.py:357-360` | 令牌可能进入访问日志 | S5 |
| CONTENT-01 | P0 | 内容标注“教师审核”，但没有审核人、日期、版本记录；284 题全部为 LLM 生成 | `data/content/lessons.json:3`、`objectives.json:3`、题库 `source` 字段 | 不能作为正式发布内容；违反计划的内容审核要求 | S2 |
| CONTENT-02 | P1 | Tutor 把 LLM 生成的题直接写入全局题库 | `kt/tutor.py:257-292` | 未经审核的内容进入所有学生可见题库 | S5/S7 |
| CONTENT-03 | P1 | 桌面受力图只给 `P`，忽略桌子重力与地面对桌子的支持力 | `data/content/objectives.json:46` | 物理表述不完整，正是计划点名的错误 | S2 |
| CONTENT-04 | P2 | 课节称“桌面上有四个力”，实际只定义 3 个 | `data/content/lessons.json:45` | 图文不一致，学生困惑 | S2 |
| FLOW-01 | P1 | 判题返回 `ok:false` 时选项永久禁用，无法重试 | `public/app.html:440`、`453`（仅 `catch` 在 `456` 恢复） | 学生被卡住，只能刷新或换页 | S6 |
| FLOW-02 | P1 | 课堂初始状态直接显示“已保存”，并未保存 | `public/app.html:190` | 假保存状态，违反“已保存必须真实” | S6 |
| FLOW-03 | P1 | 受力图选择只存在内存，刷新/重进即丢失 | `public/app.html:281-282`、`362`、`516-523` | A04 场景不通过 | S6 |
| FLOW-04 | P2 | 课堂场景只有“点箭头看说明”，没有选择研究对象、添加/调整箭头、提交受力图 | `public/app.html:476-523` | 互动实验仍接近点击演示 | S6 |
| EVID-01 | P1 | 新课堂从不调用学习会话/完成接口，`evidence.json` 不会产生；回顾永远为空 | `public/app.html` 无 `/api/learning/sessions`；`kt/learning.py:220` | 首页、课堂、我的学习不共享同一证据链 | S8 |
| EVID-02 | P1 | `complete_session` 非幂等，重复调用会重写证据并顺延复习 | `kt/learning.py:220-256` | A08/A11 不通过 | S8 |
| EVID-03 | P2 | 进度百分比按 `page_index` 计算，不等于完成或掌握 | `public/app.html:336`、`588-590` | 首页/我的学习可能夸大进度 | S8 |
| JUDGE-01 | P1 | Tutor 用 LLM 判分并可覆盖本地规则 | `kt/tutor.py:377-482` | 违反“答案与判分走确定性规则” | S7 |
| STATE-01 | P1 | 三套进度/复习/掌握度并行，互不同步 | `kt/study.py`、`kt/learning.py`、`kt/curriculum.py` | 同一学生不同页面结论不一致 | S4/S8 |
| DATA-01 | P1 | 所有 JSON 写入均为直接覆盖，无临时文件/原子替换 | `kt/curriculum.py:92`、`129`；`kt/learning.py:87`；`kt/core/auth.py:63`；`kt/core/memory.py:70` | 进程中断可能留下损坏文件 | S5 |
| DATA-02 | P2 | `data/sessions.json` 残留 8 个已删除账号的令牌；`data/students/` 与 `sessions.json` 未加入 `.gitignore` | `data/sessions.json`、`.gitignore` | 数据卫生与误提交风险 | S5 |
| API-01 | P2 | 未知 `/api/*` 路径回退返回 `index.html` 200 | `kt/web/server.py:929-934` | 客户端把 HTML 当 JSON，错误被掩盖 | S5 |
| STARTUP-01 | P2 | 启动时同步重建图谱并刷新向量，导入耗时约 13 秒 | `kt/agents.py:64-78` | 启动慢；启动路径包含写操作 | S5 |
| TEST-01 | P1 | 仓库无自动化测试目录/配置 | 无 `tests/`、无 `pytest.ini` | 无法为 G5/G9 提供可复现证据 | S5/S9 |
| AUTH-01 | P2 | 登录失败即自动注册新账号 | `public/app.html:304-313` | 演示方便，但生产语义不清 | S5 |

## 7. 复用矩阵

| 资产 | 决定 | 理由 | 目标阶段 |
|---|---|---|---|
| `kt/paths.py` | **保留** | 单一路径来源；迁移时加 `KT_DATA_DIR` 覆盖即可 | S5 |
| `kt/core/auth.py` | **适配** | 密码哈希可留；需会话过期、撤销、禁止公开注册教师 | S5 |
| `kt/core/config.py` | **适配** | LLM 客户端可留；配置读写必须鉴权，统一为模型网关 | S5 |
| `kt/core/memory.py` | **替换** | JSONL 交互与画像改为事件表；旧文件只迁移 | S5 |
| `kt/knowledge/bank.py` | **适配** | 题库 CRUD 可留；加原子写、版本、教师权限 | S5 |
| `kt/knowledge/base.py` | **暂缓** | 知识库为空，不在首个课节主链路 | S11 |
| `kt/knowledge/graph.py` | **暂缓** | 仅教师/后台；不作为学生入口 | S11 |
| `kt/model/predictor.py` | **保留（影子）** | 惰性加载正确；只做后台评估，不驱动学习决策 | S8/S11 |
| `kt/model/analytics.py`、`vectors.py` | **暂缓** | 依赖旧数据集与嵌入；不进入首个课节 | S11 |
| `kt/study.py` | **废弃/拆分** | EMA 掌握度、XP、按题 SM-2 与证据模型冲突 | S8 |
| `kt/learning.py` | **适配** | 证据规则可复用；固定五步状态机应改为内容驱动 | S4/S6 |
| `kt/curriculum.py` | **适配** | 内容驱动渲染与确定性判题正确；补幂等、尝试记录、版本绑定 | S4/S6 |
| `kt/tutor.py` | **替换** | 去掉 LLM 判分与自动写库；改为对象引用 + 分层帮助 + 确定性回退 | S7 |
| `kt/web/server.py` | **适配/拆分** | 路由可留；拆成 auth/content/learning/tutor/admin 路由并补鉴权 | S5 |
| `public/app.html` | **替换** | 结构可作为交互参考，但不继续堆功能；S5 建新前端工程 | S5 |
| `public/prototype.html` | **参考/归档** | 固定流程原型，保留但不默认 | S3 |
| `public/index.html` | **保留回滚** | 教师工具与旧入口；不直接删除 | S11 |
| `scripts/gen_questions.py` | **保留（离线）** | 批量出题工具；运行时不得自动执行 | S2 |
| `scripts/build_course.py` | **保留（离线）** | 生成课程 DAG | S2 |
| `scripts/precompute_dataset.py` | **保留（离线）** | 预计算训练统计 | — |
| `data/content/*` | **保留为导入源** | S5 入 SQLite；JSON 只作导入导出 | S5 |
| `data/students/*` | **迁移，不清理** | 真实用户数据；先备份再迁移 | S5 |
| `data/events.npz`、`data/question_*`、`model/*` | **保留** | 训练/影子评估资产，不参与课堂主链路 | S11 |

## 8. 迁移与回滚设计（不在本阶段执行）

### 8.1 备份

1. 迁移前对 `data/` 做整目录快照：`backup/pre-s5-<timestamp>/`，记录文件数与 SHA-256 清单。
2. 单独备份 `data/users.json`、`data/sessions.json`、`data/students/`、`data/content/`。
3. `.env` 不进入备份清单输出，不复制到可提交目录。
4. 备份完成前禁止启动迁移脚本。

### 8.2 迁移演练

1. 在数据副本上运行迁移，不碰生产目录。
2. 校验：账号数、学生目录数、课节数、题目数、证据条数、复习任务数一一对应。
3. 用隔离测试账号（建议 `__s5_test_*`）跑完整链路：登录→选课→换页→作答→求助→小结→回顾。
4. 校验跨账号隔离：学生 A 的令牌请求学生 B 的数据必须 403/401。
5. 校验重复提交：同一幂等键只产生一条证据。

### 8.3 独立开发入口

- 新前端/新 API 使用独立端口（例如 8001）和独立数据目录（`KT_DATA_DIR=...`）。
- 旧入口 8000 与 `/index.html` 保持可用，直到 G11 明确切换。
- 不修改 `/` 的默认指向，直到用户确认切换。

### 8.4 回滚

| 场景 | 回滚动作 |
|---|---|
| 新前端不可用 | 把 `/` 指回 `index.html`；旧文件未删除 |
| 数据库迁移失败 | 停止服务，恢复 `backup/pre-s5-*`，保留失败日志 |
| 内容版本错误 | 按发布版本回退；已开始任务仍绑定旧版本 |
| 会话/账号异常 | 恢复 `users.json`/`sessions.json` 快照；不按用户名猜测删除 |

### 8.5 禁止事项

- 不执行“清空题库/删除账号/重置学生目录”式迁移。
- 不把 `data/students/`、`data/sessions.json` 提交到仓库。
- 不把测试账号与真实账号混在同一目录后靠记忆区分。
- 不在未备份时重启或覆盖写入。

## 9. OpenMAIC 复用边界

| 层级 | 决定 | 说明 |
|---|---|---|
| 设计变量、布局、组件一致性 | **借鉴并重写** | 中性背景、主画布、可折叠侧栏、按需帮助区 |
| 场景类型与渲染分发 | **借鉴思想，自定义精简协议** | 讲解/例题/实验/对比/自测；加入学生动作与证据字段 |
| 元素引用提问 | **采用** | 稳定 `lesson_id/scene_id/element_id/version`，服务端解析 |
| 切换保留实验状态 | **采用** | 切页/开帮助/刷新不丢变量与标注 |
| 加载令牌与旧响应丢弃 | **采用** | 请求绑定学生、会话、场景、内容版本 |
| `@openmaic/renderer` / `dsl` | **暂不引入** | 先验证本项目协议；需要兼容时再评估 |
| 整套后端/多智能体/PostgreSQL | **不迁移** | 技术栈与教学链路不匹配 |
| 复制代码 | **需保留 MIT 声明** | 只复制必要片段并注明来源 |

不照搬：AI 同学群聊、自动生成即发布、评分失败给基础分、把编辑工作台当学生端。

## 10. G1 核对

| 通过条件 | 结果 | 说明 |
|---|---|---|
| 每类数据都有来源和目标 | 满足 | 见第 4 节 |
| 用户数据与测试数据可区分 | 满足 | 现有账号经核实属于测试数据；`admin` 为内置教师；当前无已确认真实学生数据 |
| 旧系统可保持运行 | 满足 | 导入成功；`/index.html`、`/prototype.html` 均保留 |
| 没有“清空题库/删除账户再说”的步骤 | 满足 | 第 8 节明确禁止 |

**G1 结论：通过（2026-10-19）。**

确认记录：

1. 现有学生账号：测试数据，保留不删除，S5 迁移时按测试资产处理。
2. `admin`：内置教师账号，继续保留。
3. 测试账号约定：统一使用 `__test_` 前缀；S5 只清理该前缀下明确创建的测试资产。
4. 该确认只解决数据归属，不代表内容审核或技术验收。

## 11. 下一步

G1 已关闭，进入 **S2：教学内容与活动规格**，只做内容与评价设计：

- 固定教材版本、学段与首个单元边界；
- 重写“二力平衡与相互作用力”完整课节，修正 CONTENT-03/04；
- 为每个内容块标注用途（讲解/练习/独立验证/迁移/保持）；
- 编写提示阶梯、错误假设、互动活动规格、独立测题与延迟回顾题；
- 建立内容审核表；没有审核者时只标“待审核”，不得发布。

S2 不写业务代码，不改前端，不动学生数据。
