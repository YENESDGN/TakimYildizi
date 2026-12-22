"use strict";

const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const pct = (v) => `%${Math.round(100 * v)}`;
const fmt = (v, d = 2) => (v === null || v === undefined || Number.isNaN(v) ? "–" : Number(v).toFixed(d));

const STEPS = [
  ["gray", "Gri tonlama", "Renkli fotoğraf tek kanala indirildi; büyükse uzun kenar 1600 px'e küçültüldü."],
  ["background", "Arka plan tahmini", "Büyük çekirdekli (51 px) median filtre: yıldızları silip gökyüzü parlaklığını ve ışık kirliliği gradyanını bırakır."],
  ["subtracted", "Arka plan çıkarılmış", "Gri görüntüden arka plan çıkarıldı; geriye yıldızlar ve gürültü kaldı."],
  ["denoised", "Gürültü giderilmiş", "Gauss filtresi (σ = 1) piksel gürültüsünü bastırır, yıldızları korur."],
  ["mask", "Eşikleme maskesi", "Eşik = medyan + k · 1,4826 · MAD (gürbüz gürültü tahmini). Beyaz pikseller yıldız adayı."],
  ["components_overlay", "Bağlantılı bileşenler", "8-komşulukla bileşenler: yeşil = kabul (halkalı olanlar en parlak yıldızlar), kırmızı = alan veya uzama filtresine takıldı (uçak izi, sıcak piksel)."],
];

const TERMS = [
  ["weighted_inliers", "w_inliers", "Eşleşen şablon yıldızı oranı"],
  ["residual", "w_residual", "Konum uyumu (1 − hata / r)"],
  ["brightness_corr", "w_brightness", "Parlaklık sırası uyumu (ρ)"],
  ["votes", "w_votes", "Üçgen oyları"],
];

let catalog = {};
let lastFile = null;
let originalUrl = null;
let current = null;

/* ---------- start-up ---------- */
async function init() {
  try {
    const h = await (await fetch("/api/health")).json();
    $("health").textContent = `hazır · ${h.n_constellations} takımyıldızı`;
    $("health").classList.add("ok");
  } catch {
    $("health").textContent = "sunucuya ulaşılamıyor";
    $("health").classList.add("bad");
  }
  try {
    const list = await (await fetch("/api/constellations")).json();
    const ul = $("constellations");
    for (const c of list) {
      catalog[c.abbr] = c;
      const li = el("li");
      li.append(el("span", "", `${c.name_tr} (${c.abbr})`), el("span", "muted", `${c.n_match_stars} yıldız`));
      ul.append(li);
    }
  } catch { /* list is optional */ }
}

/* ---------- upload ---------- */
const drop = $("drop");
drop.addEventListener("click", (e) => { if (e.target !== $("file")) $("file").click(); });
drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("file").click(); } });
$("file").addEventListener("change", (e) => { if (e.target.files[0]) handleFile(e.target.files[0]); });
["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => { const f = e.dataTransfer.files[0]; if (f) handleFile(f); });
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", (e) => e.preventDefault());

$("kmad").addEventListener("input", (e) => { $("kmadOut").textContent = Number(e.target.value).toFixed(1); });
$("rerun").addEventListener("click", () => lastFile && recognize(lastFile));

function handleFile(file) {
  if (!["image/jpeg", "image/png"].includes(file.type)) {
    showError("Yalnızca JPEG ve PNG görseller kabul edilir.");
    return;
  }
  if (file.size > 15 * 1024 * 1024) {
    showError("Dosya 15 MB sınırını aşıyor.");
    return;
  }
  lastFile = file;
  if (originalUrl) URL.revokeObjectURL(originalUrl);
  originalUrl = URL.createObjectURL(file);
  $("filename").textContent = file.name;
  $("rerun").disabled = false;
  recognize(file);
}

async function recognize(file) {
  setState("loading");
  const fd = new FormData();
  fd.append("file", file);
  fd.append("debug", $("debug").checked ? "true" : "false");
  if ($("advanced").open) fd.append("k_mad", $("kmad").value);
  try {
    const res = await fetch("/api/recognize", { method: "POST", body: fd });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const d = data.detail;
      throw new Error(typeof d === "string" ? d : `Sunucu hatası (${res.status}).`);
    }
    current = data;
    renderResult(data);
    renderSteps(data);
    setState("done");
  } catch (err) {
    showError(err.message || "İstek başarısız oldu.");
  }
}

/* ---------- state / tabs ---------- */
let activeTab = "result";
function setState(s) {
  $("empty").classList.toggle("hidden", s !== "empty");
  $("loading").classList.toggle("hidden", s !== "loading");
  $("error").classList.add("hidden");
  const done = s === "done";
  $("panel-result").classList.toggle("hidden", !done || activeTab !== "result");
  $("panel-steps").classList.toggle("hidden", !done || activeTab !== "steps");
}
function showError(msg) {
  setState(current ? "done" : "empty");
  $("error").textContent = msg;
  $("error").classList.remove("hidden");
}
document.querySelectorAll(".tab").forEach((t) =>
  t.addEventListener("click", () => {
    activeTab = t.dataset.tab;
    document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === t));
    if (current) setState("done");
  }));

