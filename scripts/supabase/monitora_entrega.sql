-- Monitor dos Rios: confirmação de entrega dos avisos (Web Push), teste por aparelho e troca de inscrição.
-- Só acrescenta (colunas, tabelas e funções monitora_*); não muda o que já existe em monitora_push.sql.
--
-- Como funciona:
--  * o robô (scripts/alertas.py) abre um "envio" antes de mandar um aviso e, no fim, diz para quais aparelhos
--    o Google/Apple aceitou a entrega (monitora_envio_inicio / monitora_envio_fim);
--  * cada celular, ao mostrar a notificação, confirma que ela apareceu (public/sw.js → monitora_confirmar);
--  * o painel pede um aviso de teste (monitora_pedir_teste), que o robô manda na rodada seguinte (≤ 10 min)
--    pelo mesmo caminho dos avisos de cheia (monitora_testes_pegar);
--  * quando o navegador troca a inscrição sozinho, o service worker passa os avisos para a nova (monitora_trocar);
--  * o painel confere a cada visita se o aparelho segue inscrito e quando recebeu o último aviso (monitora_aparelho).

alter table public.monitora_push
  add column if not exists ultimo_envio    timestamptz,   -- último aviso aceito pelo Google/Apple para este aparelho
  add column if not exists ultimo_recebido timestamptz,   -- último aviso que o aparelho confirmou ter mostrado
  add column if not exists teste_pedido    timestamptz,   -- pedido de teste feito no painel
  add column if not exists teste_enviado   timestamptz,   -- robô pegou o pedido e mandou
  add column if not exists teste_recebido  timestamptz;   -- aparelho confirmou o teste

create table if not exists public.monitora_envio (
  id       uuid primary key,
  bacia    text not null,
  titulo   text not null,
  teste    boolean not null default false,
  enviados int,                                -- aceitos pelo Google/Apple (null: o robô ainda não terminou)
  criado   timestamptz not null default now()
);
comment on table public.monitora_envio is 'Monitor dos Rios: cada aviso mandado por Web Push (para contar quantos aparelhos mostraram).';
create table if not exists public.monitora_recebido (
  envio    uuid not null references public.monitora_envio(id) on delete cascade,
  aparelho text not null,                      -- sha256 do endereço do aparelho (não guarda o endereço)
  quando   timestamptz not null default now(),
  primary key (envio, aparelho)
);
comment on table public.monitora_recebido is 'Monitor dos Rios: aparelhos que confirmaram ter mostrado cada aviso.';
alter table public.monitora_envio enable row level security;
alter table public.monitora_recebido enable row level security;
revoke all on public.monitora_envio, public.monitora_recebido from anon, authenticated;

-- ---- robô ----
create or replace function public.monitora_envio_inicio(p_token text, p_id uuid, p_bacia text, p_titulo text, p_teste boolean default false)
returns void language plpgsql security definer set search_path = '' as $$
begin
  if not public.monitora_autorizado(p_token) then raise exception 'não autorizado'; end if;
  insert into public.monitora_envio (id, bacia, titulo, teste) values (p_id, p_bacia, left(p_titulo, 200), coalesce(p_teste, false))
  on conflict (id) do nothing;
  delete from public.monitora_envio where criado < now() - interval '180 days';
end $$;

create or replace function public.monitora_envio_fim(p_token text, p_id uuid, p_endpoints text[])
returns void language plpgsql security definer set search_path = '' as $$
declare e public.monitora_envio;
begin
  if not public.monitora_autorizado(p_token) then raise exception 'não autorizado'; end if;
  update public.monitora_envio set enviados = coalesce(cardinality(p_endpoints), 0) where id = p_id returning * into e;
  if e.id is null then return; end if;
  update public.monitora_push set ultimo_envio = now(), teste_enviado = case when e.teste then now() else teste_enviado end
  where bacia = e.bacia and endpoint = any(p_endpoints);
end $$;

-- pedidos de teste ainda não atendidos (de até 1 dia); marca como pegos para não mandar duas vezes
create or replace function public.monitora_testes_pegar(p_token text)
returns table (endpoint text, p256dh text, auth text, bacia text) language plpgsql security definer set search_path = '' as $$
begin
  if not public.monitora_autorizado(p_token) then raise exception 'não autorizado'; end if;
  return query
    update public.monitora_push m set teste_enviado = now()
    where m.teste_pedido > now() - interval '1 day' and (m.teste_enviado is null or m.teste_enviado < m.teste_pedido)
    returning m.endpoint, m.p256dh, m.auth, m.bacia;
end $$;

-- ---- celular (chave pública; o endereço do aparelho só o próprio aparelho conhece) ----
create or replace function public.monitora_confirmar(p_envio uuid, p_endpoint text)
returns void language plpgsql security definer set search_path = '' as $$
declare e public.monitora_envio;
begin
  select * into e from public.monitora_envio where id = p_envio and criado > now() - interval '2 days';
  if e.id is null or not exists (select 1 from public.monitora_push where endpoint = p_endpoint and bacia = e.bacia) then return; end if;
  insert into public.monitora_recebido (envio, aparelho) values (p_envio, encode(sha256(convert_to(p_endpoint, 'UTF8')), 'hex'))
  on conflict do nothing;
  update public.monitora_push set ultimo_recebido = now(), teste_recebido = case when e.teste then now() else teste_recebido end
  where endpoint = p_endpoint and bacia = e.bacia;
