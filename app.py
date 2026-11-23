"""취약점 진단 프로젝트 대시보드 (Streamlit).

실행:  streamlit run app.py
데이터: data/findings.csv, data/schedule.csv (지금은 예시 데이터)
"""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

import core
import presentation_ui

BASE = Path(__file__).parent
load_dotenv(BASE / ".env", override=False)
C_FIRST, C_AFTER = "#2a78d6", "#eb6834"           # 최초 진단 / 이행 점검
C_STATUS = {"조치 완료": "#0ca30c", "미조치": "#d03b3b", "미점검": "#898781"}
PHASES = ["최초 진단", "이행 점검"]

st.set_page_config(page_title="취약점 진단 프로젝트 대시보드", page_icon="🛡️", layout="wide", initial_sidebar_state="collapsed")
presentation_ui.apply_theme()


# ───────────────────────── 데이터 ─────────────────────────
@st.cache_data
def read_table(path_or_bytes, name: str) -> pd.DataFrame:
    if name.lower().endswith((".xlsx", ".xlsm")):
        return pd.read_excel(path_or_bytes)
    return pd.read_csv(path_or_bytes)


def load_findings() -> tuple[pd.DataFrame, bool]:
    up = st.sidebar.file_uploader("진단 결과 파일 (CSV / Excel)", type=["csv", "xlsx", "xlsm"],
                                  help="필수 열: " + ", ".join(core.REQUIRED_COLS))
    if up is not None:
        return core.normalize(read_table(up, up.name)), False
    return core.normalize(read_table(BASE / "data" / "findings.csv", "findings.csv")), True


def get_api_key() -> str | None:
    """우선순위: .streamlit/secrets.toml → 환경 변수 → 사이드바 입력."""
    try:
        key = st.secrets["OPENAI_API_KEY"]
    except Exception:
        key = None
    return key or os.environ.get("OPENAI_API_KEY") or st.session_state.get("api_key_input") or None


def ask_openai(messages: list[dict], model: str, key: str) -> str:
    from openai import OpenAI  # 설치 안 된 환경에서도 나머지 탭은 뜨도록 여기서 import
    resp = OpenAI(api_key=key).chat.completions.create(model=model, messages=messages)
    return resp.choices[0].message.content or ""


# ───────────────────────── 사이드바 ─────────────────────────
st.sidebar.header("데이터")
try:
    df_all, is_sample = load_findings()
except Exception as e:  # 열 이름이 다르거나 파일이 깨진 경우
    st.error(f"데이터를 읽지 못했습니다: {e}")
    st.stop()

st.sidebar.header("필터")
domains = [d for d in core.DOMAIN_ORDER if d in set(df_all["영역"])] + \
          sorted(set(df_all["영역"]) - set(core.DOMAIN_ORDER))
sel_domains = st.sidebar.multiselect("영역", domains, default=domains)
df = df_all[df_all["영역"].isin(sel_domains)]

st.sidebar.header("등급 가중치")
st.sidebar.caption("항목 중요도")
sev_w = {s: st.sidebar.number_input(f"중요도 {s}", 0.0, 10.0, v, 0.5, key=f"sev_{s}")
         for s, v in zip(core.SEVERITY_ORDER, (3.0, 2.0, 1.0))}
st.sidebar.caption("진단 영역")
dom_w = {d: st.sidebar.number_input(d, 0.0, 10.0, 1.0, 0.5, key=f"dom_{d}") for d in domains}

st.sidebar.header("AI 설정")
if not get_api_key():
    st.sidebar.text_input("OpenAI API 키", type="password", key="api_key_input",
                          help="secrets.toml 또는 환경 변수 OPENAI_API_KEY로 넣어 두면 이 칸은 사라집니다.")
model = st.sidebar.text_input("모델", os.environ.get("OPENAI_MODEL", "gpt-4o-mini"))

# ───────────────────────── 본문 ─────────────────────────
if is_sample:
    st.sidebar.caption("현재 예시 데이터입니다. 실제 결과 파일을 업로드해 수치를 확인하세요.")
