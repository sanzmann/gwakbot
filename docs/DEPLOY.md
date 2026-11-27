# 실행 · 배포 · 운영

[← README 로 돌아가기](../README.md)

## 내 컴퓨터에서 실행하기

**Windows 에서 가장 쉬운 방법**: `곽봇 실행.bat` 더블클릭 → 서버가 켜지고 브라우저가 자동으로 열립니다. 창을 닫으면 종료.

처음 한 번은 설치가 필요합니다 (Python 3.13).

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # GROQ_API_KEY 채우기 (console.groq.com 에서 무료 발급, 카드 불필요)
uvicorn app.main:app --reload
```

브라우저에서 http://127.0.0.1:8000 에 접속합니다. 내 컴퓨터에서는 `ADMIN_TOKEN`·`ADMIN_PASSWORD` 를 비워 두면
관리 페이지가 localhost 에서만 열립니다.

## 환경 변수 (`.env`, 공개 서버는 Render 의 Environment)

| 이름 | 뜻 | 기본 |
|---|---|---|
| `GROQ_API_KEY` | Groq API 키 (필수) | — |
| `LLM_PROVIDER` | `groq` 또는 `claude` | `groq` |
| `GROQ_MODELS` | 앞에서부터 시도할 모델 목록 | `openai/gpt-oss-120b,qwen/qwen3.8-27b,openai/gpt-oss-20b` |
| `ANTHROPIC_API_KEY`, `CLAUDE_MODEL` | Claude 로 바꿀 때만 | — |
| `DATABASE_URL` | Supabase Postgres 연결 문자열. 없으면 리뷰·제보를 임시 파일에 저장 | — |
| `ADMIN_PASSWORD` | 채팅창 `su -` 관리자 비밀번호 | 없으면 `ADMIN_TOKEN` |
| `ADMIN_TOKEN` | 예전 관리 페이지 토큰 (Render 가 자동 생성) | — |
| `CHAT_LIMIT_PER_IP` · `CHAT_LIMIT_PER_MIN` · `CHAT_LIMIT_TOTAL` | 사용량 제한 | 40 · 8 · 1500 |
| `SCRAPE_ON_START` | 서버가 켜질 때 직접 수집할지 (수집기를 고쳐 확인할 때만 `1`) | 끔 |

비밀값(`GROQ_API_KEY`, `DATABASE_URL`, `ADMIN_*`)은 깃에 올리지 않습니다. `.env` 는 `.gitignore` 에 들어 있습니다.

## 인터넷에 공개하기 — Render

> GitHub Pages 로는 안 됩니다. Pages 는 정적 파일만 올릴 수 있는데, 곽봇은 `/api/chat` 을 처리할 파이썬 서버와
> (공개하면 안 되는) Groq 키가 필요합니다.

GitHub 저장소를 [Render](https://render.com) 에 연결하면 `main` 에 푸시할 때마다 자동으로 다시 배포되는 공개 주소가 생깁니다.

1. Render 가입 → **New ＞ Blueprint** → 곽봇 저장소 선택 → `render.yaml` 을 읽어 설정이 채워집니다
   (직접 만들 때는 Build `pip install -r requirements.txt`, Start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`)
2. Environment 에 `GROQ_API_KEY` 를 넣고 저장
3. 몇 분 뒤 주소(`https://이름.onrender.com`)가 나오면 접속

**무료 플랜은 15분 동안 접속이 없으면 잠듭니다.** 다음 접속자가 30초~1분 기다립니다.

## Supabase 데이터베이스
무료 서버의 디스크는 임시라서, 리뷰·좋아요·제보·'자료에 추가' 한 문장을 남기려면 DB 가 필요합니다.

1. [supabase.com](https://supabase.com) 가입 → New project (카드 불필요, 무료 500MB, 지역은 Seoul)
2. 프로젝트 위쪽 **Connect** → **Direct** 탭 → Type `URI`, **Transaction pooler**(Shared pooler, 6543 포트)의 주소 복사
3. `[YOUR-PASSWORD]` 를 프로젝트 비밀번호로 바꿔서 Render Environment 에 `DATABASE_URL` 로 **새로 추가**
   (비밀번호에 `@ # / ? :` 같은 특수문자가 있으면 주소가 깨지니 영문·숫자 비밀번호를 쓰세요)
4. 배포가 끝나면 `/health` 의 `reviews` · `reports` 가 `database` 인지 확인합니다. 표는 서버가 알아서 만듭니다

## 운영하며 넣은 장치

- **사용량 제한** (`app/limits.py`): IP 당 하루 40개·1분 8개, 전체 하루 1,500개. Groq 무료 한도를 한 명이 다 태우지 못하게 합니다.
  배포 환경에서는 프록시를 거치므로 IP 는 `X-Forwarded-For` 의 첫 주소로 봅니다.
- **한국 시간** (`app/clock.py`): Render 서버는 UTC 로 돕니다. 그대로 두면 한국 시간 00~09시에 서버는 아직 어제라고 생각해서,
  하필 아침 식단을 확인하는 시간에 어제 식단이 나오고 D-day 가 하루씩 밀렸습니다. 학생에게 보이는 날짜는 전부 이 파일을 거칩니다.
- **학교 서버 인증서** (`app/net.py`): [DATA.md](DATA.md#학교-서버-인증서-문제--appnetpy)
- **상태 확인** `GET /health`: LLM 모델, 마지막 수집 시각, 오늘 사용량, 리뷰·제보 저장 위치
- **자료 갱신**: 공지·학사일정·식단은 GitHub Actions 가 하루 2번 자동으로([DATA.md](DATA.md#자동-수집-github-actions)),
  안내 페이지·교육과정·장학·캠퍼스 지도는 수동으로(`python -m app.pages` 등) 돌려서 커밋합니다.
  공개 서버의 `data/` 에 직접 추가한 내용도 재시작 때 사라지므로, 자료 수정은 내 컴퓨터에서 고쳐 푸시하는 쪽이 안전합니다.

## 성격과 AI 바꾸기
- `persona.md` 를 고치면 이름·말투·설정이 바뀝니다 (서버 재시작 필요). 탄생 이야기 문장을 바꾸려면 `app/canned.py` 도 함께 고칩니다
  ([SEARCH.md](SEARCH.md#정해-둔-답-canned)).
- `.env` 의 `LLM_PROVIDER` 를 `claude` 로 바꾸면 Claude 를 씁니다 (`ANTHROPIC_API_KEY` 필요, 유료).

## 검색 평가 돌리기
```
python -m tools.retrieval_eval        # 틀린 것만 자세히: -v
```
자료나 검색 코드를 바꿀 때마다 돌려서 '맞는 자료를 찾아오는지' 확인합니다 ([SEARCH.md](SEARCH.md#2-검색-정확도-평가--toolsretrieval_evalpy)).
