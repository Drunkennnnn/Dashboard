"""Slide 10 style, data-driven WBS calendar grid."""

from __future__ import annotations

import datetime as dt
from html import escape
from itertools import groupby

import pandas as pd


def _calendar_with_boundaries(calendar: pd.DataFrame, schedule: pd.DataFrame) -> pd.DataFrame:
    """Include edited task dates even when the workbook day header was not edited."""
    days = set(calendar["날짜"])
    boundaries = set(schedule["시작"].dt.date) | set(schedule["종료"].dt.date)
    additions = []
    for day in sorted(boundaries - days):
        same_month = calendar[(calendar["날짜"] <= day) & (calendar["월"] == f"{day.month}월")]
        week = str(same_month.iloc[-1]["주"]) if not same_month.empty else f"{(day.day - 1) // 7 + 1}주"
        additions.append({"날짜": day, "월": f"{day.month}월", "주": week})
    if additions:
        calendar = pd.concat([calendar, pd.DataFrame(additions)], ignore_index=True)
    return calendar.sort_values("날짜").reset_index(drop=True)


def _head_groups(rows: list[dict], key: str) -> str:
    cells = []
    for label, group in groupby(rows, key=lambda row: (row["월"], row[key])):
        count = sum(1 for _ in group)
        name = label[0] if key == "월" else label[1]
        cells.append(f'<th colspan="{count}">{escape(str(name))}</th>')
    return "".join(cells)