if df.empty:
    st.info("선택한 영역에 데이터가 없습니다.")
    st.stop()

dom_sum = core.summarize(df, "영역", sev_w)
tgt_sum = core.summarize(df, "대상", sev_w)
tab_over, tab_cloud, tab_infra, tab_web, tab_remediation, tab_grade, tab_items, tab_plan, tab_ai = st.tabs(["전체 결과", "Cloud", "Infra", "WEB", "이행 현황", "등급", "취약 항목", "일정", "AI 분석"])

# ── 발표자료와 같은 진단 결과 화면 ──
with tab_over:
    presentation_ui.render_overview(df)
with tab_cloud:
    presentation_ui.render_cloud(df)
with tab_infra:
    presentation_ui.render_infra(df)
with tab_web:
    presentation_ui.render_web(df)

# ── 이행 현황 ──
with tab_remediation:
    presentation_ui.page_heading("이행 점검 현황")
    first_v = int(dom_sum["최초 취약"].sum())
    done = int(dom_sum["조치 완료"].sum())
    left = int(dom_sum["미조치"].sum() + dom_sum["미점검"].sum())
    k = st.columns(4)
    k[0].metric("진단 항목", f"{int(dom_sum['진단 항목'].sum()):,}")
    k[1].metric("최초 취약", f"{first_v:,}")
    k[2].metric("조치 완료", f"{done:,}", help="이행점검에서 양호로 바뀐 항목")
    k[3].metric("조치율", f"{done / first_v * 100:.1f}%" if first_v else "-", f"남은 취약 {left}건", delta_color="off")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("영역별 취약 건수: 최초 진단 → 이행 점검")
        long = pd.concat([
            dom_sum.assign(단계="최초 진단", 취약=dom_sum["최초 취약"]),
            dom_sum.assign(단계="이행 점검", 취약=dom_sum["미조치"] + dom_sum["미점검"]),
        ])[["영역", "단계", "취약"]]
        base = alt.Chart(long).encode(
            x=alt.X("영역:N", sort=domains, title=None, axis=alt.Axis(labelAngle=0)),
            xOffset=alt.XOffset("단계:N", sort=PHASES),
            y=alt.Y("취약:Q", title="취약 건수"),
            tooltip=["영역", "단계", "취약"])
        bars = base.mark_bar(cornerRadiusEnd=4).encode(
            color=alt.Color("단계:N", sort=PHASES, title=None,
                            scale=alt.Scale(domain=PHASES, range=[C_FIRST, C_AFTER]),
                            legend=alt.Legend(orient="top")))
        st.altair_chart(bars + base.mark_text(dy=-8).encode(text="취약:Q"))
        st.caption("이행 점검 막대는 미조치 + 미점검(아직 점검 전) 건수입니다.")
    with c2:
        st.subheader("대상별 조치 상태")
        long = tgt_sum.melt("대상", core.STATUS_ORDER, "조치 상태", "건수")
        long["순서"] = long["조치 상태"].map({s: i for i, s in enumerate(core.STATUS_ORDER)})
        st.altair_chart(alt.Chart(long).mark_bar(stroke="white", strokeWidth=1).encode(
            y=alt.Y("대상:N", sort=list(tgt_sum["대상"]), title=None),
            x=alt.X("건수:Q", title="최초 취약 항목 수"),
            color=alt.Color("조치 상태:N", title=None,
                            scale=alt.Scale(domain=core.STATUS_ORDER, range=[C_STATUS[s] for s in core.STATUS_ORDER]),
                            legend=alt.Legend(orient="top")),
            order="순서:Q", tooltip=["대상", "조치 상태", "건수"]))

    with st.expander("표로 보기"):
        st.dataframe(tgt_sum[["대상", "진단 항목", "최초 취약", "조치 완료", "미조치", "미점검", "조치율(%)"]], hide_index=True)

