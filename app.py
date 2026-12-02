"""취약점 진단 프로젝트 대시보드 (Streamlit).

실행:  streamlit run app.py
"""
from __future__ import annotations

import os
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

BASE = Path(__file__).parent
C_FIRST, C_AFTER = "#2a78d6", "#eb6834"           # 최초 진단 / 이행 점검
C_STATUS = {"조치 완료": "#0ca30c", "미조치": "#d03b3b", "미점검": "#898781"}
C_AI = {core.AI_MATCH_VULN: "#0ca30c", core.AI_MISSED: "#d03b3b", core.AI_EXTRA: "#e8a317"}   # AI 비교
PHASES = ["최초 진단", "이행 점검"]

st.set_page_config(page_title="취약점 진단 프로젝트 대시보드", page_icon="🛡️", layout="wide", initial_sidebar_state="expanded")
presentation_ui.apply_theme()

# set_page_config 는 Streamlit 화면 명령 중 가장 먼저 와야 하므로, 파일 확인은 그 뒤에 한다
if not hasattr(report_data, "load_uploaded_reports") or not hasattr(report_data, "PHASES"):
    st.error("report_data.py 내용이 올바르지 않습니다(예전 파일이거나 다른 파일 내용이 들어 있음). "
             "아래 경로의 파일을 새 report_data.py로 바꿔 주세요.\n\n"
             f"`{report_data.__file__}`")
    st.stop()


# ───────────────────────── 데이터 ─────────────────────────
@st.cache_data(max_entries=3)
def read_reports(files: tuple[tuple[str, str, str, bytes], ...]) -> pd.DataFrame:
    return report_data.load_uploaded_reports(files)


@st.cache_data(max_entries=3)
def read_ai_reports(files: tuple[tuple[str, str, str, bytes], ...]) -> pd.DataFrame:
    return report_data.load_ai_reports(files)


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
    st.session_state["_rerun_after_clear"] = True   # 아래 try 밖에서 화면을 처음부터 다시 그린다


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
        return None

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

    n_first = sum(1 for f in files if f[2] == report_data.PHASE_FIRST)
    n_after = sum(1 for f in files if f[2] == report_data.PHASE_AFTER)
    st.sidebar.caption(f"최초 진단 {n_first}개 · 이행점검 {n_after}개 · AI 진단 {len(ai_files)}개")
    if n_after == 0:
        st.sidebar.info("이행점검 결과보고서가 없어 최초 취약 항목은 모두 '미점검'으로 표시됩니다.")
    return core.normalize(read_reports(tuple(files))), read_ai_reports(tuple(ai_files))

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

st.sidebar.header("등급 가중치")
st.sidebar.caption("항목 중요도")
sev_w = {s: st.sidebar.number_input(f"중요도 {s}", 0.0, 10.0, v, 0.5, key=f"sev_{s}")
         for s, v in zip(core.SEVERITY_ORDER, (3.0, 2.0, 1.0))}
st.sidebar.caption("진단 영역")
dom_w = {d: st.sidebar.number_input(d, 0.0, 10.0, 1.0, 0.5, key=f"dom_{d}") for d in domains}

# ───────────────────────── 본문 ─────────────────────────
if df.empty:
    st.info("선택한 영역에 데이터가 없습니다.")
    st.stop()

dom_sum = core.summarize(df, "영역", sev_w)
tgt_sum = core.summarize(df, "대상", sev_w)
tab_over, tab_remediation, tab_grade, tab_items, tab_ai = st.tabs(
    ["전체 결과", "이행 현황", "등급", "취약 항목", "AI 진단"])

# ── 발표자료와 같은 진단 결과 화면 ──
with tab_over:
    sub_over, sub_cloud, sub_infra, sub_web, sub_target = st.tabs(["종합", "Cloud", "Infra", "WEB", "진단 대상 상세"])
    with sub_over:
        presentation_ui.render_overview(df)
    with sub_cloud:
        presentation_ui.render_cloud(df)
    with sub_infra:
        presentation_ui.render_infra(df)
    with sub_web:
        presentation_ui.render_web(df)
    with sub_target:
        targets = list(df.groupby(["영역", "대상"], sort=False))
        selected = st.selectbox("진단 대상", range(len(targets)),
                                format_func=lambda index: f"{targets[index][0][0]} · {targets[index][0][1]}")
        if selected is not None:
            presentation_ui.render_target_detail(targets[selected][1])

