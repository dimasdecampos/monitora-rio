"""Conta única do pico das próximas 48 h na Passarela: mistura a chance pela linha rio acima com a chance pela chuva.

Por quê: até dez/2026 o painel tinha duas contas. O gráfico desenhava a linha rio acima (rio_acima.py), e o quadro
de previsão usava, para o "pode chegar a" e as chances das cotas, a maior entre a linha e o modelo de chuva
(passarela.py). Em 16/12/2026 o quadro dizia "pode chegar a 4,42 m" (modelo de chuva) e a faixa do gráfico parava
em 3,65 m (linha). Agora tudo sai de uma curva só, a chance de o rio passar de cada nível em 48 h:

    chance(L) = w · chance pela linha(L) + (1 − w) · chance pela chuva(L)

com w maior com o rio agitado (P > 1,5 m ou ±10 cm em 3 h), quando as réguas rio acima já veem a água descendo.
Pico provável = onde a chance cai a 50%; "pode chegar a" = onde cai a 10%; chances das cotas = a curva no nível
delas. O gráfico é ajustado para que o ponto mais alto da linha e da borda de cima da faixa, em 48 h, sejam esses
dois números. Sem as réguas rio acima, w = 0 (só a chuva).

Teste (2026, de 3 em 3 h; modelo de chuva treinado até 2023; linha, cascata e faixas refeitas sem o mês testado;
pesos da mistura ajustados sem o mês testado). Nota: CRPS, erro médio da curva toda, em cm (menor é melhor).

Uso: python juntar_previsoes.py [--gravar]   (precisa de numpy e scipy; depois de baixar_prev7.py e rio_acima.py;
leva alguns minutos; --gravar grava os pesos em public/paraitinga/modelo_cheias.json → passarela.juntar)
"""
import json, sys
from datetime import datetime
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
import testar_cascata as C, passarela as M
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import alertas  # noqa: E402

R = C.R
g, T, N = R.g, R.T, R.N
COTAS = {"atenção": 191.9, "alerta": 231.9, "emergência": 272, "transbordamento": 312}
GRADE = np.arange(5, 601, 5.)   # cm acima do nível de agora

# ---- modelo de chuva treinado só até 2023 (o do site viu 2026) ----
EXIGE = {"A": [], "P": M.PLUV, "B": ["dc6", "dc12"], "BP": ["dc6", "dc12"] + M.PLUV}
print("treinando o modelo de chuva até 2023…", flush=True)
PM = {f"pesos_{v}": M.treinar_media(M.montar("2018-01-01T00" if v in "AP" else "2020-01-01T00", "2024-01-01T00", 6, "perfeita", e), v)
      for v, e in EXIGE.items()}
PLUV = M.pluviometro()


def pluv(i):
    out = {}
    for n in (6, 12, 24, 72):
        ks = T[max(0, i - n): i + 1]; v = [PLUV[k] for k in ks if k in PLUV]
        if len(v) < .9 * len(ks): return None
        out[f"l{n}"] = sum(v)
    return out


def chance_chuva(i):
    """Chance de a Passarela subir G cm (GRADE) em 48 h pelo modelo de chuva, como no painel (chanceDeSubir)."""
    H0 = g("P", i); f = R.soma(i + 1, i + 49); p24, p72, api = R.soma(i - 23, i + 1), R.soma(i - 71, i + 1), R.soma(i - 719, i - 71)
    if None in (H0, f, p24, p72, api): return None
    c0, c6, c12 = g("C", i), g("C", i - 6), g("C", i - 12)
    b = None not in (c0, c6, c12); pl = pluv(i)
    v = ("B" if b else "") + ("P" if pl else "") or "A"
    ch = alertas.calculadora(PM, v, H0, f * R.FATOR, p24, p72, api, c0 - c6 if b else 0, c0 - c12 if b else 0, pl)
    return np.array([ch.subir(G) for G in GRADE])


# ---- simulação: chance de passar de cada nível em 48 h, pela linha e pela chuva, como o painel faria na hora ----
HS = R.PRAZOS


def entradas(i):
    """Entradas da linha rio acima e chance pela chuva na hora i, ou None se faltar algo."""
    X = [R.entrada(i, h) for h in HS]
    if any(x is None for x in X): return None
    pr = chance_chuva(i)
    return None if pr is None else (np.array(X), pr)


_AM = {}


