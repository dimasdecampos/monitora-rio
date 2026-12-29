"""Avisos de cheia por app ntfy, Telegram e WhatsApp, para todas as bacias (roda no GitHub Actions a cada ~10 min).

Avisa, em cada bacia, quando:
  - a régua principal passa para uma cota mais alta (e quando baixa de cota ou volta ao normal);
  - a água sobe rápido numa régua rio acima (≥ 20 cm em 3 h), com o tempo de chegada à cidade;
  - o afluente de "represamento" está cheio junto com o rio alto (se a bacia tiver);
  - a previsão dá 30% ou mais de chance de chegar à próxima cota em 48 h (se a bacia tiver modelo);
    ou, com a cidade abaixo da atenção, a régua do gatilho rio acima sobe muito (config previsao.gatilho);
  - a régua principal para de transmitir (repete a cada 24 h, ou 6 h se o rio estava em cota) e quando volta.
Cada tipo de aviso se repete no máximo a cada 6–12 h.
No Web Push, cada aparelho escolhe a partir de que cota quer ser avisado; sem escolha, vale "alerta" (padrão).
Quem escolhe "atenção" recebe também a subida rio acima e a descida; quem escolhe uma cota mais alta recebe só o aviso
de que o rio chegou a ela (ou passou), o de que baixou dela e o de represamento (a partir do alerta). Régua sem dados
e "voltou a transmitir" nunca vão aos celulares. A previsão (chance de chegar a uma cota, previsão do pico) é experimental: só vai a quem
ligou a opção "avisos de previsão" no painel, e só sobre cotas do nível que escolheu para cima. O ntfy, o Telegram
e o WhatsApp (canais do dono) recebem tudo, inclusive os avisos de régua sem dados.

Variáveis de ambiente:
  NTFY_TOPIC                      prefixo dos tópicos do app ntfy: cada bacia avisa em <NTFY_TOPIC>-<bacia>
  VAPID_PRIVATE_KEY, MONITORA_PUSH_TOKEN, VAPID_CONTATO (opcional)
                                  notificação no app/painel (Web Push): chave VAPID (PEM) e senha do robô no Supabase;
                                  cada rodada também manda os testes pedidos no painel, e cada celular confirma o que
                                  mostrou (scripts/supabase/monitora_entrega.sql)
  TELEGRAM_TOKEN                  bot do Telegram; o canal de cada bacia fica em config.json → avisos.telegram_chat
  CALLMEBOT_PHONE, CALLMEBOT_KEY  WhatsApp pessoal via CallMeBot (número com DDI, ex. +5512999999999)
  HEALTHCHECK_URL                 endereço de ping do healthchecks.io (vigia: avisa por e-mail se o robô parar)
  TESTE=1                         envia já uma mensagem de teste com o nível atual de cada bacia
  ESTADO                          pasta onde guarda o que já foi avisado (padrão .alertas/)
Sem nenhum canal configurado, só mostra as mensagens (modo de teste).

Uso: python scripts/alertas.py [--bacia paraitinga]
"""
import argparse, hashlib, html, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comum  # noqa: E402

SITE = "https://rio.slparaitinga.com/"
SIBH = "https://cth.daee.sp.gov.br/sibh/api/v2/measurements"
BRT = timezone(timedelta(hours=-3))
COTAS = [("extravasamento", "Transbordamento"), ("emergencia", "Emergência"), ("alerta", "Alerta"), ("atencao", "Atenção")]
ORDEM_NIVEL = [k for k, _ in reversed(COTAS)]   # da mais baixa para a mais alta
PASTA_ESTADO = Path(os.environ.get("ESTADO", comum.RAIZ / ".alertas"))
# inscrições do Web Push (públicas por natureza: a tabela só é lida com MONITORA_PUSH_TOKEN)
SUPABASE = "https://smlhkifwlbqsvfsixkvo.supabase.co"
SUPABASE_CHAVE = "sb_publishable_FvMdZ86fu1QYZ1HLEfMmwg_awn-6rhu"


def br(cm):
    """cm -> "2,75" (metros, vírgula decimal)"""
    return f"{cm / 100:.2f}".replace(".", ",")


def obter(url, esperas=(20, 20, 45)):
    """JSON da url, ou None. Uma tentativa por item de `esperas` (limite em s); a última espera mais, para a fonte lenta."""
    for n, espera in enumerate(esperas):
        ini = time.monotonic()
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "monitor-rios"}), timeout=espera))
        except Exception as e:
            print(f"erro {urllib.parse.urlsplit(url).hostname} (tentativa {n + 1} de {len(esperas)}, {time.monotonic() - ini:.0f} s): {e}", flush=True)
            if n + 1 < len(esperas): time.sleep(5 * (n + 1))
    return None


def limpar(serie):
    """descarta salto > 3 m em até 6 h (régua voltando de falha com valor travado)"""
    limpo = []
    for t, v in sorted(serie):
        if limpo and abs(v - limpo[-1][1]) > 300 and (t - limpo[-1][0]) <= timedelta(hours=6): continue
        limpo.append((t, v))
    return limpo


def leituras_sibh(ests, horas=14):
    out = {e["codigo"]: [] for e in ests}
    if not ests: return out
    fim = datetime.now(timezone.utc) + timedelta(hours=1); ini = fim - timedelta(hours=horas + 1)
    por_id = {e["id_nivel"]: e["codigo"] for e in ests}
    ids = list(por_id)
    for k in range(0, len(ids), 10):   # a API aceita no máximo 10 estações por chamada
        q = "&".join(f"station_prefix_ids[]={i}" for i in ids[k:k + 10])
        d = obter(f"{SIBH}?{q}&start_date={ini:%Y-%m-%dT%H:%M}&end_date={fim:%Y-%m-%dT%H:%M}")
        for m in (d or {}).get("measurements", []):
            c = por_id.get(str(m["station_prefix_id"]))
            if m["value"] is None or c is None: continue
            t = datetime.strptime(m["date"], "%Y/%m/%d %H:%M").replace(tzinfo=timezone.utc)
            out[c].append((t, float(m["value"])))
    return {c: limpar(s) for c, s in out.items()}


def chuva_pluviometro(est):
    """Chuva medida (mm) nas últimas 6, 12, 24 e 72 h no pluviômetro da SP Águas, contada como no treino
    (scripts/modelo_cheias/passarela.py) e no painel: da hora cheia de h horas atrás até agora.
    None se o pluviômetro estiver atrasado ou com falhas (aí a previsão usa o modelo sem ele)."""
    if not est or est.get("fonte") != "spaguas" or not est.get("id_chuva"): return None
    agora = datetime.now(timezone.utc); ini = agora - timedelta(hours=74)
    d = obter(f"{SIBH}?station_prefix_ids[]={est['id_chuva']}&start_date={ini:%Y-%m-%dT%H:%M}&end_date={agora + timedelta(hours=1):%Y-%m-%dT%H:%M}")
    ls = [(datetime.strptime(m["date"], "%Y/%m/%d %H:%M").replace(tzinfo=timezone.utc), float(m["value"]))
          for m in (d or {}).get("measurements", []) if m["value"] is not None and 0 <= float(m["value"]) <= 50]
    if not ls or agora - max(t for t, _ in ls) > timedelta(hours=2): return None
    hora = agora.replace(minute=0, second=0, microsecond=0)
    def soma(h):
        ini = hora - timedelta(hours=h); js = [v for t, v in ls if t >= ini]
        return sum(js) if len(js) >= 0.8 * (agora - ini).total_seconds() / 600 else None   # leitura a cada 10 min
    v = {f"l{h}": soma(h) for h in (6, 12, 24, 72)}
    return v if all(x is not None for x in v.values()) else None


def leituras_ana(codigo, horas=14):
    hoje = datetime.now(BRT).date()
    try:
        ls = comum.buscar_ana(codigo, hoje - timedelta(days=math.ceil(horas / 24)), hoje + timedelta(days=1))
    except Exception as e:
        print(f"erro ANA {codigo}: {e}", flush=True); return []
    serie = [(datetime.fromisoformat(l["t"]).replace(tzinfo=BRT).astimezone(timezone.utc), l["nivel"]) for l in ls if l["nivel"] is not None and l["nivel"] >= 0]
    corte = datetime.now(timezone.utc) - timedelta(hours=horas + 1)
    return limpar([x for x in serie if x[0] >= corte])


def variacao(serie, horas):
    if not serie: return None
    t1, v1 = serie[-1]
    erro = lambda x: abs((t1 - x[0]).total_seconds() - horas * 3600)
    t0, v0 = min(serie, key=erro)   # a leitura mais perto de `horas` atrás, com folga de meia hora
    return v1 - v0 if erro((t0, v0)) <= 1800 else None


def pico_recente(serie, volta=20):
    """Pico da subida atual (ou da última) e o instante em que ela começou: (t, cm), t_vale. Só conta como outra subida
    quando o rio baixa `volta` cm de um pico e volta a subir `volta` cm; assim um pico fica o mesmo entre uma rodada e outra."""
    vale = pico = fundo = serie[0]
    for l in serie[1:]:
        if pico[1] - fundo[1] >= volta and l[1] - fundo[1] >= volta: vale, pico, fundo = fundo, l, l
        elif l[1] > pico[1]: pico = fundo = l
        elif l[1] < fundo[1]: fundo = l
    return pico, vale[0]


