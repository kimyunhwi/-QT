import datetime
import json
import os
import re
import sys
from pathlib import Path

import requests
from bs4 import BeautifulSoup

KST = datetime.timezone(datetime.timedelta(hours=9))
DURANNO_QT_URL = "https://www.duranno.com/qt/view/bible.asp"
DATA_DIR = Path("data")
QT_DATA_PATH = DATA_DIR / "qt_data.json"


def get_today_kst() -> str:
    target = os.environ.get("QT_DATE", "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", target):
        return target
    return datetime.datetime.now(KST).strftime("%Y-%m-%d")


def decode_html(raw_bytes: bytes) -> str:
    for enc in ("utf-8", "cp949", "euc-kr"):
        try:
            text = raw_bytes.decode(enc)
            if "생명의삶" in text or "오늘의" in text:
                return text
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def fetch_duranno_qt(date_str: str) -> dict:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }
    params = {"qtDate": date_str} if os.environ.get("QT_DATE", "").strip() else None
    resp = requests.get(DURANNO_QT_URL, params=params, headers=headers, timeout=20)
    resp.raise_for_status()

    html = decode_html(resp.content)
    soup = BeautifulSoup(html, "html.parser")
    text_lines = [line.strip() for line in soup.get_text("\n").splitlines() if line.strip()]

    title = ""
    ref = ""
    hymn = ""

    for i, line in enumerate(text_lines):
        m = re.match(r"^([가-힣]+\s*\d+\s*:\s*\d+(?:~\d+(?::\d+)?)?)(.*)$", line)
        if m and not ref:
            ref = re.sub(r"\s+", " ", m.group(1)).replace(" :", ":").strip()
            rest = m.group(2).strip()
            if rest:
                title = rest
            elif i + 1 < len(text_lines):
                title = text_lines[i + 1]
        if (line.startswith("(새 ") or line.startswith("(통 ")) and not hymn:
            hymn = line.strip("()")

    pericopes = []
    current_heading = title or ref or "오늘의 말씀"
    current_verses = []

    in_passage = False
    i = 0
    while i < len(text_lines):
        line = text_lines[i]

        if "우리말성경" in line or "역본 선택" in line:
            in_passage = True
            i += 1
            continue

        if not in_passage:
            i += 1
            continue

        if (
            "아멘하셨습니다" in line
            or "QT 페이지 콘텐츠 변경 안내" in line
            or "개역개정 성경본문의 저작권" in line
            or "QT 다이어리 쓰기" in line
        ):
            break

        # 소제목 (예: "그리스도의 순결한 신부 11:1~4")
        sub_m = re.match(r"^(.+?)\s+(\d+:\d+~\d+(?::\d+)?)$", line)
        if sub_m and not re.match(r"^\d+", line):
            if current_verses:
                pericopes.append({"heading": current_heading, "verses": current_verses})
                current_verses = []
            current_heading = f"{sub_m.group(1)} ({sub_m.group(2)})"
            i += 1
            continue

        # 한 줄에 절 번호와 본문이 함께 있는 경우
        v_same = re.match(r"^(\d{1,3})[,\.\s]+(.+)$", line)
        if v_same and "명이" not in v_same.group(2):
            current_verses.append({"num": int(v_same.group(1)), "text": v_same.group(2).strip()})
            i += 1
            continue

        # 절 번호와 본문이 다음 줄로 나뉘어 있는 경우
        v_only = re.match(r"^(\d{1,3})[,\.]?$", line)
        if v_only and i + 1 < len(text_lines):
            next_line = text_lines[i + 1]
            if not re.match(r"^\d{1,3}[,\.]?$", next_line) and "아멘" not in next_line:
                current_verses.append({"num": int(v_only.group(1)), "text": next_line})
                i += 2
                continue

        i += 1

    if current_verses:
        pericopes.append({"heading": current_heading, "verses": current_verses})

    if not pericopes:
        raise RuntimeError(f"성경 본문을 파싱하지 못했습니다 (date={date_str}).")

    return {
        "date": date_str,
        "ref": ref or date_str,
        "title": title or ref or "오늘의 말씀",
        "hymn": hymn,
        "pericopes": pericopes,
    }


