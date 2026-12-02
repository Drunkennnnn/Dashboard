"""대시보드 결과를 내려받을 파일로 만든다.

- 정리 보고서(Excel): 화면에 보이는 요약을 시트별로 묶는다. 원본 보고서는 건드리지 않는다.
- 원본 보고서(ZIP): 결과보고서·이행점검 폴더의 파일을 그대로 묶는다. 읽기만 한다.
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd

WORKBOOK_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ZIP_MIME = "application/zip"

# 정리 보고서에 넣는 항목 열(화면 항목 상세와 같은 순서).
ITEM_COLS = ["영역", "진단 유형", "대상", "분류", "항목코드", "항목명", "중요도",
             "최초 진단 결과", "이행 점검 결과", "조치 상태", "판정 근거", "보고서"]


def _sheet_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """빈 표도 시트로 남도록 열 이름을 유지한다."""
    return frame if not frame.empty else pd.DataFrame(columns=frame.columns)


def workbook_bytes(df: pd.DataFrame, type_sum: pd.DataFrame, tgt_sum: pd.DataFrame,
                   rate_label: str) -> bytes:
    """현재 필터 기준의 정리 보고서 Excel 파일을 메모리에서 만든다."""
    columns = [column for column in ITEM_COLS if column in df.columns]
    vulnerable = df[df["최초 진단 결과"] == "취약"][columns]
    all_items = df[columns]
    overview = pd.DataFrame({
        "항목": ["생성 시각", "진단 항목 수", "최초 취약 건수", "이행 후 취약 건수 (미조치)",
                 "진단 유형 수", "대상 수", "계산 기준"],
        "값": [datetime.now().strftime("%Y-%m-%d %H:%M"), len(df),
               int((df["최초 진단 결과"] == "취약").sum()),
               int(df.get("조치 상태", pd.Series(dtype=str)).isin(["미조치"]).sum()),
               df["진단 유형"].nunique(), df["대상"].nunique(), rate_label],
    })
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        overview.to_excel(writer, sheet_name="개요", index=False)
        _sheet_frame(type_sum).to_excel(writer, sheet_name="진단 유형별", index=False)
        _sheet_frame(tgt_sum).to_excel(writer, sheet_name="대상별", index=False)
        _sheet_frame(vulnerable).to_excel(writer, sheet_name="최초 취약 항목", index=False)
        _sheet_frame(all_items).to_excel(writer, sheet_name="전체 항목", index=False)
        for sheet in writer.sheets.values():
            sheet.freeze_panes = "A2"
            for column in sheet.columns:
                width = max(len(str(cell.value or "")) for cell in column[:200])
                sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 8), 60)
    return buffer.getvalue()


def source_zip_bytes(files: list[Path], base: Path) -> bytes:
    """원본 보고서 파일을 한 ZIP으로 묶는다. 보관 경로는 대시보드 폴더 기준 상대 경로다."""
    buffer = io.BytesIO()
    seen: set[str] = set()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            if not path.is_file():
                continue
            try:
                arcname = path.relative_to(base).as_posix()
            except ValueError:
                arcname = path.name
            if arcname in seen:
                continue
            seen.add(arcname)
            archive.write(path, arcname)
    return buffer.getvalue()
