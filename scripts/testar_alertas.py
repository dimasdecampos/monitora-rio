"""Confere o robô de avisos (scripts/alertas.py) com uma cheia simulada, sem internet e sem mandar nada.

Para cada bacia com cotas de atenção e alerta, faz o rio subir, baixar e ficar sem dados, e confere se sai
exatamente um aviso por mudança (sem repetir), com o nível certo (o Web Push filtra por ele), se a descida respeita a folga de 5 cm, se um aviso que não
chegou é tentado de novo e se a régua parada avisa "sem dados" e depois "voltou a transmitir".

Uso: python scripts/testar_alertas.py   (para com erro se algo sair diferente do esperado)
"""
import os, sys, tempfile, types
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.pop("TESTE", None)
import alertas, comum  # noqa: E402

relogio = [datetime.now(timezone.utc).timestamp()]
niveis = {}          # {codigo: cm}; None = régua sem resposta
enviados = []        # textos que o robô mandou nesta rodada
chega = [True]       # False = todos os canais falham


forma = {}           # {codigo: função(minutos atrás) -> cm}: régua com subida/descida (ex.: pico e descida)


def serie(cod):
    """30 h de leituras paradas no nível atual (sem subida: não dispara os avisos de rio acima),
    ou com a forma dada em `forma`."""
    v = niveis.get(cod)
    if v is None: return []
    fim = datetime.fromtimestamp(relogio[0], timezone.utc)
    f = forma.get(cod, lambda m: v)
    return [(fim - timedelta(minutes=10 * k), float(f(10 * k))) for k in range(180, -1, -1)]


alertas.time = types.SimpleNamespace(time=lambda: relogio[0], sleep=lambda s: None)
alertas.leituras_sibh = lambda ests, horas=14: {e["codigo"]: serie(e["codigo"]) for e in ests}
alertas.leituras_ana = lambda codigo, horas=14: serie(codigo)
alertas.chuva_pluviometro = lambda est: None
alertas.probabilidade = lambda *a, **k: None      # a previsão tem teste próprio (testar_previsao.py)


def mandar(cfg, texto, nivel):
    enviados.append((texto, nivel))
    return chega[0]


def reservas(cfg):
    """Réguas de reserva da cidade (cfg.reserva: um código ou uma lista), na ordem de uso."""
    r = cfg.get("reserva")
    return [r] if isinstance(r, str) else list(r or [])


def rodada(bacia, P, nivel, minutos=10, reserva_cm=None):
    """reserva_cm: {código: nível} das réguas de reserva (cfg.reserva), cada uma na sua escala; as que faltarem
    estão sem resposta."""
    relogio[0] += minutos * 60
    niveis[P] = nivel
    for r in reservas(comum.config(bacia)): niveis[r] = (reserva_cm or {}).get(r)
    enviados.clear()
    falhas = alertas.verificar(bacia, mandar)
    return [f"{t[:1]} {n}" for t, n in enviados], falhas


