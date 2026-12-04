"""대시보드 계산 로직 (Streamlit과 분리해 두어 단독으로 테스트 가능)."""
from __future__ import annotations

import pandas as pd

REQUIRED_COLS = ["영역", "대상", "항목코드", "항목명", "중요도", "최초 진단 결과", "이행 점검 결과"]
DOMAIN_ORDER = ["클라우드", "웹", "인프라"]
SEVERITY_ORDER = ["상", "중", "하"]
STATUS_ORDER = ["조치 완료", "조치 미흡", "미조치", "미점검"]
# AI 진단 결과를 사람이 한 최초 진단과 비교한 결과
AI_MATCH_VULN, AI_MATCH_GOOD = "일치 (둘 다 취약)", "일치 (둘 다 양호)"
AI_MISSED, AI_EXTRA = "AI 놓침", "AI만 취약"
AI_EXCLUDED, AI_NOT_RUN = "비교 제외 (N/A)", "AI 미진단"
AI_ORDER = [AI_MATCH_VULN, AI_MISSED, AI_EXTRA, AI_MATCH_GOOD, AI_EXCLUDED, AI_NOT_RUN]

# 팀 등급표: A 양호 80% 이상 / B 보통 50~80% 미만 / C 취약 50% 미만
GRADE_A, GRADE_B = 80.0, 50.0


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

    # '부분조치' 구분은 이행점검 단계에서만 의미가 있다. 보고서가 최초 진단 결과 칸에도
    # (예: '미흡'처럼) 같은 낱말을 썼을 경우, 최초 진단 결과는 항상 양호/취약 둘뿐이어야
    # good_rate() 같은 계산에서 빠지지 않는다 — 최초 진단 결과에서는 부분조치를 취약으로 되돌린다.
    df["최초 진단 결과"] = df["최초 진단 결과"].replace({"부분조치": "취약"})

    first, after_raw = df["최초 진단 결과"], df["이행 점검 결과"]
    # '부분조치'(일부만 손댐)도 아직 취약이므로, 등급·양호율 계산용 결과에서는 취약으로 센다.
    # 조치 상태(완료/미흡/미조치)에서만 둘을 구분해서 보여준다.
    after = after_raw.replace({"부분조치": "취약"})
    # 이행점검은 최초 진단에서 '취약'이던 항목만 수행 → 나머지는 최초 결과를 그대로 승계
    # 최초 취약인데 이행 점검 결과가 비어 있으면 아직 점검 전이므로 취약으로 계산
    eff = after.where(after != "", first)
    df["이행 후 결과"] = eff

    status = pd.Series("해당 없음", index=df.index)
    vuln = first == "취약"
    status[vuln & (after_raw == "양호")] = "조치 완료"
    status[vuln & (after_raw == "부분조치")] = "조치 미흡"
    status[vuln & (after_raw == "취약")] = "미조치"
    # 이행점검 결과가 비어 있으면(아직 점검 전) '미점검'. 인프라는 재점검에서 그 항목이
    # 'N/A'(해당 없음, 예: 자산이 없어짐)로 나올 수도 있는데, 이 경우도 확정된 양호/취약
    # 판정이 없다는 점에서 같으므로 '미점검'으로 묶는다 — 안 그러면 이 항목들이 조치 상태
    # 네 가지(완료/미흡/미조치/미점검) 중 어디에도 안 들어가서, 최초 취약 합계와
    # 조치 상태별 합계가 안 맞게 된다.
    status[vuln & after_raw.isin(["", "N/A"])] = "미점검"
    df["조치 상태"] = status

    return df


def ai_compare(df: pd.DataFrame, ai_long: pd.DataFrame) -> pd.DataFrame:
    """AI 보고서마다 최초 진단(사람) 결과와 항목별로 비교한 긴 표를 만든다.

    AI가 진단한 대상(예: 사용자 쇼핑몰)의 최초 진단 항목만 비교한다.
    AI 보고서에 없는 항목은 'AI 미진단', N/A 가 낀 항목은 '비교 제외'.
    """
    keys = ["영역", "대상", "항목코드"]
    cols = ["영역", "대상", "분류", "항목코드", "항목명", "중요도", "최초 진단 결과"]
    cols = [c for c in cols if c in df.columns]
    out = []
    for ai_name, g in ai_long.groupby("AI", sort=False):
        covered = g[["영역", "대상"]].drop_duplicates()
        base = df[cols].merge(covered, on=["영역", "대상"], how="inner")
        m = base.merge(g[keys + ["AI 진단 결과"]], on=keys, how="left")
        m["AI 진단 결과"] = m["AI 진단 결과"].fillna("")
        m.insert(0, "AI", ai_name)
        out.append(m)
    if not out:
        return pd.DataFrame(columns=["AI"] + cols + ["AI 진단 결과", "AI 비교"])
    cmp_df = pd.concat(out, ignore_index=True)
    first, ai = cmp_df["최초 진단 결과"], cmp_df["AI 진단 결과"]
    cmp = pd.Series(AI_EXCLUDED, index=cmp_df.index)
    cmp[(first == "취약") & (ai == "취약")] = AI_MATCH_VULN
    cmp[(first == "양호") & (ai == "양호")] = AI_MATCH_GOOD
    cmp[(first == "취약") & (ai == "양호")] = AI_MISSED
    cmp[(first == "양호") & (ai == "취약")] = AI_EXTRA
    cmp[ai == ""] = AI_NOT_RUN
    cmp_df["AI 비교"] = cmp
    return cmp_df


