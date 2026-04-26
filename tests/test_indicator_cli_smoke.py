"""
tests/test_indicator_cli_smoke.py
fresh-env smoke：验证 requirements 安装后，指标 CLI 能在干净虚拟环境里启动并跑通 demo。
默认跳过；显式设置 RUN_FRESH_ENV_SMOKE=1 时执行。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import venv
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_indicator_cli_fresh_env_smoke(tmp_path):
    if os.environ.get("RUN_FRESH_ENV_SMOKE") != "1":
        pytest.skip("设置 RUN_FRESH_ENV_SMOKE=1 后执行 fresh-env smoke。")

    workspace = tmp_path / "fresh_env_repo"
    shutil.copytree(
        REPO_ROOT,
        workspace,
        ignore=shutil.ignore_patterns(
            ".git",
            ".venv",
            ".pytest_cache",
            "__pycache__",
            "*.pyc",
            "local.duckdb",
            "tmp",
        ),
    )
    venv_dir = tmp_path / ".venv"
    venv.EnvBuilder(with_pip=True, clear=True).create(venv_dir)
    python = _venv_python(venv_dir)

    _run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "-r",
            "requirements.txt",
        ],
        cwd=workspace,
    )
    _run([str(python), "pipeline/20_indicator_batch.py", "--help"], cwd=workspace)
    _run([str(python), "pipeline/00_init_mdm.py", "--reset"], cwd=workspace)
    _run([str(python), "pipeline/20_indicator_batch.py", "--task", "demo"], cwd=workspace)

    assert (workspace / "data" / "output" / "indicator_batch_report__demo.md").exists()
    assert (workspace / "data" / "output" / "indicator_acceptance_report__trd001.md").exists()


def _venv_python(venv_dir: Path) -> Path:
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _run(cmd: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("PIP_DISABLE_PIP_VERSION_CHECK", "1")
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        check=True,
    )
