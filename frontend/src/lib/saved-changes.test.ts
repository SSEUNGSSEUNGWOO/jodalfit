import assert from "node:assert/strict";
import { test } from "node:test";
import { changeLabel, noticeChanges, type NoticeVersionLite } from "./saved-changes.ts";

const v = (ord: string, clse: string | null, status: string | null = "일반공고", nm = "공고"): NoticeVersionLite =>
  ({ bid_ntce_ord: ord, bid_ntce_nm: nm, bid_clse_date: clse, status });

test("변화 없음 — 저장한 차수가 최신", () => {
  assert.deepEqual(noticeChanges("000", [v("000", "2026-12-05T10:00:00")], false), []);
});

test("정정 — 마감이 움직이면 앞뒤 날짜를 싣는다", () => {
  const c = noticeChanges("000", [v("000", "2026-12-05T10:00:00"), v("001", "2026-12-10T10:00:00", "정정공고")], false);
  assert.deepEqual(c, [{ kind: "amended", clseBefore: "12.05", clseAfter: "12.10" }]);
  assert.equal(changeLabel(c[0]), "정정 · 마감 12.05 → 12.10");
});

test("정정 — 마감이 그대로면 날짜 없이", () => {
  const c = noticeChanges("000", [v("001", "2026-12-05", "정정공고"), v("000", "2026-12-05")], false);
  assert.deepEqual(c, [{ kind: "amended", clseBefore: null, clseAfter: null }]);
  assert.equal(changeLabel(c[0]), "정정됨");
});

test("취소 — 최신 차수가 취소공고", () => {
  const c = noticeChanges("000", [v("000", "2026-12-05"), v("001", "2026-12-05", "취소공고")], false);
  assert.deepEqual(c, [{ kind: "cancelled" }]);
});

test("취소 뒤 새 차수가 붙으면 산 공고 — 정정으로 본다", () => {
  const c = noticeChanges("000", [v("000", "2026-12-05"), v("001", "2026-12-05", "취소공고"), v("002", "2026-12-20", "재입찰공고")], false);
  assert.deepEqual(c, [{ kind: "amended", clseBefore: "12.05", clseAfter: "12.20" }]);
});

test("상태를 모르는 행만 제목으로 추측 — 재공고가 함께 있으면 취소가 아니다", () => {
  assert.deepEqual(noticeChanges("000", [v("000", "2026-12-05", null, "[취소공고] 유지보수")], false), [{ kind: "cancelled" }]);
  assert.deepEqual(noticeChanges("000", [v("000", "2026-12-05", null, "(취소공고)(재공고) 포털 구축")], false), []);
  assert.deepEqual(noticeChanges("000", [v("000", "2026-12-05", "일반공고", "취소공고 및 새로공고")], false), []);
});

test("개찰 결과 — 다른 변화와 같이 선다", () => {
  const c = noticeChanges("000", [v("000", "2026-12-05"), v("001", "2026-12-05", "정정공고")], true);
  assert.deepEqual(c.map((x) => x.kind), ["amended", "opened"]);
  assert.equal(changeLabel(c[1]), "개찰 결과 등록");
});

test("저장한 차수가 DB 에 없으면 정정으로 단정하지 않는다", () => {
  assert.deepEqual(noticeChanges("000", [v("001", "2026-12-05", "정정공고")], false), []);
});
