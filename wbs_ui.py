"""Live local WBS view for the dashboard schedule tab."""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from zipfile import BadZipFile

import altair as alt
import pandas as pd
import streamlit as st

from wbs import read_wbs, read_wbs_calendar
from wbs_presentation import build_wbs_grid, normalize_style


def _saved_style(base: Path) -> dict:
    path = base / ".wbs_style.json"
    try:
        return normalize_style(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return normalize_style()


def _style_controls(base: Path) -> dict:
    saved = _saved_style(base)
    with st.expander("WBS 화면 디자인 조정"):
        st.caption("변경 즉시 아래 표에 적용됩니다. 원본 Excel은 수정하지 않습니다.")
        left, right = st.columns(2)
        with left:
            row_height = st.slider("업무 행 높이", 26, 56, saved["row_height"], key="wbs_row_height")
            bar_height = st.slider("일정 막대 두께", 4, 24, saved["bar_height"], key="wbs_bar_height")
            font_size = st.slider("업무 글자 크기", 10, 16, saved["font_size"], key="wbs_font_size")
        with right:
            day_width = st.slider("날짜 칸 너비", 18, 38, saved["day_width"], key="wbs_day_width")
            point_size = st.slider("마감 포인트 크기", 6, 20, saved["point_size"], key="wbs_point_size")
        colors = st.columns(4)
        done_color = colors[0].color_picker("완료", saved["done_color"], key="wbs_done_color")
        active_color = colors[1].color_picker("진행", saved["active_color"], key="wbs_active_color")
        planned_color = colors[2].color_picker("대기", saved["planned_color"], key="wbs_planned_color")
        deadline_color = colors[3].color_picker("마감", saved["deadline_color"], key="wbs_deadline_color")
        style = normalize_style({
            "row_height": row_height, "day_width": day_width,
            "bar_height": bar_height, "point_size": point_size, "font_size": font_size,
            "done_color": done_color, "active_color": active_color,
            "planned_color": planned_color, "deadline_color": deadline_color,
        })
        if st.button("화면 설정 저장", key="wbs_save_style"):
            path = base / ".wbs_style.json"
            temporary = base / ".wbs_style.json.tmp"
            try:
                temporary.write_text(json.dumps(style, ensure_ascii=False, indent=2), encoding="utf-8")
                temporary.replace(path)
                st.success("이 PC의 화면 설정을 저장했습니다.")
            except OSError as exc:
                st.error(f"화면 설정을 저장하지 못했습니다: {exc}")
    return style


def _wbs_path(base: Path) -> tuple[Path, bool]:
    configured = os.environ.get("WBS_PATH", "").strip()
    if configured:
        path = Path(configured).expanduser()
        return (path if path.is_absolute() else base / path).resolve(), True
    return base.parent / "산출물" / "취약점진단_WBS.xlsx", False


@st.fragment(run_every="10s")
def render_schedule(base: Path) -> None:
    """Reread the WBS on every fragment refresh so saved edits appear live."""
    path, configured = _wbs_path(base)
    if not path.is_file():
        if configured:
            st.warning(f"설정한 WBS 파일을 찾을 수 없습니다: {path}")
            return
        st.info("로컬 WBS 파일이 없어 예시 일정을 표시합니다. .env의 WBS_PATH에 파일 경로를 설정할 수 있습니다.")
        _render_sample(base / "data" / "schedule.csv")
        return

    try:
        schedule = read_wbs(path)
        calendar = read_wbs_calendar(path)
        modified = dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    except (OSError, ValueError, KeyError, TypeError, BadZipFile) as exc:
        st.error(f"WBS 파일을 읽지 못했습니다: {exc}")
        return

    st.caption(f"WBS 원본: {path.name} · 마지막 저장: {modified} · 10초마다 새로고침")
    style = _style_controls(base)
    st.html(build_wbs_grid(schedule, calendar, dt.date.today(), style))
    with st.expander("세부 업무 보기"):
        st.dataframe(schedule.style.format({"진척률": "{:.0f}%", "시작": "{:%Y-%m-%d}", "종료": "{:%Y-%m-%d}"}),
                     hide_index=True, width="stretch")


def _render_sample(path: Path) -> None:
    if not path.is_file():
        st.info("예시 일정 파일도 없습니다.")
        return
    schedule = pd.read_csv(path, parse_dates=["시작", "종료"])
    schedule["종료_표시"] = schedule["종료"] + pd.Timedelta(days=1)
    st.altair_chart(alt.Chart(schedule).mark_bar(cornerRadius=4, height=18).encode(
        y=alt.Y("단계:N", sort=schedule["단계"].tolist(), title=None),
        x=alt.X("시작:T", title=None, axis=alt.Axis(format="%m.%d")),
        x2="종료_표시:T",
        tooltip=["단계", alt.Tooltip("시작:T", format="%Y-%m-%d"), alt.Tooltip("종료:T", format="%Y-%m-%d")],
    ), width="stretch")
