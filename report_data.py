"""Convert uploaded diagnostic result reports into dashboard rows."""

from __future__ import annotations

import re
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

import pandas as pd
from openpyxl import load_workbook


INFRA_TYPES = ("Windows", "Linux", "Apache", "Tomcat", "IIS", "DBMS")
WEB_SITES = ("사용자 쇼핑몰", "관리자 쇼핑몰", "인트라넷")
WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
REPORT_TYPES = tuple(f"Infra/{kind}" for kind in INFRA_TYPES) + ("Cloud/AWS",) + tuple(
    f"WEB/{site}" for site in WEB_SITES
)


def infer_report_type(name: str) -> str | None:
    """Suggest a report type from its filename; the uploader may override it."""
    lowered = name.lower()
    if lowered.endswith(".xlsx"):
        matches = [f"Infra/{kind}" for kind in INFRA_TYPES if kind.lower() in lowered]
    elif lowered.endswith(".docx"):
        matches = ["Cloud/AWS"] if "클라우드" in name or "cloud" in lowered else []
        matches += [f"WEB/{site}" for site in WEB_SITES if site in name]
    else:
        return None
    return matches[0] if len(matches) == 1 else None


def _result(value: object) -> str:
    text = re.sub(r"\s+", "", str(value or "")).upper()
    if text in {"N/A", "NA", "해당없음"}:
        return "N/A"
    if text in {"양호", "취약"}:
        return text
    return "미기재"


def _infra_rows(source: BytesIO, kind: str, name: str) -> list[dict]:
    book = load_workbook(source, read_only=True, data_only=True)
    try:
        sheet = next((s for s in book.worksheets if "요약 진단결과" in s.title), None)
        if sheet is None:
            raise ValueError(f"요약 진단결과 시트를 찾을 수 없습니다: {name}")
        rows = sheet.iter_rows(values_only=True)
        header = [next(rows) for _ in range(5)]
        names = []
        for asset_name in header[3][5:]:
            if asset_name is None or not str(asset_name).strip():
                break
            names.append(str(asset_name).strip())
        if not names:
            raise ValueError(f"진단 대상 열을 찾을 수 없습니다: {name}")

        records = []
        category, section = "미분류", ""
        for row in rows:
            number = row[2] if len(row) > 2 else None
            title = row[3] if len(row) > 3 else None
            if len(row) > 1 and row[1]:
                heading = str(row[1]).strip()
                match = re.match(r"^(\d+)\s*[.]\s*(.*)", heading)
                section = match.group(1) if match else section
                category = match.group(2).strip() if match else heading
            if not title or not isinstance(number, (int, float)):
                continue
            code = f"{kind}-{section}.{int(number)}"
            for index, asset in enumerate(names, start=5):
                result = _result(row[index] if index < len(row) else None)
                if result == "미기재":
                    continue
                display_asset = "admin-01" if asset == "ip-10-0-1-20" else asset
                records.append({
                    "영역": "인프라", "진단 유형": kind, "대상": f"{kind} · {display_asset}",
                    "분류": category, "항목코드": code, "항목명": str(title).strip(),
                    "중요도": str(row[4] or "미표기").strip(), "최초 진단 결과": result,
                    "이행 점검 결과": "", "판정 근거": "보고서 결과", "보고서": name,
                })
        if not records:
            raise ValueError(f"진단 결과를 찾을 수 없습니다: {name}")
        return records
    finally:
        book.close()


def _word_tables(source: BytesIO) -> list[list[list[str]]]:
    with ZipFile(source) as archive:
        document = ElementTree.fromstring(archive.read("word/document.xml"))
    tables = []
    for table in document.findall(".//w:tbl", WORD_NS):
        rows = []
        for row in table.findall("./w:tr", WORD_NS):
            rows.append([
                re.sub(r"\s+", " ", "".join(text.text or "" for text in cell.findall(".//w:t", WORD_NS))).strip()
                for cell in row.findall("./w:tc", WORD_NS)
            ])
        tables.append(rows)
    return tables


