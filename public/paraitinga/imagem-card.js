// Imagem do card no formato do post (1080×1350), para compartilhar no Stories. Usado pelo post.html e pelo card.html.
// O desenho sai de um iframe com o card.html já montado nesse tamanho; a imagem fica pronta antes do toque,
// porque no iPhone o compartilhar só abre se vier logo depois do toque.
const HTML_TO_IMAGE = "https://cdn.jsdelivr.net/npm/html-to-image@1.11.13/dist/html-to-image.js";

async function imagemDoCard(f) {
  const w = f.contentWindow, d = f.contentDocument;
  for (let i = 0; i < 60 && d.body?.dataset.pronto !== "1"; i++) await new Promise(r => setTimeout(r, 500));
  if (d.body?.dataset.pronto !== "1") return null;
  if (!w.htmlToImage) await new Promise((ok, erro) => {
    const s = d.createElement("script");
    s.src = HTML_TO_IMAGE; s.onload = ok; s.onerror = erro; d.head.append(s);
  });
  const op = { width: 1080, height: 1350, pixelRatio: 1, backgroundColor: getComputedStyle(d.body).backgroundColor };
  await w.htmlToImage.toBlob(d.documentElement, op);   // a 1ª passada carrega o que falta (o Safari sai em branco sem ela)
  const blob = await w.htmlToImage.toBlob(d.documentElement, op);
  const t = new Date(), p = n => String(n).padStart(2, "0");
  return new File([blob], `rio-paraitinga-${t.getFullYear()}${p(t.getMonth() + 1)}${p(t.getDate())}-${p(t.getHours())}${p(t.getMinutes())}.png`, { type: "image/png" });
}

// prepara de novo a cada carga do iframe (o card se recarrega a cada 10 min); quem chama lê pronto.imagem
function prepararImagemDoCard(f) {
  const pronto = { imagem: null };
  f.addEventListener("load", () => { pronto.imagem = null; imagemDoCard(f).then(i => pronto.imagem = i, () => {}); });
  return pronto;
}

// celular: abre o compartilhar com a imagem; computador: baixa. Devolve o aviso a mostrar ("" quando não há)
async function mandarImagem(imagem) {
  if (navigator.canShare?.({ files: [imagem] })) { await navigator.share({ files: [imagem] }); return ""; }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(imagem); a.download = imagem.name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1e4);
  return "Imagem baixada";
}
