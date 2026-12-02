-- supabase/migrations/0072_institution_profile.sql
-- ====================================================================
-- 0072 발주기관 프로필(/institutions/[code]) 용 집계 함수 둘 — 2026-12-02
--
-- 기관 = 수요기관(bid_notices.dmnd_instt_cd, 최근 30일 공고 53,146행 전부 채워져 있다). 최근 180일 발주 기관
-- 15,586곳 중 공고 20건 이상이 1,949곳이고, 그 1,949곳만 색인·사이트맵에 올린다(승우님 결정). 나머지는 열리되 noindex.
--
-- 둘 다 jsonb 하나를 돌려준다 — PostgREST 는 RPC 결과도 1,000행에서 자르는데 색인 대상이 그보다 많다.
-- 건수는 공고번호 기준(차수 중복 제거). 낙찰 업체는 싣지 않는다(첫 버전 범위 밖 — 회사 노출 규칙 0037 과 같이 봐야 한다).
-- 읽기 전용 함수 — 운영에 바로 적용해도 무해. 되돌리기: drop function 두 줄.
-- 0062 로 public 기본 권한에서 anon/authenticated 가 빠졌으므로 서버(service_role)만 부른다.
--
-- 인덱스: 기관 코드에는 인덱스가 없었다(0030 은 기관 이름). 없으면 기관 한 곳 조회가 4GB 풀스캔 6초, 프로필 함수 20~30초.
-- 운영에는 2026-12-02 psycopg autocommit 세션으로 `create index concurrently` 를 적용했다(Dashboard 세션은 트랜잭션이라
-- concurrently 불가 — 미적용 환경에서는 아래 줄을 concurrently 없이 실행). 되돌리기: drop index.
-- ====================================================================

create index if not exists bid_notices_dmnd_instt_cd_date_idx
  on public.bid_notices (dmnd_instt_cd, bid_ntce_date desc) include (bid_ntce_no, dmnd_instt_nm);

create or replace function public.institution_profile(p_cd text, p_days int default 180)
returns jsonb
language sql
stable
as $$
  with n as (
    select bid_ntce_no,
           max(bid_ntce_date)::date as ntce_date,
           (array_agg(bsns_div_nm   order by bid_ntce_ord desc))[1] as div,
           (array_agg(dmnd_instt_nm order by bid_ntce_ord desc))[1] as nm
      from public.bid_notices
     where dmnd_instt_cd = p_cd
       and bid_ntce_date >= current_date - p_days
     group by bid_ntce_no
  )
  select case when count(*) = 0 then null else jsonb_build_object(
    'instt_cd', p_cd,
    'instt_nm', (select nm from n order by ntce_date desc, bid_ntce_no desc limit 1),
    'notice_count', count(*),
    'by_div',   (select coalesce(jsonb_agg(jsonb_build_object('div', div, 'n', c) order by c desc, div), '[]'::jsonb)
                   from (select coalesce(div, '기타') as div, count(*) as c from n group by 1) d),
    'by_month', (select coalesce(jsonb_agg(jsonb_build_object('ym', ym, 'n', c) order by ym), '[]'::jsonb)
                   from (select to_char(ntce_date, 'YYYY-MM') as ym, count(*) as c from n group by 1) m)
  ) end
  from n;
$$;

comment on function public.institution_profile(text, int) is
  '발주기관(수요기관 코드) 한 곳의 최근 p_days 일 발주 요약 — 공고번호 기준 건수, 업무구분별·월별. 공고가 없으면 null.';

create or replace function public.institution_index(p_min int default 20, p_days int default 180)
returns jsonb
language plpgsql
stable
set plan_cache_mode = force_custom_plan
as $$
begin
  -- 쓰는 열(코드·등록일·공고번호·기관명)이 전부 인덱스에 있어 힙을 거의 안 읽는다(같은 질의를 직접 돌리면 0.8초).
  -- plpgsql + force_custom_plan 인 이유: language sql 로 두면 p_days 를 모르는 일반 계획이 잡혀 같은 질의가 3~9초 걸렸고,
  -- PostgREST 8초 제한(authenticator)에 걸려 배포 직후 운영 사이트맵에 기관 URL 이 0건이었다(2026-12-02 실측).
  return (
  select coalesce(jsonb_agg(jsonb_build_object('instt_cd', cd, 'instt_nm', nm, 'n', c, 'last', last_date) order by c desc, cd), '[]'::jsonb)
    from (
      select dmnd_instt_cd as cd,
             (array_agg(dmnd_instt_nm order by bid_ntce_date desc))[1] as nm,
             count(distinct bid_ntce_no) as c,
             max(bid_ntce_date)::date as last_date
        from public.bid_notices
       where bid_ntce_date >= current_date - p_days
         and dmnd_instt_cd > ''
       group by dmnd_instt_cd
      having count(distinct bid_ntce_no) >= p_min
    ) t
  );
end;
$$;

comment on function public.institution_index(int, int) is
  '색인 대상 발주기관 목록 — 최근 p_days 일 공고 p_min 건 이상. 사이트맵·/institutions 목록이 하루 한 번 읽는다(프런트 unstable_cache).';

revoke all on function public.institution_profile(text, int), public.institution_index(int, int) from public, anon, authenticated;
grant execute on function public.institution_profile(text, int), public.institution_index(int, int) to service_role;
