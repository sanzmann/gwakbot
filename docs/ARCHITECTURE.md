# 전체 구조와 동작 흐름

[← README 로 돌아가기](../README.md)

곽봇이 어떤 부품으로 이루어져 있고, 질문 하나가 들어와서 답이 나가기까지 무슨 일이 일어나는지 설명합니다.

## 한눈에 보기

```
                    ┌──────────── GitHub Actions (하루 2번, 08:00·19:00 KST) ────────────┐
학교 홈페이지 ──수집──▶ data/auto_*.md (공지·학사일정·식단)  ──커밋──▶ GitHub ──자동 배포──▶ Render
정보전산원    ──수집──▶ data/NN_*.md  (안내 페이지 58개, 수동 실행)                           │
                                                                                         ▼
 브라우저 ──── 질문 ────▶ FastAPI 서버 (app/main.py)
   ▲                          │ ① 정해 둔 답이 있는 물음인가? (app/canned.py) ── 그렇다면 바로 답
   │                          │ ② 사용량 제한 확인 (app/limits.py)
   │                          │ ③ 관련 자료 찾기 (app/retrieval.py)  ◀── data/*.md
   │                          │ ④ 시스템 프롬프트 만들기 (app/bot.py + persona.md)
   │                          │ ⑤ LLM 호출 (app/providers.py → Groq)
   │                          │ ⑥ 답 속 전화번호 검사 (app/phoneguard.py)
   └──── 답을 글자 단위로 ◀─────┘     (Server-Sent Events 스트리밍)

 별점·한줄평·좋아요·제보 ──▶ FastAPI ──▶ Supabase (Postgres)   ※ 없으면 서버의 임시 파일
```

- **AI 를 학습(파인튜닝)시키지 않습니다.** 질문이 올 때마다 관련 자료를 찾아 함께 건네는 방식(RAG, 검색 증강 생성)입니다.
  그래서 `data/` 에 파일을 넣기만 하면 다음 질문부터 바로 반영됩니다.
- **웹 서버는 학교 홈페이지를 긁지 않습니다.** 수집은 GitHub Actions 가 맡고, 서버는 저장소에 담겨 온 자료를 읽기만 합니다.
  무료 서버가 깰 때마다 긁으면 학교 서버에 하루 1,000번 넘게 요청하게 되기 때문입니다 ([DATA.md](DATA.md)).
- **화면은 HTML 파일 하나와 3D 스크립트 두 개**입니다. 빌드 과정 없이 서버가 그대로 내려줍니다 ([FRONTEND.md](FRONTEND.md)).

## 질문 하나가 처리되는 순서

`POST /api/chat` 으로 대화 기록(최근 4턴)이 들어오면:

