"""Modelos de chuva candidatos para melhorar a previsão 24 h antes do pico. NÃO grava nada no site.

Compara o modelo de chuva de hoje (passarela.py, treinado até 2023) com candidatos treinados de 2024 em diante, sempre
com o mês avaliado fora do treino (e 48 h de folga dos dois lados), dentro da mesma conta única (linha + chuva):
  C1: mesmas variáveis do modelo de hoje (sem pluviômetro), treinado 2024+;
  C2: C1 + média de todos os pluviômetros com histórico (3, 12, 24 e 72 h);
  C3: C2 + subida de Barro Vermelho (6 e 12 h) e de Cunha (6 h);
  meio: metade o modelo de hoje, metade o C3.

Uso: python candidato.py   (precisa de numpy e scipy; depois de baixar_prev7.py; ~15 min)
"""
import glob, json
from datetime import datetime, timedelta
import numpy as np
from scipy.optimize import minimize
import juntar_previsoes as J

R, g, T, N, GRADE = J.R, J.g, J.T, J.N, J.GRADE
PESOS = R.site["passarela"]["juntar"]["peso_linha"]; PESOS = (PESOS["calmo"], PESOS["agitado"])
GAPS = [15, 30, 50, 75, 100, 150, 200, 250]
COTA, AVISO = 272., .3
tempo = [datetime.strptime(k, "%Y-%m-%dT%H") for k in T]


def chuva_medida():
    """Média por hora dos pluviômetros que transmitiram naquela hora (réguas e pluviômetros do histórico)."""
    soma, n, usados = {}, {}, []
    for pasta in sorted(glob.glob(f"{J.M.RAIZ}/public/paraitinga/historico/*/")):
        h = {}
        for f in sorted(glob.glob(pasta + "????-??.json")):
            if f[-12:-8] < "2024": continue
            for l in json.load(open(f, encoding="utf-8"))["dados"]:
                if l[3] is not None and 0 <= l[3] <= 120: h[l[0][:13]] = h.get(l[0][:13], 0) + l[3]
        if sum(h.values()) < 800: continue   # sem sensor de chuva ou quase nunca transmitiu
        usados.append(pasta.rstrip("/\\").replace("\\", "/").split("/")[-1])
        for k, v in h.items(): soma[k] = soma.get(k, 0) + v; n[k] = n.get(k, 0) + 1
    return {k: soma[k] / n[k] for k in soma}, usados


MED, USADOS = chuva_medida()
am = np.r_[0, np.cumsum([MED.get(k, 0) for k in T])]; aok = np.r_[0, np.cumsum([k in MED for k in T])]


def medida(i, h):
    a, b = max(0, i - h + 1), i + 1
    return None if aok[b] - aok[a] < .9 * h else float(am[b] - am[a])


def caso(i):
    H0 = g("P", i); f = R.soma(i + 1, i + 49); p24, p72, api = R.soma(i - 23, i + 1), R.soma(i - 71, i + 1), R.soma(i - 719, i - 71)
    if None in (H0, f, p24, p72, api): return None
    m = [medida(i, h) for h in (3, 12, 24, 72)]
    b = [g("B", i - h) for h in (0, 6, 12)]; c = [g("C", i - h) for h in (0, 6)]
    if None in m or None in b or None in c: return None
    return dict(H0=H0, f=f * R.FATOR, p24=p24, p72=p72, api=api, m=m, db6=b[0] - b[1], db12=b[0] - b[2], dc6=c[0] - c[1])


def vars_(c, G, v):
    """Matriz (len(G), k) das variáveis; G em cm."""
    G = G / 100; um = np.ones_like(G); L = np.log1p
    f, a, b, s, h = L(c["f"]), L(c["p24"]), L(c["p72"]), c["api"] / 100, c["H0"] / 100
    x = [um, G, f * um, a * um, b * um, s * um, h * um, f * s * um, f * G, a * G, G * G]
    if v >= 2:
        l3, l12, l24, l72 = (L(z) for z in c["m"])
        x += [l3 * um, l12 * um, l24 * um, l72 * um, l24 * G, l12 * G]
    if v >= 3:
        u6, u12, k6 = max(c["db6"], 0) / 100, max(c["db12"], 0) / 100, max(c["dc6"], 0) / 100
        x += [u6 * um, u12 * um, k6 * um, u12 / (G + .3)]
    return np.column_stack(x)


def treinar(X, y, l2=1.0):
    def f(w):
        z = X @ w
        return (np.logaddexp(0, z) - y * z).sum() + l2 / 2 * (w[1:] ** 2).sum(), X.T @ (1 / (1 + np.exp(-np.clip(z, -30, 30))) - y) + l2 * np.r_[0, w[1:]]
    return minimize(f, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 2000}).x


def curva(w, c, v):
    """Chance de subir G cm (GRADE): a de subir mais nunca é maior que a de subir menos."""
    p = 1 / (1 + np.exp(-np.clip(vars_(c, GRADE, v) @ w, -30, 30)))
    return np.minimum.accumulate(p)


# ---- casos de treino (de hora em hora) e horas avaliadas (3 em 3 h + as das cheias) ----
treino = {}
for i in range(720, N - 48):
    if T[i] < "2024-02": continue
    fut = [g("P", i + h) for h in range(1, 49) if g("P", i + h) is not None]
    if len(fut) < 40: continue
    c = caso(i)
    if c is None: continue
    c["y"] = max(fut) - c["H0"]; treino[i] = c

