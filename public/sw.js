// Service worker (vale para todas as bacias): deixa o painel instalável e mostra a última leitura mesmo sem internet.
// Páginas e dados: rede primeiro (sempre o mais novo), cópia guardada só se a rede falhar.
// Bibliotecas (CDN) e ícones: cópia guardada primeiro (não mudam).
const VERSAO = "v7";
const CACHE = `monitor-${VERSAO}`;
// marca dos avisos desligados pelo botão da notificação (o service worker não alcança o localStorage do painel)
const PARADOS = "monitor-parou";
// mesmos endereço e chave pública do painel (PUSH em modelos/painel.html)
const SUPABASE = "https://smlhkifwlbqsvfsixkvo.supabase.co";
const SUPABASE_CHAVE = "sb_publishable_FvMdZ86fu1QYZ1HLEfMmwg_awn-6rhu";
const BASICO = ["./", "index.html", "bacias.json", "manifest.webmanifest", "privacidade.html", "icones/icone-192.png"];   // cada painel é guardado na primeira visita

self.addEventListener("install", ev => {
  ev.waitUntil(caches.open(CACHE).then(c => c.addAll(BASICO)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", ev => {
  ev.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE && k !== PARADOS).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

const fixo = url => /cdnjs\.cloudflare\.com|icones\//.test(url);
const mapa = url => /tile\.openstreetmap\.org/.test(url);

self.addEventListener("fetch", ev => {
  const req = ev.request;
  if (req.method !== "GET") return;
  if (fixo(req.url)) {
    ev.respondWith(caches.match(req).then(c => c || fetch(req).then(r => { const copia = r.clone(); caches.open(CACHE).then(k => k.put(req, copia)); return r; })));
    return;
  }
  if (mapa(req.url)) return;   // pedaços do mapa: direto da rede (não enche o celular)
  // páginas e arquivos do próprio site: confere com o servidor a cada vez (o GitHub Pages deixa o navegador
  // reusar por 10 min; com isso, uma versão nova do painel ou do impactos.json podia demorar a aparecer)
  const doSite = new URL(req.url).origin === self.location.origin;
  // passa o próprio pedido (não só o endereço): numa navegação para "/admin" sem a barra, o redirecionamento do
  // servidor precisa chegar ao navegador; seguido aqui dentro, o navegador recusa a resposta e a página não abre
  ev.respondWith(
    (doSite ? fetch(req, { cache: "no-cache" }) : fetch(req)).then(r => {
      if (r.ok) { const copia = r.clone(); caches.open(CACHE).then(k => k.put(req, copia)); }
      return r;
    }).catch(() => caches.match(req, { ignoreSearch: req.mode === "navigate" }).then(c => c || caches.match("index.html")))
  );
});

// aviso de cheia enviado pelo robô (Web Push): chega mesmo com o app fechado
self.addEventListener("push", ev => {
  let d = {};
  try { d = ev.data ? ev.data.json() : {}; } catch { d = { corpo: ev.data ? ev.data.text() : "" }; }
  ev.waitUntil(self.registration.showNotification(d.titulo || "Monitor dos Rios", {
    body: d.corpo || "", icon: "icones/icone-192.png", badge: "icones/icone-192.png",
    tag: d.tag || "monitor", renotify: true, requireInteraction: !!d.urgente,
    vibrate: d.urgente ? [400, 150, 400, 150, 800] : [200], data: { url: d.url || "./" },
    actions: [{ action: "parar", title: "Parar avisos" }],
  }));
});

// botão "Parar avisos": desliga neste aparelho os avisos do rio daquela notificação, sem abrir o painel
async function pararAvisos(url) {
  const bacia = new URL(url).pathname.split("/").filter(Boolean).pop();
  const dizer = (titulo, body) => self.registration.showNotification(titulo, { body, icon: "icones/icone-192.png", badge: "icones/icone-192.png", tag: `parar-${bacia}`, data: { url } });
  try {
    const sub = await self.registration.pushManager.getSubscription();
    const r = await fetch(`${SUPABASE}/rest/v1/rpc/monitora_cancelar`, { method: "POST", headers: { apikey: SUPABASE_CHAVE, "Content-Type": "application/json" },
      body: JSON.stringify({ p_endpoint: sub.endpoint, p_bacia: bacia }) });
    if (!r.ok) throw new Error(`cancelamento ${r.status}`);
    await (await caches.open(PARADOS)).put(`parou-${bacia}`, new Response("1"));
    (await self.clients.matchAll({ type: "window", includeUncontrolled: true })).forEach(w => w.postMessage("avisos-parados"));
    await dizer("Avisos desligados", "Este aparelho não recebe mais avisos deste rio. Para ligar de novo, toque aqui e use o sininho.");
  } catch (e) {
    console.warn("Parar avisos:", e);
    await dizer("Não deu para desligar", "Confira a internet, toque aqui e desligue os avisos no painel.");
  }
}

// toque num aviso abre o painel do rio
self.addEventListener("notificationclick", ev => {
  ev.notification.close();
  const url = new URL(ev.notification.data?.url || "./", self.registration.scope).href;
  if (ev.action === "parar") return ev.waitUntil(pararAvisos(url));
  ev.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(ws => {
    const mesma = ws.find(w => w.url.split("?")[0] === url.split("?")[0]);
    return mesma ? mesma.focus() : self.clients.openWindow(url);
  }));
});
