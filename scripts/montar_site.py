"""Monta o site: copia o painel e o modo TV (pasta modelos/) para a pasta de cada bacia.

Cada bacia listada em public/bacias.json tem sua pasta (public/<id>/) com config.json e
historico/. Este script gera, em cada uma:
  index.html            <- modelos/painel.html (com título, descrição e prévia de link do rio, para o Google e o WhatsApp)
  tv.html               <- modelos/tv.html
  manifest.webmanifest  <- modelos/manifest.webmanifest (com o nome do rio)
e atualiza os atalhos do app (public/manifest.webmanifest, o do app da Play Store) com a
lista de bacias. Gera também public/sitemap.xml (para o Google) com as páginas públicas.

Também confere se cada config.json está coerente (régua principal existe, réguas da
cidade têm conversão etc.) e para com erro se não estiver.

Os arquivos gerados não vão para o git (.gitignore); o GitHub Actions roda este script
antes de publicar. Localmente, o server.py serve os modelos direto, sem precisar rodar.

Uso:  python scripts/montar_site.py
"""
import html
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PUBLIC = RAIZ / "public"
MODELOS = RAIZ / "modelos"
SITE = "https://rio.slparaitinga.com/"
IMAGEM = SITE + "divulgacao/compartilhar.jpg"   # prévia de link 1200×630 (WhatsApp, Facebook, Google)


def textos_seo(cfg):
    """Título e descrição do painel de um rio (o painel repete o mesmo título pelo JavaScript)."""
    titulo = f"{cfg['rio']} hoje: nível e cheias em {cfg['cidade']}"
    descricao = (f"Nível do {cfg['rio']} em {cfg['cidade']} agora: régua em tempo real, chuva na bacia, "
                 f"previsão de cheia e avisos no celular. Dados oficiais da SP Águas e da ANA.")
    return titulo, descricao


def metros(cm):
    return f"{cm / 100:.2f}".replace(".", ",") + " m"


def perguntas(cfg, b):
    """Perguntas e respostas (texto puro) que o painel mostra em HTML puro, para o Google ler sem rodar JavaScript.
    Os números vêm do config.json da bacia, então nunca ficam diferentes do painel."""
    rio, cidade = cfg["rio"], cfg["cidade"]
    est = next(e for r in cfg["rios"] for e in r["estacoes"] if e["codigo"] == cfg["principal"])
    cotas = est.get("cotas_cm") or {}
    nomes = {"atencao": "Atenção", "alerta": "Alerta", "emergencia": "Emergência", "extravasamento": "Transbordamento"}
    nomes.update((cfg.get("faixas") or {}).get("nomes") or {})
    oficial = est.get("cotas_oficiais")
    qs = [(f"Como ver o nível do {rio} agora?",
           f"Este painel mostra, em tempo real, a régua «{est['nome']}», com atualização a cada 10 a 15 minutos, "
           f"o gráfico das últimas horas, a chuva na bacia e a previsão de cheia para {cidade}. Não precisa instalar nada: "
           f"abre direto no navegador, e também há o app para celular.")]
    ordem = [k for k in ("atencao", "alerta", "emergencia", "extravasamento") if k in cotas]
    if ordem:
        lista = ", ".join(f"{nomes.get(k, k).lower()} a {metros(cotas[k])}" for k in ordem)
        origem = ("São as cotas oficiais da SP Águas, as mesmas do SAISP." if oficial else
                  "São cotas provisórias, estimadas pelo histórico, e não oficiais.")
        qs.append((f"Em que nível o {rio} chega ao risco de cheia em {cidade}?",
                   f"Na régua «{est['nome']}», {lista}. {origem}"))
    refs = est.get("referencias") or []
    if refs:
        def marca(r):
            data, _, o_que = r["texto"].partition(" — ")
            o_que = re.sub(r"\s*\([^)]*\)", "", o_que) if o_que else data   # tira o "(≈ … na régua da ANA)"
            return f"{o_que} em {data} (régua em {metros(r['cm'])})" if o_que != data else r["texto"]
        qs.append((f"Quando a água do {rio} chega às ruas de {cidade}?",
                   "Marcas já registradas: " + "; ".join(marca(r) for r in refs) + ". O painel mostra o que alaga em cada nível."))
    qs += [("De onde vêm os dados?",
            "Os níveis e a chuva são das estações oficiais da SP Águas (SIBH e SAISP) e da ANA (Hidrotelemetria), lidos direto das fontes. "
            "A previsão de chuva é do Open-Meteo. A previsão de cheia é cálculo próprio, experimental."),
           ("Como receber o aviso de cheia no celular?",
            "No painel, abra «Receber avisos», escolha a partir de qual cota quer ser avisado e toque em «Avisar neste aparelho». O aviso chega no celular quando o rio chega a essa cota. É grátis."),
           ("A previsão de cheia é oficial?",
            "Não. Os níveis e as cotas são oficiais, mas a previsão, o «o que alaga» e as faixas da cidade são cálculo próprio, experimental, "
            "e podem ter erros ou atrasos. Em risco, siga a Defesa Civil (199) e os Bombeiros (193).")]
    return qs


