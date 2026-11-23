"""대시보드 계산 로직 (Streamlit과 분리해 두어 단독으로 테스트 가능)."""
from __future__ import annotations

import pandas as pd

REQUIRED_COLS = ["영역", "대상", "항목코드", "항목명", "중요도", "최초 진단 결과", "이행 점검 결과"]
DOMAIN_ORDER = ["클라우드", "웹", "인프라"]
SEVERITY_ORDER = ["상", "중", "하"]
STATUS_ORDER = ["조치 완료", "미조치", "미점검"]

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
    return df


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


def summarize(df: pd.DataFrame, by: str, sev_w: dict[str, float]) -> pd.DataFrame:
    rows = []
    for key, g in df.groupby(by, sort=False):
        first_v = int((g["최초 진단 결과"] == "취약").sum())
        done = int((g["조치 상태"] == "조치 완료").sum())
        w_first = good_rate(g, "최초 진단 결과", sev_w)
        w_after = good_rate(g, "이행 후 결과", sev_w)
        rows.append({
            by: key,
            "진단 항목": int(g["최초 진단 결과"].isin(["양호", "취약"]).sum()),
            "최초 취약": first_v,
            "조치 완료": done,
            "미조치": int((g["조치 상태"] == "미조치").sum()),
            "미점검": int((g["조치 상태"] == "미점검").sum()),
            "조치율(%)": round(done / first_v * 100, 1) if first_v else None,
            "최초 양호율(%)": good_rate(g, "최초 진단 결과"),
            "이행 후 양호율(%)": good_rate(g, "이행 후 결과"),
            "최초 가중 양호율(%)": w_first,
            "이행 후 가중 양호율(%)": w_after,
            "최초 등급": grade(w_first),
            "이행 후 등급": grade(w_after),
        })
    out = pd.DataFrame(rows)
    if by == "영역" and not out.empty:
        out["_o"] = out["영역"].map({d: i for i, d in enumerate(DOMAIN_ORDER)}).fillna(99)
        out = out.sort_values("_o").drop(columns="_o").reset_index(drop=True)
    return out


def overall_rate(domain_summary: pd.DataFrame, col: str, dom_w: dict[str, float]) -> float | None:
    """영역별 가중 양호율을 영역 가중치로 다시 평균한 종합 점수."""
    d = domain_summary.dropna(subset=[col])
    if d.empty:
        return None
    w = d["영역"].map(dom_w).fillna(1.0)
    if w.sum() == 0:
        return None
    return float((d[col] * w).sum() / w.sum())


def ai_context(df: pd.DataFrame, domain_summary: pd.DataFrame, max_items: int = 80) -> str:
    """AI에 넘길 요약 텍스트. 집계표 + 아직 남은 취약 항목."""
    cols = ["영역", "진단 항목", "최초 취약", "조치 완료", "미조치", "미점검",
            "최초 가중 양호율(%)", "이행 후 가중 양호율(%)", "최초 등급", "이행 후 등급"]
    parts = ["[영역별 집계]", domain_summary[cols].round(1).to_csv(index=False)]
    remain = df[df["조치 상태"].isin(["미조치", "미점검"])]
    parts.append(f"[남은 취약 항목 {len(remain)}건 중 최대 {max_items}건]")
    parts.append(remain[["영역", "대상", "항목코드", "항목명", "중요도", "조치 상태"]]
                 .head(max_items).to_csv(index=False))
    return "\n".join(parts)
