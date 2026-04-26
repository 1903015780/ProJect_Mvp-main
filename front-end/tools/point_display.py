from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
POINT_SAMPLE_DIR = PROJECT_ROOT / "docs" / "2原始数据加载" / "测点数据样例"
INDICATOR_POINT_FILE = PROJECT_ROOT / "docs" / "2原始数据加载" / "SPIC-JS-002交易单元&调度单元测点.xlsx"
INDICATOR_POINT_SHEET = "调度单元功率&交易单元功率电量"
CUR_EVIDENCE_FILE = PROJECT_ROOT / "docs" / "2原始数据加载" / "试点三条CUR证据链结果表.xlsx"
CUR_EVIDENCE_SHEET = "结果表"


@dataclass(frozen=True)
class PointSampleConfig:
    point_type: str
    file_name: str
    id_column: str | None
    name_column: str | None
    rdf_column: str | None = "rdf标示"

    @property
    def file_path(self) -> Path:
        return POINT_SAMPLE_DIR / self.file_name


POINT_SAMPLE_CONFIGS: dict[str, PointSampleConfig] = {
    "YC": PointSampleConfig("YC", "ycb.xlsx", "遥测ID", "中文名称"),
    "YX": PointSampleConfig("YX", "yxb.xlsx", None, "中文名称"),
    "YK": PointSampleConfig("YK", "yk.xlsx", None, None),
    "YM": PointSampleConfig("YM", "ym.xlsx", "遥脉ID", None),
}


def _clean_string(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _clean_frame(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.fillna("")
    frame.columns = [_clean_string(column) for column in frame.columns]
    for column in frame.columns:
        frame[column] = frame[column].map(_clean_string)
    removable_columns = [
        column
        for column in frame.columns
        if (column.startswith("Unnamed:") or not column)
        and not frame[column].astype(str).str.strip().any()
    ]
    if removable_columns:
        frame = frame.drop(columns=removable_columns)
    return frame


@lru_cache(maxsize=None)
def load_point_sample_frame(point_type: str) -> pd.DataFrame:
    config = POINT_SAMPLE_CONFIGS.get(point_type)
    if not config or not config.file_path.exists():
        return pd.DataFrame()
    frame = pd.read_csv(
        config.file_path,
        sep="\t",
        encoding="gbk",
        dtype=str,
        keep_default_na=False,
    )
    return _clean_frame(frame)


@lru_cache(maxsize=None)
def point_sample_columns(point_type: str) -> list[str]:
    frame = load_point_sample_frame(point_type)
    return frame.columns.tolist()


def point_sample_config(point_type: str) -> PointSampleConfig | None:
    return POINT_SAMPLE_CONFIGS.get(point_type)


def point_sample_rows(point_type: str) -> list[dict[str, str]]:
    frame = load_point_sample_frame(point_type)
    if frame.empty:
        return []
    return frame.to_dict(orient="records")


@lru_cache(maxsize=1)
def load_indicator_point_frame() -> pd.DataFrame:
    if not INDICATOR_POINT_FILE.exists():
        return pd.DataFrame()
    frame = pd.read_excel(INDICATOR_POINT_FILE, sheet_name=INDICATOR_POINT_SHEET, dtype=str)
    return _clean_frame(frame)


@lru_cache(maxsize=1)
def load_cur_evidence_frame() -> pd.DataFrame:
    if not CUR_EVIDENCE_FILE.exists():
        return pd.DataFrame()
    frame = pd.read_excel(CUR_EVIDENCE_FILE, sheet_name=CUR_EVIDENCE_SHEET, dtype=str)
    return _clean_frame(frame)


def match_sample_row(row: dict[str, Any]) -> dict[str, str] | None:
    point_type = _clean_string(row.get("point_type"))
    config = point_sample_config(point_type)
    if not config:
        return None

    sample_rows = point_sample_rows(point_type)
    rdf_id = _clean_string(row.get("rdf_id"))
    raw_name = _clean_string(row.get("point_name_raw"))

    if rdf_id and config.rdf_column:
        for sample_row in sample_rows:
            if _clean_string(sample_row.get(config.rdf_column)) == rdf_id:
                return sample_row

    if raw_name and config.id_column:
        for sample_row in sample_rows:
            if _clean_string(sample_row.get(config.id_column)) == raw_name:
                return sample_row

    return None


def _match_cur_row_from_frame(frame: pd.DataFrame, row: dict[str, Any]) -> dict[str, str] | None:
    required_columns = {"场站编号", "历史采样保存域名", "指标名称"}
    if not required_columns.issubset(frame.columns):
        return None

    station_code = _clean_string(row.get("station_code")).upper()
    hist_field = _clean_string(row.get("hist_field")).upper()
    if not station_code or not hist_field:
        return None

    filtered = frame[
        frame["场站编号"].str.upper().eq(station_code)
        & frame["历史采样保存域名"].str.upper().eq(hist_field)
        & frame["指标名称"].eq("交易有功功率")
    ]
    if filtered.empty:
        return None
    return filtered.iloc[0].to_dict()


def match_indicator_point_row(row: dict[str, Any]) -> dict[str, str] | None:
    evidence_frame = load_cur_evidence_frame()
    if not evidence_frame.empty:
        matched = _match_cur_row_from_frame(evidence_frame, row)
        if matched:
            return matched

    indicator_frame = load_indicator_point_frame()
    if indicator_frame.empty:
        return None
    return _match_cur_row_from_frame(indicator_frame, row)


def load_station_display_map(conn: duckdb.DuckDBPyConnection) -> dict[str, dict[str, str | None]]:
    rows = conn.execute(
        """
        SELECT
          station_code,
          COALESCE(NULLIF(station_name_master, ''), station_name) AS station_display_name,
          dispatch_name,
          trading_name
        FROM md_station
        """
    ).fetchall()
    return {
        station_code: {
            "stationDisplayName": station_display_name,
            "dispatchDisplayName": dispatch_name,
            "tradingDisplayName": trading_name,
        }
        for station_code, station_display_name, dispatch_name, trading_name in rows
    }


def enrich_point_display(
    row: dict[str, Any],
    station_display_map: dict[str, dict[str, str | None]],
) -> dict[str, Any]:
    sample_row = match_sample_row(row)
    indicator_row = match_indicator_point_row(row)
    config = point_sample_config(_clean_string(row.get("point_type")))
    station_display = station_display_map.get(_clean_string(row.get("station_code")), {})

    display_name = _clean_string(indicator_row.get("遥测ID") if indicator_row else "")
    if not display_name and sample_row and config and config.name_column:
        display_name = _clean_string(sample_row.get(config.name_column))
    sample_point_id = sample_row.get(config.id_column, "") if sample_row and config and config.id_column else ""
    unique_identifier = _clean_string(
        indicator_row.get("历史采样保存域名") if indicator_row else row.get("hist_field")
    ).upper()

    enriched = dict(row)
    enriched["display_name"] = display_name or None
    enriched["sample_point_id"] = sample_point_id or None
    enriched["unique_identifier"] = unique_identifier or None
    enriched["sample_file_name"] = config.file_name if config else None
    enriched["sample_id_label"] = config.id_column if config else None
    enriched["sample_name_label"] = config.name_column if config else None
    enriched["sample_matched"] = bool(sample_row)
    enriched["station_display_name"] = station_display.get("stationDisplayName")
    enriched["dispatch_display_name"] = station_display.get("dispatchDisplayName")
    enriched["trading_display_name"] = station_display.get("tradingDisplayName")
    enriched["sample_row"] = sample_row
    enriched["indicator_point_row"] = indicator_row
    return enriched
