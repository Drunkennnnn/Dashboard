"""Live local WBS view for the dashboard schedule tab."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from zipfile import BadZipFile

import altair as alt
import pandas as pd
import streamlit as st

from wbs import read_wbs, read_wbs_calendar
from wbs_presentation import build_wbs_grid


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
    st.html(build_wbs_grid(schedule, calendar, dt.date.today()))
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
