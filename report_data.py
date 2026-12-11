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
# 보고서 단계: 최초 진단 결과보고서 / 이행점검 결과보고서 / AI 진단 보고서
PHASE_FIRST, PHASE_AFTER, PHASE_AI = "최초 진단", "이행 점검", "AI 진단"
PHASES = (PHASE_FIRST, PHASE_AFTER, PHASE_AI)
MERGE_KEYS = ["영역", "대상", "항목코드"]
# 최초 진단 행에 붙일 때 쓰는 (결과 열 이름, 보고서 파일명 열 이름)
PHASE_COLS = {PHASE_AFTER: ("이행 점검 결과", "이행 보고서")}
AI_DEFAULT_TYPE = "WEB/사용자 쇼핑몰"      # AI 진단은 사용자 쇼핑몰 대상으로만 수행
# 최종 발표자료에서 '기타(미확정·N/A·판정보류)'로 분류했지만 업로드용 보고서의 결과 표에는
# 반영되지 않아 취약·양호로 읽히는 항목.
# 키는 AI 이름에서 영문자만 남긴 값이다.
AI_OTHER_CODES = {
    "artex": {"SF", "FD", "AU"},
    "pentagi": {"FD", "WM"},
    "wapt": {"SF", "FU"},
    "infraguard": {"SF", "BF", "PV", "IA"},
}


def infer_phase(name: str) -> str:
    """파일 이름으로 보고서 단계를 추정한다 (사이드바에서 바꿀 수 있음).

    - 'AI' 가 낱말로 들어 있으면 AI 진단 (예: 'AI진단', 'WEB_AI_결과'; 'detail' 같은 영어 낱말 속 ai 는 제외)
    - '이행'(또는 recheck/follow) 이 있으면 이행 점검
    - 나머지는 최초 진단
    """
    lowered = name.lower()
    if re.search(r"(^|[^a-z])ai([^a-z]|$)", lowered):
        return PHASE_AI
    if "이행" in name or "recheck" in lowered or "follow" in lowered:
        return PHASE_AFTER
    return PHASE_FIRST


def infer_ai_name(name: str) -> str:
    """AI 보고서 파일 이름에서 공통 낱말을 빼고 AI 이름만 남긴다 (사이드바에서 고칠 수 있음).

    예: 'JMCollection WEB(사용자 쇼핑몰) AI 진단 결과 - Claude.docx' → 'Claude'
    """
    stem = name.rsplit(".", 1)[0]
    text = re.sub(r"jm-?collection|web|취약점|진단|결과|보고서|이행점검|사용자|관리자|쇼핑몰|인트라넷",
                  " ", stem, flags=re.IGNORECASE)
    text = re.sub(r"(^|[^a-z])ai([^a-z]|$)", r"\1 \2", text, flags=re.IGNORECASE)
    text = re.sub(r"[()\[\]{}_·,]+", " ", text)              # 괄호·밑줄 등은 띄어쓰기로
    text = re.sub(r"\s+", " ", text).strip(" -")              # 'GPT-5' 의 '-' 는 남기고 앞뒤 '-' 만 지움
    text = re.sub(r"\s-+\s", " ", f" {text} ").strip()
    return text or stem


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
    if text in {"기타", "미확정", "판정보류"}:
        return "기타"
    if text in {"양호", "취약"}:
        return text
    return "미기재"


def _infra_rows(source: BytesIO, kind: str, name: str) -> list[dict]:
    book = load_workbook(source, read_only=True, data_only=True)
    try:
        # 최초 보고서는 '요약 진단결과', 이행점검 보고서는 '요약 이행점검결과' 등으로 이름이 다를 수 있음
        sheet = next((s for s in book.worksheets if "요약 진단결과" in s.title), None)
        if sheet is None:
            sheet = next((s for s in book.worksheets
                          if "요약" in s.title and "결과" in s.title), None)
        if sheet is None:
            raise ValueError(f"요약 진단결과(또는 요약 이행점검결과) 시트를 찾을 수 없습니다: {name}")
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