# ── 이행 현황 ──
with tab_remediation:
    presentation_ui.page_heading("이행 점검 현황")
    first_v = int(dom_sum["최초 취약"].sum())
    done = int(dom_sum["조치 완료"].sum())
    left = int(dom_sum["미조치"].sum() + dom_sum["미점검"].sum())
    k = st.columns(4)
    k[0].metric("진단 항목", f"{int(dom_sum['진단 항목'].sum()):,}")
    k[1].metric("최초 취약", f"{first_v:,}")
    k[2].metric("조치 완료", f"{done:,}", help="이행점검에서 양호로 바뀐 항목")
    k[3].metric("조치율", f"{done / first_v * 100:.1f}%" if first_v else "-", f"남은 취약 {left}건", delta_color="off")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("영역별 취약 건수: 최초 진단 → 이행 점검")
        long = pd.concat([
            dom_sum.assign(단계="최초 진단", 취약=dom_sum["최초 취약"]),
            dom_sum.assign(단계="이행 점검", 취약=dom_sum["미조치"] + dom_sum["미점검"]),
        ])[["영역", "단계", "취약"]]
        base = alt.Chart(long).encode(
            x=alt.X("영역:N", sort=domains, title=None, axis=alt.Axis(labelAngle=0)),
            xOffset=alt.XOffset("단계:N", sort=PHASES),
            y=alt.Y("취약:Q", title="취약 건수"),
            tooltip=["영역", "단계", "취약"])
        bars = base.mark_bar(cornerRadiusEnd=4).encode(
            color=alt.Color("단계:N", sort=PHASES, title=None,
                            scale=alt.Scale(domain=PHASES, range=[C_FIRST, C_AFTER]),
                            legend=alt.Legend(orient="top")))
        st.altair_chart(bars + base.mark_text(dy=-8).encode(text="취약:Q"))
        st.caption("이행 점검 막대는 미조치 + 미점검(아직 점검 전) 건수입니다.")
    with c2:
        st.subheader("대상별 조치 상태")
        long = tgt_sum.melt("대상", core.STATUS_ORDER, "조치 상태", "건수")
        long["순서"] = long["조치 상태"].map({s: i for i, s in enumerate(core.STATUS_ORDER)})
        st.altair_chart(alt.Chart(long).mark_bar(stroke="white", strokeWidth=1).encode(
            y=alt.Y("대상:N", sort=list(tgt_sum["대상"]), title=None),
            x=alt.X("건수:Q", title="최초 취약 항목 수"),
            color=alt.Color("조치 상태:N", title=None,
                            scale=alt.Scale(domain=core.STATUS_ORDER, range=[C_STATUS[s] for s in core.STATUS_ORDER]),
                            legend=alt.Legend(orient="top")),
            order="순서:Q", tooltip=["대상", "조치 상태", "건수"]))

    with st.expander("표로 보기"):
        st.dataframe(tgt_sum[["대상", "진단 항목", "최초 취약", "조치 완료", "미조치", "미점검", "조치율(%)"]], hide_index=True)

