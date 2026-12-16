"""Conferência das cheias: o que a previsão de 48 h (conta única, juntar_previsoes.py) teria dito em cada cheia acima da
emergência na Passarela, hora a hora, das 48 h antes de passar da cota até o pico.

Por quê: o modelo só deve ser retreinado depois de ver onde errou nas cheias que importam. Cada cheia é simulada como o
painel faria na hora: linha rio acima refeita sem o mês da cheia, modelo de chuva treinado só até 2023, chuva prevista
na véspera (chuva_prevista7.json) e os pesos da mistura do site.

Para cada cheia:
  - aviso: quantas horas antes de passar da emergência a chance de passar dela chegou a 30% (o limiar do robô de avisos);
  - pico: o "provável" (chance 50%) e o "pode chegar a" (chance 10%) 24, 12 e 6 h antes do pico, contra o pico real;
  - as mesmas contas só pela linha e só pela chuva, para ver qual das duas puxou o erro.

Uso: python conferir_cheias.py [--desde 2024-01] [--cota 272]   (precisa de numpy e scipy; depois de baixar_prev7.py;
leva alguns minutos; grava dados/conferencia_cheias.json)
"""
import json, sys
from datetime import datetime, timedelta
import numpy as np
import juntar_previsoes as J

R, g, T, N, GRADE = J.R, J.g, J.T, J.N, J.GRADE
arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
COTA = float(arg("--cota", 272)); DESDE = arg("--desde", "2024-01")
PESOS = R.site["passarela"]["juntar"]["peso_linha"]; PESOS = (PESOS["calmo"], PESOS["agitado"])
AVISO = .3
hora = lambda i: datetime.strptime(T[i], "%Y-%m-%dT%H")


def cheias():
    """Cheias acima da COTA: (hora em que passou, hora do pico, pico, hora em que voltou abaixo). Separadas por 24 h abaixo."""
    ev = []
    for i in range(1, N):
        v = g("P", i)
        if v is None or v < COTA or T[i][:7] < DESDE: continue
        if ev and i - ev[-1]["fim"] <= 24:
            ev[-1]["fim"] = i
            if v > ev[-1]["pico"]: ev[-1].update(pico=v, ipico=i)
        else: ev.append(dict(ini=i, fim=i, pico=v, ipico=i))
    return ev


def primeiro(cond):
    k = np.where(cond)[0]; return int(k[0]) if len(k) else None


EV = cheias()
print(f"{len(EV)} cheias acima de {COTA / 100:.2f} m desde {DESDE}; pesos da mistura (calmo/agitado) {PESOS}", flush=True)
horas = []
for e in EV:
    for i in range(e["ini"] - 48, e["ipico"] + 1):
        if g("P", i) is None: continue
        x = J.entradas(i)
        if x is not None: horas.append((i, x[0], x[1]))
I = np.array([h[0] for h in horas])
S = J.simular(I, np.array([h[1] for h in horas]), [h[2] for h in horas])
CONTAS = {"mistura": J.misturar_com(PESOS, S), "linha": S["PL"], "chuva": S["PR"]}
pos = {int(i): j for j, i in enumerate(I)}

saida = []
for e in EV:
    nome = hora(e["ini"]).strftime("%d/%m/%Y")
    r = {"cheia": nome, "passou": T[e["ini"]], "pico_em": T[e["ipico"]], "pico_cm": round(e["pico"], 1),
         "subida_ate_pico_h": e["ipico"] - e["ini"], "contas": {}}
    js = [pos.get(i) for i in range(e["ini"] - 48, e["ini"])]
    r["horas_simuladas_antes"] = sum(j is not None for j in js)
    r["sem_dados"] = r["horas_simuladas_antes"] < 24 and all(pos.get(e["ipico"] - h) is None for h in (24, 12, 6))
    for n, P in CONTAS.items():
        c = {}
        # aviso: chance de passar da cota (curva no nível COTA), nas horas antes de passar
        ch = [None if j is None else float(P[j, np.clip(np.searchsorted(GRADE, COTA - S["P0"][j]), 0, len(GRADE) - 1)]) for j in js]
        k = primeiro(np.array([x is not None and x >= AVISO for x in ch]))
        c["aviso_h_antes"] = None if k is None else 48 - k
        c["chance_12h_antes"] = None if ch[36] is None else round(ch[36], 2)
        # pico: provável e "pode chegar a" antes do pico
        for h in (24, 12, 6):
            j = pos.get(e["ipico"] - h)
            if j is None: c[f"pico_{h}h"] = None; continue
            q5, q9 = (float(J.nivel_com(P[j:j + 1], a, S["P0"][j:j + 1])[0]) for a in (.5, .1))
            c[f"pico_{h}h"] = {"agora": round(S["P0"][j]), "provavel": round(q5), "pode_chegar": round(q9)}
        r["contas"][n] = c
    saida.append(r)

# ---- quadro ----
f = lambda v: "  –  " if v is None else f"{v:>5}"
print(f"\n{'cheia':11}{'pico':>7}{'subiu':>7}   aviso (h antes de passar {COTA / 100:.2f} m) e pico previsto (provável/pode chegar) 24, 12 e 6 h antes do pico — conta única")
for r in saida:
    c = r["contas"]["mistura"]
    if r["sem_dados"]: print(f"{r['cheia']:11}{r['pico_cm'] / 100:7.2f}{r['subida_ate_pico_h']:6d}h   sem dados (réguas rio acima ou chuva prevista)"); continue
    p = lambda h: "      –      " if not c[f"pico_{h}h"] else f"{c[f'pico_{h}h']['provavel'] / 100:.2f}/{c[f'pico_{h}h']['pode_chegar'] / 100:.2f}"
    print(f"{r['cheia']:11}{r['pico_cm'] / 100:7.2f}{r['subida_ate_pico_h']:6d}h   aviso {f(c['aviso_h_antes'])} h | 24 h: {p(24)} | 12 h: {p(12)} | 6 h: {p(6)}"
          f"   (linha {f(r['contas']['linha']['aviso_h_antes'])} h, chuva {f(r['contas']['chuva']['aviso_h_antes'])} h)")

print("\nresumo (cheias com a previsão disponível):")
com = [r for r in saida if not r["sem_dados"]]
for n in CONTAS:
    av = [r["contas"][n]["aviso_h_antes"] for r in com if r["horas_simuladas_antes"] >= 24]
    for h in (24, 12, 6):
        x = [(r["pico_cm"], r["contas"][n][f"pico_{h}h"]) for r in com if r["contas"][n][f"pico_{h}h"]]
        if not x: continue
        err = [p["provavel"] - pk for pk, p in x]; acima = sum(pk > p["pode_chegar"] + .5 for pk, p in x)
        if h == 24: print(f"  {n:8} avisou {sum(a is not None for a in av)}/{len(av)} (mediana {np.median([a for a in av if a is not None] or [0]):.0f} h antes)")
        print(f"           {h:2} h antes do pico: provável erra {np.mean(err):+.0f} cm em média (mediana {np.median(err):+.0f}), "
              f"pico passou do 'pode chegar a' em {acima}/{len(x)}")

json.dump({"gerado": datetime.now().isoformat(timespec="minutes"), "cota_cm": COTA, "pesos": PESOS, "cheias": saida},
          open(J.R.AQUI / "conferencia_cheias.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\ngravado em dados/conferencia_cheias.json")