# 결과가 적힌 열 이름 후보 (앞에 있을수록 먼저 찾음).
# 최초 보고서는 '취약여부', 이행점검 보고서는 '이행여부'·'조치결과' 등으로 다를 수 있다.
# 이행점검 보고서에는 '취약 여부'(최초 결과)와 '이행 점검'(재점검 결과) 열이 함께 있으므로,
# 재점검 결과 열을 먼저 찾아야 한다. 그렇지 않으면 최초 결과가 그대로 읽혀 전부 '취약'이 된다.
RESULT_COLS = ("이행점검", "이행점검결과", "취약여부", "이행여부", "조치여부", "이행결과", "조치결과",
               "조치상태", "이행상태", "점검결과", "진단결과", "결과")
# 결과 칸 글자로 판단이 안 될 때 쓰는 '남은 개수' 열 (0 이면 양호, 1 이상이면 취약)
REMAIN_COLS = ("잔여개수", "잔여", "남은개수")
CODE_COLS = ("항목코드", "점검코드", "진단코드", "코드")


def _status(value: str) -> str:
    """결과 칸의 글자를 '취약' / '부분조치' / '양호' / '' 로 바꾼다.

    '취약 → 양호' 처럼 바뀐 과정이 적혀 있으면 화살표 뒤(최종 결과)만 본다.
    '부분조치·미흡'(일부만 손댐)은 '미조치'(아예 안 건드림)와 구분해, 이행 현황 화면에서
    조치 완료 / 조치 미흡 / 미조치로 나눠 보여준다. '미조치' 안에 '조치'가 들어 있으므로
    취약 쪽 낱말을 먼저 확인한다.
    """
    text = re.split(r"→|->|⇒", _key(value))[-1]
    if text.upper() in {"N/A", "NA", "해당없음"}:
        return "N/A"
    if text in {"기타", "미확정", "판정보류"}:
        return "기타"
    if re.search(r"부분조치|부분이행|미흡", text):
        return "부분조치"
    if re.search(r"미조치|미이행|취약", text):
        return "취약"
    if re.search(r"양호|완료|조치|이행|해결|해소", text):
        return "양호"
    return ""


def _find_result_table(tables: list[list[list[str]]], name: str) -> tuple[list[list[str]], int, int, int | None]:
    """항목코드 열과 결과 열이 함께 있는 표를 찾아 (표, 코드 열 번호, 결과 열 번호, 잔여 개수 열 번호)를 돌려준다."""
    for result_col in RESULT_COLS:
        for table in tables:
            if not table:
                continue
            keys = [_key(cell) for cell in table[0]]
            code_col = next((c for c in CODE_COLS if c in keys), None)
            if code_col and result_col in keys:
                remain_col = next((c for c in REMAIN_COLS if c in keys), None)
                return (table, keys.index(code_col), keys.index(result_col),
                        keys.index(remain_col) if remain_col else None)
    headers = [" | ".join(t[0]) for t in tables if t and any(t[0])]
    raise ValueError(
        f"보고서에서 항목코드와 결과(취약여부·이행여부·조치결과 등) 열이 함께 있는 표를 찾을 수 없습니다: {name}\n\n"
        "보고서 안 표들의 머리글:\n" + "\n".join(f"- {h}" for h in headers[:15])
    )


