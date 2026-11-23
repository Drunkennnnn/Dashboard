# 취약점 진단 프로젝트 대시보드 (Streamlit)

## 실행
    pip install -r requirements.txt
    streamlit run app.py

## OpenAI 키
로컬에서는 `.env.example`을 `.env`로 복사하고 `OPENAI_API_KEY`에 발급받은 키를 넣습니다.
`.env`는 Git에서 제외되며, 변경한 뒤에는 앱을 다시 실행하세요.

`.streamlit/secrets.toml.example`을 `.streamlit/secrets.toml`로 복사하고 키를 넣습니다.
(환경 변수 `OPENAI_API_KEY`나 사이드바 입력도 가능, 모델은 사이드바 또는 `OPENAI_MODEL`)

## 데이터 (지금은 예시)
`data/findings.csv` — 한 행 = 대상 1개의 진단 항목 1개

| 열 | 값 |
|---|---|
| 영역 | 클라우드 / 웹 / 인프라 |
| 대상 | AWS, 사용자 쇼핑몰, Linux, Tomcat … |
| 항목코드, 항목명 | 주통기 항목 |
| 중요도 | 상 / 중 / 하 |
| 최초 진단 결과 | 양호 / 취약 / N/A |
| 이행 점검 결과 | 양호 / 취약 / 빈칸(아직 점검 전) — 최초 취약 항목만 채움 |

`data/schedule.csv` — 단계, 시작, 종료 (YYYY-MM-DD)

`make_sample_data.py`는 예시 데이터를 다시 만드는 스크립트입니다.

## 발표자료 스타일
전체 결과(13쪽), Cloud(15쪽), Infra(16쪽), WEB(24쪽) 화면은 중간점검 발표자료의 색상과 카드·차트 배치를 따릅니다.
표시되는 수치는 예시 CSV 또는 업로드 파일에서 계산됩니다. 설정은 왼쪽 메뉴(☰)에서 조정합니다.

## 구조
- `app.py` 화면 (전체 결과 / Cloud / Infra / WEB / 이행 현황 / 등급 / 취약 항목 / 일정 / AI 분석)
- `core.py` 계산 (양호율, 가중 등급, 조치 상태)
- `presentation_ui.py` 발표자료 스타일의 결과 화면