# ── 등급 ──
with tab_grade:
    presentation_ui.page_heading("등급 변화")
    st.caption("등급표: A 양호 80% 이상 / B 보통 50~80% 미만 / C 취약 50% 미만. "
               "가중 양호율 = 양호 항목 가중치 합 ÷ (양호+취약) 항목 가중치 합, N/A 제외. 가중치는 사이드바에서 조정합니다.")
    o_first = core.overall_rate(dom_sum, "최초 가중 양호율(%)", dom_w)
    o_after = core.overall_rate(dom_sum, "이행 후 가중 양호율(%)", dom_w)
    k = st.columns(2 + len(dom_sum))
    k[0].metric("종합 등급 (최초)", f"{core.grade(o_first)} · {o_first:.1f}%" if o_first is not None else "-")
    k[1].metric("종합 등급 (이행 후)", f"{core.grade(o_after)} · {o_after:.1f}%" if o_after is not None else "-",
                f"{o_after - o_first:+.1f}%p" if None not in (o_first, o_after) else None)
    for col, (_, r) in zip(k[2:], dom_sum.iterrows()):
        col.metric(r["영역"], f"{r['최초 등급']} → {r['이행 후 등급']}", f"{r['이행 후 가중 양호율(%)']:.1f}%", delta_color="off")

    st.subheader("영역별 가중 양호율")
    long = pd.concat([
        dom_sum.assign(단계="최초 진단", 양호율=dom_sum["최초 가중 양호율(%)"]),
        dom_sum.assign(단계="이행 점검", 양호율=dom_sum["이행 후 가중 양호율(%)"]),
    ])[["영역", "단계", "양호율"]].round(1)
    bars = alt.Chart(long).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("영역:N", sort=domains, title=None, axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("단계:N", sort=PHASES),
        y=alt.Y("양호율:Q", title="가중 양호율(%)", scale=alt.Scale(domain=[0, 100])),
        color=alt.Color("단계:N", sort=PHASES, title=None,
                        scale=alt.Scale(domain=PHASES, range=[C_FIRST, C_AFTER]), legend=alt.Legend(orient="top")),
        tooltip=["영역", "단계", "양호율"])
    lines = pd.DataFrame({"기준": [core.GRADE_A, core.GRADE_B], "라벨": ["A 기준 80%", "B 기준 50%"]})
    rule = alt.Chart(lines).mark_rule(strokeDash=[4, 4], color="#52514e").encode(y="기준:Q")
    text = alt.Chart(lines).mark_text(align="right", dx=-4, dy=-6, color="#52514e").encode(
        y="기준:Q", x=alt.value("width"), text="라벨:N")
    st.altair_chart(bars + rule + text)

    st.subheader("대상별 등급")
    cols = ["대상", "진단 항목", "최초 양호율(%)", "최초 가중 양호율(%)", "최초 등급",
            "이행 후 양호율(%)", "이행 후 가중 양호율(%)", "이행 후 등급"]
    st.dataframe(tgt_sum[cols].round(1), hide_index=True)

# ── 취약 항목 ──
with tab_items:
    presentation_ui.page_heading("취약 항목")
    vuln = df[df["최초 진단 결과"] == "취약"]
    f = st.columns([2, 2, 2, 3])
    s_tgt = f[0].multiselect("대상", list(vuln["대상"].unique()))
    s_sev = f[1].multiselect("중요도", core.SEVERITY_ORDER)
    s_st = f[2].multiselect("조치 상태", core.STATUS_ORDER)
    q = f[3].text_input("검색 (항목코드·항목명)")
    view = vuln
    if s_tgt:
        view = view[view["대상"].isin(s_tgt)]
    if s_sev:
        view = view[view["중요도"].isin(s_sev)]
    if s_st:
        view = view[view["조치 상태"].isin(s_st)]
    if q:
        view = view[view["항목코드"].str.contains(q, case=False, regex=False) |
                    view["항목명"].str.contains(q, case=False, regex=False)]
    st.caption(f"{len(view)}건 / 최초 취약 {len(vuln)}건")
    show = view[["영역", "대상", "항목코드", "항목명", "중요도", "최초 진단 결과", "이행 점검 결과", "조치 상태"]]
    st.dataframe(show, hide_index=True, height=520)
    st.download_button("CSV로 내려받기", show.to_csv(index=False).encode("utf-8-sig"), "취약항목.csv", "text/csv")

