// Login da /admin: só a conta Google do administrador entra (Supabase Auth). Sem senha guardada no site.
// A página só mostra o conteúdo depois que o banco confirma (monitora_eh_admin); os dados vêm de funções que também
// recusam quem não é o administrador (scripts/supabase/monitora_admin_login.sql). Esconder a tela não protege nada
// sozinho: quem protege é o banco.
const Acesso = (() => {
  const SUPABASE = "https://smlhkifwlbqsvfsixkvo.supabase.co", CHAVE = "sb_publishable_FvMdZ86fu1QYZ1HLEfMmwg_awn-6rhu";
  const GUARDA = "monitora-admin-sessao";   // só neste aparelho (localStorage); "Sair" apaga
  let sessao = null, renovando = null;

  const ler = () => { try { return JSON.parse(localStorage.getItem(GUARDA)); } catch { return null; } };
  const guardar = s => { sessao = s; try { s ? localStorage.setItem(GUARDA, JSON.stringify(s)) : localStorage.removeItem(GUARDA); } catch {} };
  const quem = () => {
    try { return JSON.parse(atob(sessao.access_token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).email || ""; } catch { return ""; }
  };

  // o Google devolve à página com a sessão no endereço (#access_token=…); guarda e limpa o endereço
  function lerRetorno() {
    if (!/access_token=|error=/.test(location.hash)) return null;
    const p = new URLSearchParams(location.hash.slice(1));
    history.replaceState(null, "", location.pathname + location.search);
    if (p.get("access_token") && p.get("refresh_token"))
      return { sessao: { access_token: p.get("access_token"), refresh_token: p.get("refresh_token"), expira: Date.now() + (+p.get("expires_in") || 3600) * 1000 } };
    return { erro: p.get("error_description") || p.get("error") || "o login não terminou" };
  }

  function renovar() {
    return renovando ??= (async () => {
      const r = await fetch(`${SUPABASE}/auth/v1/token?grant_type=refresh_token`, { method: "POST", headers: { apikey: CHAVE, "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: sessao?.refresh_token }) });
      if (!r.ok) { guardar(null); throw Object.assign(new Error("sessão vencida"), { vencida: true }); }
      const d = await r.json();
      guardar({ access_token: d.access_token, refresh_token: d.refresh_token, expira: Date.now() + (d.expires_in || 3600) * 1000 });
    })().finally(() => renovando = null);
  }

  // chama uma função do banco como o administrador logado
  async function rpc(funcao, dados = {}) {
    if (!sessao) throw Object.assign(new Error("sem login"), { vencida: true });
    if (sessao.expira - Date.now() < 60e3) await renovar();
    const pedir = () => fetch(`${SUPABASE}/rest/v1/rpc/${funcao}`, { method: "POST", headers: { apikey: CHAVE, Authorization: `Bearer ${sessao.access_token}`, "Content-Type": "application/json" }, body: JSON.stringify(dados) });
    let r = await pedir();
    if (r.status === 401) { await renovar(); r = await pedir(); }
    const txt = await r.text();
    if (!r.ok) { let m = txt; try { m = JSON.parse(txt).message || txt; } catch {} throw new Error(r.status === 404 ? `falta rodar scripts/supabase/monitora_admin_login.sql (${funcao})` : m); }
    return txt ? JSON.parse(txt) : null;
  }

  function entrarComGoogle() {
    const volta = encodeURIComponent(location.origin + location.pathname);
    location.href = `${SUPABASE}/auth/v1/authorize?provider=google&redirect_to=${volta}&prompt=select_account&apikey=${CHAVE}`;
  }

  async function sair() {
    try { if (sessao) await fetch(`${SUPABASE}/auth/v1/logout?scope=local`, { method: "POST", headers: { apikey: CHAVE, Authorization: `Bearer ${sessao.access_token}` } }); } catch {}
    guardar(null); location.reload();
  }

  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

  // resolve com o e-mail do administrador; enquanto não for ele, só a caixa de login aparece
  function exigir() {
    return new Promise(resolve => {
      const retorno = lerRetorno();
      guardar(retorno?.sessao || ler());
      const caixa = document.createElement("div");
      caixa.setAttribute("role", "dialog"); caixa.setAttribute("aria-label", "Entrar na área do administrador");
      caixa.style.cssText = "position:fixed;inset:0;z-index:99999;display:grid;place-items:center;padding:16px;background:Canvas;color:CanvasText;font:16px/1.45 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif";
      document.body.append(caixa);
      const tela = (titulo, texto, botoes) => {
        caixa.innerHTML = `<div style="max-width:420px;width:100%;text-align:center"><h1 style="font-size:1.3rem;margin:0 0 8px">${esc(titulo)}</h1>
          <p style="margin:0 0 18px;opacity:.8">${texto}</p>
          <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap">${botoes.map((b, i) => `<button type="button" data-i="${i}" style="font:inherit;font-weight:600;padding:10px 18px;border-radius:10px;border:1px solid currentColor;cursor:pointer;background:${b[2] ? "CanvasText" : "transparent"};color:${b[2] ? "Canvas" : "inherit"}">${esc(b[0])}</button>`).join("")}</div></div>`;
        caixa.querySelectorAll("button").forEach(b => b.onclick = botoes[+b.dataset.i][1]);
      };
      const pedirLogin = erro => tela("Área do administrador", erro ? `Não foi possível entrar: ${esc(erro)}.` : "Entre com a conta Google do administrador para ver esta página.", [["Entrar com Google", entrarComGoogle, true]]);
      const verificar = async () => {
        if (!sessao) return pedirLogin(retorno?.erro);
        tela("Conferindo o acesso…", "Um instante.", []);
        try {
          if (await rpc("monitora_eh_admin") === true) { caixa.remove(); resolve(quem()); return; }
          tela("Sem acesso", `A conta <b>${esc(quem())}</b> não é a do administrador.`, [["Sair e trocar de conta", sair, true]]);
        } catch (e) {
          if (e.vencida) return pedirLogin();
          tela("Não foi possível conferir", `${esc(e.message)}.`, [["Tentar de novo", verificar, true], ["Sair", sair]]);
        }
      };
      verificar();
    });
  }

  return { exigir, rpc, sair, quem };
})();
