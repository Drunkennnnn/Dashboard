"""Convert the local diagnostic result reports into dashboard rows."""

from __future__ import annotations

import re
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import pandas as pd
from openpyxl import load_workbook


INFRA_TYPES = ("Windows", "Linux", "Apache", "Tomcat", "IIS", "DBMS")
WEB_SITES = ("사용자 쇼핑몰", "관리자 쇼핑몰", "인트라넷")
WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def report_files(root: Path) -> dict[str, Path]:
    """Select only consolidated first-diagnosis reports; exclude templates and follow-ups."""
    files: dict[str, Path] = {}
    for kind in INFRA_TYPES:
        matches = sorted((root / "Infra" / kind).glob("(취합)*결과보고서.xlsx"))
        if len(matches) != 1:
            raise FileNotFoundError(f"{kind} 취합 결과보고서를 하나만 찾을 수 있어야 합니다: {root / 'Infra' / kind}")
        files[f"Infra/{kind}"] = matches[0]
    cloud = sorted((root / "Cloud").glob("*(취합).docx"))
    if len(cloud) != 1:
        raise FileNotFoundError(f"Cloud 취합 결과보고서를 하나만 찾을 수 있어야 합니다: {root / 'Cloud'}")
    files["Cloud/AWS"] = cloud[0]
    for site in WEB_SITES:
        matches = sorted((root / "WEB").glob(f"*WEB({site})*결과보고서.docx"))
        if len(matches) != 1:
            raise FileNotFoundError(f"{site} 결과보고서를 하나만 찾을 수 있어야 합니다: {root / 'WEB'}")
        files[f"WEB/{site}"] = matches[0]
    return files


def report_signature(root: Path) -> tuple[tuple[str, int, int], ...]:
    """Cheap fingerprint for detecting saved report edits."""
    paths = report_files(root)
    return tuple((str(path), path.stat().st_mtime_ns, path.stat().st_size) for path in paths.values())


def _result(value: object) -> str:
    text = re.sub(r"\s+", "", str(value or "")).upper()
    if text in {"N/A", "NA", "해당없음"}:
        return "N/A"
    if text in {"양호", "취약"}:
        return text
    return "미기재"


def _infra_rows(path: Path, kind: str) -> list[dict]:
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = next((s for s in book.worksheets if "요약 진단결과" in s.title), None)
        if sheet is None:
            raise ValueError(f"요약 진단결과 시트를 찾을 수 없습니다: {path.name}")
        rows = sheet.iter_rows(values_only=True)
        header = [next(rows) for _ in range(5)]
        names = []
        for name in header[3][5:]:
            if name is None or not str(name).strip():
                break
            names.append(str(name).strip())
        if not names:
            raise ValueError(f"진단 대상 열을 찾을 수 없습니다: {path.name}")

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
                    "이행 점검 결과": "", "판정 근거": "보고서 결과", "보고서": str(path),
                })
        if not records:
            raise ValueError(f"진단 결과를 찾을 수 없습니다: {path.name}")
        return records
    finally:
        book.close()


def _word_tables(path: Path) -> list[list[list[str]]]:
    with ZipFile(path) as archive:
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


def _word_rows(path: Path, domain: str, target: str) -> list[dict]:
    tables = _word_tables(path)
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
            "보고서": str(path),
        })
    if not records:
        raise ValueError(f"점검 항목을 찾을 수 없습니다: {path.name}")
    unknown_codes = vulnerable_codes - {row["항목코드"] for row in records}
    if unknown_codes:
        raise ValueError(f"취약 목록 코드가 점검 항목 표에 없습니다: {path.name}: {', '.join(sorted(unknown_codes))}")
    return records


def load_reports(root: Path) -> pd.DataFrame:
    """Read all selected reports into the dashboard's finding schema."""
    files = report_files(root)
    records = []
    for kind in INFRA_TYPES:
        records.extend(_infra_rows(files[f"Infra/{kind}"], kind))
    records.extend(_word_rows(files["Cloud/AWS"], "클라우드", "AWS"))
    for site in WEB_SITES:
        records.extend(_word_rows(files[f"WEB/{site}"], "웹", site))
    return pd.DataFrame.from_records(records)
