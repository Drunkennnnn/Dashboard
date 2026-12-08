"""수동·AI 진단 결과를 동등하게 비교하는 계산 로직."""
from __future__ import annotations

import pandas as pd

# 비교에서는 어느 쪽도 정답으로 가정하지 않는다.
COMPARE_KEYS = ["영역", "대상", "항목코드"]
COMPARE_META = ["분류", "항목명", "중요도"]
NO_RESULT = "진단 결과 없음"
OTHER = "기타"
RESULTS = ["취약", "양호", OTHER, "N/A", NO_RESULT]

def comparison_items(df: pd.DataFrame, ai_long: pd.DataFrame, ai_names: list[str] | None = None) -> tuple[pd.DataFrame, list[str]]:
    """모든 보고서의 항목을 모은다. 이름 대신 내부 열 번호로 AI 결과를 구분한다."""
    if ai_names is None:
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
        results = results.drop_duplicates()
        if results.duplicated(COMPARE_KEYS).any():
            raise ValueError("같은 대상의 항목이 중복되어 있습니다. 보고서를 확인하세요.")
        results = results.rename(columns={source_col: col})
        items = items.merge(results, on=COMPARE_KEYS, how="left", sort=False, validate="one_to_one")
        values = items[col].fillna("").astype(str).str.strip().replace({"미확정": OTHER, "판정보류": OTHER})
        items[col] = values.where(values.isin(RESULTS), NO_RESULT)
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


def comparison_targets(df: pd.DataFrame, ai: pd.DataFrame) -> list[tuple[str, str]]:
    """AI 보고서에 있는 대상을 먼저 제시한다."""
    targets = pd.concat([source.reindex(columns=COMPARE_KEYS[:2]) for source in [ai, df]], ignore_index=True)
    return list(targets.drop_duplicates().itertuples(index=False, name=None))


def select_target(source: pd.DataFrame, target: tuple[str, str]) -> pd.DataFrame:
    if source.empty:
        return source.copy()
    return source[source["영역"].eq(target[0]) & source["대상"].eq(target[1])].copy()


def result_counts(items: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    """동일한 항목 목록에서 각 진단의 결과 건수를 독립적으로 센다."""
    rows = []
    for column, name in [("수동 진단", "수동 진단")] + [(f"ai_result_{i}", name) for i, name in enumerate(names)]:
        counts = items[column].value_counts()
        rows.append({"진단 ID": column, "진단": name,
                     **{result: int(counts.get(result, 0)) for result in RESULTS}})
    return pd.DataFrame(rows)


def ai_details(items: pd.DataFrame, ai: pd.DataFrame, name: str, index: int) -> pd.DataFrame:
    """AI가 작성한 설명·중요도와 실제 판정. 보고서에 없는 항목은 결과 없음으로 남긴다."""
    columns = ["영역", "대상", "항목코드", "항목명", "중요도", "진단 결과"]
    details = items[COMPARE_KEYS + [f"ai_result_{index}"]].rename(columns={f"ai_result_{index}": "진단 결과"})
    metadata = ai[ai["AI"].eq(name)].reindex(columns=COMPARE_KEYS + ["항목명", "중요도"]).drop_duplicates(COMPARE_KEYS)
    details = details.merge(metadata, on=COMPARE_KEYS, how="left", validate="one_to_one").fillna("")
    return details[columns]
