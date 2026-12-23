"use strict";

const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const svgIcon = (id, cls = "ico") => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("class", cls);
  s.setAttribute("aria-hidden", "true");
  const u = document.createElementNS("http://www.w3.org/2000/svg", "use");
  u.setAttribute("href", `#${id}`);
  s.append(u);
  return s;
};
const isNum = (v) => typeof v === "number" && Number.isFinite(v);
const fmt = (v, d = 2) => (isNum(v)
  ? v.toLocaleString("tr-TR", { minimumFractionDigits: d, maximumFractionDigits: d })
  : "–");
const pct = (v) => (isNum(v) ? `%${Math.round(100 * v)}` : "–");
// Two decimals hide a miss like 0.7695 < 0.77; show a third digit when that happens.
const fmtVsThreshold = (v, thr) => (isNum(v) && isNum(thr) && fmt(v) === fmt(thr) && v !== thr ? fmt(v, 3) : fmt(v));
const clamp01 = (v) => Math.max(0, Math.min(1, isNum(v) ? v : 0));

const MAX_BYTES = 15 * 1024 * 1024;
const FEW_STARS = 20; // above this, recognition is reliable (notebooks/03_gercek_gokyuzu.ipynb, section 6)
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)");

const STEPS = [
  ["gray", "Gri tonlama",
    "Renkli fotoğraf tek kanala indirildi. 3×3 median filtre tek piksellik sıcak noktaları sildi; ardından büyükse uzun kenar 1600 px'e küçültüldü."],
  ["background", "Arka plan tahmini",
    "Büyük çekirdekli (51 px) median filtre yıldızları siler; gökyüzü parlaklığı ve ışık kirliliği gradyanı kalır."],
  ["subtracted", "Arka plan çıkarılmış",
    "Gri görüntüden arka plan çıkarıldı; geriye yıldızlar ve gürültü kaldı."],
  ["denoised", "Gürültü giderilmiş",
    "Gauss filtresi (σ = 1) piksel gürültüsünü bastırır, yıldızları korur."],
  ["mask", "Eşikleme maskesi",
    "Eşik = medyan + k · σ. Gürültü tahmini σ = 1,4826 · MAD, en az 0,3 gri seviye. Beyaz pikseller yıldız adayıdır."],
  ["components_overlay", "Bağlantılı bileşenler",
    "8-komşulukla bulunan bileşenler. Yeşil: kabul edildi, halkalı olanlar en parlak yıldızlar. Kırmızı: alan ya da uzama filtresine takıldı (uçak izi, büyük leke)."],
];

const TERMS = [
  ["weighted_inliers", "w_inliers", "Eşleşen şablon yıldızı oranı", (b) => null],
  ["residual", "w_residual", "Konum uyumu (1 − hata / r)",
    (b) => (isNum(b.residual_px) ? `ortalama hata ${fmt(b.residual_px)} px, r = ${fmt(b.radius_px, 1)} px` : null)],
  ["brightness_corr", "w_brightness", "Parlaklık sırası uyumu",
    (b) => (isNum(b.rho) ? `Spearman ρ = ${fmt(b.rho)}` : null)],
  ["votes", "w_votes", "Üçgen oyları",
    (b) => (isNum(b.votes_raw) ? `${b.votes_raw} oy` : null)],
];

const state = {
  catalog: {},
  file: null,
  originalUrl: null,
  data: null,
  tab: "result",
  view: "result",
  busy: false,
  stepImages: [],
  zoomIndex: 0,
};

/* ---------- start-up ---------- */
async function init() {
  const health = $("health");
  try {
    const res = await fetch("/api/health");
    if (!res.ok) throw new Error();
    const h = await res.json();
    health.classList.add("ok");
    health.querySelector(".txt").textContent = `Sunucu hazır · ${h.n_constellations} takımyıldızı`;
  } catch {
    health.classList.add("bad");
    health.querySelector(".txt").textContent = "Sunucuya ulaşılamıyor";
  }
  try {
    const res = await fetch("/api/constellations");
    if (!res.ok) throw new Error();
    const list = await res.json();
    const ul = $("constellations");
    for (const c of list) {
      state.catalog[c.abbr] = c;
      const li = el("li");
      li.dataset.abbr = c.abbr;
      const name = el("span", "name", c.name_tr);
      name.append(el("span", "abbr", c.abbr));
      li.append(el("span", "mark"), name, el("span", "n", `${c.n_match_stars} yıldız`));
      ul.append(li);
    }
    $("catCount").textContent = String(list.length);
    $("emptyCount").textContent = `katalogdaki ${list.length} takımyıldızından`;
  } catch { /* the list is informative only */ }
}

