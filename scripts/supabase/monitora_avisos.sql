-- Monitor dos Rios: os últimos avisos de cheia que o robô mandou, para a página /<bacia>/avisos.html
-- (quem publica no Instagram segue essa página). Projeto Supabase "estoura"; só cria objetos com prefixo monitora_.
-- A tabela fica fechada: só o robô grava (senha monitora_autorizado) e a leitura sai pela função abaixo.
-- Precisa do monitora_push.sql já aplicado.

create table if not exists public.monitora_aviso (
  id bigint generated always as identity primary key,
  bacia text not null,
  nivel text not null,
  texto text not null,
  criado_em timestamptz not null default now()
);
alter table public.monitora_aviso enable row level security;
revoke all on public.monitora_aviso from anon, authenticated;

create or replace function public.monitora_registrar_aviso(p_token text, p_bacia text, p_nivel text, p_texto text)
returns void language plpgsql security definer set search_path = '' as $$
begin
  if not public.monitora_autorizado(p_token) then raise exception 'não autorizado'; end if;
  insert into public.monitora_aviso (bacia, nivel, texto) values (p_bacia, p_nivel, left(p_texto, 2000));
end $$;

create or replace function public.monitora_avisos(p_bacia text)
returns table (id bigint, nivel text, texto text, criado_em timestamptz) language sql stable security definer set search_path = '' as $$
  select a.id, a.nivel, a.texto, a.criado_em from public.monitora_aviso a where a.bacia = p_bacia order by a.id desc limit 10;
$$;

revoke execute on function public.monitora_registrar_aviso(text, text, text, text), public.monitora_avisos(text) from public;
grant execute on function public.monitora_registrar_aviso(text, text, text, text), public.monitora_avisos(text) to anon, authenticated;
