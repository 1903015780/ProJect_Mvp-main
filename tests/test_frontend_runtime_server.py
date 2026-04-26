from __future__ import annotations

import importlib.util
import json
import threading
import textwrap
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
PIPELINE_DIR = REPO_ROOT / "pipeline"
FRONTEND_DIR = REPO_ROOT / "front-end"


def load_module(module_path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def bootstrap(db_path: Path) -> None:
    init_mod = load_module(PIPELINE_DIR / "00_init_mdm.py", "init_mdm_for_frontend_runtime")
    init_mod.DB_PATH = db_path
    init_mod.run(reset=True)


@contextmanager
def running_runtime_server(runtime_mod, *, directory: Path, api_only: bool = False):
    server = runtime_mod.ThreadingHTTPServer(
        ("127.0.0.1", 0),
        runtime_mod.make_handler(directory=directory, api_only=api_only),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def fetch_json(base_url: str, path: str) -> dict:
    with urllib.request.urlopen(f"{base_url}{path}") as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_json_post(base_url: str, path: str) -> dict:
    request = urllib.request.Request(f"{base_url}{path}", data=b"", method="POST")
    with urllib.request.urlopen(request) as response:
        return json.loads(response.read().decode("utf-8"))


def configure_runtime_modules(runtime_mod, db_path: Path, *, output_dir: Path | None = None) -> None:
    runtime_mod.master_data_api.DB_PATH = db_path
    runtime_mod.points_api.DB_PATH = db_path
    runtime_mod.quality_api.DB_PATH = db_path
    runtime_mod.indicator_api.DB_PATH = db_path
    runtime_mod.asset_map_api.DB_PATH = db_path
    if output_dir is not None:
        runtime_mod.quality_api.OUTPUT_DIR = output_dir
        runtime_mod.indicator_api.OUTPUT_DIR = output_dir


def test_runtime_server_serves_master_data_api_and_spa(tmp_path):
    db_path = tmp_path / "runtime_server.duckdb"
    bootstrap(db_path)

    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<!doctype html><title>master-data-runtime</title><div id='root'></div>", encoding="utf-8")

    runtime_mod = load_module(FRONTEND_DIR / "runtime_server.py", "master_data_runtime_server")
    configure_runtime_modules(runtime_mod, db_path)

    with running_runtime_server(runtime_mod, directory=dist_dir) as server:
        base_url = f"http://127.0.0.1:{server.server_address[1]}"

        health = fetch_json(base_url, "/healthz")
        overview = fetch_json(base_url, "/api/master-data/overview")
        entity = fetch_json(base_url, "/api/master-data/entity?key=station")
        points_overview = fetch_json(base_url, "/api/points/overview")
        indicators_overview = fetch_json(base_url, "/api/indicators/overview")
        asset_map = fetch_json(base_url, "/api/asset-map/overview")
        equipment_entity = fetch_json(base_url, "/api/master-data/entity?key=equipment%3A%3A5-%E9%A6%88%E7%BA%BF%E5%8F%8A%E9%9B%86%E7%94%B5%E7%BA%BF%E8%B7%AF")

        with urllib.request.urlopen(f"{base_url}/master-data/station") as response:
            html = response.read().decode("utf-8")

    assert health["status"] == "ok"
    assert overview["pageStats"]["entityTables"] == 18
    assert overview["pageStats"]["equipmentRows"] == 527
    assert any(item["key"] == "station" for item in overview["entities"])
    assert entity["entity"]["key"] == "station"
    assert len(entity["fields"]) > 0
    assert len(entity["previewRows"]) == 3
    assert entity["detailPreview"]["source"] == "duckdb"
    assert len(entity["detailPreview"]["rows"]) == 3
    assert points_overview["pageStats"]["pointCount"] == 3
    assert indicators_overview["pageStats"]["indicatorCount"] >= 1
    assert asset_map["pageStats"]["stations"] == 3
    assert asset_map["dataFlow"][0]["key"] == "master"
    assert equipment_entity["entity"]["recordCount"] == 0
    assert equipment_entity["detailPreview"]["source"] == "source_sheet"
    assert equipment_entity["detailPreview"]["totalRows"] == 39
    assert len(equipment_entity["detailPreview"]["rows"]) == 20
    assert equipment_entity["detailPreview"]["columns"][0]["fieldName"] == "设备名称"
    assert "master-data-runtime" in html


def test_runtime_server_api_only_returns_404_for_spa_routes(tmp_path):
    db_path = tmp_path / "runtime_server_api_only.duckdb"
    bootstrap(db_path)

    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("unused", encoding="utf-8")

    runtime_mod = load_module(FRONTEND_DIR / "runtime_server.py", "master_data_runtime_server_api_only")
    configure_runtime_modules(runtime_mod, db_path)

    with running_runtime_server(runtime_mod, directory=dist_dir, api_only=True) as server:
        base_url = f"http://127.0.0.1:{server.server_address[1]}"
        overview = fetch_json(base_url, "/api/master-data/overview")
        try:
            urllib.request.urlopen(f"{base_url}/")
        except urllib.error.HTTPError as exc:
            status_code = exc.code
        else:
            status_code = 200

    assert overview["pageStats"]["entityTables"] == 18
    assert status_code == 404


def test_runtime_server_serves_quality_api(tmp_path):
    db_path = tmp_path / "runtime_server_quality.duckdb"
    bootstrap(db_path)

    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<!doctype html><title>quality-runtime</title><div id='root'></div>", encoding="utf-8")

    output_dir = tmp_path / "output"
    output_dir.mkdir()
    (output_dir / "point_quality_report__master_data_health.md").write_text(
        textwrap.dedent(
            """\
            # Point Quality Report
            Generated: 2026-04-21T10:00:00Z
            Task: master_data_health
            Batch: LEGACY-QUALITY-001

            ## Summary
            | Layer | Rules | ERROR | WARN | PASS |
            |-------|-------|-------|------|------|
            | A | 1 | 1 | 0 | 0 |

            ## Details
            ### [A01] 标准测点目录存在性 — ERROR (1 rows)
            _存在 1 条标准测点缺失映射。_
            | point_id | station_code |
            |---|---|
            | PT-SPICJSCZ003-001 | SPICJSCZ003 |
            """
        ),
        encoding="utf-8",
    )

    runtime_mod = load_module(FRONTEND_DIR / "runtime_server.py", "quality_runtime_server")
    configure_runtime_modules(runtime_mod, db_path, output_dir=output_dir)

    with running_runtime_server(runtime_mod, directory=dist_dir) as server:
        base_url = f"http://127.0.0.1:{server.server_address[1]}"
        overview = fetch_json(base_url, "/api/quality/overview")
        task_detail = fetch_json(base_url, "/api/quality/task-detail?taskName=master_data_health")
        showcase_detail = fetch_json(base_url, "/api/quality/task-detail?taskName=point_naming_showcase")

    assert overview["pageStats"]["taskTypes"] == 2
    assert overview["pageStats"]["showcaseTaskCount"] == 1
    assert any(task["name"] == "point_naming_showcase" for task in overview["tasks"])
    assert task_detail["task"]["name"] == "master_data_health"
    assert task_detail["reportExample"]["source"] == "legacy_snapshot"
    assert task_detail["reportExample"]["status"] == "ERROR"
    assert task_detail["reportExample"]["rules"][0]["ruleId"] == "A01"
    assert showcase_detail["task"]["enabledForExecution"] is False
    assert showcase_detail["reportExample"]["source"] == "showcase_template"
    assert showcase_detail["reportExample"]["status"] == "SHOWCASE"


def test_runtime_server_serves_quality_api_from_persisted_batches(tmp_path):
    db_path = tmp_path / "runtime_server_quality_persisted.duckdb"
    bootstrap(db_path)

    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<!doctype html><title>quality-runtime-persisted</title><div id='root'></div>", encoding="utf-8")

    output_dir = tmp_path / "output"
    output_dir.mkdir()
    batch_id = "RUN-20260422-090000-PQC"
    report_path = output_dir / f"point_quality_report__default__{batch_id}.md"
    report_path.write_text(
        textwrap.dedent(
            """\
            # Point Quality Report
            Generated: 2026-04-22T09:00:00Z
            Task: default
            Batch: RUN-20260422-090000-PQC
            """
        ),
        encoding="utf-8",
    )

    summary = {
        "task": {
            "name": "default",
            "displayName": "全量扫描",
            "description": "用于整体回看主数据、证据链、桥接和时序风险。",
            "taskType": "DATA_GOVERNANCE",
            "taskTypeLabel": "常规数据治理",
            "decisionSummary": "真实现行一次后展示结构化结论",
            "enabledForExecution": True,
            "reportMode": "batch_or_legacy",
        },
        "counts": {
            "ruleCount": 21,
            "errorRuleCount": 1,
            "warnRuleCount": 2,
            "passRuleCount": 18,
            "hitRowCount": 7,
        },
        "status": "ERROR",
        "managementSummary": {
            "status": "ERROR",
            "headline": "发现 1 条 ERROR，另有 2 条 WARN。",
            "recommendation": "建议先修复 ERROR 项，再继续验收或接入动作。",
            "reportPath": str(report_path),
        },
        "layerSummary": [
            {"layer": "A", "ruleCount": 10, "errorRuleCount": 1, "warnRuleCount": 0, "passRuleCount": 9},
            {"layer": "B", "ruleCount": 4, "errorRuleCount": 0, "warnRuleCount": 1, "passRuleCount": 3},
        ],
        "rules": [
            {
                "ruleId": "A01",
                "ruleName": "标准测点目录存在性",
                "layer": "A",
                "severity": "ERROR",
                "status": "ERROR",
                "rowCount": 1,
                "message": "存在 1 条标准测点缺失映射。",
                "sampleRows": [{"column": "CUR_022", "rate": float("inf")}],
            }
        ],
    }

    conn = duckdb.connect(str(db_path))
    conn.execute(
        """
        INSERT INTO log_batch (
            batch_id, run_id, batch_type, started_at, finished_at, status,
            total_points, ok_count, err_count, note
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            batch_id,
            batch_id,
            "QUALITY_CHECK",
            "2026-04-22 09:00:00",
            "2026-04-22 09:01:00",
            "SUCCESS",
            21,
            18,
            3,
            "task=default; task_type=DATA_GOVERNANCE",
        ],
    )
    conn.execute(
        """
        INSERT INTO log_quality_batch_result (
            batch_id, task_name, task_type, status, rule_count, error_rule_count,
            warn_rule_count, pass_rule_count, hit_row_count, summary_json, report_path
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            batch_id,
            "default",
            "DATA_GOVERNANCE",
            "ERROR",
            21,
            1,
            2,
            18,
            7,
            json.dumps(summary, ensure_ascii=False),
            str(report_path),
        ],
    )
    conn.close()

    runtime_mod = load_module(FRONTEND_DIR / "runtime_server.py", "quality_runtime_server_persisted")
    configure_runtime_modules(runtime_mod, db_path, output_dir=output_dir)

    with running_runtime_server(runtime_mod, directory=dist_dir) as server:
        base_url = f"http://127.0.0.1:{server.server_address[1]}"
        overview = fetch_json(base_url, "/api/quality/overview")
        task_detail = fetch_json(base_url, "/api/quality/task-detail?taskName=default")
        batch_detail = fetch_json(base_url, f"/api/quality/batch-detail?batchId={batch_id}")

    assert overview["pageStats"]["recentRiskBatchCount"] == 1
    assert overview["recentBatches"][0]["batchId"] == batch_id
    assert any(
        sample["taskName"] == "default" and sample["source"] == "persisted"
        for sample in overview["sampleReports"]
    )
    assert task_detail["task"]["name"] == "default"
    assert task_detail["task"]["latestRunStatus"] == "SUCCESS"
    assert task_detail["task"]["latestQualityStatus"] == "ERROR"
    assert task_detail["managementSummary"]["headline"] == "发现 1 条 ERROR，另有 2 条 WARN。"
    assert task_detail["reportExample"]["source"] == "persisted"
    assert task_detail["reportExample"]["reportPath"] == str(report_path)
    assert task_detail["recentBatches"][0]["batchId"] == batch_id
    assert batch_detail["batch"]["batchId"] == batch_id
    assert batch_detail["managementSummary"]["status"] == "ERROR"
    assert batch_detail["engineerDetails"]["layerSummary"][0]["layer"] == "A"
    assert batch_detail["engineerDetails"]["rules"][0]["ruleId"] == "A01"
    assert batch_detail["engineerDetails"]["rules"][0]["sampleRows"][0]["rate"] == "Infinity"
    assert "Point Quality Report" in batch_detail["rawReportMarkdown"]


def test_runtime_server_serves_asset_map_overview_with_empty_result_sections(tmp_path):
    db_path = tmp_path / "runtime_server_asset_map_empty.duckdb"
    bootstrap(db_path)

    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<!doctype html><title>asset-map-runtime</title><div id='root'></div>", encoding="utf-8")

    runtime_mod = load_module(FRONTEND_DIR / "runtime_server.py", "asset_map_runtime_server_empty")
    configure_runtime_modules(runtime_mod, db_path)

    with running_runtime_server(runtime_mod, directory=dist_dir) as server:
        base_url = f"http://127.0.0.1:{server.server_address[1]}"
        overview = fetch_json(base_url, "/api/asset-map/overview")

    assert overview["pageStats"]["stations"] == 3
    assert overview["pageStats"]["pointsTotal"] == 7
    assert overview["closedLoopEvidence"] == []
    assert overview["dataFlow"][2]["rowCount"] == 0
    assert overview["dataFlow"][3]["rowCount"] == 0
    assert overview["recentBatches"][0]["batchType"] == "MDM"
    assert overview["sectionErrors"] == {}


def test_runtime_server_serves_asset_map_overview_after_indicator_demo(tmp_path):
    db_path = tmp_path / "runtime_server_asset_map_demo.duckdb"
    bootstrap(db_path)

    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<!doctype html><title>asset-map-runtime-demo</title><div id='root'></div>", encoding="utf-8")

    output_dir = tmp_path / "output"
    output_dir.mkdir()

    runtime_mod = load_module(FRONTEND_DIR / "runtime_server.py", "asset_map_runtime_server_demo")
    configure_runtime_modules(runtime_mod, db_path, output_dir=output_dir)

    with running_runtime_server(runtime_mod, directory=dist_dir) as server:
        base_url = f"http://127.0.0.1:{server.server_address[1]}"
        demo_result = fetch_json_post(base_url, "/api/indicators/demo-run?indicatorCode=JS-DG-TRD-001")
        overview = fetch_json(base_url, "/api/asset-map/overview")

    assert demo_result["ok"] is True
    assert overview["pageStats"]["latestSuccessfulBatch"] is not None
    assert len(overview["closedLoopEvidence"]) == 3
    assert overview["closedLoopEvidence"][0]["physicalDeviceName"] is not None
    assert overview["dataFlow"][2]["rowCount"] > 0
    assert overview["dataFlow"][3]["rowCount"] > 0
    assert any(batch["batchType"] == "INDICATOR_TASK" for batch in overview["recentBatches"])
    assert overview["sectionErrors"] == {}
