"""KT-Agent 规范启动入口。

用法：
    python run.py [port]
默认端口 8000。启动后访问 http://127.0.0.1:<port>/

以前用 `python server.py [port]` 启动；现在后端迁入 kt/ 包后统一走本入口，
确保以项目根为 sys.path，`kt` 包与 data/ 路径始终正确。
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import uvicorn  # noqa: E402

from kt.paths import LOG_DIR  # noqa: E402
from kt.storage import settings  # noqa: E402
if settings().get('backend')=='mysql':
    from kt.local_services import ensure_services
    ensure_services()
from kt.web import server  # noqa: E402


def _setup_file_logging() -> None:
    """把 uvicorn / 应用日志统一写入 logs/，供所有启动方式复用。

    由日志处理器写入 logs/server.log（按大小轮转，最多 5 份 × 5MB）。
    控制台仍保留原输出；launcher 级 stdout/err 由启动脚本另定向到 logs/。
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        LOG_DIR / "server.log", maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "kt"):
        lg = logging.getLogger(name)
        lg.setLevel(logging.INFO)
        lg.addHandler(handler)


def main() -> None:
    _setup_file_logging()
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    uvicorn.run(server.app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