/* ---------- upload ---------- */
const drop = $("drop");
const fileInput = $("file");
drop.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileInput.click(); }
});
$("emptyPick").addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => {
  if (fileInput.files[0]) handleFile(fileInput.files[0]);
  fileInput.value = "";
});
let dragDepth = 0;
drop.addEventListener("dragenter", (e) => { e.preventDefault(); dragDepth++; drop.classList.add("over"); });
drop.addEventListener("dragover", (e) => e.preventDefault());
drop.addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; drop.classList.remove("over"); } });
drop.addEventListener("drop", (e) => {
  e.preventDefault();
  dragDepth = 0;
  drop.classList.remove("over");
  const f = e.dataTransfer.files[0];
  if (f) handleFile(f);
});
// Dropping anywhere else on the page also works instead of opening the file in the tab.
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", (e) => {
  e.preventDefault();
  const f = e.dataTransfer && e.dataTransfer.files[0];
  if (f) handleFile(f);
});

$("kmad").addEventListener("input", (e) => { $("kmadOut").textContent = fmt(Number(e.target.value), 1); });
$("rerun").addEventListener("click", () => { if (state.file && !state.busy) recognize(state.file); });

function handleFile(file) {
  if (state.busy) return;
  if (!["image/jpeg", "image/png"].includes(file.type)) {
    showError(`“${file.name}” açılamadı: yalnızca JPEG ve PNG görseller kabul edilir.`);
    return;
  }
  if (file.size > MAX_BYTES) {
    showError(`“${file.name}” 15 MB sınırını aşıyor (${fmt(file.size / 1048576, 1)} MB). Daha küçük bir dosya seçin.`);
    return;
  }
  state.file = file;
  if (state.originalUrl) URL.revokeObjectURL(state.originalUrl);
  state.originalUrl = URL.createObjectURL(file);
  const fn = $("filename");
  fn.replaceChildren(el("b", "", file.name), document.createTextNode(` · ${fmt(file.size / 1048576, 1)} MB`));
  fn.hidden = false;
  $("rerun").disabled = false;
  recognize(file);
}

async function recognize(file) {
  setBusy(true);
  const fd = new FormData();
  fd.append("file", file);
  fd.append("debug", $("debug").checked ? "true" : "false");
  if ($("advanced").open) fd.append("k_mad", $("kmad").value);
  try {
    const res = await fetch("/api/recognize", { method: "POST", body: fd });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const d = data.detail;
      throw new Error(typeof d === "string" ? d : `Sunucu isteği tamamlayamadı (HTTP ${res.status}). Fotoğrafı yeniden yüklemeyi deneyin.`);
    }
    state.data = data;
    await renderResult(data);
    renderSteps(data);
    setBusy(false);
  } catch (err) {
    setBusy(false);
    const msg = err instanceof TypeError
      ? "Sunucuya ulaşılamadı. Sunucunun (uvicorn api.main:app) çalıştığından emin olup yeniden deneyin."
      : err.message;
    showError(msg);
  }
}

/* ---------- state ---------- */
function setBusy(on) {
  state.busy = on;
  $("error").hidden = true;
  $("rerun").disabled = on || !state.file;
  drop.setAttribute("aria-busy", String(on));
  for (const b of document.querySelectorAll(".seg-btn")) b.disabled = on;
  if (on) {
    $("empty").hidden = true;
    $("result").hidden = false;
    $("result").classList.add("loading");
    $("imgOriginal").src = state.originalUrl;
    if (!state.data) {
      $("result").classList.add("first");
      $("imgResult").removeAttribute("src");
      setView("original");
    }
    $("busy").hidden = false;
    selectTab("result");
  } else {
    $("busy").hidden = true;
    $("result").classList.remove("loading");
    if (!state.data) { $("result").hidden = true; $("empty").hidden = false; }
  }
}