# ── 등급 ──
with tab_grade:
    presentation_ui.page_heading("등급 변화")
    st.caption("등급표: A 양호 80% 이상 / B 보통 50~80% 미만 / C 취약 50% 미만. "
               "가중 양호율 = 양호 항목 가중치 합 ÷ (양호+취약) 항목 가중치 합, N/A 제외. 가중치는 사이드바에서 조정합니다.")
    o_first = core.overall_rate(dom_sum, "최초 가중 양호율(%)", dom_w)
    o_after = core.overall_rate(dom_sum, "이행 후 가중 양호율(%)", dom_w)
    k = st.columns(2 + len(dom_sum))
    k[0].metric("종합 등급 (최초)", f"{core.grade(o_first)} · {o_first:.1f}%" if o_first is not None else "-")
    k[1].metric("종합 등급 (이행 후)", f"{core.grade(o_after)} · {o_after:.1f}%" if o_after is not None else "-",
                f"{o_after - o_first:+.1f}%p" if None not in (o_first, o_after) else None)
    for col, (_, r) in zip(k[2:], dom_sum.iterrows()):
        col.metric(r["영역"], f"{r['최초 등급']} → {r['이행 후 등급']}", f"{r['이행 후 가중 양호율(%)']:.1f}%", delta_color="off")

    st.subheader("영역별 가중 양호율")
    long = pd.concat([
        dom_sum.assign(단계="최초 진단", 양호율=dom_sum["최초 가중 양호율(%)"]),
        dom_sum.assign(단계="이행 점검", 양호율=dom_sum["이행 후 가중 양호율(%)"]),
    ])[["영역", "단계", "양호율"]].round(1)
    bars = alt.Chart(long).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("영역:N", sort=domains, title=None, axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("단계:N", sort=PHASES),
        y=alt.Y("양호율:Q", title="가중 양호율(%)", scale=alt.Scale(domain=[0, 100])),
        color=alt.Color("단계:N", sort=PHASES, title=None,
                        scale=alt.Scale(domain=PHASES, range=[C_FIRST, C_AFTER]), legend=alt.Legend(orient="top")),
        tooltip=["영역", "단계", "양호율"])
    lines = pd.DataFrame({"기준": [core.GRADE_A, core.GRADE_B], "라벨": ["A 기준 80%", "B 기준 50%"]})
    rule = alt.Chart(lines).mark_rule(strokeDash=[4, 4], color="#52514e").encode(y="기준:Q")
    text = alt.Chart(lines).mark_text(align="right", dx=-4, dy=-6, color="#52514e").encode(
        y="기준:Q", x=alt.value("width"), text="라벨:N")
    st.altair_chart(bars + rule + text)

    st.subheader("대상별 등급")
    cols = ["대상", "진단 항목", "최초 양호율(%)", "최초 가중 양호율(%)", "최초 등급",
            "이행 후 양호율(%)", "이행 후 가중 양호율(%)", "이행 후 등급"]
    st.dataframe(tgt_sum[cols].round(1), hide_index=True)

# ── 취약 항목 ──
with tab_items:
    presentation_ui.page_heading("취약 항목")
    vuln = df[df["최초 진단 결과"] == "취약"]
    f = st.columns([2, 2, 2, 3])
    s_tgt = f[0].multiselect("대상", list(vuln["대상"].unique()))
    s_sev = f[1].multiselect("중요도", core.SEVERITY_ORDER)
    s_st = f[2].multiselect("조치 상태", core.STATUS_ORDER)
    q = f[3].text_input("검색 (항목코드·항목명)")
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
    st.caption(f"{len(view)}건 / 최초 취약 {len(vuln)}건")
    show = view[["영역", "대상", "항목코드", "항목명", "중요도", "최초 진단 결과", "이행 점검 결과", "조치 상태"]]
    st.dataframe(show, hide_index=True, height=520)
    st.download_button("CSV로 내려받기", show.to_csv(index=False).encode("utf-8-sig"), "취약항목.csv", "text/csv")

# ── AI 진단: AI 보고서(여러 개)를 최초 진단(사람)과 비교 ──
AI_MARK = {core.AI_MATCH_VULN: "✅ 취약 일치", core.AI_MATCH_GOOD: "· 양호 일치",
           core.AI_MISSED: "❌ 놓침", core.AI_EXTRA: "⚠️ AI만 취약",
           core.AI_EXCLUDED: "N/A", core.AI_NOT_RUN: "미진단"}

