"""Live local WBS view for the dashboard schedule tab."""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from wbs import read_wbs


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
    except (OSError, ValueError, KeyError, TypeError) as exc:
        st.error(f"WBS 파일을 읽지 못했습니다: {exc}")
        return

    modified = dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    st.caption(f"WBS 원본: {path.name} · 마지막 저장: {modified} · 10초마다 새로고침")
    phases = schedule["단계"].drop_duplicates().tolist()
    selected = st.selectbox("단계", ["전체"] + phases, key="wbs_phase")
    view = schedule if selected == "전체" else schedule[schedule["단계"] == selected]

    cols = st.columns(4)
    cols[0].metric("전체 업무", f"{len(view)}건")
    cols[1].metric("완료", f"{(view['상태'] == '완료').sum()}건")
    cols[2].metric("진행", f"{(view['상태'] == '진행').sum()}건")
    cols[3].metric("평균 진척률", f"{view['진척률'].mean():.0f}%")

    chart = view.copy().reset_index(drop=True)
    chart["업무"] = [f"{i + 1:02d}. {row['주요 업무']} · {row['세부 업무']}" for i, row in chart.iterrows()]
    chart["종료_표시"] = chart["종료"] + pd.Timedelta(days=1)
    states = ["완료", "진행", "대기"]
    bars = alt.Chart(chart).mark_bar(cornerRadius=4, height=15).encode(
        y=alt.Y("업무:N", sort=chart["업무"].tolist(), title=None),
        x=alt.X("시작:T", title=None, axis=alt.Axis(format="%m.%d")),
        x2="종료_표시:T",
        color=alt.Color("상태:N", title=None,
                        scale=alt.Scale(domain=states, range=["#0ca30c", "#2a78d6", "#898781"])),
        tooltip=["단계", "주요 업무", "세부 업무", "담당자", "상태", alt.Tooltip("진척률:Q", format=".0f"),
                 alt.Tooltip("시작:T", format="%Y-%m-%d"), alt.Tooltip("종료:T", format="%Y-%m-%d")],
    )
    today = alt.Chart(pd.DataFrame({"오늘": [pd.Timestamp(dt.date.today())]})).mark_rule(
        color="#d03b3b", strokeDash=[4, 4]
    ).encode(x="오늘:T")
    st.altair_chart((bars + today).properties(height=max(250, len(chart) * 23)), width="stretch")
    st.dataframe(view.style.format({"진척률": "{:.0f}%", "시작": "{:%Y-%m-%d}", "종료": "{:%Y-%m-%d}"}),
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
