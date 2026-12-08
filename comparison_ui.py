"""진단 비교 탭."""
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

import diagnosis_comparison as comparison
import presentation_ui as ui


def render(df: pd.DataFrame, ai: pd.DataFrame) -> None:
    ui.page_heading("진단 비교")
    items, names = comparison.comparison_items(df, ai)
    if items.empty:
        st.info("비교할 진단 결과가 없습니다.")
        return
    if not names:
        st.info("AI 보고서를 올리고 보고서 단계를 ‘AI 진단’으로 선택하세요.")
    score = comparison.ai_summary(comparison.ai_compare(df, ai))
    diff_count = int(items["비교 상태"].eq("결과 다름").sum())
    st.html(ui.comparison_banner(diff_count, len(items)))
    st.caption("일치율은 결과가 얼마나 비슷한지 나타냅니다. 진단의 정확도를 뜻하지 않습니다.")
    with st.expander("계산 방법"):
        st.markdown("수동과 각 AI가 모두 **취약 또는 양호**로 판정한 항목만 계산합니다. "
                    "진단 범위가 다르면 AI마다 비교 항목 수도 달라집니다.")
        st.markdown("- **결과 일치율**: 결과가 같은 항목 ÷ 공통 비교 항목\n"
                    "- **취약 항목 일치율**: 둘 다 취약인 항목 ÷ 둘 중 하나라도 취약인 항목\n"
                    "- **취약 건수**: 공통 비교 항목에서 각각 취약으로 판정한 건수")
        st.caption("N/A와 결과가 없는 항목은 계산에서 제외합니다. 계산할 항목이 없으면 —로 표시합니다. "
                   "여러 AI의 결과가 같아도 정답을 뜻하지는 않습니다.")
    ui.section_divider()
    if not score.empty:
        st.subheader("진단별 결과")
        for start in range(0, len(score), 3):
            chunk = score.iloc[start:start + 3]
            for col, (_, row) in zip(st.columns(len(chunk)), chunk.iterrows()):
                with col:
                    st.html(ui.comparison_card(str(row["AI"]), row["결과 일치율(%)"],
                                               row["취약 항목 일치율(%)"], int(row["수동 취약"]),
                                               int(row["AI 취약"]), int(row["비교 항목"])))
        ui.section_divider()
        st.subheader("결과 일치율")
        rates = ["결과 일치율(%)", "취약 항목 일치율(%)"]
        long = score.melt("AI", rates, "지표", "값")
        # None은 0으로 바꾸지 않는다. 막대를 그리지 않고 아래 표에 —로 표시한다.
        chart_data = long.dropna(subset=["값"])
        if chart_data.empty:
            st.info("일치율을 계산할 공통 항목이 없습니다.")
        else:
            base = alt.Chart(chart_data).encode(
                x=alt.X("AI:N", sort=names, title=None, axis=alt.Axis(labelAngle=0)),
                xOffset=alt.XOffset("지표:N", sort=rates),
                y=alt.Y("값:Q", title="%", scale=alt.Scale(domain=[0, 100])),
                tooltip=["AI:N", "지표:N", alt.Tooltip("값:Q", format=".1f")])
            st.altair_chart(base.mark_bar(cornerRadiusEnd=4).encode(
                color=alt.Color("지표:N", sort=rates, title=None,
                                scale=alt.Scale(domain=rates, range=["#516c91", "#8d82a6"]),
                                legend=alt.Legend(orient="top"))) +
                base.mark_text(dy=-9, fontSize=13, fontWeight=700).encode(text=alt.Text("값:Q", format=".1f")),
                width="stretch")
        st.caption("막대가 없는 값은 아래 표에서 —로 표시합니다.")
        ui.section_divider()
        st.subheader("결과 요약")
        columns = ["AI", "비교 항목", "수동 취약", "AI 취약", "결과 같음", "결과 다름"] + rates
        fmt = lambda value: f"{value:.1f}%" if pd.notna(value) else "—"
        rows = [[escape(str(row[c])) if c == "AI" else fmt(row[c]) if c in rates else int(row[c])
                 for c in columns] for _, row in score.iterrows()]
        st.html(ui.data_table([c.replace("(%)", "") for c in columns], rows))
        st.caption("수동 취약과 AI 취약 건수는 각 행의 공통 비교 항목에서 집계합니다.")
        excluded = ["AI", "수동 N/A", "AI N/A", "수동 결과 없음", "AI 결과 없음"]
        st.html(ui.data_table(excluded, [[escape(str(row[c])) if c == "AI" else int(row[c])
                                        for c in excluded] for _, row in score.iterrows()]))
        st.caption("위 제외 건수는 현재 선택한 영역의 전체 항목에서 각각 셉니다. "
                   "같은 항목이 양쪽 건수에 포함될 수 있습니다.")
        ui.section_divider()

    st.subheader("항목별 비교")
    only_diff = st.toggle("결과가 다른 항목만 보기", value=False, key="ai_only_diff")
    fields = st.columns([2, 3])
    severity = fields[0].multiselect("중요도", ["상", "중", "하"], key="ai_sev")
    query = fields[1].text_input("검색 (대상·항목코드·항목명)", key="ai_q")
    view = items
    if only_diff:
        view = view[view["비교 상태"] == "결과 다름"]
    if severity:
        view = view[view["중요도"].isin(severity)]
    if query:
        view = view[view[["대상", "항목코드", "항목명"]].apply(
            lambda col: col.str.contains(query, case=False, regex=False)).any(axis=1)]
    result_cols = [f"ai_result_{i}" for i in range(len(names))]
    columns = ["영역", "대상", "항목코드", "항목명", "중요도", "수동 진단"] + result_cols + ["비교 상태", "N/A 수", "결과 없음 수"]
    headers = ["영역", "대상", "항목코드", "항목명", "중요도", "수동 진단"] + names + ["비교 상태", "N/A 수", "결과 없음 수"]
    count_col, download_col = st.columns([5, 1])
    count_col.markdown(f"**{len(view)}건** / 전체 {len(items)}건 · 결과가 다른 항목 {diff_count}건")
    export = view[columns].copy()
    export.columns = headers
    download_col.download_button("CSV로 내려받기", export.to_csv(index=False).encode("utf-8-sig"),
                                 "진단비교.csv", "text/csv", key="comparison_download")
    st.caption("취약과 양호가 함께 나온 항목은 ‘결과 다름’으로 표시합니다. "
               "N/A와 결과 없음은 따로 표시하며, AI는 업로드순입니다.")
    rows = []
    for _, row in view.iterrows():
        cells = [escape(str(row[c])) for c in ["영역", "대상", "항목코드", "항목명"]]
        cells.append(ui.severity_pill(row["중요도"]))
        cells.extend(ui.result_text(row[c]) for c in ["수동 진단"] + result_cols)
        state = escape(row["비교 상태"])
        if row["비교 상태"] == "결과 다름":
            state = f'<span style="color:{ui.WARN};font-weight:700">{state}</span>'
        cells += [state, int(row["N/A 수"]), int(row["결과 없음 수"])]
        rows.append(cells)
    if not rows:
        st.info("조건에 맞는 항목이 없습니다.")
    else:
        table = ui.data_table([escape(h) for h in headers], rows)
        st.html(f'<div class="ppt-table-scroll">{table}</div>')
