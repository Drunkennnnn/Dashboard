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
        app.text_input(key='ai_q').set_value('없는 항목').run()
        self.assertFalse(app.exception)
        self.assertTrue(any('조건에 맞는 항목이 없습니다.' == x.value for x in app.info))

    def test_ai_only(self):
        app = self.run_view(manual([]), ai([('Z', 'A', '1', '취약'), ('B', 'A', '1', '양호')]))
        self.assertEqual(app.selectbox(key='detail_ai').options, ['Z', 'B'])
        app.toggle[0].set_value(True).run()
        self.assertFalse(app.exception)
        self.assertTrue(any('**1건**' in m.value for m in app.markdown))

    def test_empty_and_manual_only(self):
        self.run_view(manual([]), ai([]))
        self.run_view(manual([('A', '1', '양호')]), ai([]))

    def test_all_good_and_na(self):
        self.run_view(manual([('A', '1', '양호'), ('A', '2', 'N/A')]),
                      ai([('Z', 'A', '1', '양호'), ('Z', 'A', '2', 'N/A')]))

    def test_target_defaults_to_ai_and_switches(self):
        app = self.run_view(manual([('B', '1', '양호'), ('A', '2', '취약')]),
                            ai([('Z', 'A', '2', '양호'), ('Y', 'B', '1', '취약')]))
        self.assertEqual(app.selectbox(key='comparison_target').value, ('웹', 'A'))
        self.assertTrue(any('전체 1개 항목' in caption.value for caption in app.caption))
        app.selectbox(key='comparison_target').set_value(('웹', 'B')).run()
        self.assertFalse(app.exception)
        self.assertTrue(any('이 AI의 보고서가 없습니다' in info.value for info in app.info))
        app.selectbox(key='detail_ai').set_value('Y').run()
        self.assertFalse(app.exception)
        self.assertFalse(any('이 AI의 보고서가 없습니다' in info.value for info in app.info))

    def test_tool_selection_changes_details_and_filters(self):
        app = self.run_view(manual([('A', '1', '취약')]),
                            ai([('Z', 'A', '1', '양호'), ('Y', 'A', '1', '취약'), ('Y', 'A', '2', '취약')]))
        app.multiselect(key='detail_results').set_value(['취약']).run()
        self.assertTrue(any('조건에 맞는 항목이 없습니다' in i.value for i in app.info))
        app.selectbox(key='detail_ai').set_value('Y').run()
        self.assertFalse(app.exception)
        self.assertFalse(any('조건에 맞는 항목이 없습니다' in i.value for i in app.info))
        self.assertTrue(any('**Y**' in m.value for m in app.markdown))
        self.assertTrue(any('**2건**' in m.value for m in app.markdown))
        app.multiselect(key='detail_severity').set_value(['상']).run()
        self.assertTrue(any('조건에 맞는 항목이 없습니다' in i.value for i in app.info))

    def test_more_than_five_ai_tools(self):
        names = ['Tool ' + str(i) for i in range(7)]
        app = self.run_view(manual([('A', '1', '양호')]), ai([(n, 'A', '1', '취약') for n in names]))
        self.assertEqual(app.selectbox(key='detail_ai').options, names)
        self.assertNotIn('수동 진단', app.selectbox(key='detail_ai').options)


if __name__ == '__main__':
    unittest.main()