def build_wbs_grid(schedule: pd.DataFrame, calendar: pd.DataFrame, today: dt.date) -> str:
    """Return an escaped HTML calendar with one row per WBS phase."""
    calendar = _calendar_with_boundaries(calendar, schedule)
    dates = calendar["날짜"].tolist()
    days = calendar.to_dict("records")
    earliest, latest = schedule["시작"].min().date(), schedule["종료"].max().date()
    milestone_tasks = {"중간발표", "최종발표"}
    milestones = {
        row["종료"].date()
        for _, row in schedule.iterrows()
        if row["주요 업무"].replace(" ", "") in milestone_tasks
    }
    legend = [('수행', 'active'), ('예정', 'planned'), ('완료·마감일', 'deadline'), ('발표', 'presentation')]
    legend_html = "".join(
        f'<span class="wbs-legend"><i class="{kind}"></i>{label}</span>' for label, kind in legend
    )
    day_head = "".join(
        f'<th class="day-head{" milestone" if day in milestones else ""}">{day.day}</th>' for day in dates
    )
    body = []
    for phase, tasks in schedule.groupby("단계", sort=False):
        start, end = tasks["시작"].min().date(), tasks["종료"].max().date()
        details = " · ".join(tasks["주요 업무"].drop_duplicates().head(2).tolist())
        if tasks["주요 업무"].nunique() > 2:
            details += " 외"
        is_started = tasks["상태"].isin(["완료", "진행"]).any()
        phase_milestones = {
            row["종료"].date()
            for _, row in tasks.iterrows()
            if row["주요 업무"].replace(" ", "") in milestone_tasks
        }
        cells = []
        for day in dates:
            active_task = any(row["시작"].date() <= day <= row["종료"].date() for _, row in tasks.iterrows())
            kind = ""
            if day in phase_milestones:
                kind = "presentation"
            elif day == end:
                kind = "deadline"
            elif active_task:
                kind = "active" if is_started else "planned"
            highlight = " milestone-col" if day in milestones else ""
            cell = f'<span class="wbs-block {kind}"></span>' if kind else ""
            cells.append(f'<td class="day-cell{highlight}" title="{escape(day.isoformat())}">{cell}</td>')
        body.append(
            f'<tr class="{"phase-break" if "중간발표" in str(phase).replace(" ", "") else ""}">'
            f'<th class="phase"><strong>{escape(str(phase))}</strong><small>{escape(details)}</small></th>'
            f'<td class="period">{start:%m.%d} ~ {end:%m.%d}</td>'
            + "".join(cells) + "</tr>"
        )
    width = 390 + 27 * len(dates)
    return f"""
<style>
#wbs-slide {{font-family: 'Malgun Gothic', 'Noto Sans KR', sans-serif; color:#3a2b22;}}
#wbs-slide .wbs-meta {{display:flex; justify-content:space-between; align-items:center; gap:20px; margin:8px 0 18px; flex-wrap:wrap;}}
#wbs-slide .wbs-period {{font-size:20px; font-weight:700;}}
#wbs-slide .wbs-legends {{display:flex; gap:22px; flex-wrap:wrap; color:#5d5046;}}
#wbs-slide .wbs-legend {{display:inline-flex; align-items:center; gap:7px; font-size:14px;}}
#wbs-slide .wbs-legend i {{display:inline-block; width:17px; height:17px;}}
#wbs-slide .active {{background:#8b705b;}} #wbs-slide .planned {{background:#c7b39b;}}
#wbs-slide .deadline {{background:#87cf43;}} #wbs-slide .presentation {{background:#c33b2d;}}
#wbs-slide .wbs-scroll {{overflow-x:auto; border:1px solid #ded6cb;}}
#wbs-slide table {{border-collapse:collapse; table-layout:fixed; min-width:{width}px; width:100%;}}
#wbs-slide th, #wbs-slide td {{box-sizing:border-box; padding:0; border-right:1px solid #e4dbcf;}}
#wbs-slide thead tr:first-child th {{height:38px; background:#80776e; color:white; font-size:17px;}}
#wbs-slide thead tr:nth-child(2) th {{height:32px; background:#eee9e1; font-size:14px;}}
#wbs-slide thead tr:nth-child(3) th {{height:34px; background:#f8f4ef; color:#8b7a6c; font-size:13px; font-weight:400;}}
#wbs-slide thead .phase-head {{width:240px; min-width:240px; text-align:left; padding-left:14px;}}
#wbs-slide thead .period-head {{width:150px; min-width:150px;}}
#wbs-slide .day-head, #wbs-slide .day-cell {{width:27px; min-width:27px; text-align:center;}}
#wbs-slide thead tr:nth-child(3) th.milestone {{background:#c33b2d; color:white; font-weight:700;}}
#wbs-slide tbody tr {{height:58px;}}
#wbs-slide tbody tr:nth-child(odd) {{background:#f2ede5;}}
#wbs-slide tbody tr:nth-child(even) {{background:#fff;}}
#wbs-slide tbody .phase {{padding:6px 10px 5px 14px; text-align:left; white-space:nowrap; overflow:hidden;}}
#wbs-slide tbody .phase strong {{display:block; font-size:16px; line-height:20px;}}
#wbs-slide tbody .phase small {{display:block; color:#978577; font-size:11px; font-weight:400; overflow:hidden; text-overflow:ellipsis;}}
#wbs-slide tbody .period {{text-align:center; font-size:13px; white-space:nowrap;}}
#wbs-slide tbody .day-cell.milestone-col {{background:rgba(195,59,45,.08);}}
#wbs-slide tbody tr.phase-break {{border-bottom:2px solid #aa9a89;}}
#wbs-slide .wbs-block {{display:block; width:calc(100% - 2px); height:29px; margin:0 1px;}}
#wbs-slide .wbs-foot {{margin:12px 0 4px; color:#99887a; font-size:12px;}}
#wbs-slide .wbs-split {{text-align:center; margin-top:7px; color:#88786a; font-size:13px; font-weight:600;}}
</style>
<section id="wbs-slide">
  <div class="wbs-meta"><div class="wbs-period">기간&nbsp; {earliest:%Y.%m.%d} ~ {latest:%Y.%m.%d}</div><div class="wbs-legends">{legend_html}</div></div>
  <div class="wbs-scroll"><table aria-label="프로젝트 수행 일정 WBS"><thead>
    <tr><th class="phase-head" rowspan="3">단계 · 주요 업무</th><th class="period-head" rowspan="3">계획 기간</th>{_head_groups(days, "월")}</tr>
    <tr>{_head_groups(days, "주")}</tr><tr>{day_head}</tr>
  </thead><tbody>{''.join(body)}</tbody></table></div>
  <div class="wbs-split">◀ 중간발표 이전 (진단)&nbsp;&nbsp;&nbsp; 중간발표 이후 (조치·최종 보고) ▶</div>
  <div class="wbs-foot">엑셀 WBS의 날짜·상태 기준 · {today:%Y.%m.%d} 현재</div>
</section>
"""