erros = testadas = 0
for bacia in comum.bacias():
    cfg = comum.config(bacia); EST = comum.estacoes(cfg); P = cfg["principal"]
    cotas = EST[P].get("cotas_cm", {})
    if not {"atencao", "alerta"} <= cotas.keys():
        print(f"{bacia}: sem cotas de atenção e alerta, não entra no teste"); continue
    at, al = cotas["atencao"], cotas["alerta"]
    if al - at < 20:
        print(f"{bacia}: cotas muito próximas para este teste"); continue
    testadas += 1
    alertas.PASTA_ESTADO = Path(tempfile.mkdtemp(prefix="alertas-teste-"))
    niveis.clear(); niveis.update({c: 10 for c in EST}); chega[0] = True

    # (o que acontece, nível da régua principal, minutos desde a rodada anterior, avisos esperados, canais funcionam?)
    passos = [
        ("rio normal",                         at - 50, 10, [],     True),
        ("passa da atenção",                   at + 5,  10, ["🔴 atencao"], True),
        ("continua em atenção: não repete",    at + 10, 10, [],             True),
        ("passa do alerta",                    al + 5,  10, ["🔴 alerta"],  True),
        ("3 cm abaixo do alerta: folga",       al - 3,  10, [],             True),
        ("baixa para atenção",                 al - 8,  10, ["🟠 alerta"],   True),
        ("3 cm abaixo da atenção: folga",      at - 3,  10, [],             True),
        ("abaixo da atenção",                  at - 20, 10, ["🟢 atencao"], True),
        ("sobe de novo, canais fora do ar",    at + 5,  10, ["🔴 atencao"], False),
        ("canais voltam: tenta de novo",       at + 5,  10, ["🔴 atencao"], True),
        ("já avisado: não repete",             at + 6,  10, [],             True),
        ("régua para (1ª rodada sem dados)",   None,   300, [],             True),
        ("régua parada (2ª rodada): avisa",    None,    10, ["⚠ tecnico"],  True),
        ("régua parada: não repete",           None,    10, [],             True),
        ("régua volta",                        at + 6,  10, ["✅ tecnico"], True),
    ]
    for oque, nivel, minutos, esperado, funciona in passos:
        chega[0] = funciona
        try:
            saiu, falhas = rodada(bacia, P, nivel, minutos)
        except Exception as e:
            print(f"ERRO {bacia}: {oque}: o robô quebrou ({e!r})"); erros += 1; break
        certo = saiu == esperado and (falhas > 0) == (not funciona and bool(esperado))
        if not certo:
            erros += 1
            print(f"ERRO {bacia}: {oque}: esperava {esperado or 'nenhum aviso'}, saiu {saiu or 'nenhum aviso'} ({falhas} falha(s))")
            for t, n in enviados: print("     ", n, t.replace("\n", " | "))
    else:
        print(f"{bacia}: {len(passos)} rodadas simuladas, avisos como esperado")

    # principal parada: o aviso sai pela primeira reserva que responde (as anteriores da lista também paradas),
    # convertida, com "estimado pela <reserva>" e sem "sem dados"
    rs = [r for r in reservas(cfg) if r in (cfg.get("conversoes") or {})]
    for k, r in enumerate(rs):
        conv = cfg["conversoes"][r]
        alertas.PASTA_ESTADO = Path(tempfile.mkdtemp(prefix="alertas-teste-"))
        niveis.clear(); niveis.update({c: 10 for c in EST}); forma.clear(); chega[0] = True
        rodada(bacia, P, at - 50, reserva_cm={x: conv_x[0] + conv_x[1] * (at - 50) for x in rs for conv_x in [cfg["conversoes"][x]]})
        saiu, _ = rodada(bacia, P, None, 300, reserva_cm={r: conv[0] + conv[1] * (at + 6)})   # só esta responde
        textos = " ".join(t for t, _ in enviados)
        quem = EST[r].get("curto") or EST[r]["nome"]
        if saiu != ["🔴 atencao"] or f"estimado pela {quem}" not in textos or "sem dados" in textos:
            erros += 1; print(f"ERRO {bacia}: principal parada, reserva {k + 1} ({quem}): esperava 🔴 atencao estimado pela {quem}, saiu {saiu or 'nenhum aviso'}")
            for t, n in enviados: print("     ", n, t.replace("\n", " | "))
        else:
            print(f"{bacia}: principal parada, aviso pela reserva {k + 1} ({quem}) convertida como esperado")

    # pico e descida: em cota, o rio subiu até um pico 4 h atrás e já baixou 20 cm → "começou a baixar", uma vez só
    pico_cm = al + 40
    forma[P] = lambda m: pico_cm - abs(m - 240) * 0.1 if m < 240 else pico_cm - (m - 240) * 0.1
    for oque, esperado in [("passou do pico e baixa", {"📉 atencao"}), ("continua baixando: não repete", set())]:
        try:
            saiu, _ = rodada(bacia, P, pico_cm - 24, 10)
        except Exception as e:
            print(f"ERRO {bacia}: {oque}: o robô quebrou ({e!r})"); erros += 1; break
        if not esperado <= set(saiu) or ("📉" in "".join(saiu)) != bool(esperado):
            erros += 1; print(f"ERRO {bacia}: {oque}: esperava {esperado or 'nenhum 📉'}, saiu {saiu or 'nenhum aviso'}")
    else:
        print(f"{bacia}: pico e descida, aviso \"começou a baixar\" como esperado")
    forma.clear()

    # pico há 20 h: o aviso traz o pico de verdade (não o maior valor das últimas horas) e não se repete depois
    alertas.PASTA_ESTADO = Path(tempfile.mkdtemp(prefix="alertas-teste-"))
    niveis.clear(); niveis.update({c: 10 for c in EST}); passou = [0]
    def descida(m):
        d = m - (1200 + passou[0])   # minutos antes do pico
        return pico_cm - d * 0.1 if d >= 0 else pico_cm + d * 0.03
    forma[P] = descida
    rodada(bacia, P, pico_cm, 10)
    textos = " ".join(t for t, _ in enviados)
    if f"Pico de *{alertas.br(pico_cm)} m*" not in textos:
        erros += 1; print(f"ERRO {bacia}: pico há 20 h: esperava o pico de {alertas.br(pico_cm)} m, saiu {textos or 'nenhum aviso'}")
    passou[0] = 420
    saiu, _ = rodada(bacia, P, pico_cm, 420)
    if any("📉" in s for s in saiu):
        erros += 1; print(f"ERRO {bacia}: mesmo pico 7 h depois: não devia repetir, saiu {saiu}")
    else:
        print(f"{bacia}: pico antigo, aviso com o valor certo e sem repetir")
    forma.clear()

    # régua rio acima parada: um aviso depois de 3 rodadas, sem repetir; "voltou" quando transmite de novo
    acima = [c for c, e in EST.items() if e.get("rio_acima", {}).get("horas_ate_cidade") and not e["rio_acima"].get("afluente")]
    if acima:
        alertas.PASTA_ESTADO = Path(tempfile.mkdtemp(prefix="alertas-teste-"))
        niveis.clear(); niveis.update({c: 10 for c in EST}); c = acima[0]
        passos = [("tudo transmitindo", 10, 10, []), ("para (1ª rodada)", None, 600, []), ("2ª rodada", None, 10, []),
                  ("3ª rodada: avisa", None, 10, ["📡 tecnico"]), ("continua parada: não repete", None, 3000, []),
                  ("voltou", 10, 10, ["✅ tecnico"]), ("cai de novo na mesma semana", None, 600, []),
                  ("2ª", None, 10, []), ("3ª: não repete na semana", None, 10, [])]
        for oque, v, minutos, esperado in passos:
            niveis[c] = v
            saiu, _ = rodada(bacia, P, 10, minutos)
            if saiu != esperado:
                erros += 1; print(f"ERRO {bacia}: rio acima, {oque}: esperava {esperado or 'nenhum aviso'}, saiu {saiu or 'nenhum aviso'}")
        print(f"{bacia}: régua rio acima parada testada ({len(passos)} rodadas)")

