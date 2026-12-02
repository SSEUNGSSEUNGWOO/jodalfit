// frontend/src/lib/saved-changes.ts
// 검토 표시한 뒤 공고에 생긴 변화 — 정정(뒤 차수)·취소·개찰 결과. 순수 함수(검사: saved-changes.test.ts).
// 검토 행은 누른 순간의 차수(bid_ntce_ord)로 저장되므로, 같은 공고번호의 뒤 차수가 곧 "그 뒤에 바뀐 것"이다.
// 취소 판정은 백엔드 app/recommender/cancellation.py 와 같은 규칙 — 상태를 아는 행은 제목으로 추측하지 않고,
// 취소 차수 뒤에 새 차수가 붙으면 산 공고로 본다.

export type NoticeVersionLite = {
  bid_ntce_ord: string;
  bid_ntce_nm: string | null;
  bid_clse_date: string | null;
  status: string | null; // raw.bidNtceSttusNm — 일반공고·정정공고·취소공고·재입찰공고
};

export type NoticeChange =
  | { kind: "cancelled" }
  | { kind: "amended"; clseBefore: string | null; clseAfter: string | null } // 마감이 그대로면 둘 다 null
  | { kind: "opened" };

const REISSUE_WORDS = ["재공고", "새로공고", "재입찰"];

function isCancelRow(v: NoticeVersionLite): boolean {
  if (v.status) return v.status.includes("취소");
  const t = v.bid_ntce_nm ?? "";
  return t.includes("취소") && !REISSUE_WORDS.some((w) => t.includes(w));
}

/** "2026-12-05…" → "12.05" */
export function mmdd(s: string | null): string | null {
  return s && s.length >= 10 ? `${s.slice(5, 7)}.${s.slice(8, 10)}` : null;
}

/** 저장한 차수와 그 공고의 전체 차수 → 변화 목록(취소 → 정정 → 개찰 순). 변화가 없으면 빈 배열. */
export function noticeChanges(savedOrd: string, versions: NoticeVersionLite[], hasAward: boolean): NoticeChange[] {
  const sorted = [...versions].sort((a, b) => a.bid_ntce_ord.localeCompare(b.bid_ntce_ord));
  const latest = sorted[sorted.length - 1];
  const saved = sorted.find((v) => v.bid_ntce_ord === savedOrd);
  const out: NoticeChange[] = [];
  if (latest && isCancelRow(latest)) {
    out.push({ kind: "cancelled" });
  } else if (latest && saved && latest.bid_ntce_ord > savedOrd) {
    const before = mmdd(saved.bid_clse_date);
    const after = mmdd(latest.bid_clse_date);
    const moved = (saved.bid_clse_date ?? "") !== (latest.bid_clse_date ?? "");
    out.push({ kind: "amended", clseBefore: moved ? before : null, clseAfter: moved ? after : null });
  }
  if (hasAward) out.push({ kind: "opened" });
  return out;
}

/** 검토함 행에 붙는 한 줄 */
export function changeLabel(c: NoticeChange): string {
  if (c.kind === "cancelled") return "취소됨";
  if (c.kind === "opened") return "개찰 결과 등록";
  return c.clseBefore && c.clseAfter ? `정정 · 마감 ${c.clseBefore} → ${c.clseAfter}` : "정정됨";
}
