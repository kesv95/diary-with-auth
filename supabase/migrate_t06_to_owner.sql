-- 6번(로그인 없음) 때 넣은 기록을 내 계정으로 옮긴다. (T07-C100)
-- 순서: ① schema.sql 실행 → ② 배포한 화면에서 내 계정 가입 → ③ 아래 이메일을 내 가입 이메일로 바꿔 이 파일 실행
-- 여러 번 실행해도 된다(소유자가 비어 있는 행만 옮긴다). 비밀번호는 이 파일에 적지 않는다.

do $$
declare
  owner_email text := 'YOUR-EMAIL@example.com'; -- ← 내 가입 이메일로 바꾼다
  owner uuid;
begin
  select u.id into owner from auth.users u where lower(u.email) = lower(owner_email);
  if owner is null then
    raise exception '% 로 가입한 계정이 없습니다. 먼저 화면에서 가입하세요.', owner_email;
  end if;

  update public.tasks set user_id = owner where user_id is null;
  -- 실행 기록은 연결된 할 일의 소유자를 따른다.
  update public.do_logs l set user_id = t.user_id
    from public.tasks t where l.task_id = t.id and l.user_id is null;
  update public.reviews set user_id = owner where user_id is null;

  -- 빈 소유자가 없어졌으면 이후로는 소유자 없는 행이 생기지 않도록 고정한다.
  if not exists (select 1 from public.tasks where user_id is null) then
    alter table public.tasks alter column user_id set not null;
  end if;
  if not exists (select 1 from public.do_logs where user_id is null) then
    alter table public.do_logs alter column user_id set not null;
  end if;
  if not exists (select 1 from public.reviews where user_id is null) then
    alter table public.reviews alter column user_id set not null;
  end if;
end;
$$;

-- 결과 확인: 계정별 건수. 제출문에는 이메일 대신 "내 계정"처럼 적어도 된다.
select u.email,
  (select count(*) from public.tasks t where t.user_id = u.id) as tasks,
  (select count(*) from public.do_logs l where l.user_id = u.id) as logs,
  (select count(*) from public.reviews r where r.user_id = u.id) as reviews
from auth.users u order by u.created_at;
select
  (select count(*) from public.tasks where user_id is null) as tasks_without_owner,
  (select count(*) from public.do_logs where user_id is null) as logs_without_owner,
  (select count(*) from public.reviews where user_id is null) as reviews_without_owner;
