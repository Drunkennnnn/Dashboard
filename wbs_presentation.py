"""Presentation-styled, data-driven WBS calendar grid."""

from __future__ import annotations

import datetime as dt
import re
from html import escape
from itertools import groupby

import pandas as pd


DEFAULT_STYLE = {
    "row_height": 31, "day_width": 22, "bar_height": 10, "point_size": 11,
    "font_size": 12, "done_color": "#87a85c", "active_color": "#8b705b",
    "planned_color": "#c7b39b", "deadline_color": "#70b72e",
}
SIZE_LIMITS = {
    "row_height": (26, 56), "day_width": (18, 38), "bar_height": (4, 24),
    "point_size": (6, 20), "font_size": (10, 16),
}


def normalize_style(settings: dict | None = None) -> dict:
    """Keep user-selected display values within safe CSS bounds."""
    if not isinstance(settings, dict):
        settings = {}
    style = DEFAULT_STYLE.copy()
    for key, (low, high) in SIZE_LIMITS.items():
        try:
            style[key] = max(low, min(high, int(settings.get(key, style[key]))))
        except (TypeError, ValueError):
            pass
    for key in ("done_color", "active_color", "planned_color", "deadline_color"):
        color = str(settings.get(key, style[key]))
        if re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            style[key] = color
    return style


def _calendar_with_boundaries(calendar: pd.DataFrame, schedule: pd.DataFrame) -> pd.DataFrame:
    """Include edited task dates even when the workbook day header was not edited."""
    days = set(calendar["날짜"])
    boundaries = set(schedule["시작"].dropna().dt.date) | set(schedule["종료"].dropna().dt.date)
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


