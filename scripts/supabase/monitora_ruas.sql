-- Monitor dos Rios: ruas que alagam e com que nível, editáveis na página /admin. Rodar uma vez no Supabase "estoura".
-- Pode rodar de novo sem problema.
--
-- O mapa "O que alaga" do painel lê monitora_ruas_listar (aberta, só leitura); sem resposta, usa o impactos.json da bacia.
-- Gravar (monitora_ruas_lote) é só para o administrador logado na /admin: veja monitora_admin_login.sql.

create table if not exists public.monitora_ruas (
  bacia text not null check (bacia ~ '^[a-z0-9-]{1,40}$'),
  nome text not null check (length(nome) between 2 and 120),
  cm real not null check (cm between 0 and 2000),          -- nível na régua principal em que começa a alagar
  aproximado boolean not null default false,
  obs text check (length(obs) <= 500),
  lat double precision, lon double precision,              -- ponto (lugar sem traçado, ou onde abrir o balão)
  linhas jsonb,                                            -- [[[lat, lon], ...], ...] (ruas, do OpenStreetMap)
  area jsonb,                                              -- [[lat, lon], ...] (praça)
  ativo boolean not null default true,
  atualizado_em timestamptz not null default now(),
  primary key (bacia, nome),
  check (pg_column_size(linhas) <= 60000 and pg_column_size(area) <= 20000)
);
alter table public.monitora_ruas enable row level security;     -- sem políticas: acesso só pelas funções

create or replace function public.monitora_ruas_listar(p_bacia text)
returns table (nome text, cm real, aproximado boolean, obs text, lat double precision, lon double precision,
               linhas jsonb, area jsonb, ativo boolean, atualizado_em timestamptz)
language sql stable security definer set search_path = '' as $$
  select r.nome, r.cm, r.aproximado, r.obs, r.lat, r.lon, r.linhas, r.area, r.ativo, r.atualizado_em
  from public.monitora_ruas r where r.bacia = p_bacia order by r.cm, r.nome;
$$;

revoke all on public.monitora_ruas from anon, authenticated;
revoke execute on function public.monitora_ruas_listar(text) from public;
grant execute on function public.monitora_ruas_listar(text) to anon, authenticated;
notify pgrst, 'reload schema';
