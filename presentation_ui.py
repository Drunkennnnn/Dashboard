"""Presentation-styled result views for the Streamlit dashboard.

All displayed counts come from the currently selected dashboard data.
"""
from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import core


DOMAIN_LABELS = {"클라우드": "Cloud", "인프라": "Infra", "웹": "WEB"}
DOMAIN_COLORS = {"클라우드": "#8a6a50", "인프라": "#7a7066", "웹": "#cdb79b"}
# 유형 막대는 소속 영역 색으로 칠한다(팔레트를 늘리지 않기 위해).
GRADE_NAMES = {"A": "양호", "B": "보통", "C": "취약", "-": "미산정"}
GRADE_COLORS = {"A": "#718d50", "B": "#b86e00", "C": "#bf3b2b", "-": "#8b7b6e"}
RESULT_TONES = {"취약": "#bf3b2b", "양호": "#6f9953", "N/A": "#8b7b6e"}


CHART_FONT = "Pretendard Variable, Pretendard, -apple-system, Malgun Gothic, sans-serif"


def apply_chart_theme() -> None:
    """Altair 차트의 글꼴과 축 색을 화면 나머지와 맞춘다. 계열 색은 바꾸지 않는다."""
    try:
        register = alt.theme.register
    except AttributeError:  # 구버전 Altair에서는 기본 테마를 그대로 쓴다.
        return

    @register("ppt", enable=True)
    def _theme() -> dict:
        return {"config": {
            "background": "transparent",
            "font": CHART_FONT,
            "axis": {"labelFont": CHART_FONT, "titleFont": CHART_FONT,
                     "labelFontSize": 12, "titleFontSize": 12, "labelColor": "#6b5a4c",
                     "titleColor": "#8b7b6e", "titleFontWeight": 600,
                     "domainColor": "#ddd3c6", "tickColor": "#ddd3c6",
                     "gridColor": "#ece4d8", "labelPadding": 5},
            "legend": {"labelFont": CHART_FONT, "titleFont": CHART_FONT,
                       "labelFontSize": 12, "labelColor": "#4d3c30",
                       "symbolType": "square", "symbolSize": 110},
            "text": {"font": CHART_FONT, "fontSize": 12, "fontWeight": 700, "color": "#3d2b1f"},
            "title": {"font": CHART_FONT, "color": "#3d2b1f", "fontWeight": 700},
            "view": {"stroke": "transparent"},
        }}


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _render(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def apply_theme() -> None:
    """Apply the presentation palette, typography and spacing to Streamlit's shell."""
    _render("""
<style>
  @import url("https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.css");

  :root { --ppt-bg:#fcfaf5; --ppt-card:#f4eee4; --ppt-ink:#3d2b1f;
          --ppt-muted:#8b7b6e; --ppt-red:#bf3b2b; --ppt-orange:#d98a1f;
          --ppt-track:#ddd3c6; --ppt-line:#e6ded2; --ppt-line-soft:#ece4d8;
          --ppt-surface:#fffdf9; --ppt-accent:#8f6741;
          --ppt-font:"Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont,
                     "맑은 고딕", "Malgun Gothic", "Noto Sans KR", sans-serif;
          --ppt-radius:14px; --ppt-shadow:0 1px 2px rgba(61,43,31,.05); }

  /* ── 타이포그래피 ── */
  html, body, [class*="st-"], [data-testid="stAppViewContainer"], input, textarea, button, select
      { font-family:var(--ppt-font); -webkit-font-smoothing:antialiased; }
  /* Streamlit은 제목에 자체 글꼴 규칙을 직접 걸기 때문에 여기서 다시 지정한다. */
  [data-testid="stApp"] h1, [data-testid="stApp"] h2, [data-testid="stApp"] h3,
  [data-testid="stApp"] h4, [data-testid="stApp"] h5, [data-testid="stApp"] h6,
  [data-testid="stApp"] p, [data-testid="stApp"] li, [data-testid="stApp"] label,
  [data-testid="stApp"] button, [data-testid="stApp"] input, [data-testid="stApp"] textarea,
  [data-testid="stApp"] summary, [data-testid="stApp"] th, [data-testid="stApp"] td
      { font-family:var(--ppt-font) !important; }
  /* 아이콘은 리거처 글꼴이라 본문 글꼴을 물려받으면 'help' 같은 글자가 그대로 보인다. */
  [data-testid="stIconMaterial"], [data-testid="stIconMaterial"] *, span[class*="material-symbols"]
      { font-family:"Material Symbols Rounded" !important; }
  .ppt-metric-value, .ppt-grade-rate, .ppt-bar-value, .ppt-infra-rate, .ppt-progress-count,
  .ppt-summary-row .count, .ppt-item-box .value, [data-testid="stMetricValue"],
  [data-testid="stMetricDelta"], [data-testid="stDataFrame"]
      { font-variant-numeric:tabular-nums; font-feature-settings:"tnum" 1; }

  /* ── 셸 ── */
  [data-testid="stAppViewContainer"], [data-testid="stHeader"] { background:var(--ppt-bg); }
  [data-testid="stMainBlockContainer"] { max-width:1560px; padding:2.4rem 3rem 4rem; color:var(--ppt-ink); }
  [data-testid="stSidebar"] { background:var(--ppt-card); border-right:1px solid var(--ppt-line); }
  [data-testid="stSidebar"] h2 { font-size:1.02rem; font-weight:800; letter-spacing:-.01em;
                                 color:var(--ppt-ink); margin:.4rem 0 .1rem; }
  [data-testid="stExpandSidebarButton"] * { visibility:hidden; }
  [data-testid="stExpandSidebarButton"]::after { content:"☰"; visibility:visible;
    font:700 1.45rem var(--ppt-font); color:var(--ppt-ink); }
  [data-testid="stCaptionContainer"] { color:var(--ppt-muted); font-size:.855rem; line-height:1.65; }

  /* ── 탭 ── */
  [role="tablist"] { gap:.12rem; border-bottom:1px solid var(--ppt-line); margin-bottom:1.1rem; }
  [data-testid="stTab"] { color:var(--ppt-muted); font-weight:700; font-size:.98rem;
                          padding:.62rem 1rem; border-radius:10px 10px 0 0;
                          transition:color .12s ease, background .12s ease; }
  [data-testid="stTab"]:hover { color:var(--ppt-ink); background:rgba(244,238,228,.7); }
  [data-testid="stTab"][aria-selected="true"] { color:var(--ppt-red); background:var(--ppt-card);
                                                box-shadow:inset 0 -3px 0 var(--ppt-red); }
  [data-testid="stTabPanel"] [role="tablist"] { border-bottom:1px solid var(--ppt-line-soft); }
  [data-testid="stTabPanel"] [data-testid="stTab"] { font-size:.9rem; padding:.45rem .8rem; }

  /* ── 제목 ── */
  [data-testid="stVerticalBlock"] > div:has(> .ppt-page-heading) { margin-bottom:0; }
  .ppt-page-heading { margin:-.3rem 0 1.5rem; }
  .ppt-page-heading h1 { font-size:2.45rem; line-height:1.2; letter-spacing:-.04em;
                         font-weight:800; color:var(--ppt-ink); margin:0 0 .4rem; }
  .ppt-page-heading p { color:var(--ppt-accent); font-size:1.06rem; line-height:1.5;
                        font-weight:600; margin:0; }
  [data-testid="stMainBlockContainer"] [data-testid="stHeading"] h3 {
      font-size:1.2rem; font-weight:750; letter-spacing:-.018em; color:var(--ppt-ink);
      padding:0 0 0 .6rem; margin:.55rem 0 .7rem; border-left:3px solid var(--ppt-orange); }
  [data-testid="stMainBlockContainer"] [data-testid="stHeading"] h2 {
      font-size:1.42rem; font-weight:800; letter-spacing:-.025em; margin:.7rem 0 .6rem; }

  /* ── 기준 배지 ── */
  .ppt-badges { display:flex; flex-wrap:wrap; gap:6px; margin:-1.1rem 0 1.5rem; }
  .ppt-badge { border-radius:999px; padding:4px 11px; font-size:.8rem; font-weight:700;
               letter-spacing:-.01em; background:var(--ppt-line-soft); color:#6b5a4c; }
  .ppt-badge.warn { background:#f6e6cb; color:#9a6208; }
  .ppt-badge.alert { background:#f3d5ce; color:var(--ppt-red); }

  /* ── 카드 공통 ── */
  .ppt-card { background:var(--ppt-card); border:1px solid var(--ppt-line);
              border-radius:var(--ppt-radius); box-shadow:var(--ppt-shadow); color:var(--ppt-ink); }
  .ppt-metric { min-height:136px; padding:17px 20px 15px; display:flex; flex-direction:column; }
  .ppt-metric-label { font-size:.92rem; font-weight:700; letter-spacing:-.01em;
                      color:var(--ppt-muted); margin-bottom:6px; }
  .ppt-metric-value { font-size:2.55rem; line-height:1.06; font-weight:800; letter-spacing:-.04em; }
  .ppt-metric-value.red { color:var(--ppt-red); }
  .ppt-metric-value.tan { color:var(--ppt-accent); }
  .ppt-metric-note { color:var(--ppt-muted); font-size:.845rem; line-height:1.45;
                     margin-top:auto; padding-top:8px; }

  /* ── Streamlit 기본 지표를 카드와 같은 모양으로 ── */
  [data-testid="stMetric"] { background:var(--ppt-card); border:1px solid var(--ppt-line);
                             border-radius:var(--ppt-radius); box-shadow:var(--ppt-shadow);
                             padding:15px 18px 13px; }
  [data-testid="stMetricLabel"] p { font-size:.9rem !important; font-weight:700;
                                    color:var(--ppt-muted); letter-spacing:-.01em; }
  [data-testid="stMetricValue"] { font-size:1.95rem; font-weight:800; letter-spacing:-.035em;
                                  color:var(--ppt-ink); line-height:1.15; }
  [data-testid="stMetricDelta"] { font-size:.82rem; font-weight:600; padding-top:2px; }
  [data-testid="stMetricDelta"] svg { height:.95rem; width:.95rem; }

  /* ── 패널 / 차트 ── */
  .ppt-panel { padding:20px 25px 18px; min-height:340px; }
  .ppt-panel h2 { font-size:1.3rem; line-height:1.3; font-weight:800; letter-spacing:-.025em;
                  margin:0 0 17px; color:var(--ppt-ink); }
  .ppt-legend { display:flex; justify-content:flex-end; gap:1rem;
                color:var(--ppt-muted); font-size:.85rem; margin-top:-40px; margin-bottom:30px; }
  .ppt-key { display:inline-block; width:13px; height:13px; margin-right:6px; border-radius:2px;
             vertical-align:-2px; background:var(--key-color); }
  .ppt-dot { display:inline-block; width:11px; height:11px; border-radius:50%;
             margin-right:8px; vertical-align:-1px; background:var(--dot); }
  .ppt-chart { display:flex; align-items:end; gap:.7rem; height:172px;
               padding:16px 8px 0; border-bottom:1px solid var(--ppt-line);
               background:repeating-linear-gradient(to top, transparent 0,
                 transparent calc(25% - 1px), var(--ppt-line) calc(25% - 1px), var(--ppt-line) 25%); }
  .ppt-bar-group { display:flex; flex:1; min-width:0; height:100%;
                   flex-direction:column; justify-content:end; align-items:center; }
  .ppt-bar-value { font-size:1.1rem; font-weight:800; letter-spacing:-.02em;
                   white-space:nowrap; margin-bottom:6px; }
  .ppt-bar { width:min(62%, 98px); background:var(--bar-color); height:var(--bar-height);
             min-height:2px; border-radius:3px 3px 0 0; }
  .ppt-bar-label { font-size:.92rem; font-weight:600; color:#4d3c30; margin-top:10px;
                   text-align:center; line-height:1.3; overflow-wrap:anywhere; }
  .ppt-chart-note { color:var(--ppt-muted); font-size:.845rem; margin-top:11px; line-height:1.55; }

  /* ── 등급 패널 / 진행 바 ── */
  .ppt-detail-left { min-height:436px; padding:22px 25px 18px; }
  .ppt-detail-right { min-height:436px; padding:21px 27px 18px; }
  .ppt-kicker { color:var(--ppt-muted); font-size:.88rem; font-weight:700; letter-spacing:.02em;
                margin:0 0 12px; }
  .ppt-grade-line { display:flex; align-items:center; gap:19px; }
  .ppt-grade-badge { width:108px; height:108px; flex:none; border-radius:20px;
                     display:grid; place-items:center; color:#fff; font-size:3.5rem;
                     font-weight:800; letter-spacing:-.03em; background:var(--grade-color); }
  .ppt-grade-name { font-size:1.6rem; font-weight:800; line-height:1.25; letter-spacing:-.025em; }
  .ppt-grade-rate-label { color:var(--ppt-muted); font-size:.88rem; margin-top:4px; }
  .ppt-grade-rate { font-size:2rem; font-weight:800; letter-spacing:-.035em; }
  .ppt-divider { border-top:1px solid var(--ppt-line); margin:20px 0 16px; }
  .ppt-summary-row { display:flex; align-items:center; gap:8px; font-size:1.02rem;
                     font-weight:600; margin:11px 0; }
  .ppt-summary-row .count { margin-left:auto; font-weight:800; font-size:1.22rem; letter-spacing:-.02em; }
  .ppt-small-note { color:var(--ppt-muted); font-size:.845rem; line-height:1.5; margin-top:20px; }
  .ppt-detail-title { font-size:1.3rem; font-weight:800; letter-spacing:-.025em; margin:0 0 25px; }
  .ppt-progress-row { margin:0 0 23px; }
  .ppt-progress-head { display:flex; align-items:baseline; justify-content:space-between;
                       gap:12px; margin-bottom:8px; }
  .ppt-progress-label { font-size:1.08rem; font-weight:700; letter-spacing:-.015em; }
  .ppt-progress-count { color:var(--ppt-muted); font-size:.9rem; white-space:nowrap; }
  .ppt-progress-count strong { color:var(--ppt-red); font-weight:800; }
  .ppt-track { height:14px; width:100%; background:var(--ppt-track); border-radius:7px; overflow:hidden; }
  .ppt-fill { height:100%; width:var(--fill-width); background:var(--fill-color); border-radius:7px; }
  .ppt-chips { display:flex; flex-wrap:wrap; gap:4px; margin-top:13px; }
  .ppt-chip { display:inline-grid; place-items:center; width:29px; height:30px;
              background:var(--grade-color); color:#fff; border-radius:6px;
              font-weight:800; font-size:.92rem; }
  .ppt-infra-row { display:grid; grid-template-columns:186px minmax(80px,1fr) 78px 92px 112px;
                   align-items:center; gap:12px; margin:0 0 14px; }
  .ppt-infra-label { font-size:1rem; font-weight:700; letter-spacing:-.02em; line-height:1.25; }
  .ppt-infra-rate { font-size:1.04rem; font-weight:800; letter-spacing:-.02em; text-align:right; }
  .ppt-infra-pill { border-radius:999px; padding:5px 9px; text-align:center;
                    color:var(--grade-color); background:var(--pill-bg);
                    font-size:.85rem; font-weight:800; }
  .ppt-infra-count { color:var(--ppt-muted); font-size:.84rem; white-space:nowrap; }

  /* ── 취약 항목 목록 ── */
  .ppt-list-row { display:grid; grid-template-columns:62px minmax(0,1fr) auto;
                  align-items:baseline; gap:12px; padding:7px 0;
                  border-bottom:1px solid var(--ppt-line); }
  .ppt-list-row:last-of-type { border-bottom:0; }
  .ppt-list-row .code { font-weight:800; color:var(--ppt-accent); letter-spacing:-.01em; }
  .ppt-list-row .name { font-size:1rem; font-weight:600; overflow-wrap:anywhere; }
  .ppt-list-row .side { font-size:.86rem; font-weight:700; color:var(--tone); white-space:nowrap; }

  /* ── 항목 상세 ── */
  .ppt-item-head { font-size:1.12rem; font-weight:800; letter-spacing:-.02em; margin:0 0 4px; }
  .ppt-item-meta { color:var(--ppt-muted); font-size:.86rem; margin:0 0 13px; }
  .ppt-item-grid { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:13px; }
  .ppt-item-box { background:var(--ppt-card); border:1px solid var(--ppt-line);
                  border-radius:12px; padding:14px 17px 15px; }
  .ppt-item-box .label { color:var(--ppt-muted); font-size:.83rem; font-weight:700; margin-bottom:6px; }
  .ppt-item-box .value { font-size:1.42rem; font-weight:800; letter-spacing:-.03em; color:var(--tone); }
  .ppt-item-box .note { color:#5d4c3f; font-size:.86rem; line-height:1.55; margin-top:7px;
                        overflow-wrap:anywhere; }

  /* ── 표 · 접기 · 버튼 · 입력 ── */
  [data-testid="stDataFrame"] { border:1px solid var(--ppt-line); border-radius:12px; overflow:hidden; }
  [data-testid="stExpander"] details { background:var(--ppt-surface); border:1px solid var(--ppt-line);
                                       border-radius:12px; }
  [data-testid="stExpander"] summary { font-weight:700; font-size:.94rem; color:var(--ppt-ink); }
  [data-testid="stButton"] button, [data-testid="stDownloadButton"] button {
      border-radius:10px; border:1px solid var(--ppt-track); background:var(--ppt-surface);
      color:var(--ppt-ink); font-weight:700; font-size:.9rem; }
  [data-testid="stButton"] button:hover, [data-testid="stDownloadButton"] button:hover {
      border-color:var(--ppt-red); color:var(--ppt-red); background:var(--ppt-surface); }
  [data-testid="stTextInput"] input, [data-baseweb="select"] > div {
      border-radius:10px !important; background:var(--ppt-surface) !important; }
  [data-testid="stWidgetLabel"] p { font-size:.86rem; font-weight:700; color:var(--ppt-muted); }
  [data-testid="stAlertContainer"] { border-radius:12px; }
  [data-testid="stChatInput"] { border-radius:12px; }

  @media (max-width:1180px) {
    .ppt-infra-row { grid-template-columns:120px minmax(70px,1fr) 70px 86px; }
    .ppt-infra-count { display:none; }
  }
  @media (max-width:950px) {
    [data-testid="stMainBlockContainer"] { padding:1.1rem 1rem 3rem; }
    .ppt-page-heading h1 { font-size:1.95rem; }
    .ppt-page-heading p { font-size:.96rem; }
    .ppt-infra-row { grid-template-columns:78px minmax(70px,1fr) 64px; }
    .ppt-infra-pill { display:none; }
    .ppt-grade-badge { width:84px; height:84px; font-size:2.7rem; }
    .ppt-item-grid { grid-template-columns:1fr; }
  }
</style>
""")


_BADGES: list[tuple[str, str]] = []


def set_badges(items: list[tuple[str, str]]) -> None:
    """이후 그려지는 모든 페이지 제목 아래에 붙일 계산 기준 배지를 정한다."""
    global _BADGES
    _BADGES = [(label, tone) for label, tone in items if label]


def badges(items: list[tuple[str, str]]) -> None:
    """현재 적용 중인 계산 기준을 작은 배지로 알린다."""
    items = [(label, tone) for label, tone in items if label]
    if not items:
        return
    chips = "".join(f'<span class="ppt-badge {tone}">{_e(label)}</span>' for label, tone in items)
    _render(f'<div class="ppt-badges">{chips}</div>')


def page_heading(title: str, subtitle: str = "", compact: bool = False,
                 extra_badges: tuple[tuple[str, str], ...] = (), show_badges: bool = True) -> None:
    description = f"<p>{_e(subtitle)}</p>" if subtitle else ""
    style = " compact" if compact else ""
    _render(f'<div class="ppt-page-heading{style}"><h1>{_e(title)}</h1>{description}</div>')
    if show_badges:
        badges(list(_BADGES) + list(extra_badges))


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


def _types(df: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    """진단 유형을 정해진 순서로, 데이터에 있는 것만 돌려준다."""
    present = set(df["진단 유형"])
    ordered = [name for name in core.TYPE_ORDER if name in present]
    ordered += sorted(present - set(core.TYPE_ORDER))
    return [(name, df[df["진단 유형"] == name]) for name in ordered]


def _domain_of(group: pd.DataFrame) -> str:
    return str(group["영역"].iloc[0]) if len(group) else ""


def render_overview(df: pd.DataFrame) -> None:
    page_heading("취약점 진단 결과")
    total = len(df)
    vulnerable = int((df["최초 진단 결과"] == "취약").sum())
    groups = _types(df)
    breakdown = " · ".join(f"{name} {len(group)}" for name, group in groups)
    targets = " · ".join(f"{name} {group['대상'].nunique()}" for name, group in groups)
    cards = [
        _metric("전체 점검 건수", f"{total:,}", breakdown),
        _metric("취약", f"{vulnerable:,}", f"전체의 {vulnerable / total:.0%}" if total else "-", "red"),
        _metric("취약 외", f"{total - vulnerable:,}", "양호 · N/A · 미입력", "tan"),
        _metric("진단 대상", f"{df['대상'].nunique()}", targets),
    ]
    for column, card in zip(st.columns(4, gap="large"), cards):
        with column:
            _render(card)

    st.space(20)

    bars = []
    for name, group in groups:
        rate = int((group["최초 진단 결과"] == "취약").sum()) / len(group) * 100
        bars.append((name, rate, f"{rate:.0f}%", DOMAIN_COLORS.get(_domain_of(group), "#8a6a50")))
    severity = df[df["최초 진단 결과"] == "취약"]["중요도"].value_counts()
    severity_items = [(s, float(severity.get(s, 0)), str(int(severity.get(s, 0))), c)
                      for s, c in (("상", "#bf3b2b"), ("중", "#d98a1f"), ("하", "#cdb79b"),
                                   ("미표기", "#8b7b6e"))]
    # 유형이 10개까지 늘어나므로 왼쪽 차트에 폭을 더 준다.
    chart_left, chart_right = st.columns([2, 1], gap="large")
    with chart_left:
        note = " · ".join(f"{name} {int((group['최초 진단 결과'] == '취약').sum())}/{len(group)}"
                          for name, group in groups)
        _render('<div class="ppt-card ppt-panel"><h2>진단 유형별 취약점 현황</h2>'
                + _vertical_chart(bars, max(80, *(value for _, value, _, _ in bars)))
                + f'<div class="ppt-chart-note">점검 건수 대비 취약 비율 &nbsp;·&nbsp; {_e(note)}</div></div>')
    with chart_right:
        max_count = max(1, *(value for _, value, _, _ in severity_items))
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


def _target_rows(groups: list[tuple[str, pd.DataFrame]]) -> str:
    """대상별 양호율 막대. 대상이 여럿인 유형(Linux 3대, WEB 3사이트)에서 쓴다."""
    rows = []
    for name, group in groups:
        grade, rate = _grade(group)
        pct = 0.0 if rate is None else rate
        vulnerable = int((group["최초 진단 결과"] == "취약").sum())
        pill_bg = {"A": "#e1ead6", "B": "#f6e6cb", "C": "#f3d5ce", "-": "#e8e0d4"}[grade]
        rows.append(
            f'<div class="ppt-infra-row"><span class="ppt-infra-label">{_e(name)}</span>'
            f'<div class="ppt-track"><div class="ppt-fill" '
            f'style="--fill-width:{max(0, min(100, pct)):.1f}%;--fill-color:{GRADE_COLORS[grade]}"></div></div>'
            f'<span class="ppt-infra-rate">{pct:.1f}%</span>'
            f'<span class="ppt-infra-pill" style="--grade-color:{GRADE_COLORS[grade]};--pill-bg:{pill_bg}">'
            f'{grade} {GRADE_NAMES[grade]}</span>'
            f'<span class="ppt-infra-count">취약 {vulnerable}건</span></div>')
    return ('<div class="ppt-card ppt-detail-right"><div class="ppt-detail-title">대상별 양호율 (높은 순)</div>'
            + "".join(rows)
            + '<div class="ppt-small-note">양호율 = 양호 ÷ (양호 + 취약) × 100 · N/A 제외</div></div>')


def _list_card(title: str, rows: list[tuple[str, str, str, str]], note: str) -> str:
    """분류·중요도가 한 가지뿐일 때(WEB 사이트 등) 취약 항목을 그대로 나열한다."""
    body = "".join(
        f'<div class="ppt-list-row"><span class="code">{_e(code)}</span>'
        f'<span class="name">{_e(name)}</span>'
        f'<span class="side" style="--tone:{color}">{_e(side)}</span></div>'
        for code, name, side, color in rows)
    return (f'<div class="ppt-card ppt-detail-right"><div class="ppt-detail-title">{_e(title)}</div>'
            + (body or '<div class="ppt-small-note">취약 항목이 없습니다.</div>')
            + f'<div class="ppt-small-note">{_e(note)}</div></div>')


def _breakdown_column(group: pd.DataFrame) -> str:
    """값이 두 가지 이상인 열만 쪼갤 가치가 있다."""
    for column in ("분류", "중요도"):
        if column in group.columns and group[column].astype(str).str.strip().nunique() > 1:
            return column
    return ""


def render_type(df: pd.DataFrame, kind: str) -> None:
    """진단 유형 하나를 한 화면에 보여 준다. 대상이 여럿이면 대상별로, 하나면 분류별로 쪼갠다."""
    group = df[df["진단 유형"] == kind]
    if group.empty:
        page_heading(f"{kind} 진단 결과")
        st.info(f"선택한 데이터에 {kind} 항목이 없습니다.")
        return
    grade, _ = _grade(group)
    vulnerable = int((group["최초 진단 결과"] == "취약").sum())
    targets = list(group.groupby("대상", sort=False))
    domain = DOMAIN_LABELS.get(_domain_of(group), _domain_of(group))
    unit = "사이트" if _domain_of(group) == "웹" else "대상"
    page_heading(f"{kind} 진단 결과",
                 f"{grade} 등급 — {len(targets)}개 {unit} · {len(group)}개 항목 중 취약 "
                 f"{vulnerable}개로 등급 “{GRADE_NAMES[grade]}”")

    if len(targets) > 1:
        ranked = sorted(((name, rows) for name, rows in targets),
                        key=lambda pair: _grade(pair[1])[1] if _grade(pair[1])[1] is not None else -1,
                        reverse=True)
        summary = [(name, int((rows["최초 진단 결과"] == "취약").sum()), "#bf3b2b")
                   for name, rows in ranked]
        note = f"{domain} · {len(targets)}개 대상 · {len(group)}개 점검 항목"
        left_card, right_card = _grade_panel(group, summary, note), _target_rows(ranked)
        ratio = [1, 2.8]
    else:
        severity = group[group["최초 진단 결과"] == "취약"]["중요도"].value_counts()
        summary = [("중요도 상", int(severity.get("상", 0)), "#bf3b2b"),
                   ("중요도 중", int(severity.get("중", 0)), "#d98a1f"),
                   ("중요도 하", int(severity.get("하", 0)), "#ddd3c6"),
                   ("중요도 미표기", int(severity.get("미표기", 0)), "#8b7b6e")]
        note = f"{domain} · {targets[0][0]} · {len(group)}개 항목"
        left_card = _grade_panel(group, summary, note)
        column = _breakdown_column(group)
        if column:
            data = group.copy()
            data[column] = data[column].fillna("미분류").astype(str).str.strip().replace("", "미분류")
            buckets = list(data.groupby(column, sort=False))
            if column == "중요도":
                buckets.sort(key=lambda pair: core.SEVERITY_ORDER.index(pair[0])
                             if pair[0] in core.SEVERITY_ORDER else 99)
            rows = [(name, int((rows_["최초 진단 결과"] == "취약").sum()), len(rows_))
                    for name, rows_ in buckets]
            right_card = _progress_card(
                "분류별 취약 항목" if column == "분류" else "중요도별 취약 항목", rows)
        else:
            vulnerable_rows = group[group["최초 진단 결과"] == "취약"]
            listed = [(row["항목코드"], row["항목명"],
                       str(row.get("이행 점검 결과") or "미점검"),
                       RESULT_TONES.get(str(row.get("이행 점검 결과") or ""), "#8b7b6e"))
                      for _, row in vulnerable_rows.iterrows()]
            right_card = _list_card(f"취약 항목 ({len(listed)}건)", listed,
                                    f"{len(group)}개 점검 항목 중 취약 {len(listed)}건 · 오른쪽은 이행점검 결과")
        ratio = [1, 3]

    left, right = st.columns(ratio, gap="large")
    with left:
        _render(left_card)
    with right:
        _render(right_card)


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


def _item_box(label: str, value: str, note: str) -> str:
    shown = value or "—"
    tone = RESULT_TONES.get(value, "#8b7b6e")
    body = f'<div class="note">{_e(note)}</div>' if note else ""
    return (f'<div class="ppt-item-box"><div class="label">{_e(label)}</div>'
            f'<div class="value" style="--tone:{tone}">{_e(shown)}</div>{body}</div>')


def render_item_detail(row: pd.Series) -> None:
    """선택한 항목의 최초 진단·이행점검·AI 판정을 한 화면에 모아 보여준다."""
    meta = " · ".join(str(row.get(name, "")) for name in ("영역", "대상", "중요도") if row.get(name, ""))
    _render(f'<p class="ppt-item-head">{_e(row.get("항목코드", ""))} {_e(row.get("항목명", ""))}</p>'
            f'<p class="ppt-item-meta">{_e(meta)}</p>')

    remediation = str(row.get("이행 점검 결과", "") or "")
    status = str(row.get("조치 상태", "") or "")
    remediation_note = status if status and status != "해당 없음" else "최초 진단에서 취약이 아니어서 이행점검 대상이 아닙니다."
    if not remediation and status == "미점검":
        remediation_note = "최초 취약 항목이지만 아직 이행점검 결과가 없습니다."

    if str(row.get("영역", "")) == "웹":
        ai_value, ai_note = str(row.get("AI 판정", "") or ""), str(row.get("AI 판정 근거", "") or "")
        if not ai_value:
            ai_note = ai_note or "AI 결과 파일에 이 항목이 없습니다."
    else:
        ai_value, ai_note = "", "AI 진단 툴은 WEB만 진단합니다."

    _render('<div class="ppt-item-grid">'
            + _item_box("최초 진단 결과", str(row.get("최초 진단 결과", "") or ""),
                        str(row.get("판정 근거", "") or ""))
            + _item_box("이행 점검 결과", remediation, remediation_note)
            + _item_box("AI 판정", ai_value, ai_note)
            + '</div>')
