// frontend/src/lib/institution.ts
// 발주기관 프로필(/institutions/[code]) 읽기. 기관 = 수요기관 코드(bid_notices.dmnd_instt_cd).
// 집계는 0072 의 RPC 둘(institution_profile·institution_index)이 jsonb 하나로 준다.
// 낙찰 업체는 싣지 않는다 — 첫 버전 범위 밖(2026-12-02 결정, 회사 노출 규칙 0037 과 같이 봐야 한다).
import "server-only";
import { unstable_cache } from "next/cache";
import { getServerSupabase } from "./supabase-server";
import { SUMMARY_COLS, type NoticeSummary } from "./notice";
import { kstDate } from "./format";

/** 색인·사이트맵에 올리는 하한 — 최근 180일 공고 수(공고번호 기준). 2026-12-02: 15,586곳 중 1,772곳. */
export const INDEX_MIN_NOTICES = 20;
export const PROFILE_DAYS = 180;
/** 실제 기관이 아닌 자리 채움 코드("각 수요기관") — 페이지를 열지 않는다. */
const PLACEHOLDER_CODES = new Set(["ZZ99999"]);

/** 기관 코드 꼴만 통과 — URL 에서 온 값을 그대로 조회에 쓰지 않는다. */
export function normalizeInsttCode(raw: string): string | null {
  const v = decodeURIComponent(raw).trim().toUpperCase();
  return /^[A-Z0-9]{5,10}$/.test(v) && !PLACEHOLDER_CODES.has(v) ? v : null;
}

export interface InstitutionProfile {
  instt_cd: string;
  instt_nm: string;
  /** 최근 PROFILE_DAYS 일 공고 수 (공고번호 기준, 차수 중복 제거) */
  notice_count: number;
  by_div: { div: string; n: number }[];
  by_month: { ym: string; n: number }[];
}

/** 하루 한 번 바뀌는 집계라 1시간 캐시. 페이지 자체는 nav 쿠키 때문에 동적이다 — 데이터만 감싼다(CLAUDE.md). */
export const fetchInstitutionProfile = unstable_cache(
  async (code: string): Promise<InstitutionProfile | null> => {
    const { data, error } = await getServerSupabase().rpc("institution_profile", { p_cd: code, p_days: PROFILE_DAYS });
    if (error) throw new Error(`institution_profile: ${error.message}`);
    return (data as InstitutionProfile | null) ?? null;
  },
  ["institution-profile-v1"],
  { revalidate: 3600 }
);

export type OpenNotice = NoticeSummary & { status: string | null };

/** 지금 입찰 중인 공고 — 마감 안 지난 것, 공고번호마다 최신 차수 하나, 취소공고 제외. 마감 가까운 순. */
export async function fetchInstitutionOpenNotices(code: string, limit = 30): Promise<{ rows: OpenNotice[]; total: number }> {
  const { data, error } = await getServerSupabase()
    .from("bid_notices")
    .select(`${SUMMARY_COLS},status:raw->>bidNtceSttusNm`)
    .eq("dmnd_instt_cd", code)
    .gte("bid_clse_date", kstDate())
    .order("bid_clse_date")
    .order("bid_ntce_no")
    .order("bid_ntce_ord", { ascending: false })
    .limit(600);
  if (error) throw new Error(`institution open notices: ${error.message}`);
  const latest = new Map<string, OpenNotice>();
  for (const n of (data ?? []) as unknown as OpenNotice[]) {
    const cur = latest.get(n.bid_ntce_no);
    if (!cur || n.bid_ntce_ord > cur.bid_ntce_ord) latest.set(n.bid_ntce_no, n);
  }
  const live = [...latest.values()].filter((n) => !(n.status ?? "").includes("취소"));
  return { rows: live.slice(0, limit), total: live.length };
}

export interface InstitutionIndexRow {
  instt_cd: string;
  instt_nm: string;
  n: number;
  last: string | null;
}

/** 색인 대상 기관 전부(공고 많은 순). 사이트맵이 읽는다 — 전체 집계라 무겁다, 하루 캐시. */
export const fetchInstitutionIndex = unstable_cache(
  async (): Promise<InstitutionIndexRow[]> => {
    const { data, error } = await getServerSupabase().rpc("institution_index", { p_min: INDEX_MIN_NOTICES, p_days: PROFILE_DAYS });
    if (error) throw new Error(`institution_index: ${error.message}`);
    return ((data as InstitutionIndexRow[] | null) ?? []).filter((r) => !PLACEHOLDER_CODES.has(r.instt_cd));
  },
  ["institution-index-v1"],
  { revalidate: 86400 }
);