/* ---------- original <-> result ---------- */
function showImage(which) {
  if (!current) return;
  $("mainImg").src = which === "original" ? originalUrl : current.annotated_image;
  $("mainImg").alt = which === "original" ? "Orijinal fotoğraf" : "Sonuç: takımyıldızı çizgileri çizilmiş fotoğraf";
  $("showOriginal").classList.toggle("active", which === "original");
  $("showResult").classList.toggle("active", which !== "original");
}
$("showOriginal").addEventListener("click", () => showImage("original"));
$("showResult").addEventListener("click", () => showImage("result"));

/* ---------- result rendering ---------- */
function bar(value, cls = "") {
  const b = el("div", `bar ${cls}`);
  const s = el("span");
  s.style.width = `${Math.max(0, Math.min(1, value)) * 100}%`;
  b.append(s);
  return b;
}

function renderResult(d) {
  showImage("result");
  $("imgInfo").textContent = `${d.image_size[0]}×${d.image_size[1]} px`;
  const sp = d.params.match.score;

  // verdict
  const v = $("verdict");
  v.replaceChildren();
  v.className = `card verdict ${d.status === "ok" ? "" : "unknown"}`;
  if (d.status === "ok") {
    v.append(el("span", "badge ok", "Tanındı"), el("div", "name", d.name_tr), el("div", "en", `${d.name_en} · ${d.abbr}`));
    v.append(el("h2", "", "Güven"));
    v.append(bar(d.confidence, "conf"), el("div", "small", `${pct(d.confidence)} güven · puan ${fmt(d.score)}`));
  } else {
    v.append(el("span", "badge unknown", "Tanınamadı"), el("div", "name", "Takımyıldızı bulunamadı"));
    const why = [];
    if (d.n_inliers < sp.min_inliers) why.push(`En iyi aday yalnızca ${d.n_inliers} yıldızla eşleşti (en az ${sp.min_inliers} gerekir).`);
    if (d.score < sp.min_score) why.push(`En iyi puan ${fmt(d.score)}, eşik ${fmt(sp.min_score)}.`);
    if (d.n_detected < 4) why.push(`Fotoğrafta yalnızca ${d.n_detected} yıldız tespit edildi.`);
    const ul = el("ul");
    for (const w of why) ul.append(el("li", "", w));
    ul.append(el("li", "", "Daha karanlık bir yerde, daha uzun pozlamayla ve takımyıldızının tamamı karede olacak şekilde çekmeyi deneyin."));
    v.append(ul);
  }

  // breakdown
  const t = $("breakdown");
  t.replaceChildren();
  for (const [key, wkey, label] of TERMS) {
    const tr = el("tr");
    const tdL = el("td");
    tdL.append(el("div", "", label), bar(d.breakdown[key] ?? 0));
    tr.append(tdL, el("td", "v", fmt(d.breakdown[key])), el("td", "w", `×${fmt(sp[wkey], 1)}`));
    t.append(tr);
  }
  $("scoreLine").textContent = `Puan S = Σ ağırlık × terim = ${fmt(d.score)} · tanıma eşiği ${fmt(sp.min_score)}`;

  // candidates
  const ol = $("candidates");
  ol.replaceChildren();
  d.candidates.forEach((c, i) => {
    const li = el("li", i === 0 && d.status === "ok" ? "top" : "");
    const row = el("div", "row");
    const name = catalog[c.abbr] ? `${catalog[c.abbr].name_tr} (${c.abbr})` : c.abbr;
    row.append(el("span", "", name), el("span", "", fmt(c.score)));
    li.append(row, bar(c.score));
    ol.append(li);
  });
  if (!d.candidates.length) ol.append(el("li", "muted", "Aday yok"));

  // stats
  const dl = $("stats");
  dl.replaceChildren();
  const tm = d.timing_ms || {};
  const rows = [
    ["Tespit edilen yıldız", d.n_detected],
    ["Eşleşen yıldız", d.n_inliers],
    ["Ortalama konum hatası", d.breakdown.residual_px !== undefined ? `${fmt(d.breakdown.residual_px)} px` : "–"],
    ["Tespit süresi", `${fmt(tm.detection, 0)} ms`],
    ["Eşleştirme süresi", `${fmt(tm.total, 0)} ms`],
    ["Toplam", `${fmt(tm.pipeline_total, 0)} ms`],
  ];
  for (const [k, val] of rows) dl.append(el("dt", "", k), el("dd", "", String(val)));
}

function renderSteps(d) {
  const box = $("steps");
  box.replaceChildren();
  if (!d.debug_images) {
    box.append(el("p", "muted", "Ara adımlar istenmedi. “Gelişmiş” panelinden “Ara adımları getir” seçeneğini açıp yeniden çalıştırın."));
    return;
  }
  STEPS.forEach(([key, title, text], i) => {
    if (!d.debug_images[key]) return;
    const fig = el("figure", "step");
    const img = el("img");
    img.src = d.debug_images[key];
    img.alt = title;
    img.loading = "lazy";
    img.addEventListener("click", () => zoom(img.src, title));
    const cap = el("figcaption");
    const b = el("b");
    b.append(el("span", "n", String(i + 1)), document.createTextNode(title));
    cap.append(b, el("span", "muted", text));
    fig.append(img, cap);
    box.append(fig);
  });
}

function zoom(src, alt) {
  const z = el("div", "zoom");
  const img = el("img");
  img.src = src;
  img.alt = alt;
  z.append(img);
  z.addEventListener("click", () => z.remove());
  document.body.append(z);
}

init();