def build_wbs_grid(schedule: pd.DataFrame, calendar: pd.DataFrame, today: dt.date,
                   settings: dict | None = None) -> str:
    """Return an escaped presentation-style calendar with one row per source task."""
    style = normalize_style(settings)
    calendar = _calendar_with_boundaries(calendar, schedule)
    dates = calendar["날짜"].tolist()
    days = calendar.to_dict("records")
    starts, ends = schedule["시작"].dropna(), schedule["종료"].dropna()
    earliest = starts.min().date() if not starts.empty else min(dates)
    latest = ends.max().date() if not ends.empty else max(dates)
    milestones = {
        row["종료"].date()
        for _, row in schedule.iterrows()
        if "발표" in str(row["주요 업무"]) and pd.notna(row["종료"])
    }
    legend = [('완료', 'done'), ('진행', 'active'), ('대기', 'planned'), ('마감일', 'deadline')]
    legend_html = "".join(
        f'<span class="wbs-legend"><i class="{kind}"></i>{label}</span>' for label, kind in legend
    )
    day_head = "".join(
        f'<th class="day-head{" milestone" if day in milestones else ""}">{day.day}</th>' for day in dates
    )
    body = []
    previous_phase = None
    status_class = {"완료": "done", "진행": "active", "대기": "planned"}
    for _, row in schedule.iterrows():
        phase = str(row["단계"])
        if phase != previous_phase:
            body.append(f'<tr class="phase-row"><th colspan="{7 + len(dates)}">{escape(phase)}</th></tr>')
            previous_phase = phase
        status = str(row["상태"])
        kind = status_class.get(status, "other")
        start = row["시작"].date() if pd.notna(row["시작"]) else None
        end = row["종료"].date() if pd.notna(row["종료"]) else None
        progress = f'{float(row["진척률"]):g}%' if pd.notna(row["진척률"]) else "—"
        start_text = start.strftime("%Y.%m.%d") if start else "—"
        end_text = end.strftime("%Y.%m.%d") if end else "—"
        cells = []
        for day in dates:
            active = start is not None and end is not None and start <= day <= end
            is_deadline = day == end
            highlight = " milestone-col" if day in milestones else ""
            bar = f'<span class="wbs-block {kind}"></span>' if active else ""
            point = '<span class="wbs-deadline" aria-label="마감일"></span>' if is_deadline else ""
            title = f'마감 · {day:%Y-%m-%d}' if is_deadline else f'{day:%Y-%m-%d}'
            cells.append(f'<td class="day-cell{highlight}" title="{title}">{bar}{point}</td>')
        body.append(
            '<tr class="task-row">'
            f'<th class="task">{escape(str(row["주요 업무"]))}</th>'
            f'<td class="detail">{escape(str(row["세부 업무"]))}</td>'
            f'<td class="owner">{escape(str(row["담당자"]))}</td>'
            f'<td class="status"><span class="status-badge {kind}">{escape(status) or "—"}</span></td>'
            f'<td class="progress">{escape(progress)}</td>'
            f'<td class="date">{start_text}</td>'
            f'<td class="date">{end_text}</td>'
            + "".join(cells) + '</tr>'
        )
    width = 770 + style["day_width"] * len(dates)
    detail_font = max(10, style["font_size"] - 1)
    return f"""
<style>
#wbs-slide {{font-family:"Pretendard Variable", Pretendard, -apple-system, 'Malgun Gothic',
             'Noto Sans KR', sans-serif; color:#3a2b22; font-variant-numeric:tabular-nums;}}
#wbs-slide .wbs-meta {{display:flex; justify-content:space-between; align-items:center; gap:16px; margin:4px 0 12px; flex-wrap:wrap;}}
#wbs-slide .wbs-period {{font-size:17px; font-weight:650;}}
#wbs-slide .wbs-legends {{display:flex; gap:16px; flex-wrap:wrap; color:#5d5046;}}
#wbs-slide .wbs-legend {{display:inline-flex; align-items:center; gap:6px; font-size:12px;}}
#wbs-slide .wbs-legend i {{display:inline-block; width:12px; height:12px; border-radius:2px;}}
#wbs-slide .done {{background:{style['done_color']};}} #wbs-slide .active {{background:{style['active_color']};}}
#wbs-slide .planned {{background:{style['planned_color']};}} #wbs-slide .other {{background:#a5a5a5;}}
#wbs-slide .wbs-legend i.deadline {{background:{style['deadline_color']};border-radius:50%;}}
#wbs-slide .wbs-scroll {{overflow-x:auto; border:1px solid #ded6cb;}}
#wbs-slide table {{border-collapse:collapse; table-layout:fixed; min-width:{width}px; width:100%;}}
#wbs-slide th, #wbs-slide td {{box-sizing:border-box; padding:0; border-right:1px solid #e4dbcf;}}
#wbs-slide thead tr:first-child th {{height:30px; background:#80776e; color:white; font-size:13px; font-weight:650;}}
#wbs-slide thead tr:nth-child(2) th {{height:24px; background:#eee9e1; font-size:12px;}}
#wbs-slide thead tr:nth-child(3) th {{height:25px; background:#f8f4ef; color:#8b7a6c; font-size:11px; font-weight:400;}}
#wbs-slide thead .task-head {{width:112px;}} #wbs-slide thead .detail-head {{width:240px;}}
#wbs-slide thead .owner-head {{width:90px;}} #wbs-slide thead .status-head {{width:70px;}}
#wbs-slide thead .progress-head {{width:68px;}} #wbs-slide thead .date-head {{width:95px;}}
#wbs-slide .day-head, #wbs-slide .day-cell {{width:{style['day_width']}px; min-width:{style['day_width']}px; text-align:center;}}
#wbs-slide thead tr:nth-child(3) th.milestone {{background:#c33b2d; color:white; font-weight:700;}}
#wbs-slide tbody .phase-row {{height:25px;background:#eee8df;}}
#wbs-slide tbody .phase-row th {{padding:3px 9px;text-align:left;font-size:12px;font-weight:700;}}
#wbs-slide tbody .task-row {{height:{style['row_height']}px;}}
#wbs-slide tbody .task-row:nth-child(odd) {{background:#f8f4ef;}}
#wbs-slide tbody .task-row:nth-child(even) {{background:#fff;}}
#wbs-slide tbody .task,#wbs-slide tbody .detail {{padding:3px 6px;text-align:left;overflow-wrap:anywhere;}}
#wbs-slide tbody .task {{font-size:{style['font_size']}px;font-weight:650;}}
#wbs-slide tbody .detail {{font-size:{detail_font}px;color:#66594e;}}
#wbs-slide tbody .owner,#wbs-slide tbody .status,#wbs-slide tbody .progress,#wbs-slide tbody .date {{text-align:center;font-size:{detail_font}px;}}
#wbs-slide .status-badge {{display:inline-block;padding:2px 6px;border-radius:10px;color:white;font-weight:600;}}
#wbs-slide tbody .day-cell.milestone-col {{background:rgba(195,59,45,.08);}}
#wbs-slide tbody .day-cell {{position:relative;}}
#wbs-slide .wbs-block {{display:block; width:calc(100% - 2px); height:{style['bar_height']}px; margin:0 1px; border-radius:2px;}}
#wbs-slide .wbs-deadline {{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);
                            width:{style['point_size']}px;height:{style['point_size']}px;border-radius:50%;background:{style['deadline_color']};
                            box-shadow:0 0 0 2px #fff;}}
#wbs-slide .wbs-foot {{margin:9px 0 4px; color:#99887a; font-size:11px;}}
</style>
<section id="wbs-slide">
  <div class="wbs-meta"><div class="wbs-period">기간&nbsp; {earliest:%Y.%m.%d} ~ {latest:%Y.%m.%d}</div><div class="wbs-legends">{legend_html}</div></div>
  <div class="wbs-scroll"><table aria-label="프로젝트 수행 일정 WBS"><thead>
    <tr><th class="task-head" rowspan="3">주요 업무</th><th class="detail-head" rowspan="3">세부 업무</th>
    <th class="owner-head" rowspan="3">작업자</th><th class="status-head" rowspan="3">상태</th>
    <th class="progress-head" rowspan="3">진척율</th><th class="date-head" rowspan="3">시작일</th>
    <th class="date-head" rowspan="3">종료일</th>{_head_groups(days, "월")}</tr>
    <tr>{_head_groups(days, "주")}</tr><tr>{day_head}</tr>
  </thead><tbody>{''.join(body)}</tbody></table></div>
  <div class="wbs-foot">원본 Excel의 업무·작업자·상태·진척율·날짜를 행별로 표시 · {today:%Y.%m.%d} 현재</div>
</section>
"""
