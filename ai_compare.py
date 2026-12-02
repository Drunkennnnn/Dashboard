"""직접 만든 AI 진단 툴의 WEB 결과를 수동 진단 결과와 맞춰 보는 모듈.

AI 툴은 WEB만 진단하므로 Cloud·Infra는 여기서 다루지 않는다.
"""

from __future__ import annotations

import re
from html import escape
from pathlib import Path

import pandas as pd


SAMPLE_FILE = "ai_web_results.sample.csv"

# 업로드 파일의 열 이름이 조금 달라도 읽히도록 둔 매핑. 키가 대시보드에서 쓰는 이름이다.
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "site": ("site", "사이트", "대상", "도메인", "서비스명", "target", "url"),
    "item_code": ("itemcode", "항목코드", "코드", "code", "id"),
    "item_name": ("itemname", "항목명", "진단항목", "name", "title"),
    "ai_result": ("airesult", "ai판정", "판정", "결과", "result", "verdict"),
    "ai_evidence": ("aievidence", "ai근거", "ai판정근거", "판정근거", "근거", "evidence", "detail", "비고"),
}
REQUIRED_KEYS = ("site", "item_code", "ai_result")

RESULT_ALIASES: dict[str, tuple[str, ...]] = {
    "취약": ("취약", "vulnerable", "vuln", "fail", "failed", "bad", "true", "y", "yes"),
    "양호": ("양호", "good", "pass", "passed", "safe", "ok", "false", "n", "no"),
    "N/A": ("n/a", "na", "해당없음", "미해당", "제외", "none", "-"),
}

STATUS_MATCH = "일치"
STATUS_AI_ONLY = "AI만 취약"
STATUS_MANUAL_ONLY = "수동만 취약"
STATUS_OTHER = "기타 불일치"
STATUS_NO_AI = "비교 불가 (AI 결과 없음)"
STATUS_NO_MANUAL = "비교 불가 (수동 결과 없음)"
STATUS_ORDER = (STATUS_MATCH, STATUS_AI_ONLY, STATUS_MANUAL_ONLY, STATUS_OTHER,
                STATUS_NO_AI, STATUS_NO_MANUAL)
COMPARABLE = (STATUS_MATCH, STATUS_AI_ONLY, STATUS_MANUAL_ONLY, STATUS_OTHER)
MISMATCH = (STATUS_AI_ONLY, STATUS_MANUAL_ONLY, STATUS_OTHER)

RESULT_COLORS = {"취약": "#bf3b2b", "양호": "#6f9953", "N/A": "#8b7b6e", "": "#c6bcae"}


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _key(text: object) -> str:
    return re.sub(r"[\s_\-·.]+", "", str(text or "")).lower()


def _result(value: object) -> str:
    text = _key(value)
    if not text:
        return ""
    for name, aliases in RESULT_ALIASES.items():
        if text in {_key(alias) for alias in aliases}:
            return name
    return str(value).strip()


def read_results(source, name: str) -> pd.DataFrame:
    """AI 진단 결과 파일을 사이트·항목코드·판정·근거로 정리한다."""
    if str(name).lower().endswith((".xlsx", ".xlsm")):
        table = pd.read_excel(source, dtype=str)
    else:
        table = pd.read_csv(source, comment="#", dtype=str)
    table = table.fillna("")
    found: dict[str, str] = {}
    for key, aliases in COLUMN_ALIASES.items():
        wanted = {_key(key), *(_key(alias) for alias in aliases)}
        match = next((column for column in table.columns if _key(column) in wanted), None)
        if match is not None and match not in found.values():
            found[key] = match
    missing = [key for key in REQUIRED_KEYS if key not in found]
    if missing:
        raise ValueError("AI 결과 파일에서 필요한 열을 찾지 못했습니다: "
                         + ", ".join(missing)
                         + " (기본 열 이름: site, item_code, item_name, ai_result, ai_evidence)")

    out = pd.DataFrame({
        "사이트": table[found["site"]].astype(str).str.strip(),
        "항목코드": table[found["item_code"]].astype(str).str.strip().str.upper(),
        "항목명": table[found["item_name"]].astype(str).str.strip() if "item_name" in found else "",
        "AI 판정": table[found["ai_result"]].map(_result),
        "AI 판정 근거": table[found["ai_evidence"]].astype(str).str.strip() if "ai_evidence" in found else "",
    })
    out = out[(out["항목코드"] != "") & (out["사이트"] != "")].reset_index(drop=True)
    if out.empty:
        raise ValueError("AI 결과 파일에서 읽을 수 있는 행이 없습니다.")
    return out


