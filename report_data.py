"""Convert the local diagnostic result reports into dashboard rows.

The source reports are opened read-only; nothing is written back to them.
"""

from __future__ import annotations

import re
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import pandas as pd
from openpyxl import load_workbook


INFRA_TYPES = ("Windows", "Linux", "Apache", "Tomcat", "IIS", "DBMS")
WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

# 작업용 사본과 양식은 집계에서 제외한다.
EXCLUDED_PARTS = ("백업", "양식", "템플릿", "사진 제거")
EXCLUDED_NAMES = ("이행점검", "이행 점검", "template", "sample")
# 같은 유형의 보고서가 여러 개면 최종본을 먼저 고른다.
PREFERRED_TOKENS = ("최종취합", "최종", "취합", "결과보고서")

NA_FILE = "na_items.csv"
SEVERITY_FILE = "item_severity.csv"
LEGACY_SEVERITY_FILE = "web_severity.csv"  # 이전 이름도 계속 읽는다.
ALL_TARGETS = "*"


# ───────────────────────── 보고서 파일 찾기 ─────────────────────────
def _excluded(path: Path) -> bool:
    if path.name.startswith("~$"):
        return True
    if any(part in folder for folder in path.parts for part in EXCLUDED_PARTS):
        return True
    lowered = path.name.lower()
    return any(name.lower() in lowered for name in EXCLUDED_NAMES)


def _candidates(root: Path, suffix: str) -> list[Path]:
    return sorted(path for path in root.rglob(f"*{suffix}") if path.is_file() and not _excluded(path))


def _mentions(path: Path, keywords: tuple[str, ...]) -> bool:
    text = f"{path.parent.name} {path.name}".lower()
    return any(keyword.lower() in text for keyword in keywords)


def _pick(paths: list[Path], label: str) -> Path:
    """Choose one report, preferring the most final-looking name."""
    if not paths:
        raise FileNotFoundError(f"{label} 결과보고서를 찾을 수 없습니다.")
    remaining = paths
    for token in PREFERRED_TOKENS:
        narrowed = [path for path in remaining if token in path.name]
        if len(narrowed) == 1:
            return narrowed[0]
        if narrowed:
            remaining = narrowed
    if len(remaining) == 1:
        return remaining[0]
    names = ", ".join(path.name for path in remaining)
    raise FileNotFoundError(f"{label} 결과보고서를 하나로 특정할 수 없습니다: {names}")


def _web_reports(documents: list[Path]) -> dict[str, Path]:
    """Return the WEB reports, either one consolidated file or one file per site."""
    paths = [path for path in documents if _mentions(path, ("web", "웹"))]
    by_site = {}
    for path in paths:
        match = re.search(r"WEB\s*\(([^)]+)\)", path.name)
        if match:
            by_site[match.group(1).strip()] = path
    if len(by_site) >= 2:
        return by_site
    return {"": _pick(paths, "WEB")}


def report_files(root: Path) -> dict[str, Path]:
    """Locate the first-diagnosis reports for every domain under the given folder."""
    if not root.is_dir():
        raise FileNotFoundError(f"결과보고서 폴더를 찾을 수 없습니다: {root}")
    books = _candidates(root, ".xlsx")
    documents = _candidates(root, ".docx")
    files: dict[str, Path] = {}
    for kind in INFRA_TYPES:
        files[f"Infra/{kind}"] = _pick([path for path in books if _mentions(path, (kind,))], kind)
    files["Cloud"] = _pick([path for path in documents if _mentions(path, ("클라우드", "cloud"))], "Cloud")
    for site, path in _web_reports(documents).items():
        files[f"WEB/{site}" if site else "WEB"] = path
    return files


def report_signature(root: Path) -> tuple[tuple[str, int, int], ...]:
    """Cheap fingerprint for detecting saved report edits."""
    paths = report_files(root)
    return tuple((str(path), path.stat().st_mtime_ns, path.stat().st_size) for path in paths.values())


def web_report_paths(root: Path) -> list[Path]:
    """Return the WEB report files, used for the URL-level figure beside item counts."""
    return [path for key, path in report_files(root).items() if key.startswith("WEB")]


# ───────────────────────── 공통 ─────────────────────────
def _result(value: object) -> str:
    text = re.sub(r"\s+", "", str(value or "")).upper()
    if text in {"N/A", "NA", "해당없음"}:
        return "N/A"
    if text in {"양호", "취약"}:
        return text
    return "미기재"


def _key(text: str) -> str:
    return re.sub(r"\s+", "", text)


