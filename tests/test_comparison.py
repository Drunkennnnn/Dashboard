import unittest
from io import BytesIO
from unittest.mock import patch

import pandas as pd
import diagnosis_comparison as core
import report_data


def manual(rows):
    return pd.DataFrame([dict(영역="웹", 대상=target, 항목코드=code, 항목명="항목 " + code,
                              중요도="상", **{"최초 진단 결과": result}) for target, code, result in rows],
                        columns=core.COMPARE_KEYS + ["항목명", "중요도", "최초 진단 결과"])


def ai(rows):
    return pd.DataFrame([dict(영역="웹", 대상=target, 항목코드=code, 항목명="AI 항목 " + code,
                              중요도="중", AI=name, **{"AI 진단 결과": result})
                         for name, target, code, result in rows],
                        columns=core.COMPARE_KEYS + ["항목명", "중요도", "AI", "AI 진단 결과"])


class ComparisonTests(unittest.TestCase):
    def test_union_and_target_identity(self):
        items, names = core.comparison_items(manual([("A", "1", "취약"), ("B", "1", "양호")]),
                                            ai([("Z", "A", "2", "취약")]))
        self.assertEqual(len(items), 3)
        self.assertEqual(names, ["Z"])
        extra = items[items["항목코드"] == "2"].iloc[0]
        self.assertEqual(extra["수동 진단"], core.NO_RESULT)
        self.assertEqual(extra["항목명"], "AI 항목 2")
        self.assertEqual(extra["ai_result_0"], "취약")

    def test_counts_include_all_results_without_manual_baseline(self):
        m = manual([("A", "1", "취약"), ("A", "2", "N/A"), ("B", "1", "양호")])
        a = ai([("Z", "A", "2", "양호"), ("Z", "A", "3", "취약"), ("B", "B", "1", "취약")])
        targets = core.comparison_targets(m, a)
        self.assertEqual(targets[0], ("웹", "A"))
        items, names = core.comparison_items(core.select_target(m, targets[0]), core.select_target(a, targets[0]), ["Z", "B"])
        self.assertEqual(len(items), 3)
        counts = core.result_counts(items, names)
        self.assertEqual(counts["진단"].tolist(), ["수동 진단", "Z", "B"])
        self.assertEqual(counts[core.RESULTS].sum(axis=1).tolist(), [3, 3, 3])
        self.assertEqual(counts.iloc[0][core.RESULTS].tolist(), [1, 0, 0, 1, 1])
        self.assertEqual(counts.iloc[1][core.RESULTS].tolist(), [1, 1, 0, 0, 1])
        self.assertEqual(counts.iloc[2][core.NO_RESULT], 3)
        detail = core.ai_details(items, core.select_target(a, targets[0]), "Z", 0)
        self.assertEqual(detail.loc[detail["항목코드"] == "3", "항목명"].iloc[0], "AI 항목 3")
        self.assertEqual(detail.loc[detail["항목코드"] == "1", "진단 결과"].iloc[0], core.NO_RESULT)
        self.assertEqual(detail.loc[detail["항목코드"] == "2", "중요도"].iloc[0], "중")

    def test_duplicate_findings_count_once(self):
        m = manual([("A", "1", "취약"), ("A", "1", "취약")])
        a = ai([("Z", "A", "1", "양호"), ("Z", "A", "1", "양호")])
        items, names = core.comparison_items(m, a)
        self.assertEqual(len(items), 1)
        self.assertEqual(core.result_counts(items, names)[core.RESULTS].sum(axis=1).tolist(), [1, 1])

    def test_ai_disagreement_without_manual_and_upload_order(self):
        a = ai([("Z", "A", "1", "취약"), ("B", "A", "1", "양호"), ("B", "B", "1", "취약")])
        items, names = core.comparison_items(manual([]), a)
        self.assertEqual(names, ["Z", "B"])
        self.assertEqual(items.iloc[0]["비교 상태"], "결과 다름")
        self.assertEqual(items.iloc[1]["비교 상태"], "비교할 결과 부족")
        counts = core.result_counts(items, names)
        self.assertEqual(counts["진단"].tolist(), ["수동 진단"] + names)
        self.assertEqual(counts.iloc[0][core.NO_RESULT], 2)

    def test_na_and_missing_are_not_disagreement(self):
        items, _ = core.comparison_items(manual([("A", "1", "N/A"), ("A", "2", "미기재")]),
                                         ai([("Z", "A", "1", "취약"), ("Z", "A", "2", "N/A")]))
        self.assertFalse(items["비교 상태"].eq("결과 다름").any())
        self.assertEqual(items["N/A 수"].sum(), 2)
        self.assertEqual(items["결과 없음 수"].sum(), 1)

    def test_other_is_separate_from_na_and_missing(self):
        items, names = core.comparison_items(
            manual([("A", "1", "기타"), ("A", "2", "N/A")]),
            ai([("Z", "A", "1", "취약"), ("Z", "A", "3", "판정보류")]))
        self.assertEqual(items.loc[items["항목코드"] == "1", "수동 진단"].iloc[0], "기타")
        self.assertEqual(items.loc[items["항목코드"] == "1", "비교 상태"].iloc[0], "비교할 결과 부족")
        self.assertEqual(items.loc[items["항목코드"] == "3", "ai_result_0"].iloc[0], "기타")
        self.assertEqual(core.result_counts(items, names)["기타"].tolist(), [1, 1])
        self.assertEqual(report_data._result("미확정"), "기타")
        self.assertEqual(report_data._status("판정보류"), "기타")

    def test_word_report_keeps_explicit_other_and_na(self):
        tables = [
            [["항목코드", "진단항목"], ["A-1", "첫 항목"], ["A-2", "둘째 항목"]],
            [["항목코드", "진단결과"], ["A-1", "미확정"], ["A-2", "N/A"]],
        ]
        with patch.object(report_data, "_word_tables", return_value=tables):
            rows = report_data._word_rows(BytesIO(), "sample.docx", "웹", "사용자 쇼핑몰")
        self.assertEqual([row["최초 진단 결과"] for row in rows], ["기타", "N/A"])

    def test_empty_and_no_vulnerabilities(self):
        items, names = core.comparison_items(manual([]), ai([]))
        self.assertTrue(items.empty)
        self.assertEqual(names, [])
        counts = core.result_counts(items, names)
        self.assertEqual(counts[core.RESULTS].sum().sum(), 0)
        items, names = core.comparison_items(manual([("A", "1", "양호")]), ai([("Z", "A", "1", "양호")]))
        self.assertEqual(core.result_counts(items, names)["양호"].tolist(), [1, 1])

    def test_reserved_ai_name_does_not_overwrite_metadata(self):
        items, names = core.comparison_items(manual([("A", "1", "양호")]), ai([("항목명", "A", "1", "취약")]))
        self.assertEqual(items.iloc[0]["항목명"], "항목 1")
        self.assertEqual(names, ["항목명"])

    def test_loader_preserves_ai_only_metadata(self):
        records = manual([("A", "1", "취약")]).assign(보고서="sample.docx").to_dict("records")
        with patch.object(report_data, "_read_one", return_value=records):
            result = report_data.load_ai_reports((("sample.docx", "WEB/사용자 쇼핑몰", "Z", b""),))
        self.assertEqual(result.iloc[0]["항목명"], "항목 1")
        self.assertEqual(result.iloc[0]["중요도"], "상")


if __name__ == "__main__":
    unittest.main()