def ai_summary(cmp_df: pd.DataFrame, by: str = "AI") -> pd.DataFrame:
    """AI별 성적표.

    - 일치율: 비교한 항목 중 AI와 사람의 판정이 같은 비율
    - 탐지율: 사람이 취약으로 찾은 항목 중 AI도 취약으로 찾은 비율 (높을수록 놓친 게 적음)
    - 정확도: AI가 취약이라고 한 항목 중 사람도 취약으로 본 비율 (높을수록 헛짚은 게 적음)
    """
    rows = []
    for key, g in cmp_df.groupby(by, sort=False):
        n = {c: int((g["AI 비교"] == c).sum()) for c in AI_ORDER}
        compared = n[AI_MATCH_VULN] + n[AI_MATCH_GOOD] + n[AI_MISSED] + n[AI_EXTRA]
        human_v = n[AI_MATCH_VULN] + n[AI_MISSED]
        ai_v = n[AI_MATCH_VULN] + n[AI_EXTRA]
        rows.append({
            by: key,
            "비교 항목": compared,
            "수동 취약": human_v,
            "AI 취약": ai_v,
            AI_MATCH_VULN: n[AI_MATCH_VULN],
            AI_MISSED: n[AI_MISSED],
            AI_EXTRA: n[AI_EXTRA],
            AI_NOT_RUN: n[AI_NOT_RUN],
            "일치율(%)": round((n[AI_MATCH_VULN] + n[AI_MATCH_GOOD]) / compared * 100, 1) if compared else None,
            "탐지율(%)": round(n[AI_MATCH_VULN] / human_v * 100, 1) if human_v else None,
            "정확도(%)": round(n[AI_MATCH_VULN] / ai_v * 100, 1) if ai_v else None,
        })
    return pd.DataFrame(rows)


def good_rate(df: pd.DataFrame, col: str) -> float | None:
    """화면 표시용 항목 수 기준 양호율(%) = 양호 ÷ (양호 + 취약). N/A는 제외.

    보고서의 공식 등급·배점(중요도 가중 + '상' 준수율 상한)과는 별개로, 대시보드에서
    보여주는 보조 지표다."""
    d = df[df[col].isin(["양호", "취약"])]
    if d.empty:
        return None
    return float((d[col] == "양호").sum() / len(d) * 100)


def summarize(df: pd.DataFrame, by: str) -> pd.DataFrame:
    """항목 단위 양호/취약 수를 집계한다. 등급·배점 가중치 계산은 하지 않는다 — 결과보고서가
    이미 그 기준(중요도 배점 가중 + '상' 준수율 등급 상한)대로 산정해 올라오기 때문이다."""
    rows = []
    for key, g in df.groupby(by, sort=False):
        first_v = int((g["최초 진단 결과"] == "취약").sum())
        done = int((g["조치 상태"] == "조치 완료").sum())
        rate_first = good_rate(g, "최초 진단 결과")
        rate_after = good_rate(g, "이행 후 결과")
        rows.append({
            by: key,
            "진단 항목": int(g["최초 진단 결과"].isin(["양호", "취약"]).sum()),
            "최초 취약": first_v,
            "조치 완료": done,
            "조치 미흡": int((g["조치 상태"] == "조치 미흡").sum()),
            "미조치": int((g["조치 상태"] == "미조치").sum()),
            "미점검": int((g["조치 상태"] == "미점검").sum()),
            "조치율(%)": round(done / first_v * 100, 1) if first_v else None,
            "최초 양호율(%)": rate_first,
            "이행 후 양호율(%)": rate_after,
            "최초 등급": grade(rate_first),
            "이행 후 등급": grade(rate_after),
        })
    out = pd.DataFrame(rows)
    if by == "영역" and not out.empty:
        out["_o"] = out["영역"].map({d: i for i, d in enumerate(DOMAIN_ORDER)}).fillna(99)
        out = out.sort_values("_o").drop(columns="_o").reset_index(drop=True)
    return out
