# KT-Agent

面向初中物理自主学习的辅导系统，包含知识追踪、教师与学生班级空间、课程和题目管理、AI 辅导、学习记忆、课件生成以及本地物理实验台。后端以 FastAPI 提供服务，前端静态文件位于 `public/`。

## 快速开始

需要 Python 3.11 或更高版本。首次启动：

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run.py 8000
```

然后访问 <http://127.0.0.1:8000/>。应用状态默认保存在本地 `data/`；设置 `config/storage.local.json` 后可以使用本地 MySQL，知识库向量检索可连接 Qdrant。服务配置、用户状态和数据库文件均属于本机数据，不要提交到代码仓库。存储安装、迁移和检查方式见 [docs/MYSQL_QDRANT.md](docs/MYSQL_QDRANT.md)。

AI 功能需要在应用内配置模型，或通过本地环境配置提供模型凭据。不要把 API 密钥写入代码、文档或 Git。

## 目录

```text
kt/                 后端：认证、学习业务、知识库、Harness 与 API
public/             Web 前端和物理实验台
data/               本地运行数据及 KT 模型输入资产
model/              KT 模型权重和模型元数据
src/dysemkt/        DySemKT 模型训练代码
scripts/            数据处理、存储迁移、评估和维护工具
tests/              自动化测试
docs/               部署、存储和运维文档
paper/              本地论文与软著材料（不上传）
reports/            评估、审计和实验报告
```

项目运行所需的 KT 题目资产包括 `data/question_context.json`、`data/mappings.json`、`data/question_text.jsonl`、`data/global_stats.npy`、`data/question_features.npy`、`data/dataset_meta.json` 和 `model/best.pt`。它们是模型数据，不包含本机账号或数据库凭据。

## 物理实验台

`public/physics-lab/` 收录本地适配的 71 个物理实验。目录内的 `registry.json` 是实验清单，`README.md` 和 `NOTICE.md` 记录来源、许可和构建说明。该目录有独立的数值和浏览器验收记录，见 `reports/phet-build/` 与 `reports/phet-browser/`。实验源代码压缩包和大型本地构建依赖保留在本机，不纳入 Git。

## 检查

```powershell
python -m pytest tests -q -p no:cacheprovider
python -m py_compile kt/lesson_gen.py kt/runtime.py kt/web/server.py
git diff --check
```

## 本地数据与安全

`.env`、`config/*local*`、MySQL/Qdrant 数据目录、用户与班级状态、学生记忆、生成课件、备份、日志、缓存及本地服务安装文件均由 `.gitignore` 排除。首次部署请自行创建本机配置；不要将真实学生数据或访问凭据推送到远程仓库。
