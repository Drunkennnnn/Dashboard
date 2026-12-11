"""예시 데이터 생성기. 실제 보고서 값이 아니라 화면 확인용 가짜 데이터입니다."""
import random
import pandas as pd

random.seed(4)
WEB = [("SI", "SQL 인젝션"), ("XS", "크로스사이트 스크립팅"), ("FU", "파일 업로드"),
       ("FD", "파일 다운로드"), ("IL", "정보 누출"), ("EP", "에러 페이지"),
       ("SM", "세션 관리"), ("BF", "약한 문자열 강도"), ("PT", "데이터 평문 전송"), ("AU", "인증 우회")]
TARGETS = [  # (영역, 대상, 코드 접두사, 항목 수, 취약 확률, 이행점검 진행률)
    ("클라우드", "AWS", "CL", 30, 0.35, 0.5),
    ("웹", "사용자 쇼핑몰", None, 0, 0.6, 1.0),
    ("웹", "관리자 쇼핑몰", None, 0, 0.5, 0.8),
    ("인프라", "Linux", "U", 24, 0.3, 1.0),
    ("인프라", "Windows", "W", 22, 0.35, 0.7),
    ("인프라", "Apache", "WA", 12, 0.4, 1.0),
    ("인프라", "Tomcat", "WT", 12, 0.4, 1.0),
    ("인프라", "IIS", "WI", 10, 0.3, 0.4),
    ("인프라", "Oracle DB", "D", 16, 0.35, 0.6),
]
rows = []
for dom, tgt, prefix, n, p_vuln, progress in TARGETS:
    items = WEB if prefix is None else [(f"{prefix}-{i:02d}", f"(예시) {tgt} 점검 항목 {i}") for i in range(1, n + 1)]
    for code, name in items:
        sev = random.choices(["상", "중", "하"], [5, 3, 2])[0]
        first = "N/A" if random.random() < 0.05 else ("취약" if random.random() < p_vuln else "양호")
        after = ""
        if first == "취약" and random.random() < progress:
            after = "양호" if random.random() < 0.85 else "취약"
        rows.append([dom, tgt, code, name, sev, first, after])
pd.DataFrame(rows, columns=["영역", "대상", "항목코드", "항목명", "중요도", "최초 진단 결과", "이행 점검 결과"]) \
    .to_csv("data/findings.csv", index=False, encoding="utf-8-sig")

pd.DataFrame([
    ["1차 진단", "2026-10-26", "2026-11-10"],
    ["중간발표", "2026-11-11", "2026-11-12"],
    ["취약점 조치", "2026-11-13", "2026-11-24"],
    ["이행점검", "2026-11-23", "2026-11-27"],
    ["최종 보고서", "2026-11-28", "2026-12-04"],
    ["확장 주제", "2026-12-01", "2026-12-16"],
    ["최종 발표", "2026-12-18", "2026-12-18"],
], columns=["단계", "시작", "종료"]).to_csv("data/schedule.csv", index=False, encoding="utf-8-sig")
print("ok", len(rows))
