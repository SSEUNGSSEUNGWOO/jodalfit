// frontend/src/app/(renewal)/institutions/[code]/page.tsx
// 발주기관 프로필 — 수요기관 한 곳이 지금 내놓은 공고와 최근 180일 발주 흐름(2026-12-02).
// 회사·공고에 이은 세 번째 공개 문서. 공고 상세의 "수요기관"에서 넘어온다.
//
// 색인: 최근 180일 공고 INDEX_MIN_NOTICES 건 이상인 기관만(승우님 결정). 그 아래는 열리되 noindex — 공고 한두 건짜리
// 얇은 페이지가 색인 품질을 끌어내리지 않게. 낙찰 업체 목록은 넣지 않는다(첫 버전 범위 밖).
// 정적 생성 없음 — nav 가 쿠키를 읽는다(generateStaticParams 금지, CLAUDE.md). 집계만 unstable_cache.
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Panel } from "@/components/company/CompanyPanels";
import { JsonLd } from "@/components/JsonLd";
import { dLeft, won } from "@/lib/format";
import {
  fetchInstitutionOpenNotices,
  fetchInstitutionProfile,
  INDEX_MIN_NOTICES,
  normalizeInsttCode,
  PROFILE_DAYS,
} from "@/lib/institution";
import { institutionJsonLd } from "@/lib/jsonld";

type Props = { params: Promise<{ code: string }> };

const nf = new Intl.NumberFormat("ko-KR");

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const code = normalizeInsttCode((await params).code);
  const p = code ? await fetchInstitutionProfile(code).catch(() => null) : null;
  if (!code || !p) return { title: "발주기관 정보 없음 | 조달핏", robots: { index: false } };
  const title = `${p.instt_nm} 입찰공고·발주 현황 | 조달핏`;
  const description = `${p.instt_nm}의 나라장터 진행 중 입찰공고와 최근 ${PROFILE_DAYS}일 발주 건수(업무구분별·월별)를 정리했습니다. 나라장터 공공데이터 기반 · 매일 갱신.`;
  return {
    title,
    description,
    alternates: { canonical: `/institutions/${code}` },
    robots: p.notice_count >= INDEX_MIN_NOTICES ? undefined : { index: false, follow: true },
    openGraph: { siteName: "조달핏", title, description, type: "website", locale: "ko_KR" },
  };
}