def _word_rows(source: BytesIO, name: str, domain: str, target: str) -> list[dict]:
    tables = _word_tables(source)
    checklist = _find_table(tables, {"항목코드", "진단항목"} if domain == "웹" else {"항목코드", "항목명", "중요도"})
    result_table, code_i, result_i, remain_i = _find_result_table(tables, name)
    checklist_keys = [_key(cell) for cell in checklist[0]]

    def row_status(row: list[str]) -> str:
        status = _status(row[result_i]) if len(row) > result_i else ""
        if status == "" and remain_i is not None and len(row) > remain_i:
            number = re.search(r"\d+", row[remain_i])      # '0', '2건' 등에서 숫자만 뽑기
            if number:
                status = "취약" if int(number.group()) > 0 else "양호"
        return status

    # 코드별 결과: 양호가 아닌 명시적 판정만 담는다.
    code_status: dict[str, str] = {}
    for row in result_table[1:]:
        if len(row) <= code_i:
            continue
        status = row_status(row)
        if status in ("취약", "부분조치", "기타", "N/A"):
            code_status[re.sub(r"\s+", "", row[code_i]).upper()] = status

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
        if domain == "웹":
            # 웹 보고서는 전 항목이 '상'이므로, 보고서에 중요도 열이 없거나 값이 달라도 '상'으로 고정한다.
            severity = "상"
        else:
            severity = row[checklist_keys.index("중요도")].strip() if "중요도" in checklist_keys else "미표기"
        status = code_status.get(code, "양호")
        records.append({
            "영역": domain, "진단 유형": "AWS" if domain == "클라우드" else "WEB", "대상": target,
            "분류": category, "항목코드": code, "항목명": title,
            "중요도": severity or "미표기", "최초 진단 결과": status,
            "이행 점검 결과": "",
            "판정 근거": ("취약 목록에 있음" if status in ("취약", "부분조치") else "보고서의 판정" if code in code_status
                     else "취약 목록에 없음 (양호로 간주)"),
            "보고서": name,
        })
    if not records:
        raise ValueError(f"점검 항목을 찾을 수 없습니다: {name}")
    unknown_codes = set(code_status) - {row["항목코드"] for row in records}
    if unknown_codes:
        raise ValueError(f"취약 목록 코드가 점검 항목 표에 없습니다: {name}: {', '.join(sorted(unknown_codes))}")
    return records


def _read_one(name: str, report_type: str, contents: bytes) -> list[dict]:
    """보고서 한 개를 읽는다. 결과는 단계와 상관없이 '최초 진단 결과' 열에 담긴다."""
    source = BytesIO(contents)
    if report_type.startswith("Infra/"):
        if not name.lower().endswith(".xlsx"):
            raise ValueError(f"인프라 보고서는 .xlsx 파일이어야 합니다: {name}")
        return _infra_rows(source, report_type.split("/", 1)[1], name)
    if not name.lower().endswith(".docx"):
        raise ValueError(f"클라우드와 WEB 보고서는 .docx 파일이어야 합니다: {name}")
    if report_type == "Cloud/AWS":
        return _word_rows(source, name, "클라우드", "AWS")
    return _word_rows(source, name, "웹", report_type.split("/", 1)[1])


def _merge_phase(first: pd.DataFrame, other: pd.DataFrame, phase: str) -> pd.DataFrame:
    """이행점검 보고서의 결과를 최초 진단 행에 붙인다.

    같은 (영역, 대상, 항목코드) 끼리 짝을 짓는다. 이행점검 보고서에 없는 항목은 빈칸으로 남기고,
    core.normalize 가 최초 결과 승계 / 미점검으로 처리한다.
    """
    result_col, report_col = PHASE_COLS[phase]
    other = (other.rename(columns={"최초 진단 결과": "_result", "보고서": report_col})
                  [MERGE_KEYS + ["_result", report_col]]
                  .drop_duplicates(MERGE_KEYS, keep="last"))
    merged = first.merge(other, on=MERGE_KEYS, how="left")
    merged[result_col] = merged["_result"].fillna("")
    merged[report_col] = merged[report_col].fillna("")
    return merged.drop(columns=["_result"])


