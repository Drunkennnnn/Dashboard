"""Read the local WBS workbook used by the schedule tab."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import load_workbook


COLUMNS = ("단계 구분", "주요 업무", "세부 업무", "작업자", "상태", "진척율", "시작일", "종료일")


def read_wbs(path: Path) -> pd.DataFrame:
    """Read WBS rows, including their status and progress, from an Excel file."""
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book["WBS_V1"] if "WBS_V1" in book.sheetnames else book.active
        rows = sheet.iter_rows(values_only=True)
        for row in rows:
            if tuple(row[1:9]) == COLUMNS:
                break
        else:
            raise ValueError("WBS 열(단계 구분~종료일)을 찾을 수 없습니다.")

        records = []
        current_phase = ""
        for row in rows:
            values = list(row[1:9])
            if len(values) < 8:
                continue
            phase, task, detail, owner, state, progress, start, end = values
            if phase is not None and str(phase).strip():
                current_phase = str(phase).strip()
            if not task or not start or not end:
                continue
            start_date, end_date = pd.to_datetime(start, errors="coerce"), pd.to_datetime(end, errors="coerce")
            if pd.isna(start_date) or pd.isna(end_date):
                continue
            amount = pd.to_numeric(progress, errors="coerce")
            percent = max(0.0, min(100.0, float(amount) * (100 if amount <= 1 else 1))) if pd.notna(amount) else 0.0
            records.append({
                "단계": current_phase,
                "주요 업무": str(task).strip(),
                "세부 업무": str(detail or "").strip(),
                "담당자": str(owner or "").strip(),
                "상태": str(state or "대기").strip(),
                "진척률": percent,
                "시작": start_date,
                "종료": end_date,
            })
        if not records:
            raise ValueError("날짜가 있는 WBS 업무를 찾을 수 없습니다.")
        return pd.DataFrame.from_records(records)
    finally:
        book.close()