def cota_de(cm, cotas):
    return next(((k, n, cotas[k]) for k, n in COTAS if k in cotas and cm >= cotas[k]), None)


# tempo junto com a chuva (mesma consulta): só é gravado com a previsão, para testar depois se ajuda o modelo
ATM = ("temperature_2m", "relative_humidity_2m", "pressure_msl", "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m", "cloud_cover")


def resumo_atm(d, i):
    """Tempo na bacia (média dos pontos): a hora atual, as últimas 24 h e as próximas 48 h. None se faltar."""
    try:
        h = [p["hourly"] for p in d]
        def media(k, j):
            v = [x[k][j] for x in h if x.get(k) and x[k][j] is not None]
            return sum(v) / len(v) if v else None
        def serie(k, a, b): return [m for m in (media(k, j) for j in range(max(0, a), min(b, len(h[0][k])))) if m is not None]
        def direcao(j):   # média vetorial dos pontos (graus de onde o vento vem)
            v = [(x["wind_speed_10m"][j], x["wind_direction_10m"][j]) for x in h
                 if x.get("wind_direction_10m") and x["wind_speed_10m"][j] is not None and x["wind_direction_10m"][j] is not None]
            if not v: return None
            sx = sum(f * math.sin(math.radians(g)) for f, g in v); cx = sum(f * math.cos(math.radians(g)) for f, g in v)
            return round(math.degrees(math.atan2(sx, cx)) % 360) if sx or cx else None
        r = lambda x, n=1: round(x, n) if x is not None else None
        agora = {"temp": r(media("temperature_2m", i)), "umid": r(media("relative_humidity_2m", i), 0),
                 "pressao": r(media("pressure_msl", i)), "vento": r(media("wind_speed_10m", i)), "vento_dir": direcao(i),
                 "rajada": r(media("wind_gusts_10m", i)), "nuvens": r(media("cloud_cover", i), 0)}
        def janela(a, b):
            t, u, ps = serie("temperature_2m", a, b), serie("relative_humidity_2m", a, b), serie("pressure_msl", a, b)
            ve, ra = serie("wind_speed_10m", a, b), serie("wind_gusts_10m", a, b)
            return {"temp_min": r(min(t)) if t else None, "temp_max": r(max(t)) if t else None,
                    "umid_media": r(sum(u) / len(u), 0) if u else None,
                    "pressao_var": r(ps[-1] - ps[0]) + 0.0 if len(ps) > 1 else None,   # queda de pressão = frente chegando
                    "vento_max": r(max(ve)) if ve else None, "rajada_max": r(max(ra)) if ra else None}
        return {"agora": agora, "ultimas_24h": janela(i - 23, i + 1), "proximas_48h": janela(i + 1, i + 49),
                "unidades": "°C, %, hPa, km/h"}
    except Exception as e:
        print(f"tempo: não deu para resumir ({e})")
        return None


def probabilidade(modelo, ref, rio_acima, pluv=None):
    """Chance (0–1) de a régua principal chegar a cada cota em 48 h — mesmo modelo do painel."""
    pm = modelo["passarela"]; pts = modelo["pontos"]
    base = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
        "latitude": ",".join(str(p["lat"]) for p in pts), "longitude": ",".join(str(p["lon"]) for p in pts),
        "hourly": "precipitation," + ",".join(ATM), "past_days": 31, "forecast_days": 8, "timezone": "America/Sao_Paulo"})
    d = obter(base)
    if not d: return None
    d = d if isinstance(d, list) else [d]
    tempo = d[0]["hourly"]["time"]; media = [sum((p["hourly"]["precipitation"][i] or 0) for p in d) / len(d) for i in range(len(tempo))]
    agora = datetime.now(BRT).strftime("%Y-%m-%dT%H:00")
    i = max(j for j, t in enumerate(tempo) if t <= agora)
    S = lambda a, b: sum(media[max(0, a):max(0, b)])
    p24, p72, api, f48 = S(i - 24, i + 1), S(i - 72, i + 1), S(i - 720, i - 72), S(i + 1, i + 49) * modelo["fator_previsao"]
    dc6, dc12 = variacao(rio_acima, 6), variacao(rio_acima, 12)
    versao = "B" if dc6 is not None and dc12 is not None and rio_acima and (datetime.now(timezone.utc) - rio_acima[-1][0]) < timedelta(hours=2) else "A"
    com_pluv = "P" if versao == "A" else versao + "P"   # A → P, B → BP (pluviômetro rio acima)
    if pluv and f"pesos_{com_pluv}" in pm: versao = com_pluv
    ctx = dict(tempo=tempo, media=media, versao=versao, dc6=dc6, dc12=dc12, p24=p24, p72=p72, api=api, pluv=pluv, atm=resumo_atm(d, i))
    return calculadora(pm, versao, ref, f48, p24, p72, api, dc6, dc12, pluv), f48, ctx


def tendencia_atual(serie, agora=None):
    """Subida (ou descida) atual da régua, em m/h, pela última hora de leituras — igual a tendenciaAtual no painel."""
    agora = agora or datetime.now(timezone.utc)
    t1, v1 = serie[-1]
    if (agora - t1) > timedelta(hours=2): return 0.0
    antes = [(t, v) for t, v in serie if t1 - timedelta(hours=2) <= t <= t1 - timedelta(minutes=50)]
    if not antes: return 0.0
    t0, v0 = antes[-1]
    r = (v1 - v0) / 100 / ((t1 - t0).total_seconds() / 3600)
    return max(-.3, min(.3, r))


def ajuste_reserva(ult, res):
    """Diferença (cm) entre a principal e a reserva convertida na última leitura da principal — igual a ajusteReserva no painel."""
    if not ult or not res: return 0
    t, v = min(res, key=lambda x: abs(x[0] - ult[0]))
    return ult[1] - v if abs(t - ult[0]) <= timedelta(minutes=30) and abs(ult[1] - v) <= 50 else 0


def sem_subir_sem_chuva(vals, pode_subir):
    """Junta prazos vizinhos (média) quando a curva sobe sem chuva entre eles — igual a semSubirSemChuva no painel."""
    blocos = []
    for j, v in enumerate(vals):
        blocos.append([v, 1, j])
        while len(blocos) > 1 and not pode_subir[blocos[-1][2]] and blocos[-1][0] / blocos[-1][1] > blocos[-2][0] / blocos[-2][1]:
            s, n, _ = blocos.pop(); blocos[-1][0] += s; blocos[-1][1] += n
    return [s / n for s, n, _ in blocos for _ in range(n)]


def quando_texto(t):
    """"por volta das 17h", "amanhã por volta das 3h", "no sábado por volta das 8h" (hora de Brasília)."""
    local = (t + timedelta(minutes=30)).astimezone(BRT)
    dias = (local.date() - datetime.now(BRT).date()).days
    dia = "" if dias <= 0 else "amanhã " if dias == 1 else ["na segunda ", "na terça ", "na quarta ", "na quinta ", "na sexta ", "no sábado ", "no domingo "][local.weekday()]
    return f"{dia}por volta das {local.hour}h"


def variaveis_rio_acima(e, r24, rfut):
    """Variáveis da linha pelas réguas rio acima (1 a 24 h) — igual a variaveisRioAcima no painel e a
    variaveis em scripts/modelo_cheias/rio_acima.py. e = {"p", "b", "c"}: nível agora e h horas antes (cm)."""
    p, b, c = e["p"], e["b"], e["c"]
    n = p[0] / 100; db3, db6 = (b[0] - b[3]) / 100, (b[0] - b[6]) / 100; rf = math.log1p(rfut)
    return [1, n, n * n, (p[0] - p[1]) / 100, (p[0] - p[3]) / 100, (p[0] - p[6]) / 100, b[0] / 100, db3, db6, (b[0] - b[12]) / 100,
            max(db3, 0) * n, max(db6, 0) * n, (c[0] - c[6]) / 100, (c[0] - c[12]) / 100, math.log1p(r24), rf, rf * n]


def valor_antes(serie, h):
    """Nível h horas antes da última leitura (a leitura mais perto, até 30 min de diferença) — igual a valorAntes no painel.
    Num buraco de transmissão de até 3 h (leituras com até 4 h entre elas), estima pela reta entre a de antes e a de
    depois: o erro fica em poucos cm, e sem isso a previsão pelas réguas rio acima caía para a só de chuva."""
    alvo = serie[-1][0] - timedelta(hours=h)
    t, v = min(serie, key=lambda x: abs((x[0] - alvo).total_seconds()))
    if abs((t - alvo).total_seconds()) <= 1800: return v
    a = max((x for x in serie if x[0] < alvo), key=lambda x: x[0], default=None)
    b = min((x for x in serie if x[0] > alvo), key=lambda x: x[0], default=None)
    if a is None or b is None or b[0] - a[0] > timedelta(hours=4): return None
    return a[1] + (b[1] - a[1]) * ((alvo - a[0]) / (b[0] - a[0]))