def faq_html(qs):
    itens = "".join(f"<h3>{html.escape(q)}</h3><p>{html.escape(a)}</p>" for q, a in qs)
    return ('<section class="card largo sobre faq" data-vista="inicio" aria-labelledby="tituloFaq">'
            f'<h2 id="tituloFaq">Perguntas frequentes</h2>{itens}</section>')


def painel_com_seo(modelo, b, cfg):
    """Troca o título e a descrição genéricos do modelo pelos do rio e põe endereço canônico, prévia de link
    (WhatsApp, Facebook) e dados estruturados. Bacias ocultas ficam fora do Google (noindex)."""
    titulo, descricao = textos_seo(cfg)
    url = f"{SITE}{b['id']}/"
    t, d = html.escape(titulo), html.escape(descricao)
    antigo_t, antigo_d = "<title>Monitor do Rio</title>", '<meta name="description" content="Nível, chuva, previsão e avisos de cheia em tempo real, com dados da SP Águas e da ANA">'
    if antigo_t not in modelo or antigo_d not in modelo:
        sys.exit("modelos/painel.html: título ou descrição mudaram; atualize painel_com_seo em montar_site.py")
    qs = perguntas(cfg, b)
    pagina = {"@type": "WebPage", "@id": f"{url}#pagina", "name": titulo, "description": descricao, "url": url,
              "inLanguage": "pt-BR", "isPartOf": {"@id": f"{SITE}#site"}, "primaryImageOfPage": {"@type": "ImageObject", "url": IMAGEM},
              "breadcrumb": {"@id": f"{url}#trilha"},
              "about": {"@type": "RiverBodyOfWater", "name": cfg["rio"],
                        "containedInPlace": {"@type": "City", "name": cfg["cidade"], "address": {"@type": "PostalAddress", "addressRegion": "SP", "addressCountry": "BR"}}}}
    dados = {"@context": "https://schema.org", "@graph": [
        pagina,
        {"@type": "BreadcrumbList", "@id": f"{url}#trilha", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Monitor dos Rios", "item": SITE},
            {"@type": "ListItem", "position": 2, "name": cfg["rio"], "item": url}]},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qs]},
    ]}
    extra = "\n".join(filter(None, [
        f'<link rel="canonical" href="{url}">',
        '<meta name="robots" content="noindex">' if b.get("oculta") else "",
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="Monitor dos Rios">',
        '<meta property="og:locale" content="pt_BR">',
        f'<meta property="og:title" content="{t}">',
        f'<meta property="og:description" content="{d}">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:image" content="{IMAGEM}">',
        '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="Monitor dos Rios: nível do Rio Paraitinga e do Rio Paraibuna em tempo real">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{t}">',
        f'<meta name="twitter:description" content="{d}">',
        f'<meta name="twitter:image" content="{IMAGEM}">',
        '<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">' if not b.get("oculta") else "",
        '<meta name="author" content="Dimas de Campos">',
        f'<script type="application/ld+json">{json.dumps(dados, ensure_ascii=False)}</script>',
    ]))
    h1 = '<h1 class="so-leitor" id="tituloPagina">Nível do rio em tempo real</h1>'
    if h1 not in modelo:
        sys.exit("modelos/painel.html: o título da página (h1) mudou; atualize painel_com_seo em montar_site.py")
    if not (PUBLIC / b["id"] / "bacia" / "index.html").exists():   # só os rios com mapa da bacia têm o atalho no menu
        modelo = re.sub(r'[ \t]*<a href="bacia/" id="menuBacia">[^<]*</a>\r?\n', "", modelo)
    if "<!--FAQ-->" not in modelo:
        sys.exit("modelos/painel.html: falta o marcador <!--FAQ--> das perguntas frequentes")
    modelo = modelo.replace("<!--FAQ-->", faq_html(qs), 1)
    return (modelo.replace(antigo_t, f"<title>{t}</title>", 1)
            .replace(antigo_d, f'<meta name="description" content="{d}">\n{extra}', 1)
            .replace(h1, h1.replace("Nível do rio em tempo real", html.escape(f"Nível do {cfg['rio']} em {cfg['cidade']} em tempo real")), 1))


def sitemap():
    """public/sitemap.xml: página inicial, painel de cada rio visível e as páginas de texto."""
    hoje = date.today().isoformat()
    paginas = [("", "1.0")]
    for b in bacias():
        if b.get("oculta"):
            continue
        paginas.append((f"{b['id']}/", "0.9"))
        if (PUBLIC / b["id"] / "bacia" / "index.html").exists():
            paginas.append((f"{b['id']}/bacia/", "0.6"))
    paginas += [("chuva/", "0.7"), ("privacidade.html", "0.2"), ("termos.html", "0.2")]
    linhas = [f"  <url><loc>{SITE}{p}</loc><lastmod>{hoje}</lastmod><changefreq>{'yearly' if p.endswith('.html') else 'hourly'}</changefreq><priority>{pr}</priority></url>"
              for p, pr in paginas]
    (PUBLIC / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                       + "\n".join(linhas) + "\n</urlset>\n", encoding="utf-8")