eventos = []
for i in range(1, N):
    v = g("P", i)
    if v is None or v < COTA or T[i] < "2024-02": continue
    if eventos and i - eventos[-1]["fim"] <= 24:
        eventos[-1]["fim"] = i
        if v > eventos[-1]["pico"]: eventos[-1].update(pico=v, ipico=i)
    else: eventos.append(dict(ini=i, fim=i, pico=v, ipico=i))

horas = {i for i in treino if int(T[i][11:13]) % 3 == 0}
for e in eventos: horas |= set(range(e["ini"] - 48, e["ipico"] + 1))
dados = {}
for i in sorted(horas):
    if not 720 <= i < N or g("P", i) is None: continue
    c = caso(i); x = J.entradas(i) if c else None
    if x is not None: dados[i] = (c, x[0], x[1])
I = np.array(sorted(dados)); print(f"pluviômetros usados: {' '.join(USADOS)}", flush=True)
print(f"treino: {len(treino)} horas; avaliadas: {len(I)}, de {T[I[0]]} a {T[I[-1]]}", flush=True)
S = J.simular(I, np.array([dados[i][1] for i in I]), [dados[i][2] for i in I])

# ---- candidatos, cada mês fora do treino ----
PR = {"hoje": S["PR"]}
MES = S["MES"]
idx_tr = np.array(sorted(treino))
for v in (1, 2, 3):
    Xs = np.stack([vars_(treino[i], np.array(GAPS, float), v) for i in idx_tr]); ys = np.array([[treino[i]["y"] >= G for G in GAPS] for i in idx_tr], float)
    out = np.zeros_like(S["PR"])
    for m in sorted(set(MES)):
        dentro = [k for k in range(N) if T[k][:7] == m]
        tr = (idx_tr < dentro[0] - 48) | (idx_tr > dentro[-1] + 48)
        w = treinar(Xs[tr].reshape(-1, Xs.shape[2]), ys[tr].ravel())
        for j in np.where(MES == m)[0]: out[j] = curva(w, dados[I[j]][0], v)
    PR[f"C{v}"] = out; print(f"C{v} treinado", flush=True)
PR["meio"] = (PR["hoje"] + PR["C3"]) / 2

# ---- comparação ----
P0 = S["P0"]; pos = {int(i): j for j, i in enumerate(I)}
tres = np.array([int(T[i][11:13]) % 3 == 0 for i in I])
PICO = np.array([max([g("P", i + h) for h in range(1, 49) if i + h < N and g("P", i + h) is not None] + [g("P", i)]) for i in I], float)
completo = np.array([sum(i + h < N and g("P", i + h) is not None for h in range(1, 49)) >= 40 for i in I])
NIV = P0[:, None] + GRADE[None, :]; Y = (PICO[:, None] >= NIV).astype(float)
base = tres & completo
kc = np.clip(np.searchsorted(GRADE, COTA - P0), 0, len(GRADE) - 1)
quadro = {}
for nome, pr in PR.items():
    S2 = dict(S, PR=pr); P = J.misturar_com(PESOS, S2)
    crps = lambda s: ((P[s] - Y[s]) ** 2).sum(1).mean() * 5
    q5 = J.nivel_com(P, .5, P0); q9 = J.nivel_com(P, .1, P0)
    av = P[np.arange(len(I)), kc] >= AVISO
    falsos = len({T[I[j]][:10] for j in np.where(av & base & (P0 < COTA) & (PICO < COTA))[0]})
    linhas = []
    for e in eventos:
        j = pos.get(e["ipico"] - 24)
        antes = [h for h in range(48, 0, -1) if (k := pos.get(e["ini"] - h)) is not None and av[k]]
        linhas.append(dict(data=tempo[e["ini"]].strftime("%d/%m/%y"), pico=e["pico"], aviso=antes[0] if antes else None,
                           p24=None if j is None else float(q5[j]), a24=None if j is None else float(q9[j])))
    com = [l for l in linhas if l["p24"] is not None]
    quadro[nome] = linhas
    print(f"\n{nome:5} CRPS todas {crps(base):5.1f} | pico ≥ atenção {crps(base & (PICO >= 191.9)):5.1f} | subiu ≥ 50 cm {crps(base & (PICO - P0 >= 50)):5.1f}"
          f" | passou do 'pode chegar a' {100 * np.mean(PICO[base] > q9[base] + .5):.0f}% | dias de alarme falso {falsos}")
    av_h = [l["aviso"] for l in linhas if l["aviso"]]
    print(f"      24 h antes do pico ({len(com)} cheias): erro médio {np.mean([l['p24'] - l['pico'] for l in com]):+.0f} cm, "
          f"erro absoluto {np.mean([abs(l['p24'] - l['pico']) for l in com]):.0f} cm, pico acima do 'pode chegar' em {sum(l['pico'] > l['a24'] + .5 for l in com)} "
          f"| avisadas {len(av_h)}, mediana {np.median(av_h):.0f} h antes")

print(f"\nprovável 24 h antes do pico (m):\n{'cheia':10}{'pico':>6}" + "".join(f"{n:>7}" for n in quadro))
for k, l in enumerate(quadro["hoje"]):
    if l["p24"] is None: continue
    print(f"{l['data']:10}{l['pico'] / 100:6.2f}" + "".join(f"{quadro[n][k]['p24'] / 100:7.2f}" for n in quadro))