def sample_path(base: Path) -> Path:
    return base / "data" / SAMPLE_FILE


def _resolve_sites(ai_sites: list[str], manual_sites: list[str]) -> dict[str, str]:
    """AI 파일의 사이트 표기를 수동 결과의 대상 이름에 맞춘다."""
    mapping = {}
    for site in ai_sites:
        key = _key(re.sub(r"\(.*?\)", "", site))
        match = next((name for name in manual_sites if _key(name) == key), None)
        if match is None:
            match = next((name for name in manual_sites
                          if _key(name) and (_key(name) in key or key in _key(name))), None)
        mapping[site] = match or site
    return mapping


def _status(manual: str, ai: str) -> str:
    if not ai:
        return STATUS_NO_AI
    if not manual:
        return STATUS_NO_MANUAL
    if manual == ai:
        return STATUS_MATCH
    if ai == "취약":
        return STATUS_AI_ONLY
    if manual == "취약":
        return STATUS_MANUAL_ONLY
    return STATUS_OTHER


def compare(manual_web: pd.DataFrame, ai: pd.DataFrame) -> pd.DataFrame:
    """수동 WEB 결과와 AI 결과를 사이트 + 항목코드로 맞춘다. 한쪽만 있는 항목도 남긴다."""
    manual = pd.DataFrame({
        "사이트": manual_web["대상"].astype(str).str.strip(),
        "항목코드": manual_web["항목코드"].astype(str).str.strip().str.upper(),
        "항목명": manual_web["항목명"].astype(str).str.strip(),
        "수동 판정": manual_web["최초 진단 결과"].astype(str).str.strip(),
        "수동 판정 근거": (manual_web["판정 근거"].astype(str).str.strip()
                     if "판정 근거" in manual_web.columns else ""),
        "이행 점검 결과": manual_web.get("이행 점검 결과", pd.Series("", index=manual_web.index)),
    })
    sites = _resolve_sites(sorted(ai["사이트"].unique()), list(dict.fromkeys(manual["사이트"])))
    ai = ai.assign(사이트=ai["사이트"].map(sites))

    merged = manual.merge(ai, on=["사이트", "항목코드"], how="outer", suffixes=("", "_ai"))
    merged["항목명"] = merged["항목명"].fillna("").mask(lambda s: s == "", merged["항목명_ai"]).fillna("")
    for column in ("수동 판정", "수동 판정 근거", "AI 판정", "AI 판정 근거", "이행 점검 결과"):
        merged[column] = merged[column].fillna("") if column in merged else ""
    merged["비교 상태"] = [_status(m, a) for m, a in zip(merged["수동 판정"], merged["AI 판정"])]
    order = {name: index for index, name in enumerate(STATUS_ORDER)}
    merged["_o"] = merged["비교 상태"].map(order).fillna(99)
    merged = merged.sort_values(["_o", "사이트", "항목코드"]).drop(columns=["_o", "항목명_ai"])
    return merged[["사이트", "항목코드", "항목명", "수동 판정", "수동 판정 근거",
                   "AI 판정", "AI 판정 근거", "이행 점검 결과", "비교 상태"]].reset_index(drop=True)


def summary(comparison: pd.DataFrame) -> dict[str, int]:
    counts = comparison["비교 상태"].value_counts()
    comparable = int(sum(counts.get(name, 0) for name in COMPARABLE))
    return {
        "비교 항목": comparable,
        "일치": int(counts.get(STATUS_MATCH, 0)),
        "AI만 취약": int(counts.get(STATUS_AI_ONLY, 0)),
        "수동만 취약": int(counts.get(STATUS_MANUAL_ONLY, 0)),
        "기타 불일치": int(counts.get(STATUS_OTHER, 0)),
        "비교 불가": int(counts.get(STATUS_NO_AI, 0) + counts.get(STATUS_NO_MANUAL, 0)),
    }


