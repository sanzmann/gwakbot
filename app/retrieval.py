"""질문과 관련된 지식 조각만 골라내는 간단한 검색기.

Groq 무료 티어는 분당 입력 토큰이 ~7,000 으로 빡빡해서 자료 전체를 매번 넣을 수 없다.
임베딩 없이 한글 2글자(바이그램) 겹침으로 점수를 매기는 방식 — 학교 공지처럼
고유명사·날짜 위주 텍스트에는 이 정도로 충분히 잘 맞는다.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta

from . import clock  # 한국 시간 기준 (서버는 UTC 로 돈다)
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# 항상 통째로 넣는 기본 자료 (작고 자주 쓰임)
ALWAYS_INCLUDE = ("01_school_overview.md", "02_graduation_summary.md")
CONTEXT_BUDGET_CHARS = 4000  # ≈ 2,400 토큰 (한국어 기준 0.6 tok/char)

_DATE_RE = re.compile(r"(20\d\d)[.\-](\d\d)[.\-](\d\d)")
_WORD_RE = re.compile(r"[가-힣a-zA-Z0-9]+")
_URL_IN_HEADING_RE = re.compile(r"\s*\(https?://[^)]*\)")
META_PREFIXES = ("수집 시각", "수집일", "출처:", "각 게시판")  # 수집 파일의 머리말은 검색 대상에서 제외

# 질문에서 떼어낼 조사·어미 (2글자 초과 단어의 끝에서만)
_PARTICLE_RE = re.compile(r"(에서는|에서도|에서|에게|으로|이랑|한테|까지|부터|이나|이든|에는|에도|에|은|는|이|가|을|를|의|도|로|와|과|랑|야|요)$")
# 검색에 도움 안 되는 흔한 말
STOPWORDS = {
    "학교", "우리", "서울과기대", "과기대", "서울과학기술대학교", "곽봇", "좀", "혹시", "그리고", "근데",
    "있어", "있나", "있니", "있어요", "있나요", "없어", "어디", "어디야", "어디에", "어딨어", "뭐야", "뭐", "무엇",
    "언제", "언제야", "어떻게", "어떤", "알려줘", "알려주세요", "궁금해", "해줘", "보여줘", "말해줘", "관련", "대해",
    "정보", "안내", "질문", "이번", "오늘", "지금", "요즘", "최근", "제일", "가장",
    # 말끝·서술어 — 검색어로 들어가면 엉뚱한 조각의 '하려', '싶어' 같은 글자에 걸린다
    "하고", "하면", "해야", "하는", "할", "수", "해", "돼", "되", "되나", "받고", "받을", "받으면", "싶어", "싶은데",
    "가능", "가능해", "몇", "다른", "거", "것", "뭐가", "뭔가", "있을까", "있지", "되는", "하는법", "방법은",
    "타야", "타고", "타면", "가려면", "가는", "가야", "내야", "봐야", "들을",
}

# 말끝 (명사 뒤에 붙은 것만 떼어낸다: "휴학하고" → "휴학", "신청하려면" → "신청")
_ENDING_RE = re.compile(r"(하고싶어|하고싶은데|하려면|하려고|하는데|하는법|했는데|하고|하면|하는|해야|했어|할까|하기|해요|"
                        r"되면|되나요|되나|돼요|받으려면|받으면|으려면|려면)$")


# "오늘 점심 뭐야?" 처럼 상대적 날짜로 묻는 질문을, 자료에 적힌 날짜 표기로 바꿔 준다
_WEEKDAYS = "월화수목금토일"
_RELATIVE_DAYS = {"오늘": 0, "금일": 0, "내일": 1, "낼": 1, "모레": 2, "어제": -1}


def _expand_dates(query: str, today: date | None = None) -> str:
    today = today or clock.today()
    extra = []
    for word, delta in _RELATIVE_DAYS.items():
        if word in query:
            d = today + timedelta(days=delta)
            extra += [f"{d.day}일", _WEEKDAYS[d.weekday()], f"{d.month}월", d.strftime("%Y-%m-%d")]
    if "이번주" in query or "이번 주" in query:
        extra.append(f"{today.month}월")
    return query + (" " + " ".join(extra) if extra else "")


# 학생이 쓰는 말과 학교 자료의 표기가 다를 때 검색어에 함께 넣어 준다
SYNONYMS = {
    "기숙사": "생활관", "생활관": "기숙사",
    "아침": "조식", "점심": "중식", "저녁": "석식",
    "조식": "아침", "중식": "점심", "석식": "저녁",
    "식당": "식단", "밥": "식단 식당", "메뉴": "식단",
    "사이트": "주소 시스템 홈페이지", "링크": "주소", "홈페이지": "주소",
    "포털": "포탈 학생포탈", "포탈": "포털", "수강신청": "수강신청 장바구니",
    "등록금": "등록 납부", "수업료": "등록금",
    "빌려": "대출", "빌리": "대출",
    "휴학": "휴학 복학", "자퇴": "제적 자퇴", "복학": "휴학 복학",
    "공결": "출석인정", "출석": "출석인정", "결석": "출석인정",
    "연락처": "전화번호", "전화번호": "연락처", "전화": "전화번호",
    "보건실": "보건진료소", "양호실": "보건진료소", "보건소": "보건진료소",
    "상담": "상담센터", "학식": "식단 학생식당", "헬스": "체력단련 체육관", "헬스장": "체력단련 체육관",
    # 2026-11-27 새로 모은 자료 (증명서·유실물·정보전산원 등)
    "와이파이": "무선인터넷 Seoultech_wiz", "wifi": "무선인터넷 Seoultech_wiz", "WiFi": "무선인터넷 Seoultech_wiz",
    "인터넷": "무선인터넷", "메일": "웹메일", "이메일": "웹메일",
    "오피스": "Office365 공용소프트웨어", "엑셀": "Office365 공용소프트웨어", "워드": "Office365 공용소프트웨어",
    "파워포인트": "Office365 공용소프트웨어", "ppt": "Office365 공용소프트웨어", "포토샵": "Adobe 공용소프트웨어",
    "프로그램": "소프트웨어", "소프트웨어": "공용소프트웨어",
    "증명서": "증명서 증명발급", "재학증명서": "증명서 증명발급", "성적증명서": "증명서 증명발급",
    "졸업증명서": "증명서 증명발급", "분실물": "유실물", "분실": "유실물",
    "졸업유예": "학사학위취득유예", "성희롱": "인권센터", "성폭력": "인권센터",
    "총학": "총학생회", "학생회": "총학생회", "가운": "학위복", "학사모": "학위복",
    # 학과 줄임말
    "컴공": "컴퓨터공학과", "전정공": "전기정보공학과", "전자공": "전자공학과",
    "기계공": "기계공학과", "산공": "산업공학과", "건공": "건설시스템공학과",
    "화공": "화공생명공학과", "신소재": "신소재공학과", "안전공": "안전공학과",
    "경영": "경영학과", "행정": "행정학과", "영문": "영어영문학과", "문창": "문예창작학과",
    "디자인": "디자인학과", "조형": "조형대학", "글로벌테크노": "글로벌테크노경영학과",
    "자전": "자유전공학부", "스마트ICT": "스마트ICT융합공학과",
}


# 낱말 하나로는 못 잡는 학생 말투 → 학교 자료의 표기
PHRASES = [
    (re.compile(r"(전공|학과).{0,8}(바꾸|바꿀|바꿔|옮기|옮길|옮겨|변경)|과를?\s*(바꾸|옮기)"), "전과"),
    (re.compile(r"아파서|병원|입원"), "출석인정"),
    (re.compile(r"군대|입대"), "입대휴학 휴학"),
    (re.compile(r"몇\s*시까지|몇\s*시에|운영\s*시간|여는\s*시간|문\s*(닫|열)"), "운영시간 이용시간"),
    (re.compile(r"그만\s*(두|다니)"), "자퇴"),
    (re.compile(r"잃어버|잃어 버|놓고\s*왔|두고\s*왔"), "유실물"),
    # "공지" 를 콕 집어 물으면 공지 목록(제목이 "최근 공지사항")이 앞서게
    (re.compile(r"공지|올라온|새\s*소식"), "공지사항"),
    (re.compile(r"버스|지하철|대중교통|오는\s*길|가는\s*길"), "오시는 대중교통"),
]


def _expand_synonyms(words: list[str], query: str = "") -> list[str]:
    out = list(words)
    for w in words:
        if w in SYNONYMS:
            out += SYNONYMS[w].split()
    for pat, extra in PHRASES:
        if pat.search(query):
            out += extra.split()
    return out


def _clean(w: str) -> str:
    """조사·말끝을 떼어낸 낱말. 2글자 이하는 그대로 둔다 (이름·약어가 잘리지 않게)."""
    for rx in (_PARTICLE_RE, _ENDING_RE, _PARTICLE_RE):
        if len(w) > 2:
            w = rx.sub("", w)
    return w


def _base_words(query: str) -> list[str]:
    words = []
    for w in _WORD_RE.findall(query):
        w = _clean(w)
        # 한 글자 낱말("할", "수")은 아무 데나 걸리므로 뺀다 — 동의어가 있는 것("밥")만 남긴다
        if w and w not in STOPWORDS and (len(w) > 1 or w in SYNONYMS):
            words.append(w)
    return words


def _query_words(query: str) -> list[str]:
    return _expand_synonyms(_base_words(query), query)


@dataclass
class Chunk:
    source: str   # 파일명
    heading: str  # 가장 가까운 상위 제목
    text: str     # 실제 내용 한 줄/한 문단
    date: str     # 정렬용 YYYYMMDD (없으면 "")

    def render(self) -> str:
        return f"[{self.heading}] {self.text}"


def _bigrams(s: str) -> set[str]:
    grams = set()
    for w in _WORD_RE.findall(s):
        if len(w) == 1:
            grams.add(w)
        grams.update(w[i:i + 2] for i in range(len(w) - 1))
    return grams


def _chunk_file(path: Path) -> list[Chunk]:
    """'- ' 로 시작하는 줄은 각각 하나의 조각, 그 외 문단은 섹션 단위로 묶는다."""
    chunks: list[Chunk] = []
    title = path.stem
    heading = title
    para: list[str] = []

    def flush():
        if para:
            chunks.append(Chunk(path.name, heading, " ".join(para), ""))
            para.clear()

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.rstrip()
        if not line:
            flush()
            continue
        if line.startswith("#"):
            flush()
            h = _URL_IN_HEADING_RE.sub("", line.lstrip("#").strip())
            if line.startswith("# "):
                title = h.split("(")[0].strip()  # "최근 공지사항 (자동 수집)" -> "최근 공지사항"
                heading = title
            else:
                heading = f"{title} / {h}"
            continue
        if line.startswith("- "):
            flush()
            text = line[2:].strip()
            if text.startswith(META_PREFIXES):
                continue
            m = _DATE_RE.search(text)
            chunks.append(Chunk(path.name, heading, text, "".join(m.groups()) if m else ""))
        else:
            para.append(line.strip())
    flush()
    return chunks


def load_chunks() -> list[Chunk]:
    out = []
    for path in sorted(DATA_DIR.glob("*.md")):
        if path.name not in ALWAYS_INCLUDE:
            out.extend(_chunk_file(path))
    return out


PREV_WEIGHT = 0.3   # 직전 질문은 후속 질문("그건 언제야?") 보조용이라 약하게만 반영
HEAD_WEIGHT = 0.6   # 자료 제목("휴학/복학", "출석인정", "동아리")에 맞으면 본문에 맞은 것보다 더 쳐준다
DATE_WEIGHT = 2.0   # "오늘"에서 풀어낸 날짜는 가장 결정적인 단서
SYNONYM_WEIGHT = 0.5  # 동의어는 보조 단서일 뿐 (원래 단어보다 약하게)


def _query_grams(query: str) -> dict[str, float]:
    """질문 → {바이그램: 가중치}. 날짜는 높게, 동의어는 낮게 본다."""
    words = _query_words(query)                       # 원래 단어 + 동의어
    base = set(_base_words(query))                     # 조사·말끝을 뗀 원래 단어는 동의어보다 무겁게
    dates = set(_WORD_RE.findall(_expand_dates(query))) - set(_WORD_RE.findall(query))

    weights: dict[str, float] = {}
    for word, weight in ([(w, 1.0 if w in base else SYNONYM_WEIGHT) for w in words]
                         + [(d, DATE_WEIGHT) for d in dates]):
        for gram in _bigrams(word):
            weights[gram] = max(weights.get(gram, 0.0), weight)
    return weights


def rank(query: str, prev_query: str = "") -> list[tuple[float, Chunk]]:
    """질문과 겹치는 조각을 점수·최신순으로. 너무 약한 매칭은 뺀다. (tools/retrieval_eval.py 가 이걸로 평가)"""
    chunks = load_chunks()
    grams = [_bigrams(c.heading + " " + c.text) for c in chunks]
    heads = [_bigrams(c.heading) for c in chunks]
    # 긴 조각(공지 본문, 교과목 개요)은 글자가 많아 아무 질문에나 조금씩 걸린다 → 길이만큼 덜어 낸다
    avg_len = (sum(len(c.text) for c in chunks) / len(chunks)) if chunks else 1.0
    # 흔한 바이그램("학기", "안내")은 낮게, 드문 것("장학", "셔틀")은 높게 — 간단한 IDF
    df = Counter(g for gs in grams for g in gs)
    n = len(chunks) or 1
    idf = lambda g: math.log(1 + n / df[g]) if g in df else 0.0
    q = _query_grams(query)
    q_prev = {g: w for g, w in _query_grams(prev_query).items() if g not in q} if prev_query else {}
    # 각 질문의 점수를 0~1 로 정규화해야 긴 직전 질문이 짧은 현재 질문을 덮지 않는다
    q_total = sum(idf(g) * w for g, w in q.items()) or 1.0
    prev_total = sum(idf(g) * w for g, w in q_prev.items()) or 1.0
    scored = []
    for c, gs, hs in zip(chunks, grams, heads):
        score = sum(idf(g) * q[g] for g in q.keys() & gs) / q_total
        if not score:
            continue
        score /= max(0.75, 0.4 + 0.6 * len(c.text) / avg_len) ** 0.5
        score += HEAD_WEIGHT * sum(idf(g) * q[g] for g in q.keys() & hs) / q_total
        score += PREV_WEIGHT * sum(idf(g) * q_prev[g] for g in q_prev.keys() & gs) / prev_total
        if score > 0:
            scored.append((score, c.date, c))
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    if scored:  # 최고 점수 대비 너무 약한 매칭은 잡음이므로 버린다
        floor = scored[0][0] * 0.35
        scored = [t for t in scored if t[0] >= floor]
    return [(s, c) for s, _, c in scored]


def select_context(query: str, prev_query: str = "", budget: int = CONTEXT_BUDGET_CHARS) -> str:
    """항상 포함 자료 + 질문과 겹치는 조각을 점수·최신순으로 예산만큼 담아 문자열로."""
    parts = []
    for name in ALWAYS_INCLUDE:
        p = DATA_DIR / name
        if p.exists():
            parts.append(p.read_text(encoding="utf-8").strip())

    used = sum(len(p) for p in parts)
    picked = []
    for _, c in rank(query, prev_query):
        line = c.render()
        if used + len(line) > budget:
            continue
        picked.append(line)
        used += len(line) + 1
    if picked:
        parts.append("## 질문과 관련된 자료 (관련도·최신순)\n" + "\n".join(picked))
    return "\n\n".join(parts)
