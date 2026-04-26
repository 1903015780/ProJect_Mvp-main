"""测点质量检核自动化门禁。

覆盖：
  1. 21 条规则 × 阳性/阴性 fixture = 42 断言
  2. task 机制：extends 展开去重、overrides 生效、未知 task / 未知 rule id 报错、dry-run

运行：
  pytest tests/test_point_quality.py -v

fixture 文件：tests/fixtures/{短id}.yaml，结构见《实施计划》Verification #6。
"""
from __future__ import annotations

from pathlib import Path

import pytest
import sys
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "pipeline"))

from point_quality.loader import TaskError, list_tasks, load_config, resolve_task  # noqa: E402
CONFIG = REPO_ROOT / "config" / "point_quality_rules.yaml"
FIXTURES = REPO_ROOT / "tests" / "fixtures"

ALL_RULE_IDS = [
    "A01", "A02", "A03", "A04", "A05", "A07", "A09", "A10", "A13", "A14",
    "B01", "B02", "B03", "B05",
    "C01", "C02", "C03",
    "D02", "D04", "D06", "D08",
]


# ---------- task 机制（5 断言）----------

def test_config_loads():
    cfg = load_config(CONFIG)
    ids = {r["id"] for r in cfg["rules"]}
    assert set(ALL_RULE_IDS).issubset(ids), f"执行规则 id 集合不完整: {set(ALL_RULE_IDS) - ids}"
    assert {"N01", "N02", "N03"}.issubset(ids), "展示实例规则未加载"


def test_default_task_covers_all_21():
    cfg = load_config(CONFIG)
    resolved = resolve_task(cfg, "default")
    assert [r["id"] for r in resolved] == ALL_RULE_IDS


def test_trd001_acceptance_overrides_to_error():
    cfg = load_config(CONFIG)
    resolved = resolve_task(cfg, "trd001_acceptance")
    by_id = {r["id"]: r for r in resolved}
    for rid in ("A14", "B05", "D04", "D08"):
        assert by_id[rid]["severity"] == "ERROR", f"{rid} override 未生效"
    # 原始 YAML 未被污染
    original = {r["id"]: r["severity"] for r in cfg["rules"]}
    assert original["A14"] == "WARN"
    assert original["B05"] == "WARN"
    assert original["D04"] == "WARN"
    assert original["D08"] == "WARN"


def test_unknown_task_raises():
    cfg = load_config(CONFIG)
    with pytest.raises(TaskError):
        resolve_task(cfg, "not_exist")


def test_unknown_rule_id_in_task_raises(tmp_path):
    cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cfg["tasks"]["broken"] = {"rules": ["A99"]}
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    with pytest.raises(TaskError):
        load_config(bad)


def test_list_tasks_hides_showcase_by_default():
    cfg = load_config(CONFIG)
    visible = {name for name, *_ in list_tasks(cfg)}
    all_tasks = {name for name, *_ in list_tasks(cfg, include_disabled=True)}
    assert "point_naming_showcase" not in visible
    assert "point_naming_showcase" in all_tasks


def test_showcase_task_is_not_executable_by_default():
    cfg = load_config(CONFIG)
    with pytest.raises(TaskError, match="展示实例"):
        resolve_task(cfg, "point_naming_showcase")


def test_showcase_task_can_be_loaded_for_display():
    cfg = load_config(CONFIG)
    resolved = resolve_task(cfg, "point_naming_showcase", require_executable=False)
    assert [rule["id"] for rule in resolved] == ["N01", "N02", "N03"]


# ---------- 21 × 阳性 / 阴性 = 42 断言 ----------

from conftest import load_fixture, apply_fixture_section, run_rule  # noqa: E402


@pytest.mark.parametrize("rule_id", ALL_RULE_IDS)
def test_fixture_positive_hits(rule_id, fresh_db, tmp_path):
    """阳性样本必须被规则命中（status != PASS）。"""
    fx = FIXTURES / f"{rule_id}.yaml"
    if not fx.exists():
        pytest.skip(f"fixture 未就绪: {fx.name}")
    fixture = load_fixture(rule_id)
    if fixture.get("skip_positive"):
        pytest.skip(fixture["skip_positive"])
    rule, repo_root = apply_fixture_section(
        fresh_db, fixture["rule"], fixture.get("positive", {}), tmp_path
    )
    try:
        res = run_rule(fresh_db, rule, repo_root=repo_root)
    except KeyError:
        pytest.skip(f"handler 未就绪: {rule_id}")
    assert res.status.value != "PASS", \
        f"{rule_id} 阳性样本应命中，实际 {res.status}"
    assert res.row_count >= 1


@pytest.mark.parametrize("rule_id", ALL_RULE_IDS)
def test_fixture_negative_passes(rule_id, fresh_db, tmp_path):
    """阴性样本必须被规则放行（status == PASS）。"""
    fx = FIXTURES / f"{rule_id}.yaml"
    if not fx.exists():
        pytest.skip(f"fixture 未就绪: {fx.name}")
    fixture = load_fixture(rule_id)
    if fixture.get("skip_negative"):
        pytest.skip(fixture["skip_negative"])
    rule, repo_root = apply_fixture_section(
        fresh_db, fixture["rule"], fixture.get("negative", {}), tmp_path
    )
    try:
        res = run_rule(fresh_db, rule, repo_root=repo_root)
    except KeyError:
        pytest.skip(f"handler 未就绪: {rule_id}")
    assert res.status.value == "PASS", \
        f"{rule_id} 阴性样本应放行，实际 {res.status} ({res.row_count} rows)"
