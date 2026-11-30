-- Monitor dos Rios: leitura pública da última previsão gravada pelo robô, para o painel mostrar um resumo
-- enquanto calcula a previsão ao vivo. Projeto Supabase "estoura"; só cria objetos com prefixo monitora_.
-- A tabela monitora_previsao continua fechada: sai só o resumo (dados->'resumo') mais recente de uma bacia, e só
-- se foi gravada há menos de 90 min sobre uma leitura de menos de 3 h (previsão velha em cheia engana).

create or replace function public.monitora_ultima_previsao(p_bacia text)
returns json language sql stable security definer set search_path = '' as $$
  select json_build_object('leitura_em', leitura_em, 'feita_em', feita_em, 'nivel_cm', nivel_cm, 'resumo', dados->'resumo')
  from public.monitora_previsao
  where bacia = p_bacia and jsonb_typeof(dados->'resumo') = 'object' and leitura_em > now() - interval '3 hours' and feita_em > now() - interval '90 minutes'
  order by leitura_em desc limit 1;
$$;

revoke execute on function public.monitora_ultima_previsao(text) from public;
grant execute on function public.monitora_ultima_previsao(text) to anon, authenticated;