1. **정해 둔 답** — "누가 만들었어?" 처럼 글자 그대로 답해야 하는 물음은 AI 를 거치지 않고 바로 답합니다.
   사용량에도 세지 않습니다 (`app/canned.py`, [SEARCH.md](SEARCH.md#정해-둔-답-canned)).
2. **사용량 제한** — IP 당 하루 40개·1분 8개, 전체 하루 1,500개. 넘으면 429 와 안내 문구 (`app/limits.py`).
3. **자료 찾기** — 질문과 겹치는 자료 조각을 점수 순으로 골라 약 4,000자 안에 담습니다.
   직전 질문도 약하게 반영해서 "그건 언제야?" 같은 이어 묻기를 이해합니다 (`app/retrieval.py`, [SEARCH.md](SEARCH.md)).
4. **시스템 프롬프트** — 곽봇의 성격(`persona.md`) + 답변 규칙(자료에 없으면 지어내지 말 것, 링크·숫자·전화번호는 자료에 있는 것만,
   로그인 화면의 메뉴 경로를 지어내지 말 것 등) + 찾은 자료 + 오늘 날짜 (`app/bot.py`).
5. **LLM 호출** — 기본은 Groq 무료 API. `openai/gpt-oss-120b` → `qwen/qwen3.8-27b` → `openai/gpt-oss-20b` 순서로 시도하고,
   한도에 걸리면 다음 모델로 넘어갑니다. 환경 변수로 Claude 로 바꿀 수도 있습니다 (`app/providers.py`).
6. **전화번호 검사** — 답이 화면에 나가기 직전에, 이번에 건넨 자료에 없는 전화번호를 지웁니다 (`app/phoneguard.py`).
7. **스트리밍** — 답을 조각 단위로 `data: {"text": ...}` 형태(SSE)로 흘려보내고, 화면이 받는 대로 마크다운으로 그립니다.
   위치를 묻는 답이면 화면이 건물 이름을 찾아 핀 찍힌 지도를 붙입니다.

## 폴더와 파일

```
app/                     서버 (Python, FastAPI)
  main.py                라우트 전부: 화면, 채팅, 홈 요약, 식당 메뉴·리뷰, 제보, 관리자 API
  bot.py                 시스템 프롬프트 구성, 답변 스트리밍 + 전화번호 검사 연결
  retrieval.py           질문 관련 자료 검색 (바이그램 + IDF, 말끝 떼기·동의어·제목 가산점·길이 감점)
  providers.py           LLM 백엔드 (Groq / Claude), 모델 폴백
  canned.py              글자 그대로 답해야 하는 물음 (탄생 이야기)
  phoneguard.py          답변 속 전화번호 검사
  limits.py              사용량 제한
  home.py                수집 자료에서 홈 화면 요약(오늘 식단·공지·일정·바로가기) 만들기
  reviews.py             식당 별점·한줄평·좋아요 (DB 가 없으면 파일)
  reviewdb.py            Postgres 연결과 표 (리뷰·좋아요)
  reports.py             제보 저장, 운영자가 다듬은 문장을 자료에 추가 (DB 가 없으면 파일)
  admin.py               채팅창 `su -` 관리자 로그인 (서명 쿠키, 무차별 대입 방지)
  clock.py               한국 시간 기준 날짜 (서버는 UTC)
  net.py                 학교 서버 인증서 문제 대응
  scraper.py             공지·학사일정 수집 (GitHub Actions 가 실행)
  menu.py                식단 수집 (생활관·학생회관·테크노파크)
  pages.py               안내 페이지 수집 (학교 홈페이지·정보전산원)
  curriculum.py          교육과정 PDF → 학과별 교과목
  scholarship.py         장학금 첨부파일(한글·PDF) → 장학금별 상세
  hwp.py                 한글(.hwp/.hwpx)·PDF 본문 추출기
  campus_map.py          캠퍼스 지도의 건물·호실 → 자료 + 핀 좌표
data/                    지식 베이스 (마크다운). auto_*.md 는 자동 수집, 나머지는 수집 스크립트나 손으로 만든 것
static/
  index.html             화면 전부 (채팅, 홈, 창, 리뷰, 관리자 팝업, 튜토리얼)
  home3d.js              3D 홈 무대 (곽봇과 메뉴를 도형으로 조립)
  map3d.js               3D 캠퍼스 지도
  campus_buildings.json  건물 핀 좌표 (campus_map.py 가 만듦)
  img/                   학교 로고, 마스코트 그림
tools/retrieval_eval.py  검색 정확도 평가
docs/                    이 문서들과 README 스크린샷
persona.md               곽봇의 성격·말투·탄생 이야기
certs/                   학교 서버 연결에 필요한 중간 인증서
.github/workflows/collect.yml   하루 2번 자동 수집
render.yaml, runtime.txt        Render 배포 설정
DEVLOG.md                개발 일지 (언제, 무엇을, 왜)
```

## API 목록

| 경로 | 하는 일 |
|---|---|
| `GET /` | 화면 (`static/index.html`) |
| `GET /health` | 서버 상태: LLM 모델, 마지막 수집 시각, 오늘 사용량, 리뷰·제보 저장 위치 |
| `POST /api/chat` | 질문 → 답 스트리밍 (SSE) |
| `GET /api/home` | 홈 요약: 오늘 날짜, 식단, 최근 공지, 다가오는 학사일정, 바로가기 |
| `GET /api/menu` | 학생회관 메뉴 89가지 + 별점 평균 + 내 별점 |
| `GET /api/menu/{메뉴}/reviews` | 한줄평 목록 (👍/👎 수, 내 글인지, 내가 누른 것) |
| `POST /api/menu/review` | 별점·한줄평 남기기 |
| `POST /api/menu/review/{한줄평}/vote` | 👍(1) · 👎(-1) · 취소(0) |
| `POST /api/report` | 제보 |
| `POST /api/admin/login` · `logout`, `GET /api/admin/me` | 관리자 로그인 |
| `GET/POST /api/admin/reports…`, `/api/admin/knowledge`, `/api/admin/reviews…` | 관리자 팝업용 (관리자 쿠키 필요) |
| `GET /admin/reports`, `/admin/reviews` | 예전 관리 페이지 (토큰 주소용) |

## 설계에서 고민한 것

- **임베딩(벡터 검색) 대신 글자 조각 검색**: Groq 무료 한도가 분당 입력 토큰 약 7,000 이라 자료를 통째로 넣을 수 없고,
  임베딩 모델을 따로 돌릴 서버 자원도 없습니다. 학교 자료는 고유명사·날짜가 많아 한글 두 글자 조각(바이그램) 겹침으로도
  잘 맞았고, 대신 평가 도구를 만들어 실제로 맞는지 재 가며 고쳤습니다 ([SEARCH.md](SEARCH.md)).
- **자료는 깃에, 학생이 쓰는 것은 DB 에**: 무료 서버의 디스크는 임시라 다시 켜질 때마다 저장소 상태로 돌아갑니다.
  수집 자료는 저장소에 커밋해서 서버가 깨자마자 쓸 수 있게 하고, 리뷰·제보처럼 사라지면 안 되는 것은 Supabase 에 둡니다.
- **로그인 없는 서비스**: 별점·좋아요는 브라우저가 만든 임의의 번호로 구분합니다. IP 로 구분하면 학교 와이파이처럼
  여럿이 한 IP 를 쓰는 곳에서 한 명만 쓰고 막히기 때문입니다 ([REVIEWS.md](REVIEWS.md)).
- **3D 는 덤**: three.js 를 못 불러오거나 WebGL 이 없는 기기에서는 자동으로 평범한 타일 화면·평면 지도로 보여줍니다.