def entradas_rio_acima(pas, barro, cunha, agora=None):
    """Entradas da linha rio acima, ou None se alguma régua estiver sem leitura recente — igual a entradasRioAcima no painel."""
    agora = agora or datetime.now(timezone.utc); e = {}
    for k, s_, hs in (("p", pas, (0, 1, 3, 6)), ("b", barro, (0, 3, 6, 12)), ("c", cunha, (0, 6, 12))):
        if not s_ or agora - s_[-1][0] > timedelta(hours=2): return None
        e[k] = {h: valor_antes(s_, h) for h in hs}
        if any(v is None for v in e[k].values()): return None
    return e


def entradas_cascata(pas, est, barro, jacui, agora=None):
    """Entradas da cascata (níveis de hora em hora), ou None se faltar leitura — igual a entradasCascata no painel."""
    agora = agora or datetime.now(timezone.utc); c = {}
    for k, s_, n in (("P", pas, 3), ("E", est, 6), ("B", barro, 6), ("J", jacui, 12)):
        if not s_ or agora - s_[-1][0] > timedelta(hours=2): return None
        c[k] = [valor_antes(s_, h) for h in range(n + 1)]
        if any(v is None for v in c[k]): return None
    return c


def faltas(pares, agora=None):
    """Por que entradas_rio_acima ou entradas_cascata deram None: uma frase por régua com problema, com as mesmas
    regras delas (leitura de até 2 h atrás e as leituras de h horas antes). pares = [(código, série, horas)]."""
    agora = agora or datetime.now(timezone.utc); out = []
    for cod, s_, hs in pares:
        if not s_: out.append(f"{cod}: sem leituras"); continue
        atraso = (agora - s_[-1][0]).total_seconds() / 3600
        if atraso > 2: out.append(f"{cod}: última leitura há {atraso:.0f} h"); continue
        sem = [h for h in hs if valor_antes(s_, h) is None]
        if sem: out.append(f"{cod}: sem a leitura de {', '.join(map(str, sem))} h antes")
    return out


def versoes_modelo(modelo):
    """Versão de cada parte do modelo em uso, gravada com a previsão para separar o antes e o depois de cada mudança.
    A faixa de rio alto não tem data própria: o resumo do arquivo e o commit do robô mudam com ela."""
    p = modelo.get("passarela") or {}; ra = p.get("rio_acima") or {}
    v = {"chuva": modelo.get("versao"), "passarela": p.get("versao"), "rio_acima": ra.get("versao"),
         "cascata": (ra.get("cascata") or {}).get("versao"),
         "faixa_alto": True if ra and "alto" in ((ra.get("prazos") or [{}])[0].get("faixas") or {}) else None,
         "arquivo": hashlib.sha256(json.dumps(modelo, sort_keys=True).encode()).hexdigest()[:10],
         "commit": os.environ.get("GITHUB_SHA", "")[:7] or None}
    return {k: x for k, x in v.items() if x is not None}


def cascata_rio_acima(m, ca):
    """Variação prevista da Passarela (cm) em 1..24 h pela cascata Barro e Jacuí -> Estrada do Ribeira -> Passarela
    (scripts/modelo_cheias/cascata.py) — igual a cascataRioAcima no painel."""
    H = m["some_em_h"]; s = {k: [v / 100 for v in reversed(ca[k])] for k in "PEBJ"}; t = {k: len(v) - 1 for k, v in s.items()}
    for k in "BJ":
        y0, r = s[k][-1], (s[k][-1] - s[k][-4]) / 3
        s[k] += [y0 + r * m["freio_h"] * (1 - math.exp(-h / m["freio_h"])) for h in range(1, H + 1)]
    def passo(d, de, h):
        D = s[d]; j = t[d] + h; x = D[j]; v = [1, x, x * x, x - D[j - 1], (x - D[j - 3]) / 3]
        for u in de:
            q = t[u] + h + 1 - m["atraso_h"][u]; a = s[u][q]; v += [a, a * a, a - s[u][q - 3]]
        D.append(x + sum(w * y for w, y in zip(m["pesos"][d], v)))
    for h in range(H): passo("E", "BJ", h); passo("P", "E", h)
    return [(v - s["P"][t["P"]]) * 100 for v in s["P"][t["P"] + 1:]]


def pousar(linha, y0, minimo):
    """Perto do mínimo dos últimos 30 dias o rio desce cada vez mais devagar: a linha se deita em vez de ser cortada
    num piso. linha: [(horas, mín, provável, máx)] em metros — mesma conta de pousar no painel."""
    alto = max(0, y0 - minimo); b = -.1 + .15 * min(1, alto / .3); K = max(.05, min(.35, alto - b))
    def deitar(x, base):
        return x if x >= y0 or x >= base + K else max(0, min(y0, base + K * math.exp((x - base - K) / K)))
    out = []
    for h, lo, md, hi in linha:
        md = deitar(md, minimo + b)
        out.append((h, min(md, deitar(lo, minimo - .1)), md, max(hi, md + .25 * min(1, h / 72) * min(1, alto / .6))))
    return out


def trajetoria(modelo, serie, ctx, agora=None):
    """Linha de previsão da régua principal (1 h a 7 dias) — mesma conta de linhaPrevista no painel
    (scripts/testar_previsao.py confere). Devolve [(horas, mín, provável, máx)] em metros, ou None."""
    tr = modelo["passarela"].get("trajetoria")
    if not tr or not serie: return None
    tempo, media, f = ctx["tempo"], ctx["media"], modelo["fator_previsao"]
    t1, H0 = serie[-1]; y0 = H0 / 100
    hora = t1.astimezone(BRT).strftime("%Y-%m-%dT%H:00")
    if hora not in tempo: return None
    i = tempo.index(hora)
    if i < 720: return None
    S = lambda a, b: sum(media[max(0, a):max(0, b)])
    xa, xb, xs, xn = math.log1p(S(i - 24, i + 1)), math.log1p(S(i - 72, i + 1)), S(i - 720, i - 72) / 100, H0 / 100
    dc6 = ctx["dc6"] if "B" in ctx["versao"] and ctx["dc6"] is not None else 0
    # a descida se deita perto do mínimo dos últimos 30 dias (pousar; o painel usa a mesma janela)
    minimo = min(v for t, v in serie if t >= t1 - timedelta(hours=720)) / 100
    hs, lo, md, hi = [], [], [], []
    for pz in tr["prazos"]:
        h = pz["h"]
        if i + h >= len(tempo): break
        ra, rf = math.log1p(S(i + 1, i + h + 1) * f), math.log1p(S(i + h - 23, i + h + 1) * f)
        v = [1, xn, xn * xn, xa, xb, xs, ra, rf, ra * xs, rf * xs, ra * xn, xa * (24 / (h + 24)), max(dc6, 0) / 100 * (24 / (h + 24))]
        p = sum(w * x for w, x in zip(pz["pesos"], v))
        q = next(fx for fx in pz["faixas"] if p <= fx["ate"])["q"]
        hs.append(h); lo.append(y0 + (p + q[1]) / 100); md.append(y0 + (p + q[3]) / 100); hi.append(y0 + (p + q[5]) / 100)
    if not hs: return None
    # com Barro Vermelho e Cunha transmitindo: 1 a 24 h pelas réguas rio acima (scripts/modelo_cheias/rio_acima.py);
    # depois, a linha por chuva, deslocada para continuar de onde a rio acima termina — igual ao painel
    ra, e = modelo["passarela"].get("rio_acima"), ctx.get("ra")
    if ra and e:
        agit = e["p"][0] > 150 or abs(e["p"][0] - e["p"][3]) > 10
        r24 = S(i - 23, i + 1); novos = []
        # rio alto: mistura com a cascata, com peso que cresce com o nível e some com o prazo
        mc, ca = ra.get("cascata"), ctx.get("ca")
        sobe_mc = max(0, min(1, (e["p"][0] - mc["nivel_cm"][0]) / (mc["nivel_cm"][1] - mc["nivel_cm"][0]))) if mc and ca else 0
        casc = cascata_rio_acima(mc, ca) if sobe_mc > 0 else None
        for pz in ra["prazos"]:
            h = pz["h"]
            if i + h >= len(tempo): break
            v = variaveis_rio_acima(e, r24, S(i + 1, i + h + 1) * f)
            p = sum(w * x for w, x in zip(pz["pesos"], v))
            q = next(fx for fx in pz["faixas"]["agitado" if agit else "calmo"] if p <= fx["ate"])["q"]
            if casc and h < mc["some_em_h"]:
                p += sobe_mc * mc["peso"] * min(1, (mc["some_em_h"] - h) / (mc["some_em_h"] - mc["cheio_ate_h"])) * (casc[h - 1] - p)
            # rio alto: faixa própria (scripts/modelo_cheias/faixa_alto.py)
            qf = pz["faixas"]["alto"][0]["q"] if e["p"][0] >= ra.get("alto_cm", 1e9) and "alto" in pz["faixas"] else q
            novos.append([h, y0 + (p + qf[1]) / 100, y0 + (p + q[3]) / 100, y0 + (p + qf[5]) / 100])
        out = [list(x) for x in novos]
        if novos and novos[-1][0] in hs:
            fim = novos[-1]; j24 = hs.index(fim[0]); velho = list(zip(lo, md, hi))
            dv = [fim[1 + c] - velho[j24][c] for c in range(3)]; ant = fim
            for j in range(j24 + 1, len(hs)):
                s_ = math.exp(-(hs[j] - fim[0]) / 36); sobe = S(i + hs[j - 1] + 1, i + hs[j] + 1) * f >= 5
                pt = [hs[j]]
                for c in range(3):
                    x = velho[j][c] + dv[c] * s_
                    pt.append(x if sobe else min(x, ant[1 + c]))
                pt[1] = min(pt[1], pt[2]); pt[3] = max(pt[3], pt[2])
                out.append(pt); ant = pt
        return pousar([(h, min(a, m_), m_, max(b, m_)) for h, a, m_, b in out], y0, minimo)
    pode = [j > 0 and S(i + hs[j - 1] + 1, i + h + 1) * f >= 5 for j, h in enumerate(hs)]
    lo, md, hi = (sem_subir_sem_chuva(c, pode) for c in (lo, md, hi))
    lo = [min(a, b) for a, b in zip(lo, md)]; hi = [max(a, b) for a, b in zip(hi, md)]
    # primeiras horas: continua a tendência atual, freando, e passa aos poucos para o modelo até o 1º prazo
    r, H1 = tendencia_atual(serie, agora), hs[0]
    out = []
    for h in range(1, H1):
        w = (h / H1) ** 2
        lin = lambda c: y0 + (c - y0) * h / H1
        tend = lambda tau: y0 + r * tau * (1 - math.exp(-h / tau))
        m_ = (1 - w) * tend(3) + w * lin(md[0])
        l_ = (1 - w) * min(y0, tend(3)) + w * lin(lo[0])
        h_ = (1 - w) * max(y0, tend(4.5)) + w * lin(hi[0])
        out.append((h, min(l_, m_), m_, max(h_, m_)))
    return pousar(out + list(zip(hs, lo, md, hi)), y0, minimo)


