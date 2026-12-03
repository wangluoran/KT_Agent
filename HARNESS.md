# KT-Agent Harness

`kt/harness/` 是可脱离教育业务使用的执行内核；`kt/workflows/` 提供领域适配器。现有页面继续使用原课件 API，新任务通过 `/api/harness` 使用。

## 两种执行方式

- `agent.research`：模型选择工具 → 执行 → 读取观察 → 再选择工具或提交答案 → evaluator 检查。工具失败可作为观察反馈给模型；答案检查未通过时重新规划。默认工具为共享题库检索、教学资料检索、计算器。
- `questions.generate`：候选生成 → 结构/去重检查 → 隐去标准答案独立解题 → 质量核对 → 最多修订一次并重审。现有出题接口负责将审核通过的产物写入题池/题库，见 [QUESTION_QUALITY.md](QUESTION_QUALITY.md)。
- `lesson.generate`：缓存 → 大纲 → 每页生成 → 组装 → 规则/LLM 评审 → 定向修复 → 再评审 → 发布。每页独立保存，当前按顺序执行。检查与修复记录保存在同一任务里。

模型只提出动作；执行器验证工具白名单、参数 schema、调用与步骤预算，决定是否执行。默认研究 Agent 无发布权限，不接触任意学生的私有记忆。

## 运行与查看

启动仍为 `python run.py 8000`。在 `/docs` 中可查看 `harness` 分组的请求 schema；请求需提供登录取得的 `X-Token`。

```http
POST /api/harness/runs
X-Token: <登录 token>
Content-Type: application/json

{"workflow":"agent.research","goal":"检索二力平衡的相关题目，整理常见混淆点并引用资料。"}
```

创建课件任务：

```json
{"workflow":"lesson.generate","concept":"二力平衡","module":"力学","level":1,"force":false}
```

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/harness/workflows` | 工作流、工具、输入 schema 与版本 |
| POST | `/api/harness/runs` | 创建并异步执行任务 |
| GET | `/api/harness/runs` | 当前账号的任务 |
| GET | `/api/harness/runs/{id}` | 状态、步骤、观察和最终结果 |
| GET | `/api/harness/runs/{id}/events?after=0` | 按递增 seq 拉取事件 |
| GET | `/api/harness/runs/{id}/artifacts` | 带步骤来源和版本的 JSON 产物 |
| POST | `/api/harness/runs/{id}/pause` | 在执行边界暂停 |
| POST | `/api/harness/runs/{id}/resume` | 从检查点继续 |
| POST | `/api/harness/runs/{id}/cancel` | 在执行边界取消 |

学生只能访问自己的执行记录；教师可按 id 查看和控制任务，列表默认仍只返回本人任务。旧 `/api/runtime/lessons` 创建的任务会带 `harness_id`，用于关联新执行记录。

## 新增工具和工作流

下面的例子只依赖内核，可以在独立临时目录执行，无需模型或物理题库：

```python
from pathlib import Path
from kt.harness import Action, Finish, Harness, Policy, RunStore, Tool

class SummarizeNumbers:
    name, version = "numbers.sum", "1"

    def next(self, task):
        if "sum" not in task["results"]:
            return Action("sum", "math.sum", {"values": task["input"]["values"]})
        return Finish(task["results"]["sum"])

h = Harness(RunStore(Path("data/runtime/example-runs")))
h.register_tool(Tool("math.sum", "Sum numbers", lambda ctx, args: {"total": sum(args["values"])}))
h.register_workflow(SummarizeNumbers())
task = h.create("numbers.sum", {"values": [1, 2, 3]}, owner="demo",
                policy=Policy(("math.sum",)))
assert h.run(task["id"])["result"] == {"total": 6}
```

工具可传入 Pydantic `input_model`，用于验证参数并向模型暴露 JSON schema。`register_agent` 接受可替换的模型客户端工厂、工具目录和 evaluator；业务无需依赖特定模型供应商。

工作流的 `next` 应由输入和已提交观察决定下一动作；耗时 I/O 放到工具中。步骤 key 在同一任务内唯一。修改执行语义时提高 workflow/tool 的 `version`，旧任务恢复时会校验版本。

## 持久化、恢复和副作用

每个任务写到 `data/runtime/runs/h-*.json`。任务状态、步骤结果、事件与产物通过同一个原子检查点提交，先写临时文件并 flush/fsync，再 replace。读取损坏的 JSON 会报错，不会默默丢弃记录。

服务启动调用 `recover()`，把遗留的 queued/running 标记为 interrupted。由任务所有者显式 resume；已完成的步骤不会再次调用，未完成且允许安全重放的步骤可以继续。暂停期间和服务停机时间计入任务的墙钟截止时间。

发布工具声明 `replay_safe=False`。执行异常，或重启时发现该调用已开始但结果未提交，任务进入 `needs_review`，禁止自动恢复。需要核对课件 revision/历史与工具事件后新建任务；这里不承诺外部副作用的 exactly-once。无异常的课件发布仍可能返回 `result.status=needs_review`，表示课件内容存在待处理错误，与执行结果不确定是不同情形。

## 已实现的执行边界

- 状态：queued / running / paused / interrupted / done / failed / cancelled / budget_exceeded / needs_review。
- 预算：步骤数、工具尝试总数、每步尝试数、墙钟截止时间。模型规划也是被计数的工具调用。领域生成器内部的模型重试仍属于单次工具调用，不提供 token/费用精确预算。
- 并发：同一 Harness 实例防止同一任务重复执行，默认最多同时执行两个任务。
- 暂停、取消、截止时间在工具边界生效；在途调用可以完成并保存观察。Python handler 不会被强杀，网络工具需自行设置 I/O timeout。
- 默认答案 evaluator 只检查引用契约，不证明事实正确性；可以注入业务或模型 evaluator。
- 当前存储面向单进程本地运行。不要以多个 uvicorn worker 或多个独立执行器同时写同一个目录；生产多 worker 需数据库事务、跨进程 lease 和 worker 队列。
- 当前 JSON 产物随检查点保存，适合有预算限制的小任务；大型二进制产物和长期大量事件需要独立 artifact/event 存储。
- 已迁移课件生成和出题质量流程，并增加研究 Agent。辅导、KT、ELM 的既有服务保留原调用方式；注册新适配器时逐项迁移。
- 新任务管理目前通过 API 提供，现有课件页继续显示兼容的执行进度。

## 验证

```bash
python -m pytest tests/harness -q -p no:cacheprovider
python -m pytest tests -q -p no:cacheprovider
```

测试使用临时目录和模拟模型，不访问真实学生数据或模型服务。覆盖动态工具选择、失败观察、答案拒绝后重新规划、工具越权拒绝、预算、版本校验、重试、暂停/取消、重启续跑、非安全副作用、旧课件 API 适配与任务所有者隔离。
