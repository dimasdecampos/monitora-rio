# Monitor dos Rios — Alto Paraíba do Sul (SP)

Painéis em tempo real do nível e da chuva de cada rio, com histórico, avisos e modo TV.
Um mesmo código atende várias bacias; cada uma tem sua pasta com configuração e histórico.

| Bacia | Cidade de referência | Painel |
|---|---|---|
| Rio Paraitinga (e afluentes) | São Luiz do Paraitinga | https://rio.slparaitinga.com/paraitinga/ |
| Rio Paraibuna | Natividade da Serra | https://rio.slparaitinga.com/paraibuna/ |

Uma bacia com `"oculta": true` em `public/bacias.json` tem painel publicado, histórico e avisos
como as outras, mas não aparece na página inicial nem nos atalhos do app (só por link direto).

**Página inicial:** https://rio.slparaitinga.com/ (o endereço antigo, dimasdecampos.github.io/monitora-rio/, redireciona para cá)

> **Idealização e criação: Dimas de Campos.** Desenvolvido em parceria com IA
> (Claude, da Anthropic).

> ⚠️ **Aviso importante.** Este é um projeto independente. **Os dados, cotas,
> impactos e previsões NÃO foram validados pela Defesa Civil** nem por nenhum órgão
> oficial. As informações vêm de fontes públicas e de cálculos próprios, podem conter
> erros, atrasos ou falhas de transmissão. **Qualquer uso é de responsabilidade
> própria.** Em situação de risco, siga sempre as orientações da **Defesa Civil (199)**
> e dos **Bombeiros (193)**.

---

## Sumário