def calculadora(pm, versao, ref, f48, p24, p72, api, dc6=None, dc12=None, pluv=None):
    """chance(G): chance de a régua principal, hoje em ref (cm), chegar a ref + G em 48 h.
    Mesma conta de chanceDeSubir/chanceDeChegar no painel (scripts/testar_previsao.py confere)."""
    def bruta(G, h0):
        f, a, b, s, g = math.log1p(f48), math.log1p(p24), math.log1p(p72), api / 100, G / 100
        v = [1, g, f, a, b, s, h0 / 100, f * s, f * g, a * g, g * g]
        if "B" in versao:
            dc = max(dc6, 0) / 100; v += [dc, max(dc12, 0) / 100, dc / (g + .3)]
        if "P" in versao:
            L = math.log1p; v += [L(pluv["l6"]), L(pluv["l24"]), L(pluv["l72"]), L(pluv["l24"]) * g, L(pluv["l12"]) * g]
        w = pm[f"pesos_{versao}"]
        z = sum(x * y for x, y in zip(w, v)); return 1 / (1 + math.exp(-max(-30, min(30, z))))
    def passos(a, b):   # a, a+10, a+20… enquanto < b (igual ao for do painel, sem arredondar)
        while a < b: yield a; a += 10
    def subir(G, h0):
        # igual ao painel: o termo g² faz a curva voltar a subir em subidas muito grandes;
        # a chance de subir G cm nunca pode ser maior que a de subir menos
        if G <= 0: return 1.0
        return min([bruta(G, h0)] + [bruta(cm, h0) for cm in passos(10, G)])
    def chance(G):
        # chance de chegar a ref + G: não pode ser maior que a de quem já está mais alto chegar lá
        alvo = ref + G
        return min([subir(G, ref)] + [subir(alvo - h, h) for h in passos(ref + 10, alvo)])
    chance.subir = lambda G: subir(G, ref)   # só a subida a partir de ref (chanceDeSubir no painel)
    return chance


# ---- conta única da previsão de 48 h, a mesma do painel (calcularPrevisao): os avisos de previsão usam a
# chance dela, e ela é gravada no Supabase como resumo, que o painel mostra enquanto o cálculo ao vivo não chega ----
def chuva_cenarios(modelo, tempo, agora=None):
    """Chuva de 48 h (mm, já com o fator da previsão) de cada um dos 31 cenários GFS, na média dos pontos da
    bacia — igual ao painel. [] se o serviço não responder."""
    pts = modelo["pontos"]
    url = "https://ensemble-api.open-meteo.com/v1/ensemble?" + urllib.parse.urlencode({
        "latitude": ",".join(str(p["lat"]) for p in pts), "longitude": ",".join(str(p["lon"]) for p in pts),
        "hourly": "precipitation", "models": "gfs025", "forecast_days": 3, "timezone": "America/Sao_Paulo"})
    d = obter(url, esperas=(20,))
    if not d: return []
    d = d if isinstance(d, list) else [d]
    hora = (agora or datetime.now(BRT)).strftime("%Y-%m-%dT%H:00")
    antes = [t for t in tempo if t <= hora]; tt = d[0]["hourly"]["time"]
    if not antes or antes[-1] not in tt: return []
    j = tt.index(antes[-1]); out = []
    for k in (k for k in d[0]["hourly"] if k.startswith("precipitation")):
        serie = [sum((p["hourly"][k][i] or 0) for p in d) / len(d) for i in range(len(tt))]
        if j + 49 <= len(serie): out.append(sum(serie[j + 1:j + 49]) * modelo["fator_previsao"])
    return out


def chance_da_linha(pico, L):
    """Igual a chanceDaLinha no painel."""
    if not pico: return 0
    lo, md, hi = pico["lo"], pico["md"], pico["hi"]
    if L <= lo: return .9
    if L <= md: return .5 + .4 * (md - L) / max(1, md - lo)
    if L <= hi: return .1 + .4 * (hi - L) / max(1, hi - md)
    return .1 * math.exp(-(L - hi) / 15)


def pico_da_linha(linha, nivel, t_ms):
    """Pico das próximas 48 h pela linha das réguas rio acima (cm) — igual a picoDaLinha no painel."""
    if not linha: return None
    pts = [(0, nivel / 100, nivel / 100, nivel / 100)] + [p for p in linha if p[0] <= 48]
    pico = max(pts, key=lambda p: p[2]); em24 = next((p for p in pts if p[0] >= 24), pts[-1])
    return {"md": pico[2] * 100, "x": t_ms + pico[0] * 36e5, "lo": max(p[1] for p in pts) * 100,
            "hi": max(p[3] for p in pts) * 100, "em24": em24[2] * 100}


def calcular_previsao(pm, H0, x, fs, pico, agitado, niveis):
    """Conta única do pico das próximas 48 h — igual a calcularPrevisao no painel (scripts/testar_previsao.py confere).
    A chance de passar de cada nível mistura a da linha rio acima (peso de passarela.juntar, maior com o rio agitado)
    e a do modelo de chuva (média dos cenários); sem a linha, só a chuva. Dela saem o pico provável (50%), o
    "pode chegar a" (10%) e as chances das cotas. x = entradas do modelo; niveis = [(chave, cm)]."""
    cs = [calculadora(pm, x["versao"], H0, f, x["p24"], x["p72"], x["api"], x.get("dc6") or 0, x.get("dc12") or 0, x.get("pluv")) for f in fs]
    pj = (pm.get("juntar") or {}).get("peso_linha")
    w = 0 if not pico else pj["agitado" if agitado else "calmo"] if pj else .5
    memo = {}
    def chance(L):
        if L <= H0: return 1
        if L not in memo:
            chuva = 0
            for c in cs: chuva += c.subir(L - H0)
            memo[L] = w * chance_da_linha(pico, L) + (1 - w) * (chuva / len(cs))
        return memo[L]
    def nivel_com(alvo):   # nível (cm) em que a chance cai a alvo: de 5 em 5 cm, com reta entre os passos
        p0 = 1
        for G in range(5, 701, 5):
            p = chance(H0 + G)
            if p < alvo: return H0 + G - 5 + 5 * (p0 - alvo) / (p0 - p)
            p0 = p
        return H0 + 700
    return {"probs": {k: chance(cm) for k, cm in niveis}, "provavel": nivel_com(.5), "alto": nivel_com(.1), "peso": w, "picoRA": pico,
            "quando": pico["x"] if pico and pico["md"] > H0 + 3 else None}


def gatilho_rio_acima(gat, serie, agora=None):
    """Subida da régua do gatilho, como no painel (leitura mais perto, até 1 h de diferença); None se não disparou."""
    agora = agora or datetime.now(timezone.utc)
    if not gat or not serie or agora - serie[-1][0] >= timedelta(hours=2): return None
    t1, v1 = serie[-1]; alvo = t1 - timedelta(hours=gat["horas"])
    t0, v0 = min(serie, key=lambda x: abs((x[0] - alvo).total_seconds()))
    if abs((t0 - alvo).total_seconds()) >= 3600 or v1 - v0 < gat["sobe_cm"]: return None
    return {"sobe": v1 - v0, "cod": gat["estacao"], "horas": gat["horas"]}


