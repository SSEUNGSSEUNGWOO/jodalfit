"""저장한 회사의 새 공고 주간 메일 — 매주 월요일 아침, 예약 05:17 KST (.github/workflows/weekly-mail.yml).

가입할 이유가 없는 것이 깔때기의 가장 큰 구멍이었다(2026-10-27). PRODUCT.md 의 무료 범위 "주간 TOP5" 를 이 잡이 맡는다.

받는 사람: 메일 인증을 마친 회원 중 가입 때 "[선택] 알림 메일 수신 동의"(0052 user_consents.marketing_opt_in) 를 켰고
          검토함에 저장한 회사(saved_companies)가 하나 이상인 사람. 6일 안에 이미 보냈으면(0063 weekly_mail_log) 건너뛴다.
          직전 메일이 같은 주소에서 반송·차단됐으면(Resend 상태) 건너뛴다 — undeliverable().
내용:     회사마다 recommend()(운영과 같은 v2 파이프라인)를 돌려 최근 N일(기본 7)에 등록된 공고 중 상위 5건. 새 공고가 한 건도
          없는 회사는 빼고, 보낼 회사가 없으면 메일 자체를 보내지 않는다(빈 메일은 수신 거부를 부른다).
그만 받기: 메일 하단 링크 → /mail/weekly?u=<user_id>&t=<HMAC>. 토큰은 INTERNAL_API_TOKEN 으로 만든 HMAC-SHA256 앞 32자리
          (frontend/src/lib/mail-link.ts 와 같은 식). 링크를 누르면 확인 버튼 한 번 더(메일 보안 스캐너가 GET 만으로 해지하지 않게).

사용: cd backend && uv run python -m jobs.send_weekly_mail [--dry-run] [--days 7] [--out DIR]
      시험 발송: --to you@example.com --bizrno 1248177731 [--bizrno ...]   (기록 안 남김, 동의 여부 무관)
필요 환경: DATABASE_URL(auth.users 읽기), SUPABASE_*, RESEND_API_KEY, INTERNAL_API_TOKEN, EMBED_SPACE(벡터 없는 회사의 즉석 임베딩)
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import html
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import psycopg
from dotenv import load_dotenv

from app.core.config import get_settings

load_dotenv()  # DATABASE_URL 은 Settings 에 없다 — purge_expired_documents 와 같은 방식

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("send_weekly_mail")

SITE = "https://jodalfit.co.kr"
UTM = "utm_source=weekly&utm_medium=email"
TOP_N = 5
FROM = "조달핏 <noreply@jodalfit.co.kr>"


def mail_token(user_id: str, secret: str) -> str:
    return hmac.new(secret.encode(), user_id.encode(), hashlib.sha256).hexdigest()[:32]


def _won(v) -> str:
    if v is None:
        return "—"
    v = int(v)
    if v >= 100_000_000:
        return f"{v / 100_000_000:.1f}억"
    if v >= 10_000:
        return f"{v // 10_000:,}만"
    return f"{v:,}원"


def pick_new(results: list[dict], since: date) -> list[dict]:
    """최근 등록 공고만, 추천 순서 그대로 상위 TOP_N. 등록일이 없는 행은 새 공고로 보지 않는다."""
    out = [r for r in results if (r.get("bid_ntce_date") or "") >= since.isoformat()]
    return out[:TOP_N]


FONT = "Pretendard,-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Malgun Gothic','Noto Sans KR',sans-serif"
C = {"paper": "#faf9f7", "panel": "#ffffff", "hair": "#e6e4df", "rule": "#ececea", "ink": "#141414", "body": "#333333", "g": "#55554f", "mute": "#737370", "orange": "#f97316", "oink": "#b85510"}
DOW = "월화수목금토일"
NUM = "font-variant-numeric:tabular-nums"


def render(blocks: list[dict], today: date, unsubscribe: str | None, days: int = 7) -> tuple[str, str, str]:
    """(subject, html, text). blocks = [{corp_nm, bizrno_norm, rows:[...]}].

    사이트와 같은 재료로(docs/design/README.md): 종이 위 흰 판, 헤어라인, 먹 글자. 주황은 선 — 판 위 괘선 2px, 회사 머리의 세로 괘선,
    7일 안 마감 D-day 글자(orange-ink)뿐. 표는 결과 화면의 장부(머리 줄 + 번호·제목·기관·마감)를 그대로 옮긴다.
    메일 클라이언트용으로 table 과 인라인 스타일만 쓴다. 로고는 사이트의 apple-icon(PNG) — Gmail 은 SVG 를 막는다.
    """
    n_rows = sum(len(b["rows"]) for b in blocks)
    first = blocks[0]["corp_nm"]
    more = f" 외 {len(blocks) - 1}곳" if len(blocks) > 1 else ""
    subject = f"[조달핏] 이번 주 검토할 공고 — {first}{more} · {n_rows}건"
    E = html.escape
    since = today - timedelta(days=days)
    date_label = f"{today.year}.{today.month:02d}.{today.day:02d} {DOW[today.weekday()]}"
    range_label = f"{since.month}.{since.day:02d} – {today.month}.{today.day:02d} 등록"
    cta = f"{SITE}/recommendations?company={blocks[0]['bizrno_norm']}&{UTM}" if len(blocks) == 1 else f"{SITE}/saved?{UTM}"
    cta_label = "이 회사 추천 전체 보기 →" if len(blocks) == 1 else "검토함에서 전체 보기 →"

    def dleft(r: dict) -> tuple[int | None, str, str]:
        clse = r.get("bid_clse_date")
        if not clse:
            return None, "—", ""
        n = (date.fromisoformat(clse[:10]) - today).days
        return n, (f"D-{n}" if n >= 0 else "마감"), f"{clse[5:7]}.{clse[8:10]}"

    n_hot = sum(1 for b in blocks for r in b["rows"] if (d := dleft(r)[0]) is not None and 0 <= d <= 7)

    h: list[str] = []
    t: list[str] = []
    preheader = E(blocks[0]["rows"][0].get("bid_ntce_nm") or "")
    h.append(f'<div style="display:none;max-height:0;overflow:hidden;opacity:0">{preheader}</div>')
    h.append(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{C["paper"]};font-family:{FONT};color:{C["ink"]}"><tr><td align="center" style="padding:28px 16px 40px">')
    h.append('<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%">')
    # 머리 — 로고 lockup · 날짜
    h.append('<tr><td style="padding:0 2px 16px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
             f'<td style="font-size:16px;font-weight:800;letter-spacing:-0.035em;line-height:22px"><img src="{SITE}/apple-icon" width="22" height="22" alt="" style="vertical-align:middle;border-radius:5px;margin-right:7px">'
             f'<a href="{SITE}/?{UTM}" style="color:{C["ink"]};text-decoration:none;vertical-align:middle">조달핏</a></td>'
             f'<td align="right" style="font-size:12px;color:{C["mute"]};white-space:nowrap;{NUM}">{date_label} · 주간 메일</td></tr></table></td></tr>')
    # 판 — 위에 주황 괘선 2px(입구 상자의 주황 테두리와 같은 선)
    h.append(f'<tr><td style="background:{C["panel"]};border:1px solid {C["hair"]};border-top:2px solid {C["orange"]};border-radius:8px;padding:28px 28px 26px">')
    h.append(f'<div style="font-size:11px;letter-spacing:0.05em;color:{C["mute"]}">저장한 회사의 새 공고 &nbsp;·&nbsp; <span style="{NUM}">{range_label}</span></div>')
    h.append(f'<div style="font-size:24px;font-weight:700;letter-spacing:-0.025em;line-height:1.25;margin-top:8px">이번 주 검토할 공고 <span style="font-size:30px;{NUM}">{n_rows}</span><span style="font-size:15px;font-weight:500;color:{C["g"]}">건</span></div>')
    # 요약 띠 — 세 칸, 헤어라인으로만 나눈다
    stats = [("저장 회사", f"{len(blocks)}곳"), ("새 공고", f"{n_rows}건"), ("7일 안 마감", f"{n_hot}건")]
    h.append('<table role="presentation" cellpadding="0" cellspacing="0" style="margin-top:16px"><tr>')
    hair = C["hair"]
    for i, (k, v) in enumerate(stats):
        cell = "padding:0 18px 0 0" if i == 0 else f"padding:0 18px;border-left:1px solid {hair}"
        h.append(f'<td style="{cell}">'
                 f'<div style="font-size:11px;color:{C["mute"]}">{k}</div><div style="font-size:15px;font-weight:600;margin-top:2px;{NUM};color:{C["oink"] if k.startswith("7일") and n_hot else C["ink"]}">{v}</div></td>')
    h.append("</tr></table>")
    t.append(f"조달핏 · {date_label} · 이번 주 검토할 공고 {n_rows}건 (저장 회사 {len(blocks)}곳 · 7일 안 마감 {n_hot}건)\n")
    for b in blocks:
        link = f"{SITE}/recommendations?company={b['bizrno_norm']}&{UTM}"
        h.append('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:28px"><tr>'
                 f'<td style="border-left:2px solid {C["orange"]};padding-left:12px;font-size:16px;font-weight:700;line-height:1.3;letter-spacing:-0.01em">{E(b["corp_nm"])}'
                 f'<div style="font-size:12.5px;font-weight:500;color:{C["mute"]};margin-top:4px"><span style="display:inline-block;border:1px solid {C["hair"]};border-radius:4px;padding:1px 6px;font-size:11.5px;color:{C["g"]};{NUM}">새 공고 {len(b["rows"])}건</span>'
                 f' &nbsp; <a href="{link}" style="color:{C["ink"]};text-decoration:none;border-bottom:1px solid {C["ink"]}">추천 전체 보기 →</a></div></td></tr></table>')
        t.append(f"\n■ {b['corp_nm']} — 새 공고 {len(b['rows'])}건  ({link})")
        # 장부 머리 줄
        h.append('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:12px">'
                 f'<tr><td style="padding:0 0 7px;border-bottom:1px solid {C["ink"]};width:24px;font-size:11px;color:{C["mute"]}">#</td>'
                 f'<td style="padding:0 0 7px;border-bottom:1px solid {C["ink"]};font-size:11px;color:{C["mute"]}">공고 · 발주기관 · 추정가</td>'
                 f'<td align="right" style="padding:0 0 7px;border-bottom:1px solid {C["ink"]};width:56px;font-size:11px;color:{C["mute"]}">마감</td></tr>')
        for i, r in enumerate(b["rows"], 1):
            nl = f"{SITE}/notices/{r.get('bid_ntce_no')}?{UTM}"
            org = r.get("dmnd_instt_nm") or r.get("ntce_instt_nm") or "—"
            n, dl, md = dleft(r)
            hot = n is not None and 0 <= n <= 7
            h.append(
                f'<tr><td valign="top" style="padding:14px 0;border-bottom:1px solid {C["rule"]};width:24px;font-size:11px;color:{C["mute"]};{NUM}">{i:02d}</td>'
                f'<td valign="top" style="padding:14px 12px 14px 0;border-bottom:1px solid {C["rule"]}">'
                f'<a href="{nl}" style="color:{C["ink"]};font-size:15px;font-weight:600;line-height:1.45;text-decoration:none">{E(r.get("bid_ntce_nm") or "")}</a>'
                f'<div style="font-size:12.5px;color:{C["g"]};margin-top:4px;line-height:1.5">{E(org)}<span style="color:{C["hair"]}"> &nbsp;|&nbsp; </span><span style="white-space:nowrap">추정가 <span style="color:{C["ink"]};font-weight:600;{NUM}">{_won(r.get("presmpt_prce"))}</span></span></div></td>'
                f'<td valign="top" align="right" style="padding:14px 0;border-bottom:1px solid {C["rule"]};width:56px;white-space:nowrap;{NUM}">'
                f'<div style="font-size:17px;font-weight:700;letter-spacing:-0.02em;color:{C["oink"] if hot else C["ink"]}">{dl}</div><div style="font-size:11px;color:{C["g"]};margin-top:2px">{md}</div></td></tr>'
            )
            t.append(f"{i:02d}. {r.get('bid_ntce_nm')}\n    {org} | 추정가 {_won(r.get('presmpt_prce'))} | 마감 {dl} {md}\n    {nl}")
        h.append("</table>")
    h.append('<table role="presentation" cellpadding="0" cellspacing="0" style="margin-top:26px"><tr>'
             f'<td style="background:{C["ink"]};border-radius:6px"><a href="{cta}" style="display:inline-block;padding:12px 18px;color:#ffffff;font-size:13.5px;font-weight:600;text-decoration:none;white-space:nowrap">{cta_label}</a></td></tr>'
             f'<tr><td style="padding-top:12px;font-size:12.5px"><a href="{SITE}/saved?{UTM}" style="color:{C["g"]};text-decoration:none;border-bottom:1px solid {C["hair"]}">저장한 회사 바꾸기</a></td></tr></table>')
    h.append("</td></tr>")
    # 바닥
    h.append(f'<tr><td style="padding:18px 2px 0;font-size:12px;line-height:1.75;color:{C["mute"]}">추천은 검토 순서이며 낙찰을 예측하지 않습니다. 각 회사의 등록업종·공급물품·수주 이력으로 고른 적합 순입니다.<br>'
             f'나라장터 공공데이터 기반 · 매일 05:00 갱신 &nbsp;·&nbsp; © {today.year} 조달핏')
    if unsubscribe:
        h.append(f' &nbsp;·&nbsp; <a href="{unsubscribe}" style="color:{C["mute"]}">이 메일 그만 받기</a>')
    h.append("</td></tr></table></td></tr></table>")
    t.append(f"\n{cta_label} {cta}\n추천은 검토 순서이며 낙찰을 예측하지 않습니다. 저장한 회사 바꾸기: {SITE}/saved")
    if unsubscribe:
        t.append(f"이 메일 그만 받기: {unsubscribe}")
    return subject, "".join(h), "\n".join(t)


def build_blocks(bizrnos: list[str], since: date) -> list[dict]:
    from app.services.recommend import recommend  # 무거운 import 는 필요할 때

    blocks: list[dict] = []
    for b in bizrnos:
        try:
            d = recommend(b, limit=20, candidate_pool=200, mode="company", algorithm="v2")
        except Exception as e:
            logger.warning("recommend 실패 %s: %s", b, e)
            continue
        co = d.get("company")
        if not co or d.get("error"):
            continue  # 비공개 요청·제재·벡터 없음 — 메일에 싣지 않는다
        rows = pick_new(d.get("results") or [], since)
        if rows:
            blocks.append({"corp_nm": co["corp_nm"], "bizrno_norm": b, "rows": rows})
    return blocks


def send(api_key: str, to: str, subject: str, html_body: str, text: str) -> str | None:
    r = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {api_key}"},
        json={"from": FROM, "to": [to], "subject": subject, "html": html_body, "text": text},
        timeout=20,
    )
    if r.status_code >= 400:
        logger.warning("resend 실패 %s: %s %s", to, r.status_code, r.text[:200])
        return None
    return r.json().get("id")


DEAD = {"bounced", "suppressed", "complained"}


def undeliverable(api_key: str, resend_id: str, email: str) -> str | None:
    """직전 메일이 지금 주소에서 반송·차단됐으면 그 상태를 돌려준다(2026-11-30).

    네이버 로그인은 회원정보의 연락처 메일을 넘기는데 죽은 주소(없는 계정·휴면·종료된 도메인)가 섞여 있다. Resend 는 그런 주소도
    200 으로 받아 "보냄"으로 세어졌다. 주소를 바꾼 회원은 다시 보낸다(to 가 다르다). 조회가 안 되면 None — 보내는 쪽으로 둔다.
    """
    try:
        r = httpx.get(f"https://api.resend.com/emails/{resend_id}", headers={"Authorization": f"Bearer {api_key}"}, timeout=20)
    except httpx.HTTPError as e:
        logger.warning("resend 상태 조회 실패 %s: %s", resend_id, e)
        return None
    if r.status_code != 200:
        logger.warning("resend 상태 조회 실패 %s: %s %s", resend_id, r.status_code, r.text[:200])
        return None
    j = r.json()
    same = email.lower() in [x.lower() for x in j.get("to") or []]
    return j.get("last_event") if same and j.get("last_event") in DEAD else None


def recipients(conn) -> list[tuple[str, str, list[str], str | None]]:
    rows = conn.execute(
        """
        select u.id::text, u.email, array_agg(distinct s.bizrno_norm order by s.bizrno_norm),
               (select l.resend_id from public.weekly_mail_log l where l.user_id = u.id order by l.sent_at desc limit 1)
          from auth.users u
          join public.user_consents c on c.user_id = u.id and c.marketing_opt_in
          join public.saved_companies s on s.user_id = u.id
         where u.email_confirmed_at is not null and u.deleted_at is null and u.email is not null
           and not exists (select 1 from public.weekly_mail_log l
                            where l.user_id = u.id and l.sent_at > now() - interval '6 days')
         group by u.id, u.email
         order by u.email
        """
    ).fetchall()
    return [(r[0], r[1], list(r[2]), r[3]) for r in rows]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="보내지 않고 대상·건수만 출력")
    ap.add_argument("--days", type=int, default=7, help="최근 N일 등록 공고")
    ap.add_argument("--out", help="렌더한 HTML 을 이 폴더에 저장(미리보기)")
    ap.add_argument("--to", help="시험 발송 주소(--bizrno 와 함께, 기록 안 남김)")
    ap.add_argument("--bizrno", action="append", help="시험 발송 회사(10자리), 여러 번")
    a = ap.parse_args()

    s = get_settings()
    today = datetime.now(timezone(timedelta(hours=9))).date()
    since = today - timedelta(days=a.days)
    out = Path(a.out) if a.out else None
    if out:
        out.mkdir(parents=True, exist_ok=True)

    if a.to:
        if not a.bizrno:
            print("--to 에는 --bizrno 가 필요합니다", file=sys.stderr)
            return 2
        blocks = build_blocks([b.replace("-", "") for b in a.bizrno], since)
        if not blocks:
            print("최근 등록 공고가 없어 보낼 내용이 없습니다")
            return 0
        subject, h, t = render(blocks, today, f"{SITE}/mail/weekly?u=test&t=test", a.days)
        if out:
            (out / "test.html").write_text(h, encoding="utf-8")
        if a.dry_run or not s.resend_api_key:
            print(f"[dry] {a.to}: {subject}")
            return 0
        print("sent", send(s.resend_api_key, a.to, subject, h, t), subject)
        return 0

    secret = s.internal_api_token
    if not secret:
        print("INTERNAL_API_TOKEN 이 없어 그만 받기 링크를 만들 수 없습니다", file=sys.stderr)
        return 2
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL 이 없습니다(auth.users 읽기)", file=sys.stderr)
        return 2

    sent = skipped = dead = 0
    with psycopg.connect(url) as conn:
        targets = recipients(conn)
        logger.info("대상 %d명 (동의·인증·저장 회사 있음·6일 내 미발송)", len(targets))
        for uid, email, bizrnos, last_rid in targets:
            if s.resend_api_key and last_rid and (why := undeliverable(s.resend_api_key, last_rid, email)):
                dead += 1
                logger.info("  %s: 직전 메일 %s — 보내지 않음", email, why)
                continue
            blocks = build_blocks(bizrnos, since)
            if not blocks:
                skipped += 1
                logger.info("  %s: 새 공고 없음 — 보내지 않음 (회사 %d)", email, len(bizrnos))
                continue
            unsub = f"{SITE}/mail/weekly?u={uid}&t={mail_token(uid, secret)}"
            subject, h, t = render(blocks, today, unsub, a.days)
            n = sum(len(b["rows"]) for b in blocks)
            if out:
                (out / f"{email.replace('@', '_at_')}.html").write_text(h, encoding="utf-8")
            if a.dry_run or not s.resend_api_key:
                logger.info("  [dry] %s: %s", email, subject)
                continue
            rid = send(s.resend_api_key, email, subject, h, t)
            if rid:
                conn.execute(
                    "insert into public.weekly_mail_log (user_id, companies, notices, resend_id) values (%s, %s, %s, %s)",
                    (uid, len(blocks), n, rid),
                )
                conn.commit()
                sent += 1
                logger.info("  sent %s: %s", email, subject)
    logger.info("끝 — 보냄 %d · 새 공고 없어 건너뜀 %d · 주소 반송으로 건너뜀 %d", sent, skipped, dead)
    return 0


if __name__ == "__main__":
    sys.exit(main())
