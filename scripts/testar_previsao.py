"""Confere se o painel (modelos/painel.html) e o robô de avisos (scripts/alertas.py) calculam a mesma
chance de cheia. A conta existe nos dois lugares; se um mudar sem o outro, o site mostra uma chance e o
robô avisa por outra.

Tira chanceDeSubir/chanceDeChegar do painel, roda no Node com casos variados (todas as versões do modelo,
níveis quebrados, rio subindo e descendo rio acima) e compara com alertas.calculadora.
Também confere se o gatilho rio acima do config.json aponta para uma régua que existe.

Uso: python scripts/testar_previsao.py   (precisa do Node; para com erro se houver diferença)
"""
import json, random, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import alertas, comum  # noqa: E402

html = (RAIZ / "modelos/painel.html").read_text(encoding="utf-8")
ini, fim = html.index("const sigmoide"), html.index("async function buscarPrevisao")
funcoes = html[ini:fim]

ini_l, fim_l = html.index("function tendenciaAtual"), html.index("function faixaTipica")
funcoes_linha = html[ini_l:fim_l]


def conferir_linha(bacia, P, modelo):
    """Confere a linha de previsão (linhaPrevista no painel × alertas.trajetoria no robô), que o robô
    grava no Supabase para comparar depois com o que o rio fez. Devolve quantos problemas achou."""
    if not modelo["passarela"].get("trajetoria"): return 0
    rnd = random.Random(2); casos = []; usam = 0
    for k in range(40):
        t1 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc) + timedelta(hours=rnd.randint(0, 24 * 300), minutes=rnd.choice([0, 10, 20, 30, 40, 50]))
        h_ini = (t1.astimezone(alertas.BRT).replace(minute=0) - timedelta(days=31)).replace(tzinfo=None)
        tempo = [(h_ini + timedelta(hours=j)).strftime("%Y-%m-%dT%H:00") for j in range(39 * 24)]
        media = [rnd.choice([0, 0, 0, rnd.uniform(0, 3), rnd.uniform(0, 15)]) for _ in tempo]
        base, sobe = rnd.uniform(80, 420), rnd.choice([0, rnd.uniform(-8, 12)])
        serie = [(t1 - timedelta(minutes=10 * n), base - sobe * n / 6 + rnd.uniform(-.5, .5)) for n in range(84, -1, -1)]
        versao = rnd.choice(["A", "B", "BP"]); dc6 = rnd.uniform(-40, 120)
        agora = t1 + timedelta(minutes=rnd.choice([3, 30, 150]))
        ctx = dict(tempo=tempo, media=media, versao=versao, dc6=dc6)
        ra = None
        if modelo["passarela"].get("rio_acima") and k % 3:   # 2 em 3 casos com as réguas rio acima transmitindo
            p0, b0, c0 = serie[-1][1], rnd.uniform(150, 600), rnd.uniform(140, 420)
            ra = {"p": {0: p0, 1: p0 - sobe, 3: p0 - 3 * sobe, 6: p0 - 6 * sobe},
                  "b": {h: b0 - rnd.uniform(-15, 40) * h / 3 for h in (3, 6, 12)} | {0: b0},
                  "c": {h: c0 - rnd.uniform(-20, 30) * h / 6 for h in (6, 12)} | {0: c0}}
            ctx["ra"] = ra
        ca = None
        if ra and modelo["passarela"]["rio_acima"].get("cascata") and k % 5:   # sem essas réguas, só a linha rio acima
            ca = {x: [v0 - rnd.uniform(-12, 30) * h / 3 for h in range(n + 1)] for x, v0, n in
                  (("P", p0, 3), ("E", rnd.uniform(150, 520), 6), ("B", b0, 6), ("J", rnd.uniform(140, 420), 12))}
            ctx["ca"] = ca; usam += p0 > modelo["passarela"]["rio_acima"]["cascata"]["nivel_cm"][0]
        py = alertas.trajetoria(modelo, serie, ctx, agora)
        casos.append(dict(tempo=tempo, media=media, ref={"H0": serie[-1][1], "t": t1.timestamp() * 1000, **({"dc6": dc6} if "B" in versao else {}), **({"ra": ra} if ra else {}), **({"ca": ca} if ca else {})},
                          leituras=[{"t": t.isoformat(), "nivel": v} for t, v in serie], agora=agora.timestamp() * 1000,
                          py=[list(p) for p in py] if py else None,
                          pico=alertas.pico_da_linha(py, serie[-1][1], t1.timestamp() * 1000) if ra else None))
    js = f"""const pad = n => String(n).padStart(2, "0");
const horaLocal = d => `${{d.getFullYear()}}-${{pad(d.getMonth() + 1)}}-${{pad(d.getDate())}}T${{pad(d.getHours())}}:00`;
const comNivel = ls => ls.filter(l => l.nivel != null), ms = l => new Date(l.t).getTime();
const P = {json.dumps(P)}, REGUAS_CIDADE = [P], estado = {{ estacao: P }}, config = {{ conversoes: {{}} }};
const prev = {{ modelo: {json.dumps(modelo)} }}, cache = {{}};
{funcoes_linha}
{html[html.index("function picoDaLinha"):html.index('// "por volta das 17h"')]}
const casos = {json.dumps([{k: v for k, v in c.items() if k not in ("py", "pico")} for c in casos])};
console.log(JSON.stringify(casos.map(c => {{
  prev.ref = c.ref; prev.dados = {{ tempo: c.tempo, media: c.media }}; cache[P] = {{ leituras: c.leituras }}; Date.now = () => c.agora;
  const u = c.leituras.at(-1), r = linhaPrevista({{ x: ms(u), y: u.nivel / 100 }});
  return {{ pico: picoDaLinha(c.ref), linha: r && r.pts.slice(1).map(p => [Math.round((p.x - ms(u)) / 36e5), p.lo, p.md, p.hi]) }};
}})));"""
    import os
    r = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "TZ": "America/Sao_Paulo"})
    if r.returncode:
        print(f"{bacia}: erro ao rodar a linha do painel no Node:\n{r.stderr}"); return 1
    probs, pior = 0, 0
    for c, saida in zip(casos, json.loads(r.stdout)):
        pj, a, b = saida["linha"], saida["pico"], c["pico"]
        if (a is None) != (b is None) or (a and max(abs(a[k] - b[k]) for k in b) > 1e-6):
            print(f"{bacia}: pico das 48 h diferente: painel {a}, robô {b}"); probs += 1
        if (pj is None) != (c["py"] is None) or (pj and len(pj) != len(c["py"])):
            print(f"{bacia}: linha com tamanho diferente: painel {pj and len(pj)}, robô {c['py'] and len(c['py'])}"); probs += 1; continue
        for a, b in zip(pj or [], c["py"] or []):
            d = max(abs(x - y) for x, y in zip(a, b)); pior = max(pior, d)
            if d > 1e-9:
                if probs < 5: print(f"{bacia}: linha diferente em {a[0]} h: painel {a[1:]}, robô {b[1:]}")
                probs += 1; break
    print(f"{bacia}: linha de previsão, {len(casos)} casos ({usam} com a cascata), maior diferença painel × robô {pior:.1e} m")
    return probs


