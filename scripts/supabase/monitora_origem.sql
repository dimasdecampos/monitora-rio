-- Monitor dos Rios: de que endereço (domínio) veio cada inscrição dos avisos (Web Push). Rodar uma vez no SQL Editor do
-- Supabase, depois de monitora_previsao_opcao.sql e monitora_admin_login.sql. Pode rodar de novo sem problema.
--
-- Por quê: para o navegador, cada domínio tem a sua inscrição. Quem ligou os avisos no endereço antigo
-- (dimasdecampos.github.io/monitora-rio/) continua com essa inscrição, mesmo depois do redirecionamento para
-- rio.slparaitinga.com, com o nível escolhido lá. O service worker antigo não atualiza mais (o sw.js redireciona),
-- então essa inscrição só pode ser removida, não mudada. Se a pessoa também ligou os avisos no domínio novo, o
-- aparelho recebe duas vezes, e a de lá não segue o nível escolhido aqui.
--
-- origem: host da página que fez a inscrição (rio.slparaitinga.com, dimasdecampos.github.io, localhost:8000…).
-- null = ainda não confirmado (inscrição feita antes desta mudança; o painel confirma na próxima vez que abrir).

alter table public.monitora_push add column if not exists origem text;

-- antes do domínio novo (commit 658ff85, 17/11/2026 09:12 de Brasília) só existia o endereço antigo
update public.monitora_push set origem = 'dimasdecampos.github.io'
where origem is null and criado < timestamptz '2026-11-17 12:12:04+00';

drop function if exists public.monitora_inscrever(text, text, text, text, text, boolean);
create or replace function public.monitora_inscrever(p_endpoint text, p_p256dh text, p_auth text, p_bacia text,
                                                     p_nivel text default 'alerta', p_previsao boolean default false,
                                                     p_origem text default null)
returns void language plpgsql security definer set search_path = '' as $$
begin
  if p_endpoint !~ '^https://[A-Za-z0-9.-]+/' or length(p_endpoint) > 1000
     or coalesce(length(p_p256dh), 0) not between 20 and 200 or coalesce(length(p_auth), 0) not between 8 and 100
     or p_bacia !~ '^[a-z0-9-]{1,40}$'
     or coalesce(p_nivel, 'alerta') not in ('atencao', 'alerta', 'emergencia', 'extravasamento')
     or (p_origem is not null and p_origem !~ '^[a-z0-9.-]{1,100}(:[0-9]{1,5})?$') then
    raise exception 'inscrição inválida';
  end if;
  if (select count(*) from public.monitora_push) >= 100000 then raise exception 'limite de inscrições'; end if;
  insert into public.monitora_push (endpoint, p256dh, auth, bacia, nivel, previsao, origem)
  values (p_endpoint, p_p256dh, p_auth, p_bacia, coalesce(p_nivel, 'alerta'), coalesce(p_previsao, false), p_origem)
  on conflict (endpoint, bacia) do update set p256dh = excluded.p256dh, auth = excluded.auth,
    nivel = excluded.nivel, previsao = excluded.previsao,
    origem = coalesce(excluded.origem, public.monitora_push.origem);   -- painel antigo (sem p_origem) não apaga a origem
end $$;

-- lista da /admin: ganha a origem
drop function if exists public.monitora_admin_inscritos();
create or replace function public.monitora_admin_inscritos()
returns table (id text, bacia text, nivel text, previsao boolean, servico text, criado timestamptz, origem text)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not public.monitora_eh_admin() then raise exception 'não autorizado'; end if;
  return query
    select encode(sha256(convert_to(m.endpoint, 'UTF8')), 'hex'), m.bacia, m.nivel, m.previsao, split_part(m.endpoint, '/', 3), m.criado, m.origem
    from public.monitora_push m order by m.bacia, m.criado;
end $$;

revoke execute on function public.monitora_inscrever(text, text, text, text, text, boolean, text), public.monitora_admin_inscritos() from public;
grant execute on function public.monitora_inscrever(text, text, text, text, text, boolean, text), public.monitora_admin_inscritos() to anon, authenticated;
notify pgrst, 'reload schema';
