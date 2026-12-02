"""이행점검 결과를 읽어 1차 진단 결과 행에 붙인다.

세 가지 형태를 모두 받는다.
  - Word 이행점검 보고서: 항목 코드 + 이행 점검 열이 있는 표
  - Excel 이행점검 보고서: 1차 Infra 보고서와 같은 `요약 진단결과` 시트
  - 간단 표(CSV/Excel): 대상, 항목코드, 이행 점검 결과 세 열
원본 파일은 모두 읽기 전용으로 연다.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pandas as pd

import report_data

NAME_TOKENS = ("이행점검", "이행 점검", "재점검", "조치결과", "조치 결과")
MANUAL_FILE = "remediation.csv"
COLUMNS = ("대상", "항목코드", "이행 점검 결과", "보고서 최초 판정", "출처")

CODE_KEYS = ("항목코드", "코드", "점검항목코드")
RESULT_KEYS = ("이행점검", "이행점검결과", "조치결과", "재점검", "재점검결과", "이행결과")
FIRST_KEYS = ("최초진단", "최초진단결과", "최초")
TARGET_KEYS = ("대상", "진단대상", "사이트", "서비스명", "호스트", "자산")


def _empty() -> pd.DataFrame:
    return pd.DataFrame(columns=list(COLUMNS))


# ───────────────────────── 파일 찾기 ─────────────────────────
def roots(reports_root: Path | None, base: Path) -> list[Path]:
    """`REMEDIATION_PATH`(파일 또는 폴더, 여러 개는 ; 로 구분)가 없으면 결과보고서 폴더를 본다."""
    configured = os.environ.get("REMEDIATION_PATH", "").strip()
    if configured:
        found = []
        for part in configured.split(";"):
            part = part.strip()
            if not part:
                continue
            path = Path(part).expanduser()
            found.append(path if path.is_absolute() else base / path)
        return found
    return [reports_root] if reports_root is not None else []


def source_files(paths: list[Path]) -> list[Path]:
    """이행점검 파일만 고른다. 1차 결과보고서는 이름으로 걸러져 섞이지 않는다."""
    found: list[Path] = []
    for path in paths:
        if path.is_file():
            found.append(path)
            continue
        if not path.is_dir():
            continue
        for suffix in (".docx", ".xlsx", ".xlsm", ".csv"):
            found.extend(candidate for candidate in sorted(path.rglob(f"*{suffix}"))
                         if candidate.is_file()
                         and not candidate.name.startswith("~$")
                         and any(token in candidate.name for token in NAME_TOKENS)
                         and not any(part in folder for folder in candidate.parts
                                     for part in ("백업", "양식", "템플릿")))
    return list(dict.fromkeys(found))


def signature(paths: list[Path], base: Path) -> tuple:
    """저장 여부를 감지하는 지문."""
    files = source_files(paths)
    manual = base / "data" / MANUAL_FILE
    if manual.is_file():
        files.append(manual)
    return tuple((str(path), path.stat().st_mtime_ns, path.stat().st_size) for path in files)


# ───────────────────────── 값 정리 ─────────────────────────
def _result(value: object) -> str:
    text = re.sub(r"\s+", "", str(value or "")).upper()
    if text in {"", "-", "–", "해당사항없음"}:
        return ""
    if text in {"N/A", "NA", "해당없음"}:
        return "N/A"
    if text in {"양호", "조치완료", "완료", "OK", "PASS"}:
        return "양호"
    if text in {"취약", "미조치", "FAIL", "NOK"}:
        return "취약"
    return ""


def _pick(headers: list[str], keys: tuple[str, ...]) -> int:
    for key in keys:
        if key in headers:
            return headers.index(key)
    return -1


# ───────────────────────── Word ─────────────────────────
def _word_target(tables: list[list[list[str]]]) -> str:
    """보고서가 한 대상만 다루면 그 이름을 쓴다. 여러 사이트면 표의 대상 열을 따른다."""
    account = report_data._cloud_account(tables)
    if account:
        return f"AWS · {account}"
    try:
        sites = report_data._web_sites(tables)
    except ValueError:
        return ""
    return sites[0][0] if len(sites) == 1 else ""


def _word_rows(source, name: str) -> list[dict]:
    tables = report_data._word_tables(source)
    default_target = _word_target(tables)
    records = []
    for table in tables:
        headers = report_data._headers(table)
        code_index = _pick(headers, CODE_KEYS)
        result_index = _pick(headers, RESULT_KEYS)
        if code_index < 0 or result_index < 0:
            continue
        first_index = _pick(headers, FIRST_KEYS)
        target_index = _pick(headers, TARGET_KEYS)
        target = default_target
        for row in table[1:]:
            code = report_data._key(report_data._cell(row, code_index)).upper()
            if not code or code in {"-", "–"}:
                continue
            if target_index >= 0 and report_data._cell(row, target_index):
                target = report_data._cell(row, target_index)
            records.append({
                "대상": target, "항목코드": code,
                "이행 점검 결과": _result(report_data._cell(row, result_index)),
                "보고서 최초 판정": _result(report_data._cell(row, first_index)) if first_index >= 0 else "",
                "출처": name,
            })
    return records


# ───────────────────────── Excel / 표 ─────────────────────────
def _rewind(source) -> None:
    if hasattr(source, "seek"):
        source.seek(0)


def _summary_sheet_rows(source, name: str) -> list[dict]:
    """1차 Infra 보고서와 같은 `요약 진단결과` 시트를 이행점검 결과로 읽는다."""
    kind = next((infra for infra in report_data.INFRA_TYPES if infra.lower() in name.lower()), "")
    if not kind:
        return []
    try:
        _rewind(source)
        rows = report_data._infra_rows(source, kind)
    except (ValueError, KeyError, IndexError, StopIteration, OSError):
        return []
    # 호스트별 이행점검 파일(예: "Linux(admin-01)")은 시트에 전체 호스트 열이 있어도 제 호스트 값만 쓴다.
    # 그렇지 않으면 파일마다 다른 호스트의 옛 값이 덮어써진다. 호스트 이름이 없는 파일은 전부 쓴다.
    hosts = {row["대상"].split("·")[-1].strip() for row in rows}
    compact = re.sub(r"\s+", "", name).lower()
    named = {host for host in hosts if re.sub(r"\s+", "", host).lower() in compact}
    if named:
        rows = [row for row in rows if row["대상"].split("·")[-1].strip() in named]
    return [{"대상": row["대상"], "항목코드": row["항목코드"].upper(),
             "이행 점검 결과": _result(row["최초 진단 결과"]),
             "보고서 최초 판정": "", "출처": name} for row in rows]


def _frame_rows(frame: pd.DataFrame, source: str) -> list[dict]:
    frame = frame.fillna("")
    headers = [report_data._key(str(column)) for column in frame.columns]
    code_index = _pick(headers, CODE_KEYS)
    result_index = _pick(headers, RESULT_KEYS + ("이행점검결과",))
    if result_index < 0:
        result_index = _pick(headers, ("결과",))
    if code_index < 0 or result_index < 0:
        return []
    target_index = _pick(headers, TARGET_KEYS)
    first_index = _pick(headers, FIRST_KEYS)
    records = []
    for _, row in frame.iterrows():
        code = report_data._key(str(row.iloc[code_index])).upper()
        if not code:
            continue
        records.append({
            "대상": str(row.iloc[target_index]).strip() if target_index >= 0 else "",
            "항목코드": code,
            "이행 점검 결과": _result(row.iloc[result_index]),
            "보고서 최초 판정": _result(row.iloc[first_index]) if first_index >= 0 else "",
            "출처": source,
        })
    return records


def _excel_rows(source, name: str) -> list[dict]:
    records = _summary_sheet_rows(source, name)
    if records:
        return records
    _rewind(source)
    for sheet, frame in pd.read_excel(source, sheet_name=None, dtype=str).items():
        records = _frame_rows(frame, f"{name} · {sheet}")
        if records:
            return records
    return []


def read_file(source, name: str) -> list[dict]:
    """파일 하나(경로 또는 업로드 버퍼)를 이행점검 행으로 읽는다."""
    lowered = name.lower()
    if lowered.endswith(".docx"):
        return _word_rows(source, name)
    if lowered.endswith((".xlsx", ".xlsm")):
        return _excel_rows(source, name)
    return _frame_rows(pd.read_csv(source, comment="#", dtype=str), name)


# ───────────────────────── 적재 ─────────────────────────
def load(paths: list[Path], base: Path) -> pd.DataFrame:
    """이행점검 파일과 수동 입력 파일을 한 표로 모은다."""
    records: list[dict] = []
    for path in source_files(paths):
        records.extend(read_file(path, path.name))
    manual = base / "data" / MANUAL_FILE
    if manual.is_file():
        records.extend(_frame_rows(pd.read_csv(manual, comment="#", dtype=str), manual.name))
    return pd.DataFrame.from_records(records, columns=list(COLUMNS)) if records else _empty()


def apply(df: pd.DataFrame, table: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """이행점검 판정을 1차 결과 행에 써 넣고, 두 문서가 어긋난 항목을 함께 돌려준다."""
    status = {"sources": [], "rows": 0, "applied": 0, "done": 0,
              "conflicts": [], "unmatched": [], "ambiguous": []}
    if table.empty or df.empty:
        return df, status
    df = df.copy()
    status["sources"] = sorted(set(table["출처"]))
    status["rows"] = int(len(table))

    codes = df["항목코드"].astype(str).str.strip().str.upper()
    targets = df["대상"].astype(str)
    for _, entry in table.iterrows():
        code, target = entry["항목코드"], entry["대상"]
        match = codes == code
        if target:
            match &= targets.str.contains(target, case=False, regex=False)
        rows = df.index[match]
        if len(rows) == 0:
            status["unmatched"].append((target or "-", code, entry["출처"]))
            continue
        if not target and targets[match].nunique() > 1:
            # 대상을 적지 않은 항목코드가 여러 대상에 걸치면 어디에 쓸지 알 수 없다.
            status["ambiguous"].append((code, int(targets[match].nunique()), entry["출처"]))
            continue
        first = df.loc[rows, "최초 진단 결과"]
        reported = entry["보고서 최초 판정"]
        if reported and (first != reported).any():
            status["conflicts"].append((targets[rows].iloc[0], code, reported,
                                        first.iloc[0], entry["출처"]))
        result = entry["이행 점검 결과"]
        if not result:
            continue
        df.loc[rows, "이행 점검 결과"] = result
        status["applied"] += len(rows)
        if result == "양호":
            status["done"] += int((first == "취약").sum())
    return df, status