def resumir(cfg, EST, modelo, serie, linha, ctx, f48, series):
    """Conta única do quadro de previsão do painel para a régua principal (os avisos de previsão usam a mesma),
    com a chuva dos cenários GFS ou, sem eles, a previsão de chuva normal (igual ao painel)."""
    P = cfg["principal"]; t1, H0 = serie[-1]; pm = modelo["passarela"]
    fs = chuva_cenarios(modelo, ctx["tempo"])
    if len(fs) < 5: fs = [f48]
    x = {k: ctx[k] for k in ("versao", "p24", "p72", "api", "dc6", "dc12", "pluv")}
    e = ctx.get("ra")
    pico = pico_da_linha(linha, H0, t1.timestamp() * 1000) if e and pm.get("rio_acima") else None
    agitado = bool(e) and (e["p"][0] > 150 or abs(e["p"][0] - e["p"][3]) > 10)   # mesma regra da faixa da linha
    cot = EST[P].get("cotas_cm", {})
    niveis = [(k, cot[k]) for k, _ in reversed(COTAS) if k in cot] + [(f"cidade{f['cm']}", f["cm"]) for f in (cfg.get("faixas") or {}).get("cidade", [])]
    c = calcular_previsao(pm, H0, x, fs, pico, agitado, niveis)
    gat = (cfg.get("previsao") or {}).get("gatilho")
    return {"probs": {k: round(v, 4) for k, v in c["probs"].items()}, "provavel": round(c["provavel"], 1), "alto": round(c["alto"], 1),
            "peso_linha": c["peso"], "quando": c["quando"], "cenarios": len(fs),
            "picoRA": {k: round(v, 1) for k, v in pico.items()} if pico else None,
            "gatilho": gatilho_rio_acima(gat, series.get(gat["estacao"])) if gat else None}


SEM_RIO_ACIMA_H = 6   # régua rio acima sem leitura há mais que isso: avisa