def simular(I, LX, PR):
    """Curvas de chance nas horas I (linha refeita sem o mês de cada hora). Devolve P0, AG, PL, PR, MES e o pico da linha (lo, md, hi)."""
    I = np.asarray(I); P0 = np.array([g("P", i) for i in I], float)
    MES = np.array([T[i][:7] for i in I]); AG = np.array([R.agitado(i) for i in I])
    if not _AM:   # pico da linha rio acima em 48 h (lo, md, hi), como picoDaLinha
        for h in HS:
            v = list(R.amostras("2024-01-01T00", "9999", h)); ii = np.array([a[0] for a in v])
            _AM[h] = (np.array([a[1] for a in v]), np.array([a[2] for a in v], float), np.array([T[i][:7] for i in ii]),
                      np.array([R.agitado(i) for i in ii]), np.array([g("P", i) for i in ii]) >= 272)
    LO, MD, HI = (np.zeros((len(I), len(HS))) for _ in range(3))
    casc_ok = (P0 > 232) & np.array([all(not np.isnan(C.A[k][i - 12:i + 1]).any() for k in ("P", "E", "B", "Jc")) for i in I])
    for m in sorted(set(MES)):
        te = np.where(MES == m)[0]
        cs = te[casc_ok[te]]
        casc = dict(zip(cs, C.rodar("V0", {d: C.resolver(Gm, [m]) for d, Gm in C.PREP["V0"].items()}, I[cs]))) if len(cs) else {}
        for k, h in enumerate(HS):
            X, y, mm, ag, alto = _AM[h]; tr = mm != m; w = np.where(ag[tr], 10., 1.)
            A = (X[tr].T * w) @ X[tr] + np.diag(np.r_[0, np.full(X.shape[1] - 1, 1e-4 * w.sum())])
            beta = np.linalg.solve(A, (X[tr].T * w) @ y[tr]); pr_ = X[tr] @ beta; res = y[tr] - pr_; atr = ag[tr]
            faixas = {}
            for cls, nb in ((False, 6), (True, 4)):
                o = np.argsort(pr_[atr == cls]); p_, r_ = pr_[atr == cls][o], res[atr == cls][o]
                faixas[cls] = [(p_[(b + 1) * len(p_) // nb - 1] if b < nb - 1 else 1e9, np.quantile(r_[b * len(p_) // nb:(b + 1) * len(p_) // nb], [.1, .5, .9])) for b in range(nb)]
            al = res[alto[tr]]; qal = np.quantile(al, [.1, .5, .9]) if len(al) > 30 else None
            for j in te:
                p = float(LX[j, k] @ beta)
                q = next(v for lim, v in faixas[bool(AG[j])] if p <= lim)
                if j in casc and h < 24:   # cascata com o rio alto, como no painel
                    p += min(1, (P0[j] - 232) / 40) * .5 * min(1, (24 - h) / 12) * (casc[j][h - 1] - P0[j] - p)
                qf = qal if P0[j] >= 272 and qal is not None else q
                LO[j, k], MD[j, k], HI[j, k] = P0[j] + p + qf[0], P0[j] + p + q[1], P0[j] + p + qf[2]
    L_lo, L_md, L_hi = (np.maximum(x.max(1), P0) for x in (LO, MD, HI))
    NIV = P0[:, None] + GRADE[None, :]
    lo, md, hi = L_lo[:, None], L_md[:, None], L_hi[:, None]
    PL = np.where(NIV <= lo, .9, np.where(NIV <= md, .5 + .4 * (md - NIV) / np.maximum(1, md - lo),
         np.where(NIV <= hi, .1 + .4 * (hi - NIV) / np.maximum(1, hi - md), .1 * np.exp(-(NIV - hi) / 15))))   # chanceDaLinha
    return dict(P0=P0, AG=AG, PL=PL, PR=np.asarray(PR), MES=MES, linha=(L_lo, L_md, L_hi))


def misturar_com(pesos, S):
    """Conta única com os pesos (calmo, agitado)."""
    wl = np.where(S["AG"], pesos[1], pesos[0])[:, None]; return wl * S["PL"] + (1 - wl) * S["PR"]


def nivel_com(P, alvo, P0):
    """Nível em que a chance cai abaixo de alvo (0,5 = provável; 0,1 = pode chegar a)."""
    k = (P < alvo).argmax(1); k = np.where((P < alvo).any(1), k, len(GRADE) - 1)
    return P0 + np.where(k == 0, 0, GRADE[np.maximum(k - 1, 0)])


if __name__ == "__main__":   # o teste de 2026 (importado, ficam só as funções acima)

    # ---- horas avaliadas: 2026, de 3 em 3 h, com as réguas rio acima e a chuva ----
    base = []
    for i in range(720, N - 48):
        if T[i] < "2026" or int(T[i][11:13]) % 3: continue
        fut = [g("P", i + h) for h in range(1, 49)]
        if sum(v is not None for v in fut) < 40: continue
        e = entradas(i)
        if e is None: continue
        base.append((i, e[0], max(v for v in fut if v is not None), e[1]))
    I = np.array([b[0] for b in base]); LX = np.array([b[1] for b in base])
    SIM = simular(I, LX, [b[3] for b in base])
    P0, AG, PL, PR, MES = SIM["P0"], SIM["AG"], SIM["PL"], SIM["PR"], SIM["MES"]; MESES = sorted(set(MES))
    PICO = np.maximum(np.array([b[2] for b in base], float), P0)   # como no painel, a linha começa no nível de agora
    print(f"horas avaliadas: {len(I)} ({AG.sum()} com o rio agitado), de {T[I[0]]} a {T[I[-1]]}", flush=True)
    NIV = P0[:, None] + GRADE[None, :]
    Y = (PICO[:, None] >= NIV).astype(float)


    def crps(P, s): return ((P[s] - Y[s]) ** 2).sum(1).mean() * 5


    def misturar(w, s): wl = np.where(AG[s], w[1], w[0])[:, None]; return wl * PL[s] + (1 - wl) * PR[s]


    def ajustar(s):
        """Pesos da linha (rio calmo, rio agitado) que dão a menor nota nas horas s."""
        return minimize(lambda w: ((misturar(w, s) - Y[s]) ** 2).sum(1).mean(), [.5, .5], bounds=[(0, 1), (0, 1)]).x


    MIST = np.zeros_like(PL); pesos_mes = {}
    for m in MESES:
        w = ajustar(MES != m); pesos_mes[m] = w; te = MES == m
        MIST[te] = misturar(w, te)
    W = ajustar(np.ones(len(I), bool))
    print("\npeso da linha (calmo / agitado), sem cada mês:", " ".join(f"{m[5:]}: {w[0]:.2f}/{w[1]:.2f}" for m, w in pesos_mes.items()))
    print(f"com todos os meses: calmo {W[0]:.2f}, agitado {W[1]:.2f}")

    CONTAS = {"linha": PL, "chuva": PR, "maior (antiga)": np.maximum(PL, PR), "mistura": MIST}




    GRUPOS = {"todas": np.ones(len(I), bool), "agitado": AG, "≥ alerta": P0 >= 231.9, "pico ≥ atenção": PICO >= 191.9, "subiu ≥ 50 cm": PICO - P0 >= 50}
    print(f"\n{'conta':15}" + "".join(f"{k:>16}" for k in GRUPOS) + "   ← CRPS (cm)")
    for n, P in CONTAS.items(): print(f"{n:15}" + "".join(f"{crps(P, s):16.1f}" for s in GRUPOS.values()))
    print("\npassou do provável / do 'pode chegar a' (ideal 50% / 10%):")
    for n, P in CONTAS.items():
        q5, q9 = nivel_com(P, .5, P0), nivel_com(P, .1, P0)
        print(f"{n:15}" + "".join(f"{f'{100 * np.mean(PICO[s] > q5[s] + .5):.0f}% / {100 * np.mean(PICO[s] > q9[s] + .5):.0f}%':>16}" for s in GRUPOS.values()))

    print("\ncheias de 2026 avisadas e dias com alarme falso (chance da cota seguinte ≥ 30%):")
    res_teste = {}
    for c, Lc in COTAS.items():
        s = P0 < Lc; y = PICO >= Lc; k = np.clip(np.searchsorted(GRADE, Lc - P0), 0, len(GRADE) - 1)
        ev = []
        for i in np.where(s & y)[0]:
            if ev and (datetime.strptime(T[I[i]], "%Y-%m-%dT%H") - datetime.strptime(T[I[ev[-1][-1]]], "%Y-%m-%dT%H")).total_seconds() <= 24 * 3600: ev[-1].append(i)
            else: ev.append([i])
        linha = f"  {c:16}"
        for n, P in CONTAS.items():
            p = P[np.arange(len(I)), k]; av = p >= .3
            ok = sum(av[e].any() for e in ev); falsos = len({T[I[i]][:10] for i in np.where(av & s & ~y)[0]})
            linha += f" | {n}: {ok}/{len(ev)}, {falsos} dias"
            if n in ("maior (antiga)", "mistura"): res_teste.setdefault(n, {})[c] = {"cheias": len(ev), "avisadas": int(ok), "dias_falsos": falsos}
        print(linha)

    if "--gravar" in sys.argv:
        R.site["passarela"]["juntar"] = {
            "versao": datetime.now().date().isoformat(), "peso_linha": {"calmo": round(float(W[0]), 2), "agitado": round(float(W[1]), 2)},
            "descricao": "Chance de passar de cada nível em 48 h = peso × chance pela linha rio acima + (1 − peso) × chance pela chuva. Sem as réguas rio acima, só a chuva.",
            "teste": {"periodo": f"{T[I[0]][:7]} a {T[I[-1]][:7]}", "crps_cm": {n: round(crps(P, GRUPOS["agitado"]), 1) for n, P in CONTAS.items()},
                      "cotas": res_teste}}
        json.dump(R.site, open(R.MODELO, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("\ngravado em", R.MODELO)
