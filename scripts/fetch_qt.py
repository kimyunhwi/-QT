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


def fetch_duranno_qt(date_str: str) -> dict:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }
    resp = requests.get(DURANNO_QT_URL, params={"qtDate": date_str}, headers=headers, timeout=20)
    resp.raise_for_status()
    if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
        resp.encoding = resp.apparent_encoding or "utf-8"

    soup = BeautifulSoup(resp.text, "html.parser")
    text_lines = [line.strip() for line in soup.get_text("\n").splitlines() if line.strip()]

    title = ""
    ref = ""
    hymn = ""

    # Parse title & reference from header area
    for i, line in enumerate(text_lines):
        m = re.match(r"^([가-힣]+\s*\d+\s*:\s*\d+(?:~\d+(?::\d+)?)?)(.*)$", line)
        if m and not ref:
            ref = re.sub(r"\s+", " ", m.group(1)).replace(" :", ":").strip()
            rest = m.group(2).strip()
            if rest:
                title = rest
            elif i + 1 < len(text_lines):
                title = text_lines[i + 1]
        if line.startswith("(새 ") or line.startswith("(통 "):
            hymn = line.strip("()")
            break

    # Extract verses (numbered lines)
    pericopes = []
    current_heading = title or ref or "오늘의 말씀"
    current_verses = []

    in_passage = False
    for line in text_lines:
        if "역본 선택" in line:
            in_passage = True
            continue
        if not in_passage:
            continue
        if "아멘하셨습니다" in line or "QT 페이지 콘텐츠 변경 안내" in line:
            break

        # Subheading pattern like "하나님이 정하신 분량 안에서 10:12~16"
        sub_m = re.match(r"^(.+?)\s+(\d+:\d+~\d+(?::\d+)?)$", line)
        if sub_m and not re.match(r"^\d+", line):
            if current_verses:
                pericopes.append({"heading": current_heading, "verses": current_verses})
                current_verses = []
            current_heading = f"{sub_m.group(1)} ({sub_m.group(2)})"
            continue

        # Verse line pattern: "12 우리는 ..." or "12, 우리는 ..."
        v_m = re.match(r"^(\d+)[,\.\s]+(.+)$", line)
        if v_m:
            v_num = int(v_m.group(1))
            v_text = v_m.group(2).strip()
            current_verses.append({"num": v_num, "text": v_text})

    if current_verses:
        pericopes.append({"heading": current_heading, "verses": current_verses})

    if not pericopes:
        raise RuntimeError(f"성경 본문을 파싱하지 못했습니다 (date={date_str}). 페이지 구조가 변경되었을 수 있습니다.")

    return {
        "date": date_str,
        "ref": ref or date_str,
        "title": title or ref or "오늘의 말씀",
        "hymn": hymn,
        "pericopes": pericopes,
    }


def generate_meditation_guide(qt_entry: dict) -> dict:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return {
            "background": "GEMINI_API_KEY가 설정되지 않아 자동 묵상 가이드를 생성하지 않았습니다. GitHub Secrets에 키를 등록하면 매일 AI 묵상 가이드가 함께 생성됩니다.",
            "terms": [],
            "crossRefs": [],
            "meditation": "오늘 본문을 천천히 다시 읽으며 내 마음에 머무는 구절을 붙잡고 묵상해 보세요.",
            "questions": [
                "오늘 본문에서 하나님은 어떤 분으로 나타나시나요?",
                "오늘 하루 내가 순종하고 적용할 한 가지는 무엇인가요?"
            ],
            "prayer": "주님, 오늘 주신 말씀을 따라 살아가는 하루가 되게 하소서. 아멘."
        }

    from google import genai
    from google.genai import types

    verses_text = "\n".join(
        f"[{p['heading']}]\n" + "\n".join(f"{v['num']} {v['text']}" for v in p["verses"])
        for p in qt_entry["pericopes"]
    )

    prompt = f"""다음은 오늘({qt_entry['date']}) 생명의삶 큐티 본문(개역개정)입니다.
본문 범위: {qt_entry['ref']}
제목: {qt_entry['title']}

{verses_text}

위 본문을 바탕으로 개인 큐티 묵상 가이드를 JSON으로 작성해 주세요.
필드 규칙:
- background (string): 이 본문의 역사적·문화적 배경과 앞뒤 장과의 문맥 연결 (3~4문장)
- terms (array of {{term, desc}}): 놓치기 쉬운 주요 어구·원어/신학적 의미 해설 2~3개
- crossRefs (array of {{ref, text}}): 함께 보면 좋은 관련 성구 1~2개 (개역개정 구절 요약)
- meditation (string): 본문의 핵심 메시지를 담은 따뜻하고 깊이 있는 개인 묵상 (4~5문장)
- questions (array of string): 삶에 구체적으로 적용해 볼 수 있는 질문 2개
- prayer (string): 본문을 붙들고 드리는 짧은 마무리 기도 (3~4문장)
"""

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )
    return json.loads(response.text)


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

    # Keep sorted by date (most recent 120 entries)
    sorted_keys = sorted(db.keys())[-120:]
    trimmed_db = {k: db[k] for k in sorted_keys}

    QT_DATA_PATH.write_text(json.dumps(trimmed_db, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[INFO] Saved to {QT_DATA_PATH} (total entries: {len(trimmed_db)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
