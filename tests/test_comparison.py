import unittest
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

    def test_rates_are_symmetric_and_use_common_scope(self):
        m = manual([("A", str(i), v) for i, v in enumerate(["취약", "취약", "양호", "양호", "N/A", ""])])
        a = ai([("Z", "A", str(i), v) for i, v in enumerate(["취약", "양호", "취약", "양호", "취약", "취약"])])
        result = core.ai_summary(core.ai_compare(m, a)).iloc[0]
        self.assertEqual(result["비교 항목"], 4)
        self.assertEqual(result["결과 일치율(%)"], 50)
        self.assertEqual(result["취약 항목 일치율(%)"], 33.3)
        self.assertEqual(result["수동 취약"], 2)
        self.assertEqual(result["AI 취약"], 2)
        self.assertEqual(result["수동 N/A"], 1)
        self.assertEqual(result["수동 결과 없음"], 1)
        swapped_m = a.drop(columns="AI").rename(columns={"AI 진단 결과": "최초 진단 결과"})
        swapped_a = m.rename(columns={"최초 진단 결과": "AI 진단 결과"}).assign(AI="Z")
        swapped = core.ai_summary(core.ai_compare(swapped_m, swapped_a)).iloc[0]
        for col in ["결과 일치율(%)", "취약 항목 일치율(%)"]:
            self.assertEqual(result[col], swapped[col])

    def test_ai_disagreement_without_manual_and_upload_order(self):
        a = ai([("Z", "A", "1", "취약"), ("B", "A", "1", "양호"), ("B", "B", "1", "취약")])
        items, names = core.comparison_items(manual([]), a)
        self.assertEqual(names, ["Z", "B"])
        self.assertEqual(items.iloc[0]["비교 상태"], "결과 다름")
        self.assertEqual(items.iloc[1]["비교 상태"], "비교할 결과 부족")
        score = core.ai_summary(core.ai_compare(manual([]), a))
        self.assertEqual(score["AI"].tolist(), names)
        self.assertTrue(score["결과 일치율(%)"].isna().all())

    def test_na_and_missing_are_not_disagreement(self):
        items, _ = core.comparison_items(manual([("A", "1", "N/A"), ("A", "2", "미기재")]),
                                         ai([("Z", "A", "1", "취약"), ("Z", "A", "2", "N/A")]))
        self.assertFalse(items["비교 상태"].eq("결과 다름").any())
        self.assertEqual(items["N/A 수"].sum(), 2)
        self.assertEqual(items["결과 없음 수"].sum(), 1)

    def test_empty_and_no_vulnerabilities(self):
        items, names = core.comparison_items(manual([]), ai([]))
        self.assertTrue(items.empty)
        self.assertEqual(names, [])
        self.assertTrue(core.ai_summary(core.ai_compare(manual([]), ai([]))).empty)
        score = core.ai_summary(core.ai_compare(manual([("A", "1", "양호")]), ai([("Z", "A", "1", "양호")]))).iloc[0]
        self.assertEqual(score["결과 일치율(%)"], 100)
        self.assertTrue(pd.isna(score["취약 항목 일치율(%)"]))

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