# ── 일정 ──
with tab_plan:
    presentation_ui.page_heading("프로젝트 수행 일정")
    sched_path = BASE / "data" / "schedule.csv"
    if not sched_path.exists():
        st.info("data/schedule.csv가 없습니다. (열: 단계, 시작, 종료)")
    else:
        sc = pd.read_csv(sched_path, parse_dates=["시작", "종료"])
        today = pd.Timestamp(dt.date.today())
        sc["상태"] = ["완료" if e < today else ("예정" if s > today else "진행 중") for s, e in zip(sc["시작"], sc["종료"])]
        sc["종료_표시"] = sc["종료"] + pd.Timedelta(days=1)  # 종료일 하루를 막대에 포함
        states = ["완료", "진행 중", "예정"]
        bars = alt.Chart(sc).mark_bar(cornerRadius=4, height=18).encode(
            y=alt.Y("단계:N", sort=list(sc["단계"]), title=None),
            x=alt.X("시작:T", title=None, axis=alt.Axis(format="%m.%d")), x2="종료_표시:T",
            color=alt.Color("상태:N", title=None, legend=alt.Legend(orient="top"),
                            scale=alt.Scale(domain=states, range=["#898781", C_FIRST, "#b7d3f6"])),
            tooltip=["단계", alt.Tooltip("시작:T", format="%Y-%m-%d"), alt.Tooltip("종료:T", format="%Y-%m-%d"), "상태"])
        now = alt.Chart(pd.DataFrame({"오늘": [today]})).mark_rule(color="#d03b3b", strokeDash=[4, 4]).encode(x="오늘:T")
        st.altair_chart(bars + now)
        d_day = (sc["종료"].max() - today).days
        st.caption(f"빨간 점선 = 오늘 · 마지막 일정({sc['단계'].iloc[-1]})까지 D-{d_day}" if d_day >= 0 else "빨간 점선 = 오늘")
        if is_sample:
            st.caption("일정 날짜도 예시입니다. data/schedule.csv를 실제 날짜로 고치세요.")

# ── AI 분석 ──
with tab_ai:
    presentation_ui.page_heading("AI 분석")
    key = get_api_key()
    if not key:
        st.info("OpenAI API 키가 없습니다. 사이드바에 입력하거나 .streamlit/secrets.toml에 OPENAI_API_KEY를 넣으세요.")
    else:
        system = ("너는 취약점 진단 프로젝트의 보안 컨설턴트다. 아래 대시보드 데이터만 근거로 한국어로 간결하게 답한다. "
                  "데이터에 없는 내용은 추측하지 말고 없다고 말한다.\n\n" + core.ai_context(df, dom_sum))
        st.caption(f"현재 필터가 적용된 집계표와 남은 취약 항목 목록이 {model} 모델로 전송됩니다.")
        st.session_state.setdefault("chat", [])
        b1, b2 = st.columns([1, 5])
        prompt = None
        if b1.button("총평 생성"):
            prompt = "영역별 조치 현황과 등급 변화를 요약하고, 남은 취약 항목 중 우선 조치할 것을 중요도 기준으로 짚어줘."
        if b2.button("대화 지우기"):
            st.session_state.chat = []
        for m in st.session_state.chat:
            st.chat_message(m["role"]).write(m["content"])
        prompt = st.chat_input("진단 결과에 대해 질문하세요") or prompt
        if prompt:
            st.chat_message("user").write(prompt)
            st.session_state.chat.append({"role": "user", "content": prompt})
            try:
                with st.spinner("분석 중…"):
                    answer = ask_openai([{"role": "system", "content": system}] + st.session_state.chat, model, key)
            except ImportError:
                st.error("openai 패키지가 없습니다: pip install openai")
            except Exception as e:
                st.error(f"OpenAI 호출 실패: {e}")
            else:
                st.chat_message("assistant").write(answer)
                st.session_state.chat.append({"role": "assistant", "content": answer})