def verificar(bacia, mandar):
    """Confere uma bacia e manda os avisos novos com mandar(cfg, texto, nivel) -> True se chegou.

    Um aviso só conta como dado (e não se repete) depois de chegar por pelo menos um canal;
    se todos falharem, ele é tentado de novo na próxima rodada. Devolve quantos falharam."""
    cfg = comum.config(bacia); EST = comum.estacoes(cfg); P = cfg["principal"]
    NOMES = dict(COTAS) | ((cfg.get("faixas") or {}).get("nomes") or {})   # nomes das cotas: config.faixas.nomes
    nome = lambda c: EST[c].get("curto") or EST[c]["nome"]
    arq = PASTA_ESTADO / f"{bacia}.json"
    antigo = PASTA_ESTADO / "estado.json"   # formato antigo, de quando só havia o Paraitinga
    if not arq.exists() and bacia == "paraitinga" and antigo.exists(): arq.write_text(antigo.read_text())
    estado = json.loads(arq.read_text()) if arq.exists() else {"cota": None, "avisos": {}}
    agora = time.time()
    falhas = 0
    def pode(chave, horas):
        return agora - estado["avisos"].get(chave, 0) >= horas * 3600
    def avisar(texto, chave=None, nivel="atencao"):
        """nivel: só o aviso de que o rio chegou a uma cota leva o nível dela; todos os outros ficam em "atencao",
        e assim só vão a quem escolheu receber tudo. "previsao-<cota>": aviso de previsão, só a quem ligou a opção.
        "tecnico": régua sem dados / voltou a transmitir; vai só aos canais do dono (ntfy, Telegram, WhatsApp), nunca aos celulares."""
        nonlocal falhas
        if mandar(cfg, texto, nivel if nivel in ORDEM_NIVEL or nivel == "tecnico" or nivel.startswith("previsao-") else "atencao"):
            if chave: estado["avisos"][chave] = agora
            return True
        falhas += 1; print(f"{bacia}: aviso não chegou por nenhum canal; tenta de novo na próxima rodada")
        return False
    def gravar():
        PASTA_ESTADO.mkdir(exist_ok=True); arq.write_text(json.dumps(estado))

    acima = [c for c, e in EST.items() if e.get("rio_acima", {}).get("horas_ate_cidade") and not e["rio_acima"].get("afluente")]
    extras = [cfg["represamento"]["afluente"]] if cfg.get("represamento") else []
    if cfg.get("previsao", {}) and cfg["previsao"].get("rio_acima"): extras.append(cfg["previsao"]["rio_acima"])
    if cfg.get("previsao", {}).get("gatilho"): extras.append(cfg["previsao"]["gatilho"]["estacao"])
    if (cfg.get("previsao") or {}).get("modelo"):   # réguas da cascata (Estrada do Ribeira, Rio Jacuí)
        m_ra = (json.loads((comum.pasta(bacia) / cfg["previsao"]["modelo"]).read_text(encoding="utf-8")).get("passarela") or {}).get("rio_acima") or {}
        extras += [c for c in (m_ra.get("cascata") or {}).get("estacoes", {}).values() if c in EST]
    codigos = list(dict.fromkeys([P, *acima, *extras]))
    # principal: 30 dias, porque a linha de previsão não desce abaixo do mínimo desse período (igual ao painel);
    # as réguas rio acima só precisam das últimas horas
    s = leituras_sibh([EST[c] for c in codigos if c != P and EST[c]["fonte"] == "spaguas"], horas=170)
    if EST[P]["fonte"] == "spaguas": s.update(leituras_sibh([EST[P]], horas=720))
    for c in codigos:
        if EST[c]["fonte"] == "ana": s[c] = leituras_ana(c, horas=720 if c == P else 14)

    # régua principal parada: completa com as réguas de reserva da cidade (cfg.reserva: um código ou uma lista, na ordem de
    # uso, ex. Captação/ETA e depois a ANA), convertidas para a escala da principal; cada uma só entra depois da última
    # leitura da anterior e só é buscada se a anterior também parou (mesma conta do painel, do modo TV e do card)
    via = None
    prazo = timedelta(hours=EST[P].get("atraso_max_horas", 1))   # mesmo prazo do painel, do modo TV e do card
    for r in [c for c in ([cfg["reserva"]] if isinstance(cfg.get("reserva"), str) else cfg.get("reserva") or [])
              if c in EST and c in (cfg.get("conversoes") or {})]:
        ult = s[P][-1] if s[P] else None
        if ult and datetime.now(timezone.utc) - ult[0] <= prazo: break   # principal (ou a reserva anterior) em dia
        conv, horas = cfg["conversoes"][r], 170 if ult is None else 14
        ls = leituras_ana(r, horas=horas) if EST[r]["fonte"] == "ana" else leituras_sibh([EST[r]], horas=horas)[r]
        res = [(t, (v - conv[0]) / conv[1]) for t, v in ls]
        dif = ajuste_reserva(ult, res)
        novas = [(t, round(v + dif)) for t, v in res if ult is None or t > ult[0]]
        if novas:
            s[P] = s[P] + novas; via = r
            print(f"{bacia}: {nome(P)} parada; usando {nome(r)} ({r}) convertida até ela voltar.")

    cid = s[P]; cot_p = {k: v for k, v in EST[P].get("cotas_cm", {}).items() if k in dict(COTAS)}
    # 0) régua principal sem dados: avisa (sem isso, quem segue o canal acharia que está tudo calmo)
    rio = cfg["rio"]
    if cid and cid[-1][0].timestamp() >= estado.get("ultima_leitura", 0):
        estado["ultima_leitura"] = cid[-1][0].timestamp(); estado["ultimo_nivel"] = cid[-1][1]
    ult = estado.get("ultima_leitura")
    if ult is None or agora - ult > (EST[P].get("atraso_max_horas", 1) + 1) * 3600:
        # conta as rodadas seguidas sem dados: uma falha passageira da API não dispara aviso
        estado["sem_dados_rodadas"] = estado.get("sem_dados_rodadas", 0) + 1
        print(f"{bacia}: {nome(P)} sem leitura recente ({estado['sem_dados_rodadas']}ª rodada); nada a avisar sobre o nível.")
        cota = estado.get("cota")
        if estado["sem_dados_rodadas"] >= 2 and pode("sem-dados", 6 if cota else 24):
            if ult:
                desde = f"Última leitura: {br(estado['ultimo_nivel'])} m em {datetime.fromtimestamp(ult, BRT):%d/%m às %H:%M}."
            else:
                desde = "Nenhuma leitura nas últimas 14 h."
            if cota:
                titulo = f"⚠️ *{rio}: régua sem dados durante {NOMES[cota].lower()}*"
            else:
                titulo = f"📡 *{rio}: régua sem dados*"
            if avisar(f"{titulo}\n{nome(P)} parou de transmitir. {desde}\n"
                      f"Enquanto isso, os avisos de nível ficam parados. Em caso de risco, Defesa Civil: 199.", "sem-dados", "tecnico"):
                estado["sem_dados_avisado"] = True   # para avisar quando voltar
        gravar(); return falhas
    if not cid:   # a API falhou agora, mas a última leitura ainda é recente: espera a próxima rodada
        print(f"{bacia}: {nome(P)} sem resposta agora; última leitura ainda recente."); gravar(); return falhas
    estado["sem_dados_rodadas"] = 0
    estado["avisos"].pop("sem-dados", None)   # uma nova queda avisa logo, sem esperar 24 h
    nivel = cid[-1][1]; hora = cid[-1][0].astimezone(BRT).strftime("%H:%M")
    if via: hora += f", estimado pela {EST[via].get('curto') or nome(via)}"
    if estado.get("sem_dados_avisado") and avisar(f"✅ *{rio}: régua voltou a transmitir*\n{nome(P)} em {br(nivel)} m às {hora}.", None, "tecnico"):
        estado.pop("sem_dados_avisado")
    d3 = variacao(cid, 3)
    tend = "" if d3 is None else f", {'subindo' if d3 >= 5 else 'baixando' if d3 <= -5 else 'estável'} ({d3:+.0f} cm em 3 h)"

    # 1) cota da cidade (sobe na hora; desce só 5 cm abaixo, para não ficar avisando)
    atual = cota_de(nivel, cot_p) if cot_p else None
    if atual: atual = (atual[0], NOMES[atual[0]], atual[2])
    ordem = [k for k, _ in COTAS]
    anterior = estado.get("cota")
    if anterior and anterior in cot_p and (not atual or ordem.index(atual[0]) > ordem.index(anterior)) and nivel > cot_p[anterior] - 5:
        atual = (anterior, NOMES[anterior], cot_p[anterior])
    msg = None
    nv_msg = "atencao"   # chegada a uma cota leva o nível dela; descida, o da cota que o rio deixou
    if atual and atual[0] != anterior and (not anterior or ordem.index(atual[0]) < ordem.index(anterior)):
        nv_msg = atual[0]
        msg = (f"🔴 *{rio}: {atual[1]}*\n{nome(P)} em *{br(nivel)} m* às {hora}{tend}.\nCota de {atual[1].lower()}: {br(atual[2])} m.")
    elif anterior and not atual:
        nv_msg = anterior
        msg = f"🟢 *{rio} abaixo da atenção*\n{nome(P)} em {br(nivel)} m às {hora}{tend}."
    elif atual and anterior and atual[0] != anterior:
        nv_msg = anterior
        msg = f"🟠 *{rio} baixando: {atual[1]}*\n{nome(P)} em {br(nivel)} m às {hora}{tend}."
    if msg is None or avisar(msg, None, nv_msg):   # se o aviso não chegou, a mudança de cota é avisada de novo na próxima rodada
        estado["cota"] = atual[0] if atual else None

    # 2) água subindo rio acima
    for c in acima:
        serie = s.get(c, [])
        # régua sem leitura há mais de 2 h: a subida das últimas leituras não diz nada sobre agora
        if not serie or datetime.now(timezone.utc) - serie[-1][0] > timedelta(hours=2): continue
        d = variacao(serie, 3)
        if d is not None and d >= 20 and pode("sobe-" + c, 6):
            avisar(f"🌊 *Água subindo em {EST[c]['nome']}*\n+{d:.0f} cm em 3 h ({br(s[c][-1][1])} m). Chega a {cfg['cidade']} em cerca de {EST[c]['rio_acima']['horas_ate_cidade']} h.", "sobe-" + c)

    # 2b) régua rio acima parada: o aviso de subida dela fica mudo, e quem segue precisa saber
    paradas, voltaram = [], []
    for c in acima:
        reg = estado.setdefault("rio_acima", {}).setdefault(c, {})
        if s.get(c): reg["ultima"] = max(reg.get("ultima", 0), s[c][-1][0].timestamp())
        if agora - reg.get("ultima", 0) <= SEM_RIO_ACIMA_H * 3600:
            reg["rodadas"] = 0
            if reg.get("parada"): voltaram.append(c)
            continue
        reg["rodadas"] = reg.get("rodadas", 0) + 1   # 3 rodadas seguidas: uma falha passageira da API não dispara
        # no máximo um aviso por semana por régua (há régua que cai muitas vezes)
        if reg["rodadas"] >= 3 and not reg.get("parada") and pode("ra-parada-" + c, 7 * 24): paradas.append(c)
    if paradas:
        def desde(c):
            u = estado["rio_acima"][c].get("ultima")
            return f"{nome(c)} (última leitura: {datetime.fromtimestamp(u, BRT):%d/%m às %H:%M})" if u else f"{nome(c)} (sem leitura há dias)"
        if avisar(f"📡 *{rio}: sem dados rio acima*\nSem leitura há mais de {SEM_RIO_ACIMA_H} h: {', '.join(map(desde, paradas))}.\n"
                  f"O aviso de água subindo ali fica parado. Os avisos de nível em {nome(P)} continuam.", None, "tecnico"):
            for c in paradas:
                estado["rio_acima"][c]["parada"] = True; estado["avisos"]["ra-parada-" + c] = agora
    if voltaram and avisar(f"✅ *{rio}: voltou a transmitir rio acima*\n{', '.join(map(nome, voltaram))}.", None, "tecnico"):
        for c in voltaram: estado["rio_acima"][c]["parada"] = False

    # 3) represamento por um afluente que deságua logo abaixo da cidade
    rep = cfg.get("represamento")
    if rep:
        ch = s.get(rep["afluente"], []); at = EST[rep["afluente"]]["cotas_cm"].get("atencao")
        if ch and at and ch[-1][1] >= at and "alerta" in cot_p and nivel >= cot_p["alerta"] and pode("represa", 12):
            avisar(f"⚠️ *Risco de represamento*\n{rep['nome']} em {br(ch[-1][1])} m com o {rio.replace('Rio ', '')} em {br(nivel)} m: a água pode represar perto da cidade.", "represa")

    # 4) previsão (só bacias com modelo)
    if cfg.get("previsao") and cot_p:
        modelo = json.loads((comum.pasta(bacia) / cfg["previsao"]["modelo"]).read_text(encoding="utf-8"))
        pluv = chuva_pluviometro(EST.get(modelo["passarela"].get("pluviometro")))
        r = probabilidade(modelo, nivel, s.get(cfg["previsao"].get("rio_acima"), []), pluv)
        prox = next(((k, NOMES[k], cot_p[k]) for k, _ in reversed(COTAS) if k in cot_p and nivel < cot_p[k]), None)
        p = f48 = None
        ra = modelo["passarela"].get("rio_acima")
        if r: r[2]["faltou"] = {}   # régua que deixou de fora a linha rio acima ou a cascata (só para o registro)
        if r and ra:
            r[2]["ra"] = entradas_rio_acima(cid, s.get(ra["estacao"]), s.get(ra["cunha"]))
            if not r[2]["ra"]:
                r[2]["faltou"]["rio_acima"] = faltas([(P, cid, (0, 1, 3, 6)), (ra["estacao"], s.get(ra["estacao"]), (0, 3, 6, 12)),
                                                      (ra["cunha"], s.get(ra["cunha"]), (0, 6, 12))])
        if r and ra and ra.get("cascata") and nivel > ra["cascata"]["nivel_cm"][0]:
            ce = ra["cascata"]["estacoes"]; r[2]["ca"] = entradas_cascata(cid, s.get(ce["E"]), s.get(ce["B"]), s.get(ce["J"]))
            if not r[2]["ca"]:
                r[2]["faltou"]["cascata"] = faltas([(P, cid, range(4)), (ce["E"], s.get(ce["E"]), range(7)),
                                                    (ce["B"], s.get(ce["B"]), range(7)), (ce["J"], s.get(ce["J"]), range(13))])
        # conta única do pico em 48 h, a mesma do painel: chances das cotas, pico provável e "pode chegar a"
        conta = linha = None
        if r:
            chance, f48, _ = r
            try: linha = trajetoria(modelo, cid, r[2])
            except Exception as e: print(f"::warning::{bacia}: linha não calculada: {e!r}")
            try: conta = resumir(cfg, EST, modelo, cid, linha, r[2], f48, s)
            except Exception as e: print(f"::warning::{bacia}: conta da previsão não feita: {e!r}")
            if prox:
                # sem a conta (falha rara), a chance só pela chuva, como antes
                p = conta["probs"][prox[0]] if conta and prox[0] in conta["probs"] else chance(prox[2] - nivel)
                print(f"{bacia}: previsão {p*100:.0f}% de chegar a {prox[1]} ({br(prox[2])} m); chuva prevista 48 h {f48:.0f} mm")
        # em cheia (acima da atenção): até quando o rio sobe (a hora vem da linha das réguas rio acima)
        nv_cheia = (atual[0] if atual else None) or anterior
        if nv_cheia and conta and conta["quando"] and conta["provavel"] > nivel + 3 and pode("pico", 6):
            quando = quando_texto(datetime.fromtimestamp(conta["quando"] / 1000, timezone.utc))
            prov, alto = conta["provavel"], conta["alto"]
            avisar(f"⏫ *{rio}: previsão do pico*\n{nome(P)} em {br(nivel)} m às {hora}{tend}. "
                   f"Deve parar de subir {quando}, perto de *{br(prov)} m*"
                   f"{f' (pode chegar a {br(alto)} m)' if alto > prov + 5 else ''}.\n"
                   f"Previsão pelas réguas rio acima e a chuva prevista; pode mudar se chover forte.", "pico", "previsao-" + nv_cheia)
        if r:
            try:
                registrar_previsao(bacia, estado, modelo, cid, cot_p, r, agitado=bool(atual) or (p or 0) >= .1 or (d3 or 0) >= 5, resumo=conta)
            except Exception as e:   # o registro é só para estudo: nunca atrapalha os avisos
                print(f"::warning::{bacia}: previsão não registrada: {e!r}")
        # gatilho rio acima: subida forte numa régua a horas da cidade avisa a atenção mesmo com chance baixa
        # (testado só para a atenção: scripts/modelo_cheias/gatilho_rio_acima.py); funciona mesmo sem a previsão de chuva
        gat = cfg["previsao"].get("gatilho")
        sobe = None
        if gat and prox and prox[0] == "atencao":
            serie = s.get(gat["estacao"], [])
            if serie and datetime.now(timezone.utc) - serie[-1][0] < timedelta(hours=2):
                d = variacao(serie, gat["horas"])
                if d is not None and d >= gat["sobe_cm"]: sobe = d
            print(f"{bacia}: gatilho {nome(gat['estacao'])}: {'dispara' if sobe else 'não dispara'}")
        if prox and ((p is not None and p >= .3) or sobe) and pode("prev-" + prox[0], 12):
            if sobe:
                h = EST[gat["estacao"]].get("rio_acima", {}).get("horas_ate_cidade")
                chega = f" e essa água chega a {cfg['cidade']} em cerca de {h} h" if h else ""
                texto = (f"🌊 *Previsão: risco de {prox[1].lower()}*\n{nome(gat['estacao'])} subiu {sobe:.0f} cm em {gat['horas']} h{chega}. "
                         f"{nome(P)} pode passar de {br(prox[2])} m (agora {br(nivel)} m).")
                if p is not None: texto += f" Chance pelo modelo de chuva: {p*100:.0f}%."
            else:
                texto = f"🌧️ *Previsão: {p*100:.0f}% de chance de {prox[1].lower()}*\nNas próximas 48 h, {nome(P)} pode chegar a {br(prox[2])} m (agora {br(nivel)} m). Chuva prevista na bacia: {f48:.0f} mm."
            avisar(texto, "prev-" + prox[0], "previsao-" + prox[0])

    # 5) em cheia: o rio passou do pico e começou a baixar (uma vez por pico)
    nv_cheia = (atual[0] if atual else None) or estado.get("cota")
    if nv_cheia and d3 is not None:
        (t_max, v_max), t_vale = pico_recente(cid)
        avisado = estado.get("pico_baixando")   # instante do último pico avisado: desta subida se for depois do vale dela
        novo = t_max > cid[0][0] and (avisado is None or avisado < t_vale.timestamp())
        if v_max - nivel >= 10 and d3 <= -5 and novo and pode("baixando", 6):
            if avisar(f"📉 *{rio} começou a baixar*\nPico de *{br(v_max)} m* às {t_max.astimezone(BRT):%H:%M}; "
                      f"agora {br(nivel)} m às {hora} ({d3:+.0f} cm em 3 h).", "baixando"):
                estado["pico_baixando"] = t_max.timestamp()

    if os.environ.get("TESTE") == "1":
        sit = atual[1] if atual else "Normal" if cot_p else "sem cotas"
        avisar(f"🧪 *Teste: {rio}*\n{nome(P)} em *{br(nivel)} m* às {hora}{tend}. Situação: {sit}.")

    print(f"{bacia}: {nome(P)} {br(nivel)} m às {hora}; cota: {estado['cota']}; {falhas} aviso(s) sem entregar")
    gravar()
    return falhas


