"""Baixa o histórico das estações (ANA e SP Águas) de cada bacia e salva em public/<bacia>/historico/.

Formato: public/<bacia>/historico/<codigo>/<AAAA-MM>.json  (um arquivo por mês)
         public/<bacia>/historico/<codigo>/diario.json     (resumo por dia)
         public/<bacia>/historico/index.json               (meses disponíveis por estação)

Uso:
  python scripts/coletar.py                                   # todas as bacias, mês atual e anterior (roda todo dia no GitHub)
  python scripts/coletar.py --bacia paraibuna --desde 2024-01 # carga inicial de uma bacia nova
  python scripts/coletar.py --bacia paraitinga --desde 2018-01 --estacao sp664   # só uma estação
"""

import argparse
import json
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comum  # noqa: E402
from comum import buscar_ana  # noqa: E402

HOJE = datetime.now(timezone(timedelta(hours=-3))).date()


def meses(desde):
    atual = desde.replace(day=1)
    while atual <= HOJE:
        yield atual
        atual = (atual + timedelta(days=32)).replace(day=1)


def ultimo_dia(mes):
    return (mes + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def baixar_mes(codigo, mes, tentativas=3):
    for n in range(tentativas):
        try:
            leituras = buscar_ana(codigo, mes, ultimo_dia(mes))
            prefixo = mes.strftime("%Y-%m")
            return [
                [l["t"][:16], l["nivel"], l["vazao"], l["chuva"]]
                for l in leituras
                if l["t"].startswith(prefixo)
            ]
        except Exception as erro:
            print(f"  erro ({erro}), tentativa {n + 1}/{tentativas}")
            time.sleep(5 * (n + 1))
    raise RuntimeError(f"Não foi possível baixar {codigo} {mes:%Y-%m}")


SIBH = "https://cth.daee.sp.gov.br/sibh/api/v2/measurements"


def baixar_mes_sibh(est, mes, tentativas=3):
    """SP Águas (SIBH): leituras a cada 10 min, em UTC. Guarda de hora em hora (hora de Brasília):
    nível = leitura da hora cheia (ou a mais próxima dentro da hora); chuva = soma da hora."""
    ini = datetime(mes.year, mes.month, 1) + timedelta(hours=3)          # 00h de Brasília em UTC
    fim = datetime.combine(ultimo_dia(mes), datetime.min.time()) + timedelta(days=1, hours=3)
    ids = [i for i in (est.get("id_nivel"), est.get("id_chuva")) if i]   # pluviômetro avulso não tem régua
    q = "&".join(f"station_prefix_ids[]={i}" for i in ids)
    url = f"{SIBH}?{q}&start_date={ini:%Y-%m-%dT%H:%M}&end_date={fim:%Y-%m-%dT%H:%M}"
    for n in range(tentativas):
        try:
            dados = json.load(urllib.request.urlopen(url, timeout=600))["measurements"]
            break
        except Exception as erro:
            print(f"  erro ({erro}), tentativa {n + 1}/{tentativas}")
            time.sleep(10 * (n + 1))
    else:
        raise RuntimeError(f"Não foi possível baixar {est['codigo']} {mes:%Y-%m}")
    horas = {}
    for m in dados:
        if m["value"] is None:
            continue
        t = datetime.strptime(m["date"], "%Y/%m/%d %H:%M") - timedelta(hours=3)
        if t.strftime("%Y-%m") != mes.strftime("%Y-%m"):
            continue
        k = t.strftime("%Y-%m-%dT%H:00")
        h = horas.setdefault(k, {"nivel": None, "min": 99, "chuva": None})
        if est.get("id_nivel") and str(m["station_prefix_id"]) == str(est["id_nivel"]):
            if t.minute < h["min"]:
                h["nivel"], h["min"] = round(float(m["value"]), 1), t.minute
        elif 0 <= float(m["value"]) <= 50:   # mais de 50 mm em 10 min é erro do pluviômetro
            h["chuva"] = round((h["chuva"] or 0) + float(m["value"]), 1)
    return [[k, h["nivel"], None, h["chuva"]] for k, h in sorted(horas.items())]


def sem_picos_falsos(linhas, salto=100):
    """Remove leituras isoladas absurdas (sobe e desce mais de `salto` cm entre vizinhas).

    Ex.: a régua marca 1,80 m, depois 7,02 m, depois 1,81 m — erro do sensor, não cheia.
    """
    linhas = [l for l in linhas if l[1] is None or l[1] >= 0]  # nível negativo é erro
    pontos = [l for l in linhas if l[1] is not None]
    hora = lambda l: datetime.strptime(l[0], "%Y-%m-%dT%H:%M")
    ruins = set()

    # Sensor travado: salta mais de 3 m em até 2 h e depois volta ao nível de antes (em até 3 dias).
    # Uma cheia de verdade sobe aos poucos (a de fev/2026 em Natividade subiu no máximo 2 m/h).
    i = 1
    while i < len(pontos):
        antes = pontos[i - 1]
        if abs(pontos[i][1] - antes[1]) > 300 and (hora(pontos[i]) - hora(antes)).total_seconds() <= 7200:
            for k in range(i + 1, len(pontos)):
                if (hora(pontos[k]) - hora(pontos[i])).total_seconds() > 72 * 3600:
                    break
                if abs(pontos[k][1] - antes[1]) <= 50 and abs(pontos[k][1] - pontos[k - 1][1]) > 300:
                    ruins.update(p[0] for p in pontos[i:k])
                    i = k
                    break
        i += 1

    # Sensor travado: depois de um salto de mais de 2 m, o mesmo valor se repete por 6 leituras ou mais
    # (ex.: régua volta de uma falha marcando 10,31 m fixos). Cheia de verdade não fica parada no mesmo milímetro.
    i = 1
    while i < len(pontos):
        if abs(pontos[i][1] - pontos[i - 1][1]) > 200:
            k = i
            while k + 1 < len(pontos) and pontos[k + 1][1] == pontos[i][1]: k += 1
            if k - i + 1 >= 6:
                ruins.update(p[0] for p in pontos[i:k + 1]); i = k
        i += 1
    # o mesmo valor travado reaparecendo em trechos curtos também sai
    travados = {p[1] for p in pontos if p[0] in ruins}
    for i in range(1, len(pontos)):
        if pontos[i][1] in travados and (pontos[i - 1][0] in ruins or abs(pontos[i][1] - pontos[i - 1][1]) > 200):
            ruins.add(pontos[i][0])

    for i in range(1, len(pontos) - 1):
        # só vale para leituras próximas; em estações com 2 leituras/dia uma subida grande pode ser real
        if (hora(pontos[i + 1]) - hora(pontos[i - 1])).total_seconds() > 4 * 3600:
            continue
        ant, atual, prox = pontos[i - 1][1], pontos[i][1], pontos[i + 1][1]
        if (atual - ant > salto and atual - prox > salto) or (ant - atual > salto and prox - atual > salto):
            ruins.add(pontos[i][0])
    return [l for l in linhas if l[0] not in ruins]


def sem_defeito(linhas, est):
    """Tira o nível dos dias em que a régua esteve com defeito (config: "defeito" = [[de, até], …]); a chuva fica.
    O dado original continua nos arquivos mensais."""
    ruim = est.get("defeito") or ()
    return [[r[0], None, None, None, None, None, r[6], 0] if any(a <= r[0] <= b for a, b in ruim) else r for r in linhas]


def conversores(comum_, falta):
    """Para cada dia de `falta`, a função que converte o nível da outra régua para esta.
    comum_ = {dia: (linha da outra, linha desta)} nos dias em que as duas transmitiram.
    Curva: mediana por faixa de nível (médias e máximos do dia), que segue as cheias melhor que uma reta; em cada
    buraco, soma o desvio mediano dos 60 dias antes e depois (o zero das réguas muda com o tempo). Sem 200 dias
    em comum, não converte."""
    if len(comum_) < 200: return {}
    from bisect import bisect_right
    from statistics import median
    pts = sorted((o[k], d[k]) for o, d in comum_.values() for k in (2, 3))
    X, Y, i = [], [], 0
    while i < len(pts):      # faixas de 10 cm ou mais, com 15 pontos ou mais
        j = i
        while j < len(pts) and (j - i < 15 or pts[j][0] - pts[i][0] < 10): j += 1
        if len(pts) - j < 15: j = len(pts)
        X.append(median(p[0] for p in pts[i:j])); Y.append(max([median(p[1] for p in pts[i:j])] + Y[-1:])); i = j
    if len(X) < 5: return {}
    incl = lambda a, b: min(max((Y[b] - Y[a]) / (X[b] - X[a]), .8), 1.25)
    ini, fim = incl(0, min(5, len(X) - 1)), incl(-4, -1)
    def curva(v):
        if v <= X[0]: return Y[0] + ini * (v - X[0])
        if v >= X[-1]: return Y[-1] + fim * (v - X[-1])
        k = bisect_right(X, v); return Y[k - 1] + (Y[k] - Y[k - 1]) * (v - X[k - 1]) / (X[k] - X[k - 1])
    desvios = {date.fromisoformat(d): b[2] - curva(a[2]) for d, (a, b) in comum_.items()}
    blocos = []
    for d in falta:          # dias seguidos no mesmo buraco
        x = date.fromisoformat(d)
        if blocos and (x - date.fromisoformat(blocos[-1][-1])).days <= 1: blocos[-1].append(d)
        else: blocos.append([d])
    saida = {}
    for b in blocos:
        a, z = date.fromisoformat(b[0]) - timedelta(days=60), date.fromisoformat(b[-1]) + timedelta(days=60)
        perto = [v for x, v in desvios.items() if a <= x <= z]
        aj = median(perto) if len(perto) >= 10 else 0
        for d in b: saida[d] = lambda v, aj=aj: curva(v) + aj
    return saida


def gerar_diario(bacia, codigo):
    """Resume os arquivos mensais em um arquivo diário e completa os dias sem leitura
    com uma régua vizinha convertida (config: "preencher_com")."""
    PASTA = comum.pasta(bacia) / "historico"
    estacoes = comum.estacoes(comum.config(bacia))
    est = estacoes.get(codigo, {})
    saida = sem_defeito(resumo_diario(PASTA / codigo), est)
    fontes = {}   # dia completado -> régua de onde veio
    proprios = {r[0]: r for r in saida}
    por_dia = dict(proprios)
    for pc in est.get("preencher_com") or []:     # em ordem de preferência
        if not (PASTA / pc["codigo"]).exists(): continue
        ruim = tuple(pc.get("ignorar") or ())     # meses (AAAA-MM) em que a outra régua esteve com defeito
        outra = {r[0]: r for r in sem_defeito(resumo_diario(PASTA / pc["codigo"]), estacoes.get(pc["codigo"], {})) if r[7] >= 6 and r[2] is not None and r[0][:7] not in ruim}
        falta = sorted(d for d in outra if d >= pc.get("desde", "") and d not in fontes and (d not in proprios or proprios[d][7] < 6))
        if not falta: continue
        comum_ = {d: (outra[d], proprios[d]) for d in outra if d in proprios and proprios[d][7] >= 6 and proprios[d][2] is not None}
        for d, f in conversores(comum_, falta).items():
            r, atual = outra[d], proprios.get(d)
            por_dia[d] = [d, *(round(f(x), 1) for x in r[1:4]), None, None, atual[6] if atual else None, r[7]]
            fontes[d] = pc["codigo"]
    saida = [por_dia[d] for d in sorted(por_dia)]
    preenchidos = sorted(fontes)
    (PASTA / codigo / "diario.json").write_text(
        json.dumps({
            "estacao": codigo,
            "campos": ["dia", "nivel_min", "nivel_med", "nivel_max", "vazao_med", "vazao_max", "chuva", "leituras"],
            "preenchidos": {"com": fontes[preenchidos[0]], "dias": preenchidos, "fontes": fontes} if preenchidos else None,
            "dados": saida,
        }, separators=(",", ":")),
        encoding="utf-8",
    )
    print(f"{bacia}/{codigo}: resumo diário com {len(saida)} dias ({len(preenchidos)} completados)")


def resumo_diario(pasta_estacao):
    linhas = []
    for arquivo in sorted(pasta_estacao.glob("????-??.json")):
        linhas += json.loads(arquivo.read_text(encoding="utf-8"))["dados"]
    linhas = sem_picos_falsos(sorted(linhas))

    dias = {}
    for t, nivel, vazao, chuva in linhas:
        dias.setdefault(t[:10], []).append((nivel, vazao, chuva))

    saida = []
    for dia in sorted(dias):
        niveis = [n for n, _, _ in dias[dia] if n is not None]
        vazoes = [v for _, v, _ in dias[dia] if v is not None and 0 <= v < 9000]  # 9999 = código de "sem dado"
        chuvas = [c for _, _, c in dias[dia] if c is not None and 0 <= c <= 150]   # > 150 mm/h é erro do sensor
        if not niveis and not chuvas:
            continue
        r = lambda x, casas=1: None if x is None else round(x, casas)
        saida.append([
            dia,
            r(min(niveis)) if niveis else None,
            r(sum(niveis) / len(niveis)) if niveis else None,
            r(max(niveis)) if niveis else None,
            r(sum(vazoes) / len(vazoes), 2) if vazoes else None,
            r(max(vazoes), 2) if vazoes else None,
            r(sum(chuvas)) if chuvas else None,
            len(niveis),
        ])
    return saida


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bacia", help="só esta bacia (id de public/bacias.json); padrão: todas")
    p.add_argument("--desde", help="AAAA-MM: primeiro mês a baixar (padrão: mês anterior)")
    p.add_argument("--estacao", help="baixa só esta estação (código do config.json)")
    args = p.parse_args()
    if args.desde:
        inicio = datetime.strptime(args.desde, "%Y-%m").date()
    else:
        inicio = (HOJE.replace(day=1) - timedelta(days=1)).replace(day=1)
    falhas = tentados = 0
    for bacia in [args.bacia] if args.bacia else comum.bacias():
        f, n = coletar_bacia(bacia, inicio, args.estacao)
        falhas += f; tentados += n
    # uma fonte instável (a ANA às vezes não responde) não pode travar o resto: as outras estações são
    # salvas e o site é publicado. Só para com erro (e o GitHub manda e-mail) se nada foi baixado.
    if falhas and falhas == tentados:
        sys.exit(f"nenhum mês baixado ({falhas} falhas)")
    if falhas:
        print(f"::warning::{falhas} de {tentados} meses não foram baixados; os dados já salvos foram mantidos")


def coletar_bacia(bacia, inicio, so_estacao=None):
    PASTA = comum.pasta(bacia) / "historico"
    config = comum.config(bacia)
    estacoes = [e for rio in config["rios"] for e in rio["estacoes"] if e.get("guardar_historico", True)]
    estacoes += config.get("pluviometros", [])   # só chuva: entram nas regiões de chuva do painel
    if so_estacao:
        estacoes = [e for e in estacoes if e["codigo"] == so_estacao]
    codigos = [e["codigo"] for e in estacoes]
    falhas = tentados = 0

    for est in estacoes:
        codigo = est["codigo"]
        pasta = PASTA / codigo
        pasta.mkdir(parents=True, exist_ok=True)
        desde = max(inicio, datetime.strptime(est.get("historico_desde", "2000-01"), "%Y-%m").date())
        for mes in meses(desde):
            tentados += 1
            try:
                linhas = baixar_mes_sibh(est, mes) if est.get("fonte") == "spaguas" else baixar_mes(codigo, mes)
            except RuntimeError as erro:
                print(f"::warning::{bacia}: {erro}")
                falhas += 1
                continue
            arquivo = pasta / f"{mes:%Y-%m}.json"
            if not linhas:
                print(f"{bacia}/{codigo} {mes:%Y-%m}: sem leituras")
                continue
            antigo = json.loads(arquivo.read_text(encoding="utf-8"))["dados"] if arquivo.exists() else []
            if len(linhas) < len(antigo):
                # a ANA às vezes responde incompleto; nunca troca dados bons por menos dados
                print(f"{bacia}/{codigo} {mes:%Y-%m}: resposta menor que a salva ({len(linhas)} < {len(antigo)}), mantendo")
                continue
            conteudo = json.dumps(
                {"estacao": codigo, "mes": f"{mes:%Y-%m}", "campos": ["t", "nivel", "vazao", "chuva"], "dados": linhas},
                ensure_ascii=False, separators=(",", ":"),
            )
            if not arquivo.exists() or arquivo.read_text(encoding="utf-8") != conteudo:
                arquivo.write_text(conteudo, encoding="utf-8")
                print(f"{bacia}/{codigo} {mes:%Y-%m}: {len(linhas)} leituras salvas")

    for codigo in codigos:
        if (PASTA / codigo).exists():
            gerar_diario(bacia, codigo)

    indice = {
        pasta.name: sorted(f.stem for f in pasta.glob("????-??.json"))
        for pasta in sorted(PASTA.iterdir()) if pasta.is_dir()
    }
    (PASTA / "index.json").write_text(
        json.dumps({"atualizado_em": HOJE.isoformat(), "meses": indice}, separators=(",", ":")), encoding="utf-8"
    )
    return falhas, tentados


if __name__ == "__main__":
    main()