# ───────────────────────── Infra (Excel) ─────────────────────────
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
                # 일부 Linux 시트는 중요도 칸에 세로 머리글 '중요도'가 그대로 남아 있다. 값이 아니므로 비운다.
                severity = str(row[4] or "").strip()
                if re.sub(r"\s+", "", severity) == "중요도":
                    severity = ""
                records.append({
                    "영역": "인프라", "진단 유형": kind, "대상": f"{kind} · {display_asset}",
                    "분류": category, "항목코드": code, "항목명": str(title).strip(),
                    "중요도": severity or "미표기", "최초 진단 결과": result,
                    "이행 점검 결과": "", "판정 근거": "보고서 결과", "보고서": str(path),
                })
        if not records:
            raise ValueError(f"진단 결과를 찾을 수 없습니다: {path.name}")
        return records
    finally:
        book.close()


# ───────────────────────── Word 공통 ─────────────────────────
def _dedupe(text: str) -> str:
    """병합된 셀이 같은 문구를 두 번 담고 있으면(예: '권한 관리권한 관리') 한 번만 쓴다."""
    # 'CC' 같은 짧은 항목코드가 'C'로 줄지 않도록 일정 길이 이상일 때만 줄인다.
    half, rest = divmod(len(text), 2)
    if half >= 4 and not rest and text[:half] == text[half:]:
        return text[:half]
    return text


def _word_tables(path: Path) -> list[list[list[str]]]:
    with ZipFile(path) as archive:
        document = ElementTree.fromstring(archive.read("word/document.xml"))
    tables = []
    for table in document.findall(".//w:tbl", WORD_NS):
        rows = []
        for row in table.findall("./w:tr", WORD_NS):
            rows.append([
                _dedupe(re.sub(r"\s+", " ", "".join(text.text or ""
                                                    for text in cell.findall(".//w:t", WORD_NS))).strip())
                for cell in row.findall("./w:tc", WORD_NS)
            ])
        tables.append(rows)
    return tables


def _headers(table: list[list[str]]) -> list[str]:
    return [_key(cell) for cell in table[0]]


def _find_table(tables: list[list[list[str]]], columns: set[str]) -> list[list[str]]:
    for table in tables:
        if table and columns.issubset(set(_headers(table))):
            return table
    raise ValueError(f"보고서에서 {', '.join(sorted(columns))} 표를 찾을 수 없습니다.")


def _find_summary(tables: list[list[list[str]]]) -> list[list[str]]:
    """Find the vulnerability summary table in both the old (개수) and new (항목 코드, 취약 여부) layouts."""
    for table in tables:
        if not table:
            continue
        headers = set(_headers(table))
        if "취약점명칭" in headers and headers & {"개수", "취약여부", "항목코드"}:
            return table
    raise ValueError("보고서에서 취약점명칭 표를 찾을 수 없습니다.")


def _column(table: list[list[str]], name: str) -> int:
    return _headers(table).index(name)


def _cell(row: list[str], index: int) -> str:
    return row[index].strip() if 0 <= index < len(row) else ""


def _summary_rows(summary: list[list[str]], target_column: str) -> list[tuple[str, str, str, str]]:
    """Read the vulnerability summary table as (target, severity, code, name).

    Older reports put the code inside the name ("CI. 코드 인젝션") and merge the target cells.
    Newer reports give each code its own 항목 코드 column, one row per item, with 취약 여부.
    Merged target and severity cells are carried forward; rows not marked 취약 are skipped.
    """
    headers = _headers(summary)
    severity_index = next((headers.index(name) for name in ("중요도", "취약점심각도")
                           if name in headers), -1)
    code_index = headers.index("항목코드") if "항목코드" in headers else -1
    status_index = headers.index("취약여부") if "취약여부" in headers else -1
    name_index = _column(summary, "취약점명칭")
    target_index = headers.index(target_column) if target_column in headers else -1
    rows, target, severity = [], "", ""
    for row in summary[1:]:
        target = _cell(row, target_index) or target
        severity = _cell(row, severity_index) or severity
        if status_index >= 0 and "취약" not in _cell(row, status_index):
            continue
        rows.append((target, severity, _key(_cell(row, code_index)).upper(), _cell(row, name_index)))
    return rows