function showError(msg) {
  const box = $("error");
  box.textContent = msg;
  box.hidden = false;
}

/* ---------- tabs ---------- */
const tabs = [...document.querySelectorAll(".tab")];
function selectTab(name) {
  state.tab = name;
  for (const t of tabs) {
    const on = t.dataset.tab === name;
    t.setAttribute("aria-selected", String(on));
    t.tabIndex = on ? 0 : -1;
    $(t.getAttribute("aria-controls")).hidden = !on;
  }
}
tabs.forEach((t, i) => {
  t.addEventListener("click", () => selectTab(t.dataset.tab));
  t.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const next = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
    selectTab(next.dataset.tab);
    next.focus();
  });
});

/* ---------- paired view: result / compare / original ---------- */
const pair = $("pair");
const cut = $("cut");
function setView(view) {
  state.view = view;
  pair.dataset.view = view;
  for (const b of document.querySelectorAll(".seg-btn")) b.setAttribute("aria-pressed", String(b.dataset.view === view));
  const hint = {
    result: state.data && state.data.status !== "ok" ? "Çizgi çizilmedi: takımyıldızı tanınamadı" : "Takımyıldızı çizgileri ve eşleşen yıldızlar",
    compare: "Ayırıcıyı sürükleyin: solda orijinal, sağda sonuç",
    original: "Yüklenen fotoğraf, işlenmeden",
  }[view];
  $("plateHint").textContent = hint;
}
document.querySelectorAll(".seg-btn").forEach((b) => b.addEventListener("click", () => {
  if (!state.data) return;
  pair.classList.remove("sweep");
  setView(b.dataset.view);
  if (b.dataset.view === "compare") cut.focus({ preventScroll: true });
}));
const setCut = () => pair.style.setProperty("--cut", `${cut.value}%`);
cut.addEventListener("input", setCut);
setCut();

// Signature moment: the result layer wipes in over the original once per recognition.
async function revealResult(src) {
  const img = $("imgResult");
  img.src = src;
  try { await img.decode(); } catch { /* show anyway */ }
  if (REDUCED.matches) { setView("result"); return; }
  pair.classList.remove("sweep");
  setView("original");
  void pair.offsetWidth;
  pair.classList.add("sweep");
  setView("result");
  setTimeout(() => pair.classList.remove("sweep"), 950);
}

/* ---------- result rendering ---------- */
function meter(value) {
  const m = el("div", "meter");
  const s = el("span");
  m.append(s);
  requestAnimationFrame(() => requestAnimationFrame(() => { s.style.width = `${clamp01(value) * 100}%`; }));
  return m;
}

function catalogName(abbr) {
  const c = state.catalog[abbr];
  return c ? { tr: c.name_tr, en: c.name_en } : { tr: abbr, en: "" };
}

