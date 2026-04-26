"""测点质量检核入口（瘦启动器）。真正逻辑在 pipeline/point_quality/。"""
from point_quality.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