def registrar_previsao(bacia, estado, modelo, serie, cotas, r, agitado, resumo=None):
    """Guarda no Supabase (tabela monitora_previsao) a previsão feita agora: a linha do painel e a chance de
    chegar a cada cota em 48 h, com as entradas do modelo. Depois dá para comparar com o que o rio fez.
    Com o rio calmo, uma por hora; em cota, subindo ou com chance de cheia, a cada rodada (~10 min)."""
    token = os.environ.get("MONITORA_PUSH_TOKEN")
    if not token or not serie: return
    t1, nivel = serie[-1]
    if not agitado and time.time() - estado.get("previsao_registrada", 0) < 3300: return
    chance, f48, ctx = r
    linha = trajetoria(modelo, serie, ctx)
    tempo, media, f = ctx["tempo"], ctx["media"], modelo["fator_previsao"]
    i = tempo.index(t1.astimezone(BRT).strftime("%Y-%m-%dT%H:00")) if t1.astimezone(BRT).strftime("%Y-%m-%dT%H:00") in tempo else None
    dados = {
        "modelo": modelo.get("gerado") or modelo.get("versao"),
        "versoes": versoes_modelo(modelo),
        "faltou": ctx.get("faltou") or None,
        "entradas": {k: (round(ctx[k], 2) if isinstance(ctx[k], float) else ctx[k]) for k in ("versao", "dc6", "dc12", "p24", "p72", "api", "pluv")},
        "rio_acima": ctx.get("ra"),
        "cascata": ctx.get("ca"),
        "f48": round(f48, 1),
        "chuva_dias": [round(sum(media[i + 1 + 24 * d:i + 25 + 24 * d]) * f, 1) for d in range(7)] if i is not None else None,
        "chances_48h": {k: round(chance(v - nivel), 3) for k, v in cotas.items() if v > nivel},
        "linha": [[h, round(lo * 100, 1), round(md * 100, 1), round(hi * 100, 1)] for h, lo, md, hi in linha] if linha else None,
        "tendencia_cm_h": round(tendencia_atual(serie) * 100, 1),
        "tempo": ctx.get("atm"),
    }
    if resumo: dados["resumo"] = resumo
    supabase_rpc("monitora_registrar_previsao", {"p_token": token, "p_bacia": bacia, "p_leitura_em": t1.isoformat(), "p_nivel": nivel, "p_dados": dados})
    estado["previsao_registrada"] = time.time()
    print(f"{bacia}: previsão registrada ({len(dados['linha'] or [])} pontos na linha)")