async function renderResult(d) {
  const sp = d.params.match.score;
  const ok = d.status === "ok";
  // Small templates (Cassiopeia) have a stricter threshold, so the one applied comes with the candidate (§13.11).
  const best = d.candidates[0];
  const minScore = best && isNum(best.min_score) ? best.min_score : sp.min_score;
  $("result").classList.remove("first");
  $("imgInfo").textContent = `${d.image_size[0]} × ${d.image_size[1]} px`;

  // verdict
  const v = $("verdict");
  v.replaceChildren();
  v.className = `verdict ${ok ? "ok" : "unknown"}`;
  if (ok) {
    v.append(el("span", "state ok", "Tanındı"));
    const name = el("h2", "v-name");
    name.append(svgIcon("i-star"), document.createTextNode(d.name_tr));
    v.append(name, el("p", "v-sub", `${d.name_en} · ${d.abbr}`));
    const conf = el("div", "conf");
    const top = el("div", "conf-top");
    top.append(el("span", "", "Güven"), el("b", "", pct(d.confidence)));
    conf.append(top, meter(d.confidence));
    v.append(conf);
  } else {
    v.append(el("span", "state unknown", "Tanınamadı"));
    v.append(el("h2", "v-name", "Takımyıldızı bulunamadı"));
    const ul = el("ul", "why");
    if (d.n_detected <= FEW_STARS) ul.append(el("li", "", `Fotoğrafta yalnızca ${d.n_detected} yıldız tespit edildi; güvenilir tanıma için ${FEW_STARS}'den fazlası gerekir.`));
    if (d.n_inliers < sp.min_inliers) ul.append(el("li", "", `En iyi aday yalnızca ${d.n_inliers} yıldızla eşleşti; en az ${sp.min_inliers} gerekir.`));
    if (isNum(d.score) && d.score < minScore) {
      const con = best && minScore !== sp.min_score ? state.catalog[best.abbr] : null;
      const why = con ? ` ${con.name_tr} yalnızca ${con.n_match_stars} yıldızla tanımlı; rastgele benzerlik kolay olduğu için eşiği daha yüksek.` : "";
      ul.append(el("li", "", `En iyi puan ${fmtVsThreshold(d.score, minScore)}, tanıma eşiği ${fmt(minScore)}.${why}`));
    }
    ul.append(el("li", "tip", d.n_detected <= FEW_STARS
      ? "Daha karanlık bir yerde, daha uzun pozlamayla ve takımyıldızının tamamı karede olacak şekilde çekmeyi deneyin. Gelişmiş ayarlardan k_mad değerini düşürmek de sönük yıldızları yakalar."
      : "Fotoğraftaki takımyıldızı katalogda olmayabilir. Katalogdaysa ama karede küçük kalıyorsa, fotoğrafı onun çevresinden kırpıp yeniden deneyin."));
    v.append(ul);
  }

  // catalog highlight
  for (const li of document.querySelectorAll("#constellations li")) li.classList.toggle("hit", ok && li.dataset.abbr === d.abbr);

  // score breakdown
  const tb = $("breakdown");
  tb.replaceChildren();
  let total = 0;
  for (const [key, wkey, label, rawFn] of TERMS) {
    const val = d.breakdown[key];
    const w = sp[wkey];
    const contrib = isNum(val) && isNum(w) ? val * w : null;
    if (isNum(contrib)) total += contrib;
    const tr = el("tr");
    const tdL = el("td");
    tdL.append(document.createTextNode(label));
    const raw = rawFn(d.breakdown);
    if (raw) tdL.append(el("span", "term-raw", raw));
    const bar = el("div", "term-bar");
    const fill = el("span");
    fill.style.width = `${clamp01(val) * 100}%`;
    bar.append(fill);
    tdL.append(bar);
    tr.append(tdL, el("td", "n", fmt(val)), el("td", "n", `× ${fmt(w, 1)}`), el("td", "n", fmt(contrib)));
    tb.append(tr);
  }
  const foot = $("scoreFoot");
  foot.replaceChildren();
  const score = isNum(d.score) ? d.score : total;
  const passed = score >= minScore;
  const trS = el("tr");
  const tdS = el("td");
  tdS.colSpan = 3;
  tdS.append(document.createTextNode("Puan S = Σ ağırlık × terim"));
  tdS.append(el("span", "term-raw thr", `Tanıma eşiği ${fmt(minScore)}, en az ${sp.min_inliers} eşleşen yıldız`));
  trS.append(tdS, el("td", `n ${passed ? "pass" : "fail"}`, fmtVsThreshold(score, minScore)));
  foot.append(trS);

  // candidates
  const cb = $("candidates");
  cb.replaceChildren();
  d.candidates.forEach((c, i) => {
    const tr = el("tr", i === 0 && ok ? "top" : "");
    const nm = catalogName(c.abbr);
    const td = el("td");
    td.append(document.createTextNode(`${nm.tr} (${c.abbr})`));
    if (i === 0 && ok) td.append(svgIcon("i-star", "star"));
    const notes = [nm.en, isNum(c.n_inliers) ? `${c.n_inliers} eşleşen yıldız` : "",
      isNum(c.min_score) && c.min_score !== sp.min_score ? `eşik ${fmt(c.min_score)}` : ""].filter(Boolean);
    if (notes.length) td.append(el("span", "en", notes.join(" · ")));
    tr.append(el("td", "n", String(i + 1)), td, el("td", "n", fmtVsThreshold(c.score, isNum(c.min_score) ? c.min_score : sp.min_score)));
    cb.append(tr);
  });
  if (!d.candidates.length) {
    const tr = el("tr");
    const td = el("td", "", "Hiç aday üretilmedi: eşleştirmeye yetecek yıldız yok.");
    td.colSpan = 3;
    tr.append(td);
    cb.append(tr);
  }

  // stats
  const dl = $("stats");
  dl.replaceChildren();
  const tm = d.timing_ms || {};
  const unit = (val, u) => {
    const dd = el("dd", "", val);
    if (u && val !== "–") dd.append(el("small", "", u));
    return dd;
  };
  const rows = [
    ["Tespit edilen yıldız", String(d.n_detected), ""],
    ["Eşleşen yıldız", String(d.n_inliers), ""],
    ["Ortalama konum hatası", fmt(d.breakdown.residual_px), "px"],
    ["Tespit süresi", fmt(tm.detection, 0), "ms"],
    ["Eşleştirme süresi", fmt(tm.total, 0), "ms"],
    ["Toplam süre", fmt(tm.pipeline_total, 0), "ms"],
  ];
  for (const [k, val, u] of rows) {
    const div = el("div");
    div.append(el("dt", "", k), unit(val, u));
    dl.append(div);
  }

  if (window.matchMedia("(max-width: 820px)").matches) {
    $("tab-result").scrollIntoView({ behavior: REDUCED.matches ? "auto" : "smooth", block: "start" });
  }
  await revealResult(d.annotated_image);
}