0. [Bacias e como adicionar um rio](#bacias-e-como-adicionar-um-rio)
1. [O que o painel mostra](#o-que-o-painel-mostra)
2. [Fontes de dados](#fontes-de-dados)
3. [Cotas e classificação do nível](#cotas-e-classificação-do-nível)
4. [Réguas da cidade: conversão e preenchimento](#réguas-da-cidade-conversão-e-preenchimento)
5. [Qualidade dos dados (filtros)](#qualidade-dos-dados-filtros)
6. [Previsão de cheias (experimental)](#previsão-de-cheias-experimental)
7. [Rio acima e chuva na bacia](#rio-acima-e-chuva-na-bacia)
8. [O que alaga, memória e estatísticas](#o-que-alaga-memória-e-estatísticas)
9. [Avisos](#avisos)
10. [Atualização automática](#atualização-automática)
11. [Estrutura do projeto](#estrutura-do-projeto)
12. [Rodar e atualizar](#rodar-e-atualizar)
13. [Limitações conhecidas](#limitações-conhecidas)
14. [Créditos](#créditos)

---

## Bacias e como adicionar um rio

Cada bacia é uma pasta em `public/` listada em `public/bacias.json`. O painel e o modo TV
são os mesmos para todas (pasta `modelos/`); o que muda é o `config.json` da bacia.
Cartões sem dados para a bacia (previsão, mapa do que alaga, represamento) somem sozinhos.

O Paraitinga nasce na Serra da Bocaina (Areias); o Paraibuna, no sul de Cunha (Serra do Mar).
Os dois se encontram na represa de Paraibuna e formam o Paraíba do Sul.

| | Paraitinga | Paraibuna |
|---|---|---|
| Régua principal | Passarela (SP Águas), cotas oficiais | Fazenda Palmeiras, Natividade (ANA), cotas **provisórias** |
| Rio acima | Cunha, Lagoinha ×2, Estrada do Ribeira (3 a 20 h) | Ponte Alta, na serra (~4 h, de 3 a 7 h) |
| Outras réguas | ANA e CESP na cidade, Jacuí, Chapéu ×2 | — (a represa fica muito abaixo de Natividade e não entra) |
| Previsão de cheias | sim (modelo próprio) | sim (com Ponte Alta; bom só para poucas horas) |
| O que alaga / memória | sim | ainda não |
| Chuva na bacia (regiões) | Cunha, Lagoinha, cidade, Chapéu | Cabeceiras em Cunha (só previsão), serra, Natividade |
| Chuva × subida do rio | sim (ERA5 desde 2018) | sim (ERA5 desde 2015) |
| Modo TV: chuva prevista | Serra da Bocaina e São Luiz | Cunha e Natividade |
| Pontos de chuva prevista | Serra da Bocaina, Cunha, Lagoinha, São Luiz | Cunha, divisa com Ubatuba, Santa Virgínia, Natividade |
| Histórico | desde 2018 (Passarela) | desde 2015 (Natividade) |

**Para adicionar um rio:**

1. Crie `public/<id>/config.json` (copie o do Paraibuna, que é o mais simples). Campos
   principais: `id` (igual ao nome da pasta), `rio`, `cidade`, `principal` (régua de
   referência), `reguas_cidade`, `rios[].estacoes[]` (código, fonte `spaguas` ou `ana`,
   `id_nivel`/`id_chuva` da SP Águas, coordenadas, `cotas_cm`, `curto`, `rio_acima` com
   `ordem` e `horas_ate_cidade`) e `regioes_chuva`. Opcionais: `reserva`, `conversoes`,
   `previsao`, `impactos`, `represamento`, `estatisticas`, `textos`, `avisos`,
   `pluviometros` (estações só de chuva, com `id_chuva`), `pontos_chuva` (lugares sem
   pluviômetro, com `codigo` `pt-…`: uma região de chuva com esse código mostra só a
   previsão), `tv_chuva` (até 2 pontos com a chuva prevista no modo TV), `chuva_era5` e
   `faixas`: `nomes` das cotas oficiais (renomeia no painel, no modo TV e nos avisos) e
   `cidade`, níveis da cidade acima das cotas (`cm` na régua principal, `nome`, `cor`
   opcional). No Paraitinga: Ruas do centro (4,60 m) e Praça da Matriz (5,36 m), que aparecem
   no cartão de previsão com a chance de chegar a elas e, perto ou acima do transbordamento,
   como linha no gráfico e no modo TV.
2. Acrescente a bacia em `public/bacias.json`.
3. Baixe o histórico: `python scripts/coletar.py --bacia <id> --desde 2024-01`,
   a chuva estimada nos pontos (`python scripts/baixar_chuva_era5.py --bacia <id>`)
   e depois `python scripts/estatisticas.py --bacia <id>`.
4. Confira com `python scripts/montar_site.py` (aponta erros no config) e
   `python server.py`. Ao enviar ao GitHub, o site e os avisos passam a incluir a bacia.

Os ids das réguas da SP Águas estão em `https://cth.daee.sp.gov.br/sibh/api/v2/stations`
(campo `id`; o `station_type` diz se é régua ou pluviômetro).

## O que o painel mostra

Uma única página, pensada primeiro para o celular:

| Parte | O que mostra |
|---|---|
| Nível agora | Última leitura da régua escolhida, situação (normal, atenção, alerta, emergência, transbordamento), tendência em cm/h e comparação com o normal da época |
| Números rápidos | Chuva 24 h e 7 dias, vazão, pico do ano, dias acima da atenção |
| Gráfico "Últimos dias" | Nível medido + linha de previsão de 7 dias com faixa de 8 em 10 chances, nível típico da época, chuva medida e prevista (na régua ou na bacia, por região); zoom e rolagem pela barra de navegação |
| Gráfico "Comparar anos" | Um ano por linha no período escolhido (ano, chuvoso, verão, hidrológico), mediana e faixa dos anos completos |
| Rio acima | Réguas de Cunha → Lagoinha → Estrada do Ribeira → cidade, com tempo típico de chegada da água e indicador de represamento pelo Ribeirão do Chapéu |
| Previsão 48 h | Chance de chegar a cada cota oficial, pico provável e chuva prevista por dia |
| O que alaga | Escada de níveis com impactos registrados e mapa do centro |
| Ano a ano, maiores cheias, mapa mensal | Histórico por ano e mês |
| Visões extras (fechadas) | Chuva × subida do rio, quando o rio enche, tempo para baixar, permanência, memória das cheias |
| Situação das fontes | Se cada fonte está transmitindo |

**Modo TV** (`tv.html`): tela cheia para televisão ou monitor (Defesa Civil, prefeitura,
comércio). Mostra o nível em letras grandes com a cor da situação, a régua com as cotas,
as últimas 48 h, as réguas rio acima e a chuva medida e prevista. Atualiza sozinho a cada
5 min, mantém a tela acesa e esconde o cursor. Tecla **F** liga a tela cheia;
`tv.html?tema=light` usa o tema claro.

**Chuva prevista no mapa da bacia** (infográfico, só no Paraitinga): o botão "Chuva prevista" (tecla **C**) troca os
cards das réguas por nuvens com a chuva prevista em cada ponto de `pontos_chuva`, em Catuçaba e no Rio Jacuí (Open-Meteo). Cada clique avança:
24 h → 48 h → 72 h (sempre somadas a partir de agora) → réguas. Mais chuva, nuvem maior, mais escura e com mais pingos.
O card da Passarela continua na tela. No modo TV o botão só aparece com o mapa da bacia aberto.

Cartões menos usados começam fechados para economizar espaço; o navegador lembra o que
cada visitante abriu.

## Fontes de dados

| Fonte | O que vem | Frequência | Acesso |
|---|---|---|---|
| [SP Águas — SIBH](https://cth.daee.sp.gov.br/sibh/) | Nível e chuva das réguas da SP Águas (Passarela, Estrada do Ribeira, Lagoinha ×2, Cunha, Rio Jacuí, Ribeirão do Chapéu ×2, Ponte Alta) e cotas oficiais | 10 min | API pública, direto no navegador (máx. 10 estações por chamada) |
| [ANA — telemetria](https://www.snirh.gov.br/hidrotelemetria/) | Réguas da cidade (58040000), CESP (58041000) e Fazenda Palmeiras (58068000) | 15 min | Web service público, direto no navegador |
| [Open-Meteo](https://open-meteo.com) | Chuva prevista (8 dias), 31 cenários GFS, chuva histórica ERA5 e previsões arquivadas | horária | API pública |
| [OpenStreetMap](https://www.openstreetmap.org) | Mapa e coordenadas das ruas | — | Tiles públicos |
| Relatório SGB/CPRM 2022 e notícias | Cheias históricas e impactos | — | Links no painel |

A estação padrão é a **Passarela (SP Águas)**, no centro, que tem cotas oficiais.

## Cotas e classificação do nível

Definição oficial, segundo o *Manual de Operação das Salas de Situação do Estado de
São Paulo* (ANA/ProGestão):

| Situação | Significado oficial | Cor |
|---|---|---|
| Normal | Abaixo da cota de atenção | verde |
| Atenção | Risco significativo de evento adverso, mas ainda incerto | amarelo |
| Alerta | Perigo iminente ou previsível a curto prazo; Defesa Civil de prontidão | laranja |
| Emergência | Situação crítica que demanda ação imediata | vermelho |
| Transbordamento (*extravasamento*) | Rio acima das margens, transbordando | vermelho escuro |

Cotas usadas (em metros, na régua de cada estação):

| Estação | Atenção | Alerta | Emergência | Transb. | Origem |
|---|---|---|---|---|---|
| Passarela (SP Águas) | 1,92 | 2,32 | 2,72 | 3,12 | Oficiais (SIBH), confirmadas pela SP Águas em 05/11/2026 |
| Régua da ANA na cidade | 2,73 | 3,16 | 4,00 | 4,41 | Atenção e alerta oficiais (SIBH); emergência e transbordamento convertidos da Passarela |
| Régua da CESP | 3,04 | 3,48 | 3,91 | 4,35 | Convertidas da Passarela (aproximadas) |
| Lagoinha, Cunha, Rio Jacuí, Chapéu, Ponte Alta | — | — | — | — | Oficiais (SIBH), confirmadas pela SP Águas em 05/11/2026; ver `public/<bacia>/config.json` |
| Estrada do Ribeira, Chapéu – Catuçaba | — | — | — | — | Sem cotas de atenção e alerta (ainda não estabelecidas pela SP Águas) |
| Fazenda Palmeiras (ANA) | 2,50 | 3,50 | 4,50 | — | Provisórias, pelo histórico |

**Confirmação da SP Águas (Sala de Situação, e-mail de 05/11/2026):** as cotas dos postos da
SP Águas usados aqui (Passarela, Barro Vermelho, Jusante do Jacuí, Cunha, Rio Jacuí, Ribeirão do
Chapéu e Ponte Alta) estão **corretas e atualizadas**; Estrada do Ribeira e Catuçaba ainda não têm
cotas de atenção e alerta; o uso da API do SIBH pelo painel não tem problema. Registro em
`config.json` → `cotas_confirmadas` (o painel mostra no rodapé e na legenda das cotas).

As duas tabelas da cidade não batem entre si: a atenção da régua da ANA (2,73 m) equivale a
~1,48 m na Passarela, cuja atenção oficial é 1,92 m. A SP Águas não indicou conversão oficial
entre as réguas: as cotas de cada uma são definidas pelas condições do local. **Confirme com a
Defesa Civil qual tabela é usada nas sirenes.**

Outras regras de classificação:

- **Tendência:** variação na última hora — subindo (≥ 2 cm/h), subindo rápido (≥ 10 cm/h),
  baixando (≤ −2 cm/h), estável.
- **Leitura atrasada:** acima de 1 h (SP Águas) ou 2 h (ANA) sem leitura nova, o painel
  avisa e sugere trocar para outra régua da cidade.
- **"Acima do normal":** comparação com a mediana do nível médio diário nos mesmos
  ±7 dias do ano, nos anos anteriores.

## Réguas da cidade: conversão e preenchimento

As réguas da Passarela, da ANA e da CESP medem o mesmo trecho do rio com zeros diferentes:

- **ANA ≈ 123,4 + 1,017 × Passarela** (cm): usada ao vivo e nas cotas. Segue bem as cheias, mas no dia a dia erra
  ~14 cm (conferido em nov/2026 com 2018–2026).
- **CESP ≈ 95 + 1,09 × Passarela** (cm): também só para o ao vivo; erra ~9 cm no dia a dia.

Quando uma régua da cidade fica sem transmitir, **os dias que faltam no histórico são completados com outra
convertida** e marcados como "completados" (`config.json` → `preencher_com`, em ordem de preferência: Passarela ← ANA,
CESP; ANA ← Passarela, CESP; CESP ← Passarela, ANA). A conversão do histórico (`coletar.conversores`) é uma curva
(mediana por faixa de nível, nos dias em que as duas transmitiram) mais o desvio mediano dos 60 dias antes e depois
de cada buraco, porque o zero das réguas muda com o tempo. Escondendo trechos conhecidos de 5 a 170 dias, o erro
mediano do nível médio do dia foi de 0,6–2,2 cm (antes 14–15 na conversão Passarela ⇄ ANA) e o do máximo em cheia,
1,5–6,8 cm (1 em 10 cheias pode errar 6 a 32 cm). A CESP não entra em mar/2024 e jan–mar/2025 (defeito: mais de
25 cm de diferença em 12 a 31 dias de cada mês) nem antes de 2018. A CESP ficou sem dado nenhum em set/2017.
Os dias em que uma régua esteve com defeito (`defeito` no config: CESP travada ou deslocada de 18/03 a 01/04/2024, de
10/01 a 04/02/2025 e de 11/02 a 01/04/2025) entram como sem leitura e são completados do mesmo jeito; os valores
originais continuam nos arquivos mensais.
Exemplo: a Passarela parou de 10/09 a 15/09/2026 e o preenchimento revelou uma cheia
(~2,55 m em 12/09). O gráfico de "Últimos dias" (ao vivo) não é preenchido.
"Comparar anos" em nível máximo, com até 45 dias na tela, mostra as leituras de hora em hora (arquivos mensais); dia
completado aparece pontilhado, com o valor do dia. A mediana e a faixa continuam diárias.

## Qualidade dos dados (filtros)

Descartados automaticamente (coletor, painel ao vivo e robô de avisos):

- nível negativo;
- leitura isolada que sobe e desce mais de 1 m entre vizinhas próximas;
- salto de mais de 3 m em até 2 h que volta ao nível anterior (sensor travado);
- **valor fixo repetido por 6+ leituras logo depois de um salto de mais de 2 m** (régua
  voltando de falha, ex.: 10,31 m no Ribeirão do Chapéu em jul/2024);
- ao vivo: salto de mais de 3 m em até 6 h;
- chuva negativa, mais de 50 mm em 10 min ou mais de 150 mm/h (inclui o contador
  acumulado do pluviômetro da Passarela de dez/2021 a out/2023);
- vazão 9999 (código de "sem dado" da ANA).

Anos com falhas aparecem como **parciais** e podem subestimar picos.

## Previsão de cheias (experimental)

**Chance de chegar a cada cota em 48 h** — regressão logística na régua da Passarela
(`scripts/modelo_cheias/passarela.py`, `exportar_passarela.py`):

- entradas: nível atual, chuva média na bacia (São Luiz, Lagoinha, Cunha, cabeceiras) nas
  últimas 24 h e 72 h, chuva dos 30 dias anteriores (solo encharcado), chuva prevista
  para 48 h (média de 31 cenários GFS) e, quando transmitem, a subida da régua de Cunha e
  a **chuva medida no pluviômetro de Barro Vermelho** (Lagoinha, 2E-050) nas últimas 6, 12,
  24 e 72 h. O painel usa a versão mais completa que estiver transmitindo (BP: Cunha +
  pluviômetro; B; P; A: só nível e chuva estimada);
- o modelo final é a média de 5 treinos (um treino só variava muito, de 7 a 12 cheias
  avisadas com 12 h, só pelo sorteio);
- treino 2018–2023; teste fev/2024–out/2026 com a previsão do tempo **real** da época:
  das 20 vezes em que a Passarela passou da atenção, avisou (chance ≥ 30%) 16 com 6 h de
  antecedência, 12 com 12 h e 14 com 24 h (com o pluviômetro: 17, 12 e 14). Com Cunha e o
  pluviômetro transmitindo juntos, avisou 14 de 15 com 6 h, 14 com 12 h e 11 com 24 h
  (só com Cunha: 13, 11 e 9), com o mesmo número de dias com aviso sem cheia (22 de 56).
  *Correção de 27/10/2026: a contagem anterior ("7 de 8") deixava de fora 2/3 das cheias
  por um erro no casamento dos horários;*
- **por que o pluviômetro:** a chuva estimada da ERA5 (quadrados de ~30 km) vê metade ou
  menos dos temporais: em 26/01/2026 Cunha mediu 146 mm em 48 h e a ERA5 deu 24 mm. Testados
  em out/2026, sem ganho: mais anos (régua da CESP desde 2015), chuva da ERA5 separada por
  região com o tempo de viagem e chuva da ERA5 em Areias e na nascente. O pluviômetro de
  Barro Vermelho tem dados desde 2011 (com falhas: 2015 zerado, partes de 2018–2020);
  o histórico antigo vem de `scripts/modelo_cheias/baixar_pluviometro.py`;
- o aviso costuma vir **6 a 12 h antes**; tempestades localizadas na serra podem escapar.

**Vento do mar e energia de tempestade (testado em nov/2026, sem ganho que valesse).** Hipótese: mesmo
quando a chuva prevista falha, a previsão mostra os "ingredientes" do temporal — vento soprando do mar
contra a Serra do Mar (de SE, no litoral de Ubatuba) e CAPE alto (energia para tempestade). Dados da
Open-Meteo (`scripts/modelo_cheias/baixar_atmosfera.py`); teste em `testar_atmosfera.py`, com o modelo
treinado até 2023 e testado em fev/2024–out/2026 com vento e CAPE previstos 1–2 dias antes:

| Modelo | 6 h | 12 h | 24 h | Dias com aviso sem cheia |
|---|---|---|---|---|
| Passarela, versão P (atual) | 17/20 | 12/20 | 13/20 | 28 |
| + vento do mar | 17/20 | 12/20 | 13/20 | 27 |
| + vento do mar e CAPE | 17/20 | 15/20 | 15/20 | **46** |
| Natividade, versão B (atual) | 9/20 | 5/20 | 6/20 | 52 |
| + vento do mar | 8/20 | 5/20 | 6/20 | 42 |
| + vento do mar e CAPE | 9/20 | 6/20 | 7/20 | 56 |

- O vento do mar não acrescenta avisos. No Paraibuna ele corta ~20% dos alarmes falsos, mas perde uma
  cheia com 6 h.
- O CAPE avisa 2–3 cheias a mais com 12–24 h na Passarela, mas quase dobra os dias com aviso falso: na
  prática ele só deixa o modelo mais "nervoso", com efeito parecido ao de baixar o limite de 30% para 20%
  (testado em nov/2026: +2 cheias com 12 h e +13 dias falsos). Com a régua
  de Cunha transmitindo (versão BP), piora.
- Diagnóstico por cheia: em Natividade, 8 das 20 cheias tiveram vento do mar previsto entre os 10% mais
  fortes da estação, mas outras (ex.: 21/02/2026, 118 mm) não tiveram nem vento do mar nem CAPE alto. Há
  dois tipos de evento (frente/ar do mar e temporal de verão) e poucos casos de cada um.
- Vale repetir depois de mais 1–2 estações chuvosas (o CAPE previsto só existe arquivado desde 2022/2024).

**Cinco ideias testadas em nov/2026, sem ganho que valesse** (`scripts/modelo_cheias/testar_ideias.py`,
que precisa de `numpy`; mesmo protocolo: treino até 2023, teste fev/2024–out/2026 com a previsão do tempo
real, aviso com chance ≥ 30%):

| Ideia | Resultado |
|---|---|
| Subida da própria Passarela em 3, 6 e 12 h como variável | P: 6 h 17→18 e 12 h 13→14 de 20; BP: só 3 h 14→15 de 15; mesmos dias falsos. Pequeno e só no curto prazo |
| Outro modelo de tempo (ECMWF, GFS, ICON, GEM, Météo-France, JMA, CMA; `baixar_prev_modelos.py`) | Todos parecidos (AUC só da chuva 0,84–0,88; em uso: 0,87); nenhum vê melhor a chuva forte |
| Média de 4 modelos de tempo no lugar da previsão em uso | Mesmas cheias avisadas; o ganho nas chances só aparece em 59% das reamostragens por semana |
| Treinar 2024–2026 com a previsão real em vez da chuva "perfeita" da ERA5 | Mesmas cheias avisadas e mesmos dias falsos (P e BP) |
| Chuva medida no pluviômetro de Cunha (SP Águas, só desde dez/2024; 14 cheias) | Mesmas cheias com +13 dias falsos: só deixa o modelo mais "nervoso", como o CAPE |

- **O modelo está perto do teto dos dados.** Se soubesse a chuva futura da ERA5, a versão P avisaria 16 de
  20 cheias com 12 h e 17 com 24 h; com a previsão real avisa 13 e 14. Previsão perfeita compraria ~3 cheias
  em 20. Com Cunha e o pluviômetro transmitindo (BP) já são 14 de 15 com 6 h e 12 h; o que sobra é o prazo
  de 24 h, que depende só da chuva prevista.
- **O gargalo é a chuva que as grades não veem:** em 48 h, o pluviômetro de Barro Vermelho passou de 50 mm
  em 94 dos ~3.900 momentos testados (um a cada 6 h) e a ERA5 (média da bacia), em 18; nesses casos a previsão dava 22 mm de mediana contra
  62 mm medidos. Nem a ERA5 "que aconteceu" separa bem as cheias (AUC 0,88).
- **Parte dos avisos "falsos" é quase-cheia:** dos 35 dias com aviso sem cheia da versão P, em 11 o rio
  chegou a menos de 12 cm da atenção (181–189 cm).
- O ajuste exato (método de Newton) usado no teste dá o mesmo resultado da média de 5 sorteios de
  `passarela.py`, em segundos e sem variar de uma rodada para outra.
- Com 15–20 cheias de teste, diferença de 1–2 cheias é sorteio: por isso o script mostra também AUC,
  log-perda e as cheias avisadas com o mesmo número de dias falsos.

**Pluviômetros do CEMADEN (levantado em nov/2026, ainda não testado).** O CEMADEN tem pluviômetros
automáticos na bacia desde 2015, o que cobriria o treino inteiro com chuva medida em Cunha (a SP Águas só
tem desde dez/2024):

| Estação | Código | id | Desde | Em 10/11/2026 |
|---|---|---|---|---|
| São Luiz do Paraitinga — COMDEC | 355000101A | 4395 | fev/2015 | transmitindo |
| Cunha — ETA 1 | 351360301A | 4352 | fev/2015 | transmitindo |
| Cunha — ETA 2 | 351360302A | 6700 | fev/2015 | transmitindo |
| Lagoinha — ETA Sabesp | 352630802A | 8145 | jul/2015 | transmitindo |
| Natividade da Serra — Polícia Militar (Paraibuna) | 353230601A | 8153 | jul/2015 | transmitindo |

- **Ao vivo, sem cadastro:** `https://resources.cemaden.gov.br/graficos/interativo/getJson2.php?uf=SP`
  devolve todas as estações de SP com a chuva acumulada em 1 a 96 h.
- **Histórico:** só com cadastro gratuito na [Plataforma de Entrega de Dados](https://ped.cemaden.gov.br/)
  (pedido de histórico por estação, entregue em CSV; ou token para a API, 12 pedidos por minuto) ou pelo
  [Mapa Interativo](https://mapainterativo.cemaden.gov.br/), mês a mês por município, com captcha.
- Todas ficam nas cidades (fundo de vale); nenhuma na Serra da Bocaina nem nas cabeceiras. Areias,
  Silveiras e São José do Barreiro têm estação, mas do outro lado do divisor.
- Expectativa moderada: o pluviômetro de Cunha da SP Águas não ajudou em 2024–2026 (tabela acima). O teste
  que falta é trocar a chuva da ERA5 (24 h, 72 h e 30 dias) pela média medida nos pluviômetros, com 9 anos
  de treino.

**Gatilho rio acima (Barro Vermelho)** — com a cidade abaixo da atenção, se a régua de Lagoinha –
Barro Vermelho (`sp662`, ~9 h até a cidade) sobe **60 cm ou mais em 12 h**, o painel mostra *risco
alto* e o robô avisa risco de atenção, mesmo com chance do modelo abaixo de 30%
(`config.json` → `previsao.gatilho`; teste em `scripts/modelo_cheias/gatilho_rio_acima.py`):

- nas cheias que o modelo perdeu, essa régua já tinha subido 80–137 cm em 12 h (24/10/2024: chance
  de 10% e +137 cm). O nível dela não entra no modelo porque a SP Águas quase não tem histórico antes
  de 2024 (só alguns meses de janeiro de 2011, 2013, 2016, 2018 e 2021);
- teste out/2024–out/2026 (15 cheias, modelo P treinado até 2023, previsão do tempo real): modelo +
  gatilho avisou **15 de 15 com 6 h** e 13 com 12 h (só o modelo: 13 e 11); dias com aviso sem cheia:
  42 de 69 (só o modelo: 33 de 59). Com limites de 40 a 70 cm o resultado com 6 h é o mesmo;
- limites: só 15 cheias, e o limite foi escolhido com esses mesmos dados; sem a régua transmitindo,
  vale só o modelo; um temporal logo acima da cidade (abaixo de Lagoinha) chega em 0–3 h e não dá
  6 h de aviso.

**Paraibuna: previsão de 48 h com a régua de Ponte Alta.** O mesmo método, treinado para
Natividade (`scripts/modelo_cheias/treinar_bacia.py --bacia paraibuna`), com a subida de
Ponte Alta em 6 h e 12 h (histórico dela desde dez/2015). Teste fev/2024–out/2026 com a
previsão do tempo real: das 20 vezes em que Natividade passou da atenção, avisou 13 com
3 h de antecedência, 8 com 6 h, 5 com 12 h e 5 com 24 h; 32 dos 58 dias com aviso não
tiveram cheia. Só com nível e chuva eram 7, 6, 7 e 8, com 56 de 76 dias sem cheia.
O ganho é nas primeiras horas (a água leva de 4 a 7 h da serra até Natividade); com mais
antecedência tudo depende da chuva prevista, que quase não vê os temporais da Serra do
Mar (em 21–22/02/2026, 118 mm no pluviômetro de Natividade e ~11 mm na ERA5).
Testados em out/2026, sem ganho que valesse: chuva separada por região, pluviômetros
(Natividade e Ubatuba) no lugar da ERA5 e chuva estimada e prevista em Ubatuba e Paraty.

**Linha de previsão (7 dias)** — uma regressão por prazo (6 h a 7 dias) para a variação
do nível; a faixa azul é o intervalo de 8 em 10 chances, tirado dos erros do próprio
modelo. Erro médio com previsão real: 10 cm em 1 dia, 15 cm em 2 dias, 21 cm em 7 dias
("fica como está": 13, 20 e 29 cm). A faixa acertou 81–87% das vezes. Não acerta bem o
tamanho de subidas grandes.

**Primeiras 24 h pelas réguas rio acima (desde nov/2026).** Na cheia de 26–27/11/2026 a linha por chuva
mostrou o rio descendo o tempo todo enquanto ele subia mais de 1 m (às 19h10 de 26/11, com 3,18 m,
previu 2,93 m em 12 h; foi a 4,06 m). Ela só via a régua de Cunha, que já baixava, e a chuva medida foi
moderada (17–69 mm em 27 h nos pluviômetros da bacia): só as réguas viram a onda do Jacuí e de Lagoinha.
Agora, com Barro Vermelho e Cunha transmitindo, as primeiras 24 h vêm de uma regressão por hora
(`scripts/modelo_cheias/rio_acima.py`) com o nível e a subida da Passarela (1, 3 e 6 h), de Barro Vermelho
(3, 6 e 12 h) e de Cunha (6 e 12 h) e a chuva prevista; depois de 24 h vale a linha por chuva, deslocada
para continuar de onde a outra termina. Sem essas réguas, volta a linha por chuva. A faixa vem dos erros
do treino, separados para rio calmo e rio agitado (alto ou mexendo ±10 cm em 3 h).

Teste: treino 2024–2025, teste 2026 (cheias de janeiro a novembro), erro médio com o rio agitado:

| Prazo | Rio acima | Linha por chuva | Fica como está | Faixa acertou |
|---|---|---|---|---|
| 6 h | 5,6 cm | 20,1 cm | 22,0 cm | 78% |
| 12 h | 10,5 cm | 33,3 cm | 38,5 cm | 75% |
| 24 h | 26,0 cm | 45,9 cm | 61,7 cm | 74% |

Perto do pico ela tende a passar uns 10 cm do real. Testados no mesmo protocolo, sem ganho
(experimento de nov/2026): chuva medida nos pluviômetros das réguas com a intensidade (máximo em 1 h),
chuva antecedente e umidade do solo (ERA5), temperatura, umidade do ar, pressão e vento, e árvores de
decisão (gradient boosting) no lugar da regressão (piores: 15–17 cm em 12 h, com poucas cheias para
aprender). As variáveis extras só melhoram um pouco o pico em 24 h (57 → 48 cm) e pioram o resto.

**Limite conhecido: no topo das cheias grandes ela prevê a descida cedo demais.** Em 27/11/2026, das 9h às
18h, toda rodada pôs o pico 0–3 h à frente (às 13h, com 4,34 m, previu 4,37 m em 6 h) enquanto a Passarela
subia ~3,5 cm/h até 4,51 m. Em jan/2026, deixando essa cheia fora do treino, aconteceu o mesmo: com 4,60 m
previu 4,46 m em 6 h, e o rio foi a 4,62 m. Barro Vermelho e Cunha já baixavam; a linha não olha a Estrada
do Ribeira, que é quem segura as últimas horas.

**Conta única do pico em 48 h (desde dez/2026).** Antes, o gráfico desenhava a linha rio acima e o quadro de
previsão usava, para o "pode chegar a" e as chances das cotas, a maior entre a linha e o modelo de chuva; o robô
avisava só pelo modelo de chuva. Em 16/12/2026 o quadro dizia "pode chegar a 4,42 m" e a faixa do gráfico parava
em 3,65 m. Agora há uma conta só (`calcularPrevisao` no painel, `alertas.calcular_previsao` no robô,
`scripts/testar_previsao.py` confere as duas): a chance de passar de cada nível em 48 h é
`peso × chance pela linha + (1 − peso) × chance pela chuva`, com peso 0,27 com o rio calmo e 0,77 com o rio
agitado (> 1,5 m ou ±10 cm em 3 h); sem as réguas rio acima, só a chuva. Dela saem o pico provável (onde a chance
cai a 50%), o "pode chegar a" (10%), as barras das cotas, o risco, "o que alaga" e os avisos. O gráfico é ajustado
para que, em 48 h, o ponto mais alto da linha seja o pico provável e o da borda de cima da faixa, o "pode chegar a"
(a hora do pico continua a da linha rio acima).

Teste (`scripts/modelo_cheias/juntar_previsoes.py`; 2026 de 3 em 3 h, modelo de chuva treinado até 2023, linha e
pesos refeitos sem o mês testado; nota CRPS em cm, menor é melhor):

| Conta | CRPS, rio agitado | CRPS, rio ≥ alerta | Passou do "pode chegar a" (ideal 10%), ≥ alerta | Cheias avisadas (atenção / alerta / emergência / transb.) | Dias com alarme falso |
|---|---|---|---|---|---|
| Só a linha | 14,1 | 9,9 | 21% | 19/19, 12/12, 8/8, 4/4 | 22, 21, 10, 7 |
| Só a chuva | 19,5 | 20,5 | 13% | 18/19, 12/12, 8/8, 4/4 | 26, 20, 18, 10 |
| A maior (antiga) | 16,9 | 14,9 | 3% | 19/19, 12/12, 8/8, 4/4 | 31, 27, 22, 13 |
| **Mistura (atual)** | **13,7** | 10,2 | 12% | 19/19, 12/12, 8/8, 4/4 | 26, 20, 13, 7 |

A antiga exagerava com o rio alto (o rio passou do "pode chegar a" só 3% das vezes, contra 10% esperados). A
mistura avisou as mesmas cheias com menos alarmes falsos e cerca de 3 h a menos de antecedência. Limite que
continua: nas subidas grandes (≥ 50 cm em 48 h) todas as contas ficam baixas; o rio passou do "pode chegar a"
em 38% delas (antiga: 32%). Só 2026 tem as réguas rio acima: os pesos vêm de 19 cheias.

**Como a cheia chega à cidade** (engenharia reversa das cheias de 2020–2026, `scripts/modelo_cheias/anatomia_cheias.py`):

| Régua | Atraso até a Passarela | Correlação |
|---|---|---|
| Estrada do Ribeira | 4 h | 0,94 |
| Lagoinha – Barro Vermelho | 8 h | 0,84 |
| Lagoinha – Jacuí | 11 h | 0,74 |
| Rio Jacuí | 14 h | 0,40 |
| Cunha | 22 h (o pico chega ~35 h depois) | 0,34 |

(atraso que melhor liga a variação em 3 h de cada régua à da Passarela, com o rio alto)

- O atraso entre o pico de Barro Vermelho e o da Passarela varia muito e não segue bem o tamanho: 28 h em
  jan/2026, 18 h em nov/2026 e 16 h em dez/2024, mas também 17 e 39 h em cheias menores de 2025, e negativo
  (picos quase juntos) em três outras.
- Nas 7 cheias de 2026 analisadas hora a hora, o pico da Passarela veio 4–16 h depois do pico da Estrada do
  Ribeira e 42–64 cm abaixo (42 e 46 nas duas maiores). Na subida, a Passarela fica abaixo do que a Estrada do
  Ribeira marcava 4 h antes: 60–67 cm em nov/2026, 57–64 em jan/2026 e de 37 a 74 nas outras (não é constante).
- **Previsões gravadas na cheia de 26–30/11/2026** (linha rio acima, pico real 4,56 m em 27/11 às 22h), erro
  médio em cm, com "fica como está" entre parênteses:

| Quando foi feita | 3 h | 6 h | 12 h | 24 h | Faixa acertou em 6 h |
|---|---|---|---|---|---|
| Subida (27/11, 9h–18h) | 5,9 (10,4) | 16,2 (17,0) | 42,0 (18,7) | 50,6 (127,8) | 17% |
| Topo (27/11 18h – 28/11 3h) | 13,3 (6,7) | 28,3 (19,5) | 30,4 (86,5) | 121,8 (281,6) | 0% |
| Descida (28/11, 3h–21h) | 10,4 (45,0) | 21,8 (88,6) | 37,6 (156,0) | 30,1 (190,9) | 33% |

  No topo previu a descida cedo demais e, depois, devagar demais (24 h: 1,2 m acima do real). A faixa, que
  deveria acertar ~80%, ficou estreita demais. É uma cheia só e as previsões (a cada ~10 min) são parecidas entre si.
- **Retreino testado em 30/11/2026** (treino desde 2024, 8 cheias de 2026, cada uma fora do treino, rio agitado,
  média das cheias). Esta cheia no treino não muda 3–12 h (12 h: 12,9 → 12,9 cm), melhora um pouco 24 h
  (34,0 → 32,7) e piora 48 h (56,2 → 61,5). A Estrada do Ribeira na regressão: 3 h 3,9 → 3,5, 6 h 7,3 → 6,6,
  12 h 12,9 → 12,2, sem ganho em 6 h no topo (6,9 → 7,1). *Correção: antes este texto dizia que ela cortava o
  erro à metade em 3–6 h; a conta comparava com um modelo treinado só em 2026.*
- **Não deixar a linha cair** enquanto a Passarela sobe e a Estrada do Ribeira não baixa: limites escolhidos com
  as próprias cheias de 2026. Acima de 3,80 m (36 horas, só jan e nov/2026) o erro em 12 h cai de 16,2 para
  8,7–9,7 cm; nas cheias menores piora (6 h: 9,2 → 10,5; 12 h: 17,9 → 18,6–21,0). Em 27/11 só valeria até as
  18h, sem cobrir o topo. Não adotado.

**Faixa com o rio alto (desde 30/11/2026, `scripts/modelo_cheias/faixa_alto.py`).** Com a Passarela em 2,72 m ou
mais, a faixa vem dos erros de modelos que não viram o mês previsto, só de horas com o rio alto (cada mês pesa
igual). A curva não muda. Teste em que nem a curva nem a faixa veem o mês avaliado (7 meses, dez/2024 a nov/2026):

| Prazo | Acerto antes | Acerto agora | Largura antes → agora | Agora, só nov/2026 |
|---|---|---|---|---|
| 3 h | 66% | 79% | 8 → 14 cm | 60% |
| 6 h | 57% | 80% | 16 → 29 cm | 54% |
| 12 h | 61% | 80% | 29 → 47 cm | 48% |
| 24 h | 52% | 82% | 70 → 133 cm | 54% |
| 48 h | 47% | 79% | 97 → 222 cm | 8% |

O limite de 2,72 m (emergência) foi escolhido entre 2,32, 2,72 e 3,12 m com esses mesmos meses. Numa cheia como
a de nov/2026 a faixa ainda acerta só cerca de metade das vezes (quase nada em 48 h): ela não corrige a curva.
Depois de `rio_acima.py --gravar` é preciso rodar `faixa_alto.py --gravar` de novo.

**Cascata com o rio alto (`scripts/modelo_cheias/cascata.py`; teste em `testar_cascata.py`).** Com a Passarela acima
de 2,32 m (peso cresce até 2,72 m), a linha é misturada com uma conta hora a hora na ordem em que a água desce:
Barro Vermelho (4 h) e Rio Jacuí (10 h) movem a Estrada do Ribeira, e ela (4 h) move a Passarela. 50% de cada até
12 h, só a linha a partir de 24 h. Sem leitura de alguma dessas réguas, vale só a linha. Erro médio (cm), cada mês
de 2026 fora do treino:

| | 3 h | 6 h | 12 h | 18 h |
|---|---|---|---|---|
| Horas com 2,72 m ou mais (240) | 4,2 → 2,7 | 8,6 → 5,5 | 14,5 → 12,8 | 26,7 → 25,4 |
| Topo das cheias | 3,5 → 2,3 | 7,5 → 4,6 | 14,4 → 10,7 | 23,7 → 21,8 |
| Cheia de nov/2026 | 6,8 → 4,8 | 13,3 → 9,4 | 22,1 → 20,1 | 35,0 → 33,2 |
| De 2,32 a 2,72 m | 2,6 → 2,5 | 5,5 → 5,0 | 11,3 → 10,9 | 19,9 → 19,7 |

Piora a descida em 12 h (12,2 → 13,0) e out/26 em 12 h (12,9 → 13,9); pôr a chuva prevista na cascata não resolveu
as 24 h. A faixa de rio alto continua a mesma, em volta da curva nova. São só 2 cheias grandes com a Estrada do
Ribeira (dados desde jan/2026), e as escolhas usaram essas mesmas cheias. Depois de `rio_acima.py --gravar`, rode
`faixa_alto.py --gravar` e `cascata.py --gravar`.

**Depois de 7 dias** o gráfico não prevê: previsão de chuva para semanas ou meses não é
confiável o bastante. O gráfico vai só até o fim da previsão.

## Rio acima e chuva na bacia

Tempo típico até a água chegar à Passarela (correlação das subidas, 2024–2026):
Estrada do Ribeira **3 h**, Lagoinha–Barro Vermelho **9 h**, Lagoinha–Jusante do Jacuí
**11 h**, Cunha **~20 h**. O cartão avisa quando alguma régua sobe ≥ 10 cm em 3 h.

**Represamento pelo Ribeirão do Chapéu** (deságua logo abaixo da cidade; agravou 1996 e
2010): *alto* quando o Chapéu passa da atenção e a Passarela está em alerta; *atenção*
quando o Chapéu passa da atenção ou sobe rápido com a cidade alta.

**Chuva na bacia** (botão no gráfico): barras empilhadas por região — Cunha (Est. de Cunha
e Rio Jacuí), Lagoinha (2 réguas), Perto da cidade (Estrada do Ribeira e Passarela) e
Ribeirão do Chapéu (2 réguas). Cada região é a média dos seus pluviômetros (SP Águas)
e a barra é a **média das regiões** (cada fatia é a parte de uma); no futuro, previsão Open-Meteo nos mesmos pontos.
A legenda (recolhida) lista as regiões da que mais choveu para a que menos; tocar liga
ou desliga a região.

## O que alaga, memória e estatísticas

- `public/paraitinga/impactos.json`: níveis da Passarela ligados a impactos registrados (3,05 m:
  Rua dos Presottos começa a alagar, visto em 26/11/2026; 3,95 m: ruas da beira do rio, 2021;
  ~4,60 m: ruas do centro, 2024 — aproximado; 5,36 m: Praça da Matriz, 2022), ruas no mapa e
  linha do tempo das cheias desde 1863.
- **Até onde a água chegou (na /admin, em teste).** Informe o nível da Passarela e marque no mapa (satélite ou
  ruas) até onde a água chega com ele, tocando no lugar ou por "Marcar onde estou" (GPS). A mancha
  vai do centro do rio (`public/paraitinga/rio.json`) até cada ponto, sem passar dele; pontos do mesmo lado a
  menos de ~220 m (ao longo do rio) se ligam, e abaixo do nível marcado ela recua proporcionalmente até a
  calha (3,00 m). Onde só há marca baixa (30 cm ou mais abaixo dos vizinhos ligados), os níveis acima dela
  seguem a linha dos vizinhos. Os pontos ficam no
  Supabase (tabela `monitora_ruas`, nomes `Ponto · …`; SQL em `scripts/supabase/monitora_ruas.sql`); só o
  administrador logado grava. O mapa "O que alaga" do painel ainda usa o `impactos.json`.
- **Acesso à /admin.** A página (e a maquete 3D em `/admin/maquete/`) só aparece depois do login com a conta
  Google do administrador (`dimasrafting@gmail.com`), pelo Supabase Auth (`public/admin/acesso.js`). Não há
  senha guardada: o banco confere o e-mail em `monitora_eh_admin()` e todas as funções da página recusam
  quem não for ele (`scripts/supabase/monitora_admin_login.sql`). Os arquivos estáticos que o site já publica
  (`chuva.json`, `city.json`) continuam públicos no repositório; o que fica protegido são os dados do banco. No
  Supabase, o endereço `https://rio.slparaitinga.com/admin/` precisa estar em Authentication → URL Configuration →
  Redirect URLs, senão o Google devolve para o outro site. A página lista os aparelhos inscritos nos avisos
  (rio, aparelho, cota escolhida, previsão ligada, o que recebe) e permite remover um deles.
- `public/<bacia>/estatisticas.json` (gerado por `scripts/estatisticas.py`, para a régua
  principal de cada bacia): frequência de cheias por mês, tempo para baixar depois do pico
  e, no Paraitinga, chuva × subida do rio por umidade do solo.

## Avisos

- **No aparelho (Web Push):** botão "Avisar neste aparelho" (no celular fica no sininho do topo e em
  *Receber avisos*, no menu ☰, para o gráfico aparecer mais cedo). O celular se inscreve na bacia
  (tabela `monitora_push` no Supabase, projeto estoura; SQL em `scripts/supabase/monitora_push.sql`)
  e o robô manda a notificação mesmo com o app fechado. Precisa dos segredos `VAPID_PRIVATE_KEY`
  e `MONITORA_PUSH_TOKEN` no GitHub (opcional: `VAPID_CONTATO`, `mailto:` de contato; sem ele vai o endereço do site). Sem suporte a push (ex.: iPhone sem o app instalado), o
  painel avisa enquanto estiver aberto. Para desligar, use o rodapé (ou, no celular, o sininho).
  Uma vez por dia o robô faz uma consulta leve ao Supabase, para o projeto não ser pausado por falta de uso.
- **Robô de avisos:** `scripts/alertas.py` roda a cada ~10 min (`.github/workflows/alertas.yml`)
  para todas as bacias. Avisa quando a régua principal muda de cota, a água sobe ≥ 20 cm
  em 3 h rio acima (com tempo de chegada), há risco de represamento ou a previsão passa de
  30%. Em cheia (acima da atenção): **previsão do pico** ("deve parar de subir por volta das
  17h, perto de 4,38 m"), pela linha das réguas rio acima, a cada 6 h enquanto ainda sobe, e
  **começou a baixar** (pico e hora), uma vez por pico, quando o rio já desceu ≥ 10 cm do pico
  da subida atual e cai ≥ 5 cm em 3 h (outra subida só conta depois de baixar 20 cm e voltar a subir 20 cm). Uma régua rio acima sem leitura há mais de 2 h não conta
  como subindo; com todas assim, o quadro "Rio acima" diz "Sem dados" (e não "estável"). Cada tipo de aviso se repete no máximo a cada 6–12 h. Sem nenhum canal configurado,
  roda em modo de teste e só registra as mensagens.
  Um aviso só conta como dado quando chega por pelo menos um canal: se todos falharem, ele
  é tentado de novo na próxima rodada, e a rodada fica vermelha no GitHub (que manda e-mail).
  No Telegram, as mensagens vão em HTML (nomes com `_` ou `*` não quebram o envio).
- **Resumo da previsão na abertura do painel:** quando grava a previsão no Supabase, o robô calcula também o quadro de
  previsão (com os 31 cenários de chuva, mesma conta do painel; `scripts/testar_previsao.py` confere) e o guarda em
  `dados.resumo`. O painel o mostra, com o horário, enquanto o cálculo ao vivo não chega; resumo gravado há mais de 90 min
  não aparece (`scripts/supabase/monitora_previsao_leitura.sql`).
- **Régua sem dados:** se a régua principal ficar sem leitura por mais que o atraso
  aceitável (`atraso_max_horas` + 1 h) em duas rodadas seguidas, sai um aviso "régua sem
  dados" com a última leitura. Ele se repete a cada 24 h, ou a cada 6 h se o rio estava em
  alguma cota. Quando a régua volta, sai "voltou a transmitir". Régua rio acima sem leitura há
  mais de 6 h também avisa (no máximo uma vez por semana por régua) e avisa quando volta.
  Esses avisos técnicos vão só aos canais do dono (ntfy, Telegram, WhatsApp), nunca aos celulares do Web Push.
- **Quem recebe no celular (Web Push):** cada aparelho tem um nível. O padrão é **alerta** (cota de alerta ou mais,
  mais a descida e o represamento); quem quer mais avisos escolhe "atenção" (inclui água subindo rio acima), e quem
  quer menos, uma cota mais alta. A previsão é opção à parte. A escolha só é guardada quando a pessoa toca numa opção
  (`scripts/supabase/monitora_niveis_padrao.sql` muda o padrão no banco e leva quem estava em "atenção" para "alerta").
- **Vigia do robô ([healthchecks.io](https://healthchecks.io), grátis):** avisa por e-mail se
  o robô parar de rodar ou der erro. Crie uma conta, um *check* com período de 10 min e
  tolerância (*grace*) de 30 min, e copie o endereço de ping (`https://hc-ping.com/...`)
  para o segredo `HEALTHCHECK_URL` no GitHub. A cada rodada o robô faz um ping; se alguma
  bacia der erro, o ping vai para `/fail`.
- **App ntfy (recomendado):** notificação no celular com som de alarme, grátis e sem
  cadastro. Crie no GitHub o segredo `NTFY_TOPIC` com um nome difícil de adivinhar (ex.:
  `rio-024906fe`); cada bacia avisa no tópico `<NTFY_TOPIC>-<bacia>` (ex.:
  `rio-024906fe-paraitinga`). Instale o app **ntfy**, toque em **+** e assine os tópicos
  das bacias que quiser. Quem souber o nome do tópico recebe os avisos.
- **Telegram:** crie um bot com **@BotFather** e um canal por bacia (o bot como
  administrador). No GitHub, segredo `TELEGRAM_TOKEN`; no `config.json` da bacia,
  `"avisos": {"telegram_chat": "@canal", "telegram": "https://t.me/canal"}` (o segundo
  mostra o botão do canal no painel).
- **WhatsApp (pessoal, via [CallMeBot](https://www.callmebot.com/blog/free-api-whatsapp-messages/)):**
  os mesmos avisos chegam no seu WhatsApp, de graça. Funciona só para números
  individuais (não para grupos), e cada número precisa ativar o próprio acesso.
  1. Salve o número do CallMeBot indicado no site deles e mande a mensagem de ativação
     que aparece lá. A resposta traz sua `apikey`.
  2. No GitHub: *Settings → Secrets and variables → Actions* → `CALLMEBOT_PHONE`
     (ex.: `+5512999999999`) e `CALLMEBOT_KEY`.
- **Teste:** *Actions → Avisos de cheia → Run workflow*, marque **teste** e rode. Chega
  uma mensagem com o nível atual de cada bacia em todos os canais configurados.
- **Play Store:** o app é o próprio site em tela cheia; veja [playstore/LEIAME.md](playstore/LEIAME.md).
  No app, a abertura é animada e ele abre direto no último rio visto (a seta de voltar mostra a lista).
- **App instalável:** cada bacia tem seu `manifest.webmanifest` (gerado) e o `public/sw.js`
  serve a todas (funciona sem internet com a última leitura guardada).

## Atualização automática

| Workflow | Quando | O que faz |
|---|---|---|
| `site.yml` | todo dia às 06:20 e a cada push | baixa o mês atual e o anterior de todas as bacias (ANA e SP Águas), gera os resumos diários (com preenchimento), atualiza as estatísticas, monta o painel em cada bacia e publica no GitHub Pages |
| `alertas.yml` | a cada ~10 min | verifica todas as bacias e envia os avisos (ntfy, Telegram, WhatsApp) |
| `lembretes.yml` | toda segunda-feira | abre um issue (atribuído ao dono) quando vence a revisão do gatilho (`previsao.gatilho.revisar_em`) e avisa no ntfy, no tópico privado `<NTFY_TOPIC>-admin`, os vencimentos de `.github/lembretes.json` (token do GitHub: 14 dias antes) |

**O agendamento do GitHub atrasa muito.** Em out–nov/2026 o robô de avisos, marcado para cada
10 min, rodou em média a cada ~5 h (de 3 a 10 h), e a coleta das 06:20 rodou entre 12h e 16h30.
Por isso o Supabase (projeto estoura) chama os dois workflows na hora certa
(`scripts/supabase/monitora_disparo.sql`, com pg_cron); o agendamento do GitHub fica de reserva.
Para ligar (uma vez):

1. No GitHub: *Settings → Developer settings → Personal access tokens → Fine-grained tokens →
   Generate new token*. Acesso só ao repositório `monitora-rio`, permissão **Actions: Read and
   write**, validade de 1 ano (anote quando vence).
2. No Supabase (projeto estoura) → *SQL Editor*: rode o conteúdo de
   `scripts/supabase/monitora_disparo.sql` e depois, numa consulta separada,
   `select vault.create_secret('<token>', 'monitora_github_token');`.
3. Confira depois de uns 20 min: `select created, status_code from net._http_response order by created desc limit 5;`
   (204 = ok) e a aba *Actions* do GitHub (rodadas com o evento `workflow_dispatch`).

Para trocar o token vencido: `select vault.update_secret(id, '<novo token>') from vault.secrets where name = 'monitora_github_token';`.
Ligue também o vigia (healthchecks.io, em *Avisos*): é ele que avisa por e-mail se as rodadas pararem ou atrasarem.

**Vigia no Supabase** (`scripts/supabase/monitora_vigia.sql`): a cada 15 min confere se o disparo está dando certo
e se cada bacia gravou previsão nas últimas 2 h, e avisa no tópico ntfy `<NTFY_TOPIC>-admin` (a cada 12 h enquanto
durar, e quando volta ao normal). Roda no Supabase para avisar justamente quando o GitHub não roda: de 04 a 09/12/2026
o disparo respondeu 400 e ninguém percebeu. Para ligar: rode `monitora_disparo.sql` de novo (ele passa a anotar cada
chamada), depois `monitora_vigia.sql`, e numa consulta separada
`select vault.create_secret('<o mesmo valor do segredo NTFY_TOPIC>', 'monitora_ntfy_topico');`.
Teste na mão: `select public.monitora_vigiar();` devolve o que achou (`ok` se nada).

Cada previsão gravada (`monitora_previsao.dados`) leva também `versoes` (data de cada parte do modelo, resumo do
arquivo e commit do robô) e `faltou` (régua que deixou de fora a linha rio acima ou a cascata, e por quê). A /admin
mostra os dois na tabela do robô.

## Estrutura do projeto

```
modelos/                   painel e modo TV (iguais para todas as bacias)
  painel.html              painel (HTML + CSS + JS, sem build)
  tv.html                  modo TV
  manifest.webmanifest     base do app instalável
public/                    site publicado no GitHub Pages
  index.html               página inicial: escolhe o rio
  manifest.webmanifest     app da Play Store (atalhos atualizados por montar_site.py)
  privacidade.html         política de privacidade (site e app)
  bacias.json              lista das bacias
  sw.js, icones/           app instalável (vale para todas)
  <bacia>/                 paraitinga/, paraibuna/ …
    config.json            estações, cotas, conversões, regiões de chuva, o que a bacia tem
    historico/<estação>/   AAAA-MM.json (leituras) e diario.json (resumo diário)
    estatisticas.json      sazonalidade, recessão (e chuva × subida, se houver)
    modelo_cheias.json     só Paraitinga: pesos da previsão e resultados dos testes
    impactos.json          só Paraitinga: o que alaga, mapa, memória das cheias
    index.html, tv.html, manifest.webmanifest   gerados por montar_site.py (fora do git)
scripts/
  comum.py                 lista de bacias, configuração, consulta à ANA
  coletar.py               coleta ANA + SP Águas, filtros, resumo diário e preenchimento
  estatisticas.py          gera estatisticas.json de cada bacia
  alertas.py               robô de avisos (ntfy, Telegram, WhatsApp)
  testar_previsao.py       confere se o painel e o robô calculam a mesma chance de cheia
  testar_alertas.py        cheia simulada: o robô manda um aviso por mudança de cota, sem repetir
  supabase/                SQL do Web Push (monitora_push.sql), do disparo dos robôs (monitora_disparo.sql) e das ruas que alagam (monitora_ruas.sql) e do login da /admin (monitora_admin_login.sql)
  montar_site.py           copia os modelos para cada bacia e confere as configurações
  baixar_chuva_era5.py     chuva estimada (ERA5) nos pontos de uma bacia, para chuva × subida
  modelo_cheias/           previsão: chuva (ERA5, previsões arquivadas), vento e CAPE (testes), treino e testes (testar_ideias.py: o que já foi tentado)
android/                   gera o app Android (app.json + gerar.js), usado pelo workflow app-android.yml
playstore/                 publicar na Play Store: passo a passo (LEIAME.md), textos, imagens
  dominio/                 arquivos do repositório dimasdecampos.github.io (verificação do app)
server.py                  servidor local para testes (serve os modelos direto)
```

## Rodar e atualizar

```bash
python server.py                                  # site em http://localhost:8000
python scripts/coletar.py                         # todas as bacias: mês atual e anterior
python scripts/coletar.py --bacia paraitinga --desde 2018-01 --estacao sp664   # recarrega uma estação
python scripts/estatisticas.py                    # recalcula as estatísticas
python scripts/montar_site.py                     # monta as páginas e confere os config.json
python scripts/alertas.py --bacia paraibuna       # testa os avisos (sem canais: só mostra)
python scripts/testar_previsao.py                 # painel e robô calculam a mesma chance? (precisa do Node; roda a cada publicação)
python scripts/testar_alertas.py                  # robô de avisos com uma cheia simulada (não manda nada; roda a cada publicação)
```

Para refazer os modelos, siga a ordem descrita em `scripts/modelo_cheias/exportar.py`
e depois rode `baixar_pluviometro.py` (uma vez) e `exportar_passarela.py` (~15 min).
Só usa a biblioteca padrão do Python.

## Limitações conhecidas

- Cotas, impactos e previsões **não validados pela Defesa Civil** (as cotas dos postos da SP Águas foram confirmadas pela própria SP Águas em 05/11/2026).
- Previsão testada com poucas cheias recentes (20 desde 2024; o gatilho de Barro Vermelho, com 15); aviso de poucas horas.
- Níveis das ruas do centro em 2024 são aproximados; faltam pontos de referência oficiais.
- Lagoinha (Jusante do Jacuí) e Estrada do Ribeira têm menos de 1 ano de histórico.
- Cotas oficiais de Ponte Alta (a partir de 5,20 m) nunca foram atingidas desde 2024.
- Paraibuna: as cotas de Natividade são provisórias (estimadas pelo histórico).
- Fontes podem parar de transmitir (ex.: ANA em 26/10/2026, Passarela em set/2026).
- Horários são exibidos no fuso do aparelho (o painel assume horário de Brasília).

## Créditos

- **Idealização, criação e coordenação: Dimas de Campos.**
- Desenvolvimento em parceria com IA: **Claude (Anthropic)**.
- Dados: SP Águas (SIBH), ANA, Open-Meteo, OpenStreetMap; histórico de cheias do
  relatório SGB/CPRM (2022) e imprensa regional.

**Os dados não foram validados pela Defesa Civil. Qualquer uso é de responsabilidade
própria.**
