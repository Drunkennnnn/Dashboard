"""대시보드 계산 로직 (Streamlit과 분리해 두어 단독으로 테스트 가능)."""
from __future__ import annotations

import pandas as pd

REQUIRED_COLS = ["영역", "대상", "항목코드", "항목명", "중요도", "최초 진단 결과", "이행 점검 결과"]
DOMAIN_ORDER = ["클라우드", "웹", "인프라"]
# 화면은 영역(클라우드/웹/인프라)이 아니라 진단 유형 단위로 나눈다.
# WEB은 유형 하나로 묶지 않고 사이트별로 따로 센다.
TYPE_ORDER = ["AWS", "Windows", "Linux", "Apache", "Tomcat", "IIS", "DBMS", "WEB"]
GROUP_ORDERS = {"영역": DOMAIN_ORDER, "진단 유형": TYPE_ORDER}
SEVERITY_ORDER = ["상", "중", "하"]
STATUS_ORDER = ["조치 완료", "미조치", "미점검"]

# 팀 등급표: A 양호 80% 이상 / B 보통 50~80% 미만 / C 취약 50% 미만
GRADE_A, GRADE_B = 80.0, 50.0

# 등급 산정에 쓰는 열. 기본은 단순 양호율이고, 중요도 가중을 켜면 가중 양호율을 쓴다.
BASE_RATE_COLS = {"최초": "최초 기준 양호율(%)", "이행 후": "이행 후 기준 양호율(%)"}
RESULT_COLS = {"최초": "최초 진단 결과", "이행 후": "이행 후 결과"}


def rate_label(weighted: bool) -> str:
    return "가중 양호율(%)" if weighted else "양호율(%)"


