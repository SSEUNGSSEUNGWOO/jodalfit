# frontend/scripts/check_notice.py
"""공고 상세(07) 검증 — 시안 notice-final 을 운영 데이터로.

사용: cd backend && uv run --no-sync python ../frontend/scripts/check_notice.py [요약있는공고] [요약없는공고]
"""
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = os.environ.get("RESULTS_BASE", "http://localhost:3000")
OUT = Path(__file__).resolve().parent
WITH = sys.argv[1] if len(sys.argv) > 1 else "R26BK01759885"
WITHOUT = sys.argv[2] if len(sys.argv) > 2 else "R26BK01778343"
RESULT = "R26BK01819410"   # 개찰 결과가 수집된 공고 — 참가 31곳, 순위 행 10개(2026-11-19 개찰)
OPTOUT = "R26BK01455441"   # 비공개 요청 업체가 1순위인 공고
BANNED = ["낼 수 있", "왜 남았", "맞아요", "검토 인장", "하는 일", "넣으면", "안 맞아요",
          "이메일 구독", "매직링크", "회사 연결", "해드려요", "예요", "에요", "하세요", "주십시오",
          "제안요청서·공고문이 붙은"]
RULES = """() => { const cs = e => getComputedStyle(e); const all = [...document.querySelectorAll('body *')];
  return { bg: cs(document.querySelector('.rn')).backgroundColor,
    orangeFaces: all.filter(e => cs(e).backgroundColor === 'rgb(249, 115, 22)' && !e.closest('svg')).length,
    rail: cs(document.querySelector('aside')).position,
    jsonld: document.querySelectorAll('script[type="application/ld+json"]').length,
    files: [...document.querySelectorAll('aside a')].filter(a => a.href.includes('downloadFile')).length,
    over: document.documentElement.scrollWidth > window.innerWidth } }"""