end $$;

-- um teste a cada 10 min por aparelho; devolve a hora do pedido
create or replace function public.monitora_pedir_teste(p_endpoint text, p_bacia text)
returns timestamptz language plpgsql security definer set search_path = '' as $$
declare t timestamptz;
begin
  select teste_pedido into t from public.monitora_push where endpoint = p_endpoint and bacia = p_bacia;
  if not found then raise exception 'aparelho não inscrito'; end if;
  if t > now() - interval '10 minutes' then return t; end if;
  update public.monitora_push set teste_pedido = now() where endpoint = p_endpoint and bacia = p_bacia;
  return now();
end $$;

create or replace function public.monitora_aparelho(p_endpoint text, p_bacia text)
returns table (nivel text, ultimo_envio timestamptz, ultimo_recebido timestamptz,
               teste_pedido timestamptz, teste_enviado timestamptz, teste_recebido timestamptz)
language sql stable security definer set search_path = '' as $$
  select m.nivel, m.ultimo_envio, m.ultimo_recebido, m.teste_pedido, m.teste_enviado, m.teste_recebido
  from public.monitora_push m where m.endpoint = p_endpoint and m.bacia = p_bacia;
$$;

-- o navegador trocou a inscrição: os avisos (de todos os rios) passam para a nova, com as mesmas escolhas
create or replace function public.monitora_trocar(p_antigo text, p_novo text, p_p256dh text, p_auth text)
returns integer language plpgsql security definer set search_path = '' as $$
declare n integer;
begin
  if p_novo !~ '^https://[A-Za-z0-9.-]+/' or length(p_novo) > 1000
     or coalesce(length(p_p256dh), 0) not between 20 and 200 or coalesce(length(p_auth), 0) not between 8 and 100 then
    raise exception 'inscrição inválida';
  end if;
  if p_antigo = p_novo then return 0; end if;
  insert into public.monitora_push (endpoint, p256dh, auth, bacia, nivel, previsao, origem, criado)
    select p_novo, p_p256dh, p_auth, m.bacia, m.nivel, m.previsao, m.origem, m.criado from public.monitora_push m where m.endpoint = p_antigo
  on conflict (endpoint, bacia) do update set p256dh = excluded.p256dh, auth = excluded.auth;
  get diagnostics n = row_count;
  delete from public.monitora_push where endpoint = p_antigo;
  return n;
end $$;

-- ---- /admin ----
drop function if exists public.monitora_admin_inscritos();
create function public.monitora_admin_inscritos()
returns table (id text, bacia text, nivel text, previsao boolean, servico text, criado timestamptz, origem text,
               ultimo_envio timestamptz, ultimo_recebido timestamptz)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not public.monitora_eh_admin() then raise exception 'não autorizado'; end if;
  return query
    select encode(sha256(convert_to(m.endpoint, 'UTF8')), 'hex'), m.bacia, m.nivel, m.previsao, split_part(m.endpoint, '/', 3), m.criado, m.origem,
           m.ultimo_envio, m.ultimo_recebido
    from public.monitora_push m order by m.bacia, m.criado;
end $$;

-- últimos avisos mandados e quantos aparelhos mostraram cada um
create or replace function public.monitora_admin_envios()
returns table (bacia text, titulo text, teste boolean, criado timestamptz, enviados int, recebidos bigint)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not public.monitora_eh_admin() then raise exception 'não autorizado'; end if;
  return query
    select e.bacia, e.titulo, e.teste, e.criado, e.enviados, (select count(*) from public.monitora_recebido r where r.envio = e.id)
    from public.monitora_envio e order by e.criado desc limit 15;
end $$;

revoke execute on function public.monitora_envio_inicio(text, uuid, text, text, boolean), public.monitora_envio_fim(text, uuid, text[]),
  public.monitora_testes_pegar(text), public.monitora_confirmar(uuid, text), public.monitora_pedir_teste(text, text),
  public.monitora_aparelho(text, text), public.monitora_trocar(text, text, text, text),
  public.monitora_admin_inscritos(), public.monitora_admin_envios() from public;
grant execute on function public.monitora_envio_inicio(text, uuid, text, text, boolean), public.monitora_envio_fim(text, uuid, text[]),
  public.monitora_testes_pegar(text), public.monitora_confirmar(uuid, text), public.monitora_pedir_teste(text, text),
  public.monitora_aparelho(text, text), public.monitora_trocar(text, text, text, text) to anon, authenticated;
grant execute on function public.monitora_admin_inscritos(), public.monitora_admin_envios() to anon, authenticated;   -- as duas conferem monitora_eh_admin()
