-- Monitor dos Rios: avisos de previsão (experimentais) só para quem pedir. Rodar uma vez no SQL Editor do Supabase
-- "estoura", depois de monitora_push.sql e monitora_niveis.sql. Pode rodar de novo sem problema.
-- Cada inscrição guarda se o aparelho quer também os avisos de previsão (chance de chegar a uma cota, previsão do pico).
-- Quem já estava inscrito fica com 'false': deixa de receber previsão até ligar a opção no painel.

alter table public.monitora_push add column if not exists previsao boolean not null default false;

drop function if exists public.monitora_inscrever(text, text, text, text, text);
create or replace function public.monitora_inscrever(p_endpoint text, p_p256dh text, p_auth text, p_bacia text,
                                                     p_nivel text default 'atencao', p_previsao boolean default false)
returns void language plpgsql security definer set search_path = '' as $$
begin
  if p_endpoint !~ '^https://[A-Za-z0-9.-]+/' or length(p_endpoint) > 1000
     or coalesce(length(p_p256dh), 0) not between 20 and 200 or coalesce(length(p_auth), 0) not between 8 and 100
     or p_bacia !~ '^[a-z0-9-]{1,40}$'
     or coalesce(p_nivel, 'atencao') not in ('atencao', 'alerta', 'emergencia', 'extravasamento') then
    raise exception 'inscrição inválida';
  end if;
  if (select count(*) from public.monitora_push) >= 100000 then raise exception 'limite de inscrições'; end if;
  insert into public.monitora_push (endpoint, p256dh, auth, bacia, nivel, previsao)
  values (p_endpoint, p_p256dh, p_auth, p_bacia, coalesce(p_nivel, 'atencao'), coalesce(p_previsao, false))
  on conflict (endpoint, bacia) do update set p256dh = excluded.p256dh, auth = excluded.auth,
    nivel = excluded.nivel, previsao = excluded.previsao;
end $$;

drop function if exists public.monitora_listar(text, text);
create or replace function public.monitora_listar(p_token text, p_bacia text)
returns table (endpoint text, p256dh text, auth text, nivel text, previsao boolean)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not public.monitora_autorizado(p_token) then raise exception 'não autorizado'; end if;
  return query select m.endpoint, m.p256dh, m.auth, m.nivel, m.previsao from public.monitora_push m where m.bacia = p_bacia;
end $$;

revoke execute on function public.monitora_inscrever(text, text, text, text, text, boolean), public.monitora_listar(text, text) from public;
grant execute on function public.monitora_inscrever(text, text, text, text, text, boolean), public.monitora_listar(text, text) to anon, authenticated;
notify pgrst, 'reload schema';
