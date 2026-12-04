"""Presentation-styled result views for the Streamlit dashboard.

화면 표시 전용 모듈입니다. 집계·판정은 core.py, 보고서 읽기는 report_data.py가 맡고
여기서는 계산하지 않습니다. 대시보드에서 쓰는 색은 모두 이 파일 맨 위에 모아 두었습니다.
"""
from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import core


# ───────────────────────── 색 (이 파일이 유일한 출처) ─────────────────────────
BG = "#fbf6ee"          # 배경
CARD = "#f4e9db"        # 카드
INK = "#2f190f"         # 글자
BORDER = "#dbcbb9"      # 테두리

VULN = "#be241f"        # 취약
WARN = "#d87400"        # 주의
GOOD = "#1d7d3e"        # 양호
GOOD_LIGHT = "#bfe3c8"  # 양호(연두) — 영역별 양호 비율 비교에서 낮은 쪽에 쓴다
MUTED = "#989189"       # 그 외

# 최초 진단 ↔ 이행 점검. 어느 쪽도 좋다/나쁘다로 읽히지 않도록 중립색(그 외·주의)을 쓴다.
# 취약 건수 차트에서는 둘 다 '취약'이고, 양호율 차트에서는 둘 다 '양호율'이라
# 양호(초록)·취약(빨강)을 쓰면 뜻이 어긋난다.
PHASE_FIRST, PHASE_AFTER = MUTED, WARN
PHASE_COLORS = {"최초 진단": PHASE_FIRST, "이행 점검": PHASE_AFTER}

STATUS_COLORS = {"조치 완료": GOOD, "조치 미흡": WARN, "미조치": VULN, "미점검": MUTED}
SEVERITY_COLORS = {"상": VULN, "중": WARN, "하": BORDER, "미표기": MUTED}
RESULT_COLORS = {"취약": VULN, "양호": GOOD, "N/A": MUTED}

# 시안(dashboard-ui.tsx)의 Status 체계. 등급·판정을 네 가지 상태로 모은다.
STATUS_COLOR = {"취약": VULN, "주의": WARN, "양호": GOOD, "그 외": MUTED}
GRADE_STATUS = {"A": "양호", "B": "주의", "C": "취약"}


def grade_status(grade: str) -> str:
    return GRADE_STATUS.get(grade, "그 외")


GRADE_RANK = {"A": 0, "B": 1, "C": 2, "-": 3}


def grade_change_status(before: str, after: str) -> str:
    """등급이 오르면 양호(초록), 그대로면 주의(주황), 내려가면 취약(빨강)."""
    b, a = GRADE_RANK.get(before, 3), GRADE_RANK.get(after, 3)
    if a < b:
        return "양호"
    if a > b:
        return "취약"
    return "주의"


DOMAIN_LABELS = {"클라우드": "Cloud", "인프라": "Infra", "웹": "WEB"}
PRESENTATION_DOMAIN_ORDER = ("클라우드", "인프라", "웹")
GRADE_NAMES = {"A": "양호", "B": "보통", "C": "취약", "-": "미산정"}

# 양호율 산정 기준을 화면에 적어 둔다. 등급·점수는 대시보드가 따로 계산하지 않고
# 결과보고서에 이미 반영된 기준(중요도 배점 가중 + '상' 준수율 등급 상한)을 그대로 따른다.
BASIS_SIMPLE = "보고서 기준"
BASIS_NOTE = {
    BASIS_SIMPLE: "양호율·등급은 결과보고서의 산정 기준(중요도 배점 가중 평균 + '상' 항목 "
                  "준수율로 등급 상한)을 그대로 따릅니다. N/A는 제외합니다.",
}

