"""Read the local WBS workbook used by the schedule tab."""

from __future__ import annotations

import datetime as dt
import re
from itertools import islice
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


def read_wbs_calendar(path: Path) -> pd.DataFrame:
    """Read the day columns and their month/week headings from the WBS sheet."""
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book["WBS_V1"] if "WBS_V1" in book.sheetnames else book.active
        headers = list(islice(sheet.values, 10))
        if len(headers) < 10:
            raise ValueError("WBS 날짜 머리글을 찾을 수 없습니다.")
        month_row, week_row, day_row = headers[7:10]
        dates = []
        month, week, year = None, "", None
        for col in range(11, len(day_row)):
            if col < len(month_row) and month_row[col]:
                month = int(str(month_row[col]).replace("월", "").strip())
            if col < len(week_row) and week_row[col]:
                week = str(week_row[col]).strip()
            value = day_row[col]
            if isinstance(value, (dt.datetime, dt.date)):
                day = value.date() if isinstance(value, dt.datetime) else value
                year = day.year
            elif isinstance(value, str) and month is not None and year is not None:
                match = re.fullmatch(r"(\d{1,2})일", value.strip())
                if not match:
                    continue
                day = dt.date(year, month, int(match.group(1)))
            else:
                continue
            dates.append({"날짜": day, "월": f"{day.month}월", "주": week})
        if not dates:
            raise ValueError("WBS 날짜 열을 찾을 수 없습니다.")
        return pd.DataFrame(dates).drop_duplicates("날짜").sort_values("날짜").reset_index(drop=True)
    finally:
        book.close()
