# ELM 记忆评测实现

当前实现把记忆评测拆成两类，避免把记忆检索、教学决策和真实学生学习效果混成一个分数。

## 当前教育记忆开发实验入口

新增的正式开发协议在 [education_memory_v1/README](../data/evaluation/education_memory_v1/README.md)。
使用 `scripts/eval_education_memory.py` 调用现有生产 ELM 的 `write/consolidate/bundle`，不以轻量经验检索器替代完整 ELM。
数据包含 10 个开发案例和 20 个按知识点隔离的留出案例，均为人工构造、未经独立审核；参考标签与模型输入分文件保存。
试跑只使用开发集，逐例记录真实输入、输出、证据和错误。数据集生成器默认拒绝覆盖已有案例与标注。
之前下面列出的三题 `elm_education_eval.py` 仅保留为早期流程演示，不作为有效的教育记忆能力基准。

```powershell
python scripts/eval_education_memory.py --split dev --live --workers 3 --out reports/elm/education_memory_v1_dev_qwen
```

运行保留服务端默认 thinking 和输出长度。接口错误、格式错误与任务不一致分开记录；真实学生学习效果及统计显著性尚未验证。

## 公开跨会话记忆基准

`scripts/elm_public_memory_eval.py` 适配 LongMemEval cleaned-S。它会按问题日期过滤之后的会话，比较无记忆、最近会话、BM25 和 ELM 经验记忆四组，并报告支持会话 Recall@K。可选的 `--live-llm` 会用 KT-Agent 当前配置的同一个模型生成答案，再用同一模型作固定格式的语义判定；因此它还会输出模型名和调用数。

ReMe 仓库中的 LongMemEval 下载脚本默认将数据放在 `benchmark/longmemeval/dataset/longmemeval_s_reme_cleaned.json`。本项目将本地数据放在被 Git 忽略的 `data/benchmarks/longmemeval/` 下，避免误提交大文件。ReMe 的 `home_evidence_sessions.jsonl` 是另一项优化实验的证据标注，不能替代 LongMemEval 主数据集。数据准备好后，在 KT-Agent 根目录运行：

```powershell
python scripts\elm_public_memory_eval.py --data data\benchmarks\longmemeval\longmemeval_s_reme_cleaned.json
```

上面的命令只做检索指标，不访问模型。先抽 5 题做答案生成与判定：

```powershell
python scripts\elm_public_memory_eval.py --data data\benchmarks\longmemeval\longmemeval_s_reme_cleaned.json --live-llm --limit 5 --model qwen3.8-27b --base-url http://172.16.41.254:30199/v1
```

实时模式需要 KT-Agent 已配置对话模型；也可以用 `--model` 与 `--base-url` 覆盖本次运行，而不修改持久配置。每个题目每个记忆组各调用一次答题和一次判定，因此 5 题、4 组共 40 次调用。扩大题数前，应先确认模型费用和速率限制。结果写入 `reports/elm/public_memory_eval.json` 和 `.md`。

公开基准中的 `support_recall@K` 是检索证据指标，`gold_answer_exact_in_top5` 是严格字符串检查；只有实时模式中的 `llm_judged_answer_accuracy` 才是端到端问答判定。它仍受单模型裁判偏差影响，论文中应说明裁判模型与模型配置，并保留逐题输出供抽样人工复核。

## 受控教育任务

`scripts/elm_education_eval.py` 建立了三种教育行为检查：错误概念迁移、掌握状态更新、教师修订后的规则更新。记忆只从单独的训练交互构建；测试查询不会作为成功辅导动作写回。对照组是无记忆、原始历史、滚动摘要、ReMe 风格经验检索、ELM，以及两者组合。环境用预先定义的动作标签验收，并分别报告迁移、状态更新、规则更新、总成功率和注入上下文字符数。

离线运行：

```powershell
python scripts\elm_education_eval.py
```

要用项目的当前模型做真实动作选择：

```powershell
python scripts\elm_education_eval.py --live-llm
```

也可以临时指定模型：`python scripts\elm_education_eval.py --live-llm --model qwen3.8-27b --base-url http://172.16.41.254:30199/v1`。实时模式下 6 组、3 题共 18 次模型调用。

该任务集目前只有三个机制探针；离线 `rule_policy_smoke` 只验证数据流和检索，不是模型效果证据。`--live-llm` 是小规模端到端试跑，也不足以支持论文中的显著性结论。正式实验前应扩展到多个独立题目与表述变体，固定训练/测试划分、模型版本、提示词和记忆 token 预算，并对每题做多次运行或报告置信区间。受控任务结果不能替代真实学生研究。

## ELM 经验层接口

`kt/elm/experience.py` 将“情境—行动—结果—适用条件—证据”与学生事实分开保存。可以用 `ELMService.learn_experience(...)` 写入经过客观验收的经验，用 `retrieve_experiences(...)` 检索，并在后续任务结束后调用 `experience_feedback(...)` 更新效用。只有有环境验收的结果才应传入 `success=True/False`；未知结果传 `None`。经验数据存于各学生目录下的 `elm/experiences.json`。

当前经验检索是本地词项检索原型，没有使用向量数据库，也没有自动调用 LLM 做反思；这是为了先固定可重放的评测接口。之后可在同一评测协议下替换为向量检索或模型驱动的轨迹提炼，再通过消融确认是否带来增益。