# ───────────────────────── 체크리스트 → 행 ─────────────────────────
def _checklist_rows(checklist: list[list[str]], path: Path, domain: str, kind: str, target: str,
                    vulnerable: dict[str, str], code_column: str, title_column: str) -> list[dict]:
    """Expand one checklist table into findings, using the report's vulnerability list."""
    headers = _headers(checklist)
    code_index, title_index = headers.index(code_column), headers.index(title_column)
    severity_index = headers.index("중요도") if "중요도" in headers else -1
    category_index = headers.index("분류") if "분류" in headers else -1

    records, category = [], "WEB 진단" if domain == "웹" else "미분류"
    for row in checklist[1:]:
        code = _key(_cell(row, code_index)).upper()
        title = re.sub(r"^\d+\s*[.]\s*", "", _cell(row, title_index))
        if not code or not title:
            continue
        if _cell(row, category_index):
            category = _cell(row, category_index)
        severity = _cell(row, severity_index)
        reported = vulnerable.get(code)
        records.append({
            "영역": domain, "진단 유형": kind, "대상": target, "분류": category,
            "항목코드": code, "항목명": title, "중요도": severity or "미표기",
            "최초 진단 결과": "취약" if reported is not None else "양호",
            "이행 점검 결과": "",
            "판정 근거": f"취약 목록({reported})" if reported else
                         ("취약 목록에 포함" if reported is not None else "취약 목록에 없음 (양호로 간주)"),
            "보고서": str(path),
        })
    unknown = set(vulnerable) - {record["항목코드"] for record in records}
    if unknown:
        raise ValueError(f"취약 목록 코드가 점검 항목 표에 없습니다: {path.name}: {', '.join(sorted(unknown))}")
    return records


# ───────────────────────── Cloud (Word) ─────────────────────────
def _cloud_account(tables: list[list[list[str]]]) -> str:
    try:
        accounts = _find_table(tables, {"AWS계정"})
    except ValueError:
        return ""
    column = _column(accounts, "AWS계정")
    return next((_cell(row, column) for row in accounts[1:] if _cell(row, column)), "")


def _cloud_rows(path: Path) -> list[dict]:
    tables = _word_tables(path)
    checklist = _find_table(tables, {"항목코드", "항목명", "중요도"})
    summary = _find_summary(tables)
    account = _cloud_account(tables)

    vulnerable: dict[str, str] = {}
    for _, severity, code, names in _summary_rows(summary, "대상(계정)"):
        for found in ([code] if code else re.findall(r"\d+\.\d+", names)):
            vulnerable[found] = severity
    return _checklist_rows(checklist, path, "클라우드", "AWS",
                           f"AWS · {account}" if account else "AWS", vulnerable,
                           code_column="항목코드", title_column="항목명")


# ───────────────────────── WEB (Word) ─────────────────────────
def _web_sites(tables: list[list[list[str]]]) -> list[tuple[str, str]]:
    sites = _find_table(tables, {"서비스명", "URL"})
    name_column, url_column = _column(sites, "서비스명"), _column(sites, "URL")
    found = [(_cell(row, name_column), _cell(row, url_column)) for row in sites[1:]]
    found = [(name, url) for name, url in found if name]
    if not found:
        raise ValueError("WEB 보고서에서 진단 사이트 목록을 찾을 수 없습니다.")
    return found


def _match_site(text: str, sites: list[tuple[str, str]]) -> str:
    """Resolve '사용자 쇼핑몰(http://…)' or a finding URL to a site name."""
    cleaned = _key(re.sub(r"\(.*?\)", "", text))
    for name, _ in sites:
        if _key(name) and _key(name) in cleaned:
            return name
    for name, url in sites:
        if url and url in text:
            return name
    return ""


def _web_rows(path: Path, only_site: str = "") -> list[dict]:
    tables = _word_tables(path)
    sites = _web_sites(tables)
    checklist = _find_table(tables, {"항목코드", "진단항목"})
    summary = _find_summary(tables)

    vulnerable: dict[tuple[str, str], str] = {}
    for target, severity, code, names in _summary_rows(summary, "대상(도메인)"):
        site = _match_site(target, sites) or (sites[0][0] if len(sites) == 1 else "")
        if not site:
            raise ValueError(f"취약 목록의 진단 대상을 알 수 없습니다: {path.name}: {target}")
        # 취약점 명칭이 붙어서 이어지므로(…인젝션PV. 프로세스…) 한글 뒤의 코드도 잡는다.
        for found in ([code] if code else re.findall(r"(?<![A-Za-z])([A-Z]{2})\.", names)):
            vulnerable[(site, found)] = severity

    records = []
    for name, _ in sites:
        if only_site and _key(only_site) not in _key(name):
            continue
        codes = {code: severity for (site, code), severity in vulnerable.items() if site == name}
        records.extend(_checklist_rows(checklist, path, "웹", "WEB", name, codes,
                                       code_column="항목코드", title_column="진단항목"))
    if not records:
        raise ValueError(f"점검 항목을 찾을 수 없습니다: {path.name}")
    return records


