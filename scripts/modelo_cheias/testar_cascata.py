"""Teste (não vai para o site): linha da Passarela em cascata, na ordem em que a água desce o rio, hora a hora.

  E (Estrada do Ribeira) <- B (Barro Vermelho, 4 h) e Jc (Rio Jacuí, 10 h);  P (Passarela) <- E (4 h)
Versões: V0 sem chuva; V1 com chuva prevista em E e P; V2 = V1 + B (<- Cunha, 13 h) e Jc simulados com a chuva
(em V0 e V1 eles seguem a própria tendência, freando). Mistura com a linha atual (rio_acima.py): 50% até 12 h,
caindo em reta até 0 em 24 h. Cada mês de 2026 fica fora do treino das duas curvas; para a faixa, os erros usados
vêm de modelos que não viram nem o mês avaliado nem o mês do erro.

Uso: python testar_cascata.py   (precisa de numpy e de baixar_prev7.py)
"""
import numpy as np, rio_acima as R

for k, c in (("E", "sp35388"), ("Jc", "sp820")): R.S[k] = R.serie(c)
g, T, N = R.g, R.T, R.N
A = {k: np.array([np.nan if g(k, i) is None else g(k, i) for i in range(N)], float) / 100 for k in ("P", "E", "B", "C", "Jc")}
CH = np.array([R.chuva.get(t, 0.) * R.FATOR for t in T]); CA = np.r_[0, np.cumsum(CH)]
MES = np.array([t[:7] for t in T]); MESES = sorted({m for m in MES if m >= "2026"})
AG = np.array([g("P", i) is not None and g("P", i - 3) is not None and R.agitado(i) for i in range(N)])
W = np.where(AG, 10., 1.); HS = (3, 6, 12, 18, 24); H = 24; K = 40
VERS = {"V0": ({"E": [("B", 4), ("Jc", 10)], "P": [("E", 4)]}, False),
        "V1": ({"E": [("B", 4), ("Jc", 10)], "P": [("E", 4)]}, True),
        "V2": ({"Jc": [], "B": [("C", 13)], "E": [("B", 4), ("Jc", 10)], "P": [("E", 4)]}, True)}
som = lambda a, b: CA[np.clip(b, 0, N)] - CA[np.clip(a, 0, N)]


def variaveis(get, j, d, ups, chuva, tj):
    """get(série, índice) -> valores; j = índice de t; tj = índice absoluto de t (para a chuva)."""
    x = get(d, j); c = [np.ones_like(x), x, x * x, x - get(d, j - 1), (x - get(d, j - 3)) / 3]
    for u, L in ups:
        a = get(u, j + 1 - L); c += [a, a * a, a - get(u, j - 2 - L)]
    if chuva: c += [np.log1p(som(tj - 4, tj + 2)), np.log1p(som(tj - 22, tj - 4))]
    return np.column_stack(c)


idx = np.arange(K, N - 1)


def somas(X, y, w, m):
    return {k: ((X[m == k].T * w[m == k]) @ X[m == k], (X[m == k].T * w[m == k]) @ y[m == k], w[m == k].sum()) for k in set(m)}


def resolver(G, ex):
    s = [v for m, v in G.items() if m not in ex]; M = sum(v[0] for v in s)
    M = M + np.diag(np.r_[0, np.full(len(M) - 1, 1e-4 * sum(v[2] for v in s))])
    return np.linalg.solve(M, sum(v[1] for v in s))


def preparar(ver):
    defs, chuva = VERS[ver]; out = {}
    for d, ups in defs.items():
        X = variaveis(lambda s, q: A[s][q], idx, d, ups, chuva, idx); y = A[d][idx + 1] - A[d][idx]
        ok = ~np.isnan(X).any(1) & ~np.isnan(y)
        out[d] = somas(X[ok], y[ok], W[idx][ok], MES[idx][ok])
    return out


def rodar(ver, w, I):
    defs, chuva = VERS[ver]
    s = {k: np.column_stack([A[k][I - K + 1 + q] for q in range(K)] + [np.full(len(I), np.nan)] * H) for k in A}
    for k in ("B", "Jc", "C"):
        if k in defs: continue
        r = (s[k][:, K - 1] - s[k][:, K - 4]) / 3
        for h in range(1, H + 1): s[k][:, K - 1 + h] = s[k][:, K - 1] + r * 6 * (1 - np.exp(-h / 6))
    for h in range(H):
        j = K - 1 + h
        for d, ups in defs.items():
            s[d][:, j + 1] = s[d][:, j] + variaveis(lambda x, q: s[x][:, q], j, d, ups, chuva, I + h) @ w[d]
    return s["P"][:, K:] * 100


# horas avaliadas: todas as de 2026 com tudo transmitindo
BASE = np.array([i for i in range(K, N - 1) if MES[i] >= "2026" and not any(np.isnan(A[k][i - 20:i + 1]).any() for k in A) and R.entrada(i, 24) is not None])
PB, MB, AB = A["P"][BASE] * 100, MES[BASE], AG[BASE]
REAL = {h: np.array([A["P"][i + h] * 100 if i + h < N else np.nan for i in BASE]) for h in HS}
LG, LX = {}, {}
for h in HS:
    am = list(R.amostras("2024-01-01T00", "9999", h)); I = np.array([a[0] for a in am])
    LG[h] = somas(np.array([a[1] for a in am]), np.array([a[2] for a in am]), W[I], MES[I])
    LX[h] = np.array([R.entrada(i, h) for i in BASE], float)
PREP = {v: preparar(v) for v in VERS}


