// frontend/src/components/results/WeeklyAskLine.tsx
// 결과 화면의 주간 메일 한 줄 — 이 회사를 저장했고 메일이 꺼진 로그인 사용자에게만.
// 왜 여기인가(2026-11-19): 회사를 저장하고 메일을 안 켠 회원 18명 중 16명이 가입 뒤 한 시간 안에만 머물렀고, 그 시간에 보는 화면은
// 검토함이 아니라 이 결과 화면이다. 켜라는 판은 검토함에만 있었다(주간 메일 대상 4명). 가입 칸의 체크는 광고성 수신동의라 미리 켜지 않으므로
// 여기서 한 번 더 묻는다 — 누르는 것이 동의다. 쓰는 길은 /welcome 과 같은 /api/consent/marketing.
"use client";

import { useEffect, useState } from "react";
import { Btn } from "@/components/Btn";
import { track } from "@/lib/analytics";

export function WeeklyAskLine({ corpNm }: { corpNm: string }) {
  const [state, setState] = useState<"ask" | "busy" | "on" | "err">("ask");
  useEffect(() => { track("weekly_ask_view"); }, []);

  async function turnOn() {
    setState("busy");
    const r = await fetch("/api/consent/marketing", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: true }) }).catch(() => null);
    if (!r?.ok) { setState("err"); return; }
    track("weekly_mail_on", { from: "results" });
    setState("on");
  }

  return (
    <p data-weekly-ask data-state={state} className="mt-4 flex flex-wrap items-center gap-x-3.5 gap-y-2 text-[13.5px] leading-[1.6] text-ink">
      {state === "on" ? (
        <span className="text-ink-g">월요일 아침에 보냅니다. 검토함에서 언제든 끕니다.</span>
      ) : (
        <>
          <span className="break-keep">저장한 <b className="font-semibold">{corpNm}</b>에 새 공고가 있는 주, 월요일 아침 메일 한 통으로 보냅니다.</span>
          <Btn className="h-8 px-3 text-[13px]" onClick={turnOn} disabled={state === "busy"} data-weekly-ask-on>월요일 메일 받기</Btn>
          {state === "err" && <span role="alert" className="text-ink-g">켜지 못했습니다. 잠시 후 다시</span>}
        </>
      )}
    </p>
  );
}