if not testadas:
    sys.exit("nenhuma bacia com cotas para testar")
# avisos técnicos (régua sem dados) nunca vão aos celulares, mesmo com o Web Push configurado
os.environ["MONITORA_PUSH_TOKEN"] = os.environ["VAPID_PRIVATE_KEY"] = "x"
if alertas.enviar_push({"id": "teste"}, "📡 *x*\ny", "https://x/", "tecnico") is not None:
    erros += 1; print("ERRO: aviso técnico foi para o Web Push")
for k in ("MONITORA_PUSH_TOKEN", "VAPID_PRIVATE_KEY"): os.environ.pop(k)

# a página de avisos só recebe aviso de cheia: nem técnico, nem previsão, nem teste
registrados = []
rpc = alertas.supabase_rpc
alertas.supabase_rpc = lambda funcao, dados: registrados.append(dados["p_texto"])
os.environ["MONITORA_PUSH_TOKEN"] = "x"
for texto, nivel in [("🔴 cheia", "alerta"), ("🟢 baixou", "atencao"), ("📡 técnico", "tecnico"), ("🔮 previsão", "previsao-alerta"), ("🧪 teste", "atencao")]:
    alertas.registrar_aviso({"id": "teste"}, texto, nivel)
os.environ.pop("MONITORA_PUSH_TOKEN"); alertas.supabase_rpc = rpc
if registrados != ["🔴 cheia", "🟢 baixou"]:
    erros += 1; print(f"ERRO: página de avisos recebeu {registrados}")

if erros:
    sys.exit(f"{erros} diferença(s) no robô de avisos")
print("robô de avisos: ok")
