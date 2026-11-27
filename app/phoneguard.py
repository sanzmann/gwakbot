"""답변에 섞인 '지어낸 전화번호' 를 화면에 나가기 전에 걸러낸다.

AI 는 자료에 없는 부서의 번호를 그럴듯하게 붙이곤 했다 — 와이파이 문의처와 학사지원과를 둘 다
학생상담센터 번호(02-970-9340)로 안내하는 식이다. persona.md 에 상담센터 번호가 적혀 있어서
그걸 아무 데나 가져다 쓴 것으로 보인다. 시스템 프롬프트로 막아도 완전하지 않아서 코드로 한 번 더 거른다.

- 이번 질문에 건넨 자료(knowledge)에 있는 번호만 통과시킨다
- persona 에만 있는 번호(상담센터)는 바로 앞에 '상담' 이라는 말이 있을 때만 통과시킨다
- 걸린 번호는 지우고 "교내 전화번호 페이지에서 확인" 으로 바꾼다

답변은 글자 단위로 흘러오므로(스트리밍) 번호가 조각 사이에 걸칠 수 있다.
그래서 끝부분의 '번호일지도 모르는 글자' 만 잠깐 붙잡아 두고 나머지는 바로 내보낸다.
"""
from __future__ import annotations

import logging
import re

log = logging.getLogger("kwakbot.phoneguard")

_SEP = r"[\-‐‑‒–—.)\s]{1,2}"
# 02-970-9340, 02)970-6054, 02‑970‑9340, (02) 970 9340, 970-9340, 02-944-6991
PHONE_RE = re.compile(r"(?<!\d)(?:\(?0\d{1,2}" + _SEP + r")?\d{3,4}[\-‐‑‒–—.\s]\d{4}(?!\d)")
# 끝에 걸려 있을지 모르는 번호의 앞부분 (숫자·괄호·하이픈·공백만으로 된 꼬리)
_TAIL_RE = re.compile(r"[0-9()\-‐‑‒–—.\s]{1,20}$")
_NEAR = 24          # persona 번호를 허용할 때 앞에서 찾아볼 글자 수
_CARE_WORD = re.compile(r"상담")
REPLACEMENT = "교내 전화번호 페이지에서 확인"


_YEARS_RE = re.compile(r"^(19|20)\d\d\D+(19|20)\d\d$")   # "2026-2027" 같은 연도 범위는 번호가 아니다


def _is_phone(text: str) -> bool:
    return not _YEARS_RE.match(text.strip("() "))


def _key(number: str) -> str:
    """번호를 국번+번호 숫자만으로 (지역번호 유무·구분자 차이를 무시)."""
    digits = re.sub(r"\D", "", number)
    return digits[-7:] if len(digits) >= 7 else digits


def numbers_in(text: str) -> set[str]:
    return {_key(m.group()) for m in PHONE_RE.finditer(text) if _is_phone(m.group())}


class PhoneGuard:
    def __init__(self, allowed: set[str], persona_only: set[str] = frozenset()):
        self.allowed = set(allowed)
        self.persona_only = set(persona_only) - self.allowed
        self.pending = ""        # 아직 내보내지 않은 꼬리
        self.recent = ""         # 방금 내보낸 글 (persona 번호 앞의 '상담' 확인용)
        self.blocked: list[str] = []

    def _clean(self, text: str) -> str:
        out, last = [], 0
        for m in PHONE_RE.finditer(text):
            if not _is_phone(m.group()):
                continue
            k = _key(m.group())
            before = (self.recent + "".join(out) + text[last:m.start()])[-_NEAR:]
            ok = k in self.allowed or (k in self.persona_only and _CARE_WORD.search(before))
            out.append(text[last:m.start()])
            if ok:
                out.append(m.group())
            else:
                self.blocked.append(m.group())
                out.append(("(" if m.group().startswith("(") else "") + REPLACEMENT)   # 여는 괄호는 살린다
            last = m.end()
        out.append(text[last:])
        cleaned = "".join(out)
        self.recent = (self.recent + cleaned)[-_NEAR:]
        return cleaned

    def feed(self, chunk: str) -> str:
        """새 조각을 받아 내보내도 되는 부분만 돌려준다."""
        buf = self.pending + chunk
        m = _TAIL_RE.search(buf)
        if m and any(c.isdigit() for c in m.group()):
            cut = m.start()
            # 꼬리 바로 앞 글자까지 이어 붙어 있는 숫자는 함께 붙잡는다 (번호의 앞부분일 수 있음)
            self.pending, buf = buf[cut:], buf[:cut]
        else:
            self.pending = ""
        return self._clean(buf) if buf else ""

    def flush(self) -> str:
        rest, self.pending = self.pending, ""
        out = self._clean(rest) if rest else ""
        if self.blocked:
            log.warning("자료에 없는 전화번호를 걸렀습니다: %s", ", ".join(self.blocked))
        return out