def web_url_findings(paths: list[Path]) -> dict[str, int]:
    """Count the vulnerable URLs the WEB reports list per site."""
    counts: dict[str, int] = {}
    for path in paths:
        tables = _word_tables(path)
        sites = _web_sites(tables)
        counts.update({name: counts.get(name, 0) for name, _ in sites})
        current = ""
        for table in tables:
            if not table or not {"번호", "URL"}.issubset(set(_headers(table))):
                continue
            url_column = _column(table, "URL")
            rows = [row for row in table[1:] if any(cell.strip() for cell in row)]
            matched = (_match_site(_cell(row, url_column), sites) for row in rows)
            site = next((name for name in matched if name), "") or current
            if not site:
                continue
            current = site
            counts[site] = counts.get(site, 0) + len(rows)
    return counts


# ───────────────────────── 보정 설정 파일 ─────────────────────────
def config_signature(base: Path) -> tuple[tuple[str, int, int], ...]:
    """Fingerprint the N/A and severity mapping files so cached results refresh."""
    found = []
    for name in (NA_FILE, SEVERITY_FILE, LEGACY_SEVERITY_FILE):
        path = base / "data" / name
        if path.is_file():
            found.append((str(path), path.stat().st_mtime_ns, path.stat().st_size))
    return tuple(found)


def _read_config(base: Path, name: str, columns: tuple[str, ...]) -> pd.DataFrame | None:
    path = base / "data" / name
    if not path.is_file():
        return None
    table = pd.read_csv(path, comment="#", dtype=str).fillna("")
    table.columns = [str(column).strip() for column in table.columns]
    missing = [column for column in columns if column not in table.columns]
    if missing:
        raise ValueError(f"{name}에 필수 열이 없습니다: {', '.join(missing)}")
    for column in columns:
        table[column] = table[column].str.strip()
    return table[table[columns[0]] != ""]


def apply_overrides(df: pd.DataFrame, base: Path) -> tuple[pd.DataFrame, dict]:
    """Apply the local N/A list and the WEB severity mapping to parsed findings."""
    df = df.copy()
    na_table = _read_config(base, NA_FILE, ("항목코드", "대상"))
    tables = [_read_config(base, name, ("항목코드", "중요도"))
              for name in (SEVERITY_FILE, LEGACY_SEVERITY_FILE)]
    found = [table for table in tables if table is not None]
    severity_table = pd.concat(found, ignore_index=True) if found else None
    if severity_table is not None:
        severity_table = severity_table[severity_table["중요도"] != ""]
    status = {"na_file": na_table is not None, "na_applied": 0,
              "severity_file": severity_table is not None, "severity_applied": 0}

    if na_table is not None and not df.empty:
        codes = df["항목코드"].astype(str).str.strip().str.upper()
        targets = df["대상"].astype(str)
        selected = pd.Series(False, index=df.index)
        for _, rule in na_table.iterrows():
            code, target = rule["항목코드"].upper(), rule["대상"]
            match = codes == code
            if target and target != ALL_TARGETS:
                match &= targets.str.contains(target, case=False, regex=False)
            selected |= match
        status["na_applied"] = int(selected.sum())
        df.loc[selected, "최초 진단 결과"] = "N/A"
        if "판정 근거" in df.columns:
            df.loc[selected, "판정 근거"] = f"{NA_FILE} 지정"

    if severity_table is not None and not df.empty and "중요도" in df.columns:
        # WEB 보고서에는 중요도 항목이 없고 Linux 보고서는 중요도 열이 비어 있어, 영역을 가리지 않고 채운다.
        mapping = dict(zip(severity_table["항목코드"].str.upper(), severity_table["중요도"]))
        blank = df["중요도"].fillna("").isin(["", "미표기"])
        filled = df.loc[blank, "항목코드"].astype(str).str.strip().str.upper().map(mapping)
        filled = filled.dropna()
        status["severity_applied"] = int(len(filled))
        df.loc[filled.index, "중요도"] = filled
    return df, status


# ───────────────────────── 적재 ─────────────────────────
def load_reports(root: Path) -> pd.DataFrame:
    """Read all selected reports into the dashboard's finding schema."""
    files = report_files(root)
    records = []
    for kind in INFRA_TYPES:
        records.extend(_infra_rows(files[f"Infra/{kind}"], kind))
    records.extend(_cloud_rows(files["Cloud"]))
    for key, path in files.items():
        if key == "WEB":
            records.extend(_web_rows(path))
        elif key.startswith("WEB/"):
            records.extend(_web_rows(path, key.split("/", 1)[1]))
    return pd.DataFrame.from_records(records)
