<div align="center">

![KT-Agent：让每一步学习，都有迹可循](docs/images/readme-banner.svg)

**面向初中物理自主学习的 AI 辅导与班级教学平台**

知识追踪 · 引导式辅导 · 学习记忆 · 交互实验 · 教师课堂

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](requirements.txt)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](kt/web/server.py)
[![MySQL](https://img.shields.io/badge/Storage-MySQL-4479A1?logo=mysql&logoColor=white)](docs/MYSQL_QDRANT.md)
[![Qdrant](https://img.shields.io/badge/Vector-Qdrant-BB284A)](kt/knowledge/vector_store.py)
[![Local Physics Lab](https://img.shields.io/badge/本地物理实验-71_个-315648)](docs/physics-lab-experiments.md)

[功能概览](#功能概览) · [实验预览](#实验预览) · [系统架构](#系统架构) · [快速开始](#快速开始) · [项目文档](#项目文档)

</div>

## 从一次答疑，到一段持续的学习过程

KT-Agent 把课程学习、实验探究、练习反馈和后续复习连接起来。学生可以在自己的学习空间里阅读课件、探索物理规律、向 AI 提问；教师则在班级工作台中布置任务、管理共享资料、跟进学生的学习动态。

系统结合 **DySemKT 知识追踪**、**ELM 学习记忆**和 **Harness 执行内核**，为辅导与内容生成提供学生状态、检索证据和可恢复的任务流程。

```mermaid
flowchart LR
    A[知识诊断] --> B[课程学习]
    B --> C[实验探究]
    C --> D[练习与反馈]
    D --> E[错题与复习]
    E --> A
    D -. 学习证据 .-> M[学习记忆]
    M -. 个性化上下文 .-> B
```

## 功能概览

| 面向学生 | 面向教师 |
| :--- | :--- |
| **学习空间**：课程、课件、学习进度与报告 | **班级工作台**：创建班级、管理成员、查看动态 |
| **AI 辅导**：流式问答、分步提示、拍照解题 | **任务发布**：布置学习任务，跟踪完成情况 |
| **物理实验台**：调节参数、拖动器材、观察读数和曲线 | **座位布局**：设置行列，将学生拖放到座位 |
| **练习与复习**：作答反馈、错题整理、复习计划 | **共享知识库**：上传教材与资料，为班级问答提供检索依据 |
| **知识地图与记忆**：查看概念关联及已记录的学习状态 | **内容管理**：管理课程、题目与可用模型 |

### 支撑学习过程的四个模块

| 模块 | 解决的问题 | 实现入口 |
| :--- | :--- | :--- |
| **知识追踪 · KT** | 基于已记录的交互估计答对概率，为诊断和选题提供信号 | [`kt/model/`](kt/model/) |
| **学习记忆 · ELM** | 保存学习证据、概念状态、事实和会话摘要，支持检索、重建与审计 | [`kt/elm/`](kt/elm/) |
| **知识库与图谱** | 检索相关材料，组织概念关系，将班级共享资料带入问答 | [`kt/knowledge/`](kt/knowledge/) · [`kt/graph/`](kt/graph/) |
| **任务执行 · Harness** | 约束工具调用，记录事件与产物，通过检查点管理长任务 | [`kt/harness/`](kt/harness/) |

> 知识掌握度与答对概率是模型估计，用于辅助学习安排，不能替代教师判断，也不等同于考试成绩。

## 实验预览

**先预测，再动手，最后用观察解释现象。** 实验台提供 71 个中文浏览器实验，运行时使用本地资源，无需安装 Java、Flash 或浏览器插件。

下图为当前本地实验页面的实际截图。

### 光的折射

改变入射角与介质参数，观察光路、角度读数和变化曲线。

![光的折射：交互画布、参数设置、物理读数与关系曲线](docs/images/lab-optics.png)

### 电路搭建

通过实验控件与交互场景探索电路，观察参数变化对电学读数的影响。

![电路搭建：本地交互实验界面](docs/images/lab-circuit.png)

| 力学 | 光学 | 波与声 | 热学 | 电与磁 | 近代物理 |
| :---: | :---: | :---: | :---: | :---: | :---: |
| 23 | 5 | 4 | 6 | 20 | 13 |

实验共用运行器提供开始／暂停、重置、速度调节、状态保存与恢复、CSV 导出等功能。尺子、量角器、秒表和拖拽操作按实验需要启用。

→ [查看全部实验及验收说明](docs/physics-lab-experiments.md) · [实验开发指南](public/physics-lab/README.md) · [来源与署名](public/physics-lab/NOTICE.md)

## 系统架构

```mermaid
flowchart TB
    subgraph UI[交互入口]
        S[学生学习空间]
        T[教师班级工作台]
        L[本地物理实验台]
    end

    subgraph APP[FastAPI 应用服务]
        API[认证与权限 · Web API]
        LEARN[课程 · 辅导 · 练习 · 班级]
        H[Harness 内核：工具、预算、检查点与产物]
        MEMORY[ELM 学习记忆]
        KT[DySemKT 知识追踪]
        KB[知识库与概念图谱]
    end

    subgraph DATA[模型与存储]
        DB[(MySQL：账号与业务状态)]
        VDB[(Qdrant：知识库向量)]
        FILES[本地文件：教材、图片与模型资产]
        MODEL[模型服务：对话与嵌入]
    end

    S --> API
    T --> API
    L --> API
    API --> LEARN
    LEARN --> H
    LEARN --> MEMORY
    LEARN --> KT
    LEARN --> KB
    H --> MODEL
    MEMORY --> DB
    LEARN --> DB
    KB --> VDB
    KB --> FILES
    KB --> MODEL
```

**课件生成**先规划再逐页生成，并保存过程检查点与产物。Harness 为已接入的工作流提供工具注册、调用预算、任务事件及暂停、恢复、取消能力；辅导、出题与知识追踪仍各有独立业务服务，详细边界见 [Harness 说明](HARNESS.md)。

**状态存储**支持本地文件模式与 MySQL 模式。启用 MySQL 后，账号、班级、学习记录、记忆和运行任务通过业务文档键保存；Qdrant 负责知识库分块向量检索，原始教材、图片和模型权重保存在文件系统中。

## 快速开始

### 1. 安装依赖

需要 **Python 3.11+**；以下为 Windows PowerShell 示例。

```powershell
git clone https://github.com/wangluoran/KT_Agent.git
cd KT_Agent

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

PyTorch 请根据本机 CPU／CUDA 环境选择合适版本。前端静态产物已包含在 `public/` 中，直接运行后端即可访问；修改 React 源码时才需要 Node.js 与前端构建。

### 2. 配置模型与存储

| 配置 | 用途 | 说明 |
| :--- | :--- | :--- |
| 对话模型 | AI 辅导、课件与题目生成 | 在应用模型设置中配置服务地址、模型名与密钥 |
| 嵌入模型 | 知识库向量化与语义检索 | 与对话模型独立配置 |
| MySQL | 账号、班级与学习状态持久化 | 使用本机 `config/storage.local.json` 配置 |
| Qdrant | 知识库向量存储与检索 | 按存储配置连接本地服务 |

不提供本机存储配置时默认使用文件模式。当前本地部署采用 MySQL + Qdrant；服务二进制、连接密码和数据库内容不随仓库分发，配置与迁移步骤见 [存储文档](docs/MYSQL_QDRANT.md)。AI 生成功能需要可用的模型服务。

### 3. 启动并进入学习空间

```powershell
python run.py 8000
```

访问 **<http://127.0.0.1:8000/>**，使用手机号、姓名和密码注册，并选择学生或教师身份。

| 入口 | 使用方式 |
| :--- | :--- |
| 学生学习空间 | 登录后学习课程、练习和复习，通过界面入口加入班级 |
| 教师课堂 | 教师登录后进入课堂工作台，创建班级、安排座位和发布任务 |
| 物理实验台 | 从学习空间或课堂中的「物理实验台」入口打开 |

<details>
<summary><b>开发与验证命令</b></summary>

```powershell
# 后端测试
python -m pytest tests -q -p no:cacheprovider

# 修改 React 前端后，更新 public/react 静态产物
cd web
npm ci
npm run build
cd ..

# 物理实验模型验收
node scripts/verify_physics_lab.mjs

# 已配置 MySQL 与 Qdrant 时，验证存储连接与读写
python scripts/check_storage.py
```

本次项目整理验证：**174 项 Python 测试通过，React 前端构建通过**。实验注册表记录 71 个实验；数值与浏览器验收报告见 [`reports/`](reports/)。这些检查不等同于真实教学效果评估。

</details>

## 项目结构

```text
KT-Agent/
├── run.py                     # 应用启动入口
├── kt/                        # Python 后端
│   ├── core/                  # 认证、模型配置与基础服务
│   ├── harness/               # 工具、预算、检查点与任务执行
│   ├── workflows/             # 教育领域工作流
│   ├── elm/                   # 学习证据、状态、检索与审计
│   ├── model/                 # DySemKT 推理与分析
│   ├── knowledge/             # 知识库、题库与向量检索
│   ├── graph/                 # 概念图谱
│   └── web/                   # FastAPI 路由
├── public/                    # 学生端、教师端与前端静态资源
│   └── physics-lab/           # 71 个本地浏览器实验
├── web/                       # React / TypeScript 前端源码
├── src/dysemkt/               # 模型训练代码
├── data/                      # 模型输入资产及本地运行状态
├── model/                     # 模型权重与元数据
├── scripts/                   # 构建、迁移、评估与维护工具
├── tests/                     # 自动化测试
├── docs/                      # 部署说明与项目图片
└── reports/                   # 评估及实验验收报告
```

<details>
<summary><b>运行资产与本地数据边界</b></summary>

KT 推理依赖 `model/best.pt` 与 `data/` 中的题目侧资产：`question_context.json`、`mappings.json`、`question_text.jsonl`、`question_features.npy`、`global_stats.npy`、`dataset_meta.json`。这些文件随代码保留，便于加载模型。

以下内容留在本地，由 [`.gitignore`](.gitignore) 排除：

- `.env`、本机存储配置与数据库凭据。
- 用户、班级、会话、学生记忆、生成课件和运行状态。
- MySQL／Qdrant 数据目录、备份、日志、缓存和本地服务安装文件。
- PhET 大型源码交接包，以及整个 `paper/` 论文与软著材料目录。

学生私有课程与学习状态按账号权限控制；班级共享资料检索需要检查成员身份与发布状态。启用 MySQL 后，数据库故障会报错，不自动切回旧 JSON 快照。

</details>

## 项目文档

| 想了解什么 | 从这里开始 |
| :--- | :--- |
| 产品目标与学习闭环 | [学习系统蓝图](LEARNING_BLUEPRINT.md) |
| Harness 的能力和边界 | [执行内核说明](HARNESS.md) |
| 引导式辅导与出题质量 | [辅导设计](GUIDED_TUTORING.md) · [题目质量](QUESTION_QUALITY.md) |
| 学习记忆的结构与可靠性 | [ELM 蓝图](ELM_BLUEPRINT.md) · [记忆可靠性](MEMORY_RELIABILITY.md) |
| 知识图谱设计 | [知识图谱蓝图](KNOWLEDGE_GRAPH_BLUEPRINT.md) |
| MySQL、Qdrant 和数据迁移 | [本地存储说明](docs/MYSQL_QDRANT.md) |
| 物理实验清单与扩展 | [实验文档](docs/physics-lab-experiments.md) · [运行器契约](public/physics-lab/README.md) |

---

物理实验的模型与教学场景参考 **PhET Interactive Simulations · University of Colorado Boulder**。逐实验来源和署名见 [NOTICE](public/physics-lab/NOTICE.md)；第三方依赖保留各自的许可声明。