def supabase_rpc(funcao, dados):
    req = urllib.request.Request(f"{SUPABASE}/rest/v1/rpc/{funcao}", data=json.dumps(dados).encode(), method="POST",
                                 headers={"apikey": SUPABASE_CHAVE, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        corpo = r.read()
    return json.loads(corpo) if corpo else None


def enviar_push(cfg, m, link, nivel="atencao"):
    """Notificação no celular de quem ligou os avisos no painel/app (Web Push), mesmo com o app fechado.
    None se o canal não está configurado ou não há inscritos; True/False se chegou a alguém."""
    if nivel == "tecnico": return None   # avisos técnicos (régua sem dados) não vão aos celulares
    token, pem = os.environ.get("MONITORA_PUSH_TOKEN"), os.environ.get("VAPID_PRIVATE_KEY")
    if not (token and pem): return None
    try:
        from pywebpush import webpush, WebPushException
        from py_vapid import Vapid
    except ImportError:
        print("Web Push: falta instalar pywebpush"); return False
    try:
        inscritos = supabase_rpc("monitora_listar", {"p_token": token, "p_bacia": cfg["id"]}) or []
    except Exception as e:
        print("Web Push: falha ao ler os inscritos:", e); return False
    # cada aparelho escolheu a partir de que nível quer aviso; sem escolha, vale "alerta" (o padrão do painel)
    pos = lambda n: ORDEM_NIVEL.index(n if n in ORDEM_NIVEL else "alerta")
    # previsão ("previsao-<cota>") é experimental: só quem ligou a opção (sem a coluna no banco, ninguém recebe)
    previsao, nivel = nivel.startswith("previsao-"), nivel.removeprefix("previsao-")
    inscritos = [s for s in inscritos if pos(s.get("nivel")) <= pos(nivel) and (not previsao or s.get("previsao") is True)]
    if not inscritos: return None
    titulo, _, corpo = m.replace("*", "").partition("\n")
    urgente = m[:1] in "🔴🌊⚠"
    ok, removidos = mandar_push(token, pem, inscritos, cfg["id"], {"titulo": titulo, "corpo": corpo, "url": link, "tag": f"{cfg['id']}-{ord(m[0])}", "urgente": urgente})
    print(f"Web Push ({cfg['id']}): {ok} de {len(inscritos)} aparelho(s); {removidos} inscrição(ões) vencida(s) removida(s)")
    return ok > 0 or (removidos == len(inscritos))


def mandar_push(token, pem, inscritos, bacia, aviso, teste=False):
    """Manda uma notificação a cada aparelho. O aviso leva um número de envio (uuid): o celular, ao mostrá-la,
    confirma no Supabase (public/sw.js → monitora_confirmar), e a /admin mostra quantos de fato apareceram.
    Devolve (aceitos pelo Google/Apple, inscrições vencidas removidas)."""
    from pywebpush import webpush, WebPushException
    from py_vapid import Vapid
    import uuid
    envio = str(uuid.uuid4())
    try:   # sem o registro, o aviso sai igual; só fica sem a contagem de recebidos
        supabase_rpc("monitora_envio_inicio", {"p_token": token, "p_id": envio, "p_bacia": bacia, "p_titulo": aviso["titulo"], "p_teste": teste})
    except Exception as e:
        print("Web Push: envio não registrado (a contagem de recebidos fica de fora):", e)
    dados = json.dumps(aviso | {"envio": envio}, ensure_ascii=False)
    vapid = Vapid.from_pem(pem.encode())
    # contato exigido pelo Web Push: e-mail no segredo VAPID_CONTATO ("mailto:..."); sem ele, o endereço do site
    contato = os.environ.get("VAPID_CONTATO") or "https://rio.slparaitinga.com"
    aceitos, removidos = [], 0
    for s in inscritos:
        try:
            webpush({"endpoint": s["endpoint"], "keys": {"p256dh": s["p256dh"], "auth": s["auth"]}}, dados,
                    vapid_private_key=vapid, vapid_claims={"sub": contato},
                    ttl=6 * 3600, timeout=20, headers={"Urgency": "high" if aviso.get("urgente") else "normal"})
            aceitos.append(s["endpoint"])
        except WebPushException as e:
            if e.response is not None and e.response.status_code in (404, 410):   # desinstalou ou bloqueou
                try: supabase_rpc("monitora_remover", {"p_token": token, "p_endpoint": s["endpoint"]}); removidos += 1
                except Exception as e2: print("Web Push: falha ao remover inscrição:", e2)
            else:
                print("Web Push: falha num aparelho:", str(e)[:200])
        except Exception as e:
            print("Web Push: falha num aparelho:", str(e)[:200])
    try:
        supabase_rpc("monitora_envio_fim", {"p_token": token, "p_id": envio, "p_endpoints": aceitos})
    except Exception as e:
        print("Web Push: fim do envio não registrado:", e)
    return len(aceitos), removidos


def enviar_testes():
    """Avisos de teste pedidos no painel ("Testar neste aparelho"): vão pelo mesmo caminho dos avisos de cheia,
    com a mesma urgência, para a pessoa ver se o celular toca. Uma falha aqui não derruba a rodada."""
    token, pem = os.environ.get("MONITORA_PUSH_TOKEN"), os.environ.get("VAPID_PRIVATE_KEY")
    if not (token and pem): return
    try:
        pedidos = supabase_rpc("monitora_testes_pegar", {"p_token": token}) or []
    except Exception as e:
        print("::warning::Web Push: não leu os pedidos de teste:", e); return
    for bacia in sorted({p["bacia"] for p in pedidos}):
        lista = [p for p in pedidos if p["bacia"] == bacia]
        try:
            rio = comum.config(bacia).get("rio") or bacia
        except Exception:
            rio = bacia
        try:
            ok, removidos = mandar_push(token, pem, lista, bacia, {
                "titulo": "🧪 Teste dos avisos de cheia",
                "corpo": f"Funcionou: os avisos do {rio} chegam neste aparelho. Um aviso de cheia de verdade toca e aparece assim.",
                "url": SITE + bacia + "/", "tag": f"{bacia}-teste", "urgente": True}, teste=True)
            print(f"Teste do Web Push ({bacia}): {ok} de {len(lista)} aparelho(s); {removidos} vencida(s) removida(s)")
        except Exception as e:
            print(f"::warning::Teste do Web Push ({bacia}) falhou:", e)


def telegram_html(m, link):
    """*negrito* -> <b>negrito</b>, com o resto escapado (nomes com _ ou * não quebram a mensagem)."""
    t = re.sub(r"\*([^*\n]+)\*", r"<b>\1</b>", html.escape(m, quote=False))
    return t + f'\n\n<a href="{html.escape(link)}">Abrir o painel</a>'


def enviar(cfg, m, nivel="atencao"):
    """Manda o aviso pelos canais configurados (ntfy, Telegram, WhatsApp). True se chegou por pelo menos um."""
    ok = False
    link = SITE + cfg["id"] + "/"
    token, chat = os.environ.get("TELEGRAM_TOKEN"), (cfg.get("avisos") or {}).get("telegram_chat")
    fone, chave = os.environ.get("CALLMEBOT_PHONE"), os.environ.get("CALLMEBOT_KEY")
    prefixo = os.environ.get("NTFY_TOPIC")
    if prefixo:
        # notificação no app ntfy: primeira linha vira título; vermelho/onda/represa tocam como urgentes
        titulo, _, corpo = m.replace("*", "").partition("\n")
        prio = "5" if m[:1] in "🔴🌊⚠" else "3" if m[:1] in "🟢🧪✅" else "4"
        req = urllib.request.Request(f"https://ntfy.sh/{prefixo}-{cfg['id']}", data=corpo.encode("utf-8"), method="POST",
                                     headers={"Title": titulo.encode("utf-8").decode("latin-1"), "Priority": prio, "Click": link})
        try:
            urllib.request.urlopen(req, timeout=30); ok = True
        except Exception as e:
            print("falha no ntfy:", e)
    if token and chat:
        dados = urllib.parse.urlencode({"chat_id": chat, "text": telegram_html(m, link), "parse_mode": "HTML", "disable_web_page_preview": "true"}).encode()
        try:
            urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=dados, timeout=30); ok = True
        except urllib.error.HTTPError as e:
            print("falha no Telegram:", e, e.read()[:300])
        except Exception as e:
            print("falha no Telegram:", e)
    if fone and chave:
        # WhatsApp usa *negrito* igual ao Telegram, mas não aceita [texto](link)
        q = urllib.parse.urlencode({"phone": fone, "text": m + f"\n\nPainel: {link}", "apikey": chave})
        for n in range(3):
            try:
                r = urllib.request.urlopen(f"https://api.callmebot.com/whatsapp.php?{q}", timeout=60).read().decode("utf-8", "replace")
                if "queued" in r.lower() or "sent" in r.lower(): ok = True; break
                print("CallMeBot respondeu:", r[:300])
            except Exception as e:
                print("falha no WhatsApp:", e)
            time.sleep(10 * (n + 1))
        time.sleep(5)   # o CallMeBot recusa mensagens muito seguidas
    push = enviar_push(cfg, m, link, nivel)
    if push: ok = True
    if not prefixo and not (token and chat) and not (fone and chave) and push is None:
        print("--- (teste, sem canal configurado) ---\n" + m)
        return True
    if ok: registrar_aviso(cfg, m, nivel)
    return ok


def registrar_aviso(cfg, m, nivel):
    """Guarda o aviso de cheia enviado, para a página /<bacia>/avisos.html (quem posta no Instagram segue essa página).
    Ficam de fora os avisos técnicos, os de previsão e a mensagem de teste. Uma falha aqui não derruba a rodada."""
    token = os.environ.get("MONITORA_PUSH_TOKEN")
    if not token or nivel == "tecnico" or nivel.startswith("previsao-") or m.startswith("🧪"): return
    try:
        supabase_rpc("monitora_registrar_aviso", {"p_token": token, "p_bacia": cfg["id"], "p_nivel": nivel, "p_texto": m})
    except Exception as e:
        print(f"::warning::{cfg['id']}: aviso não registrado para a página de avisos:", e)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bacia", help="só esta bacia; padrão: todas")
    a = p.parse_args()
    erros = 0
    enviar_testes()   # primeiro: quem pediu o teste está esperando com o celular na mão
    for bacia in [a.bacia] if a.bacia else comum.bacias():
        try:
            erros += verificar(bacia, enviar)
        except Exception as e:   # uma bacia com problema não impede as outras
            print(f"{bacia}: erro {e!r}"); erros += 1
    acordar_supabase()
    vigia(erros)
    if erros:   # rodada vermelha no GitHub (e e-mail para o dono do repositório)
        sys.exit(f"{erros} problema(s) nesta rodada")


def acordar_supabase():
    """Uma consulta leve por dia ao Supabase. No plano gratuito, um projeto sem uso por ~1 semana é pausado;
    na seca o robô passa semanas sem mandar aviso, e a primeira cheia sairia sem Web Push."""
    token = os.environ.get("MONITORA_PUSH_TOKEN")
    arq = PASTA_ESTADO / "supabase.json"
    if not token: return
    try:
        if arq.exists() and time.time() - json.loads(arq.read_text()).get("ultimo", 0) < 86400: return
        n = len(supabase_rpc("monitora_listar", {"p_token": token, "p_bacia": comum.bacias()[0]}) or [])
        PASTA_ESTADO.mkdir(exist_ok=True); arq.write_text(json.dumps({"ultimo": time.time()}))
        print(f"Supabase respondeu ({n} aparelho(s) inscrito(s) em {comum.bacias()[0]})")
    except Exception as e:   # não derruba a rodada: os outros canais de aviso não dependem do Supabase
        print("::warning::Supabase não respondeu à consulta diária:", e)


def vigia(erros):
    """Avisa o healthchecks.io que o robô rodou. Se ele parar de rodar (ou der erro), o site manda e-mail."""
    url = os.environ.get("HEALTHCHECK_URL")
    if not url: return
    try:
        urllib.request.urlopen(url.rstrip("/") + ("/fail" if erros else ""), timeout=15)
    except Exception as e:
        print("falha ao avisar o vigia:", e)


if __name__ == "__main__":
    main()