with tab_ai:
    presentation_ui.page_heading("AI 진단 비교")
    cmp_df = core.ai_compare(df, ai_all)
    if cmp_df.empty:
        st.info("AI 진단 보고서가 없습니다. 사이드바에서 AI 보고서를 올리고 **보고서 단계를 'AI 진단'**으로 고른 뒤 "
                "**AI 이름**을 적어 주세요. 비교할 대상(사용자 쇼핑몰)의 최초 진단 보고서도 함께 올려야 합니다.")
    else:
        ai_names = list(cmp_df["AI"].unique())
        st.caption("최초 진단(사람) 결과를 정답으로 보고 AI별 결과를 비교합니다. "
                   "탐지율 = 사람이 찾은 취약 중 AI도 찾은 비율 · 정확도 = AI가 취약이라 한 것 중 사람도 취약으로 본 비율 · "
                   "N/A와 AI 보고서에 없는 항목은 계산에서 뺍니다.")

        # ① AI별 성적표
        score = core.ai_summary(cmp_df, "AI")
        k = st.columns(min(len(score), 4))
        for i, (_, r) in enumerate(score.iterrows()):
            fmt = lambda v: f"{v:.1f}%" if pd.notna(v) else "-"
            k[i % len(k)].metric(r["AI"], f"탐지율 {fmt(r['탐지율(%)'])}",
                                 f"정확도 {fmt(r['정확도(%)'])} · 놓침 {r[core.AI_MISSED]} · AI만 {r[core.AI_EXTRA]}",
                                 delta_color="off")

        c1, c2 = st.columns(2)
        with c1:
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
                                scale=alt.Scale(domain=rate_cols, range=["#2a78d6", "#0ca30c", "#898781"]),
                                legend=alt.Legend(orient="top"))) + base.mark_text(dy=-8, fontSize=11).encode(text="값:Q"))
        with c2:
            st.subheader("AI별 취약 판정 비교")
            cats = [core.AI_MATCH_VULN, core.AI_MISSED, core.AI_EXTRA]
            long = score.melt("AI", cats, "비교 결과", "건수")
            long["순서"] = long["비교 결과"].map({c: i for i, c in enumerate(cats)})
            st.altair_chart(alt.Chart(long).mark_bar(stroke="white", strokeWidth=1).encode(
                y=alt.Y("AI:N", sort=ai_names, title=None),
                x=alt.X("건수:Q", title="항목 수"),
                color=alt.Color("비교 결과:N", title=None,
                                scale=alt.Scale(domain=cats, range=[C_AI[c] for c in cats]),
                                legend=alt.Legend(orient="top")),
                order="순서:Q", tooltip=["AI", "비교 결과", "건수"]))
            st.caption("'둘 다 양호' 항목은 막대에서 뺐습니다.")
        st.dataframe(score, hide_index=True)

        # ② 항목별로 AI들을 나란히 비교
        st.subheader("항목별 비교 (AI 나란히 보기)")
        info_cols = [c for c in ["영역", "대상", "항목코드", "항목명", "중요도", "최초 진단 결과"] if c in cmp_df.columns]
        wide = cmp_df.pivot_table(index=info_cols, columns="AI", values="AI 비교", aggfunc="first", sort=False)
        wide = wide.reindex(columns=ai_names).reset_index()
        compared = wide[ai_names].isin([core.AI_MATCH_VULN, core.AI_MATCH_GOOD, core.AI_MISSED, core.AI_EXTRA])
        found = wide[ai_names].isin([core.AI_MATCH_VULN, core.AI_EXTRA])
        wide["취약 판정 AI 수"] = found.sum(axis=1).astype(str) + " / " + compared.sum(axis=1).astype(str)
        wide["의견 갈림"] = wide[ai_names].isin([core.AI_MISSED, core.AI_EXTRA]).any(axis=1)

        f = st.columns([3, 3, 3])
        only_diff = f[0].toggle("사람과 다르게 본 AI가 있는 항목만", value=True, key="ai_only_diff")
        a_sev = f[1].multiselect("중요도", core.SEVERITY_ORDER, key="ai_sev")
        a_q = f[2].text_input("검색 (항목코드·항목명)", key="ai_q")
        view = wide
        if only_diff:
            view = view[view["의견 갈림"]]
        if a_sev:
            view = view[view["중요도"].isin(a_sev)]
        if a_q:
            view = view[view["항목코드"].str.contains(a_q, case=False, regex=False) |
                        view["항목명"].str.contains(a_q, case=False, regex=False)]
        show = view.drop(columns=["의견 갈림"]).copy()
        for name in ai_names:
            show[name] = show[name].map(AI_MARK).fillna("")
        st.caption(f"{len(show)}건 / 비교 항목 {len(wide)}건 · ✅ 취약 일치 · ❌ 놓침(사람 취약, AI 양호) · "
                   "⚠️ AI만 취약(사람 양호, AI 취약)")
        st.dataframe(show, hide_index=True, height=520)
        st.download_button("CSV로 내려받기", show.to_csv(index=False).encode("utf-8-sig"),
                           "AI진단_비교.csv", "text/csv", key="ai_csv")
