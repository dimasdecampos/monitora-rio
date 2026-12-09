-- Monitor dos Rios: vigia do robô de avisos, rodando no próprio Supabase (projeto estoura).
--
-- Por quê: de 04 a 09/12/2026 o disparo pelo Supabase respondeu 400 e o robô rodou só pelo agendamento do GitHub
-- (1 ou 2 vezes por dia). Ninguém percebeu por 5 dias, e as previsões desses dias (quando o Paraitinga passou do
-- alerta) não foram gravadas. O vigia roda aqui, não no GitHub, para avisar justamente quando o GitHub não roda.
--
-- A cada 15 min confere:
--   1) o disparo: das chamadas ao GitHub da última hora, nenhuma deu certo (3 ou mais respondidas, nenhuma 2xx);
--   2) as previsões: alguma bacia sem previsão gravada há mais de 2 h (com o rio calmo o robô grava uma por hora).
-- Se achar problema, avisa no tópico ntfy <NTFY_TOPIC>-admin (o mesmo dos lembretes, que só o dono assina);
-- repete a cada 12 h enquanto durar e avisa quando voltar ao normal.
--
-- Rodar depois de monitora_disparo.sql (que cria monitora_disparo_log). Pode rodar de novo sem problema.
-- Ligar: numa consulta separada, select vault.create_secret('<o mesmo valor do segredo NTFY_TOPIC do GitHub>', 'monitora_ntfy_topico');
-- Sem esse segredo o vigia confere mas não avisa. Testar na mão: select public.monitora_vigiar();  (devolve o que achou)

create table if not exists public.monitora_vigia (
  chave text primary key, problema text, avisado_em timestamptz);
alter table public.monitora_vigia enable row level security;
revoke all on public.monitora_vigia from public, anon, authenticated;

create or replace function public.monitora_vigiar()
returns text language plpgsql security definer set search_path = '' as $$
declare
  v_topico text; v_prob text[] := '{}'; v_msg text; v_n int; v_ok int; v_status text; r record;
  v_ant public.monitora_vigia%rowtype; v_tinha boolean;
begin
  delete from public.monitora_disparo_log where criado < now() - interval '2 days';

  -- 1) disparo do robô de avisos
  select count(*), count(*) filter (where h.status_code between 200 and 299),
         string_agg(distinct coalesce(h.status_code::text, left(h.error_msg, 60)), ', ')
    into v_n, v_ok, v_status
    from public.monitora_disparo_log d join net._http_response h on h.id = d.id
   where d.workflow = 'alertas.yml' and d.criado > now() - interval '1 hour';
  if v_n >= 3 and v_ok = 0 then
    v_prob := v_prob || ('Disparo do robô falhando: o GitHub respondeu ' || v_status || ' nas chamadas da última hora.');
  end if;

  -- 2) previsões gravadas
  for r in select p.bacia, max(p.feita_em) ult from public.monitora_previsao p group by p.bacia order by p.bacia loop
    if r.ult < now() - interval '2 hours' then
      v_prob := v_prob || (initcap(r.bacia) || ': nenhuma previsão gravada desde ' ||
                           to_char(r.ult at time zone 'America/Sao_Paulo', 'DD/MM "às" HH24:MI') || '.');
    end if;
  end loop;
  v_msg := nullif(array_to_string(v_prob, E'\n'), '');

  select * into v_ant from public.monitora_vigia where chave = 'robo';
  v_tinha := found and v_ant.problema is not null;
  select btrim(decrypted_secret, E' \t\r\n') into v_topico from vault.decrypted_secrets where name = 'monitora_ntfy_topico' limit 1;
  if v_topico is null then
    return coalesce(v_msg, 'ok') || ' (sem o segredo monitora_ntfy_topico: não avisou)';
  end if;

  if v_msg is not null and (not v_tinha or v_ant.avisado_em < now() - interval '12 hours') then
    perform net.http_post(url := 'https://ntfy.sh/',
      body := jsonb_build_object('topic', v_topico || '-admin', 'title', 'Monitor dos Rios: robô com problema',
                                 'message', v_msg || E'\nVeja /admin e o README (Atualização automática).',
                                 'priority', 4, 'tags', jsonb_build_array('warning')),
      headers := '{"Content-Type": "application/json"}'::jsonb, timeout_milliseconds := 10000);
    insert into public.monitora_vigia (chave, problema, avisado_em) values ('robo', v_msg, now())
      on conflict (chave) do update set problema = excluded.problema, avisado_em = excluded.avisado_em;
  elsif v_msg is null and v_tinha then
    perform net.http_post(url := 'https://ntfy.sh/',
      body := jsonb_build_object('topic', v_topico || '-admin', 'title', 'Monitor dos Rios: robô normal de novo',
                                 'message', 'O disparo e a gravação das previsões voltaram ao normal.', 'tags', jsonb_build_array('white_check_mark')),
      headers := '{"Content-Type": "application/json"}'::jsonb, timeout_milliseconds := 10000);
    update public.monitora_vigia set problema = null, avisado_em = now() where chave = 'robo';
  end if;
  return coalesce(v_msg, 'ok');
end;
$$;
revoke all on function public.monitora_vigiar() from public, anon, authenticated;

select cron.schedule('monitora-vigia', '*/15 * * * *', $$select public.monitora_vigiar()$$);
