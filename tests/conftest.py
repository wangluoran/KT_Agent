"""测试夹具：把临时目录放在工作区内。

DSH Windows 沙箱不允许访问系统临时目录（WinError 5），
因此覆盖 pytest 的 tmp_path，改用 tests/_tmp/<uuid>。
"""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

import pytest

_TMP_ROOT = Path(__file__).resolve().parent / "_tmp"


@pytest.fixture
def tmp_path():
    d = _TMP_ROOT / uuid.uuid4().hex[:12]
    d.mkdir(parents=True, exist_ok=True)
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)