def conferir_resumo(bacia, modelo):
    """Confere a conta única da previsão (calcularPrevisao no painel × alertas.calcular_previsao no robô): o quadro,
    o gráfico e os avisos usam ela. Devolve quantos problemas achou."""
    pm = modelo["passarela"]; rnd = random.Random(4); casos = []
    versoes = [v for v in ("A", "B", "P", "BP") if f"pesos_{v}" in pm]
    for k in range(40):
        H0 = rnd.uniform(60, 400)
        x = dict(p24=rnd.choice([0, rnd.uniform(0, 120)]), p72=rnd.uniform(0, 250), api=rnd.uniform(0, 400),
                 versao=versoes[k % len(versoes)], dc6=rnd.uniform(-40, 120), dc12=rnd.uniform(-60, 180),
                 pluv={f"l{h}": rnd.uniform(0, 30 * h ** .5) for h in (6, 12, 24, 72)})
        base = rnd.choice([0, rnd.uniform(0, 40), rnd.uniform(0, 140)])
        fs = [max(0, base + rnd.uniform(-20, 30)) for _ in range(rnd.choice([1, 31]))]
        md = H0 + rnd.uniform(-5, 150)
        pico = {"md": md, "lo": md - rnd.uniform(0, 30), "hi": md + rnd.uniform(0, 90), "em24": md, "x": 1.8e12 + k * 36e5} if k % 2 else None
        agitado = k % 4 < 2
        niveis = [[f"n{i}", v] for i, v in enumerate([192, 232, 272, 312, 460])]
        py = alertas.calcular_previsao(pm, H0, x, fs, pico, agitado, niveis)
        casos.append(dict(H0=H0, x=x, fs=fs, pico=pico, agitado=agitado, niveis=niveis, py=py))
    js = f"""const prev = {{ modelo: {json.dumps(modelo)} }};
{funcoes}
const casos = {json.dumps([{k: v for k, v in c.items() if k != "py"} for c in casos])};
console.log(JSON.stringify(casos.map(c => calcularPrevisao(c.H0, c.x, c.fs, c.pico, c.agitado, c.niveis.map(([chave, cm]) => ({{ chave, cm }})), []))));"""
    r = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        print(f"{bacia}: erro ao rodar calcularPrevisao no Node: {r.stderr}"); return 1
    probs, pior = 0, 0
    for c, pj in zip(casos, json.loads(r.stdout)):
        py = c["py"]
        d = max([abs(py["probs"][k] - pj["probs"][k]) for k in py["probs"]] + [abs(py[k] - pj[k]) for k in ("provavel", "alto", "peso")]
                + [0 if py["quando"] == pj["quando"] else 1])
        pior = max(pior, d)
        if d > 1e-9:
            if probs < 5: print(f"{bacia}: resumo diferente: painel {pj}, robô {py}")
            probs += 1
    print(f"{bacia}: quadro de previsão, {len(casos)} casos, maior diferença painel × robô {pior:.1e}")
    return probs


