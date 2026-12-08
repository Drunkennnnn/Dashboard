import unittest

import pandas as pd
from streamlit.testing.v1 import AppTest
from test_comparison import manual, ai


SCRIPT = """
import streamlit as st
import comparison_ui
comparison_ui.render(st.session_state['manual'], st.session_state['ai'])
"""


class ComparisonUITests(unittest.TestCase):
    def run_view(self, m, a):
        app = AppTest.from_string(SCRIPT, default_timeout=20)
        app.session_state['manual'] = m
        app.session_state['ai'] = a
        app.run()
        self.assertFalse(app.exception, str(app.exception))
        return app

    def test_disagreement_filter_and_search(self):
        app = self.run_view(manual([('A', '1', '취약'), ('A', '2', '양호')]),
                            ai([('Z', 'A', '1', '양호'), ('Z', 'A', '2', '양호')]))
        app.toggle[0].set_value(True).run()
        self.assertFalse(app.exception)
        self.assertTrue(any('**1건**' in m.value for m in app.markdown))
        app.text_input[0].set_value('없는 항목').run()
        self.assertFalse(app.exception)
        self.assertTrue(any('조건에 맞는 항목이 없습니다.' == x.value for x in app.info))

    def test_ai_only_and_undefined_rates(self):
        app = self.run_view(manual([]), ai([('Z', 'A', '1', '취약'), ('B', 'A', '1', '양호')]))
        self.assertTrue(any('일치율을 계산할 공통 항목이 없습니다.' == x.value for x in app.info))
        app.toggle[0].set_value(True).run()
        self.assertFalse(app.exception)
        self.assertTrue(any('**1건**' in m.value for m in app.markdown))

    def test_empty_and_manual_only(self):
        self.run_view(manual([]), ai([]))
        self.run_view(manual([('A', '1', '양호')]), ai([]))

    def test_all_good_and_na(self):
        self.run_view(manual([('A', '1', '양호'), ('A', '2', 'N/A')]),
                      ai([('Z', 'A', '1', '양호'), ('Z', 'A', '2', 'N/A')]))


if __name__ == '__main__':
    unittest.main()
