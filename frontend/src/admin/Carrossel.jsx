import { useCallback, useEffect, useState } from "react";
import { api, uploadImage } from "./api.js";

const CAROUSELS = [
  ["hero", "Principal (início)"],
  ["specials", "Especiais"],
];

const HERO_MIN_WIDTH = 900;
const HERO_MIN_HEIGHT = 300;

function Trash() {
  return <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" /></svg>;
}

export default function Carrossel({ onAuthError }) {
  const [carousel, setCarousel] = useState("hero");
  const [slides, setSlides] = useState(null);
  const [products, setProducts] = useState([]);
  const [drafts, setDrafts] = useState({});
  const [file, setFile] = useState(null);
  const [productId, setProductId] = useState("");
  const [caption, setCaption] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");

  const fail = useCallback(
    e => (e.status === 401 ? onAuthError() : setError(e.message)),
    [onAuthError],
  );
  const load = useCallback(
    () => api(`/carousel?carousel=${carousel}`)
      .then(list => {
        setSlides(list);
        setDrafts(Object.fromEntries(list.map(s => [s.id, s.caption || ""])));
        setError("");
      })
      .catch(fail),
    [carousel, fail],
  );
  useEffect(() => { setSlides(null); load(); }, [load]);
  useEffect(() => {
    api("/products").then(setProducts).catch(() => {});
  }, []);

  const chosenProduct = products.find(p => String(p.id) === productId);

  async function add(e) {
    e.preventDefault();
    setError("");
    let image = chosenProduct?.image;
    if (chosenProduct && !image) return setError("Este produto não tem foto cadastrada.");
    if (!image && !file) return setError("Escolha uma imagem ou um produto da loja.");
    try {
      if (!image) {
        setUploading(true);
        ({ image } = await uploadImage(
          file,
          carousel === "hero"
            ? { minWidth: HERO_MIN_WIDTH, minHeight: HERO_MIN_HEIGHT, maxSide: 1920 }
            : {},
        ));
      }
      await api("/carousel", {
        method: "POST",
        body: { carousel, image, caption: caption.trim() || null },
      });
      setFile(null); setProductId(""); setCaption("");
      await load();
    } catch (err) { fail(err); }
    setUploading(false);
  }

  function pickFile(e) {
    setFile(e.target.files?.[0] || null);
    if (e.target.files?.length) { setProductId(""); setCaption(""); }
    e.target.value = "";
  }

  function pickProduct(e) {
    const id = e.target.value;
    setProductId(id);
    setFile(null);
    const product = products.find(p => String(p.id) === id);
    setCaption(product ? product.name : "");
  }

  async function patch(id, body) {
    setBusy(true); setError("");
    try {
      await api(`/carousel/${id}`, { method: "PUT", body });
      await load();
    } catch (err) { fail(err); }
    setBusy(false);
  }

  async function remove(slide) {
    if (!window.confirm(`Excluir este slide do carrossel ${carousel}?`)) return;
    setBusy(true); setError("");
    try {
      await api(`/carousel/${slide.id}`, { method: "DELETE" });
      await load();
    } catch (err) { fail(err); }
    setBusy(false);
  }

  async function move(index, step) {
    const other = index + step;
    if (!slides || other < 0 || other >= slides.length) return;
    const a = slides[index], b = slides[other];
    setBusy(true); setError("");
    try {
      await Promise.all([
        api(`/carousel/${a.id}`, { method: "PUT", body: { sort: b.sort } }),
        api(`/carousel/${b.id}`, { method: "PUT", body: { sort: a.sort } }),
      ]);
      await load();
    } catch (err) { fail(err); }
    setBusy(false);
  }

  return (
    <>
      <h1 className="title">Carrossel</h1>
      <div className="seg" role="group" aria-label="Escolher carrossel">
        {CAROUSELS.map(([id, label]) => (
          <button key={id} type="button" aria-pressed={carousel === id} onClick={() => setCarousel(id)}>{label}</button>
        ))}
      </div>
      <p className="hint">As imagens aparecem na página inicial na ordem da lista. Use uma foto do computador ou escolha um produto da loja; desmarque “Ativo” para esconder sem excluir. No carrossel principal, a imagem precisa ter pelo menos 900x300 pixels.</p>

      <section className="panel" aria-label={`Slides do carrossel ${carousel}`}>
        <form className="slide-add" onSubmit={add}>
          <label className="gold file-btn">
            {uploading ? "Enviando..." : file ? "Trocar imagem" : "Escolher arquivo"}
            <input type="file" className="file-input" accept="image/jpeg,image/png,image/webp" disabled={uploading || busy}
              onChange={pickFile} />
          </label>
          <select className="grow product-pick" aria-label="Escolher produto da loja" value={productId}
            disabled={uploading || busy} onChange={pickProduct}>
            <option value="">Ou escolha um produto da loja...</option>
            {[...products].sort((a, b) => Number(b.special) - Number(a.special) || a.name.localeCompare(b.name))
              .map(p => <option key={p.id} value={p.id}>{p.special ? "★ " : ""}{p.name}</option>)}
          </select>
          <label className="grow">Legenda (opcional)
            <input maxLength={120} placeholder="Texto exibido sobre a imagem" value={caption} onChange={e => setCaption(e.target.value)} />
          </label>
          <button type="submit" className="primary" disabled={uploading || busy || (!file && !productId)}>Adicionar slide</button>
        </form>
        {file && <p className="muted small">{file.name}</p>}
        {chosenProduct && <p className="muted small">Produto escolhido: {chosenProduct.name}. A foto e o nome dele serão usados no slide.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        {!slides ? <p className="muted">Carregando...</p> : slides.length === 0 ? (
          <p className="muted">Nenhuma imagem neste carrossel ainda.</p>
        ) : (
          <ul className="slide-list">
            {slides.map((slide, index) => (
              <li key={slide.id} className={slide.active ? "" : "off"}>
                <img src={`/assets/${slide.image}`} alt={slide.caption || "Slide do carrossel"} />
                <div className="slide-edit">
                  <label>Legenda
                    <input maxLength={120} value={drafts[slide.id] ?? ""} onChange={e => setDrafts(d => ({ ...d, [slide.id]: e.target.value }))} />
                  </label>
                  <div className="row">
                    <button type="button" className="link" disabled={busy} onClick={() => patch(slide.id, { caption: drafts[slide.id] || null })}>Salvar legenda</button>
                    <label className="check"><input type="checkbox" role="switch" checked={slide.active} disabled={busy} onChange={e => patch(slide.id, { active: e.target.checked })} /><span>{slide.active ? "Ativo" : "Oculto"}</span></label>
                  </div>
                </div>
                <div className="slide-actions">
                  <button type="button" className="icon-btn" aria-label="Mover para baixo" disabled={busy || index === slides.length - 1} onClick={() => move(index, 1)}>↓</button>
                  <button type="button" className="icon-btn" aria-label="Mover para cima" disabled={busy || index === 0} onClick={() => move(index, -1)}>↑</button>
                  <button type="button" className="icon-btn" aria-label="Excluir slide" disabled={busy} onClick={() => remove(slide)}><Trash /></button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
