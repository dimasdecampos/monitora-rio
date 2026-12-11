-- Monitor dos Rios: o nível padrão dos avisos nos celulares passa de 'atencao' (todos os avisos) para 'alerta'.
-- Rodar uma vez no SQL Editor do Supabase "estoura", depois de monitora_previsao_opcao.sql. Pode rodar de novo.
-- Quem não escolheu nada fica em 'alerta'. Quem já tinha escolhido 'atencao' de propósito volta a ela sozinho na próxima
-- vez que abrir o painel (o painel só guarda a escolha quando a pessoa toca numa opção e reenvia o nível ao banco).

alter table public.monitora_push alter column nivel set default 'alerta';
update public.monitora_push set nivel = 'alerta' where nivel = 'atencao';

drop function if exists public.monitora_inscrever(text, text, text, text, text, boolean);
create or replace function public.monitora_inscrever(p_endpoint text, p_p256dh text, p_auth text, p_bacia text,
                                                     p_nivel text default 'alerta', p_previsao boolean default false)
returns void language plpgsql security definer set search_path = '' as $$
begin
  if p_endpoint !~ '^https://[A-Za-z0-9.-]+/' or length(p_endpoint) > 1000
     or coalesce(length(p_p256dh), 0) not between 20 and 200 or coalesce(length(p_auth), 0) not between 8 and 100
     or p_bacia !~ '^[a-z0-9-]{1,40}$'
     or coalesce(p_nivel, 'alerta') not in ('atencao', 'alerta', 'emergencia', 'extravasamento') then
    raise exception 'inscrição inválida';
  end if;
  if (select count(*) from public.monitora_push) >= 100000 then raise exception 'limite de inscrições'; end if;
  insert into public.monitora_push (endpoint, p256dh, auth, bacia, nivel, previsao)
  values (p_endpoint, p_p256dh, p_auth, p_bacia, coalesce(p_nivel, 'alerta'), coalesce(p_previsao, false))
  on conflict (endpoint, bacia) do update set p256dh = excluded.p256dh, auth = excluded.auth,
    nivel = excluded.nivel, previsao = excluded.previsao;
end $$;

revoke execute on function public.monitora_inscrever(text, text, text, text, text, boolean) from public;
grant execute on function public.monitora_inscrever(text, text, text, text, text, boolean) to anon, authenticated;
notify pgrst, 'reload schema';