/* ---------- intermediate steps ---------- */
function renderSteps(d) {
  const box = $("steps");
  box.replaceChildren();
  state.stepImages = [];
  if (!d.debug_images) {
    $("stepsCount").textContent = "";
    const p = el("p", "steps-empty");
    p.textContent = "Bu çalıştırmada ara adımlar istenmedi. Soldaki “Gelişmiş ayarlar” bölümünde “Ara adımları getir” seçeneğini işaretleyip “Aynı fotoğrafla yeniden çalıştır” düğmesine basın.";
    box.append(p);
    return;
  }
  STEPS.forEach(([key, title, text]) => {
    if (!d.debug_images[key]) return;
    const idx = state.stepImages.length;
    state.stepImages.push({ src: d.debug_images[key], title, text, n: idx + 1 });
    const fig = el("figure", "step");
    const btn = el("button", "step-btn");
    btn.type = "button";
    btn.setAttribute("aria-label", `${idx + 1}. adımı büyüt: ${title}`);
    const img = el("img");
    img.src = d.debug_images[key];
    img.alt = "";
    img.loading = "lazy";
    btn.append(img);
    btn.addEventListener("click", () => openZoom(idx));
    const cap = el("figcaption");
    const h = el("h3", "step-title");
    h.append(el("span", "step-n", String(idx + 1)), document.createTextNode(title));
    cap.append(h, el("p", "step-text", text));
    fig.append(btn, cap);
    box.append(fig);
  });
  $("stepsCount").textContent = String(state.stepImages.length);
}

/* ---------- zoom ---------- */
const zoom = $("zoom");
function showZoom(i) {
  const s = state.stepImages[i];
  if (!s) return;
  state.zoomIndex = i;
  $("zoomTitle").textContent = `${s.n}. ${s.title}`;
  $("zoomCap").textContent = s.text;
  const img = el("img");
  img.src = s.src;
  img.alt = s.title;
  $("zoomStage").replaceChildren(img);
  $("zoomPrev").disabled = i === 0;
  $("zoomNext").disabled = i === state.stepImages.length - 1;
}
function openZoom(i) {
  showZoom(i);
  zoom.showModal();
}
$("zoomClose").addEventListener("click", () => zoom.close());
$("zoomPrev").addEventListener("click", () => showZoom(state.zoomIndex - 1));
$("zoomNext").addEventListener("click", () => showZoom(state.zoomIndex + 1));
zoom.addEventListener("keydown", (e) => {
  if (e.key === "ArrowLeft") showZoom(state.zoomIndex - 1);
  if (e.key === "ArrowRight") showZoom(state.zoomIndex + 1);
});
zoom.addEventListener("click", (e) => { if (e.target === zoom) zoom.close(); });

init();