def grade(pct: float | None) -> str:
    if pct is None or pd.isna(pct):
        return "-"
    if pct >= GRADE_A:
        return "A"
    if pct >= GRADE_B:
        return "B"
    return "C"


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """열 이름·값을 정리하고 파생 열(이행 후 결과, 조치 상태)을 붙인다."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"필수 열이 없습니다: {', '.join(missing)}")
    for c in REQUIRED_COLS:
        df[c] = df[c].fillna("").astype(str).str.strip()
    df = df[df["항목코드"] != ""].reset_index(drop=True)

    first, after = df["최초 진단 결과"], df["이행 점검 결과"]
    # 이행점검은 최초 진단에서 '취약'이던 항목만 수행 → 나머지는 최초 결과를 그대로 승계
    # 최초 취약인데 이행 점검 결과가 비어 있으면 아직 점검 전이므로 취약으로 계산
    eff = after.where(after != "", first)
    df["이행 후 결과"] = eff

    status = pd.Series("해당 없음", index=df.index)
    vuln = first == "취약"
    status[vuln & (after == "양호")] = "조치 완료"
    status[vuln & (after == "취약")] = "미조치"
    status[vuln & (after == "")] = "미점검"
    df["조치 상태"] = status
    if "진단 유형" in df.columns:
        df["진단 유형"] = df["진단 유형"].fillna("").astype(str).str.strip()
    else:  # 업로드 파일이나 예시 CSV에는 없으므로 대상 이름 앞부분에서 만든다.
        df["진단 유형"] = df["대상"].str.split("·").str[0].str.strip()
    df.loc[df["진단 유형"] == "", "진단 유형"] = df["영역"]
    # WEB 보고서는 사이트 3개를 한 유형으로 묶으므로, 사이트 이름으로 풀어 준다.
    web = df["영역"] == "웹"
    df.loc[web, "진단 유형"] = df.loc[web, "대상"]
    return df


def group_order(df: pd.DataFrame, column: str = "진단 유형") -> list[str]:
    """정해진 유형을 먼저, 나머지(WEB 사이트 등)는 데이터에 나온 순서대로."""
    seen = list(dict.fromkeys(df[column]))
    known = [name for name in TYPE_ORDER if name in seen]
    return known + [name for name in seen if name not in TYPE_ORDER]


def good_rate(df: pd.DataFrame, col: str, sev_w: dict[str, float] | None = None) -> float | None:
    """양호율(%). N/A는 제외. sev_w를 주면 중요도 가중 양호율."""
    d = df[df[col].isin(["양호", "취약"])]
    if d.empty:
        return None
    w = d["중요도"].map(sev_w).fillna(1.0) if sev_w else pd.Series(1.0, index=d.index)
    total = w.sum()
    if total == 0:
        return None
    return float(w[d[col] == "양호"].sum() / total * 100)


def summarize(df: pd.DataFrame, by: str, sev_w: dict[str, float], weighted: bool = False,
              order: list[str] | None = None) -> pd.DataFrame:
    """진단 유형/대상별 집계. weighted가 True면 등급을 중요도 가중 양호율로 산정한다."""
    rows = []
    for key, g in df.groupby(by, sort=False):
        first_v = int((g["최초 진단 결과"] == "취약").sum())
        done = int((g["조치 상태"] == "조치 완료").sum())
        s_first, s_after = good_rate(g, "최초 진단 결과"), good_rate(g, "이행 후 결과")
        w_first = good_rate(g, "최초 진단 결과", sev_w)
        w_after = good_rate(g, "이행 후 결과", sev_w)
        b_first, b_after = (w_first, w_after) if weighted else (s_first, s_after)
        rows.append({
            by: key,
            "진단 항목": int(g["최초 진단 결과"].isin(["양호", "취약"]).sum()),
            "점검 건수": int(len(g)),
            "N/A": int((g["최초 진단 결과"] == "N/A").sum()),
            "최초 취약": first_v,
            "조치 완료": done,
            "미조치": int((g["조치 상태"] == "미조치").sum()),
            "미점검": int((g["조치 상태"] == "미점검").sum()),
            "조치율(%)": round(done / first_v * 100, 1) if first_v else None,
            "최초 양호율(%)": s_first,
            "이행 후 양호율(%)": s_after,
            "최초 가중 양호율(%)": w_first,
            "이행 후 가중 양호율(%)": w_after,
            "최초 기준 양호율(%)": b_first,
            "이행 후 기준 양호율(%)": b_after,
            "최초 등급": grade(b_first),
            "이행 후 등급": grade(b_after),
        })
    out = pd.DataFrame(rows)
    names = order or GROUP_ORDERS.get(by)
    if names and not out.empty:
        rank = {name: index for index, name in enumerate(names)}
        out["_o"] = out[by].map(rank).fillna(99)
        out = out.sort_values(["_o", by]).drop(columns="_o").reset_index(drop=True)
    return out


def overall_rate(summary: pd.DataFrame, col: str, group_w: dict[str, float],
                 key: str = "진단 유형") -> float | None:
    """유형별 양호율을 유형 가중치로 다시 평균한 종합 점수."""
    d = summary.dropna(subset=[col])
    if d.empty:
        return None
    w = d[key].map(group_w).fillna(1.0)
    if w.sum() == 0:
        return None
    return float((d[col] * w).sum() / w.sum())


def overall(df: pd.DataFrame, summary: pd.DataFrame, phase: str,
            group_w: dict[str, float], weighted: bool, key: str = "진단 유형") -> float | None:
    """종합 양호율. 가중을 끄면 전체 항목을 한 번에 세고, 켜면 유형 가중 평균을 쓴다."""
    if weighted:
        return overall_rate(summary, BASE_RATE_COLS[phase], group_w, key)
    return good_rate(df, RESULT_COLS[phase])


REMAINING_STATUS = ["미조치", "미점검"]
PRIORITY_COLS = ["진단 유형", "분류", "항목코드", "항목명", "중요도", "영향 대상", "잔여 건수",
                 "조치 완료", "대상 목록", "우선순위 점수"]


def priority(df: pd.DataFrame, sev_w: dict[str, float] | None = None) -> pd.DataFrame:
    """남은 취약 항목을 항목코드로 묶는다.

    같은 설정 문제가 여러 대상에 걸쳐 있으면 한 번에 고칠 수 있으므로,
    중요도 × 영향 대상 수로 순서를 매긴다. 대상별로 쪼개진 보고서로는 보이지 않는 묶음이다.
    """
    left = df[df["조치 상태"].isin(REMAINING_STATUS)]
    if left.empty:
        return pd.DataFrame(columns=PRIORITY_COLS)

    rows = []
    # 같은 항목코드는 영역 안에서 묶는다. WEB은 화면에서 사이트별로 쪼개 보지만
    # 'EP가 3개 사이트에 다 있다' 같은 묶음은 사이트를 가로질러야 보인다.
    for (domain, code), group in left.groupby(["영역", "항목코드"], sort=False):
        severity = group["중요도"].mode()
        targets = list(dict.fromkeys(group["대상"]))
        same = df[(df["영역"] == domain) & (df["항목코드"] == code)]
        rows.append({
            "진단 유형": ", ".join(dict.fromkeys(group["진단 유형"])),
            "분류": str(group["분류"].iloc[0]) if "분류" in group.columns else "",
            "항목코드": code,
            "항목명": group["항목명"].iloc[0],
            "중요도": severity.iloc[0] if not severity.empty else "미표기",
            "영향 대상": len(targets),
            "잔여 건수": int(len(group)),
            "조치 완료": int((same["조치 상태"] == "조치 완료").sum()),
            "대상 목록": ", ".join(targets),
        })
    out = pd.DataFrame(rows)
    weights = sev_w or dict(zip(SEVERITY_ORDER, (3.0, 2.0, 1.0)))
    out["우선순위 점수"] = (out["중요도"].map(weights).fillna(1.0) * out["영향 대상"]).round(1)
    rank = {name: index for index, name in enumerate(SEVERITY_ORDER)}
    out["_s"] = out["중요도"].map(rank).fillna(len(SEVERITY_ORDER))
    out = out.sort_values(["우선순위 점수", "잔여 건수", "_s"], ascending=[False, False, True])
    return out.drop(columns="_s").reset_index(drop=True)[PRIORITY_COLS]


def ai_context(df: pd.DataFrame, domain_summary: pd.DataFrame, max_items: int = 80,
               extra: str = "") -> str:
    """AI에 넘길 요약 텍스트. 집계표 + 아직 남은 취약 항목."""
    cols = ["진단 유형", "진단 항목", "최초 취약", "조치 완료", "미조치", "미점검",
            "최초 기준 양호율(%)", "이행 후 기준 양호율(%)", "최초 등급", "이행 후 등급"]
    parts = ["[진단 유형별 집계]", domain_summary[cols].round(1).to_csv(index=False)]
    remain = df[df["조치 상태"].isin(["미조치", "미점검"])]
    parts.append(f"[남은 취약 항목 {len(remain)}건 중 최대 {max_items}건]")
    parts.append(remain[["진단 유형", "대상", "항목코드", "항목명", "중요도", "조치 상태"]]
                 .head(max_items).to_csv(index=False))
    if extra:
        parts.append(extra)
    return "\n".join(parts)