def generate_meditation_guide(qt_entry: dict) -> dict:
    fallback = {
        "background": "오늘 본문의 문맥과 배경을 살피며 하나님의 뜻을 묵상해 보세요.",
        "terms": [],
        "crossRefs": [],
        "meditation": "오늘 본문을 천천히 다시 읽으며 내 마음에 머무는 구절을 붙잡고 묵상해 보세요.",
        "questions": [
            "오늘 본문에서 하나님은 어떤 분으로 나타나시나요?",
            "오늘 하루 내가 순종하고 적용할 한 가지는 무엇인가요?"
        ],
        "prayer": "주님, 오늘 주신 말씀을 따라 살아가는 하루가 되게 하소서. 아멘."
    }

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return fallback

    try:
        from google import genai
        from google.genai import types

        verses_text = "\n".join(
            f"[{p['heading']}]\n" + "\n".join(f"{v['num']} {v['text']}" for v in p["verses"])
            for p in qt_entry["pericopes"]
        )

        prompt = f"""당신은 두란노 '생명의삶' 큐티 책 집필진처럼 깊이 있고 따뜻한 묵상 가이드를 쓰는 성경 교사입니다.
오늘({qt_entry['date']}) 큐티 본문(개역개정)을 바탕으로 개인 묵상 가이드를 JSON으로 작성해 주세요.

본문 범위: {qt_entry['ref']}
제목: {qt_entry['title']}

{verses_text}

작성 규칙 (충분히 풍성하고 구체적으로, 따뜻한 경어체 사용):
- background (string): 이 본문이 기록된 역사적·문화적 배경, 당시 독자들의 상황, 그리고 앞뒤 장과의 문맥 흐름을 5~6문장으로 깊이 있게 설명해 주세요.
- terms (array of {{term, desc}}): 본문에서 놓치기 쉬운 주요 어구 3개를 뽑아, 원어(헬라어/히브리어)의 뉘앙스나 신학적 의미를 2~3문장씩 친절하게 풀어주세요. (예: "원어 '도키모스'는...")
- crossRefs (array of {{ref, text}}): 본문의 핵심 주제를 더 선명하게 비춰주는 관련 성구 2개를 골라 구절 주소와 개역개정 핵심 구절을 적어주세요.
- meditation (string): 오늘 본문이 오늘을 사는 성도에게 던지는 핵심 메시지를 따뜻하고 울림 있는 경건서적 톤으로 5~6문장 작성해 주세요.
- questions (array of string): 막연한 질문이 아니라, 오늘 하루 나의 말·태도·관계·일상 속에서 구체적으로 돌아보고 적용할 수 있는 날카롭지만 따뜻한 질문 2개를 작성해 주세요.
- prayer (string): 본문의 핵심 고백을 담아 진심을 다해 드리는 마무리 기도문을 4~5문장으로 작성하고 '예수님의 이름으로 기도합니다. 아멘.'으로 마쳐주세요.
"""

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            ),
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"[WARN] Gemini guide generation failed: {e}")
        return fallback


def main() -> int:
    date_str = get_today_kst()
    print(f"[INFO] Fetching Duranno QT for {date_str}...")
    qt_entry = fetch_duranno_qt(date_str)
    print(f"[INFO] Parsed: {qt_entry['ref']} - {qt_entry['title']}")

    guide = generate_meditation_guide(qt_entry)
    qt_entry["guide"] = guide

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = {}
    if QT_DATA_PATH.exists():
        try:
            db = json.loads(QT_DATA_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            db = {}

    db[date_str] = qt_entry
    sorted_keys = sorted(db.keys())[-120:]
    trimmed_db = {k: db[k] for k in sorted_keys}

    QT_DATA_PATH.write_text(json.dumps(trimmed_db, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[INFO] Saved to {QT_DATA_PATH} (total entries: {len(trimmed_db)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
