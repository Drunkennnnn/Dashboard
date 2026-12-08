"""수동·AI 진단 결과를 동등하게 비교하는 계산 로직."""
from __future__ import annotations

import pandas as pd

# 비교에서는 어느 쪽도 정답으로 가정하지 않는다.
COMPARE_KEYS = ["영역", "대상", "항목코드"]
COMPARE_META = ["분류", "항목명", "중요도"]
NO_RESULT = "진단 결과 없음"

def comparison_items(df: pd.DataFrame, ai_long: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """모든 보고서의 항목을 모은다. 이름 대신 내부 열 번호로 AI 결과를 구분한다."""
    ai_names = list(ai_long.get("AI", pd.Series(dtype=str)).drop_duplicates())
    sources = [df] + [ai_long[ai_long["AI"] == name] for name in ai_names]
    metadata = []
    for source in sources:
        metadata.append(source.reindex(columns=COMPARE_KEYS + COMPARE_META).fillna(""))
    catalog = pd.concat(metadata, ignore_index=True)
    # 빈 설명은 다른 보고서의 값으로 보완한다. 키만으로 묶어 설명 차이로 행이 나뉘지 않게 한다.
    catalog[COMPARE_META] = catalog[COMPARE_META].replace("", pd.NA)
    items = catalog.groupby(COMPARE_KEYS, sort=False, as_index=False).first().fillna("")
    result_cols = []
    for index, source in enumerate(sources):
        col = "수동 진단" if index == 0 else f"ai_result_{index - 1}"
        source_col = "최초 진단 결과" if index == 0 else "AI 진단 결과"
        results = source.reindex(columns=COMPARE_KEYS + [source_col]).copy()
        if results.duplicated(COMPARE_KEYS).any():
            raise ValueError("같은 대상의 항목이 중복되어 있습니다. 보고서를 확인하세요.")
        results = results.rename(columns={source_col: col})
        items = items.merge(results, on=COMPARE_KEYS, how="left", sort=False, validate="one_to_one")
        values = items[col].fillna("").astype(str).str.strip()
        items[col] = values.where(values.isin(["취약", "양호", "N/A"]), NO_RESULT)
        result_cols.append(col)
    values = items[result_cols]
    differs = values.eq("취약").any(axis=1) & values.eq("양호").any(axis=1)
    valid_count = values.isin(["취약", "양호"]).sum(axis=1)
    items["비교 상태"] = "비교할 결과 부족"
    items.loc[valid_count >= 2, "비교 상태"] = "결과 같음"
    items.loc[differs, "비교 상태"] = "결과 다름"
    items["N/A 수"] = values.eq("N/A").sum(axis=1)
    items["결과 없음 수"] = values.eq(NO_RESULT).sum(axis=1)
    return items, ai_names


def ai_compare(df: pd.DataFrame, ai_long: pd.DataFrame) -> pd.DataFrame:
    """수동과 각 AI의 결과를 같은 항목 범위에서 나란히 비교한다."""
    items, names = comparison_items(df, ai_long)
    columns = COMPARE_KEYS + COMPARE_META + ["수동 진단", "AI", "AI 진단", "비교 가능"]
    frames = []
    for index, name in enumerate(names):
        frame = items[COMPARE_KEYS + COMPARE_META + ["수동 진단", f"ai_result_{index}"]].copy()
        frame = frame.rename(columns={f"ai_result_{index}": "AI 진단"})
        frame["AI"] = name
        frame["비교 가능"] = frame[["수동 진단", "AI 진단"]].isin(["취약", "양호"]).all(axis=1)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)[columns] if frames else pd.DataFrame(columns=columns)


def ai_summary(cmp_df: pd.DataFrame, by: str = "AI") -> pd.DataFrame:
    """공통으로 판정한 항목의 일치율과 진단별 N/A·누락 건수."""
    columns = [by, "비교 항목", "수동 취약", "AI 취약", "결과 같음", "결과 다름",
               "수동 N/A", "AI N/A", "수동 결과 없음", "AI 결과 없음",
               "결과 일치율(%)", "취약 항목 일치율(%)"]
    rows = []
    for name, group in cmp_df.groupby(by, sort=False):
        valid = group[group["비교 가능"]]
        manual, ai = valid["수동 진단"], valid["AI 진단"]
        same = int(manual.eq(ai).sum())
        both_v = int((manual.eq("취약") & ai.eq("취약")).sum())
        any_v = int((manual.eq("취약") | ai.eq("취약")).sum())
        rows.append({by: name, "비교 항목": len(valid),
                     "수동 취약": int(manual.eq("취약").sum()), "AI 취약": int(ai.eq("취약").sum()),
                     "결과 같음": same, "결과 다름": len(valid) - same,
                     "수동 N/A": int(group["수동 진단"].eq("N/A").sum()),
                     "AI N/A": int(group["AI 진단"].eq("N/A").sum()),
                     "수동 결과 없음": int(group["수동 진단"].eq(NO_RESULT).sum()),
                     "AI 결과 없음": int(group["AI 진단"].eq(NO_RESULT).sum()),
                     "결과 일치율(%)": round(same / len(valid) * 100, 1) if len(valid) else None,
                     "취약 항목 일치율(%)": round(both_v / any_v * 100, 1) if any_v else None})
    return pd.DataFrame(rows, columns=columns)