export default async function InstitutionPage({ params }: Props) {
  const code = normalizeInsttCode((await params).code);
  if (!code) notFound();
  const p = await fetchInstitutionProfile(code);
  if (!p) notFound();
  const open = await fetchInstitutionOpenNotices(code).catch(() => ({ rows: [], total: 0 }));
  const today = new Date();
  const maxMonth = Math.max(1, ...p.by_month.map((m) => m.n));
  const divLine = p.by_div.map((d) => `${d.div} ${nf.format(d.n)}건`).join(" · ");

  return (
    <div className="pb-20">
      <JsonLd data={institutionJsonLd({ code, name: p.instt_nm })} />

      <header className="mt-8 border-b border-ink pb-3.5 max-sm:mt-5">
        <p className="text-[12.5px] text-ink-mute">발주기관</p>
        <h1 className="mt-0.5 text-[30px] font-[650] tracking-[-0.03em] text-ink max-sm:text-[22px]">{p.instt_nm}</h1>
        {/* 사실 문단 — 검색엔진·AI 답변이 그대로 인용할 수 있는 문장(GEO). 업체명·낙찰 금액은 넣지 않는다. */}
        <p data-instt-summary className="mt-2.5 max-w-[760px] text-[13.5px] leading-[1.7] text-ink-g">
          {p.instt_nm} — 나라장터 수요기관. 최근 {PROFILE_DAYS}일 동안 입찰공고 {nf.format(p.notice_count)}건 등록({divLine}),
          현재 입찰 진행 중인 공고 {nf.format(open.total)}건. 나라장터 공공데이터 기반 · 매일 갱신.
        </p>
      </header>

      <Panel title={`진행 중인 공고 ${nf.format(open.total)}건`} meta="마감 가까운 순">
        {open.rows.length === 0 ? (
          <p data-instt-empty className="mt-3 text-[14px] leading-[1.75] text-ink-g">현재 입찰 진행 중인 공고가 없습니다.</p>
        ) : (
          <ul data-instt-open>
            {open.rows.map((n) => {
              const d = dLeft(n.bid_clse_date, today);
              return (
                <li key={n.bid_ntce_no} className="grid grid-cols-[minmax(0,1fr)_72px_84px] items-start gap-x-3 border-b border-rule py-3 last:border-0 max-sm:grid-cols-[minmax(0,1fr)_64px]">
                  <span className="min-w-0">
                    <Link href={`/notices/${n.bid_ntce_no}`} className="text-[15px] font-semibold leading-snug text-ink hover:border-b hover:border-orange">
                      {n.bid_ntce_nm}
                    </Link>
                    <span className="mt-1 block text-[13px] text-ink-dim">
                      {n.bsns_div_nm ?? "—"}
                      {n.cntrct_cncls_mthd_nm && <> · {n.cntrct_cncls_mthd_nm}</>}
                      <span className="hidden max-sm:inline"> · 추정가 {won(n.presmpt_prce ?? n.asign_bdgt_amt)}</span>
                    </span>
                  </span>
                  <span className={`num pt-0.5 text-right text-[15px] font-semibold ${d && d.days <= 7 ? "text-orange-ink" : "text-ink"}`}>
                    {d ? `D-${d.days}` : "—"}
                    {d && <small className="block text-[12px] font-normal text-ink-mute">{d.month}.{String(d.day).padStart(2, "0")}</small>}
                  </span>
                  <span className="num pt-0.5 text-right text-[15px] max-sm:hidden">{won(n.presmpt_prce ?? n.asign_bdgt_amt)}</span>
                </li>
              );
            })}
          </ul>
        )}
        {open.total > open.rows.length && (
          <p className="mt-3 text-[13px] text-ink-mute">마감 가까운 {open.rows.length}건만 표시. 전체 {nf.format(open.total)}건.</p>
        )}
      </Panel>

      <Panel title={`최근 ${PROFILE_DAYS}일 발주`} meta={<>입찰공고 <b className="num font-[650] text-ink">{nf.format(p.notice_count)}</b>건 · 공고번호 기준</>}>
        <dl data-instt-div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-[13.5px] text-ink-g">
          {p.by_div.map((d) => (
            <div key={d.div} className="flex items-baseline gap-1.5">
              <dt>{d.div}</dt>
              <dd className="num font-semibold text-ink">{nf.format(d.n)}건</dd>
            </div>
          ))}
        </dl>
        {/* 월별 등록 건수 — 먹 막대(주황 면 금지). 숫자를 같이 적어 막대 없이도 읽힌다. */}
        <ul data-instt-month className="mt-4">
          {p.by_month.map((m) => (
            <li key={m.ym} className="grid grid-cols-[64px_minmax(0,1fr)_56px] items-center gap-x-3 py-1 text-[13px]">
              <span className="num text-ink-g">{m.ym.replace("-", ".")}</span>
              <span className="h-[6px] rounded-[2px] bg-rule">
                <span className="block h-full rounded-[2px] bg-ink" style={{ width: `${Math.max(2, Math.round((m.n / maxMonth) * 100))}%` }} />
              </span>
              <span className="num text-right text-ink">{nf.format(m.n)}건</span>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-[12.5px] leading-[1.6] text-ink-mute">
          공고 등록일 기준 집계. 첫 달과 이번 달은 기간이 한 달에 못 미칩니다. 수의계약 등 입찰공고 없이 체결된 계약은 포함되지 않습니다.
        </p>
      </Panel>

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-[8px] border border-hair bg-panel px-4 py-3 text-[13.5px]">
        <span className="text-ink-g">회사명 입력 시 이 기관을 포함한 전체 공고 중 참가 자격이 있는 공고를 선별</span>
        <Link href="/" className="shrink-0 border-b border-field font-medium text-ink hover:border-orange">회사 기준 추천 보기 →</Link>
      </div>
    </div>
  );
}
