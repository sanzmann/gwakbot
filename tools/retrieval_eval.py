"""검색 정확도 평가: 학생이 물을 만한 질문마다 '이 자료를 찾아와야 한다' 를 정해 두고 맞히는지 센다.

AI(LLM) 를 부르지 않고 검색 단계만 본다 — 곽봇이 엉뚱하게 답하는 가장 흔한 이유가
'맞는 자료를 못 찾아서' 이기 때문이다. 검색 코드를 고치거나 자료를 늘릴 때마다 돌려서 비교한다.

실행: python -m tools.retrieval_eval        (틀린 것만 자세히: -v)

- top1: 1등으로 찾은 조각이 정답 자료에서 나왔나
- top3: 상위 3개 안에 정답 자료가 있나 (곽봇에게는 상위 수십 개가 넘어가므로 이 쪽이 더 중요)
"""
from __future__ import annotations

import sys

from app import retrieval

# (질문, 정답 자료 파일명 앞부분들 — 하나라도 맞으면 정답)
CASES: list[tuple[str, tuple[str, ...]]] = [
    # 학사
    ("공결 신청 어떻게 해?", ("20_academic_attendance",)),
    ("아파서 결석했는데 출석 인정 받을 수 있어?", ("20_academic_attendance",)),
    ("복학 신청 방법", ("20_academic_rest",)),
    ("휴학하고 싶어", ("20_academic_rest",)),
    ("군대 가는데 휴학 어떻게 해?", ("20_academic_rest",)),
    ("강의평가 언제 해?", ("20_academic_tests", "04_systems", "20_academic_course")),
    ("전공 바꾸고 싶어", ("20_academic_change",)),
    ("전과 조건이 뭐야?", ("20_academic_change",)),
    ("다른 학과로 옮길 수 있어?", ("20_academic_change",)),
    ("조기졸업 조건", ("20_academic_graduate",)),
    ("재수강하면 성적 어떻게 돼?", ("20_academic_relearning",)),
    ("계절학기 몇 학점까지 들을 수 있어?", ("20_academic_season",)),
    ("복수전공 신청하려면?", ("20_academic_double", "20_academic_multimajor")),
    ("다른 대학 학점교류 신청", ("20_academic_exchange",)),
    ("자퇴하려면 어떻게 해?", ("20_academic_leave",)),
    ("재입학 할 수 있어?", ("20_academic_readmit",)),
    ("학사경고 받으면 어떻게 돼?", ("20_academic_caution",)),
    ("마이크로디그리가 뭐야?", ("20_academic_microdegree",)),
    ("성적 어디서 확인해?", ("20_academic_tests", "04_systems")),
    ("수강신청 사이트 알려줘", ("04_systems", "03_tips_registration")),
    ("장바구니 신청이 뭐야?", ("03_tips_registration",)),
    ("포털 비밀번호 초기값", ("04_systems",)),
    # 학사일정·공지·식단 (자동 수집)
    ("수강정정 기간 언제야?", ("auto_calendar",)),
    ("기말고사 언제야?", ("auto_calendar",)),
    ("장학금 관련 최근 공지 있어?", ("auto_notices",)),
    ("오늘 점심 뭐야?", ("auto_menu",)),
    # 시설·생활
    ("열람실 좌석 예약 어떻게 해?", ("12_campus_library", "23_student_id")),
    ("스터디룸 예약 방법", ("12_campus_library",)),
    ("도서관 몇 시까지 해?", ("12_campus_library",)),
    ("편의점 어디 있어?", ("12_campus_housing", "14_campus_map", "12_campus_facility")),
    ("카페 어디 있어?", ("12_campus_facility", "14_campus_map")),
    ("학생상담 받고 싶어", ("12_campus_counsel",)),
    ("보건실 어디야?", ("12_campus_clinic", "14_campus_map")),
    ("체육관에 뭐 있어?", ("12_campus_gym",)),
    ("주차 요금 얼마야?", ("10_campus_parking",)),
    ("학생증 발급", ("23_student_id",)),
    ("기숙사 신청 방법", ("12_campus_housing",)),
    ("동아리 뭐 있어?", ("23_student_club",)),
    ("학교 지하철로 어떻게 가?", ("10_campus_location",)),
    ("미래관 어디야?", ("14_campus_map",)),
    ("장애학생지원센터 전화번호", ("11_campus_phone", "12_campus_disability")),
    ("총학생회 연락처", ("11_campus_phone", "23_student_union")),
    # 장학·등록금·병무
    ("근로장학생 하고 싶어", ("21_scholarship",)),
    ("국가장학금 신청", ("21_scholarship", "auto_notices")),
    ("등록금 분할납부 돼?", ("22_tuition_divide",)),
    ("휴학하면 등록금 돌려받아?", ("22_tuition_return", "20_academic_rest")),
    ("예비군 훈련 어디서 받아?", ("24_military",)),
    # 2026-11-27 새로 모은 자료
    ("와이파이 어떻게 연결해?", ("15_it_wifi",)),
    ("학교 이메일 만들고 싶어", ("15_it_mail",)),
    ("MS 오피스 무료로 쓸 수 있어?", ("15_it_software", "15_it_cloud")),
    ("포토샵 학교에서 무료야?", ("15_it_software",)),
    ("재학증명서 어디서 떼?", ("12_campus_certificate",)),
    ("지갑 잃어버렸어", ("12_campus_lostproperty",)),
    ("졸업유예 신청하려면?", ("20_academic_delay", "20_academic_graduate")),
    ("학적부 이름 정정", ("20_academic_hakjuk_edit",)),
    ("성희롱 상담 받을 수 있는 곳", ("12_campus_rights",)),
    ("장애학생 지원 받고 싶어", ("12_campus_disability",)),
    ("총학생회는 뭐 해?", ("23_student_union",)),
    ("학위복 대여", ("23_student_support",)),
]


def ranked_sources(question: str) -> list[str]:
    return [c.source for _, c in retrieval.rank(question)]


def main(verbose: bool = False) -> tuple[int, int, int]:
    top1 = top3 = 0
    misses = []
    for q, want in CASES:
        got = ranked_sources(q)
        hit = lambda srcs: any(s.startswith(want) for s in srcs)
        top1 += hit(got[:1])
        top3 += hit(got[:3])
        if not hit(got[:3]):
            misses.append((q, want, got[:3]))
    n = len(CASES)
    print(f"질문 {n}개 — top1 {top1}/{n} ({top1 / n:.0%}), top3 {top3}/{n} ({top3 / n:.0%})")
    for q, want, got in misses:
        print(f"  ✗ {q}  → 정답 {want[0]}…, 찾은 것 {', '.join(got) or '(없음)'}")
        if verbose:
            for s, c in retrieval.rank(q)[:3]:
                print(f"      {s:.2f} {c.source} [{c.heading[:20]}] {c.text[:70]}")
    return top1, top3, n


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main("-v" in sys.argv)