CHART_FONT = "Pretendard, 'Noto Sans KR', 'Malgun Gothic', sans-serif"


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _render(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def apply_chart_theme() -> None:
    """Altair 차트의 글꼴·축 색을 화면과 맞춘다. 발표용이라 축 글자를 키웠다."""
    try:
        register = alt.theme.register
    except AttributeError:      # 구버전 Altair에서는 기본 테마를 그대로 쓴다
        return

    @register("dashboard", enable=True)
    def _theme() -> dict:
        return {"config": {
            "background": "transparent",
            "font": CHART_FONT,
            "axis": {"labelFont": CHART_FONT, "titleFont": CHART_FONT,
                     "labelFontSize": 14, "titleFontSize": 14, "titleFontWeight": 600,
                     "labelColor": "#5c483c", "titleColor": "#6f5b4d",
                     "domainColor": BORDER, "tickColor": BORDER,
                     "gridColor": "#ece0d0", "labelPadding": 6},
            "legend": {"labelFont": CHART_FONT, "titleFont": CHART_FONT,
                       "labelFontSize": 14, "titleFontSize": 14, "labelColor": INK,
                       "symbolType": "circle", "symbolSize": 120},
            "text": {"font": CHART_FONT, "fontSize": 13, "fontWeight": 700, "color": INK},
            "title": {"font": CHART_FONT, "fontSize": 15, "color": INK, "fontWeight": 700},
            "view": {"stroke": "transparent"},
        }}


def apply_theme() -> None:
    """팔레트와 여백을 Streamlit 화면 전체에 입힌다."""
    _render(f"""
<style>
  @import url("https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.css");

  :root {{ --bg:{BG}; --card:{CARD}; --ink:{INK}; --border:{BORDER};
           --vuln:{VULN}; --warn:{WARN}; --good:{GOOD}; --muted:{MUTED};
           --muted-ink:#6f5b4d; --track:#e7dac8; --surface:#fffcf7;
           --font:"Pretendard Variable", Pretendard, 'Noto Sans KR',
                  'Malgun Gothic', '맑은 고딕', sans-serif; }}

  html, body {{ font-family:var(--font); }}
  /* 한글은 기본 설정이면 '제외)' 처럼 단어 가운데서 끊긴다. 띄어쓰기에서만 줄을 바꾸고,
     한 낱말이 칸보다 길 때만 어쩔 수 없이 쪼갠다. */
  [data-testid="stMainBlockContainer"], [data-testid="stSidebar"],
  .ppt-card, .ppt-page-heading {{ word-break:keep-all; overflow-wrap:break-word; }}
  /* Streamlit 이 제목에 따로 규칙을 걸어 두어 여기서 다시 지정한다 */
  [data-testid="stApp"] h1, [data-testid="stApp"] h2, [data-testid="stApp"] h3,
  [data-testid="stApp"] h4, [data-testid="stApp"] p, [data-testid="stApp"] label,
  [data-testid="stApp"] button, [data-testid="stApp"] th, [data-testid="stApp"] td
      {{ font-family:var(--font) !important; }}
  [data-testid="stIconMaterial"], [data-testid="stIconMaterial"] *
      {{ font-family:"Material Symbols Rounded" !important; }}
  [data-testid="stMainBlockContainer"] h1, [data-testid="stMainBlockContainer"] h2,
  [data-testid="stMainBlockContainer"] h3, [data-testid="stMainBlockContainer"] h4,
  [data-testid="stHeading"] * {{ word-break:keep-all; overflow-wrap:break-word; }}
  [data-testid="stAppViewContainer"], [data-testid="stHeader"] {{ background:var(--bg); }}
  [data-testid="stMainBlockContainer"] {{ max-width:1540px; padding:2.2rem 3.3rem 4rem;
                                          color:var(--ink); }}
  [data-testid="stSidebar"] {{ background:var(--card); border-right:1px solid var(--border); }}
  [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {{ color:var(--ink); }}
  [data-testid="stExpandSidebarButton"] * {{ visibility:hidden; }}
  [data-testid="stExpandSidebarButton"]::after {{ content:"☰"; visibility:visible;
    font:700 1.45rem var(--font); color:var(--ink); }}

  /* 발표용이라 작은 설명 글씨를 키운다 */
  [data-testid="stCaptionContainer"] {{ color:#6f5b4d; font-size:1rem; line-height:1.6; }}
  [data-testid="stCaptionContainer"] p {{ font-size:1rem; }}

  [data-baseweb="tab-list"], [role="tablist"] {{ gap:.5rem; }}
  [data-baseweb="tab"], [data-testid="stTab"] {{ color:var(--muted-ink); font-weight:700;
      font-size:1.25rem; padding:.75rem 1.5rem; }}
  [aria-selected="true"][data-baseweb="tab"], [data-testid="stTab"][aria-selected="true"]
      {{ color:var(--ink); }}
  /* '전체 결과' 탭의 종합/Cloud/Infra/WEB 전환용 토글(segmented_control).
     탭 안에 탭을 또 넣으면(이중 탭바) 어느 탭에 있는지 헷갈려서, 버튼형 토글로 바꿨다. */
  [data-testid="stButtonGroup"] {{ background:var(--card); border:1.5px solid var(--border);
      border-radius:12px; padding:4px; display:inline-flex; gap:3px; }}
  [data-testid="stButtonGroup"] button[data-variant="segmented_control"] {{
      background:transparent !important; border:none !important; border-radius:8px !important;
      box-shadow:none !important; color:var(--muted-ink) !important;
      font-weight:700; font-size:1.05rem; padding:.55rem 1.3rem !important; }}
  [data-testid="stButtonGroup"] button[data-variant="segmented_control"][data-selected="true"] {{
      background:var(--ink) !important; color:#fff !important; }}

  [data-testid="stVerticalBlock"] > div:has(> .ppt-page-heading) {{ margin-bottom:0; }}
  .ppt-page-heading {{ margin:-.4rem 0 2rem; }}
  .ppt-page-heading h1 {{ font-size:3rem; line-height:1.15; letter-spacing:-.03em;
                          font-weight:800; color:var(--ink); margin:0 0 .75rem; }}
  .ppt-page-heading p {{ color:var(--muted-ink); font-size:1.5rem; line-height:1.4;
                         font-weight:600; margin:0; }}

  /* 양호율 산정 기준 배지 */
  .ppt-basis {{ display:inline-block; border-radius:999px; padding:4px 12px; margin:-1rem 0 1.1rem;
                background:#ece0d0; color:#6f5b4d; font-size:.92rem; font-weight:700; }}

  .ppt-card {{ background:var(--card); border:2px solid var(--border); border-radius:16px;
               color:var(--ink); }}
  .ppt-card-title {{ font-size:1.5rem; font-weight:700; margin:0 0 20px; color:var(--ink); }}
  /* min-height 가 아니라 height 로 고정해, 카드마다 내용 길이가 달라도 한 줄에서는 높이가 똑같다 */
  .ppt-metric {{ height:196px; padding:26px 28px 22px; display:flex; flex-direction:column; }}
  .ppt-metric-head {{ display:flex; align-items:center; justify-content:space-between; gap:10px;
                      font-size:1.25rem; font-weight:600; color:var(--muted-ink);
                      word-break:keep-all; line-height:1.3; flex-wrap:wrap; }}
  /* 이름표(첫 칸)는 줄바꿈하지 않는다. 안 그러면 "종합 등급(이행 후)"처럼 괄호 앞뒤에서
     어색하게 두 줄로 쪼개진다 — 자리가 모자라면 대신 옆의 배지가 다음 줄로 내려간다. */
  .ppt-metric-head > span:first-child {{ white-space:nowrap; }}
  .ppt-metric-value {{ font-size:3.4rem; line-height:1.08; font-weight:800; letter-spacing:-.035em;
                       margin-top:10px; font-variant-numeric:tabular-nums; }}
  .ppt-metric-note {{ color:var(--muted-ink); font-size:1.125rem; line-height:1.5;
                      margin-top:auto; padding-top:10px; word-break:keep-all; }}

  /* 상태 배지 */
  .ppt-badge {{ display:inline-flex; align-items:center; border-radius:10px; padding:4px 12px;
                font-size:1rem; font-weight:700; color:#fff; background:var(--badge);
                white-space:nowrap; }}
  /* 테두리만 있는 배지 (AI 비교의 '취약 일치'·'AI만 취약' 등) */
  .ppt-pill-outline {{ display:inline-flex; align-items:center; border-radius:10px; padding:3px 11px;
                       font-size:.95rem; font-weight:700; color:var(--pill-color);
                       border:1.5px solid var(--pill-color); white-space:nowrap; background:transparent; }}
  /* 중요도 작은 사각 배지 (상/중/하) */
  .ppt-sev-pill {{ display:inline-flex; align-items:center; justify-content:center; min-width:30px;
                   border-radius:6px; padding:3px 8px; font-size:.95rem; font-weight:800; color:#fff;
                   background:var(--pill); white-space:nowrap; }}
  /* 설명 박스(테두리만, 배경 없음) */
  .ppt-info-box {{ border:1.5px solid var(--border); border-radius:12px; padding:14px 18px;
                   color:#6f5b4d; font-size:1rem; line-height:1.6; margin:0 0 20px; }}
  /* AI 진단 비교 탭 맨 위, 전체 결론을 한 문장으로 보여주는 헤드라인 배너 */
  .ppt-ai-takeaway {{ background:var(--surface); border:1.5px solid var(--border);
                      border-left:7px solid var(--good); border-radius:14px;
                      padding:18px 24px; margin:0 0 20px; }}
  .ppt-ai-takeaway-main {{ font-size:1.3rem; font-weight:700; line-height:1.45; word-break:keep-all; }}
  .ppt-ai-takeaway-sub {{ color:#6f5b4d; font-size:1.05rem; margin-top:8px; word-break:keep-all; }}
  /* 탭 안에서 구간을 나누는 가로줄(헤드라인·카드·차트·표가 한 덩어리로 안 보이게) */
  .ppt-section-divider {{ border:none; border-top:1.5px solid var(--border); margin:36px 0; }}
  /* 표가 너무 길어지지 않도록 세로 스크롤 */
  .ppt-table-scroll {{ max-height:560px; overflow-y:auto; }}
  /* 이행 현황 탭의 '영역별 조치 결과'·'대상별 이행 현황' 카드. 왼쪽은 막대 3개뿐이라
     원래는 오른쪽(대상 많은 표)보다 훨씬 짧았다 — 높이를 맞추고, 오른쪽은 표가 넘치면
     카드 밖으로 길어지는 대신 카드 안에서만 스크롤되게 한다. */
  .ppt-remediation-left, .ppt-remediation-right {{ height:520px; display:flex;
                                                   flex-direction:column; }}
  .ppt-remediation-left .ppt-stack-bar {{ height:44px; }}
  .ppt-remediation-left .ppt-stack {{ padding:16px 0; }}
  /* 내용(막대 묶음·표)이 카드보다 커지면, 카드 테두리를 뚫고 나가는 대신 그 안에서만
     스크롤되게 한다 — 막대 개수나 표 행이 늘어도 둥근 테두리가 깨지지 않는다. */
  .ppt-remediation-left .ppt-remediation-body,
  .ppt-remediation-right .ppt-table-scroll {{ flex:1 1 auto; min-height:0; max-height:none;
                                              overflow-y:auto; }}
  /* 표 위 '건수 · CSV' 줄 */
  .ppt-table-toolbar {{ display:flex; align-items:baseline; justify-content:space-between;
                        gap:12px; margin:4px 0 14px; flex-wrap:wrap; }}
  .ppt-table-toolbar .count {{ color:#6f5b4d; font-size:1.05rem; }}
  .ppt-table-toolbar .count b {{ color:var(--ink); font-weight:800; }}

  /* 범례 */
  .ppt-legend-row {{ display:flex; gap:20px; font-size:1.125rem; font-weight:500;
                     color:var(--ink); margin:0 0 14px; flex-wrap:wrap; }}
  .ppt-legend-row span {{ display:inline-flex; align-items:center; gap:8px; }}
  .ppt-legend-row i {{ width:16px; height:16px; border-radius:4px; background:var(--chip); }}

  /* 가로 누적 바 (칸 안에 글자) */
  .ppt-stack {{ padding:16px 0; }}
  .ppt-stack-head {{ display:flex; align-items:baseline; justify-content:space-between;
                     gap:12px; margin-bottom:8px; }}
  .ppt-stack-label {{ font-size:1.25rem; font-weight:700; }}
  .ppt-stack-nums {{ font-size:1.125rem; text-align:right; }}
  .ppt-stack-nums b {{ font-weight:700; }}
  .ppt-stack-bar {{ display:flex; height:32px; border-radius:10px; overflow:hidden; }}
  .ppt-stack-seg {{ display:flex; align-items:center; justify-content:center; color:#fff;
                    font-size:1rem; font-weight:700; background:var(--seg); min-width:0;
                    white-space:nowrap; overflow:hidden; }}

  /* 표 */
  .ppt-table {{ width:100%; border-collapse:collapse; text-align:left; font-size:1.125rem; }}
  .ppt-table th {{ border-bottom:2px solid rgba(47,25,15,.5); padding:11px 10px;
                   font-size:1.05rem; font-weight:700; white-space:nowrap; }}
  .ppt-table td {{ border-bottom:1px solid var(--border); padding:11px 10px;
                   font-size:1.05rem; font-variant-numeric:tabular-nums; }}
  /* 숫자 칸은 좁게, 첫 칸(대상 이름)만 넓게 */
  .ppt-table th:not(:first-child), .ppt-table td:not(:first-child) {{ text-align:right;
                   white-space:nowrap; }}
  .ppt-table tbody tr:nth-child(even) {{ background:rgba(251,246,238,.6); }}
  .ppt-table .num-good {{ color:var(--good); font-weight:700; }}
  .ppt-table .num-warn {{ color:var(--warn); font-weight:700; }}
  .ppt-table .num-vuln {{ color:var(--vuln); font-weight:700; }}
  .ppt-table .num-muted {{ color:var(--muted-ink); }}
  .ppt-table-wrap {{ overflow-x:auto; }}

  /* 등급 타일 */
  .ppt-tile {{ display:inline-flex; align-items:center; justify-content:center; color:#fff;
               font-weight:800; background:var(--tile); border-radius:12px; }}
  .ppt-tile.lg {{ width:116px; height:116px; font-size:3.9rem; flex:none; }}
  .ppt-tile.sm {{ width:40px; height:40px; font-size:1.5rem; border-radius:8px; }}

  .ppt-panel {{ padding:23px 29px 20px; min-height:370px; }}
  .ppt-panel h2 {{ font-size:1.45rem; line-height:1.3; font-weight:800; margin:0 0 19px;
                   color:var(--ink); }}
  .ppt-legend {{ display:flex; justify-content:flex-end; gap:1.1rem; color:#6f5b4d;
                 font-size:.96rem; margin-top:-44px; margin-bottom:35px; }}
  .ppt-key {{ display:inline-block; width:15px; height:15px; margin-right:6px;
              vertical-align:-2px; background:var(--key-color); }}
  .ppt-dot {{ display:inline-block; width:13px; height:13px; border-radius:50%;
              margin-right:8px; vertical-align:-1px; background:var(--dot); }}
  /* 값+막대만 담는다. 라벨은 따로 .ppt-bar-labels 줄에 둬서, 막대가 글자 때문에
     눌리지 않고 칸 높이를 거의 그대로(값 숫자 한 줄만 빼고) 쓸 수 있게 한다. */
  .ppt-chart {{ display:flex; align-items:end; gap:1.2rem; height:180px; padding:18px 8px 0;
                border-bottom:1px solid var(--border);
                background:repeating-linear-gradient(to top, transparent 0,
                  transparent calc(25% - 1px), #ece0d0 calc(25% - 1px), #ece0d0 25%); }}
  .ppt-bar-group {{ display:flex; flex:1; min-width:0; height:100%;
                    flex-direction:column; justify-content:end; align-items:center; }}
  .ppt-bar-value {{ font-size:1.5rem; font-weight:800; white-space:nowrap; margin-bottom:7px;
                    font-variant-numeric:tabular-nums; flex-shrink:0; }}
  .ppt-bar {{ width:min(66%, 110px); background:var(--bar-color);
              min-height:2px; border-radius:3px 3px 0 0; flex-shrink:0; }}
  .ppt-bar-labels {{ display:flex; gap:1.2rem; padding:13px 8px 0; }}
  .ppt-bar-labels.dense {{ gap:2rem; padding-top:18px; }}
  .ppt-bar-label-cell {{ flex:1; min-width:0; text-align:center; }}
  .ppt-bar-label {{ font-size:1.25rem; font-weight:700; color:var(--ink);
                    text-align:center; line-height:1.3; }}
  .ppt-bar-tag {{ display:block; font-size:1rem; font-weight:400; color:var(--muted-ink);
                  margin-top:2px; }}
  .ppt-chart-note {{ color:#6f5b4d; font-size:.95rem; margin-top:12px; line-height:1.55; }}
  /* '취약점 진단 결과' 종합 차트: 시안만큼 여유 있게 키운 크기(세로폭·칸 간격·밑줄 아래 여백) */
  .ppt-chart.dense {{ height:260px; gap:2rem; }}

  /* 왼쪽(등급)·오른쪽(분류·대상별 양호율) 카드 높이를 맞춘다. 좁은 화면에서 글자가
     줄바꿈되거나 대상이 많아져서 한쪽 내용이 길어져도, 카드가 서로 다른 높이로 벌어지는
     대신 그 안에서만 스크롤되게 한다(.ppt-detail-scroll, 아래). */
  .ppt-detail-left {{ height:520px; display:flex; flex-direction:column;
                      padding:26px 29px 20px; }}
  .ppt-detail-right {{ height:520px; display:flex; flex-direction:column;
                       padding:25px 31px 20px; }}
  .ppt-detail-left .ppt-detail-scroll, .ppt-detail-right .ppt-detail-scroll {{
      flex:1 1 auto; min-height:0; overflow-y:auto; }}
  .ppt-divider {{ border-top:1px solid var(--border); margin:18px 0 14px; }}
  .ppt-summary-row {{ display:flex; align-items:center; gap:8px; font-size:1.12rem;
                      line-height:1.25; margin:9px 0; }}
  /* 이름표("중요도 상" 등)가 좁은 칸에서 "중요도" / "상"처럼 두 줄로 쪼개지면 줄 수가 늘어나
     카드 높이를 넘기기 쉽다 — 한 줄로 고정한다. */
  .ppt-summary-row > span:not(.count) {{ white-space:nowrap; }}
  .ppt-summary-row .count {{ margin-left:auto; font-weight:800; font-size:1.35rem; }}
  .ppt-small-note {{ color:#6f5b4d; font-size:.98rem; line-height:1.5; margin-top:18px; }}

  .ppt-page-heading.compact {{ margin:0 0 1rem; }}
  .ppt-page-heading.compact h1 {{ font-size:2rem; font-weight:650; letter-spacing:-.025em; }}
  .ppt-page-heading.compact p {{ font-size:1rem; font-weight:500; }}
  .ppt-detail-left.compact, .ppt-detail-right.compact {{ height:auto; min-height:0;
                                                          padding:18px 22px; }}
  .ppt-detail-left.compact .ppt-divider {{ margin:14px 0 10px; }}
  .ppt-detail-left.compact .ppt-summary-row {{ margin:7px 0; font-size:.98rem; }}
  .ppt-detail-left.compact .ppt-summary-row .count {{ font-size:1.05rem; font-weight:700; }}
  .ppt-detail-left.compact .ppt-small-note {{ margin-top:13px; font-size:.88rem; }}
  .ppt-detail-right.compact .ppt-legend {{ margin:0 0 16px; font-size:.88rem; }}
  .ppt-detail-right.compact .ppt-stack {{ padding:8px 0; }}

  /* 남아 있는 Streamlit 기본 지표도 카드와 같은 모양으로 */
  [data-testid="stMetric"] {{ background:var(--card); border:1px solid var(--border);
                              border-radius:16px; padding:18px 22px 16px; }}
  [data-testid="stMetricLabel"] p {{ font-size:1.05rem !important; font-weight:700;
                                     color:#6f5b4d; }}
  [data-testid="stMetricValue"] {{ font-size:2.1rem; font-weight:800; color:var(--ink); }}
  [data-testid="stMetricDelta"] {{ font-size:.95rem; font-weight:600; }}

  [data-testid="stDataFrame"] {{ border:1px solid var(--border); border-radius:12px;
                                 overflow:hidden; }}
  [data-testid="stExpander"] details {{ background:var(--surface);
                                        border:1px solid var(--border); border-radius:12px; }}
  [data-testid="stExpander"] summary {{ font-weight:700; color:var(--ink); }}

  @media (max-width:950px) {{
    [data-testid="stMainBlockContainer"] {{ padding:1.3rem 1rem 3rem; }}
    .ppt-page-heading h1 {{ font-size:2.15rem; }}
    .ppt-page-heading p {{ font-size:1.02rem; }}
  }}
</style>
""")


def page_heading(title: str, subtitle: str = "", compact: bool = False) -> None:
    description = f"<p>{_e(subtitle)}</p>" if subtitle else ""
    style = " compact" if compact else ""
    _render(f'<div class="ppt-page-heading{style}"><h1>{_e(title)}</h1>{description}</div>')


def basis_badge(basis: str) -> None:
    """이 화면의 등급이 어떤 양호율 기준인지 알린다."""
    _render(f'<div class="ppt-basis">{_e(basis)}</div>')
    st.caption(BASIS_NOTE.get(basis, ""))


def badge(status: str, label: str = "") -> str:
    """상태 배지. 시안의 Badge 컴포넌트."""
    if not status:
        return ""
    color = STATUS_COLOR.get(status, MUTED)
    return f'<span class="ppt-badge" style="--badge:{color}">{_e(label or status)}</span>'


def legend(items: list[str], colors: dict[str, str] | None = None) -> str:
    """색칩 + 글자 범례. 시안의 Legend 컴포넌트.

    colors 를 안 주면 취약/주의/양호/그 외 상태색(STATUS_COLOR)에서 찾는다.
    "상"·"중"·"하" 처럼 다른 이름표를 쓸 때는 그 이름표의 색 사전(예: SEVERITY_COLORS)을 넘긴다.
    """
    palette = colors if colors is not None else STATUS_COLOR
    parts = "".join(f'<span><i style="--chip:{palette.get(name, MUTED)}"></i>{_e(name)}</span>'
                    for name in items)
    return f'<div class="ppt-legend-row">{parts}</div>'


def grade_tile(grade: str, size: str = "lg") -> str:
    """등급 타일. 시안의 GradeTile 컴포넌트."""
    color = STATUS_COLOR.get(grade_status(grade), MUTED)
    return f'<span class="ppt-tile {size}" style="--tile:{color}">{_e(grade)}</span>'


def severity_pill(sev: str) -> str:
    """중요도 작은 사각 배지(상/중/하). 취약 항목·AI 비교 표에서 쓴다."""
    color = SEVERITY_COLORS.get(sev, MUTED)
    return f'<span class="ppt-sev-pill" style="--pill:{color}">{_e(sev)}</span>'


def result_text(value: str) -> str:
    """최초 진단·이행 점검 결과(취약/양호/N/A)를 상태색 글자로."""
    if not value:
        return ""
    color = RESULT_COLORS.get(value, "")
    return f'<span style="color:{color};font-weight:700">{_e(value)}</span>' if color else _e(value)


def status_pill(value: str) -> str:
    """조치 상태(조치 완료·미조치·미점검) 채운 배지."""
    if not value:
        return ""
    color = STATUS_COLORS.get(value, MUTED)
    return f'<span class="ppt-badge" style="--badge:{color}">{_e(value)}</span>'


# AI 비교 결과 하나하나를 어떤 문구·색으로 보여줄지
AI_MARK_STYLE = {
    core.AI_MATCH_VULN: ("취약 일치", GOOD),
    core.AI_MATCH_GOOD: ("양호 일치", MUTED),
    core.AI_MISSED: ("놓침", VULN),
    core.AI_EXTRA: ("AI만 취약", WARN),
    core.AI_EXCLUDED: ("N/A", MUTED),
    core.AI_NOT_RUN: ("미진단", MUTED),
}


def ai_mark_pill(key: str) -> str:
    """AI 비교 결과(취약 일치·놓침·AI만 취약 등). '취약 항목 찾아보기' 표의 최초 진단
    결과와 같은 모양(상태색 글자, 배지 박스 없음)으로 맞춘다."""
    label, color = AI_MARK_STYLE.get(key, ("", MUTED))
    if not label:
        return ""
    return f'<span style="color:{color};font-weight:700">{_e(label)}</span>'


def info_box(text: str) -> str:
    """테두리만 있는 설명 박스. AI 진단 탭 맨 위 용어 설명에 쓴다."""
    return f'<div class="ppt-info-box">{text}</div>'


def section_divider() -> None:
    """탭 안에서 구간(헤드라인 → 카드 → 차트 → 표)을 나누는 가로줄."""
    _render('<hr class="ppt-section-divider">')


def ai_takeaway_banner(best_name: str, best_rate: float | None, worst_name: str | None,
                       worst_rate: float | None, diff_count: int, total_items: int) -> str:
    """AI 진단 비교 탭 맨 위, 전체 결과를 한 문장으로 요약하는 헤드라인 배너.

    다른 사람이 표·차트를 하나하나 보지 않아도 결론부터 바로 읽을 수 있게 한다."""
    fmt = lambda v: f"{v:.1f}%" if v is not None else "-"
    if worst_name and worst_name != best_name:
        headline = (f'탐지율은 <b>{_e(best_name)}</b>가 가장 높고(<b>{fmt(best_rate)}</b>), '
                    f'<b>{_e(worst_name)}</b>가 가장 낮았습니다(<b>{fmt(worst_rate)}</b>).')
    else:
        headline = f'<b>{_e(best_name)}</b>의 탐지율은 <b>{fmt(best_rate)}</b>입니다.'
    sub = (f'비교 항목 {total_items:,}건 중 사람 진단과 다르게 본 항목은 '
           f'<b style="color:{WARN}">{diff_count:,}건</b>입니다 — 아래 “항목별 비교”에서 바로 확인하세요.')
    return (f'<div class="ppt-ai-takeaway">'
            f'<div class="ppt-ai-takeaway-main">{headline}</div>'
            f'<div class="ppt-ai-takeaway-sub">{sub}</div></div>')


def ai_score_card(name: str, detect_rate: float | None, accuracy_rate: float | None,
                  missed: int, extra: int) -> str:
    """AI 진단 탭의 AI별 성적 카드: 탐지율을 크게, 정확도·놓침·AI만 취약을 아래에 보여준다."""
    status = "양호" if detect_rate is not None and detect_rate >= 80 else "주의"
    color = STATUS_COLOR.get(status, "")
    rate_text = f"{detect_rate:.1f}%" if detect_rate is not None else "-"
    acc_text = f"{accuracy_rate:.1f}%" if accuracy_rate is not None else "-"
    return (f'<div class="ppt-card" style="padding:28px">'
            f'<div class="ppt-metric-head">{_e(name)}</div>'
            f'<div style="color:var(--muted-ink);font-size:1.05rem;margin-top:14px">탐지율</div>'
            f'<div class="ppt-metric-value" style="color:{color};margin-top:2px">{_e(rate_text)}</div>'
            f'<div class="ppt-divider" style="margin:16px 0"></div>'
            f'<div style="display:flex;align-items:center;justify-content:space-between;'
            f'gap:10px;flex-wrap:wrap">'
            f'<div><div style="color:var(--muted-ink);font-size:1rem">정확도</div>'
            f'<div style="font-size:1.5rem;font-weight:800">{_e(acc_text)}</div></div>'
            f'<div style="display:flex;gap:8px;flex-wrap:wrap">'
            f'<span class="ppt-badge" style="--badge:{VULN}">✕ 놓침 {missed}건</span>'
            f'<span class="ppt-pill-outline" style="--pill-color:{WARN}">▲ AI만 취약 {extra}건</span>'
            f'</div></div></div>')


def stack_bar(label: str, parts: list[tuple[str, str, int]]) -> str:
    """칸 안에 글자가 들어간 가로 누적 바. 시안의 StackBar 컴포넌트.

    parts 는 (상태, 이름, 값) 목록이고, 머리줄에 상태 색으로 숫자를 함께 적는다.
    """
    total = sum(value for _, _, value in parts) or 1
    nums = []
    for index, (status, name, value) in enumerate(parts):
        sep = '<span style="color:var(--muted-ink)"> · </span>' if index else ""
        color = STATUS_COLOR.get(status, MUTED)
        nums.append(f'{sep}<b style="color:{color}">{_e(name)} {value:,}</b>')
    segments = []
    for status, name, value in parts:
        if value <= 0:
            continue
        share = value / total
        color = STATUS_COLOR.get(status, MUTED)
        shown = _e(name) if share > 0.08 else ""
        segments.append(f'<div class="ppt-stack-seg" style="--seg:{color};width:{share*100:.2f}%">'
                        f'{shown}</div>')
    return (f'<div class="ppt-stack"><div class="ppt-stack-head">'
            f'<span class="ppt-stack-label">{_e(label)}</span>'
            f'<span class="ppt-stack-nums">{"".join(nums)}</span></div>'
            f'<div class="ppt-stack-bar">{"".join(segments)}</div></div>')


def data_table(head: list[str], rows: list[list[str]], col_styles: list[str] | None = None) -> str:
    """시안의 DataTable. 칸 값은 이미 HTML 로 만들어 넘긴다.

    col_styles 를 주면 그 자리(칼럼 순서)의 th·td 에 그대로 붙는 인라인 style 이다.
    칸 사이 간격을 칼럼마다 다르게 주고 싶을 때(예: 왼쪽 여백 조정) 쓴다.
    """
    styles = col_styles or []

    def _style(index: int) -> str:
        value = styles[index] if index < len(styles) else ""
        return f' style="{value}"' if value else ""

    header = "".join(f"<th{_style(i)}>{_e(name)}</th>" for i, name in enumerate(head))
    body = "".join("<tr>" + "".join(f"<td{_style(i)}>{cell}</td>" for i, cell in enumerate(row)) + "</tr>"
                   for row in rows)
    return (f'<div class="ppt-table-wrap"><table class="ppt-table">'
            f'<thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>')


def card(title: str, body: str, extra: str = "", css_class: str = "") -> str:
    """제목 달린 카드. 시안의 Card 컴포넌트. css_class 를 주면 ppt-card 에 덧붙인다."""
    heading = f'<div class="ppt-card-title">{_e(title)}</div>' if title else ""
    cls = f"ppt-card {css_class}".strip()
    return f'<div class="{cls}" style="padding:28px">{heading}{extra}{body}</div>'


def _metric(label: str, value: str, note: str, status: str = "", show_badge: bool = True) -> str:
    """지표 카드. 라벨 오른쪽에 상태 배지를 달고 숫자를 상태 색으로 칠한다.
    show_badge=False 면 숫자 색은 그대로 두고 오른쪽 위 배지만 뺀다."""
    color = STATUS_COLOR.get(status, "")
    style = f' style="color:{color}"' if color else ""
    badge_html = badge(status) if show_badge else ""
    return (f'<div class="ppt-card ppt-metric">'
            f'<div class="ppt-metric-head"><span>{_e(label)}</span>{badge_html}</div>'
            f'<div class="ppt-metric-value"{style}>{_e(value)}</div>'
            f'<div class="ppt-metric-note">{_e(note)}</div></div>')


def metric_cards(items: list[tuple[str, str, str, str]], gap: str = "large") -> None:
    """(라벨, 값, 설명, 상태) 목록을 카드 한 줄로 그린다. 상태는 취약/주의/양호/그 외."""
    if not items:
        return
    for column, item in zip(st.columns(len(items), gap=gap), items):
        with column:
            _render(_metric(*item))


def grade_rate_metric(label: str, grade: str, note: str, status: str = "") -> str:
    """등급 변화 탭의 '종합 등급' 카드. 등급 글자만 크게 보여준다."""
    color = STATUS_COLOR.get(status, "")
    style = f' style="color:{color}"' if color else ""
    return (f'<div class="ppt-card ppt-metric">'
            f'<div class="ppt-metric-head"><span>{_e(label)}</span>{badge(status)}</div>'
            f'<div class="ppt-metric-value"{style}>{_e(grade)}</div>'
            f'<div class="ppt-metric-note">{_e(note)}</div></div>')


def grade_change_metric(label: str, before: str, after: str, note: str) -> str:
    """등급 변화 탭의 영역별 카드. 화살표 왼쪽(이전 등급)은 그대로 두고,
    바뀐 뒤 등급에만 상승/유지/하락 상태색을 입힌다."""
    status = grade_change_status(before, after)
    color = STATUS_COLOR.get(status, "")
    return (f'<div class="ppt-card ppt-metric">'
            f'<div class="ppt-metric-head"><span>{_e(label)}</span>{badge(status)}</div>'
            f'<div class="ppt-metric-value">{_e(before)} → '
            f'<span style="color:{color}">{_e(after)}</span></div>'
            f'<div class="ppt-metric-note">{_e(note)}</div></div>')


def _vertical_chart(items: list[tuple[str, float, str, str]], ceiling: float,
                    dense: bool = False) -> str:
    """값 숫자 + 막대만 칸 안에 두고, 라벨(+보조문구)은 아래 별도 줄에 그린다.
    라벨 글자가 막대와 같은 칸 높이를 나눠 쓰면(예전 구조) 칸을 넘는 막대들이
    flex-shrink 로 전부 같은 높이로 눌려버린다 — 그래서 아예 다른 줄로 뺐고,
    덕분에 막대는 칸 높이에서 값 숫자 한 줄만 빼고 거의 그대로 쓸 수 있다."""
    track_px = 190 if dense else 110
    bars, labels = [], []
    for item in items:                      # (라벨, 값, 표시문구, 색[, 보조문구])
        label, value, shown, color = item[:4]
        tag = item[4] if len(item) > 4 else ""
        height_px = min(track_px, max(2, value / ceiling * track_px)) if ceiling else 2
        bars.append(
            f'<div class="ppt-bar-group"><span class="ppt-bar-value">{_e(shown)}</span>'
            f'<div class="ppt-bar" style="height:{height_px:.1f}px;--bar-color:{color}"></div></div>'
        )
        note = f'<span class="ppt-bar-tag">{_e(tag)}</span>' if tag else ""
        labels.append(f'<div class="ppt-bar-label-cell"><span class="ppt-bar-label">'
                      f'{_e(label)}{note}</span></div>')
    style = " dense" if dense else ""
    return (f'<div class="ppt-chart{style}">' + "".join(bars) + '</div>'
            f'<div class="ppt-bar-labels{style}">' + "".join(labels) + '</div>')


def _green_shade(rate: float, lo: float, hi: float) -> str:
    """비율이 lo~hi 중 어디쯤인지에 따라 연두(낮음) → 초록(GOOD, 높음)으로 진해지는 색."""
    t = (rate - lo) / (hi - lo) if hi > lo else 1.0
    t = max(0.0, min(1.0, t))
    light = tuple(int(GOOD_LIGHT[i:i + 2], 16) for i in (1, 3, 5))
    dark = tuple(int(GOOD[i:i + 2], 16) for i in (1, 3, 5))
    mixed = (round(light[i] + (dark[i] - light[i]) * t) for i in range(3))
    return "#" + "".join(f"{c:02x}" for c in mixed)


def render_overview(df: pd.DataFrame) -> None:
    page_heading("취약점 진단 결과")
    basis_badge(BASIS_SIMPLE)
    total = len(df)
    vulnerable = int((df["최초 진단 결과"] == "취약").sum())
    by_domain = [(d, df[df["영역"] == d]) for d in PRESENTATION_DOMAIN_ORDER if (df["영역"] == d).any()]
    by_domain += [(d, g) for d, g in df.groupby("영역", sort=False) if d not in PRESENTATION_DOMAIN_ORDER]
    breakdown = " · ".join(f"{DOMAIN_LABELS.get(d, d)} {len(g)}" for d, g in by_domain)
    cards = [
        ("전체 점검 건수", f"{total:,}", f"{breakdown}", ""),
        ("취약 외", f"{total - vulnerable:,}", "양호 · N/A · 미입력", "양호", False),
        ("취약", f"{vulnerable:,}", f"전체의 {vulnerable / total:.0%}" if total else "-", "취약", False),
        ("진단 대상", f"{len(df[df['영역'] == '클라우드']['대상'].unique())} · "
                     f"{len(df[df['영역'] == '인프라']['대상'].unique())} · "
                     f"{len(df[df['영역'] == '웹']['대상'].unique())}", "Cloud · Infra · WEB", ""),
    ]
    metric_cards(cards)

    st.space(20)

    # 선택한 영역이 하나뿐이어도 Cloud·Infra·WEB 세 칸을 항상 보여준다 (등급 분포 차트와 같은 방식)
    domain_rates = []
    for name in PRESENTATION_DOMAIN_ORDER:
        group = df[df["영역"] == name]
        vuln_n = int((group["최초 진단 결과"] == "취약").sum())
        good_n = len(group) - vuln_n
        rate = good_n / len(group) * 100 if len(group) else 0.0
        domain_rates.append((name, rate, good_n, len(group)))
    rates_only = [r for _, r, _, _ in domain_rates]
    lo, hi = min(rates_only), max(rates_only)
    domains = [(DOMAIN_LABELS.get(name, name), rate, f"{rate:.1f}%", _green_shade(rate, lo, hi),
                f"{good_n} / {total}건")
               for name, rate, good_n, total in domain_rates]
    severity = df[df["최초 진단 결과"] == "취약"]["중요도"].value_counts()
    severity_items = [(f"중요도 {name}", float(severity.get(name, 0)),
                       str(int(severity.get(name, 0))), SEVERITY_COLORS[name],
                       f"{severity.get(name, 0) / vulnerable * 100:.1f}%" if vulnerable else "-")
                      for name in ("상", "중", "하")]
    chart_left, chart_right = st.columns(2, gap="large")
    with chart_left:
        # 오른쪽 카드는 차트 위에 범례가 있어 축선이 그만큼 아래에서 시작한다.
        # 보이지 않는 같은 높이의 범례 자리를 넣어 두 축선을 맞춘다.
        # 오른쪽 카드에만 있는 범례 줄·설명 줄만큼 안 보이는 자리를 넣어 두 카드 높이를
        # 똑같이 만든다. (가짜 min-height 로 맞추면 실제 내용보다 카드가 커져 빈 칸이 생긴다.)
        _render('<div class="ppt-card ppt-panel">'
                '<div class="ppt-card-title">분야별 양호 비율 (%)</div>'
                '<div class="ppt-legend-row" style="visibility:hidden">·</div>'
                + _vertical_chart(domains, 100, dense=True)
                + '<div class="ppt-chart-note" style="visibility:hidden">·</div></div>')
    with chart_right:
        max_count = max(1, *(d[1] for d in severity_items))
        high = int(severity.get("상", 0))
        note = (f"취약 {vulnerable:,}건 중 중요도 상 {high:,}건 ({high / vulnerable:.0%})"
                if vulnerable else "취약 항목이 없습니다.")
        _render('<div class="ppt-card ppt-panel">'
                '<div class="ppt-card-title">중요도별 취약 건수</div>'
                + legend(["상", "중", "하"], SEVERITY_COLORS)
                + _vertical_chart(severity_items, max_count * 1.2, dense=True)
                + f'<div class="ppt-chart-note">{_e(note)}</div></div>')


def _grade(df: pd.DataFrame) -> tuple[str, float | None]:
    rate = core.good_rate(df, "최초 진단 결과")
    return core.grade(rate), rate


def _summary_row(label: str, count: int, color: str) -> str:
    return (f'<div class="ppt-summary-row"><span class="ppt-dot" style="--dot:{color}"></span>'
            f'<span>{_e(label)}</span><span class="count">{count:,}</span></div>')


def _grade_panel(df: pd.DataFrame, rows: list[tuple[str, int, str]], note: str,
                 compact: bool = False, show_note: bool = True) -> str:
    # 시안 Detail 의 '등급' 카드: 큰 등급 타일 + 상태 배지 + 양호율
    grade, rate = _grade(df)
    size = "sm" if compact else "lg"
    big = "1.6rem" if compact else "2.6rem"
    rate_text = (f'<div style="margin-top:10px;font-size:1.05rem;color:var(--muted-ink);'
                 f'overflow-wrap:anywhere">양호율 ({BASIS_SIMPLE})</div>'
                 f'<div style="font-size:{big};font-weight:800;line-height:1.15;'
                 f'font-variant-numeric:tabular-nums;overflow-wrap:anywhere">{rate:.1f}%</div>'
                 if rate is not None else "")
    summary = "".join(_summary_row(*row) for row in rows)
    style = " compact" if compact else ""
    note_html = (f'<div class="ppt-small-note">A 양호 ≥ 80% · B 보통 ≥ 50% · C 취약 &lt; 50%<br>'
                 f'{_e(note)}</div>') if show_note else ""
    return (f'<div class="ppt-card ppt-detail-left{style}" style="padding:28px">'
            f'<div class="ppt-card-title">등급</div>'
            f'<div style="display:flex;align-items:center;gap:20px;flex-wrap:wrap">'
            f'{grade_tile(grade, size)}'
            f'<div style="min-width:0;flex:1 1 auto">{badge(grade_status(grade), GRADE_NAMES[grade])}'
            f'{rate_text}</div></div>'
            f'<div style="margin-top:auto">'
            f'<div class="ppt-divider"></div>{summary}{note_html}</div></div>')


def _progress_card(title: str, rows: list[tuple[str, int, int]], compact: bool = False) -> str:
    # 시안 Detail 의 '대상별 취약 현황' 카드: 칸 안에 글자가 들어간 누적 바
    # 양호(초록)를 왼쪽에 먼저 그려 양호율 중심으로 보이게 한다.
    body = "".join(stack_bar(label, [("양호", "양호", total - vulnerable),
                                     ("취약", "취약", vulnerable)])
                   for label, vulnerable, total in rows)
    style = " compact" if compact else ""
    return (f'<div class="ppt-card ppt-detail-right{style}" style="padding:28px">'
            f'<div class="ppt-card-title">{_e(title)}</div>'
            f'{legend(["양호", "취약"])}<div class="ppt-detail-scroll">{body}</div></div>')


def _severity_sorted(groups: list) -> list:
    """중요도 묶음을 상 → 중 → 하 → 그 밖 순서로 고정한다."""
    order = {name: index for index, name in enumerate(core.SEVERITY_ORDER)}
    return sorted(groups, key=lambda pair: order.get(pair[0], 99))


def _breakdown_rows(df: pd.DataFrame) -> tuple[str, list[tuple[str, int, int]]]:
    """분류가 있으면 분류별, 없으면 중요도별(상-중-하 고정) 취약 건수."""
    column = "분류" if "분류" in df.columns else "중요도"
    data = df.copy()
    data[column] = data[column].fillna("미분류").astype(str).str.strip().replace("", "미분류")
    groups = list(data.groupby(column, sort=False))
    if column == "중요도":
        groups = _severity_sorted(groups)
    rows = [(name, int((group["최초 진단 결과"] == "취약").sum()), len(group))
            for name, group in groups]
    return column, rows


def render_cloud(df: pd.DataFrame) -> None:
    cloud = df[df["영역"] == "클라우드"]
    if cloud.empty:
        page_heading("Cloud 진단 결과")
        st.info("선택한 데이터에 Cloud 항목이 없습니다.")
        return
    grade, _ = _grade(cloud)
    vulnerable = int((cloud["최초 진단 결과"] == "취약").sum())
    page_heading("Cloud 진단 결과",
                 f"{grade} 등급 — {len(cloud)}개 항목 중 취약 {vulnerable}개로 등급 “{GRADE_NAMES[grade]}”")
    basis_badge(BASIS_SIMPLE)
    severity = cloud[cloud["최초 진단 결과"] == "취약"]["중요도"].value_counts()
    column, rows = _breakdown_rows(cloud)
    left, right = st.columns([1, 3], gap="large")
    with left:
        _render(_grade_panel(cloud, [("중요도 상", int(severity.get("상", 0)), VULN),
                                     ("중요도 중", int(severity.get("중", 0)), WARN),
                                     ("중요도 하", int(severity.get("하", 0)), BORDER)],
                             "", show_note=False))
    with right:
        _render(_progress_card("분류별 양호율" if column == "분류" else "중요도별 양호율", rows))


def render_infra(df: pd.DataFrame) -> None:
    infra = df[df["영역"] == "인프라"]
    if infra.empty:
        page_heading("Infra 진단 결과")
        st.info("선택한 데이터에 Infra 항목이 없습니다.")
        return

    grade, _ = _grade(infra)
    vulnerable = int((infra["최초 진단 결과"] == "취약").sum())
    targets = list(infra.groupby("대상", sort=False))
    page_heading("Infra 진단 결과",
                 f"{grade} 등급 — 대상 {len(targets)}종 중 취약 {vulnerable}건, "
                 f"등급 “{GRADE_NAMES[grade]}”")
    basis_badge(BASIS_SIMPLE)
    severity = infra[infra["최초 진단 결과"] == "취약"]["중요도"].value_counts()
    rows = [(name, int((group["최초 진단 결과"] == "취약").sum()), len(group)) for name, group in targets]
    left, right = st.columns([1, 3], gap="large")
    with left:
        _render(_grade_panel(infra, [("중요도 상", int(severity.get("상", 0)), VULN),
                                     ("중요도 중", int(severity.get("중", 0)), WARN),
                                     ("중요도 하", int(severity.get("하", 0)), BORDER)],
                             "", show_note=False))
    with right:
        _render(_progress_card("대상별 양호율", rows))


def render_web(df: pd.DataFrame) -> None:
    web = df[df["영역"] == "웹"]
    if web.empty:
        page_heading("WEB 진단 결과")
        st.info("선택한 데이터에 WEB 항목이 없습니다.")
        return
    groups = list(web.groupby("대상", sort=False))
    vulnerable = int((web["최초 진단 결과"] == "취약").sum())
    grade, _ = _grade(web)
    page_heading("WEB 진단 결과",
                 f"{grade} 등급 — {len(groups)}개 사이트 취약 {vulnerable}건, 등급 “{GRADE_NAMES[grade]}”")
    basis_badge(BASIS_SIMPLE)
    rows = [(name, int((group["최초 진단 결과"] == "취약").sum()), len(group))
            for name, group in groups]
    left, right = st.columns([1, 3], gap="large")
    with left:
        _render(_grade_panel(web, [(name, count, VULN) for name, count, _ in rows],
                             "", show_note=False))
    with right:
        _render(_progress_card("사이트별 양호율", rows))


def render_target_detail(df: pd.DataFrame) -> None:
    """진단 대상 하나를 현재 보고서 행으로 보여 준다."""
    domain = str(df["영역"].iloc[0])
    target = str(df["대상"].iloc[0])
    vulnerable = int((df["최초 진단 결과"] == "취약").sum())
    good = int((df["최초 진단 결과"] == "양호").sum())
    na = int((df["최초 진단 결과"] == "N/A").sum())
    grade, _ = _grade(df)
    page_heading(f"{target} 상세 결과",
                 f"{domain} · {len(df)}개 항목(N/A 포함) 중 취약 {vulnerable}건 · {grade} 등급",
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

    column, rows = _breakdown_rows(df)
    left, right = st.columns([1, 2.8], gap="large")
    with left:
        _render(_grade_panel(df, [("취약", vulnerable, VULN),
                                  ("양호", good, GOOD),
                                  ("N/A", na, MUTED)],
                             f"{domain} · {target} · {len(df)}개 점검 항목(N/A 포함)", compact=True))
    with right:
        _render(_progress_card("분류별 양호율" if column == "분류" else "중요도별 양호율",
                               rows, compact=True))

    st.space(28)        # 카드와 아래 표 제목이 붙어 보이지 않도록 여백
    st.subheader("진단 항목별 결과")
    columns = [name for name in ("분류", "항목코드", "항목명", "중요도", "최초 진단 결과", "판정 근거")
               if name in df.columns]
    table = df[columns].copy()
    if "중요도" in table.columns:       # 상 → 중 → 하 순서 고정
        order = {name: index for index, name in enumerate(core.SEVERITY_ORDER)}
        table = (table.assign(_s=table["중요도"].map(order).fillna(99))
                      .sort_values("_s", kind="stable").drop(columns="_s"))
    st.dataframe(table, hide_index=True, width="stretch")
    if "판정 근거" in df.columns and df["판정 근거"].astype(str).str.contains("양호로 간주", regex=False).any():
        st.caption("Word 보고서는 취약 항목 목록만 명시합니다. 목록에 없는 점검 항목은 양호로 간주한 값입니다.")