def _chip(label: str, result: str) -> str:
    shown = result or "없음"
    color = RESULT_COLORS.get(result, "#8b7b6e")
    return (f'<span class="cmp-chip"><i>{_e(label)}</i>'
            f'<b style="--chip:{color}">{_e(shown)}</b></span>')


def grid_html(comparison: pd.DataFrame) -> str:
    """항목(행) × 사이트(열) 격자. 판정이 갈린 칸만 색으로 강조한다."""
    sites = list(dict.fromkeys(comparison["사이트"]))
    items: dict[str, str] = {}
    for code, name in zip(comparison["항목코드"], comparison["항목명"]):
        items.setdefault(code, name)
    cells = {(row["사이트"], row["항목코드"]): row for _, row in comparison.iterrows()}

    head = "".join(f"<th>{_e(site)}</th>" for site in sites)
    body = []
    for code, name in items.items():
        row = [f'<th class="cmp-item"><span class="cmp-code">{_e(code)}</span>'
               f'<span class="cmp-name">{_e(name)}</span></th>']
        for site in sites:
            found = cells.get((site, code))
            if found is None:
                row.append('<td class="cmp-empty">–</td>')
                continue
            status = found["비교 상태"]
            css = "cmp-diff" if status in MISMATCH else ("cmp-void" if status not in COMPARABLE else "")
            row.append(f'<td class="{css}">{_chip("수동", found["수동 판정"])}'
                       f'{_chip("AI", found["AI 판정"])}</td>')
        body.append("<tr>" + "".join(row) + "</tr>")

    return f"""
<style>
  #cmp-grid {{ font-family:"Pretendard Variable", Pretendard, -apple-system, "맑은 고딕",
               "Malgun Gothic", sans-serif; color:#3d2b1f; }}
  #cmp-grid .cmp-scroll {{ overflow:auto; max-height:560px; border:1px solid #e6ded2;
                           border-radius:12px; box-shadow:0 1px 2px rgba(61,43,31,.05); }}
  #cmp-grid table {{ border-collapse:separate; border-spacing:0; width:100%; min-width:640px;
                     background:#fffdf9; }}
  #cmp-grid th, #cmp-grid td {{ border-bottom:1px solid #ece4d8; border-right:1px solid #ece4d8;
                                padding:8px 11px; font-size:.87rem; text-align:center; }}
  #cmp-grid thead th {{ background:#80776e; color:#fff; font-weight:700; letter-spacing:-.01em;
                        position:sticky; top:0; z-index:2; }}
  #cmp-grid thead th:first-child {{ text-align:left; min-width:250px; left:0; z-index:3; }}
  #cmp-grid .cmp-item {{ text-align:left; background:#f8f4ef; font-weight:600;
                         position:sticky; left:0; z-index:1; }}
  #cmp-grid .cmp-code {{ display:inline-block; min-width:36px; font-weight:800; color:#8f6741;
                         letter-spacing:-.01em; }}
  #cmp-grid .cmp-name {{ color:#4d3c30; font-weight:500; }}
  #cmp-grid tbody tr:hover .cmp-item {{ background:#f2ebe1; }}
  #cmp-grid .cmp-chip {{ display:inline-flex; align-items:baseline; gap:4px; margin:0 6px; }}
  #cmp-grid .cmp-chip i {{ font-style:normal; font-size:.72rem; font-weight:600; color:#8b7b6e; }}
  #cmp-grid .cmp-chip b {{ color:var(--chip); font-weight:800; }}
  #cmp-grid td.cmp-diff {{ background:#fbeae7; box-shadow:inset 3px 0 0 #bf3b2b; }}
  #cmp-grid td.cmp-void {{ background:#f3eee6; }}
  #cmp-grid td.cmp-empty {{ background:#f3eee6; color:#b4a797; }}
  #cmp-grid .cmp-foot {{ color:#8b7b6e; font-size:.83rem; line-height:1.6; margin:10px 0 2px; }}
</style>
<section id="cmp-grid">
  <div class="cmp-scroll"><table>
    <thead><tr><th>진단 항목</th>{head}</tr></thead>
    <tbody>{''.join(body)}</tbody>
  </table></div>
  <p class="cmp-foot">붉은 칸은 수동과 AI 판정이 갈린 항목, 회색 칸은 한쪽에만 결과가 있어 비교할 수 없는 항목입니다.</p>
</section>
"""
