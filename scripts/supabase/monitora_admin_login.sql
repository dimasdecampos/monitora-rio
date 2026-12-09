-- Monitor dos Rios: login da /admin pelo e-mail do administrador (conta Google, pelo Supabase Auth).
-- Substitui a senha compartilhada da /admin. Só o e-mail abaixo vê a tela e usa as funções desta página.
-- Pode rodar de novo sem problema. Rodar depois de monitora_push.sql, monitora_niveis.sql, monitora_previsao_opcao.sql
-- e monitora_ruas.sql (e a PARTE 2 depois de monitora_disparo.sql e monitora_vigia.sql).
--
-- O projeto Supabase é compartilhado com outro site (que também usa o login do Supabase): nada aqui mexe em
-- auth.users nem nas políticas dele; só funções com prefixo monitora_.
--
-- PARTE 1 (pode rodar já): funções novas.
-- PARTE 2 (rodar só depois de publicar a /admin nova): tira o acesso aberto às previsões e apaga a senha antiga.

-- ---------------------------------------------------------------- PARTE 1
-- é o administrador? (e-mail da conta que fez o login, já confirmado pelo Supabase)
create or replace function public.monitora_eh_admin()
returns boolean language sql stable security definer set search_path = '' as $$
  select coalesce((select true from auth.users u
                   where u.id = auth.uid() and lower(u.email) = 'dimasrafting@gmail.com' and u.email_confirmed_at is not null), false);
$$;

-- aparelhos inscritos nos avisos (Web Push). O endereço de cada aparelho não sai daqui: só o serviço dele (fcm…) e um
-- identificador (sha256 do endereço) para remover ou reconhecer o aparelho que está aberto.
create or replace function public.monitora_admin_inscritos()
returns table (id text, bacia text, nivel text, previsao boolean, servico text, criado timestamptz)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not public.monitora_eh_admin() then raise exception 'não autorizado'; end if;
  return query
    select encode(sha256(convert_to(m.endpoint, 'UTF8')), 'hex'), m.bacia, m.nivel, m.previsao, split_part(m.endpoint, '/', 3), m.criado
    from public.monitora_push m order by m.bacia, m.criado;
end $$;

create or replace function public.monitora_admin_remover(p_id text, p_bacia text)
returns integer language plpgsql security definer set search_path = '' as $$
declare n integer;
begin
  if not public.monitora_eh_admin() then raise exception 'não autorizado'; end if;
  delete from public.monitora_push where bacia = p_bacia and encode(sha256(convert_to(endpoint, 'UTF8')), 'hex') = p_id;
  get diagnostics n = row_count;
  return n;
end $$;

-- pincel "Até onde a água chegou": grava e apaga vários trechos de uma vez (agora pelo login, sem senha)
-- p_salvar: [{"nome", "cm", "aproximado"?, "obs"?, "lat"?, "lon"?, "linhas"?, "area"?}, ...]; p_apagar: nomes
create or replace function public.monitora_ruas_lote(p_bacia text, p_salvar jsonb, p_apagar text[])
returns integer language plpgsql security definer set search_path = '' as $$
declare n integer;
begin
  if not public.monitora_eh_admin() then raise exception 'não autorizado'; end if;
  if jsonb_typeof(p_salvar) <> 'array' or jsonb_array_length(p_salvar) > 1000 or coalesce(array_length(p_apagar, 1), 0) > 1000 then
    raise exception 'lote inválido';
  end if;
  delete from public.monitora_ruas where bacia = p_bacia and nome = any(coalesce(p_apagar, '{}'));
  insert into public.monitora_ruas (bacia, nome, cm, aproximado, obs, lat, lon, linhas, area, ativo, atualizado_em)
  select p_bacia, trim(x->>'nome'), (x->>'cm')::real, coalesce((x->>'aproximado')::boolean, false), nullif(trim(x->>'obs'), ''),
         (x->>'lat')::double precision, (x->>'lon')::double precision, x->'linhas', x->'area', true, now()
  from jsonb_array_elements(p_salvar) x
  on conflict (bacia, nome) do update set cm = excluded.cm, aproximado = excluded.aproximado, obs = excluded.obs,
    lat = excluded.lat, lon = excluded.lon, linhas = excluded.linhas, area = excluded.area, ativo = true, atualizado_em = now();
  select count(*) into n from public.monitora_ruas where bacia = p_bacia;
  if n > 3000 then raise exception 'trechos demais'; end if;
  return n;
end $$;

revoke execute on function public.monitora_eh_admin(), public.monitora_admin_inscritos(),
  public.monitora_admin_remover(text, text), public.monitora_ruas_lote(text, jsonb, text[]) from public;
grant execute on function public.monitora_eh_admin(), public.monitora_admin_inscritos(),
  public.monitora_admin_remover(text, text), public.monitora_ruas_lote(text, jsonb, text[]) to anon, authenticated;
-- (anon pode chamar monitora_eh_admin e recebe false; as outras recusam quem não é o administrador)

-- ---------------------------------------------------------------- PARTE 2
-- previsões gravadas pelo robô: só o administrador logado lê (antes, qualquer um com a chave pública do site)
-- faltou: régua que deixou de fora a linha rio acima ou a cascata na última previsão; versoes: partes do modelo em
-- uso; vigia: o último problema achado por monitora_vigiar (monitora_vigia.sql), igual em todas as linhas
drop function if exists public.monitora_previsoes_resumo();
create or replace function public.monitora_previsoes_resumo()
returns table (bacia text, ultima_feita timestamptz, ultima_leitura timestamptz, nivel_cm real, nas_24h bigint, total bigint,
               faltou jsonb, versoes jsonb, vigia text)
language sql stable security definer set search_path = '' as $$
  select p.bacia, max(p.feita_em), max(p.leitura_em),
         (array_agg(p.nivel_cm order by p.leitura_em desc))[1],
         count(*) filter (where p.leitura_em > now() - interval '24 hours'), count(*),
         (array_agg(p.dados->'faltou' order by p.leitura_em desc))[1],
         (array_agg(p.dados->'versoes' order by p.leitura_em desc))[1],
         (select v.problema from public.monitora_vigia v where v.chave = 'robo')
  from public.monitora_previsao p where public.monitora_eh_admin() group by p.bacia order by p.bacia;
$$;

create or replace function public.monitora_previsoes_linhas(p_bacia text, p_desde timestamptz)
returns table (leitura_em timestamptz, nivel_cm real, linha jsonb)
language sql stable security definer set search_path = '' as $$
  select p.leitura_em, p.nivel_cm, p.dados->'linha'
  from public.monitora_previsao p
  where public.monitora_eh_admin() and p.bacia = p_bacia and p.leitura_em >= greatest(p_desde, now() - interval '60 days')
  order by p.leitura_em limit 5000;
$$;

revoke execute on function public.monitora_previsoes_resumo(), public.monitora_previsoes_linhas(text, timestamptz) from public, anon;
grant execute on function public.monitora_previsoes_resumo(), public.monitora_previsoes_linhas(text, timestamptz) to authenticated;

-- senha antiga da /admin e as funções que dependiam dela
drop function if exists public.monitora_ruas_lote(text, text, jsonb, text[]);
drop function if exists public.monitora_ruas_salvar(text, text, text, real, boolean, text, double precision, double precision, jsonb, jsonb, boolean, text);
drop function if exists public.monitora_ruas_apagar(text, text, text);
drop function if exists public.monitora_admin_ok(text);
drop table if exists public.monitora_admin;

notify pgrst, 'reload schema';