def main() -> None:
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1280, "height": 1000}, device_scale_factor=2)

        pg.goto(f"{BASE}/notices/{WITH}", wait_until="networkidle", timeout=60000)
        txt = pg.evaluate("document.body.innerText")
        bad = [w for w in BANNED if w in txt]
        assert not bad, f"금지어 {bad}"
        s = pg.evaluate(RULES)
        assert s["bg"] == "rgb(250, 249, 247)", f"바닥색 {s['bg']}"
        assert s["orangeFaces"] == 0, f"주황 면 {s['orangeFaces']}"
        assert s["rail"] == "sticky", f"레일이 sticky 가 아니다 ({s['rail']})"
        assert s["jsonld"] >= 1, "JSON-LD 가 없다"
        assert not s["over"], "가로 넘침"
        assert "과업 내용" in txt and "단계" in txt, "본문 블록이 없다"
        assert "참가 자격" in txt, "레일에 자격이 없다"
        # 우리 회사 검색 다리(2026-11-12) — 머리 바로 아래, 레일·본문보다 앞. 회사 모드 고정(탭 없음), 자동완성이 붙는다.
        assert pg.locator("[data-bridge]").count() == 1 and "우리 회사가 검토할 공고 보기" in txt, "회사 검색 다리가 없다"
        assert pg.locator("[data-bridge]").bounding_box()["y"] < pg.locator("aside").bounding_box()["y"], "다리가 레일보다 뒤에 있다"
        assert pg.locator("[data-bridge] [role=radiogroup]").count() == 0, "다리에 검색 기준 탭이 보인다"
        pg.fill("[data-bridge] input", "한종산업"); pg.wait_for_selector("[data-bridge] [role=option]", timeout=8000)
        pg.keyboard.press("Escape"); pg.fill("[data-bridge] input", "")
        assert "첨부문서를 아직 읽지 않았습니다" not in txt, "요약이 있는 공고인데 '안 읽음' 문구가 뜬다"
        # 제안서 작성 준비안 관심 등록(0068) — 마감 전 공고에만. 헤드리스 UA 는 /api/interest 가 기록하지 않고 ok 만 돌려주므로 운영 표가 더러워지지 않는다.
        closed = pg.evaluate("!!document.querySelector('aside b') && document.querySelector('aside b').innerText.trim() === '마감'")
        if closed:
            assert "제안서 작성 준비안 관심 등록" not in txt, "마감 공고에 관심 등록이 뜬다"
            interest = "마감 공고라 생략"
        else:
            assert "제안서 작성 준비안 관심 등록" in txt and "평가항목 대응표" in txt, "관심 등록 블록이 없다"
            pg.get_by_role("button", name="관심 등록").click()
            pg.get_by_role("status").wait_for(timeout=10000)
            assert "관심이 등록되었습니다" in pg.evaluate("document.body.innerText"), "등록 뒤 안내가 없다"
            assert pg.evaluate("document.querySelectorAll('[data-interest] button').length") == 0, "등록 뒤에도 버튼이 남아 있다"
            interest = "관심 등록 ok"
        pg.screenshot(path=str(OUT / "_shot_notice_with.png"), full_page=True)

        pg.goto(f"{BASE}/notices/{WITHOUT}", wait_until="networkidle", timeout=60000)
        t2 = pg.evaluate("document.body.innerText")
        assert "첨부문서를 아직 읽지 않았습니다" in t2, "요약 없는 공고인데 안내가 없다"
        assert "순서를 기다리는 중" in t2 or "수의계약" in t2, "기다리는 건지 안 하는 건지 구분이 없다"
        s2 = pg.evaluate(RULES)
        assert s2["files"] >= 1, "첨부 원본 직링크가 없다"
        pg.screenshot(path=str(OUT / "_shot_notice_without.png"), full_page=True)

        # 개찰 결과 판(2026-11-30) — 결과가 수집된 공고의 본문 맨 위. 낙찰자·금액·참가 업체 수 + 상위 5곳까지, 투찰률(%)은 싣지 않는다.
        # 나머지 순위는 "외 N곳" + 나라장터 원문 링크. 비공개 요청 업체는 이름 대신 라벨.
        pg.goto(f"{BASE}/notices/{RESULT}", wait_until="networkidle", timeout=60000)
        r = pg.evaluate("""() => { const p = document.querySelector('[data-result]'); const sec = p?.closest('section');
            return p && { sum: p.innerText, rows: sec.querySelectorAll('[data-result-row]').length, txt: sec.innerText,
              first: sec.parentElement.firstElementChild === sec, link: !!sec.querySelector('a[href*="g2b.go.kr"]'),
              won: [...sec.querySelectorAll('[data-result-row]')].filter(e => e.innerText.includes('낙찰')).length } }""")
        assert r, "개찰 결과 판이 없다"
        assert "낙찰" in r["sum"] and "참가" in r["sum"] and "원" in r["sum"], r["sum"]
        assert r["rows"] == 5 and r["won"] == 1 and r["first"] and r["link"] and "외 " in r["txt"], r
        assert "%" not in r["txt"] and "투찰률" not in r["txt"], "개찰 결과 판에 투찰률이 보인다"
        t3 = pg.evaluate("document.body.innerText"); bad = [w for w in BANNED if w in t3]; assert not bad, f"금지어 {bad}"
        s3 = pg.evaluate(RULES); assert s3["orangeFaces"] == 0 and not s3["over"], s3
        pg.screenshot(path=str(OUT / "_shot_notice_result.png"), full_page=False)
        pg.goto(f"{BASE}/notices/{OPTOUT}", wait_until="networkidle", timeout=60000)
        assert "비공개 요청 업체" in pg.inner_text("[data-result]"), "비공개 요청 업체가 개찰 결과에서 가려지지 않았다"

        pg2 = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=3)
        pg2.goto(f"{BASE}/notices/{WITH}", wait_until="networkidle", timeout=60000)
        assert not pg2.evaluate("document.documentElement.scrollWidth > window.innerWidth"), "390 가로 넘침"
        pg2.screenshot(path=str(OUT / "_shot_notice_390.png"), full_page=True)
        pg2.goto(f"{BASE}/notices/{RESULT}", wait_until="networkidle", timeout=60000)
        assert not pg2.evaluate("document.documentElement.scrollWidth > window.innerWidth"), "개찰 결과 판 390 가로 넘침"
        b.close()
    print(f"ok notice: 레일 sticky · JSON-LD {s['jsonld']} · 첨부 직링크 {s2['files']} · 금지어 0 · {interest} · 개찰 결과 5행 · 390 ok")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print("FAIL:", e)
        sys.exit(1)
