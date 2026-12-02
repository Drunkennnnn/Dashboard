"""취약점 진단 프로젝트 대시보드 (Streamlit).

실행:  streamlit run app.py
데이터: 결과보고서 폴더(.env REPORTS_PATH), 취약점진단_WBS.xlsx(.env WBS_PATH)
탭 순서는 최종 발표 흐름(1차 진단 → 이행점검 비교 → AI 진단 툴 비교)을 따른다.
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

import ai_compare
import core
import presentation_ui
import remediation
import report_data
import report_export
import wbs_ui

BASE = Path(__file__).parent
load_dotenv(BASE / ".env", override=False)
C_FIRST, C_AFTER = "#2a78d6", "#eb6834"           # 최초 진단 / 이행 점검
C_STATUS = {"조치 완료": "#0ca30c", "미조치": "#d03b3b", "미점검": "#898781"}
PHASES = ["최초 진단", "이행 점검"]
SHARED_GROUPS = ["다른 대상과 공통", "이 대상만"]
UPLOAD_TYPES = ["csv", "xlsx", "xlsm"]

st.set_page_config(page_title="취약점 진단 프로젝트 대시보드", page_icon="🛡️", layout="wide", initial_sidebar_state="collapsed")
presentation_ui.apply_theme()
presentation_ui.apply_chart_theme()


# ───────────────────────── 데이터 ─────────────────────────
@st.cache_data
def read_table(path_or_bytes, name: str) -> pd.DataFrame:
    if name.lower().endswith((".xlsx", ".xlsm")):
        return pd.read_excel(path_or_bytes)
    return pd.read_csv(path_or_bytes)


@st.cache_data
def read_reports(path: str, signature: tuple, config: tuple) -> pd.DataFrame:
    """Cache parsed results until a source report or a mapping file is saved again."""
    return report_data.load_reports(Path(path))


@st.cache_data
def read_url_findings(path: str, signature: tuple) -> dict[str, int]:
    """Count the vulnerable URLs the WEB report lists, shown beside the item counts."""
    return report_data.web_url_findings(report_data.web_report_paths(Path(path)))


@st.cache_data
def read_ai_sample(path: str, stamp: int) -> pd.DataFrame:
    return ai_compare.read_results(Path(path), Path(path).name)


def report_root() -> Path:
    configured = os.environ.get("REPORTS_PATH")
    path = Path(configured) if configured else BASE.parent / "산출물" / "보고서" / "결과 보고서"
    return path if path.is_absolute() else BASE / path


def load_findings() -> tuple[pd.DataFrame, bool, Path | None, tuple | None, dict]:
    """정규화 전 원본 행을 돌려준다. 이행점검을 붙인 뒤에 파생 열을 만든다."""
    up = st.sidebar.file_uploader("진단 결과 파일 (CSV / Excel)", type=UPLOAD_TYPES,
                                  help="필수 열: " + ", ".join(core.REQUIRED_COLS))
    root: Path | None = None
    signature: tuple | None = None
    if up is not None:
        raw, is_sample = read_table(up, up.name), False
    else:
        found = report_root()
        if found.is_dir():
            root = found
            signature = report_data.report_signature(root)
            raw = read_reports(str(root), signature, report_data.config_signature(BASE))
            is_sample = False
        else:
            raw, is_sample = read_table(BASE / "data" / "findings.csv", "findings.csv"), True
    raw, overrides = report_data.apply_overrides(raw, BASE)
    return raw, is_sample, root, signature, overrides


def load_ai_results() -> tuple[pd.DataFrame | None, bool, str]:
    """AI 진단 툴의 WEB 결과. 업로드가 없으면 예시 파일을 쓴다."""
    up = st.sidebar.file_uploader("AI 진단 결과 업로드 (CSV / Excel)", type=UPLOAD_TYPES, key="ai_upload",
                                  help="열: site, item_code, item_name, ai_result, ai_evidence")
    if up is not None:
        return ai_compare.read_results(up, up.name), False, up.name
    path = ai_compare.sample_path(BASE)
    if path.is_file():
        return read_ai_sample(str(path), path.stat().st_mtime_ns), True, path.name
    return None, False, ""


@st.cache_data
def read_remediation(paths: tuple[str, ...], signature: tuple, base_str: str) -> pd.DataFrame:
    return remediation.load([Path(path) for path in paths], Path(base_str))


def load_remediation(reports_root: Path | None) -> pd.DataFrame:
    """이행점검 결과. 보고서 폴더의 파일과 수동 입력 파일에 업로드를 더한다."""
    up = st.sidebar.file_uploader("이행점검 결과 업로드 (Word / Excel / CSV)",
                                  type=["docx", "xlsx", "xlsm", "csv"], key="fix_upload",
                                  help="항목코드와 이행 점검 결과가 있는 보고서, 또는 대상·항목코드·이행 점검 결과 표")
    paths = remediation.roots(reports_root, BASE)
    table = read_remediation(tuple(str(path) for path in paths),
                             remediation.signature(paths, BASE), str(BASE))
    if up is not None:
        rows = remediation.read_file(up, up.name)
        if rows:
            table = pd.concat([table, pd.DataFrame.from_records(rows, columns=list(remediation.COLUMNS))],
                              ignore_index=True)
    return table


@st.fragment(run_every="15s")
def watch_reports(root: Path, signature: tuple) -> None:
    """Refresh all result pages after the user saves a local source report."""
    try:
        if report_data.report_signature(root) != signature:
            st.rerun(scope="app")
    except (FileNotFoundError, OSError):
        # A report may briefly disappear while an editor replaces its saved file.
        pass


def get_api_key() -> str | None:
    """우선순위: .streamlit/secrets.toml → 환경 변수 → 사이드바 입력."""
    try:
        key = st.secrets["OPENAI_API_KEY"]
    except Exception:
        key = None
    return key or os.environ.get("OPENAI_API_KEY") or st.session_state.get("api_key_input") or None


def ask_openai(messages: list[dict], model: str, key: str) -> str:
    from openai import OpenAI  # 설치 안 된 환경에서도 나머지 탭은 뜨도록 여기서 import
    resp = OpenAI(api_key=key).chat.completions.create(model=model, messages=messages)
    return resp.choices[0].message.content or ""


# ───────────────────────── 사이드바 ─────────────────────────
st.sidebar.header("데이터")
try:
    raw_all, is_sample, reports_root, reports_signature, overrides = load_findings()
except Exception as e:  # 열 이름이 다르거나 파일이 깨진 경우
    st.error(f"데이터를 읽지 못했습니다: {e}")
    st.stop()

try:
    raw_all, fixes = remediation.apply(raw_all, load_remediation(reports_root))
    fix_error = ""
except Exception as e:
    fixes, fix_error = {"sources": [], "rows": 0, "applied": 0, "done": 0,
                        "conflicts": [], "unmatched": [], "ambiguous": []}, str(e)
df_all = core.normalize(raw_all)
if reports_root is not None and reports_signature is not None:
    watch_reports(reports_root, reports_signature)
    st.sidebar.caption("로컬 결과보고서 연동 · 저장 후 약 15초 이내 갱신 · 원본 읽기 전용")

try:
    ai_results, ai_is_sample, ai_source = load_ai_results()
    ai_error = ""
except Exception as e:
    ai_results, ai_is_sample, ai_source, ai_error = None, False, "", str(e)

st.sidebar.header("필터")
all_kinds = core.group_order(df_all)
sel_kinds = st.sidebar.multiselect("진단 유형", all_kinds, default=all_kinds)
df = df_all[df_all["진단 유형"].isin(sel_kinds)]

with st.sidebar.expander("등급 기준 설정 (선택)", expanded=False):
    weighted = st.toggle("중요도 가중 적용", value=False,
                         help="끄면 단순 양호율 = 양호 ÷ (양호 + 취약), N/A 제외. 켜면 중요도와 유형 가중치를 반영합니다.")
    sev_defaults = dict(zip(core.SEVERITY_ORDER, (3.0, 2.0, 1.0)))
    if weighted:
        st.caption("항목 중요도 가중치")
        sev_w = {s: st.number_input(f"중요도 {s}", 0.0, 10.0, v, 0.5, key=f"sev_{s}")
                 for s, v in sev_defaults.items()}
        st.caption("진단 유형 가중치")
        group_w = {k: st.number_input(k, 0.0, 10.0, 1.0, 0.5, key=f"kind_{k}") for k in all_kinds}
    else:
        sev_w, group_w = sev_defaults, {k: 1.0 for k in all_kinds}

st.sidebar.header("AI 설정")
if not get_api_key():
    st.sidebar.text_input("OpenAI API 키", type="password", key="api_key_input",
                          help="secrets.toml 또는 환경 변수 OPENAI_API_KEY로 넣어 두면 이 칸은 사라집니다.")
model = st.sidebar.text_input("모델", os.environ.get("OPENAI_MODEL", "gpt-4o-mini"))

# ───────────────────────── 본문 ─────────────────────────
if is_sample:
    st.sidebar.caption("현재 예시 데이터입니다. 실제 결과 파일을 업로드해 수치를 확인하세요.")
if df.empty:
    st.info("선택한 진단 유형에 데이터가 없습니다.")
    st.stop()

RATE_LABEL = core.rate_label(weighted)
BASE_FIRST, BASE_AFTER = core.BASE_RATE_COLS["최초"], core.BASE_RATE_COLS["이행 후"]


# 어떤 기준으로 계산한 화면인지 모든 페이지 제목 아래에 배지로 알린다.
presentation_ui.set_badges(
    ([("예시 데이터", "alert")] if is_sample else [])
    + ([("가중 적용", "warn")] if weighted else [])
    + ([("N/A 미반영", "warn")] if not overrides["na_applied"] else []))


url_findings: dict[str, int] = {}
if reports_root is not None and reports_signature is not None:
    try:
        url_findings = read_url_findings(str(reports_root), reports_signature)
    except Exception:
        url_findings = {}

comparison = None
if ai_results is not None and not df[df["영역"] == "웹"].empty:
    try:
        comparison = ai_compare.compare(df[df["영역"] == "웹"], ai_results)
    except Exception as e:
        ai_error = ai_error or str(e)

KINDS = [k for k in all_kinds if k in set(df["진단 유형"])]
type_sum = core.summarize(df, "진단 유형", sev_w, weighted, order=KINDS)
tgt_sum = core.summarize(df, "대상", sev_w, weighted)
tab_summary, tab_type, tab_fix, tab_items, tab_export, tab_extra = st.tabs(
    ["요약", "유형·대상별", "조치 우선순위", "항목 상세", "보고서 내려받기", "부가 기능"])
ext_review, ext_ai_web, ext_plan = tab_extra.tabs(["AI 총평", "수동 vs AI (WEB)", "일정 (WBS)"])

# ── 요약 ──
GLOSSARY_MD = """
- **최초 취약**: 1차 진단에서 취약으로 나온 항목 수입니다.
- **조치 완료**: 이행점검에서 양호로 확인된 항목입니다.
- **남은 취약**: 이행점검에서도 취약(미조치)이거나 아직 이행점검 전(미점검)인 항목입니다.
- **조치율**: 조치 완료 ÷ 최초 취약입니다.
- **양호율**: 양호 ÷ (양호 + 취약)입니다. N/A는 뺍니다. '중요도 가중 적용'을 켜면 중요도와 유형 가중치를 반영합니다.
- **N/A**: 해당 없는 항목이라 양호율 계산에서 뺍니다.
- **중요도**: 보고서에 적힌 상·중·하 등급입니다.
- **영향 대상**: 같은 항목이 걸린 서버나 사이트 수입니다.
- **우선순위 점수**: 중요도 가중치 × 영향 대상 수입니다. 클수록 먼저 고칩니다.
"""

with tab_summary:
    presentation_ui.page_heading("진단 결과 요약", "지금 남은 취약과 가장 먼저 고칠 항목을 한눈에 봅니다.")
    first_total = int((df["최초 진단 결과"] == "취약").sum())
    done_total = int((df["조치 상태"] == "조치 완료").sum())
    left_total = int(df["조치 상태"].isin(core.REMAINING_STATUS).sum())
    k = st.columns(4)
    k[0].metric("최초 취약", f"{first_total:,}건", help="1차 진단에서 취약으로 나온 항목 수")
    k[1].metric("남은 취약", f"{left_total:,}건", help="이행점검에서도 취약이거나 아직 점검 전인 항목 수")
    k[2].metric("조치율", f"{done_total / first_total * 100:.1f}%" if first_total else "-",
                help="조치 완료 ÷ 최초 취약")
    k[3].metric("조치 완료", f"{done_total:,}건", help="이행점검에서 양호로 확인된 항목 수")

    st.subheader("영역별 상태")
    for domain in [d for d in core.DOMAIN_ORDER if d in set(df["영역"])]:
        part = df[df["영역"] == domain]
        f_v = int((part["최초 진단 결과"] == "취약").sum())
        d_v = int((part["조치 상태"] == "조치 완료").sum())
        l_v = int(part["조치 상태"].isin(core.REMAINING_STATUS).sum())
        rate_text = f"조치율 {d_v / f_v * 100:.0f}%" if f_v else "최초 취약 없음"
        st.markdown(f"- **{domain}**: 최초 취약 {f_v:,}건 → 남은 취약 {l_v:,}건 · {rate_text}")

    st.subheader("가장 시급한 항목 5개")
    st.caption("중요도가 높고 여러 대상에 걸친 항목부터입니다. 전체 순서는 '조치 우선순위'에서 봅니다.")
    top = core.priority(df, sev_w).head(5)
    if top.empty:
        st.success("남은 취약 항목이 없습니다.")
    else:
        st.dataframe(top[["진단 유형", "항목코드", "항목명", "중요도", "영향 대상", "잔여 건수", "우선순위 점수"]],
                     hide_index=True, width="stretch")
    with st.expander("용어 설명"):
        st.markdown(GLOSSARY_MD)

# ── 1차 진단과 이행점검 비교 (종합 + 유형 하나씩) ──
def change_kpis(row: pd.Series) -> None:
    """한 묶음의 조치 현황과 등급 변화를 지표 한 줄로 보여 준다."""
    first_v, done = int(row["최초 취약"]), int(row["조치 완료"])
    left_v = int(row["미조치"]) + int(row["미점검"])
    gap = None
    if pd.notna(row[BASE_FIRST]) and pd.notna(row[BASE_AFTER]):
        gap = f"{row[BASE_AFTER] - row[BASE_FIRST]:+.1f}%p"
    k = st.columns(5)
    k[0].metric("최초 취약", f"{first_v:,}", f"진단 항목 {int(row['진단 항목']):,}건 중", delta_color="off")
    k[1].metric("조치 완료", f"{done:,}", help="이행점검에서 양호로 바뀐 항목")
    k[2].metric("잔여 취약", f"{left_v:,}", f"미조치 {int(row['미조치'])} · 미점검 {int(row['미점검'])}",
                delta_color="off")
    k[3].metric("조치율", f"{done / first_v * 100:.1f}%" if first_v else "-")
    k[4].metric("등급", f"{row['최초 등급']} → {row['이행 후 등급']}", gap)


def status_chart(summary: pd.DataFrame) -> None:
    """대상별 조치 상태 누적 막대."""
    long = summary.melt("대상", core.STATUS_ORDER, "조치 상태", "건수")
    long["순서"] = long["조치 상태"].map({s: i for i, s in enumerate(core.STATUS_ORDER)})
    st.altair_chart(alt.Chart(long).mark_bar(stroke="white", strokeWidth=1).encode(
        y=alt.Y("대상:N", sort=list(summary["대상"]), title=None),
        x=alt.X("건수:Q", title="최초 취약 항목 수", axis=alt.Axis(format="d", tickMinStep=1)),
        color=alt.Color("조치 상태:N", title=None,
                        scale=alt.Scale(domain=core.STATUS_ORDER,
                                        range=[C_STATUS[s] for s in core.STATUS_ORDER]),
                        legend=alt.Legend(orient="top")),
        order="순서:Q", tooltip=["대상", "조치 상태", "건수"]))


def phase_chart(frame: pd.DataFrame, value: str, title: str, percent: bool = False) -> None:
    """유형별 최초 → 이행 점검 비교 막대."""
    long = pd.concat([
        frame.assign(단계="최초 진단", 값=frame[value[0]]),
        frame.assign(단계="이행 점검", 값=frame[value[1]]),
    ])[["진단 유형", "단계", "값"]].round(1)
    y = alt.Y("값:Q", title=title, scale=alt.Scale(domain=[0, 100])) if percent \
        else alt.Y("값:Q", title=title)
    base = alt.Chart(long).encode(
        x=alt.X("진단 유형:N", sort=KINDS, title=None, axis=alt.Axis(labelAngle=-25, labelLimit=110)),
        xOffset=alt.XOffset("단계:N", sort=PHASES), y=y,
        tooltip=["진단 유형", "단계", "값"])
    bars = base.mark_bar(cornerRadiusEnd=4).encode(
        color=alt.Color("단계:N", sort=PHASES, title=None,
                        scale=alt.Scale(domain=PHASES, range=[C_FIRST, C_AFTER]),
                        legend=alt.Legend(orient="top")))
    if percent:
        lines = pd.DataFrame({"기준": [core.GRADE_A, core.GRADE_B], "라벨": ["A 기준 80%", "B 기준 50%"]})
        rule = alt.Chart(lines).mark_rule(strokeDash=[4, 4], color="#52514e").encode(y="기준:Q")
        label = alt.Chart(lines).mark_text(align="right", dx=-4, dy=-6, color="#52514e").encode(
            y="기준:Q", x=alt.value("width"), text="라벨:N")
        st.altair_chart(bars + rule + label)
    else:
        st.altair_chart(bars + base.mark_text(dy=-8).encode(text="값:Q"))


def rate_chart(row: pd.Series) -> None:
    """한 묶음의 양호율이 최초 → 이행 점검으로 어떻게 움직였는지."""
    frame = pd.DataFrame({"단계": PHASES,
                          "양호율": [row.get(BASE_FIRST), row.get(BASE_AFTER)]}).dropna().round(1)
    if frame.empty:
        st.caption("양호·취약 항목이 없어 양호율을 낼 수 없습니다.")
        return
    bars = alt.Chart(frame).mark_bar(cornerRadiusEnd=4, size=70).encode(
        x=alt.X("단계:N", sort=PHASES, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("양호율:Q", title=RATE_LABEL, scale=alt.Scale(domain=[0, 100])),
        color=alt.Color("단계:N", sort=PHASES, title=None, legend=None,
                        scale=alt.Scale(domain=PHASES, range=[C_FIRST, C_AFTER])),
        tooltip=["단계", "양호율"])
    text = alt.Chart(frame).mark_text(dy=-9, fontWeight=700).encode(
        x=alt.X("단계:N", sort=PHASES), y="양호율:Q", text="양호율:Q")
    lines = pd.DataFrame({"기준": [core.GRADE_A, core.GRADE_B], "라벨": ["A 기준 80%", "B 기준 50%"]})
    rule = alt.Chart(lines).mark_rule(strokeDash=[4, 4], color="#52514e").encode(y="기준:Q")
    label = alt.Chart(lines).mark_text(align="right", dx=-4, dy=-6, color="#52514e").encode(
        y="기준:Q", x=alt.value("width"), text="라벨:N")
    st.altair_chart(bars + text + rule + label)


def _breakdown_column(group: pd.DataFrame) -> str:
    """값이 두 가지 이상인 열만 쪼갤 가치가 있다. 없으면 항목코드로 떨어진다."""
    for column in ("분류", "중요도"):
        if column in group.columns and group[column].astype(str).str.strip().nunique() > 1:
            return column
    return "항목코드"


def breakdown_chart(group: pd.DataFrame, title: str, limit: int = 15) -> None:
    """한 묶음 안에서 어디에 취약이 몰려 있는지 가로 막대로."""
    if group.empty:
        st.caption("표시할 항목이 없습니다.")
        return
    column = _breakdown_column(group)
    data = group.copy()
    data[column] = data[column].fillna("미분류").astype(str).str.strip().replace("", "미분류")
    counts = (data.groupby(column).size().reset_index(name="건수")
              .sort_values("건수", ascending=False).head(limit))
    st.altair_chart(alt.Chart(counts).mark_bar(cornerRadiusEnd=3, color="#8a6a50").encode(
        y=alt.Y(f"{column}:N", sort=counts[column].tolist(), title=None,
                axis=alt.Axis(labelLimit=220)),
        x=alt.X("건수:Q", title=title, axis=alt.Axis(format="d", tickMinStep=1)),
        tooltip=[column, "건수"]))


with tab_type:
    presentation_ui.page_heading("유형·대상별 현황", "진단 유형을 고르면 최초 진단부터 이행점검까지의 변화를 보여 줍니다.")
    if fix_error:
        st.warning(f"이행점검 결과를 읽지 못했습니다: {fix_error}")
    if fixes["sources"]:
        st.caption("이행점검 출처: " + " · ".join(fixes["sources"])
                   + f" · {fixes['applied']}개 항목 반영 (조치 완료 {fixes['done']}건)")
    else:
        st.caption("이행점검 결과 파일이 아직 없어 최초 취약 항목이 모두 ‘미점검’입니다. "
                   "사이드바에 올리거나 결과보고서 폴더에 넣으면(.env의 REMEDIATION_PATH로도 지정 가능) 바로 반영됩니다.")
    mismatch = len(fixes["conflicts"]) + len(fixes["unmatched"]) + len(fixes["ambiguous"])

    type_pick = st.selectbox("진단 유형", ["종합"] + KINDS, key="type_pick")
    if type_pick == "종합":
        total = type_sum[["진단 항목", "최초 취약", "조치 완료", "미조치", "미점검"]].sum()
        o_first = core.overall(df, type_sum, "최초", group_w, weighted)
        o_after = core.overall(df, type_sum, "이행 후", group_w, weighted)
        change_kpis(pd.Series({
            "진단 항목": total["진단 항목"], "최초 취약": total["최초 취약"],
            "조치 완료": total["조치 완료"], "미조치": total["미조치"], "미점검": total["미점검"],
            "최초 등급": core.grade(o_first), "이행 후 등급": core.grade(o_after),
            BASE_FIRST: o_first, BASE_AFTER: o_after}))
        st.caption(f"등급표: A 양호 80% 이상 / B 보통 50~80% 미만 / C 취약 50% 미만. "
                   f"현재 기준은 {'중요도 가중 양호율' if weighted else '단순 양호율'} "
                   f"= 양호 ÷ (양호 + 취약), N/A 제외입니다. 기준은 사이드바 '등급 기준 설정'에서 바꿉니다.")

        st.subheader("진단 유형별 취약 건수: 최초 진단 → 이행 점검")
        counts = type_sum.assign(잔여=type_sum["미조치"] + type_sum["미점검"])
        phase_chart(counts, ("최초 취약", "잔여"), "취약 건수")
        st.caption("이행 점검 막대는 미조치 + 미점검(아직 점검 전) 건수입니다.")

        st.subheader(f"진단 유형별 {RATE_LABEL.removesuffix('(%)')}: 최초 진단 → 이행 점검")
        phase_chart(type_sum, (BASE_FIRST, BASE_AFTER), RATE_LABEL, percent=True)

        st.subheader("대상별 현황")
        st.dataframe(tgt_sum[["대상", "진단 항목", "최초 취약", "조치 완료",
                              "미조치", "미점검", "조치율(%)", "최초 등급", "이행 후 등급"]],
                     hide_index=True, width="stretch")
        with st.expander("1차 진단 상세 (종합)"):
            presentation_ui.render_overview(df)
    else:
        rows = type_sum[type_sum["진단 유형"] == type_pick]
        if rows.empty:
            st.info(f"{type_pick} 데이터가 없습니다.")
        else:
            group = df[df["진단 유형"] == type_pick]
            change_kpis(rows.iloc[0])
            if type_pick in url_findings:
                st.caption(f"보고서가 적은 이 사이트의 취약 URL은 {url_findings[type_pick]}건입니다. "
                           "위 수치는 진단 항목 단위입니다.")

            left, right = st.columns(2, gap="large")
            with left:
                st.subheader("대상별 조치 상태")
                status_chart(core.summarize(group, "대상", sev_w, weighted))
            with right:
                st.subheader("양호율 변화")
                rate_chart(rows.iloc[0])

            remaining = group[group["조치 상태"].isin(core.REMAINING_STATUS)]
            if not remaining.empty:
                st.subheader("남은 취약이 몰린 곳")
                breakdown_chart(remaining, "잔여 취약 건수")

            st.subheader("최초 취약 항목")
            vulnerable = group[group["최초 진단 결과"] == "취약"]
            if vulnerable.empty:
                st.success("최초 진단에서 취약으로 나온 항목이 없습니다.")
            else:
                shown = vulnerable[["대상", "항목코드", "항목명", "중요도",
                                    "이행 점검 결과", "조치 상태"]].sort_values(["대상", "항목코드"])
                st.caption(f"{len(shown)}건 · 이행 점검 결과가 비어 있으면 아직 점검 전입니다.")
                st.dataframe(shown, hide_index=True, width="stretch",
                             height=min(420, 56 + 35 * len(shown)))
            with st.expander("1차 진단 상세 차트"):
                presentation_ui.render_type(df, type_pick)

    with st.expander("진단 대상 상세 (1차 결과)"):
        targets = list(df.groupby(["진단 유형", "대상"], sort=False))
        target_index = st.selectbox("진단 대상", range(len(targets)),
                                    format_func=lambda index: f"{targets[index][0][0]} · {targets[index][0][1]}",
                                    key="target_pick")
        presentation_ui.render_target_detail(targets[target_index][1])

    if mismatch:
        with st.expander(f"이행점검 문서와 1차 결과가 어긋난 항목 {mismatch}건"):
            if fixes["conflicts"]:
                st.subheader(f"1차 판정이 다른 항목 {len(fixes['conflicts'])}건")
                st.caption("이행점검 문서는 취약이라고 적었지만 1차 결과보고서에는 그렇지 않은 항목입니다. "
                           "두 문서 중 어느 쪽이 맞는지 확인이 필요합니다. 대시보드는 1차 보고서를 그대로 둡니다.")
                st.dataframe(pd.DataFrame(fixes["conflicts"],
                                          columns=["대상", "항목코드", "이행점검 문서의 최초 판정",
                                                   "1차 보고서 판정", "출처"]),
                             hide_index=True, width="stretch")
            if fixes["unmatched"]:
                st.subheader(f"1차 결과에 없는 항목 {len(fixes['unmatched'])}건")
                st.dataframe(pd.DataFrame(fixes["unmatched"], columns=["대상", "항목코드", "출처"]),
                             hide_index=True, width="stretch")
            if fixes["ambiguous"]:
                st.subheader(f"대상을 알 수 없는 항목 {len(fixes['ambiguous'])}건")
                st.caption("대상을 적지 않아 여러 대상에 걸치는 항목코드입니다. 대상 열을 채우면 반영됩니다.")
                st.dataframe(pd.DataFrame(fixes["ambiguous"], columns=["항목코드", "해당 대상 수", "출처"]),
                             hide_index=True, width="stretch")

# ── 조치 우선순위 (종합 + 유형 하나씩) ──
def priority_table(frame: pd.DataFrame, key: str) -> None:
    view = frame.reset_index(drop=True)
    view.insert(0, "순위", view.index + 1)
    st.caption(f"{len(view)}종 · 잔여 {int(view['잔여 건수'].sum()):,}건 · "
               "우선순위 점수 = 중요도 가중치 × 영향 대상 수")
    st.dataframe(view, hide_index=True, height=min(420, 56 + 35 * len(view)), width="stretch")
    st.download_button("CSV로 내려받기", view.to_csv(index=False).encode("utf-8-sig"),
                       f"조치우선순위_{key}.csv", "text/csv", key=f"fix_dl_{key}")


with tab_fix:
    presentation_ui.page_heading(
        "조치 우선순위",
        "같은 설정 문제가 여러 대상에 걸쳐 있습니다. 항목으로 묶어 한 번에 고칠 순서를 봅니다.")
    plan = core.priority(df, sev_w)
    if plan.empty:
        st.success("남은 취약 항목이 없습니다.")
    else:
        left_rows = df[df["조치 상태"].isin(core.REMAINING_STATUS)]
        plan_kinds = [k for k in KINDS if k in set(left_rows["진단 유형"])]
        fix_pick = st.selectbox("진단 유형", ["종합"] + plan_kinds, key="fix_pick")

        if fix_pick == "종합":
            left_total = int(plan["잔여 건수"].sum())
            shared = plan[plan["영향 대상"] > 1]
            shared_count = int(shared["잔여 건수"].sum())
            high = int(plan[plan["중요도"] == "상"]["잔여 건수"].sum())
            k = st.columns(4)
            k[0].metric("잔여 취약", f"{left_total:,}", f"서로 다른 항목 {len(plan)}종", delta_color="off")
            k[1].metric("여러 대상 공통 항목", f"{len(shared)}종", f"전체 {len(plan)}종 중", delta_color="off")
            k[2].metric("공통 항목이 차지하는 건수", f"{shared_count:,}",
                        f"잔여의 {shared_count / left_total * 100:.0f}%" if left_total else "-",
                        delta_color="off", help="여러 대상에 걸친 항목은 설정 하나로 여러 건을 함께 고칠 수 있습니다.")
            k[3].metric("중요도 상 잔여", f"{high:,}", help="가장 먼저 처리해야 할 항목")

            st.subheader("대상별 잔여 취약: 한 번에 고칠 수 있는 것과 아닌 것")
            shared_codes = set(shared["항목코드"])
            rest = df[df["조치 상태"].isin(core.REMAINING_STATUS)].copy()
            rest["묶음"] = rest["항목코드"].isin(shared_codes).map(
                {True: SHARED_GROUPS[0], False: SHARED_GROUPS[1]})
            counts = rest.groupby(["대상", "묶음"], sort=False).size().reset_index(name="건수")
            order = rest.groupby("대상").size().sort_values(ascending=False).index.tolist()
            st.altair_chart(alt.Chart(counts).mark_bar(stroke="white", strokeWidth=1).encode(
                y=alt.Y("대상:N", sort=order, title=None),
                x=alt.X("건수:Q", title="잔여 취약 건수", axis=alt.Axis(format="d", tickMinStep=1)),
                color=alt.Color("묶음:N", title=None, sort=SHARED_GROUPS,
                                scale=alt.Scale(domain=SHARED_GROUPS, range=["#8a6a50", "#cdb79b"]),
                                legend=alt.Legend(orient="top")),
                order=alt.Order("묶음:N"), tooltip=["대상", "묶음", "건수"]))
            st.caption(
                f"진한 쪽은 다른 대상에도 같은 항목이 남아 있어 설정·정책으로 한 번에 처리할 수 있는 건수입니다. "
                f"잔여 {left_total:,}건이 서로 다른 문제 {len(plan)}종이고, 그중 {len(shared)}종이 "
                f"{shared_count:,}건({shared_count / left_total * 100:.0f}%)을 설명합니다.")

            st.subheader("조치 순서 (전체)")
            priority_table(plan, "전체")
        else:
            kind = fix_pick
            group = left_rows[left_rows["진단 유형"] == kind]
            # 항목은 영역 안에서 묶여 있으므로, 이 유형의 대상이 걸린 항목만 고른다.
            mine = set(group["대상"])
            rows = plan[plan["대상 목록"].apply(lambda text: bool(mine & set(text.split(", "))))]
            shared_rows = rows[rows["영향 대상"] > 1]
            k = st.columns(4)
            k[0].metric("잔여 취약", f"{len(group):,}", f"서로 다른 항목 {len(rows)}종", delta_color="off")
            k[1].metric("다른 대상과 공통", f"{len(shared_rows)}종",
                        "설정·정책으로 한 번에 처리 가능", delta_color="off")
            k[2].metric("중요도 상 잔여", f"{int((group['중요도'] == '상').sum()):,}")
            k[3].metric("조치 남은 대상", f"{group['대상'].nunique()}", delta_color="off")

            left, right = st.columns(2, gap="large")
            with left:
                st.subheader("남은 취약이 몰린 곳")
                breakdown_chart(group, "잔여 취약 건수")
            with right:
                st.subheader("한 번에 고칠 수 있는 항목 (상위 12)")
                top = rows.sort_values(["영향 대상", "우선순위 점수"], ascending=False).head(12)
                labels = (top["항목코드"] + " " + top["항목명"].str.slice(0, 18)).tolist()
                chart = top.assign(표시=labels)
                st.altair_chart(alt.Chart(chart).mark_bar(cornerRadiusEnd=3, color="#8a6a50").encode(
                    y=alt.Y("표시:N", sort=labels, title=None, axis=alt.Axis(labelLimit=230)),
                    x=alt.X("영향 대상:Q", title="걸린 대상 수",
                            axis=alt.Axis(format="d", tickMinStep=1)),
                    tooltip=["항목코드", "항목명", "중요도", "영향 대상", "잔여 건수"]))

            st.subheader("조치 순서")
            priority_table(rows, kind)


# ── 수동 진단과 AI 진단 툴 비교 (종합 + 사이트 하나씩) ──
AI_STATUS_COLORS = {
    ai_compare.STATUS_MATCH: "#718d50", ai_compare.STATUS_AI_ONLY: "#d98a1f",
    ai_compare.STATUS_MANUAL_ONLY: "#bf3b2b", ai_compare.STATUS_OTHER: "#8a6a50",
    ai_compare.STATUS_NO_AI: "#cdb79b", ai_compare.STATUS_NO_MANUAL: "#8b7b6e"}


def ai_kpis(frame: pd.DataFrame) -> None:
    counts = ai_compare.summary(frame)
    k = st.columns(4)
    k[0].metric("비교 항목 수", f"{counts['비교 항목']:,}", f"비교 불가 {counts['비교 불가']}건",
                delta_color="off")
    k[1].metric("판정 일치", f"{counts['일치']:,}",
                f"{counts['일치'] / counts['비교 항목'] * 100:.1f}%" if counts["비교 항목"] else "-",
                delta_color="off")
    k[2].metric("AI만 취약", f"{counts['AI만 취약']:,}", help="수동은 양호·N/A인데 AI가 취약으로 본 항목")
    k[3].metric("수동만 취약", f"{counts['수동만 취약']:,}", help="AI가 놓친(미탐) 항목")


def ai_status_chart(frame: pd.DataFrame) -> None:
    """판정이 어떻게 갈렸는지 한눈에."""
    order = [name for name in ai_compare.STATUS_ORDER if name in set(frame["비교 상태"])]
    counts = (frame["비교 상태"].value_counts().reindex(order).reset_index()
              .set_axis(["비교 상태", "건수"], axis=1))
    st.altair_chart(alt.Chart(counts).mark_bar(cornerRadiusEnd=3).encode(
        y=alt.Y("비교 상태:N", sort=order, title=None, axis=alt.Axis(labelLimit=220)),
        x=alt.X("건수:Q", title="항목 수", axis=alt.Axis(format="d", tickMinStep=1)),
        color=alt.Color("비교 상태:N", sort=order, legend=None,
                        scale=alt.Scale(domain=order,
                                        range=[AI_STATUS_COLORS.get(n, "#8b7b6e") for n in order])),
        tooltip=["비교 상태", "건수"]))


DIFF_COLS = ["사이트", "항목코드", "항목명", "수동 판정", "수동 판정 근거", "AI 판정", "AI 판정 근거"]

with ext_ai_web:
    presentation_ui.page_heading("수동 진단 vs AI 진단 툴 (WEB)",
                                 extra_badges=(("AI 예시 데이터", "alert"),) if ai_is_sample else ())
    if df[df["영역"] == "웹"].empty:
        st.info("선택한 진단 유형에 WEB 항목이 없습니다. 사이드바 진단 유형 필터에서 사이트를 선택하세요.")
    elif comparison is None:
        st.info("AI 진단 결과가 없습니다. 사이드바 'AI 진단 결과 업로드'에 결과 파일을 올리세요."
                + (f"\n\n읽기 실패: {ai_error}" if ai_error else ""))
    else:
        st.caption(f"AI 진단 툴은 WEB만 진단하므로 Cloud·Infra는 이 화면에 없습니다. "
                   f"현재 AI 결과: {ai_source}")
        sites = [name for name in KINDS if name in set(comparison["사이트"])]
        sites += [name for name in dict.fromkeys(comparison["사이트"]) if name not in sites]
        ai_subs = st.tabs(["종합"] + sites)

        with ai_subs[0]:
            ai_kpis(comparison)
            left, right = st.columns([1, 1], gap="large")
            with left:
                st.subheader("판정이 갈린 모양")
                ai_status_chart(comparison)
            with right:
                st.subheader("사이트별 불일치")
                by_site = (comparison.assign(
                    구분=comparison["비교 상태"].where(
                        comparison["비교 상태"] != ai_compare.STATUS_MATCH, "일치"))
                    .groupby(["사이트", "구분"]).size().reset_index(name="건수"))
                parts = [name for name in ai_compare.STATUS_ORDER if name in set(by_site["구분"])]
                st.altair_chart(alt.Chart(by_site).mark_bar(stroke="white", strokeWidth=1).encode(
                    y=alt.Y("사이트:N", sort=sites, title=None),
                    x=alt.X("건수:Q", title="항목 수", axis=alt.Axis(format="d", tickMinStep=1)),
                    color=alt.Color("구분:N", title=None, sort=parts,
                                    scale=alt.Scale(domain=parts,
                                                    range=[AI_STATUS_COLORS.get(n, "#8b7b6e") for n in parts]),
                                    legend=alt.Legend(orient="top")),
                    order=alt.Order("구분:N"), tooltip=["사이트", "구분", "건수"]))

            st.subheader("항목 × 사이트 판정 비교")
            st.html(ai_compare.grid_html(comparison))

            st.subheader("판정이 갈린 항목")
            diff = comparison[comparison["비교 상태"].isin(ai_compare.MISMATCH)]
            if diff.empty:
                st.success("수동 진단과 AI 판정이 갈린 항목이 없습니다.")
            else:
                st.dataframe(diff[DIFF_COLS], hide_index=True, width="stretch")
                st.download_button("CSV로 내려받기", diff[DIFF_COLS].to_csv(index=False).encode("utf-8-sig"),
                                   "수동_AI_불일치.csv", "text/csv", key="ai_dl_all")
            unmatched = comparison[~comparison["비교 상태"].isin(ai_compare.COMPARABLE)]
            if not unmatched.empty:
                with st.expander(f"비교 불가 {len(unmatched)}건 (한쪽에만 있는 항목)"):
                    st.dataframe(unmatched[["사이트", "항목코드", "항목명", "수동 판정", "AI 판정", "비교 상태"]],
                                 hide_index=True, width="stretch")

        for sub, site in zip(ai_subs[1:], sites):
            with sub:
                rows = comparison[comparison["사이트"] == site]
                ai_kpis(rows)
                left, right = st.columns([1, 1], gap="large")
                with left:
                    st.subheader("판정이 갈린 모양")
                    ai_status_chart(rows)
                with right:
                    st.subheader("수동 판정 × AI 판정")
                    pair = (rows.assign(수동=rows["수동 판정"].replace("", "없음"),
                                        AI=rows["AI 판정"].replace("", "없음"))
                            .groupby(["수동", "AI"]).size().reset_index(name="건수"))
                    st.altair_chart(alt.Chart(pair).mark_rect().encode(
                        x=alt.X("AI:N", title="AI 판정"),
                        y=alt.Y("수동:N", title="수동 판정"),
                        color=alt.Color("건수:Q", title=None,
                                        scale=alt.Scale(range=["#f4eee4", "#8a6a50"]),
                                        legend=None),
                        tooltip=["수동", "AI", "건수"])
                        + alt.Chart(pair).mark_text(fontWeight=700, color="#3d2b1f").encode(
                            x="AI:N", y="수동:N", text="건수:Q"))

                st.subheader("항목별 판정")
                st.html(ai_compare.grid_html(rows))

                diff = rows[rows["비교 상태"].isin(ai_compare.MISMATCH)]
                st.subheader("판정이 갈린 항목")
                if diff.empty:
                    st.success("이 사이트는 수동과 AI 판정이 모두 일치합니다.")
                else:
                    st.dataframe(diff[DIFF_COLS], hide_index=True, width="stretch")

# ── 항목 상세 ──
with tab_items:
    presentation_ui.page_heading("항목 상세")
    show_all = st.checkbox("양호·N/A 항목도 보기", value=False)
    scope = df if show_all else df[df["최초 진단 결과"] == "취약"]
    f = st.columns([2, 2, 2, 3])
    s_tgt = f[0].multiselect("대상", list(scope["대상"].unique()))
    s_sev = f[1].multiselect("중요도", core.SEVERITY_ORDER)
    s_st = f[2].multiselect("조치 상태", core.STATUS_ORDER)
    q = f[3].text_input("검색 (항목코드·항목명)")
    view = scope
    if s_tgt:
        view = view[view["대상"].isin(s_tgt)]
    if s_sev:
        view = view[view["중요도"].isin(s_sev)]
    if s_st:
        view = view[view["조치 상태"].isin(s_st)]
    if q:
        view = view[view["항목코드"].str.contains(q, case=False, regex=False) |
                    view["항목명"].str.contains(q, case=False, regex=False)]

    cols = ["진단 유형", "대상", "항목코드", "항목명", "중요도", "최초 진단 결과", "이행 점검 결과", "조치 상태"]
    detail = view.copy()
    has_web = not detail[detail["영역"] == "웹"].empty
    if comparison is not None and has_web:
        verdicts = (comparison.drop_duplicates(["사이트", "항목코드"])
                    .set_index(["사이트", "항목코드"])[["AI 판정", "AI 판정 근거"]])
        keys = pd.MultiIndex.from_arrays([detail["대상"], detail["항목코드"]])
        for column in ("AI 판정", "AI 판정 근거"):
            detail[column] = verdicts[column].reindex(keys).to_numpy()
            detail[column] = detail[column].fillna("")
        detail.loc[detail["영역"] != "웹", ["AI 판정", "AI 판정 근거"]] = ""
        cols.append("AI 판정")

    st.caption(f"{len(view)}건 / {'전체' if show_all else '최초 취약'} {len(scope)}건"
               + (" · AI 판정은 WEB 항목에만 있습니다." if "AI 판정" in cols else ""))
    show = detail[cols]
    picked = st.dataframe(show, hide_index=True, height=360, width="stretch",
                          on_select="rerun", selection_mode="single-row")
    st.download_button("CSV로 내려받기", show.to_csv(index=False).encode("utf-8-sig"),
                       "진단항목.csv", "text/csv")

    selection = getattr(picked, "selection", None)
    rows = list(selection["rows"]) if selection else []
    st.subheader("선택한 항목")
    if not rows:
        st.caption("표에서 행을 선택하면 최초 진단·이행점검·AI 판정을 한 화면에 모아 보여줍니다.")
    else:
        presentation_ui.render_item_detail(detail.iloc[rows[0]])

# ── AI 총평 (OpenAI 요약) ──
with ext_review:
    presentation_ui.page_heading("AI 총평")
    st.caption("대시보드 집계를 OpenAI 모델로 요약합니다. 직접 만든 AI 진단 툴과는 별개 기능입니다.")
    key = get_api_key()
    if not key:
        st.info("OpenAI API 키가 없습니다. 사이드바에 입력하거나 .streamlit/secrets.toml에 OPENAI_API_KEY를 넣으세요.")
    else:
        extra = ""
        if comparison is not None:
            counts = ai_compare.summary(comparison)
            extra = ("[직접 만든 AI 진단 툴과의 WEB 비교]\n"
                     + "\n".join(f"{name}: {value}" for name, value in counts.items()))
        system = ("너는 취약점 진단 프로젝트의 보안 컨설턴트다. 아래 대시보드 데이터만 근거로 한국어로 간결하게 답한다. "
                  "데이터에 없는 내용은 추측하지 말고 없다고 말한다.\n\n"
                  + core.ai_context(df, type_sum, extra=extra))
        st.caption(f"현재 필터가 적용된 집계표와 남은 취약 항목 목록이 {model} 모델로 전송됩니다.")
        st.session_state.setdefault("chat", [])
        b1, b2 = st.columns([1, 5])
        prompt = None
        if b1.button("총평 생성"):
            prompt = "진단 유형별 조치 현황과 등급 변화를 요약하고, 남은 취약 항목 중 우선 조치할 것을 중요도 기준으로 짚어줘."
        if b2.button("대화 지우기"):
            st.session_state.chat = []
        for m in st.session_state.chat:
            st.chat_message(m["role"]).write(m["content"])
        prompt = st.chat_input("진단 결과에 대해 질문하세요") or prompt
        if prompt:
            st.chat_message("user").write(prompt)
            st.session_state.chat.append({"role": "user", "content": prompt})
            try:
                with st.spinner("분석 중…"):
                    answer = ask_openai([{"role": "system", "content": system}] + st.session_state.chat, model, key)
            except ImportError:
                st.error("openai 패키지가 없습니다: pip install openai")
            except Exception as e:
                st.error(f"OpenAI 호출 실패: {e}")
            else:
                st.chat_message("assistant").write(answer)
                st.session_state.chat.append({"role": "assistant", "content": answer})

# ── 일정 ──
with ext_plan:
    presentation_ui.page_heading("프로젝트 수행 일정 (WBS)", show_badges=False)
    wbs_ui.render_schedule(BASE)

# ── 보고서 내려받기 ──
with tab_export:
    presentation_ui.page_heading("보고서 내려받기", show_badges=False)
    st.caption("정리 보고서는 위의 사이드바 필터(진단 유형)와 등급 기준을 그대로 반영합니다. "
               "원본 보고서는 결과보고서·이행점검 폴더의 파일을 그대로 묶으며, 내용은 바꾸지 않습니다.")
    stamp = datetime.now().strftime("%Y%m%d")
    left, right = st.columns(2)
    with left:
        st.subheader("정리 보고서 (Excel)")
        st.write("개요, 진단 유형별·대상별 요약, 최초 취약 항목, 전체 항목을 시트로 나눠 담습니다.")
        st.download_button("정리 보고서 내려받기",
                           report_export.workbook_bytes(df, type_sum, tgt_sum, RATE_LABEL),
                           f"취약점진단_정리보고서_{stamp}.xlsx", report_export.WORKBOOK_MIME,
                           type="primary", key="dl_workbook")
    with right:
        st.subheader("원본 보고서 (ZIP)")
        source_files: list[Path] = []
        if reports_root is not None:
            try:
                source_files += list(report_data.report_files(reports_root).values())
            except (FileNotFoundError, ValueError) as e:
                st.warning(f"결과보고서를 묶지 못했습니다: {e}")
            source_files += remediation.source_files(remediation.roots(reports_root, BASE))
        if source_files:
            st.write(f"{len(dict.fromkeys(source_files))}개 파일을 한 ZIP으로 묶습니다.")
            st.download_button("원본 보고서 내려받기",
                               report_export.source_zip_bytes(list(dict.fromkeys(source_files)), BASE),
                               f"취약점진단_원본보고서_{stamp}.zip", report_export.ZIP_MIME,
                               key="dl_sources")
        else:
            st.info("결과보고서 폴더가 연결되어 있지 않아 원본 보고서가 없습니다. (.env의 REPORTS_PATH)")
