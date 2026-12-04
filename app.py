"""취약점 진단 프로젝트 대시보드 (Streamlit).

실행:  streamlit run app.py
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import importlib

import core
import presentation_ui
import report_data

# Streamlit은 app.py만 다시 실행하고, 한 번 불러온 다른 파일(report_data.py, core.py)은
# 예전 내용을 계속 기억해 둔다 → 실행할 때마다 새로 읽어 와서 고친 내용이 바로 반영되게 한다.
core = importlib.reload(core)
report_data = importlib.reload(report_data)
presentation_ui = importlib.reload(presentation_ui)   # 화면 CSS·카드도 고치면 바로 반영

BASE = Path(__file__).parent
# 매번 같은 보고서를 다시 올리지 않도록, 마지막으로 성공한 업로드를 여기에 복사해 둔다.
# 개인 진단 보고서라 git에는 올리지 않는다 (.gitignore 참고).
CACHE_DIR = BASE / ".uploads_cache"
CACHE_MANIFEST = CACHE_DIR / "manifest.json"
# 업로드 대신, 이 폴더에 보고서 파일을 직접 넣어 두면 그걸 자동으로 읽는다.
REPORTS_DIR = BASE / "reports"
REPORTS_DIR.mkdir(exist_ok=True)
# 색은 presentation_ui.py 한곳에 모아 두고 여기서는 가져다 쓰기만 한다.
C_STATUS = presentation_ui.STATUS_COLORS
C_RATE = [presentation_ui.GOOD, presentation_ui.WARN, presentation_ui.MUTED]  # 탐지율·정확도·일치율

st.set_page_config(page_title="취약점 진단 프로젝트 대시보드", page_icon="🛡️", layout="wide", initial_sidebar_state="expanded")
presentation_ui.apply_theme()
presentation_ui.apply_chart_theme()

# set_page_config 는 Streamlit 화면 명령 중 가장 먼저 와야 하므로, 파일 확인은 그 뒤에 한다
if not hasattr(report_data, "load_uploaded_reports") or not hasattr(report_data, "PHASES"):
    st.error("report_data.py 내용이 올바르지 않습니다(예전 파일이거나 다른 파일 내용이 들어 있음). "
             "아래 경로의 파일을 새 report_data.py로 바꿔 주세요.\n\n"
             f"`{report_data.__file__}`")
    st.stop()


# ───────────────────────── 데이터 ─────────────────────────
def _parser_fingerprint() -> str:
    """report_data.py 내용의 해시.

    read_reports/read_ai_reports 는 이 안에서 report_data.load_uploaded_reports 를
    부르기만 해서, report_data.py 를 고쳐도 두 함수 자체의 코드(Streamlit 캐시 키)는
    그대로다 — importlib.reload 로 최신 코드를 불러와도 캐시는 예전 파싱 결과를 계속
    돌려준다. 그래서 report_data.py 내용 해시를 캐시 키에 직접 끼워 넣어, 파서를 고치면
    같은 파일을 다시 올려도 새로 파싱하게 한다."""
    return hashlib.md5((BASE / "report_data.py").read_bytes()).hexdigest()


@st.cache_data(max_entries=3)
def read_reports(files: tuple[tuple[str, str, str, bytes], ...],
                 parser_fingerprint: str) -> pd.DataFrame:
    return report_data.load_uploaded_reports(files)


@st.cache_data(max_entries=3)
def read_ai_reports(files: tuple[tuple[str, str, str, bytes], ...],
                    parser_fingerprint: str) -> pd.DataFrame:
    return report_data.load_ai_reports(files)


def _clear_upload_cache() -> None:
    shutil.rmtree(CACHE_DIR, ignore_errors=True)


def _save_upload_cache(files: list[tuple[str, str, str, bytes]],
                       ai_files: list[tuple[str, str, str, bytes]]) -> None:
    """방금 처리에 성공한 업로드를 로컬에 복사해 둔다. 다음에 앱을 열었을 때
    사이드바 업로드 없이 자동으로 같은 보고서를 불러오기 위함이다."""
    _clear_upload_cache()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    entries = []
    for index, (name, report_type, phase, content) in enumerate(files):
        saved_as = f"{index:03d}_{Path(name).name}"
        (CACHE_DIR / saved_as).write_bytes(content)
        entries.append({"kind": "report", "name": name, "report_type": report_type,
                         "phase": phase, "saved_as": saved_as})
    for index, (name, report_type, ai_name, content) in enumerate(ai_files, start=len(files)):
        saved_as = f"{index:03d}_{Path(name).name}"
        (CACHE_DIR / saved_as).write_bytes(content)
        entries.append({"kind": "ai", "name": name, "report_type": report_type,
                         "ai_name": ai_name, "saved_as": saved_as})
    CACHE_MANIFEST.write_text(
        json.dumps({"saved_at": datetime.now().isoformat(timespec="seconds"), "files": entries},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")


def _load_upload_cache() -> tuple[list, list, str] | None:
    """저장해 둔 업로드를 읽는다. 저장된 게 없거나 읽다가 깨지면 None (평소처럼 업로드를 안내한다)."""
    if not CACHE_MANIFEST.exists():
        return None
    try:
        manifest = json.loads(CACHE_MANIFEST.read_text(encoding="utf-8"))
        files, ai_files = [], []
        for entry in manifest["files"]:
            content = (CACHE_DIR / entry["saved_as"]).read_bytes()
            if entry["kind"] == "ai":
                ai_files.append((entry["name"], entry["report_type"], entry["ai_name"], content))
            else:
                files.append((entry["name"], entry["report_type"], entry["phase"], content))
        return files, ai_files, manifest.get("saved_at", "")
    except (OSError, ValueError, KeyError):
        return None


def _scan_reports_folder() -> tuple[list[tuple[str, str, str, bytes]],
                                    list[tuple[str, str, str, bytes]], list[str]] | None:
    """REPORTS_DIR 에 직접 넣어 둔 보고서를 업로드 없이 읽는다.

    사이드바 업로드와 같은 규칙(파일 이름)으로 보고서 단계·유형을 추정한다. 추정이 안 되는
    파일(예: 이름에 사이트명이 없는 WEB 보고서)은 건너뛰고 이름만 돌려준다 — 그런 파일은
    평소처럼 사이드바에서 직접 올려 유형을 골라야 한다. 폴더가 비어 있으면 None.
    """
    paths = sorted(p for p in REPORTS_DIR.iterdir()
                   if p.is_file() and p.suffix.lower() in (".docx", ".xlsx"))
    if not paths:
        return None
    files, ai_files, unresolved = [], [], []
    for path in paths:
        name = path.name
        phase = report_data.infer_phase(name)
        report_type = report_data.infer_report_type(name)
        if report_type is None and phase == report_data.PHASE_AI:
            report_type = report_data.AI_DEFAULT_TYPE   # AI 진단은 기본으로 사용자 쇼핑몰
        if report_type is None:
            unresolved.append(name)
            continue
        content = path.read_bytes()
        if phase == report_data.PHASE_AI:
            ai_files.append((name, report_type, report_data.infer_ai_name(name), content))
        else:
            files.append((name, report_type, phase, content))
    return files, ai_files, unresolved


def clear_uploads() -> None:
    """업로드한 파일을 모두 지운다.

    Streamlit 업로드 칸은 코드로 비울 수 없어서, 업로드 칸의 key(이름표)를 새 번호로 바꿔
    빈 업로드 칸을 새로 만든다. 파일마다 골라 둔 단계·유형·AI 이름 입력값도 함께 지운다.
    """
    old_gen = st.session_state.get("uploader_gen", 0)
    st.session_state["uploader_gen"] = old_gen + 1
    for key in [k for k in st.session_state
                if k.startswith(("report_type_", "report_phase_", "ai_name_")) or k == f"uploader_{old_gen}"]:
        del st.session_state[key]
    read_reports.clear()                      # 읽어 둔 보고서 내용(캐시)도 비우기
    read_ai_reports.clear()
    _clear_upload_cache()                      # 자동으로 불러오던 이전 업로드도 함께 지운다
    st.session_state.pop("_upload_cache_sig", None)
    st.session_state["_rerun_after_clear"] = True   # 아래 try 밖에서 화면을 처음부터 다시 그린다


def _finish(files: list[tuple[str, str, str, bytes]],
           ai_files: list[tuple[str, str, str, bytes]]) -> tuple[pd.DataFrame, pd.DataFrame]:
    n_first = sum(1 for f in files if f[2] == report_data.PHASE_FIRST)
    n_after = sum(1 for f in files if f[2] == report_data.PHASE_AFTER)
    st.sidebar.caption(f"최초 진단 {n_first}개 · 이행점검 {n_after}개 · AI 진단 {len(ai_files)}개")
    if n_after == 0:
        st.sidebar.info("이행점검 결과보고서가 없어 최초 취약 항목은 모두 '미점검'으로 표시됩니다.")
    fp = _parser_fingerprint()
    return core.normalize(read_reports(tuple(files), fp)), read_ai_reports(tuple(ai_files), fp)


def load_findings() -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """(최초·이행 진단 표, AI 진단 긴 표) 를 돌려준다. 아직 준비가 안 됐으면 None."""
    uploaded = st.sidebar.file_uploader(
        "결과보고서 업로드 (Word .docx / Excel .xlsx)",
        type=["docx", "xlsx"],
        accept_multiple_files=True,
        help="최초 진단·이행점검·AI 진단 보고서를 함께 올릴 수 있습니다. "
             "업로드 후 각 파일의 보고서 단계와 유형을 확인하세요.",
        key=f"uploader_{st.session_state.get('uploader_gen', 0)}",
    )

    if not uploaded:
        from_folder = _scan_reports_folder()
        if from_folder is not None:
            files, ai_files, unresolved = from_folder
            if unresolved:
                st.sidebar.warning(
                    "폴더 안 일부 파일은 이름만으로 보고서 유형을 알 수 없어 건너뛰었습니다: "
                    + ", ".join(unresolved) + " — 이 파일들은 사이드바 업로드로 직접 올려 유형을 골라 주세요.")
            if files or ai_files:
                return _finish(files, ai_files)

        cached = _load_upload_cache()
        if cached is None:
            return None
        files, ai_files, saved_at = cached
        when = saved_at[:16].replace("T", " ")      # '2026-12-03T21:00:05' → '2026-12-03 21:00'
        st.sidebar.caption(f"💾 마지막으로 올린 보고서를 자동으로 불러왔습니다 ({when}). "
                           "새 파일을 올리면 그걸로 바뀝니다.")
        if st.sidebar.button("🗑 불러온 보고서 지우기", help="자동으로 불러온 보고서를 지웁니다."):
            clear_uploads()
            return None
        return _finish(files, ai_files)

    # 업로드 칸 바로 아래 왼쪽(+ 버튼 반대편)에 전체 삭제 버튼
    if st.sidebar.button(f"🗑 전체 삭제 ({len(uploaded)}개)",
                         help="업로드한 결과보고서를 모두 지웁니다."):
        clear_uploads()
        return None

    files, ai_files, ready = [], [], True
    for index, up in enumerate(uploaded):
        st.sidebar.markdown(f"**{up.name}**")
        phase = st.sidebar.radio(
            "보고서 단계", report_data.PHASES,
            index=report_data.PHASES.index(report_data.infer_phase(up.name)),
            horizontal=True,
            key=f"report_phase_{index}_{up.name}",
        )
        options = ([f"Infra/{kind}" for kind in report_data.INFRA_TYPES]
                   if up.name.lower().endswith(".xlsx") else
                   ["Cloud/AWS"] + [f"WEB/{site}" for site in report_data.WEB_SITES])
        inferred = report_data.infer_report_type(up.name)
        if inferred not in options and phase == report_data.PHASE_AI and report_data.AI_DEFAULT_TYPE in options:
            inferred = report_data.AI_DEFAULT_TYPE       # AI 진단은 기본으로 사용자 쇼핑몰
        report_type = st.sidebar.selectbox(
            "보고서 유형", options,
            index=options.index(inferred) if inferred in options else None,
            placeholder="보고서 유형 선택",
            key=f"report_type_{index}_{up.name}",
        )
        if phase == report_data.PHASE_AI:
            ai_name = st.sidebar.text_input(
                "AI 이름", report_data.infer_ai_name(up.name),
                key=f"ai_name_{index}_{up.name}",
                help="비교 화면에 표시할 이름입니다 (예: Claude, GPT, Gemini). AI마다 다르게 적어 주세요.")
        if report_type is None:
            ready = False
            continue
        if phase == report_data.PHASE_AI:
            ai_files.append((up.name, report_type, ai_name, up.getvalue()))
        else:
            files.append((up.name, report_type, phase, up.getvalue()))

    if not ready:
        st.sidebar.warning("모든 파일의 보고서 유형을 선택하세요.")
        return None

    # 방금 올린 내용이 이전과 다를 때만 디스크에 다시 써서, 상호작용마다(필터 변경 등) 매번
    # 파일을 복사하는 낭비를 막는다.
    sig = (tuple((n, t, p, len(c)) for n, t, p, c in files)
           + tuple((n, t, a, len(c)) for n, t, a, c in ai_files))
    if st.session_state.get("_upload_cache_sig") != sig:
        _save_upload_cache(files, ai_files)
        st.session_state["_upload_cache_sig"] = sig

    return _finish(files, ai_files)


def _vuln_table_html(view: pd.DataFrame, show_domain: bool) -> str:
    cols = (["영역"] if show_domain else []) + ["대상", "항목코드", "항목명", "중요도",
            "최초 진단 결과", "이행 점검 결과", "조치 상태"]
    rows = [([r["영역"]] if show_domain else []) + [
        f"<b>{r['대상']}</b>", r["항목코드"], r["항목명"],
        presentation_ui.severity_pill(r["중요도"]),
        presentation_ui.result_text(r["최초 진단 결과"]),
        presentation_ui.result_text(r["이행 점검 결과"]),
        presentation_ui.status_pill(r["조치 상태"]),
    ] for _, r in view.iterrows()]
    return presentation_ui.data_table(cols, rows, col_styles=["text-align:left"] * len(cols))


def render_vuln_browser(scope_df: pd.DataFrame, key_prefix: str, show_domain: bool = True,
                        heading: str | None = None) -> None:
    """취약 항목을 필터·검색해서 찾아보는 표. '전체 결과 > 종합'에서 쓴다 — 여러 영역이
    섞여 있을 때는 필터로 좁혀 보는 게 유용해서다."""
    if heading:
        st.subheader(heading)
    vuln = scope_df[scope_df["최초 진단 결과"] == "취약"]
    f = st.columns([2, 2, 2, 3])
    s_tgt = f[0].multiselect("대상", sorted(vuln["대상"].unique()), key=f"{key_prefix}_tgt")
    s_sev = f[1].multiselect("중요도", core.SEVERITY_ORDER, key=f"{key_prefix}_sev")
    s_st = f[2].multiselect("조치 상태", core.STATUS_ORDER, key=f"{key_prefix}_st")
    q = f[3].text_input("검색 (항목코드·항목명)", key=f"{key_prefix}_q")
    view = vuln
    if s_tgt:
        view = view[view["대상"].isin(s_tgt)]
    if s_sev:
        view = view[view["중요도"].isin(s_sev)]
    if s_st:
        view = view[view["조치 상태"].isin(s_st)]
    if q:
        view = view[view["항목코드"].str.contains(q, case=False, regex=False) |
                    view["항목명"].str.contains(q, case=False, regex=False)]

    cols = (["영역"] if show_domain else []) + ["대상", "항목코드", "항목명", "중요도",
            "최초 진단 결과", "이행 점검 결과", "조치 상태"]
    cnt_col, btn_col = st.columns([5, 1])
    with cnt_col:
        st.markdown(f"**{len(view)}건** / 최초 취약 {len(vuln)}건")
    with btn_col:
        st.download_button("CSV로 내려받기", view[cols].to_csv(index=False).encode("utf-8-sig"),
                           "취약항목.csv", "text/csv", key=f"{key_prefix}_dl")
    st.html(f'<div class="ppt-table-scroll">{_vuln_table_html(view, show_domain)}</div>')


def render_vuln_table(scope_df: pd.DataFrame, show_domain: bool = False) -> None:
    """특정 범위의 취약 항목을 필터·검색 없이 표로만 보여준다 — '전체 결과'의
    Cloud/Infra/WEB 화면용. 이미 그 화면 자체가 한 영역(또는 Infra 구분)으로 좁혀져 있어
    또 필터를 둘 필요가 없다."""
    vuln = scope_df[scope_df["최초 진단 결과"] == "취약"]
    st.html(f'<div class="ppt-table-scroll">{_vuln_table_html(vuln, show_domain)}</div>')

# ───────────────────────── 사이드바 ─────────────────────────
st.sidebar.header("데이터")
try:
    loaded = load_findings()
except Exception as e:  # 열 이름이 다르거나 파일이 깨진 경우
    st.error(f"데이터를 읽지 못했습니다: {e}")
    st.stop()
if st.session_state.pop("_rerun_after_clear", False):
    st.rerun()   # 빈 업로드 칸으로 화면 전체를 처음부터 다시 그려, 올렸던 파일 목록을 완전히 없앤다
if loaded is None:
    st.info("왼쪽 사이드바에서 Word(.docx) 또는 Excel(.xlsx) 결과보고서를 업로드하세요. "
            "최초 진단 결과보고서와 이행점검 결과보고서를 함께 올리면 이행 현황이 계산됩니다.")
    st.stop()
df_all, ai_all = loaded
st.sidebar.caption(f"업로드한 보고서 반영 · 진단 항목 {len(df_all):,}건")

st.sidebar.header("필터")
domains = [d for d in core.DOMAIN_ORDER if d in set(df_all["영역"])] + \
          sorted(set(df_all["영역"]) - set(core.DOMAIN_ORDER))
sel_domains = st.sidebar.multiselect("영역", domains, default=domains)
df = df_all[df_all["영역"].isin(sel_domains)]

# ───────────────────────── 본문 ─────────────────────────
if df.empty:
    st.info("선택한 영역에 데이터가 없습니다.")
    st.stop()

dom_sum = core.summarize(df, "영역")
tgt_sum = core.summarize(df, "대상")
tab_over, tab_remediation, tab_ai = st.tabs(["전체 결과", "이행 현황", "AI 진단"])

# ── 발표자료와 같은 진단 결과 화면 ──
with tab_over:
    # 탭 안에 탭을 또 두면(이중 탭바) 지금 어디에 있는지 헷갈려서, 버튼형 토글로 바꿨다.
    over_views = ["종합", "Cloud", "Infra", "WEB"]
    over_view = st.segmented_control(
        "보기", over_views, default="종합", label_visibility="collapsed", key="overview_view")
    if over_view not in over_views:    # 같은 버튼을 다시 눌러 선택이 풀리면 '종합'으로 되돌린다
        over_view = "종합"

    st.space(12)
    if over_view == "종합":
        presentation_ui.render_overview(df)
        presentation_ui.section_divider()
        render_vuln_browser(df, "ov", show_domain=True, heading="취약 항목 찾아보기")
    elif over_view == "Cloud":
        presentation_ui.render_cloud(df)
        presentation_ui.section_divider()
        render_vuln_table(df[df["영역"] == "클라우드"])
    elif over_view == "Infra":
        presentation_ui.render_infra(df)
        presentation_ui.section_divider()
        render_vuln_table(df[df["영역"] == "인프라"])
    else:
        presentation_ui.render_web(df)
        presentation_ui.section_divider()
        render_vuln_table(df[df["영역"] == "웹"])

# ── 이행 현황 (시안: 지표 4 + 영역별 조치 결과 + 대상별 이행 현황) ──
with tab_remediation:
    presentation_ui.page_heading("이행 현황", "최초 취약 항목의 조치 이행 결과")
    first_v = int(dom_sum["최초 취약"].sum())
    done = int(dom_sum["조치 완료"].sum())
    partial = int(dom_sum["조치 미흡"].sum())
    todo = int(dom_sum["미조치"].sum())
    presentation_ui.metric_cards([
        ("최초 취약", f"{first_v:,}", "1차 진단 기준", "취약"),
        ("조치 완료", f"{done:,}", "재점검 양호", "양호"),
        ("조치 미흡", f"{partial:,}", "일부만 조치 · 재점검 취약", "주의"),
        ("미조치", f"{todo:,}", "전혀 조치 안 함 · 재점검 취약", "취약"),
        ("조치율", f"{done / first_v * 100:.1f}%" if first_v else "-", f"{done} / {first_v}건", ""),
    ])
    st.space(24)

    c1, c2 = st.columns(2, gap="large")
    with c1:
        # 아직 점검 전인 '미점검'은 조치 결과가 아니라서 빼고, 조치 완료/미흡/미조치 세 가지로만 본다.
        bars = "".join(
            presentation_ui.stack_bar(
                presentation_ui.DOMAIN_LABELS.get(r["영역"], r["영역"]),
                [("양호", "조치 완료", int(r["조치 완료"])),
                 ("주의", "조치 미흡", int(r["조치 미흡"])),
                 ("취약", "미조치", int(r["미조치"]))])
            for _, r in dom_sum.iterrows())
        st.html(presentation_ui.card(
            "영역별 조치 결과", f'<div class="ppt-remediation-body">{bars}</div>',
            presentation_ui.legend(["양호", "주의", "취약"]), css_class="ppt-remediation-left"))
    with c2:
        rows = []
        for _, r in tgt_sum.iterrows():
            rate = r["조치율(%)"]
            rows.append([
                f"<b>{r['대상']}</b>", f"{int(r['최초 취약']):,}",
                f"<span class='num-good'>{int(r['조치 완료']):,}</span>",
                f"<span class='num-warn'>{int(r['조치 미흡']):,}</span>",
                f"<span class='num-vuln'>{int(r['미조치']):,}</span>",
                f"<span class='num-muted'>{int(r['미점검']):,}</span>",
                f"<b>{rate:.1f}%</b>" if pd.notna(rate) else "-",
            ])
        table_html = presentation_ui.data_table(
            ["대상", "최초 취약", "조치 완료", "조치 미흡", "미조치", "미점검", "조치율"], rows)
        st.html(presentation_ui.card(
            "대상별 이행 현황", f'<div class="ppt-table-scroll">{table_html}</div>',
            css_class="ppt-remediation-right"))

    presentation_ui.section_divider()

    # 시안 Grades() 의 '대상별 등급 비교' 표: 등급 타일 + 변화 열.
    order = {"A": 0, "B": 1, "C": 2, "-": 3}
    rows = []
    for _, r in tgt_sum.iterrows():
        before, after = r["최초 등급"], r["이행 후 등급"]
        moved = order.get(after, 3) < order.get(before, 3)
        change = ("<b style='color:var(--good)'>▲ 상승</b>" if moved
                  else "<span class='num-muted'>— 유지</span>")
        rows.append([
            f"<b>{r['대상']}</b>",
            f"{presentation_ui.grade_tile(before, 'sm')} "
            f"<span style='margin-left:6px'>{presentation_ui.grade_status(before)}</span>",
            f"{r['최초 양호율(%)']:.1f}%" if pd.notna(r["최초 양호율(%)"]) else "-",
            f"{presentation_ui.grade_tile(after, 'sm')} "
            f"<span style='margin-left:6px'>{presentation_ui.grade_status(after)}</span>",
            f"{r['이행 후 양호율(%)']:.1f}%" if pd.notna(r["이행 후 양호율(%)"]) else "-",
            change,
        ])
    presentation_ui.page_heading("대상별 등급 비교", compact=True)
    # 등급-양호율은 가깝게, 마지막 변화 칸은 다른 칸 사이 간격의 1.3배쯤 더 멀게
    st.html(presentation_ui.card(
        "",
        presentation_ui.data_table(
            ["대상", "최초 등급", "최초 양호율", "이행 후 등급", "이행 후 양호율", "변화"], rows,
            col_styles=["", "", "padding-left:4px", "", "padding-left:4px", "padding-left:16px"])))

# ── AI 진단: AI 보고서(여러 개)를 최초 진단(사람)과 비교 ──
with tab_ai:
    presentation_ui.page_heading("AI 진단 비교")
    cmp_df = core.ai_compare(df, ai_all)
    if cmp_df.empty:
        st.info("AI 진단 보고서가 없습니다. 사이드바에서 AI 보고서를 올린 뒤 "
                "‘보고서 단계’를 'AI 진단'으로 고르고 ‘AI 이름’을 적어 주세요. "
                "비교할 대상(사용자 쇼핑몰)의 최초 진단 보고서도 함께 올려야 합니다.")
    else:
        fmt = lambda v: f"{v:.1f}%" if pd.notna(v) else "-"

        # 탐지율이 높은 AI부터 순서를 고정해, 카드·차트·표를 모두 같은 순서(잘한 AI → 못한 AI)로 본다.
        score = core.ai_summary(cmp_df, "AI")
        score = score.sort_values("탐지율(%)", ascending=False, na_position="last").reset_index(drop=True)
        ai_names = list(score["AI"])

        # 항목별 비교표를 먼저 만들어, 맨 위 헤드라인에 "의견이 갈린 항목 수"를 바로 쓴다.
        info_cols = [c for c in ["항목코드", "항목명", "중요도", "최초 진단 결과"] if c in cmp_df.columns]
        wide = cmp_df.pivot_table(index=info_cols, columns="AI", values="AI 비교", aggfunc="first", sort=False)
        wide = wide.reindex(columns=ai_names).reset_index()
        compared = wide[ai_names].isin([core.AI_MATCH_VULN, core.AI_MATCH_GOOD, core.AI_MISSED, core.AI_EXTRA])
        found = wide[ai_names].isin([core.AI_MATCH_VULN, core.AI_EXTRA])
        wide["취약 판정 AI 수"] = found.sum(axis=1).astype(str) + " / " + compared.sum(axis=1).astype(str)
        wide["의견 갈림"] = wide[ai_names].isin([core.AI_MISSED, core.AI_EXTRA]).any(axis=1)
        diff_count = int(wide["의견 갈림"].sum())

        # ⓪ 결론부터 한 문장으로 — 표·차트를 따로 보지 않아도 바로 읽을 수 있게
        best, worst = score.iloc[0], score.iloc[-1]
        multi_ai = len(score) > 1
        st.html(presentation_ui.ai_takeaway_banner(
            str(best["AI"]), best["탐지율(%)"],
            str(worst["AI"]) if multi_ai else None, worst["탐지율(%)"] if multi_ai else None,
            diff_count, len(wide)))
        with st.expander("용어 설명 (탐지율 · 정확도)"):
            st.html(presentation_ui.info_box(
                "<b>탐지율</b> = 사람이 찾은 취약 중 AI도 찾은 비율 · "
                "<b>정확도</b> = AI가 취약이라 한 것 중 사람도 취약으로 본 비율<br>"
                "N/A와 AI가 진단하지 않은 항목은 계산에서 뺍니다."))
        presentation_ui.section_divider()

        # ① AI별 성적표 (탐지율 높은 순서대로)
        score_cols = st.columns(len(score))
        for col, (_, r) in zip(score_cols, score.iterrows()):
            with col:
                st.html(presentation_ui.ai_score_card(
                    str(r["AI"]), r["탐지율(%)"], r["정확도(%)"],
                    int(r[core.AI_MISSED]), int(r[core.AI_EXTRA])))
        presentation_ui.section_divider()

        st.subheader("AI별 탐지율 · 정확도 · 일치율")
        rate_cols = ["탐지율(%)", "정확도(%)", "일치율(%)"]
        long = score.melt("AI", rate_cols, "지표", "값")
        base = alt.Chart(long).encode(
            x=alt.X("AI:N", sort=ai_names, title=None, axis=alt.Axis(labelAngle=0)),
            xOffset=alt.XOffset("지표:N", sort=rate_cols),
            y=alt.Y("값:Q", title="%", scale=alt.Scale(domain=[0, 100])),
            tooltip=["AI", "지표", "값"])
        st.altair_chart(base.mark_bar(cornerRadiusEnd=4).encode(
            color=alt.Color("지표:N", sort=rate_cols, title=None,
                            scale=alt.Scale(domain=rate_cols, range=C_RATE),
                            legend=alt.Legend(orient="top"))) + base.mark_text(dy=-9, fontSize=13,
                                                               fontWeight=700).encode(text="값:Q"),
            use_container_width=True)
        presentation_ui.section_divider()

        st.subheader("AI별 성적 요약")
        score_rows = [[
            f"<b>{r['AI']}</b>", r["비교 항목"], r["수동 취약"], r["AI 취약"],
            f'<span style="color:{presentation_ui.GOOD};font-weight:700">{r[core.AI_MATCH_VULN]}</span>',
            f'<span class="ppt-badge" style="--badge:{presentation_ui.VULN}">{r[core.AI_MISSED]}</span>',
            f'<span style="color:{presentation_ui.WARN};font-weight:700">{r[core.AI_EXTRA]}</span>',
            r[core.AI_NOT_RUN],
            f"<b>{fmt(r['탐지율(%)'])}</b>", f"<b>{fmt(r['정확도(%)'])}</b>", f"<b>{fmt(r['일치율(%)'])}</b>",
        ] for _, r in score.iterrows()]
        st.html(presentation_ui.data_table(
            ["AI", "비교 항목", "수동 취약", "AI 취약", "취약 일치", "놓침", "AI만 취약", "미진단",
             "탐지율", "정확도", "일치율"], score_rows))
        presentation_ui.section_divider()

        # ② 항목별로 AI들을 나란히 비교 (열 순서도 탐지율 1위 AI부터)
        # '취약 항목 찾아보기'와 같은 레이아웃: 제목 → 필터 한 줄 → 건수·다운로드 줄 → 표.
        # 다만 토글(의견 갈린 항목만)은 드롭다운·검색과 위아래 높이가 달라 한 줄에 섞으면
        # 줄이 들쭉날쭉해 보이므로, 필터 줄 위에 따로 둔다.
        st.subheader("항목별 비교")
        only_diff = st.toggle("수동 진단과 다르게 본 AI가 있는 항목만", value=True, key="ai_only_diff")
        f = st.columns([2, 3])
        a_sev = f[0].multiselect("중요도", core.SEVERITY_ORDER, key="ai_sev")
        a_q = f[1].text_input("검색 (항목코드·항목명)", key="ai_q")
        view = wide
        if only_diff:
            view = view[view["의견 갈림"]]
        if a_sev:
            view = view[view["중요도"].isin(a_sev)]
        if a_q:
            view = view[view["항목코드"].str.contains(a_q, case=False, regex=False) |
                        view["항목명"].str.contains(a_q, case=False, regex=False)]
        show = view.drop(columns=["의견 갈림"]).copy()

        cnt_col, btn_col = st.columns([5, 1])
        with cnt_col:
            st.markdown(f"**{len(show)}건** / 비교 항목 {len(wide)}건 · 의견 갈린 항목 {diff_count}건")
        with btn_col:
            csv_show = show.copy()
            for name in ai_names:
                csv_show[name] = csv_show[name].fillna("")
        st.caption("취약 일치 · 놓침(수동 취약, AI 양호) · AI만 취약(사람 양호, AI 취약) · "
                   "왼쪽부터 탐지율이 높은 AI 순입니다.")

        item_rows = []
        for _, r in show.iterrows():
            row = [r["항목코드"], r["항목명"], presentation_ui.severity_pill(r["중요도"]),
                   presentation_ui.result_text(r["최초 진단 결과"])]
            row += [presentation_ui.ai_mark_pill(r[name]) for name in ai_names]
            row.append(r["취약 판정 AI 수"])
            item_rows.append(row)
        header = ["항목코드", "항목명", "중요도", "최초 진단 결과"] + ai_names + ["취약 판정 AI 수"]
        item_table = presentation_ui.data_table(
            header, item_rows, col_styles=["text-align:left"] * (len(header) - 1))
        st.html(f'<div class="ppt-table-scroll">{item_table}</div>')
