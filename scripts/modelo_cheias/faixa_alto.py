"""Faixa da linha rio acima com o rio alto (Passarela >= 2,72 m, emergência). A curva e os pesos não mudam.

Por quê: a faixa de rio_acima.py sai dos erros do próprio treino, sem separar o rio alto; fora do treino, com a
Passarela em 2,72 m ou mais, ela acertou 47–66% das vezes (devia ~80%) e em 27/11/2026, no topo, 0% em 6 h.
Aqui os erros vêm de modelos que não viram o mês previsto, só de horas com o rio alto, e cada mês pesa igual.
Teste (nem a curva nem a faixa veem o mês avaliado; 7 meses de dez/2024 a nov/2026): README, "Previsão de cheias".

Uso: python faixa_alto.py [--gravar]   (precisa de numpy; rode depois de rio_acima.py --gravar, que apaga esta faixa)
"""
import json, sys
import numpy as np
import rio_acima as R

ALTO = 272


def quantil(v, w, q):
    o = np.argsort(v); c = np.cumsum(w[o]) / w.sum()
    return float(v[o][min(np.searchsorted(c, q), len(v) - 1)])


def faixa(h):
    am = list(R.amostras("2024-01-01T00", "9999", h))
    X, Y = np.array([a[1] for a in am]), np.array([a[2] for a in am])
    mes = np.array([R.T[a[0]][:7] for a in am]); alto = np.array([R.g("P", a[0]) >= ALTO for a in am])
    w = np.array([10. if R.agitado(a[0]) else 1. for a in am])
    r, pesos = [], []
    for m in sorted(set(mes[alto])):
        tr, te = mes != m, (mes == m) & alto
        A = (X[tr].T * w[tr]) @ X[tr]
        A += np.diag(np.r_[0, np.full(X.shape[1] - 1, 1e-4 * w[tr].sum())])
        e = Y[te] - X[te] @ np.linalg.solve(A, (X[tr].T * w[tr]) @ Y[tr])
        r.append(e); pesos.append(np.full(len(e), 1 / len(e)))
    r, pesos = np.concatenate(r), np.concatenate(pesos)
    return [round(quantil(r, pesos, q), 1) for q in R.QS], len(r)


if __name__ == "__main__":
    ra = R.site["passarela"]["rio_acima"]
    for pz in ra["prazos"]:
        q, n = faixa(pz["h"])
        pz["faixas"]["alto"] = [{"ate": 1e9, "q": q}]
        print(f"{pz['h']:3d} h  borda de baixo {q[1]:+6.1f}  borda de cima {q[5]:+6.1f}  ({n} horas)")
    ra["alto_cm"] = ALTO
    if "--gravar" in sys.argv:
        json.dump(R.site, open(R.MODELO, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("gravado em", R.MODELO)