def _key(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _find_table(tables: list[list[list[str]]], columns: set[str]) -> list[list[str]]:
    for table in tables:
        if table and columns.issubset({_key(cell) for cell in table[0]}):
            return table
    raise ValueError(f"보고서에서 {', '.join(sorted(columns))} 표를 찾을 수 없습니다.")


def _word_rows(source: BytesIO, name: str, domain: str, target: str) -> list[dict]:
    tables = _word_tables(source)
    checklist = _find_table(tables, {"항목코드", "진단항목"} if domain == "웹" else {"항목코드", "항목명", "중요도"})
    vulnerable = _find_table(tables, {"항목코드", "취약여부"})
    checklist_keys = [_key(cell) for cell in checklist[0]]
    vulnerable_keys = [_key(cell) for cell in vulnerable[0]]
    vulnerable_codes = {
        re.sub(r"\s+", "", row[vulnerable_keys.index("항목코드")]).upper()
        for row in vulnerable[1:]
        if len(row) > vulnerable_keys.index("취약여부")
        and "취약" in row[vulnerable_keys.index("취약여부")]
    }
    records = []
    category = "WEB 진단"
    code_index = checklist_keys.index("항목코드")
    title_index = checklist_keys.index("진단항목" if domain == "웹" else "항목명")
    for row in checklist[1:]:
        if len(row) <= max(code_index, title_index):
            continue
        code = re.sub(r"\s+", "", row[code_index]).upper()
        if not code:
            continue
        if "분류" in checklist_keys and row[checklist_keys.index("분류")].strip():
            category = row[checklist_keys.index("분류")].strip()
        title = row[title_index].strip()
        if domain == "웹":
            title = re.sub(r"^\d+\s*[.]\s*", "", title)
        severity = row[checklist_keys.index("중요도")].strip() if "중요도" in checklist_keys else "미표기"
        records.append({
            "영역": domain, "진단 유형": "AWS" if domain == "클라우드" else "WEB", "대상": target,
            "분류": category, "항목코드": code, "항목명": title,
            "중요도": severity or "미표기", "최초 진단 결과": "취약" if code in vulnerable_codes else "양호",
            "이행 점검 결과": "", "판정 근거": "취약 목록에 있음" if code in vulnerable_codes else "취약 목록에 없음 (양호로 간주)",
            "보고서": name,
        })
    if not records:
        raise ValueError(f"점검 항목을 찾을 수 없습니다: {name}")
    unknown_codes = vulnerable_codes - {row["항목코드"] for row in records}
    if unknown_codes:
        raise ValueError(f"취약 목록 코드가 점검 항목 표에 없습니다: {name}: {', '.join(sorted(unknown_codes))}")
    return records


def load_uploaded_reports(files: tuple[tuple[str, str, bytes], ...]) -> pd.DataFrame:
    """Read uploaded (filename, report type, contents) tuples."""
    records = []
    seen = set()
    for name, report_type, contents in files:
        if report_type not in REPORT_TYPES:
            raise ValueError(f"지원하지 않는 보고서 유형입니다: {report_type}")
        if report_type in seen:
            raise ValueError(f"같은 유형의 보고서가 두 개 있습니다: {report_type}")
        seen.add(report_type)
        source = BytesIO(contents)
        if report_type.startswith("Infra/"):
            if not name.lower().endswith(".xlsx"):
                raise ValueError(f"인프라 보고서는 .xlsx 파일이어야 합니다: {name}")
            records.extend(_infra_rows(source, report_type.split("/", 1)[1], name))
        else:
            if not name.lower().endswith(".docx"):
                raise ValueError(f"클라우드와 WEB 보고서는 .docx 파일이어야 합니다: {name}")
            if report_type == "Cloud/AWS":
                records.extend(_word_rows(source, name, "클라우드", "AWS"))
            else:
                records.extend(_word_rows(source, name, "웹", report_type.split("/", 1)[1]))
    return pd.DataFrame.from_records(records)
