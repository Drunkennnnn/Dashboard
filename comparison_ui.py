"""AI 자동화 진단: 전체 분포, 도구별 상세, 항목별 비교."""
from html import escape
import json

import altair as alt
import pandas as pd
import streamlit as st

import diagnosis_comparison as comparison
import presentation_ui as ui


RESULT_COLORS = {"취약": ui.VULN, "양호": ui.GOOD, "기타": ui.MUTED,
                 "N/A": ui.MUTED, comparison.NO_RESULT: "#d9cdbd"}

# 파일 이름에서 뽑은 AI 이름을 발표자료 표기로 바꾼다.
# 키는 띄어쓰기·대소문자·'-'·'_' 를 무시한 값이다. 목록에 없는 AI는 이름을 그대로 쓴다.
AI_DISPLAY_NAMES = {
    "wapt": "WAPT",
    "pentagi": "PentAGI",
    "claudebughunter": "Claude Bug Hunter",
    "artex": "ARTEX",
    "infraguard": "AI-Infra-Guard",
    "aiinfraguard": "AI-Infra-Guard",
}


def _ai_key(name: str) -> str:
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def apply_ai_display_names(ai: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """AI 이름을 발표자료 표기로 바꾸고 이름 목록을 돌려준다."""
    if "AI" not in ai.columns:
        return ai, []
    ai = ai.copy()
    ai["AI"] = ai["AI"].map(lambda name: AI_DISPLAY_NAMES.get(_ai_key(name), name))
    return ai, list(ai["AI"].drop_duplicates())


def sort_ai_names(counts: pd.DataFrame, names: list[str]) -> list[str]:
    """취약 → 양호 → 기타(미확정·N/A·판정보류) 개수 내림차순, 모두 같으면 이름 알파벳순."""
    by_name = merge_other(counts).set_index("진단")
    def key(name: str) -> tuple:
        row = by_name.loc[name]
        return (-int(row["취약"]), -int(row["양호"]), -int(row[comparison.OTHER]), name.lower())
    return sorted(names, key=key)


def shown_results(counts: pd.DataFrame) -> list[str]:
    """기타·N/A 판정은 실제로 있을 때만 범례와 카드에 넣는다."""
    return [result for result in comparison.RESULTS
            if result not in (comparison.OTHER, "N/A") or int(counts[result].sum()) > 0]


def merge_other(counts: pd.DataFrame) -> pd.DataFrame:
    """전체 비교 막대에서는 N/A를 기타(미확정·N/A·판정보류)로 합친다."""
    merged = counts.copy()
    merged[comparison.OTHER] += merged["N/A"]
    merged["N/A"] = 0
    return merged


def distribution_chart(counts: pd.DataFrame, total: int) -> alt.LayerChart:
    """수동·AI 모두 같은 길이와 색상으로 표시하는 가로 누적 막대."""
    results = shown_results(counts)
    rows = []
    for _, source in counts.iterrows():
        start = 0
        for result in results:
            count = int(source[result])
            rows.append({"진단 ID": source["진단 ID"], "진단": source["진단"], "결과": result,
                         "건수": count, "시작": start, "끝": start + count, "중앙": start + count / 2})
            start += count
    labels = dict(zip(counts["진단 ID"], counts["진단"]))
    base = alt.Chart(pd.DataFrame(rows)).encode(
        y=alt.Y("진단 ID:N", sort=counts["진단 ID"].tolist(), title=None,
                axis=alt.Axis(labelExpr=json.dumps(labels, ensure_ascii=False) + "[datum.label]",
                              labelLimit=260, labelPadding=14, ticks=False, domain=False)),
        tooltip=[alt.Tooltip("진단:N"), alt.Tooltip("결과:N"), alt.Tooltip("건수:Q", format="d")])
    bars = base.mark_bar(size=32).encode(
        x=alt.X("시작:Q", title="진단 항목 수", scale=alt.Scale(domain=[0, max(total, 1)], nice=False),
                axis=alt.Axis(tickMinStep=1)), x2="끝:Q",
        color=alt.Color("결과:N", title=None, sort=results,
                        scale=alt.Scale(domain=results, range=[RESULT_COLORS[r] for r in results]),
                        legend=alt.Legend(orient="bottom")))
    text = base.transform_filter(alt.datum["건수"] > 0).mark_text(fontSize=14, fontWeight=700).encode(
        x=alt.X("중앙:Q", scale=alt.Scale(domain=[0, max(total, 1)], nice=False)), text=alt.Text("건수:Q", format="d"),
        color=alt.condition(alt.FieldOneOfPredicate(field="결과", oneOf=["기타", "N/A", comparison.NO_RESULT]),
                            alt.value("#46392e"), alt.value("white")))
    return (bars + text).properties(height=max(110, len(counts) * 58))


def render(df: pd.DataFrame, ai: pd.DataFrame) -> None:
    ui.page_heading("AI 자동화 진단")
    target = ("웹", "사용자 쇼핑몰")
    scoped_manual = comparison.select_target(df, target)
    scoped_ai = comparison.select_target(ai, target)
    if scoped_manual.empty and scoped_ai.empty:
        st.info("비교할 진단 결과가 없습니다.")
        return
    scoped_ai, names = apply_ai_display_names(scoped_ai)
    items, names = comparison.comparison_items(scoped_manual, scoped_ai, names)
    counts = comparison.result_counts(items, names)
    # 개수 기준으로 순서를 정한 뒤 그 순서로 다시 계산해, 막대·선택 상자·표가 모두 같은 순서가 되게 한다.
    sorted_names = sort_ai_names(counts, names)
    if sorted_names != names:
        items, names = comparison.comparison_items(scoped_manual, scoped_ai, sorted_names)
        counts = comparison.result_counts(items, names)
    st.subheader("전체 비교")
    st.caption(f"{target[0]} · {target[1]} · 전체 {len(items)}개 항목")
    st.altair_chart(distribution_chart(merge_other(counts), len(items)), width="stretch")
    st.caption("한 항목에서 취약점이 여러 건 나와도 1개 항목으로 셉니다. "
               "‘기타’는 미확정·N/A·판정보류를 합친 것입니다. "
               "보고서에 판정이 없거나 해당 항목이 없으면 ‘진단 결과 없음’으로 표시합니다.")
    ui.section_divider()
    if names:
        _render_ai_details(items, scoped_ai, names, counts)
    else:
        st.info("AI 보고서를 올리면 도구별 상세 결과를 볼 수 있습니다.")
    ui.section_divider()
    _render_all_items(items, names)


def _render_ai_details(items: pd.DataFrame, ai: pd.DataFrame, names: list[str], counts: pd.DataFrame) -> None:
    st.subheader("AI별 상세 결과")
    if st.session_state.get("detail_ai") not in names:
        st.session_state["detail_ai"] = names[0]
    selected = st.selectbox("AI 도구", names, key="detail_ai")
    index = names.index(selected)
    count = counts[counts["진단 ID"] == f"ai_result_{index}"].iloc[0]
    st.markdown(f"**{escape(selected)}** · 선택한 대상 {len(items)}개 항목")
    results = shown_results(counts)
    ui.metric_cards([(result, f"{int(count[result]):,}", "개 항목", result if result in ["취약", "양호"] else "")
                     for result in results])
    detail = comparison.ai_details(items, ai, selected, index)
    st.space(48)
    with st.container(border=True):
        st.markdown("**결과 분포**")
        dist_col, note_col = st.columns([1, 2], gap="large")
        with dist_col:
            distribution = pd.DataFrame([{"결과": result, "건수": int(count[result])}
                                         for result in results if count[result] > 0])
            if not distribution.empty:
                ring = alt.Chart(distribution).mark_arc(innerRadius=55, outerRadius=85).encode(
                    theta=alt.Theta("건수:Q"),
                    color=alt.Color("결과:N", sort=results, title=None,
                                    scale=alt.Scale(domain=results, range=[RESULT_COLORS[r] for r in results]),
                                    legend=alt.Legend(orient="bottom")),
                    tooltip=["결과:N", alt.Tooltip("건수:Q", format="d")])
                st.altair_chart(ring.properties(height=250), width="stretch")
        with note_col:
            st.caption("선택한 AI의 보고서에 기록된 판정입니다.")
            st.caption("N/A는 보고서에 해당 없음으로 표시된 항목입니다. "
                       "진단 결과 없음은 판정이 비어 있거나 이 AI의 보고서에 없는 항목입니다.")
    filters = st.columns([2, 2, 3])
    results = filters[0].multiselect("진단 결과", comparison.RESULTS, key="detail_results")
    severity = filters[1].multiselect("중요도", ["상", "중", "하"], key="detail_severity")
    query = filters[2].text_input("검색 (대상·항목코드·항목명)", key="detail_query")
    view = detail
    if results:
        view = view[view["진단 결과"].isin(results)]
    if severity:
        view = view[view["중요도"].isin(severity)]
    view = _search(view, query)
    st.caption("필터는 아래 항목 목록에 적용됩니다. 위 요약은 선택한 대상의 전체 결과입니다.")
    left, right = st.columns([5, 1])
    left.markdown(f"**{len(view)}건** / 전체 {len(detail)}건")
    right.download_button("CSV로 내려받기", view.to_csv(index=False).encode("utf-8-sig"),
                          "AI상세결과.csv", "text/csv", key="detail_download")
    if view.empty:
        st.info("조건에 맞는 항목이 없습니다.")
    else:
        rows = [[escape(str(row[c])) for c in ["영역", "대상", "항목코드", "항목명"]] +
                [ui.severity_pill(row["중요도"]), ui.result_text(row["진단 결과"])] for _, row in view.iterrows()]
        st.html('<div class="ppt-table-scroll">' + ui.data_table(list(detail.columns), rows) + '</div>')


def _search(frame: pd.DataFrame, query: str) -> pd.DataFrame:
    if not query:
        return frame
    return frame[frame[["대상", "항목코드", "항목명"]].apply(
        lambda col: col.str.contains(query, case=False, regex=False)).any(axis=1)]


def _render_all_items(items: pd.DataFrame, names: list[str]) -> None:
    diff_count = int(items["비교 상태"].eq("결과 다름").sum())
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
