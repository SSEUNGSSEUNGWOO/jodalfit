# frontend/scripts/check_institution.py
"""발주기관 프로필(/institutions/[code]) 화면 검증 — 운영 데이터로 실제 화면을 친다.

사용: cd backend && uv run --no-sync python ../frontend/scripts/check_institution.py
주소: INSTT_BASE (기본 http://localhost:3000).

큰 기관(서울교통공사 B553766): 제목·사실 문단·진행 중 공고 행(공고 링크)·업무구분·월별 막대, canonical, 색인 허용,
JSON-LD GovernmentOrganization, 낙찰 업체·사업자번호 비노출, 금지어 0, 주황 면 0, 390 가로 넘침 없음.
없는 코드·자리 채움 코드(ZZ99999 "각 수요기관")는 404. 공고 상세의 수요기관이 이 페이지로 이어지는지도 본다.
"""
import os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = os.environ.get("INSTT_BASE", "http://localhost:3000")
OUT = Path(__file__).resolve().parent
CODE = "B553766"
BANNED = ["이메일 구독", "맞아요", "예요", "에요", "해드려요", "하세요", "낼 수 있", "매직링크", "주십시오", "넣으면", "낙찰 예측", "따낼"]

RULES = """() => { const cs = e => getComputedStyle(e);
  const all = [...document.querySelectorAll('body *')];
  return { bg: cs(document.querySelector('.rn')).backgroundColor,
    orangeFaces: all.filter(e => cs(e).backgroundColor === 'rgb(249, 115, 22)' && !e.closest('svg')).length,
    overflow: document.documentElement.scrollWidth > window.innerWidth } }"""

def rules(pg):
    txt = pg.evaluate("document.body.innerText")
    bad = [w for w in BANNED if w in txt]
    assert not bad, f"금지어 {bad} @ {pg.url}"
    s = pg.evaluate(RULES)
    assert s["bg"] == "rgb(250, 249, 247)" and s["orangeFaces"] == 0 and not s["overflow"], (pg.url, s)

def goto(pg, path):
    r = pg.goto(BASE + path); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(300)
    return r.status

def main():
    exe = next(Path.home().glob("AppData/Local/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe"), None)
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=str(exe) if exe else None)
        pg = b.new_page(viewport={"width": 1280, "height": 900})

        assert goto(pg, f"/institutions/{CODE}") == 200
        rules(pg)
        g = pg.evaluate("""() => ({
            h1: document.querySelector('h1').textContent,
            title: document.title,
            summary: document.querySelector('[data-instt-summary]')?.textContent ?? '',
            open: document.querySelectorAll('[data-instt-open] li').length,
            links: [...document.querySelectorAll('[data-instt-open] a')].map(a => a.getAttribute('href')),
            empty: !!document.querySelector('[data-instt-empty]'),
            divs: document.querySelectorAll('[data-instt-div] > div').length,
            months: document.querySelectorAll('[data-instt-month] li').length,
            canonical: document.querySelector('link[rel=canonical]')?.href ?? '',
            robots: document.querySelector('meta[name=robots]')?.content ?? '',
            ld: [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => s.textContent).join(' '),
            text: document.body.innerText })""")
        assert g["h1"] and g["h1"] in g["title"] and "조달핏" in g["title"], g["title"]
        assert "나라장터 수요기관" in g["summary"] and "매일 갱신" in g["summary"], g["summary"]
        assert g["open"] > 0 or g["empty"], "진행 중 공고 행도 빈 상태도 없음"
        assert all(h.startswith("/notices/") for h in g["links"]) and len(g["links"]) == g["open"], g["links"][:3]
        assert g["divs"] >= 1 and g["months"] >= 2, (g["divs"], g["months"])
        assert g["canonical"].endswith(f"/institutions/{CODE}"), g["canonical"]
        assert "noindex" not in g["robots"], g["robots"]          # 공고 20건 이상 기관은 색인
        assert "GovernmentOrganization" in g["ld"] and "BreadcrumbList" in g["ld"]
        # 첫 버전은 업체를 싣지 않는다 — 낙찰 업체·사업자번호가 새면 안 된다
        assert "낙찰받" not in g["text"] and "사업자번호" not in g["text"] and "투찰률" not in g["text"]
        pg.screenshot(path=str(OUT / "_shot_institution.png"), full_page=True)

        # 공고 상세 → 기관 페이지
        if g["links"]:
            assert goto(pg, g["links"][0]) == 200
            href = pg.evaluate("document.querySelector('[data-instt-link]')?.getAttribute('href') ?? ''")
            assert href == f"/institutions/{CODE}", href

        # 없는 코드 · 자리 채움 코드 · 코드 꼴이 아닌 값
        for bad in ("XX00000", "ZZ99999", "abc"):
            assert goto(pg, f"/institutions/{bad}") == 404, bad

        # 390
        m = b.new_page(viewport={"width": 390, "height": 844})
        assert goto(m, f"/institutions/{CODE}") == 200
        rules(m)
        m.screenshot(path=str(OUT / "_shot_institution_390.png"), full_page=True)
        b.close()
    print("ok — institution")

if __name__ == "__main__":
    sys.exit(main())