def curvas(ex, sel):
    """Previsões {nome: {h: cm}} nas posições sel de BASE, com modelos que não viram os meses ex."""
    out = {"fica": {h: PB[sel] for h in HS}, "linha": {h: PB[sel] + LX[h][sel] @ resolver(LG[h], ex) for h in HS}}
    for v in VERS:
        s = rodar(v, {d: resolver(G, ex) for d, G in PREP[v].items()}, BASE[sel]); out[v] = {h: s[:, h - 1] for h in HS}
        p = {h: .5 if h <= 12 else .5 * (24 - h) / 12 for h in HS}
        out["mist " + v] = {h: (1 - p[h]) * out["linha"][h] + p[h] * out[v][h] for h in HS}
    return out


NOMES = ["fica", "linha"] + list(VERS) + ["mist " + v for v in VERS]
EV = {"jan26": ("2026-01-25T00", "2026-01-30T00"), "fev26": ("2026-02-06T00", "2026-02-11T00"), "mar26": ("2026-03-10T00", "2026-03-15T00"),
      "out06": ("2026-10-04T00", "2026-10-09T00"), "out18": ("2026-10-16T00", "2026-10-20T00"), "out26": ("2026-10-24T00", "2026-10-28T00"),
      "nov09": ("2026-11-07T00", "2026-11-11T00"), "nov27": ("2026-11-25T00", "2026-11-30T07")}
TB = np.array([T[i] for i in BASE]); EB = np.array([next((e for e, (a, b) in EV.items() if a <= t < b), "") for t in TB])
FB = np.full(len(BASE), "", dtype="<U8")
for e, (a, b) in EV.items():
    pk = max((i for i in range(N) if a <= T[i] < b and g("P", i) is not None), key=lambda i: g("P", i)); s = EB == e
    FB[s] = np.where(BASE[s] < pk - 9, "subida", np.where(BASE[s] <= pk + 6, "topo", "descida"))


def quantil(v, w, q):
    o = np.argsort(v); c = np.cumsum(w[o]) / w.sum(); return v[o][min(np.searchsorted(c, q), len(v) - 1)]


if __name__ == "__main__":
    prv = {n: {h: np.full(len(BASE), np.nan) for h in HS} for n in NOMES}
    for m in MESES:
        s = np.where(MB == m)[0]
        if not len(s): continue
        c = curvas([m], s)
        for n in NOMES:
            for h in HS: prv[n][h][s] = c[n][h]
    print("horas:", len(BASE), "agitadas:", AB.sum(), "| agitadas por cheia:", {e: int(((EB == e) & AB).sum()) for e in EV})
    for h in HS:
        print(f"\n+{h}h{'':10}", *[f"{e:>6}" for e in EV], " | média cheias | subida topo descida (viés topo) | agit. fora | calmo")
        for n in NOMES:
            er = prv[n][h] - REAL[h]; ok = ~np.isnan(er); e = lambda q: np.abs(er[ok & q]).mean() if (ok & q).any() else np.nan
            pe = [e((EB == v) & AB) for v in EV]
            print(f"{n:13}", *[f"{v:6.1f}" for v in pe], f" | {np.nanmean(pe):6.1f} | ", *[f"{e((FB == f) & AB):5.1f}" for f in ("subida", "topo", "descida")],
                  f"({er[(FB == 'topo') & AB & ok].mean():+.1f}) | {e((EB == '') & AB):5.1f} | {e(~AB):4.1f}")

    # faixa: erros por classe (calmo, agitado, alto), cada mês com o mesmo peso
    cls = np.where(PB >= 272, 2, np.where(AB, 1, 0)); CAND = ["linha", "mist V0", "mist V1", "mist V2"]
    lim = {n: {h: np.full((len(BASE), 2), np.nan) for h in HS} for n in CAND}
    for m in MESES:
        te = MB == m
        if not te.any(): continue
        er = {n: {h: np.full(len(BASE), np.nan) for h in HS} for n in CAND}
        for m2 in MESES:
            s = np.where(MB == m2)[0]
            if m2 == m or not len(s): continue
            c = curvas([m, m2], s)
            for n in CAND:
                for h in HS: er[n][h][s] = REAL[h][s] - c[n][h]
        for n in CAND:
            for h in HS:
                for k in (0, 1, 2):
                    q = (cls == k) & ~np.isnan(er[n][h])
                    if not q.any(): continue
                    w = np.array([1 / (MB[q] == x).sum() for x in MB[q]])
                    lim[n][h][te & (cls == k)] = [quantil(er[n][h][q], w, .1), quantil(er[n][h][q], w, .9)]
    print("\nFAIXA (alvo 80%): acerto% / largura cm / nota (menor é melhor); só nov27 entre []")
    for nome, k in (("alto >=272", 2), ("agitado <272", 1), ("calmo", 0)):
        for h in HS:
            cel = []
            for n in CAND:
                r, L = REAL[h] - prv[n][h], lim[n][h]
                q = (cls == k) & ~np.isnan(r) & ~np.isnan(L[:, 0]); dentro = (r >= L[:, 0]) & (r <= L[:, 1])
                nota = (L[:, 1] - L[:, 0]) + 10 * np.maximum(L[:, 0] - r, 0) + 10 * np.maximum(r - L[:, 1], 0)
                nv = q & (EB == "nov27")
                cel.append(f"{n} {100 * dentro[q].mean():3.0f}/{(L[q, 1] - L[q, 0]).mean():5.1f}/{nota[q].mean():6.1f}" + (f" [{100 * dentro[nv].mean():.0f}]" if k == 2 else ""))
            print(f"{nome:13}+{h:2d}h ", " | ".join(cel))
