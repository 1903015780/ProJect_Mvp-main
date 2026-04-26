"""指标批处理入口（瘦启动器）。"""
from __future__ import annotations

import sys


def _print_startup_error(code: str, message: str, fix: str) -> int:
    print(f"[ERROR] {code}: {message}", file=sys.stderr)
    print(f"        fix: {fix}", file=sys.stderr)
    return 2


def _bootstrap() -> int:
    try:
        from indicator_batch.cli import main
    except ModuleNotFoundError as exc:
        missing = exc.name or "unknown"
        if missing == "yaml":
            return _print_startup_error(
                "IND-DEPENDENCY-MISSING",
                "缺少运行依赖 PyYAML（模块 yaml），指标 CLI 无法启动。",
                "先执行 pip install -r requirements.txt，再重新运行命令。",
            )
        return _print_startup_error(
            "IND-DEPENDENCY-MISSING",
            f"缺少运行依赖模块: {missing}，指标 CLI 无法启动。",
            "先执行 pip install -r requirements.txt；若仍失败，确认当前虚拟环境正确。",
        )
    except Exception as exc:  # pragma: no cover - 兜底防止启动期 traceback
        return _print_startup_error(
            "IND-STARTUP-FAILED",
            f"指标 CLI 启动失败: {exc}",
            "检查当前虚拟环境和依赖安装是否完整；必要时重新执行 pip install -r requirements.txt。",
        )
    return main()


if __name__ == "__main__":
    raise SystemExit(_bootstrap())