def conferir_entradas():
    """Confere a leitura das réguas para a linha rio acima (entradasRioAcima × alertas.entradas_rio_acima),
    com falhas de transmissão e horários quebrados. Devolve quantos problemas achou."""
    import os
    rnd = random.Random(3); casos = []
    for k in range(60):
        agora = datetime(2026, 3, 1, tzinfo=timezone.utc) + timedelta(minutes=rnd.randint(0, 60 * 24 * 200))
        def serie():
            fim = agora - timedelta(minutes=rnd.choice([0, 7, 25, 90, 130]))
            ls = [(fim - timedelta(minutes=10 * n + rnd.choice([0, 0, 3])), rnd.uniform(50, 500)) for n in range(rnd.choice([10, 90, 120]), -1, -1)]
            return [x for x in ls if rnd.random() > rnd.choice([0, 0, .3, .8])]
        s = [serie() for _ in range(3)]
        py = alertas.entradas_rio_acima(*s, agora)
        s4 = s + [serie()]; py4 = alertas.entradas_cascata(*s4, agora)
        casos.append(dict(agora=agora.timestamp() * 1000, s=[[{"t": t.isoformat(), "nivel": v} for t, v in x] for x in s4],
                          py=json.loads(json.dumps([py, py4]))))
    js = f"""const comNivel = ls => ls.filter(l => l.nivel != null), ms = l => new Date(l.t).getTime();
{html[html.index("function valorAntes"):html.index("function linhaPrevista")]}
const casos = {json.dumps([{k: v for k, v in c.items() if k != "py"} for c in casos])};
console.log(JSON.stringify(casos.map(c => {{ Date.now = () => c.agora; return [entradasRioAcima(...c.s.slice(0, 3)), entradasCascata(...c.s)]; }})));"""
    r = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8", env={**os.environ})
    if r.returncode: print(f"erro ao rodar entradasRioAcima no Node:\n{r.stderr}"); return 1
    probs = sum(1 for c, pj in zip(casos, json.loads(r.stdout)) if pj != c["py"])
    print(f"entradas da linha rio acima: {len(casos)} casos ({sum(c['py'][0] is not None for c in casos)} completos, {sum(c['py'][1] is not None for c in casos)} da cascata), {probs} diferença(s) painel × robô")
    return probs


erros = conferir_entradas()
for bacia in comum.bacias():
    cfg = comum.config(bacia)
    if not cfg.get("previsao"): continue
    modelo = json.loads((comum.pasta(bacia) / cfg["previsao"]["modelo"]).read_text(encoding="utf-8"))
    pm = modelo.get("passarela")
    if not pm: continue
    gat = cfg["previsao"].get("gatilho")
    if gat:
        est = comum.estacoes(cfg)
        if gat["estacao"] not in est or not {"sobe_cm", "horas"} <= gat.keys():
            print(f"{bacia}: gatilho mal configurado: {gat}"); erros += 1

    rnd = random.Random(1); casos = []
    versoes = [v for v in ("A", "B", "P", "BP") if f"pesos_{v}" in pm]
    for k in range(200):
        versao = versoes[k % len(versoes)]
        x = dict(H0=rnd.uniform(60, 400), p24=rnd.choice([0, rnd.uniform(0, 120)]), p72=rnd.uniform(0, 250),
                 api=rnd.uniform(0, 400), f48=rnd.choice([0, rnd.uniform(0, 150)]), versao=versao,
                 dc6=rnd.uniform(-40, 120), dc12=rnd.uniform(-60, 180),
                 pluv={f"l{h}": rnd.uniform(0, 30 * h ** .5) for h in (6, 12, 24, 72)})
        x["L"] = x["H0"] + rnd.choice([5, 37.5, rnd.uniform(0, 350)])
        casos.append(x)

    js = f"""const prev = {{ modelo: {json.dumps(modelo)} }};
{funcoes}
const casos = {json.dumps(casos)};
console.log(JSON.stringify(casos.map(c => chanceDeChegar(c.H0, c, c.f48, c.L))));"""
    r = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        print(f"{bacia}: erro ao rodar o painel no Node:\n{r.stderr}"); erros += 1; continue
    painel = json.loads(r.stdout)
    pior = 0
    for c, pj in zip(casos, painel):
        chance = alertas.calculadora(pm, c["versao"], c["H0"], c["f48"], c["p24"], c["p72"], c["api"], c["dc6"], c["dc12"], c["pluv"])
        pp = chance(c["L"] - c["H0"])
        pior = max(pior, abs(pp - pj))
        if abs(pp - pj) > 1e-9 and erros < 10:
            print(f"{bacia}: diferença na versão {c['versao']}: painel {pj:.6f}, robô {pp:.6f} (H0 {c['H0']:.1f}, alvo {c['L']:.1f})")
            erros += 1
    print(f"{bacia}: {len(casos)} casos, maior diferença painel × robô {pior:.1e}")
    erros += conferir_resumo(bacia, modelo)
    erros += conferir_linha(bacia, cfg["principal"], modelo)

sys.exit(f"{erros} problema(s)" if erros else 0)
