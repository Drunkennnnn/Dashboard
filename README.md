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

## 구조
- `app.py` 화면 (개요 / 등급 / 취약 항목 / 일정 / AI 분석)
- `core.py` 계산 (양호율, 가중 등급, 조치 상태)
