"""Presentation-inspired result views for the Streamlit dashboard.

The visual language follows slides 13, 15, 16, and 24 of the interim report.
All displayed counts come from the currently selected dashboard data.
"""
from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

import core


DOMAIN_LABELS = {"클라우드": "Cloud", "인프라": "Infra", "웹": "WEB"}
PRESENTATION_DOMAIN_ORDER = ("클라우드", "인프라", "웹")
DOMAIN_COLORS = {"클라우드": "#8a6a50", "인프라": "#7a7066", "웹": "#cdb79b"}
GRADE_NAMES = {"A": "양호", "B": "보통", "C": "취약", "-": "미산정"}
GRADE_COLORS = {"A": "#718d50", "B": "#b86e00", "C": "#bf3b2b", "-": "#8b7b6e"}


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _render(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def apply_theme() -> None:
    """Apply the slide's palette and spacing to Streamlit's shell."""
    _render("""
<style>
  :root { --ppt-bg:#fcfaf5; --ppt-card:#f4eee4; --ppt-ink:#3d2b1f;
          --ppt-muted:#8b7b6e; --ppt-red:#bf3b2b; --ppt-orange:#d98a1f;
          --ppt-track:#ddd3c6; }
  html, body, [class*="st-"] { font-family:"맑은 고딕", "Malgun Gothic", sans-serif; }
  [data-testid="stAppViewContainer"], [data-testid="stHeader"] { background:var(--ppt-bg); }
  [data-testid="stMainBlockContainer"] { max-width:1540px; padding:2.2rem 3.3rem 4rem; }
  [data-testid="stSidebar"] { background:var(--ppt-card); }
  [data-testid="stExpandSidebarButton"] * { visibility:hidden; }
  [data-testid="stExpandSidebarButton"]::after { content:"☰"; visibility:visible;
    font:700 1.45rem "Malgun Gothic", sans-serif; color:#3d2b1f; }
  [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3,
  [data-testid="stMainBlockContainer"] { color:var(--ppt-ink); }
  [data-baseweb="tab-list"] { gap:.3rem; border-bottom:1px solid #e6ded2; }
  [data-baseweb="tab"] { color:#7a7066; font-weight:700; font-size:.96rem;
                          padding:.7rem .9rem; }
  [aria-selected="true"][data-baseweb="tab"] { color:var(--ppt-red); }
  [data-testid="stVerticalBlock"] > div:has(> .ppt-page-heading) { margin-bottom:0; }
  .ppt-page-heading { margin:-.6rem 0 1.9rem; }
  .ppt-page-heading h1 { font-size:3rem; line-height:1.18; letter-spacing:-.045em;
                         font-weight:800; color:var(--ppt-ink); margin:0 0 .52rem; }
  .ppt-page-heading p { color:#8f6741; font-size:1.32rem; line-height:1.45;
                        font-weight:700; margin:0; }
  .ppt-card { background:var(--ppt-card); border-radius:16px; color:var(--ppt-ink); }
  .ppt-metric { min-height:164px; padding:22px 26px 18px; }
  .ppt-metric-label { font-size:1.5rem; font-weight:800; margin-bottom:8px; }
  .ppt-metric-value { font-size:2.55rem; line-height:1.1; font-weight:800; letter-spacing:-.03em; }
  .ppt-metric-value.red { color:var(--ppt-red); }
  .ppt-metric-value.tan { color:#8f6741; }
  .ppt-metric-note { color:var(--ppt-muted); font-size:.96rem; margin-top:6px; }
  .ppt-panel { padding:23px 29px 20px; min-height:370px; }
  .ppt-panel h2 { font-size:1.45rem; line-height:1.3; font-weight:800;
                  margin:0 0 19px; color:var(--ppt-ink); }
  .ppt-legend { display:flex; justify-content:flex-end; gap:1.1rem;
                color:var(--ppt-muted); font-size:.92rem; margin-top:-44px; margin-bottom:35px; }
  .ppt-key { display:inline-block; width:15px; height:15px; margin-right:6px;
             vertical-align:-2px; background:var(--key-color); }
  .ppt-dot { display:inline-block; width:13px; height:13px; border-radius:50%;
             margin-right:8px; vertical-align:-1px; background:var(--dot); }
  .ppt-chart { display:flex; align-items:end; gap:1.2rem; height:180px;
               padding:18px 8px 0; border-bottom:1px solid #e6ded2;
               background:repeating-linear-gradient(to top, transparent 0,
                 transparent calc(25% - 1px), #e6ded2 calc(25% - 1px), #e6ded2 25%); }
  .ppt-bar-group { display:flex; flex:1; min-width:0; height:100%;
                   flex-direction:column; justify-content:end; align-items:center; }
  .ppt-bar-value { font-size:1.22rem; font-weight:800; white-space:nowrap; margin-bottom:7px; }
  .ppt-bar { width:min(66%, 110px); background:var(--bar-color); height:var(--bar-height); min-height:2px; }
  .ppt-bar-label { font-size:1.03rem; color:#4d3c30; margin-top:13px; text-align:center; }
  .ppt-chart-note { color:var(--ppt-muted); font-size:.89rem; margin-top:12px; line-height:1.5; }
  .ppt-detail-left { min-height:493px; padding:26px 29px 20px; }
  .ppt-detail-right { min-height:493px; padding:25px 31px 20px; }
  .ppt-kicker { color:var(--ppt-muted); font-size:1rem; margin:0 0 14px; }
  .ppt-grade-line { display:flex; align-items:center; gap:22px; }
  .ppt-grade-badge { width:125px; height:125px; flex:none; border-radius:24px;
                     display:grid; place-items:center; color:#fff; font-size:4.1rem;
                     font-weight:800; background:var(--grade-color); }
  .ppt-grade-name { font-size:1.8rem; font-weight:800; line-height:1.25; }
  .ppt-grade-rate-label { color:var(--ppt-muted); font-size:1rem; margin-top:4px; }
  .ppt-grade-rate { font-size:2.2rem; font-weight:800; }
  .ppt-divider { border-top:1px solid #e6ded2; margin:24px 0 20px; }
  .ppt-summary-row { display:flex; align-items:center; gap:8px;
                     font-size:1.12rem; margin:14px 0; }
  .ppt-summary-row .count { margin-left:auto; font-weight:800; font-size:1.35rem; }
  .ppt-small-note { color:var(--ppt-muted); font-size:.96rem; line-height:1.4; margin-top:24px; }
  .ppt-detail-title { font-size:1.45rem; font-weight:800; margin:0 0 29px; }
  .ppt-progress-row { margin:0 0 27px; }
  .ppt-progress-head { display:flex; align-items:baseline; justify-content:space-between;
                       gap:12px; margin-bottom:9px; }
  .ppt-progress-label { font-size:1.2rem; font-weight:700; }
  .ppt-progress-count { color:var(--ppt-muted); font-size:.98rem; white-space:nowrap; }
  .ppt-progress-count strong { color:var(--ppt-red); }
  .ppt-track { height:19px; width:100%; background:var(--ppt-track); }
  .ppt-fill { height:100%; width:var(--fill-width); background:var(--fill-color); }
  .ppt-chips { display:flex; flex-wrap:wrap; gap:4px; margin-top:14px; }
  .ppt-chip { display:inline-grid; place-items:center; width:31px; height:32px;
              background:var(--grade-color); color:#fff; border-radius:5px;
              font-weight:800; }
  .ppt-infra-row { display:grid; grid-template-columns:145px minmax(80px,1fr) 84px 94px 130px;
                   align-items:center; gap:13px; margin:0 0 18px; }
  .ppt-infra-label { font-size:1.13rem; font-weight:700; }
  .ppt-infra-rate { font-size:1.12rem; font-weight:800; text-align:right; }
  .ppt-infra-pill { border-radius:999px; padding:6px 9px; text-align:center;
                    color:var(--grade-color); background:var(--pill-bg);
                    font-size:.91rem; font-weight:800; }
  .ppt-infra-count { color:var(--ppt-muted); font-size:.87rem; white-space:nowrap; }
  .ppt-page-heading.compact { margin:0 0 1rem; }
  .ppt-page-heading.compact h1 { font-size:2rem; font-weight:650; letter-spacing:-.025em; }
  .ppt-page-heading.compact p { font-size:1rem; font-weight:500; }
  .ppt-detail-left.compact, .ppt-detail-right.compact { min-height:0; padding:18px 22px; }
  .ppt-detail-left.compact .ppt-kicker { margin-bottom:8px; font-size:.86rem; }
  .ppt-detail-left.compact .ppt-grade-line { gap:14px; }
  .ppt-detail-left.compact .ppt-grade-badge { width:72px; height:72px; border-radius:14px;
                                            font-size:2.25rem; font-weight:700; }
  .ppt-detail-left.compact .ppt-grade-name { font-size:1.25rem; font-weight:650; }
  .ppt-detail-left.compact .ppt-grade-rate-label { font-size:.84rem; }
  .ppt-detail-left.compact .ppt-grade-rate { font-size:1.45rem; font-weight:700; }
  .ppt-detail-left.compact .ppt-divider { margin:14px 0 10px; }
  .ppt-detail-left.compact .ppt-summary-row { margin:7px 0; font-size:.95rem; }
  .ppt-detail-left.compact .ppt-summary-row .count { font-size:1.05rem; font-weight:700; }
  .ppt-detail-left.compact .ppt-small-note { margin-top:13px; font-size:.82rem; }
  .ppt-detail-right.compact .ppt-detail-title { margin-bottom:12px; font-size:1.18rem; font-weight:700; }
  .ppt-detail-right.compact .ppt-legend { margin:0 0 16px; font-size:.83rem; }
  .ppt-detail-right.compact .ppt-progress-row { margin-bottom:14px; }
  .ppt-detail-right.compact .ppt-progress-head { margin-bottom:6px; }
  .ppt-detail-right.compact .ppt-progress-label { font-size:.98rem; font-weight:600; }
  .ppt-detail-right.compact .ppt-progress-count { font-size:.84rem; }
  .ppt-detail-right.compact .ppt-track { height:8px; border-radius:4px; overflow:hidden; }
  @media (max-width:950px) {
    [data-testid="stMainBlockContainer"] { padding:1.3rem 1rem 3rem; }
    .ppt-page-heading h1 { font-size:2.15rem; }
    .ppt-page-heading p { font-size:1.02rem; }
    .ppt-infra-row { grid-template-columns:80px minmax(70px,1fr) 66px; }
    .ppt-infra-pill, .ppt-infra-count { display:none; }
    .ppt-grade-badge { width:90px; height:90px; font-size:3rem; }
  }
</style>
""")


def page_heading(title: str, subtitle: str = "", compact: bool = False) -> None:
    description = f"<p>{_e(subtitle)}</p>" if subtitle else ""
    style = " compact" if compact else ""
    _render(f'<div class="ppt-page-heading{style}"><h1>{_e(title)}</h1>{description}</div>')


def _metric(label: str, value: str, note: str, tone: str = "") -> str:
    return (f'<div class="ppt-card ppt-metric"><div class="ppt-metric-label">{_e(label)}</div>'
            f'<div class="ppt-metric-value {tone}">{_e(value)}</div>'
            f'<div class="ppt-metric-note">{_e(note)}</div></div>')


def _vertical_chart(items: list[tuple[str, float, str, str]], ceiling: float) -> str:
    parts = []
    for label, value, shown, color in items:
        height = min(100, max(0, value / ceiling * 100)) if ceiling else 0
        parts.append(
            f'<div class="ppt-bar-group"><span class="ppt-bar-value">{_e(shown)}</span>'
            f'<div class="ppt-bar" style="--bar-height:{height:.1f}%;--bar-color:{color}"></div>'
            f'<span class="ppt-bar-label">{_e(label)}</span></div>'
        )
    return '<div class="ppt-chart">' + "".join(parts) + '</div>'


def render_overview(df: pd.DataFrame) -> None:
    page_heading("취약점 진단 결과")
    total = len(df)
    vulnerable = int((df["최초 진단 결과"] == "취약").sum())
    by_domain = [(d, df[df["영역"] == d]) for d in PRESENTATION_DOMAIN_ORDER if (df["영역"] == d).any()]
    by_domain += [(d, g) for d, g in df.groupby("영역", sort=False) if d not in PRESENTATION_DOMAIN_ORDER]
    breakdown = " · ".join(f"{DOMAIN_LABELS.get(d, d)} {len(g)}" for d, g in by_domain)
    cards = [
        _metric("전체 점검 건수", f"{total:,}", breakdown),
        _metric("취약", f"{vulnerable:,}", f"전체의 {vulnerable / total:.0%}" if total else "-", "red"),
        _metric("취약 외", f"{total - vulnerable:,}", "양호 · N/A · 미입력", "tan"),
        _metric("진단 대상", f"{len(df[df['영역'] == '클라우드']['대상'].unique())} · "
                f"{len(df[df['영역'] == '인프라']['대상'].unique())} · "
                f"{len(df[df['영역'] == '웹']['대상'].unique())}", "Cloud · Infra · WEB"),
    ]
    for column, card in zip(st.columns(4, gap="large"), cards):
        with column:
            _render(card)

    st.space(20)

    domains = []
    for name, group in by_domain:
        rate = int((group["최초 진단 결과"] == "취약").sum()) / len(group) * 100
        domains.append((DOMAIN_LABELS.get(name, name), rate, f"{rate:.1f}%",
                        DOMAIN_COLORS.get(name, "#8a6a50")))
    severity = df[df["최초 진단 결과"] == "취약"]["중요도"].value_counts()
    severity_items = [(s, float(severity.get(s, 0)), str(int(severity.get(s, 0))), c)
                      for s, c in (("상", "#bf3b2b"), ("중", "#d98a1f"), ("하", "#cdb79b"),
                                   ("미표기", "#8b7b6e"))]
    chart_left, chart_right = st.columns(2, gap="large")
    with chart_left:
        note = " · ".join(f"{DOMAIN_LABELS.get(d, d)} "
                          f"{int((g['최초 진단 결과'] == '취약').sum())}/{len(g)}" for d, g in by_domain)
        _render('<div class="ppt-card ppt-panel"><h2>분야별 취약점 현황</h2>'
                + _vertical_chart(domains, max(80, *(v for _, v, _, _ in domains)))
                + f'<div class="ppt-chart-note">점검 건수 대비 취약 비율 &nbsp;·&nbsp; {_e(note)}</div></div>')
    with chart_right:
        max_count = max(1, *(v for _, v, _, _ in severity_items))
        high = int(severity.get("상", 0))
        note = (f"취약 {vulnerable:,}건 중 중요도 상 {high:,}건 ({high / vulnerable:.0%})"
                if vulnerable else "취약 항목이 없습니다.")
        _render('<div class="ppt-card ppt-panel"><h2>위험도별 취약점 현황</h2>'
                + _vertical_chart(severity_items, max_count * 1.2)
                + f'<div class="ppt-chart-note">{_e(note)}</div></div>')


def _grade(df: pd.DataFrame) -> tuple[str, float | None]:
    rate = core.good_rate(df, "최초 진단 결과")
    return core.grade(rate), rate


def _summary_row(label: str, count: int, color: str) -> str:
    return (f'<div class="ppt-summary-row"><span class="ppt-dot" style="--dot:{color}"></span>'
            f'<span>{_e(label)}</span><span class="count">{count:,}</span></div>')


def _grade_panel(df: pd.DataFrame, rows: list[tuple[str, int, str]], note: str,
                 compact: bool = False) -> str:
    grade, rate = _grade(df)
    badge = GRADE_COLORS[grade]
    summary = "".join(_summary_row(*row) for row in rows)
    rate_text = (f'<div class="ppt-grade-rate-label">양호율</div>'
                 f'<div class="ppt-grade-rate">{rate:.1f}%</div>' if rate is not None else "")
    style = " compact" if compact else ""
    return (f'<div class="ppt-card ppt-detail-left{style}"><div class="ppt-kicker">등급</div>'
            f'<div class="ppt-grade-line"><div class="ppt-grade-badge" style="--grade-color:{badge}">{grade}</div>'
            f'<div><div class="ppt-grade-name">{GRADE_NAMES[grade]}</div>{rate_text}</div></div>'
            f'<div class="ppt-divider"></div>{summary}'
            f'<div class="ppt-small-note">{_e(note)}</div></div>')


def _progress_card(title: str, rows: list[tuple[str, int, int]], compact: bool = False) -> str:
    body = []
    for label, vulnerable, total in rows:
        width = max(0, min(100, vulnerable / total * 100)) if total else 0
        body.append(
            f'<div class="ppt-progress-row"><div class="ppt-progress-head">'
            f'<span class="ppt-progress-label">{_e(label)}</span>'
            f'<span class="ppt-progress-count"><strong>취약 {vulnerable:,}</strong>'
            f' &nbsp;·&nbsp; 그 외 {total - vulnerable:,}</span></div>'
            f'<div class="ppt-track"><div class="ppt-fill" '
            f'style="--fill-width:{width:.1f}%;--fill-color:#bf3b2b"></div></div></div>'
        )
    style = " compact" if compact else ""
    return (f'<div class="ppt-card ppt-detail-right{style}"><div class="ppt-detail-title">{_e(title)}</div>'
            '<div class="ppt-legend"><span><i class="ppt-key" style="--key-color:#bf3b2b"></i>취약</span>'
            '<span><i class="ppt-key" style="--key-color:#ddd3c6"></i>그 외</span></div>'
            + "".join(body) + '</div>')


def render_cloud(df: pd.DataFrame) -> None:
    cloud = df[df["영역"] == "클라우드"]
    if cloud.empty:
        page_heading("Cloud 진단 결과")
        st.info("선택한 데이터에 Cloud 항목이 없습니다.")
        return
    grade, _ = _grade(cloud)
    vulnerable = int((cloud["최초 진단 결과"] == "취약").sum())
    page_heading("Cloud 진단 결과", f"{grade} 등급 — {len(cloud)}개 항목 중 취약 {vulnerable}개로 등급 “{GRADE_NAMES[grade]}”")
    severity = cloud[cloud["최초 진단 결과"] == "취약"]["중요도"].value_counts()
    left, right = st.columns([1, 3], gap="large")
    with left:
        _render(_grade_panel(cloud, [("중요도 상", int(severity.get("상", 0)), "#bf3b2b"),
                                      ("중요도 중", int(severity.get("중", 0)), "#d98a1f"),
                                      ("중요도 하", int(severity.get("하", 0)), "#ddd3c6")],
                             f"AWS 계정 · {len(cloud)}개 항목"))
    group_col = "분류" if "분류" in cloud.columns else "중요도"
    chart_data = cloud.copy()
    if group_col == "분류":
        chart_data["분류"] = chart_data["분류"].fillna("미분류").astype(str).str.strip().replace("", "미분류")
    groups = list(chart_data.groupby(group_col, sort=False))
    if group_col == "중요도":
        groups.sort(key=lambda pair: core.SEVERITY_ORDER.index(pair[0])
                    if pair[0] in core.SEVERITY_ORDER else 99)
    rows = [(name, int((group["최초 진단 결과"] == "취약").sum()), len(group))
            for name, group in groups]
    with right:
        _render(_progress_card("분류별 취약 항목" if group_col == "분류" else "중요도별 취약 항목", rows))


def render_infra(df: pd.DataFrame) -> None:
    infra = df[df["영역"] == "인프라"]
    if infra.empty:
        page_heading("Infra 진단 결과")
        st.info("선택한 데이터에 Infra 항목이 없습니다.")
        return
    targets = []
    for name, group in infra.groupby("대상", sort=False):
        grade, rate = _grade(group)
        targets.append((name, group, grade, rate))
    targets.sort(key=lambda item: item[3] if item[3] is not None else -1, reverse=True)
    distribution = {grade: sum(item[2] == grade for item in targets) for grade in ("A", "B", "C")}
    page_heading("Infra 진단 결과", " · ".join(f"{grade} 등급 {distribution[grade]}종" for grade in ("A", "B", "C")))
    chips = "".join(f'<span class="ppt-chip" style="--grade-color:{GRADE_COLORS[grade]}">{grade}</span>'
                    for _, _, grade, _ in targets)
    summary = "".join(_summary_row(f"{grade} {GRADE_NAMES[grade]} · {threshold}", distribution[grade], GRADE_COLORS[grade])
                      for grade, threshold in (("A", "80% 이상"), ("B", "50~80% 미만"), ("C", "50% 미만")))
    left_card = (f'<div class="ppt-card ppt-detail-left"><div class="ppt-kicker">진단 대상</div>'
                 f'<div class="ppt-grade-rate" style="font-size:3.7rem">{len(targets)}<small style="font-size:1.3rem"> 종</small></div>'
                 f'<div class="ppt-chips">{chips}</div><div class="ppt-divider"></div>{summary}'
                 f'<div class="ppt-small-note">{_e(" · ".join(name for name, _, _, _ in targets))}</div></div>')
    right_rows = []
    for name, group, grade, rate in targets:
        shown = "DBMS" if name == "Oracle DB" else name
        pct = 0 if rate is None else rate
        vulnerable = int((group["최초 진단 결과"] == "취약").sum())
        pill_bg = {"A": "#e1ead6", "B": "#f6e6cb", "C": "#f3d5ce", "-": "#e8e0d4"}[grade]
        right_rows.append(
            f'<div class="ppt-infra-row"><span class="ppt-infra-label">{_e(shown)}</span>'
            f'<div class="ppt-track"><div class="ppt-fill" '
            f'style="--fill-width:{max(0, min(100, pct)):.1f}%;--fill-color:{GRADE_COLORS[grade]}"></div></div>'
            f'<span class="ppt-infra-rate">{pct:.1f}%</span>'
            f'<span class="ppt-infra-pill" style="--grade-color:{GRADE_COLORS[grade]};--pill-bg:{pill_bg}">'
            f'{grade} {GRADE_NAMES[grade]}</span>'
            f'<span class="ppt-infra-count">취약 {vulnerable}건</span></div>'
        )
    right_card = ('<div class="ppt-card ppt-detail-right"><div class="ppt-detail-title">대상별 양호율 (높은 순)</div>'
                  + "".join(right_rows)
                  + '<div class="ppt-small-note">양호율 = 양호 ÷ (양호 + 취약) × 100 · N/A 제외</div></div>')
    left, right = st.columns([1, 2.8], gap="large")
    with left:
        _render(left_card)
    with right:
        _render(right_card)


def render_web(df: pd.DataFrame) -> None:
    web = df[df["영역"] == "웹"]
    if web.empty:
        page_heading("WEB 진단 결과")
        st.info("선택한 데이터에 WEB 항목이 없습니다.")
        return
    groups = list(web.groupby("대상", sort=False))
    vulnerable = int((web["최초 진단 결과"] == "취약").sum())
    grade, _ = _grade(web)
    page_heading("WEB 진단 결과", f"{grade} 등급 — {len(groups)}개 사이트 취약 {vulnerable}건, 등급 “{GRADE_NAMES[grade]}”")
    rows = [(name, int((group["최초 진단 결과"] == "취약").sum()), len(group))
            for name, group in groups]
    left, right = st.columns([1, 3], gap="large")
    with left:
        _render(_grade_panel(web, [(name, count, "#bf3b2b") for name, count, _ in rows],
                             f"{len(groups)}개 사이트 · 사이트별 점검 항목"))
    with right:
        _render(_progress_card("사이트별 취약 항목", rows))


def render_target_detail(df: pd.DataFrame) -> None:
    """Show one diagnostic target using current report rows."""
    domain = str(df["영역"].iloc[0])
    target = str(df["대상"].iloc[0])
    vulnerable = int((df["최초 진단 결과"] == "취약").sum())
    good = int((df["최초 진단 결과"] == "양호").sum())
    na = int((df["최초 진단 결과"] == "N/A").sum())
    grade, _ = _grade(df)
    page_heading(f"{target} 상세 결과", f"{domain} · {len(df)}개 항목 중 취약 {vulnerable}건 · {grade} 등급",
                 compact=True)
    if "보고서" in df.columns:
        sources = [Path(path) for path in df["보고서"].dropna().unique() if str(path).strip()]
        for source in sources:
            try:
                saved = datetime.fromtimestamp(source.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                st.caption(f"현재 결과 출처: {source.name} · 마지막 저장 {saved} · 읽기 전용")
            except OSError:
                st.caption(f"현재 결과 출처: {source.name} · 파일 상태 확인 불가")
    else:
        st.caption("현재 선택한 데이터에서 계산한 결과입니다.")

    group_col = "분류" if "분류" in df.columns else "중요도"
    chart_data = df.copy()
    chart_data[group_col] = chart_data[group_col].fillna("미분류").astype(str).str.strip().replace("", "미분류")
    rows = [(name, int((group["최초 진단 결과"] == "취약").sum()), len(group))
            for name, group in chart_data.groupby(group_col, sort=False)]
    left, right = st.columns([1, 2.8], gap="large")
    with left:
        _render(_grade_panel(df, [("취약", vulnerable, "#bf3b2b"),
                                  ("양호", good, "#6f9953"),
                                  ("N/A", na, "#ddd3c6")],
                             f"{domain} · {target} · {len(df)}개 점검 항목", compact=True))
    with right:
        _render(_progress_card("분류별 취약 항목" if group_col == "분류" else "중요도별 취약 항목",
                               rows, compact=True))

    st.subheader("진단 항목별 결과")
    columns = [name for name in ("분류", "항목코드", "항목명", "중요도", "최초 진단 결과", "판정 근거")
               if name in df.columns]
    st.dataframe(df[columns], hide_index=True, width="stretch")
    if "판정 근거" in df.columns and df["판정 근거"].astype(str).str.contains("양호로 간주", regex=False).any():
        st.caption("Word 보고서는 취약 항목 목록만 명시합니다. 목록에 없는 점검 항목은 양호로 간주한 값입니다.")
