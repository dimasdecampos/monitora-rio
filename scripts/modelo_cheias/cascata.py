"""Cascata da Passarela com o rio alto: Barro Vermelho (4 h) e Rio Jacuí (10 h) movem a Estrada do Ribeira, e ela
(4 h) move a Passarela, hora a hora. Sem chuva; Barro e Jacuí seguem a própria tendência, freando.

Entra na linha rio acima só com a Passarela acima de 2,32 m (peso cresce até 2,72 m): 50% até 12 h, caindo a zero em
24 h. Sem alguma dessas réguas, vale só a linha rio acima. Teste: testar_cascata.py.
Mesma conta em modelos/painel.html (cascataRioAcima).

Uso: python cascata.py [--gravar]   (precisa de numpy; rode depois de rio_acima.py --gravar, que apaga esta parte)
"""
import json, sys
import testar_cascata as C

if __name__ == "__main__":
    prep = C.preparar("V0")
    ra = C.R.site["passarela"]["rio_acima"]
    ra["cascata"] = {"versao": C.R.datetime.now().date().isoformat(), "treino": f"até {C.R.fim[:10]}",
                     "estacoes": {"E": "sp35388", "B": "sp662", "J": "sp820"}, "atraso_h": {"B": 4, "J": 10, "E": 4}, "freio_h": 6,
                     "nivel_cm": [232, 272], "peso": .5, "cheio_ate_h": 12, "some_em_h": 24,
                     "pesos": {d: [round(float(v), 8) for v in C.resolver(G, ())] for d, G in prep.items()}}
    print(json.dumps(ra["cascata"], indent=1))
    if "--gravar" in sys.argv:
        json.dump(C.R.site, open(C.R.MODELO, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("gravado em", C.R.MODELO)