def bacias():
    return json.loads((PUBLIC / "bacias.json").read_text(encoding="utf-8"))["bacias"]


def conferir(cfg, pasta):
    """Lista de problemas encontrados no config.json de uma bacia."""
    erros = []
    est = {e["codigo"]: e for r in cfg.get("rios", []) for e in r["estacoes"]}
    est.update({e["codigo"]: dict(e, so_chuva=True) for e in cfg.get("pluviometros", [])})
    est.update({p["codigo"]: dict(p, so_previsao=True) for p in cfg.get("pontos_chuva", []) if p.get("codigo")})
    for campo in ("id", "rio", "cidade", "principal", "rios"):
        if not cfg.get(campo):
            erros.append(f"falta o campo '{campo}'")
    if cfg.get("id") and cfg["id"] != pasta.name:
        erros.append(f"id '{cfg['id']}' diferente do nome da pasta '{pasta.name}'")
    for campo in ("principal", "reserva", "estacao_padrao"):
        for c in ([cfg[campo]] if isinstance(cfg.get(campo), str) else cfg.get(campo) or []):   # reserva pode ser uma lista
            if c not in est:
                erros.append(f"{campo} '{c}' não está em rios[].estacoes")
            elif campo == "reserva" and c not in cfg.get("conversoes", {}):
                erros.append(f"reserva '{c}' sem conversão em 'conversoes'")
    for c in cfg.get("reguas_cidade", []):
        if c not in est:
            erros.append(f"régua da cidade '{c}' não está em rios[].estacoes")
        elif c != cfg.get("principal") and c not in cfg.get("conversoes", {}):
            erros.append(f"régua da cidade '{c}' sem conversão em 'conversoes'")
    for r in cfg.get("regioes_chuva", []):
        for c in r["estacoes"]:
            if c not in est:
                erros.append(f"região de chuva '{r['nome']}': estação '{c}' não existe")
    if cfg.get("represamento") and cfg["represamento"]["afluente"] not in est:
        erros.append("represamento: afluente não existe")
    for chave in ("impactos", "estatisticas"):
        if cfg.get(chave) and not (pasta / cfg[chave]).exists() and chave != "estatisticas":
            erros.append(f"arquivo '{cfg[chave]}' não encontrado")
    if cfg.get("previsao") and not (pasta / cfg["previsao"]["modelo"]).exists():
        erros.append(f"modelo de previsão '{cfg['previsao']['modelo']}' não encontrado")
    for e in est.values():
        if e.get("fonte") == "spaguas" and not e.get("id_nivel") and not (e.get("so_chuva") and e.get("id_chuva")):
            erros.append(f"{e['codigo']}: estação da SP Águas sem 'id_nivel' (ou pluviômetro sem 'id_chuva')")
        if not e.get("lat") or not e.get("lon"):
            erros.append(f"{e['codigo']}: sem coordenadas")
    return erros


def atalhos_do_app():
    """Atalhos do ícone do app (toque longo): um por bacia, na ordem de bacias.json (sem as ocultas)."""
    arq = PUBLIC / "manifest.webmanifest"
    m = json.loads(arq.read_text(encoding="utf-8"))
    m["shortcuts"] = [{"name": f"{b['rio']} — {b['cidade']}", "short_name": b["rio"].replace("Rio ", ""), "url": f"./{b['id']}/",
                       "icons": [{"src": "icones/icone-192.png", "sizes": "192x192", "type": "image/png"}]} for b in bacias() if not b.get("oculta")]
    arq.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    problemas = 0
    manifesto = json.loads((MODELOS / "manifest.webmanifest").read_text(encoding="utf-8"))
    for b in bacias():
        pasta = PUBLIC / b["id"]
        cfg = json.loads((pasta / "config.json").read_text(encoding="utf-8"))
        erros = conferir(cfg, pasta)
        for e in erros:
            print(f"[{b['id']}] {e}")
        problemas += len(erros)
        (pasta / "index.html").write_text(painel_com_seo((MODELOS / "painel.html").read_text(encoding="utf-8"), b, cfg), encoding="utf-8")
        shutil.copyfile(MODELOS / "tv.html", pasta / "tv.html")
        m = dict(manifesto, name=f"{cfg['rio']} — {cfg['cidade']}", short_name=cfg["rio"],
                 description=f"Nível, chuva e avisos de cheia do {cfg['rio']} em {cfg['cidade']}.")
        (pasta / "manifest.webmanifest").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{b['id']}: painel, modo TV e manifesto prontos")
    atalhos_do_app()
    sitemap()
    if problemas:
        sys.exit(f"{problemas} problema(s) nas configurações")


if __name__ == "__main__":
    main()