def load_uploaded_reports(files: tuple[tuple[str, str, str, bytes], ...]) -> pd.DataFrame:
    """업로드한 (파일명, 보고서 유형, 보고서 단계, 내용) 묶음을 읽는다.

    - 최초 진단 보고서 → 행 자체를 만든다 ('최초 진단 결과').
    - 이행점검 보고서 → 같은 유형의 최초 진단 행에 '이행 점검 결과'로 합친다.
    (AI 진단 보고서는 load_ai_reports 로 따로 읽는다)
    """
    buckets: dict[str, dict[str, list[dict]]] = {PHASE_FIRST: {}, PHASE_AFTER: {}}
    for name, report_type, phase, contents in files:
        if report_type not in REPORT_TYPES:
            raise ValueError(f"지원하지 않는 보고서 유형입니다: {report_type}")
        if phase not in buckets:
            raise ValueError(f"지원하지 않는 보고서 단계입니다: {phase}")
        if report_type in buckets[phase]:
            raise ValueError(f"같은 유형의 {phase} 보고서가 두 개 있습니다: {report_type}")
        buckets[phase][report_type] = _read_one(name, report_type, contents)

    first_records = buckets[PHASE_FIRST]
    for phase in (PHASE_AFTER,):
        orphan = sorted(set(buckets[phase]) - set(first_records))
        if orphan:
            raise ValueError(f"{phase} 보고서와 짝이 되는 최초 진단 결과보고서가 없습니다: " + ", ".join(orphan))
    if not first_records:
        raise ValueError("최초 진단 결과보고서를 한 개 이상 업로드하세요.")

    frames = []
    for report_type, records in first_records.items():
        first = pd.DataFrame.from_records(records)
        for phase in (PHASE_AFTER,):
            result_col, report_col = PHASE_COLS[phase]
            if report_type not in buckets[phase]:
                first[result_col] = first.get(result_col, "")
                first[report_col] = ""
                continue
            other = pd.DataFrame.from_records(buckets[phase][report_type])
            matched = other.merge(first[MERGE_KEYS], on=MERGE_KEYS, how="inner")
            if matched.empty:
                raise ValueError(f"{phase} 보고서의 항목이 최초 진단 보고서와 하나도 맞지 않습니다: {report_type} "
                                 "(대상 이름·항목코드가 같은지 확인하세요)")
            first = _merge_phase(first, other, phase)
        frames.append(first)
    return pd.concat(frames, ignore_index=True)


def load_ai_reports(files: tuple[tuple[str, str, str, bytes], ...]) -> pd.DataFrame:
    """AI 진단 보고서 (파일명, 보고서 유형, AI 이름, 내용) 묶음을 읽는다.

    보고서 형식은 사람 결과보고서와 같다고 보고 같은 방법으로 읽는다.
    결과는 AI 하나당 여러 줄인 '긴 표' (영역, 대상, 항목코드, AI, AI 진단 결과, AI 보고서) 로 돌려준다.
    """
    frames, seen = [], set()
    for name, report_type, ai_name, contents in files:
        ai_name = ai_name.strip()
        if not ai_name:
            raise ValueError(f"AI 이름을 입력하세요: {name}")
        if (ai_name, report_type) in seen:
            raise ValueError(f"같은 AI 이름의 보고서가 두 개 있습니다: {ai_name} ({report_type})")
        seen.add((ai_name, report_type))
        rows = pd.DataFrame.from_records(_read_one(name, report_type, contents))
        rows = rows.rename(columns={"최초 진단 결과": "AI 진단 결과", "보고서": "AI 보고서"})
        rows["AI"] = ai_name
        if report_type == AI_DEFAULT_TYPE:
            other_codes = AI_OTHER_CODES.get(re.sub(r"[^a-z]", "", ai_name.lower()), set())
            rows.loc[rows["항목코드"].isin(other_codes), "AI 진단 결과"] = "기타"
        frames.append(rows[MERGE_KEYS + [c for c in ["분류", "항목명", "중요도"] if c in rows.columns] + ["AI", "AI 진단 결과", "AI 보고서"]].drop_duplicates(MERGE_KEYS + ["AI"]))
    if not frames:
        return pd.DataFrame(columns=MERGE_KEYS + ["AI", "AI 진단 결과", "AI 보고서"])
    return pd.concat(frames, ignore_index=True)
