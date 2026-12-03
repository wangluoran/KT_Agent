# MySQL 与 Qdrant 本地存储

当前后端使用 MySQL 8.4.8，知识库向量使用 Qdrant 1.20.3。服务只监听本机。

## 启动

正常启动仍是 `python run.py 8000`，启动入口会检查并启动项目专用数据库进程。也可先运行 `python scripts/storage_services.py`。

MySQL 地址 `127.0.0.1:3306`，数据库 `kt_agent`，应用账号 `kt_app`。
Qdrant 地址 `http://127.0.0.1:6333`。

连接配置及随机密码保存在 `config/storage.local.json`；管理员凭据保存在 `config/storage-admin.local.json`。两者已加入 Git 忽略，不要对外分享。未注册 Windows 系统服务，未改系统 PATH。

## 数据边界

- MySQL `app_documents`：账号、会话、班级、课件、学生进度、答题、记忆事件、辅导记录和运行任务。通过命名空间、owner_id 和原业务文档键保存，使用 InnoDB 事务；这是兼容现有业务的文档型表，并非逐实体规范化关系表。
- MySQL `storage_migrations`：迁移记录，防止再次导入过期 JSON。
- Qdrant：知识库分块向量。每份班级资料使用独立集合别名，检索前仍检查班级权限和发布状态。
- 文件：教材原件、图片、模型权重、训练资产、嵌入请求缓存仍在本地。题库模型特征矩阵也保留为本地数值资产，不是 Qdrant 知识检索集合。
- 所有状态服务仍按单个应用进程运行；虽然 MySQL 能并发，不应直接启动多个应用 worker。部分服务在内存中缓存整份业务文档，多 worker 的合并更新需另行重构。

原 JSON 文件保留作迁移前快照，启用 MySQL 后不会读取它们作为备用。请勿继续手工改 JSON 期待线上生效。MySQL 错误会报错，不自动降级写文件。ELM 数值采用精确 JSON 文本封装，保持事件哈希链。

## 迁移与校验

`reports/storage-migration.json` 记录本次导入数量和备份位置。备份在 `backups/before-mysql-*.zip`。

`python scripts/check_storage.py` 在隔离测试命名空间检查 MySQL、Qdrant 的读写、检索及替换，结束后清理测试数据。

`python scripts/migrate_storage.py` 已执行完成；再次运行会提示已迁移，避免旧文件覆盖新数据。

日志：`logs/mysql-error.log`、`logs/storage-mysql.log`、`logs/storage-qdrant.log`。

回滚必须先停应用、导出迁移后数据库的新数据，再恢复备份并调整 backend。单纯把 backend 改回 file 只会看到旧快照，不会包含迁移后的学习数据。
