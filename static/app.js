/* Monitor Dunărea — frontend. Toate datele vin din backendul local (/api/…),
   care le ia din sursele oficiale și le ține în cache. */

"use strict";

/* Compatibilitate. Proiectul nu are pas de build, deci ce scriem aici ajunge
   direct în browser. Sintaxa modernă (`?.`, `??`) fixează un prag pe care nu-l
   putem coborî fără transpilare: Chrome 80 / Firefox 74 / Safari 13.1 (2020).
   Metodele de mai jos sunt însă doar funcții — le completăm, ca versiunile
   dintre acel prag și 2022 să meargă în loc să rămână cu pagina blocată pe
   „se încarcă". `Object.hasOwn` era cel mai periculos: e folosit în rutare,
   adică în PRIMA funcție care rulează, deci lipsa lui însemna pagină moartă,
   nu funcționalitate redusă. */
if (!Object.hasOwn) {
  Object.hasOwn = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);
}
if (!Array.prototype.at) {
  Array.prototype.at = function (n) {
    n = Math.trunc(n) || 0;
    if (n < 0) n += this.length;
    return (n < 0 || n >= this.length) ? undefined : this[n];
  };
}
if (!Element.prototype.replaceChildren) {
  Element.prototype.replaceChildren = function (...nodes) {
    while (this.firstChild) this.removeChild(this.firstChild);
    nodes.forEach((node) => this.appendChild(node));
  };
}

const $ = (id) => document.getElementById(id);
const fmtN = new Intl.NumberFormat("ro-RO", { maximumFractionDigits: 0 });
const fmt1 = new Intl.NumberFormat("ro-RO", { maximumFractionDigits: 1 });
const fmt2 = new Intl.NumberFormat("ro-RO", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
// „Azi” în ora României, ca peste tot în aplicație. Decupajul în UTC tăia
// tăcut cea mai nouă zi de model între miezul nopții local și 02:00/03:00.
const aziRo = () => new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Europe/Bucharest",
}).format(new Date());

const fmtRomaniaDateTime = (value) => {
  if (!value) return "dată lipsă";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  // O valoare doar-dată („2026-08-07”) e parsată ca miezul nopții UTC, iar
  // formatarea cu oră inventa „03:00” pentru ceva ce nu are componentă de oră.
  const doarData = /^\d{4}-\d{2}-\d{2}$/.test(String(value).trim());
  return `${new Intl.DateTimeFormat("ro-RO", {
    timeZone: "Europe/Bucharest", dateStyle: "short",
    ...(doarData ? {} : { timeStyle: "short" }),
  }).format(parsed)}${doarData ? "" : " · ora României"}`;
};

/* ---------------------------------------- vederi și navigație internă -- */
const VIEW_LABELS = {
  acum: "Acum",
  romania: "România & Cernavodă",
  context: "Bazin & istoric",
  integritate: "Verificări & surse",
  sectoare: "Porțile de Fier & Delta",
  actiuni: "Opțiuni",
  lipsa: "Date lipsă",
};
const VIEW_PATHS = {
  acum: "/",
  romania: "/romania",
  context: "/bazin",
  integritate: "/integritate",
  sectoare: "/sectoare",
  actiuni: "/optiuni",
  lipsa: "/date-lipsa",
};

function requestedView() {
  const hashTarget = location.hash ? document.getElementById(location.hash.slice(1)) : null;
  if (hashTarget?.dataset.view) return hashTarget.dataset.view;
  const pathView = Object.keys(VIEW_PATHS).find((key) => VIEW_PATHS[key] === location.pathname);
  if (pathView) return pathView;
  const candidate = new URLSearchParams(location.search).get("view");
  return Object.hasOwn(VIEW_LABELS, candidate) ? candidate : "acum";
}

function showView(view, historyMode = null, scrollTop = false, preserveHash = false) {
  if (!Object.hasOwn(VIEW_LABELS, view)) view = "acum";
  document.querySelectorAll("section[data-view]").forEach((section) => {
    section.hidden = section.dataset.view !== view;
  });
  document.querySelectorAll("[data-view-link]").forEach((link) => {
    if (link.dataset.viewLink === view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });

  const toc = $("view-toc");
  // Titlurile de nivel 2 dau structura, dar unele vederi au un singur h2
  // peste mii de pixeli (Opțiuni: 5 blocuri sub un titlu). Includem și h3-urile
  // care au ancoră proprie, ca fiecare bloc lung să fie accesibil din cuprins.
  const headings = [...document.querySelectorAll(
    `section[data-view="${view}"] > h2, section[data-view="${view}"] h3[id]`)];
  // Construit prin DOM, nu prin innerHTML: textContent-ul unui titlu deja
  // randat e text DEZESCAPAT, iar reinjectarea lui ar executa HTML străin.
  toc.replaceChildren(...headings.map((heading) => {
    const link = document.createElement("a");
    const target = heading.id || heading.parentElement.id;
    link.href = `#${target}`;
    link.textContent = heading.textContent.trim();
    if (heading.tagName === "H3") link.className = "toc-sub";
    return link;
  }));
  document.title = `Dunărea — ${VIEW_LABELS[view]}`;

  if (historyMode) {
    const url = new URL(location.href);
    url.pathname = VIEW_PATHS[view];
    url.search = "";
    if (!preserveHash) url.hash = "";
    history[`${historyMode}State`]({ view }, "", url);
  }
  if (scrollTop) window.scrollTo({ top: 0, behavior: "smooth" });
  requestAnimationFrame(() => CHARTS.forEach((chart) => chart.resize()));
}

function setupViewNavigation() {
  const initialTarget = location.hash
    ? document.getElementById(location.hash.slice(1)) : null;
  showView(requestedView(), "replace", false, Boolean(initialTarget));
  if (initialTarget) requestAnimationFrame(() => initialTarget.scrollIntoView({ block: "start" }));
  document.querySelectorAll("[data-view-link]").forEach((link) => {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      showView(link.dataset.viewLink, "push", true);
    });
  });
  $("view-toc").addEventListener("click", (event) => {
    const link = event.target.closest("a");
    if (!link) return;
    event.preventDefault();
    const target = document.querySelector(link.getAttribute("href"));
    history.replaceState({ view: target.dataset.view }, "", link.getAttribute("href"));
    target.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  window.addEventListener("popstate", () => showView(requestedView()));
}

// Securitate: TOT ce vine din backend conține text din surse externe
// (buletine, avize, nume de stații). Escapăm orice string la graniță, o
// singură dată, aici — astfel niciun sink innerHTML nu poate executa HTML
// străin, indiferent cine îl adaugă mai târziu.
const esc = (s) => s
  .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
  .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
function sanitize(x) {
  if (typeof x === "string") return esc(x);
  if (Array.isArray(x)) return x.map(sanitize);
  if (x && typeof x === "object") {
    // Object.create(null): cu un obiect obișnuit, atribuirea cheii "__proto__"
    // ar invoca setterul de prototip și ar schimba prototipul rezultatului —
    // JSON.parse o crease ca proprietate inertă, iar copierea o reactiva.
    const o = Object.create(null);
    for (const k of Object.keys(x)) o[esc(k)] = sanitize(x[k]);
    return o;
  }
  return x;
}
const fmtV = (v, f = fmtN) => (v == null || Number.isNaN(v) ? "–" : f.format(v));

// Pluralul românesc pentru zile: 1 zi · 2–19 zile · 20+ „de zile”.
// Data observației, scurtă. Panourile primeau data în payload și n-o afișau:
// o cifră fără ziua ei pare curentă chiar și când sursa a înghețat.
const obsData = (v) => {
  if (typeof v !== "string" || v.length < 10) return "–";
  const zi = v.slice(0, 10);
  return zi === aziRo() ? zi.slice(5) : zi;
};

const zileRo = (n) => {
  if (!Number.isFinite(n)) return "– zile";
  if (n === 1) return "1 zi";
  const rest = n % 100;
  return (n >= 20 && (rest === 0 || rest >= 20)) ? `${n} de zile` : `${n} zile`;
};

// Putere nominală a celor două unități CANDU-6 de la Cernavodă. E o constantă
// de proiect (nameplate), nu o măsurătoare, iar pragul „o singură unitate” se
// derivă din ea — altfel cele două cifre pot ajunge să se contrazică.
const CNE_NAMEPLATE_MW = 1300;
const CNE_ONE_UNIT_MAX_MW = Math.round(CNE_NAMEPLATE_MW * 0.77);

// Escaparea HTML nu spune nimic despre schema unui URL: "javascript:alert(1)"
// nu conține niciun caracter escapat și trece intact prin sanitize(). Orice
// href construit din date trece pe aici — sursele sunt terțe (WordPress ANAR,
// HTML hidro.ro, JSON-uri de catalog), deci nu au voie să aleagă schema.
const safeUrl = (u, fallback = null) => {
  if (typeof u !== "string") return fallback;
  // sanitize() a transformat deja & în &amp;; îl readucem pentru comparație.
  const raw = u.replace(/&amp;/g, "&").trim();
  return /^https:\/\/[^/\\]/i.test(raw) ? u : fallback;
};

// Ancoră gata construită, sau textul simplu când adresa nu e de încredere.
const srcLink = (url, label) => {
  const safe = safeUrl(url);
  return safe
    ? `<a href="${safe}" target="_blank" rel="noopener">${label}</a>`
    : `${label} <span class="prov prov-lipsa">adresă neverificabilă</span>`;
};

// Căutare într-un obiect-hartă literal: fără hasOwn, cheia "constructor" venită
// din date întoarce o funcție (adevărată la test, NaN la calcul).
const lookup = (map, key, fallback = undefined) =>
  (typeof key === "string" && Object.hasOwn(map, key)) ? map[key] : fallback;

async function jget(url) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 45 * 1000);
  try {
    const r = await fetch(url, { signal: controller.signal });
    if (!r.ok) throw new Error(`${url} → HTTP ${r.status}`);
    return sanitize(await r.json());
  } finally {
    clearTimeout(timer);
  }
}

/* ------------------------------------------------------- status pills -- */
// Ordine fixă: pastilele se construiau din ordinea în care se termină
// randările asincrone, deci se rearanjau sub ochii cititorului la fiecare
// reîmprospătare. Cine caută o sursă anume trebuie s-o găsească în același loc.
const PILL_ORDER = [
  "INHGA", "AFDJ", "PEGELONLINE", "RHMZ", "Hydroinfo", "DanubeHIS",
  "DanubeSTREAM", "GloFAS", "ERA5", "ENTSO-E", "SEN", "Satelit",
  "EDO", "Date lipsă", "România",
];
const PILL_TITLE = {
  ok: "sursa a răspuns; verificați data fiecărei observații",
  stale: "servit din cache — sursa nu a răspuns la ultima încercare",
  limited: "sursa a răspuns, dar probele nu trec încă pragul de prospețime/acoperire/calitate",
  err: "sursa nu a răspuns",
  off: "integrare neactivată pe această instanță",
};
const PILLS = {};
function pill(name, state) {
  PILLS[name] = state;
  const el = $("status-pills");
  const known = PILL_ORDER.filter((n) => n in PILLS);
  const extra = Object.keys(PILLS).filter((n) => !PILL_ORDER.includes(n)).sort();
  el.innerHTML = [...known, ...extra]
    .map((n) => `<span class="pill ${PILLS[n]}" title="${n}: ${PILL_TITLE[PILLS[n]] || PILLS[n]}">${n}</span>`)
    .join("");
}

const FRESHNESS_WARNINGS = {};
function freshnessIssues(data) {
  if (!data || typeof data !== "object") return [];
  const result = [];
  if (data.stale === true) result.push("snapshot de rezervă");
  const f = data.observation_freshness;
  if (f && f.status !== "fresh") {
    const details = (f.problems || []).map((p) =>
      `${p.station}: ${p.observed_at || "dată necunoscută"}${p.missing ? " (valoarea măsurată lipsește)"
        : p.status === "unknown" ? " (dată neverificabilă)" : " (observație veche)"}`);
    result.push(...(details.length ? details : ["data observației nu poate fi verificată"]));
  }
  for (const [key, value] of Object.entries(data)) {
    if (key === "observation_freshness" || (f?.counts && ["statii", "mire", "sections", "stations"].includes(key))) continue;
    if (value && typeof value === "object") result.push(...freshnessIssues(value));
  }
  return [...new Set(result)];
}

function sourceState(name, data) {
  const issues = data ? freshnessIssues(data) : ["sursa nu a răspuns"];
  FRESHNESS_WARNINGS[name] = issues;
  const el = $("freshness-warnings");
  if (el) {
    el.textContent = Object.entries(FRESHNESS_WARNINGS)
      .filter(([, values]) => values.length)
      .map(([source, values]) => `${source} — ${values.join("; ")}`).join(" · ");
    el.hidden = !el.textContent;
  }
  return !data ? "err" : data.stale ? "stale" : issues.length ? "limited" : "ok";
}

/* --------------------------------------------------------- temă charts -- */
const INK2 = "#c3c2b7", MUTED = "#898781", GRID = "#2c2c2a", AXIS = "#383835";
const MONO = 'ui-monospace, "Cascadia Code", Menlo, Consolas, monospace';
const YEAR_RAMP = ["#b7d3f6", "#6da7ec", "#2a78d6", "#184f95"]; // an curent → -3
const BLUE = "#3987e5", ORANGE = "#d95926";

function baseOpt() {
  // Pe ecran îngust, legenda se rupea pe două rânduri și acoperea numele axei
  // și prima etichetă, iar marginile fixe mâncau ~45% dintr-un grafic de 308px.
  const ingust = window.innerWidth < 640;
  return {
    backgroundColor: "transparent",
    aria: { enabled: true, decal: { show: true } },
    textStyle: { fontFamily: "system-ui, sans-serif", color: INK2 },
    grid: ingust
      ? { left: 46, right: 14, top: 72, bottom: 30 }
      : { left: 58, right: 80, top: 42, bottom: 34 },
    legend: {
      top: 4, textStyle: { color: MUTED, fontSize: ingust ? 11 : 12 },
      itemWidth: 16, itemHeight: 9, inactiveColor: "#4a4a47",
      ...(ingust ? { type: "scroll", pageIconColor: MUTED,
                     pageTextStyle: { color: MUTED } } : {}),
    },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "cross", label: { backgroundColor: "#212120", color: INK2, fontFamily: MONO, fontSize: 11 }, crossStyle: { color: AXIS }, lineStyle: { color: AXIS } },
      backgroundColor: "#212120", borderColor: "rgba(255,255,255,.12)",
      textStyle: { color: INK2, fontSize: 12.5 },
      valueFormatter: (v) => (v == null ? "–" : fmtN.format(v)),
    },
    xAxis: {
      type: "category", boundaryGap: false,
      axisLine: { lineStyle: { color: AXIS } },
      axisTick: { show: false },
      axisLabel: {
        color: MUTED, fontFamily: MONO, fontSize: ingust ? 10 : 11,
        // fără rărire, cele 12 luni se lipeau în „febnaapmaiuniul…"
        ...(ingust ? { interval: "auto", hideOverlap: true } : {}),
      },
    },
    yAxis: {
      type: "value",
      axisLabel: { color: MUTED, fontFamily: MONO, fontSize: 11, formatter: (v) => fmtN.format(v) },
      splitLine: { lineStyle: { color: GRID } },
    },
  };
}

const CHARTS = [];
function mkChart(el) {
  const c = echarts.init(el, null, { renderer: "canvas" });
  CHARTS.push(c);
  return c;
}
window.addEventListener("resize", () => CHARTS.forEach((c) => c.resize()));

/* --------------------------------------------------------------- hero -- */
function renderHero(b, glofasBazias = null) {
  if (!b || !b.debit_bazias_m3s) {
    // Un buletin preluat și datat, dar fără debit extras, nu e „necitit”:
    // spunem exact ce lipsește și trimitem la pagina acelui buletin.
    const parsedOnly = b && b.data_buletin && /^https:\/\/www\.hidro\.ro\//.test(b.url || "");
    $("hero-num").innerHTML = parsedOnly
      ? `<div class="err-box">Buletinul INHGA din ${b.data_buletin} a fost preluat,
          dar debitul de la Baziaș nu a putut fi extras automat.
          <a href="${b.url}" target="_blank" rel="noopener">Deschide buletinul</a>.</div>`
      : `<div class="err-box">Buletinul INHGA nu a putut fi citit acum.
      <a href="https://www.hidro.ro/bulletin_type/diagnoza-si-prognoza-pentru-dunare/" target="_blank" rel="noopener">Deschide-l direct</a>.</div>`;
    // Textul oficial conține valoarea în proză; rămâne afișat.
    if (parsedOnly) renderHeroText(b);
    return;
  }
  const pct = b.media_multianuala_m3s
    ? Math.round((b.debit_bazias_m3s / b.media_multianuala_m3s) * 100) : null;
  const modelNote = glofasBazias?.discharge_m3s
    ? `<div class="bazias-rule"><b>Valoarea curentă folosită: INHGA.</b><br>
        Separat, GloFAS estimează ≈${fmtN.format(glofasBazias.discharge_m3s)} m³/s
        pentru ${glofasBazias.date || "o dată nespecificată"}, într-o celulă de model de ≈${
          glofasBazias.rezolutie_spatiala_aprox_km || 5} km. Nu este o a doua măsurătoare
        Baziaș; o comparăm numai cu istoricul aceluiași model.</div>`
    : "";
  $("hero-num").innerHTML = `
    <div class="label">Debit la intrarea în țară · Baziaș <span class="prov prov-masurat">oficial INHGA</span></div>
    <div class="value">${fmtN.format(b.debit_bazias_m3s)}<small> m³/s</small></div>
    <div class="delta">${pct !== null
      ? `<b>${pct}%</b> din media multianuală a lunii (${fmtN.format(b.media_multianuala_m3s)} m³/s)` : ""}
      ${b.tendinta ? ` · ${b.tendinta === "staționar" ? "" : "în "}${b.tendinta}` : ""}</div>
    <div class="asof">buletin INHGA · ${b.data_buletin}${b.prognoza_debit_m3s
      ? ` · reper prognozat: ${fmtN.format(b.prognoza_debit_m3s)} m³/s` : ""}
      ${b.cache_age_s != null ? ` · verificat acum ${Math.max(0, Math.floor(b.cache_age_s / 60))} min` : ""}
      ${b.stale ? ` · <span class="prov prov-lipsa">cache vechi · sursa nu a răspuns</span>` : ""}</div>
    ${modelNote}`;
  renderHeroText(b);
}

function renderHeroText(b) {
  const urlOk = typeof b.url === "string" && b.url.startsWith("https://www.hidro.ro/")
    ? b.url : "https://www.hidro.ro/";
  $("hero-text").innerHTML =
    (b.text_oficial || []).map((t) => `<p>${t}</p>`).join("") +
    `<p class="src">Text oficial integral: <a href="${urlOk}" target="_blank" rel="noopener">INHGA — diagnoza și prognoza pentru Dunăre</a></p>`;
}

/* ------------------------------------------------- profil longitudinal -- */
// km fluvial aproximativ pentru stațiile RHMZ (poziționare pe profil)
const RS_KM = {
  "Bezdan": 1425, "Apatin": 1402, "Bogojevo": 1367, "Bačka Palanka": 1299,
  "Novi Sad": 1255, "Slankamen": 1216, "Zemun": 1173, "Pančevo": 1153,
  "Smederevo": 1116, "Banatska Palanka": 1077, "Veliko Gradiste": 1060,
  "Veliko Gradište": 1060, "Golubac": 1042, "Donji Milanovac": 991,
  "Tekija": 956, "Kladovo": 933, "Brza Palanka": 884, "Prahovo": 861,
};

function renderProfile(ov, afdj, hidmet, portal, hydroinfo, danubehis) {
  const W = 1000, H = 250, X0 = 14, X1 = 990, Y0 = 196, YTOP = 30;
  // Scala se calculează DUPĂ ce știm ce puncte avem: o limită fixă mai mică
  // decât cea mai amonte miră o desena la x negativ, adică în afara pânzei,
  // în tăcere. (Mira Ingolstadt e la km 2458, mai sus decât orice secțiune
  // de model, care începe la Regensburg, km 2379.)
  let KM_MAX = 2500;
  const x = (km) => X0 + ((KM_MAX - km) / KM_MAX) * (X1 - X0);
  const QMIN = 40, QMAX = 7000;
  const y = (q) => {
    const v = Math.max(QMIN, Math.min(QMAX, q));
    return Y0 - ((Math.log10(v) - Math.log10(QMIN)) / (Math.log10(QMAX) - Math.log10(QMIN))) * (Y0 - YTOP);
  };

  const measured = [], model = [], ticks = [];

  (ov.pegelonline?.stations || []).forEach((s) => {
    if (s.km == null) return;
    if (s.q && s.q.value != null)
      measured.push({ km: s.km, q: s.q.value, name: s.name, src: "PEGELONLINE (orar)", extra: s.w ? `nivel ${fmtN.format(s.w.value)} cm` : "" });
    else if (s.w && s.w.value != null)
      ticks.push({ km: s.km, name: s.name, src: "PEGELONLINE (orar)", info: `nivel ${fmtN.format(s.w.value)} cm` });
  });

  (hidmet?.statii || []).forEach((s) => {
    const km = lookup(RS_KM, s.statie);
    if (!km) return;
    if (s.debit_m3s != null)
      measured.push({ km, q: s.debit_m3s, name: s.statie + " (RS)", src: "RHMZ Serbia (zilnic)", extra: s.nivel_cm != null ? `nivel ${fmtN.format(s.nivel_cm)} cm` : "" });
    else if (s.nivel_cm != null)
      ticks.push({ km, name: s.statie + " (RS)", src: "RHMZ Serbia (zilnic)", info: `nivel ${fmtN.format(s.nivel_cm)} cm` });
  });

  // Hydroinfo/OVF completează golul de debite măsurate din Ungaria.
  // Backendul atașează km doar stațiilor alese explicit pentru profil.
  const directHu = new Set();
  (hydroinfo?.statii || []).forEach((s) => {
    if (s.km == null || s.debit_m3s == null) return;
    directHu.add(s.statie);
    measured.push({ km: s.km, q: s.debit_m3s, name: `${s.statie} (HU)`,
      src: "Hydroinfo/OVF (zilnic)",
      extra: s.nivel_cm != null ? `nivel ${fmtN.format(s.nivel_cm)} cm` : "" });
  });
  (danubehis?.statii || []).forEach((s) => {
    if (s.km == null || s.debit_m3s == null || directHu.has(s.statie)
        || s.observation_freshness?.status !== "fresh") return;
    measured.push({ km: s.km, q: s.debit_m3s, name: `${s.statie} (HU)`,
      src: "OVF via ICPDR DanubeHIS", extra: "fallback normalizat" });
  });

  if (ov.inhga?.debit_bazias_m3s)
    measured.push({ km: 1071, q: ov.inhga.debit_bazias_m3s, name: "Baziaș", src: "INHGA (buletin zilnic)", extra: "intrarea în România" });

  (ov.glofas || []).forEach((p) => {
    if (!p.id || p.id.startsWith("brat_")) return; // fără brațele deltei (model nefiabil acolo)
    if (p.discharge_m3s != null && p.discharge_m3s > 1)
      model.push({ km: p.km, q: p.discharge_m3s, name: p.name, date: p.date,
        src: "GloFAS / Copernicus (celulă de model ≈5 km)" });
  });

  (afdj?.statii || []).forEach((s) => {
    if (s.km == null || s.cota_cm == null) return;
    ticks.push({ km: s.km, name: s.statie + " (RO)", src: "AFDJ (zilnic)", info: `cotă ${fmtN.format(s.cota_cm)} cm` });
  });

  // mirele DanubeSTREAM din țările neacoperite de celelalte surse (SK/HU/BG
  // + Austria, cu valori mai proaspete decât cele zilnice)
  (portal?.mire || []).forEach((m) => {
    if (m.km == null || m.cota_cm == null) return;
    if (!["SK", "HU", "BG", "AT"].includes(m.tara)) return;
    ticks.push({ km: m.km, name: `${m.statie} (${m.tara})`,
      src: "DanubeSTREAM (cvasi-orar)",
      info: `cotă ${fmtN.format(m.cota_cm)} cm · ${(m.masurat_utc || "").slice(11, 16)} UTC` });
  });

  model.sort((a, b) => b.km - a.km);
  const kmMaxim = Math.max(
    0, ...[...model, ...measured, ...ticks].map((p) => p.km).filter(Number.isFinite));
  // rotunjire în sus la 50 km, ca eticheta cea mai amonte să nu atingă marginea
  if (kmMaxim > 0) KM_MAX = Math.max(2500, Math.ceil((kmMaxim + 20) / 50) * 50);
  const linePts = model.map((p) => `${x(p.km).toFixed(1)},${y(p.q).toFixed(1)}`).join(" ");

  const kmAxis = [2400, 2000, 1600, 1200, 800, 400, 0];
  const qAxis = [100, 500, 2000, 6000];
  const labels = [
    { km: 2415, t: "Kelheim" }, { km: 2226, t: "Passau" }, { km: 1869, t: "Bratislava" },
    { km: 1647, t: "Budapesta" }, { km: 1255, t: "Novi Sad" }, { km: 1071, t: "Baziaș" },
    { km: 554, t: "Zimnicea" }, { km: 170, t: "Brăila" }, { km: 0, t: "Sulina" },
  ];

  let svg = `<svg id="profil-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Profilul longitudinal al debitului Dunării">`;
  qAxis.forEach((q) => {
    svg += `<line x1="${X0}" y1="${y(q)}" x2="${X1}" y2="${y(q)}" stroke="${GRID}" stroke-width="1"/>`;
    svg += `<text x="${X1}" y="${y(q) - 4}" fill="${MUTED}" font-size="10" font-family="${MONO}" text-anchor="end">${fmtN.format(q)} m³/s</text>`;
  });
  svg += `<line x1="${X0}" y1="${Y0}" x2="${X1}" y2="${Y0}" stroke="${AXIS}" stroke-width="1"/>`;
  kmAxis.forEach((km) => {
    svg += `<text x="${x(km)}" y="${Y0 + 30}" fill="${MUTED}" font-size="10" font-family="${MONO}" text-anchor="middle">km ${km}</text>`;
  });
  labels.forEach((l) => {
    svg += `<text x="${x(l.km)}" y="${Y0 + 18}" fill="${INK2}" font-size="10.5" text-anchor="middle">${l.t}</text>`;
  });

  // barajele
  [{ km: 943, t: "PF I" }, { km: 863, t: "PF II" }].forEach((d) => {
    svg += `<rect x="${x(d.km) - 2}" y="${YTOP + 8}" width="4" height="${Y0 - YTOP - 8}" fill="#ec835a" opacity="0.75"/>`;
    svg += `<text x="${x(d.km)}" y="${YTOP + 2}" fill="#ec835a" font-size="9.5" font-family="${MONO}" text-anchor="middle">${d.t}</text>`;
  });

  // mire doar-nivel
  ticks.forEach((t, i) => {
    svg += `<line class="pf-tick crosshair" data-i="t${i}" tabindex="0" role="button"`
      + ` aria-label="${t.name}, km ${fmtN.format(t.km)}, ${t.info}, ${t.src}"`
      + ` x1="${x(t.km)}" y1="${Y0 - 7}" x2="${x(t.km)}" y2="${Y0}" stroke="${MUTED}" stroke-width="2" opacity="0.7"/>`;
  });

  // linia modelului + punctele
  if (linePts) svg += `<polyline points="${linePts}" fill="none" stroke="${BLUE}" stroke-width="1.6" stroke-dasharray="5 4" opacity="0.75"/>`;
  model.forEach((p, i) => {
    svg += `<circle class="pf-pt crosshair" data-i="m${i}" tabindex="0" role="button"`
      + ` aria-label="${p.name}, km ${fmtN.format(p.km)}, debit modelat aproximativ ${fmtN.format(p.q)} metri cubi pe secundă, ${p.src}"`
      + ` cx="${x(p.km)}" cy="${y(p.q)}" r="4.5" fill="#1a1a19" stroke="${BLUE}" stroke-width="1.8"/>`;
  });
  measured.forEach((p, i) => {
    svg += `<circle class="pf-pt crosshair" data-i="M${i}" tabindex="0" role="button"`
      + ` aria-label="${p.name}, km ${fmtN.format(p.km)}, debit măsurat ${fmtN.format(p.q)} metri cubi pe secundă, ${p.src}"`
      + ` cx="${x(p.km)}" cy="${y(p.q)}" r="5" fill="${BLUE}" stroke="#1a1a19" stroke-width="1.5"/>`;
  });
  svg += `</svg>`;
  $("profil-holder").innerHTML = svg;

  const tip = $("profil-tip");
  const tipData = (key) => {
    const kind = key[0], idx = +key.slice(1);
    if (kind === "M") { const p = measured[idx]; return { n: p.name, rows: [`Q = ${fmtN.format(p.q)} m³/s`, p.extra].filter(Boolean), src: p.src + " · măsurat", km: p.km }; }
    if (kind === "m") { const p = model[idx]; return { n: p.name,
      rows: [`Q ≈ ${fmtN.format(p.q)} m³/s`, p.date ? `data modelului: ${p.date}` : ""].filter(Boolean),
      src: p.src, km: p.km }; }
    const t = ticks[idx]; return { n: t.name, rows: [t.info], src: t.src + " · măsurat", km: t.km };
  };
  const box = $("profil-holder").parentElement;

  const arata = (el, clientX, clientY) => {
    const d = tipData(el.dataset.i);
    tip.innerHTML = `<div class="t-name">${d.n}</div>` +
      d.rows.map((r) => `<div class="t-row">${r}</div>`).join("") +
      `<div class="t-row">km ${fmtN.format(d.km)}</div><div class="t-src">${d.src}</div>`;
    const r = box.getBoundingClientRect();
    tip.style.display = "block";
    // La focus de tastatură nu există pointer: ancorăm caseta pe element.
    if (clientX == null) {
      const b = el.getBoundingClientRect();
      clientX = b.left + b.width / 2;
      clientY = b.bottom;
    }
    tip.style.left = Math.max(0, Math.min(clientX - r.left + 14, r.width - 200)) + "px";
    tip.style.top = Math.min(clientY - r.top + 14, r.height - 20) + "px";
  };
  const ascunde = () => { tip.style.display = "none"; };

  box.querySelectorAll(".pf-pt, .pf-tick").forEach((el) => {
    el.addEventListener("mousemove", (ev) => arata(el, ev.clientX, ev.clientY));
    el.addEventListener("mouseleave", ascunde);
    // Atingere: pe telefon nu există „trecere cu mouse-ul", deci valorile erau
    // pur și simplu inaccesibile.
    el.addEventListener("pointerdown", (ev) => {
      if (ev.pointerType === "mouse") return;
      ev.preventDefault();
      arata(el, ev.clientX, ev.clientY);
    });
    // Tastatură: elementele sunt acum în ordinea de tabulare.
    el.addEventListener("focus", () => arata(el, null, null));
    el.addEventListener("blur", ascunde);
  });
  box.addEventListener("keydown", (ev) => { if (ev.key === "Escape") ascunde(); });
  // O atingere în afara punctelor închide caseta rămasă deschisă.
  document.addEventListener("pointerdown", (ev) => {
    if (!ev.target.closest || !ev.target.closest(".pf-pt, .pf-tick")) ascunde();
  }, { passive: true });
}

/* -------------------------------------------------------------- tabele -- */
const arrow = (v) =>
  v == null ? "" :
  v > 0 ? `<span class="up">▲ +${fmt1.format(v)}</span>` :
  v < 0 ? `<span class="down">▼ ${fmt1.format(v)}</span>` :
          `<span class="flat">— 0</span>`;

function renderAfdjTable(afdj) {
  if (!afdj?.statii?.length) { $("tabel-afdj").innerHTML = `<div class="err-box">AFDJ indisponibil momentan.</div>`; return; }
  const rows = afdj.statii.map((s) => `
    <tr><td class="name">${s.statie}</td>
        <td class="num">${s.km != null ? fmtN.format(s.km) : ""}</td>
        <td class="num">${s.cota_cm != null ? fmtN.format(s.cota_cm) : "–"}</td>
        <td class="num">${arrow(s.variatie_cm)}</td>
        <td class="num">${s.temp_apa_c != null ? fmt1.format(s.temp_apa_c) + " °C" : ""}</td>
        <td class="num">${obsData(s.actualizat)}</td></tr>`).join("");
  // O cotă negativă este doar sub zero-ul convențional al mirei locale. Nu o
  // etichetăm automat drept punct critic sau pericol pentru navigație.
  const coteNegative = afdj.statii
    .filter((s) => s.cota_cm != null && s.cota_cm < 0)
    .sort((a, b) => a.cota_cm - b.cota_cm)
    .slice(0, 5);
  const coteNegativeHtml = coteNegative.length
    ? `<p class="sub m-10-0-0"><b>Cote negative în ultima citire</b>
        (selecție, față de zero-ul propriei mire):
        ${coteNegative.map((s) => `<b>${s.statie}</b> ${fmtN.format(s.cota_cm)} cm`).join(" · ")}.
        Valorile negative nu înseamnă albie secată, nu sunt direct comparabile între stații
        și nu stabilesc singure un pericol pentru navigație; pentru restricții folosim avizele oficiale.
        ${coteNegative.some((s) => s.statie === "Cernavoda")
          ? "La Cernavodă, nivelul e influențat și de lucrările oficiale de la brațul Bala." : ""}</p>`
    : "";
  $("tabel-afdj").innerHTML = `<div class="scroll-x"><table class="data">
    <thead><tr><th>Stație</th><th class="num">km</th><th class="num">cotă cm</th><th class="num">24 h</th>
      <th class="num">apă</th><th class="num">observat</th></tr></thead>
    <tbody>${rows}</tbody></table></div>${coteNegativeHtml}`;
}

function renderHidmetTable(h) {
  if (!h?.statii?.length) { $("tabel-hidmet").innerHTML = `<div class="err-box">RHMZ indisponibil momentan (site-ul sârbesc răspunde greu din unele rețele).</div>`; return; }
  const rows = h.statii.map((s) => `
    <tr><td class="name">${s.statie}</td>
        <td class="num">${s.nivel_cm != null ? fmtN.format(s.nivel_cm) : "–"}</td>
        <td class="num">${arrow(s.variatie_cm)}</td>
        <td class="num">${s.debit_m3s != null ? fmtN.format(s.debit_m3s) : "·"}</td>
        <td class="num">${s.temp_apa_c != null ? fmt1.format(s.temp_apa_c) + " °C" : ""}</td></tr>`).join("");
  $("tabel-hidmet").innerHTML = `<table class="data">
    <thead><tr><th>Stație</th><th class="num">nivel cm</th><th class="num">24 h</th><th class="num">Q m³/s</th><th class="num">apă</th></tr></thead>
    <tbody>${rows}</tbody></table>
    <p class="sub m-8-0-0">Observație: <b>${h.data || "dată neidentificată"}</b>${h.observation_time ? ` · ${h.observation_time}` : ""}.
      „·” = debitul nu se publică pentru stația respectivă.${h.transport_verified === false
        ? `<br><span class="down">Limită de integritate:</span> ${h.transport_warning}` : ""}</p>`;
}

/* ---------------------------------------------------------------- avize -- */
async function renderAvize() {
  try {
    const d = await jget("/api/avize");
    const prio = d.avize.filter((a) => a.prioritar && ["RO", "BG"].includes(a.tara)).slice(0, 10);
    const rows = prio.map((a) => `
      <tr><td class="name" data-label="Aviz">${a.tara} · ${a.motiv}${a.limitari?.length
          ? ` <span class="prov prov-calculat">${a.limitari.map((l) => `${l.cod} ${l.valoare}${l.unitate || ""}`).join(", ")}</span>` : ""}</td>
        <td class="num" data-label="Sector">${a.km_de_la != null ? `km ${fmt1.format(a.km_de_la)}${a.km_pana_la != null && a.km_pana_la !== a.km_de_la ? "–" + fmt1.format(a.km_pana_la) : ""}` : (a.rau || "")}</td>
        <td class="detail-sm" data-label="Conținut">${(a.text || "").slice(0, 150)}${(a.text || "").length > 150 ? "…" : ""}</td>
        <td class="num" data-label="Din">${a.din || ""}</td></tr>`).join("");
    $("tabel-avize").innerHTML = `<div class="table-scroll"><table class="data stack-mobile">
      <thead><tr><th>Aviz</th><th class="num">sector</th><th>conținut</th><th class="num">din</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4" class="name">niciun aviz prioritar activ pe sectorul RO/BG</td></tr>`}</tbody></table>
      <p class="sub m-8-0-0">${d.active} avize active pe tot fluviul ·
        ${Object.entries(d.pe_tari).map(([t, n]) => `${t}:${n}`).join(" ")} ·
        afișate: cele prioritare (niveluri scăzute, restricții, dragaje, obstacole) de pe sectorul RO/BG ·
        sursă: rețeaua DanubeSTREAM, standard „Notices to Skippers”</p></div>`;
  } catch (e) {
    $("tabel-avize").innerHTML = `<div class="err-box">Avizele nu au putut fi încărcate.</div>`;
  }
}

/* ------------------------------------------------ comparația pe ani ----- */
const MMDD = (() => {
  const out = [];
  const dim = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  for (let m = 0; m < 12; m++)
    for (let d = 1; d <= dim[m]; d++)
      out.push(`${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`);
  return out;
})();
const MMDD_IDX = Object.fromEntries(MMDD.map((s, i) => [s, i]));
const MONTHS_RO = ["ian", "feb", "mar", "apr", "mai", "iun", "iul", "aug", "sep", "oct", "nov", "dec"];

function splitByYear(time, values) {
  const byYear = {};
  for (let i = 0; i < time.length; i++) {
    const t = time[i], v = values[i];
    const mmdd = t.slice(5);
    if (mmdd === "02-29" || v == null) continue;
    const y = t.slice(0, 4);
    (byYear[y] ||= new Array(365).fill(null))[MMDD_IDX[mmdd]] = v;
  }
  return byYear;
}

function bandStats(byYear, excludeYear) {
  const lo = [], range = [], med = [];
  for (let i = 0; i < 365; i++) {
    const vals = Object.entries(byYear)
      .filter(([y]) => y !== excludeYear)
      .map(([, arr]) => arr[i])
      .filter((v) => v != null)
      .sort((a, b) => a - b);
    if (!vals.length) { lo.push(null); range.push(null); med.push(null); continue; }
    lo.push(vals[0]);
    range.push(vals[vals.length - 1] - vals[0]);
    med.push(vals[Math.floor(vals.length / 2)]);
  }
  return { lo, range, med };
}

function xAxisMonths() {
  return {
    data: MMDD,
    axisLabel: {
      color: MUTED, fontFamily: MONO, fontSize: 11,
      interval: (i) => MMDD[i].endsWith("-01"),
      formatter: (v) => MONTHS_RO[+v.slice(0, 2) - 1],
    },
  };
}

function yearSeries(byYear, curYear, { cumulative = false } = {}) {
  const years = [curYear, curYear - 1, curYear - 2, curYear - 3].map(String);
  return years.flatMap((y, i) => {
    let arr = byYear[y];
    if (!arr) return [];
    if (cumulative) {
      let acc = 0;
      arr = arr.map((v) => (v == null ? null : +(acc += v).toFixed(1)));
    }
    return [{
      name: y, type: "line", data: arr, symbol: "none", z: 10 - i,
      lineStyle: { width: i === 0 ? 3 : 1.6, color: YEAR_RAMP[i] },
      itemStyle: { color: YEAR_RAMP[i] },
      emphasis: { focus: "series" },
      endLabel: i === 0 ? { show: true, color: YEAR_RAMP[0], fontFamily: MONO, fontSize: 11, formatter: y } : undefined,
    }];
  });
}

let chartAni, chartPrecip, chartPF;

async function loadYears(pointId) {
  $("titlu-debit-ani").textContent = "Debit zilnic pe ani — se încarcă…";
  try {
    const d = await jget(`/api/glofas/years?point=${pointId}&start=2015`);
    const byYear = splitByYear(d.time, d.discharge);
    const cur = new Date().getFullYear();
    const { lo, range, med } = bandStats(byYear, String(cur));
    const ref = `2015–${cur - 1}`;
    const opt = baseOpt();
    opt.xAxis = { ...opt.xAxis, ...xAxisMonths() };
    opt.yAxis.name = "m³/s"; opt.yAxis.nameTextStyle = { color: MUTED, fontFamily: MONO };
    opt.series = [
      { name: "min", type: "line", data: lo, stack: "band", symbol: "none", lineStyle: { width: 0 }, silent: true, tooltip: { show: false }, legendHoverLink: false },
      { name: `interval ${ref}`, type: "line", data: range, stack: "band", symbol: "none", lineStyle: { width: 0 }, areaStyle: { color: "rgba(255,255,255,0.07)" }, silent: true, tooltip: { show: false },
        // ECharts colorează pastila din legendă după culoarea SERIEI, nu după
        // areaStyle: fără asta, banda gri translucidă apărea în legendă verde.
        itemStyle: { color: "rgba(255,255,255,0.22)" } },
      { name: `mediană ${ref}`, type: "line", data: med, symbol: "none", lineStyle: { width: 1.4, type: "dashed", color: MUTED }, itemStyle: { color: MUTED } },
      ...yearSeries(byYear, cur),
    ];
    opt.legend.data = [...[cur, cur - 1, cur - 2, cur - 3].map(String), `mediană ${ref}`, `interval ${ref}`];
    chartAni ||= mkChart($("chart-ani"));
    chartAni.setOption(opt, { notMerge: true });
    $("titlu-debit-ani").textContent = `Debit zilnic pe ani — ${d.point.name}`;
    pill("GloFAS", d.stale ? "stale" : "ok");
  } catch (e) {
    $("titlu-debit-ani").textContent = "Debit zilnic pe ani — eroare la încărcare";
    pill("GloFAS", "err");
  }
}

async function loadPrecip(pointId) {
  $("titlu-precip").textContent = "Precipitații cumulate — se încarcă…";
  try {
    const d = await jget(`/api/precip?point=${pointId}&start=2015`);
    const byYear = splitByYear(d.time, d.precip);
    const cur = new Date().getFullYear();
    // mediană a cumulatelor anilor 2015–2025
    const cumYears = {};
    for (const [y, arr] of Object.entries(byYear)) {
      let acc = 0;
      cumYears[y] = arr.map((v) => (v == null ? null : +(acc += v).toFixed(1)));
    }
    const { med } = bandStats(cumYears, String(cur));
    const ref = `2015–${cur - 1}`;
    const opt = baseOpt();
    opt.xAxis = { ...opt.xAxis, ...xAxisMonths() };
    opt.yAxis.name = "mm"; opt.yAxis.nameTextStyle = { color: MUTED, fontFamily: MONO };
    opt.series = [
      { name: `mediană ${ref}`, type: "line", data: med, symbol: "none", lineStyle: { width: 1.4, type: "dashed", color: MUTED }, itemStyle: { color: MUTED } },
      ...yearSeries(byYear, cur, { cumulative: true }),
    ];
    opt.legend.data = [...[cur, cur - 1, cur - 2, cur - 3].map(String), `mediană ${ref}`];
    chartPrecip ||= mkChart($("chart-precip"));
    chartPrecip.setOption(opt, { notMerge: true });
    $("titlu-precip").textContent = `Precipitații cumulate de la 1 ianuarie — ${d.point.name} · date până la ${d.data_through || d.time.at(-1) || "–"}`;
    pill("ERA5", d.stale ? "stale" : d.source_fresh === false ? "limited" : "ok");
  } catch (e) {
    $("titlu-precip").textContent = "Precipitații — eroare la încărcare";
    pill("ERA5", "err");
  }
}

/* ------------------------------------------------------ Porțile de Fier -- */
async function renderPFChart() {
  try {
    const [ba, gr] = await Promise.all([
      jget("/api/glofas/recent?point=bazias&days=90"),
      jget("/api/glofas/recent?point=gruia&days=90"),
    ]);
    const today = aziRo();
    const idx = ba.time.filter((t) => t <= today);
    const gmap = Object.fromEntries(gr.time.map((t, i) => [t, gr.discharge[i]]));
    const bmap = Object.fromEntries(ba.time.map((t, i) => [t, ba.discharge[i]]));
    const opt = baseOpt();
    opt.grid.right = 110;
    opt.xAxis.data = idx.map((t) => t.slice(5));
    opt.yAxis.name = "m³/s"; opt.yAxis.nameTextStyle = { color: MUTED, fontFamily: MONO };
    opt.series = [
      { name: "Baziaș (model GloFAS)", type: "line", data: idx.map((t) => bmap[t] ?? null), symbol: "none",
        lineStyle: { width: 2, color: BLUE }, itemStyle: { color: BLUE },
        // fără endLabel: la ape mici seriile converg și etichetele se suprapun
        // exact în starea pe care panoul există s-o arate; legenda le numește deja.
        },
      { name: "Gruia (model GloFAS)", type: "line", data: idx.map((t) => gmap[t]), symbol: "none",
        lineStyle: { width: 2, color: ORANGE }, itemStyle: { color: ORANGE },
        },
    ];
    chartPF ||= mkChart($("chart-pf"));
    chartPF.setOption(opt, { notMerge: true });
  } catch (e) { /* pill-ul GloFAS acoperă eroarea */ }
}

function renderPFFacts(ov, afdj, hidmet) {
  const li = (k, v) => `<li><span class="k">${k}</span><span class="v">${v}</span></li>`;
  const inh = ov.inhga;
  const gGruia = (ov.glofas || []).find((p) => p.id === "gruia");
  const rs = Object.fromEntries((hidmet?.statii || []).map((s) => [s.statie, s]));
  const ro = Object.fromEntries((afdj?.statii || []).map((s) => [s.statie, s]));
  const rows = [];
  if (inh?.debit_bazias_m3s)
    rows.push(li("intrare · Baziaș", `<b>${fmtN.format(inh.debit_bazias_m3s)} m³/s</b> <span class="prov prov-masurat">măsurat</span> INHGA`));
  const gol = rs["Golubac"], bp = rs["Banatska Palanka"];
  if (gol) rows.push(li("lac · Golubac", `nivel <b>${fmtV(gol.nivel_cm)} cm</b> (${arrow(gol.variatie_cm)}) <span class="prov prov-masurat">măsurat</span> RHMZ`));
  if (bp) rows.push(li("lac · Banatska P.", `nivel <b>${fmtV(bp.nivel_cm)} cm</b> (${arrow(bp.variatie_cm)}) <span class="prov prov-masurat">măsurat</span> RHMZ`));
  const gruia = ro["Gruia"], prahovo = rs["Prahovo"];
  if (gruia) rows.push(li("ieșire · Gruia", `cotă <b>${fmtV(gruia.cota_cm)} cm</b> (${arrow(gruia.variatie_cm)}) <span class="prov prov-masurat">măsurat</span> AFDJ`));
  if (prahovo) rows.push(li("ieșire · Prahovo", `nivel <b>${fmtV(prahovo.nivel_cm)} cm</b> (${arrow(prahovo.variatie_cm)}) <span class="prov prov-masurat">măsurat</span> RHMZ`));
  if (gGruia?.discharge_m3s) rows.push(li("ieșire · debit", `≈ <b>${fmtN.format(gGruia.discharge_m3s)} m³/s</b> <span class="prov prov-model">model</span> GloFAS la Gruia`));
  rows.push(li("debit orar baraj", `<span class="prov prov-lipsa">nepublicat</span> — doar la Hidroelectrica / EPS`));
  $("pf-bilant").innerHTML = rows.join("");
}

async function renderEntsoe() {
  const li = (k, v) => `<li><span class="k">${k}</span><span class="v">${v}</span></li>`;
  try {
    const d = await jget("/api/entsoe");
    const rows = [];
    try {
      const s = await jget("/api/sen");
      if (s.hidro_mw != null)
        rows.push(li("hidro RO acum (SEN)", `<b>${fmtN.format(s.hidro_mw)} MW</b> toată țara; ponderea Porților de Fier nu se poate separa din acest agregat <span class="prov prov-masurat">măsurat</span> Transelectrica`));
    } catch (e) { /* SEN e opțional aici */ }
    if (d.activ && d.unitati?.length) {
      const last = d.unitati.map((u) => {
        const v = u.valori_mw.at(-1);
        return `${u.unitate}: <b>${v ? fmtN.format(v[1]) : "–"} MW</b>`;
      });
      rows.push(li("producție pe unități", `${last.join(" · ")} <span class="prov prov-masurat">măsurat</span> ENTSO-E`));
      rows.push(li("debit turbinat", `estimabil cu Q≈P/(ρ·g·H·η) <span class="prov prov-calculat">calculat</span>`));
      pill("ENTSO-E", "ok");
    } else {
      rows.push(li("producție pe unități", `<span class="prov prov-lipsa">indisponibilă aici</span> — integrarea opțională ENTSO-E nu este activată pe această instanță`));
      pill("ENTSO-E", "off");
    }
    rows.push(li("deversoare", `<span class="prov prov-lipsa">nepublicat</span> — cere pozițiile vanelor și curbele de descărcare`));
    rows.push(li("ecluzări", `<span class="prov prov-lipsa">nepublicat</span> — jurnalele de manevră nu sunt flux public`));
    $("pf-entsoe").innerHTML = rows.join("");
  } catch (e) {
    $("pf-entsoe").innerHTML = li("stare", "eroare la interogarea ENTSO-E");
  }
}

/* --------------------------------------------------------------- delta -- */
async function renderDelta(afdj) {
  const li = (k, v) => `<li><span class="k">${k}</span><span class="v">${v}</span></li>`;
  try {
    const d = await jget("/api/delta");
    const tot = d.puncte?.ceatal_izmail;
    const rows = [];
    if (tot?.discharge_m3s != null)
      rows.push(li("debit total", `≈ <b>${fmtN.format(tot.discharge_m3s)} m³/s</b> <span class="prov prov-model">model</span> GloFAS · ${tot.date}`));
    if (d.distributie?.valid) {
      rows.push(li("Chilia / Tulcea", `<b>${d.distributie.chilia_pct}%</b> / <b>${d.distributie.tulcea_pct}%</b> <span class="prov prov-calculat">calculat</span> din model`));
    } else {
      rows.push(li("împărțirea pe brațe", `<span class="prov prov-lipsa">necalculabil</span> — modelul rutează tot debitul pe o singură celulă la bifurcație, iar verificarea automată a respins rezultatul; nu se poate calcula onest din datele publice`));
    }
    rows.push(li("reper istoric", `campaniile de măsurători au arătat de-a lungul timpului Chilia ≈ 50–58%, Tulcea ≈ 42–50% (în scădere pe Chilia, de la deceniu la deceniu) — a se citi rapoartele INHGA / Comisia Dunării, nu ca valoare de azi`));
    $("delta-intrare").innerHTML = rows.join("");
  } catch (e) {
    $("delta-intrare").innerHTML = li("stare", "eroare la încărcare");
  }
  const want = ["Isaccea", "Tulcea", "Sulina", "Galati", "Galați"];
  const rows2 = (afdj?.statii || [])
    .filter((s) => want.includes(s.statie))
    .map((s) => li(s.statie + ` · km ${fmtV(s.km)}`,
      `cotă <b>${fmtV(s.cota_cm)} cm</b> (${arrow(s.variatie_cm)})${s.temp_apa_c != null ? ` · apă ${fmt1.format(s.temp_apa_c)} °C` : ""} · observat ${obsData(s.actualizat)}`));
  $("delta-cote").innerHTML = rows2.join("") ||
    li("stare", "AFDJ indisponibil momentan");
}

/* ------------------------------------------------------------- anomalii -- */
function divergingColor(p) {
  // P0 (secetă) roșu → P50 gri neutru → P100 (ape mari) albastru
  p = Math.max(0, Math.min(100, p));
  const lerp = (a, b, t) => Math.round(a + (b - a) * t);
  const hex = (r, g, b) => `rgb(${r},${g},${b})`;
  const R = [230, 103, 103], G = [56, 56, 53], B = [57, 135, 229];
  if (p <= 50) { const t = p / 50; return hex(lerp(R[0], G[0], t), lerp(R[1], G[1], t), lerp(R[2], G[2], t)); }
  const t = (p - 50) / 50; return hex(lerp(G[0], B[0], t), lerp(G[1], B[1], t), lerp(G[2], B[2], t));
}

const SEV_LABEL = { extrem: "extrem", sever: "sever", atentie: "atenție", normal: "în limite", info: "info" };
const sevChip = (s) => `<span class="sev sev-${s}">${SEV_LABEL[s] || s}</span>`;

// Mesajul rupturii INHGA↔model. Backendul marchează o undă de debit numai când
// modelul independent s-a mișcat ≥ prag și măsurătoarea în același sens; un
// salt doar al seriei oficiale rămâne o ruptură de verificat.
function ratioBreakMessage(m, sev) {
  const v = m.variatie_debit_pct;
  if (sev === "normal") {
    return `Cifra oficială românească se mișcă <b>consecvent</b> cu modelul Copernicus; relația dintre serii nu s-a rupt în fereastra testată.`;
  }
  if (m.in_timpul_variatiei_debitului && v) {
    return `Relația dintre cifra oficială și modelul independent s-a schimbat <b>în timpul unei variații de debit</b>:
      față de săptămâna anterioară, modelul s-a modificat cu ${signedPct(v.model)}, iar debitul oficial cu ${signedPct(v.oficial)}.
      Modelele reacționează adesea altfel la o undă de creștere sau de scădere, deci ruptura poate fi tranzitorie;
      dacă persistă după stabilizarea debitului, de verificat metoda, stația sau râul.`;
  }
  return `Relația dintre cifra oficială și modelul independent <b>s-a schimbat recent</b> — de verificat ce s-a modificat (metodă, stație sau râu).`;
}

function signedPct(x) {
  return `${new Intl.NumberFormat("ro-RO", { maximumFractionDigits: 1, signDisplay: "exceptZero" }).format(x)}%`;
}

async function renderAnomalii() {
  let d;
  try { d = await jget("/api/anomalii"); }
  catch (e) {
    $("anom-strip").innerHTML = `<div class="err-box">Raportul de anomalii nu a putut fi calculat (arhivele GloFAS nu au răspuns).</div>`;
    $("anom-verdicte").innerHTML = "";
    return;
  }

  // banda de percentile de-a lungul râului (amonte → aval)
  $("anom-strip").innerHTML = (d.climatologie || []).map((c) => {
    const a = c.azi || {};
    const p = a.pct;
    return `<div class="anom-cell"${c.nota ? ` title="${c.nota}"` : ""}>
      <div class="bar" data-bar-c="${p != null ? divergingColor(p) : "var(--grid)"}"></div>
      <div class="n">${c.name}</div>
      <div class="p">${a.sub_minimul_referintei ? "sub minim" : `P${p != null ? fmt1.format(p) : "?"}`} <small>· ${a.value != null ? fmtN.format(a.value) + " m³/s" : ""}${a.date ? " · " + a.date.slice(5) : ""}</small></div>
      <div class="d">${p == null ? "percentilă indisponibilă"
        : c.streak_sub_p10 > 0 ? `${zileRo(c.streak_sub_p10)} sub P10${
            c.deficit_sub_p10 ? ` · <b>${fmt1.format(c.deficit_sub_p10.km3)} km³</b> sub prag` : ""}`
        : "ultima zi ≥ P10"} · ${
        c.ani_mai_mici != null && c.ani_referinta
          ? `mai mic în ${c.ani_mai_mici} din ${c.ani_referinta} ani`
          : "comparație pe ani indisponibilă"}</div>
      <div class="mt-6">${sevChip(c.severitate)}${c.nota ? ` <span class="sev sev-atentie">⚛ CNE</span>` : ""}</div>
      ${c.nota ? `<div class="d mt-6">${c.nota}</div>` : ""}
    </div>`;
  }).join("");

  // verdictele
  const cards = [];

  // 1. climatologie — sinteză valabilă la ape mici, normale sau mari
  const clim = (d.climatologie || []).filter((c) => c.azi?.pct != null);
  if (clim.length) {
    const ordered = [...clim].sort((a, b) => a.azi.pct - b.azi.pct);
    const medPct = ordered[Math.floor(ordered.length / 2)].azi.pct;
    const subP10 = clim.filter((c) => c.azi.pct < 10);
    const pesteP90 = clim.filter((c) => c.azi.pct > 90);
    const maxStreak = Math.max(0, ...clim.map((c) => c.streak_sub_p10 || 0));
    let titlu, sev, mesaj, probe;
    if (medPct < 25) {
      const worst = ordered[0];
      const amonte = clim.filter((c) => (c.km || 0) > 1100);
      const amonteLow = amonte.filter((c) => c.azi.pct < 10);
      const origine = amonteLow.length >= Math.ceil(amonte.length * 0.6)
        ? `Semnalul este deja prezent în majoritatea secțiunilor amonte; deficitul nu începe la granița României.`
        : `Distribuția pe transect este mixtă; localizarea cauzelor cere mai mult decât aceste percentile.`;
      titlu = "Debite sub normalul sezonului";
      sev = worst.severitate;
      mesaj = `Cea mai joasă secțiune este ${worst.name}, la P${fmt1.format(worst.azi.pct)}.
        ${origine}`;
      probe = `${subP10.length} din ${clim.length} secțiuni sub P10 · mediană P${fmt1.format(medPct)} ·
        serie maximă ${zileRo(maxStreak)} sub P10`;
    } else if (medPct > 75) {
      const highest = ordered.at(-1);
      titlu = "Debite peste normalul sezonului";
      sev = highest.severitate;
      mesaj = `Cea mai ridicată secțiune este ${highest.name}, la P${fmt1.format(highest.azi.pct)}.`;
      probe = `${pesteP90.length} din ${clim.length} secțiuni peste P90 · mediană P${fmt1.format(medPct)}`;
    } else {
      titlu = "Debite în intervalul sezonier obișnuit";
      sev = "normal";
      mesaj = `Mediana transectului este P${fmt1.format(medPct)}; nu domină nici semnalul de ape mici, nici cel de ape mari.`;
      probe = `${subP10.length} secțiuni sub P10 · ${pesteP90.length} peste P90 · ${clim.length} evaluate`;
    }
    cards.push(`<div class="card verdict">
      <h3>${titlu} ${sevChip(sev)}</h3>
      <p class="v">${mesaj}</p>
      <div class="evi">${probe}</div>
      <p class="met">Metodă: percentila empirică a ferestrei calendaristice ±7 zile, GloFAS ${clim[0].reference_period
        ? `${clim[0].reference_period.effective_start}–${clim[0].reference_period.effective_end}` : "perioadă efectivă indisponibilă"}.
        Este un reper de model, nu o clasificare oficială INHGA.</p>
    </div>`);
  }

  // 2. bilanțul Baziaș→Gruia
  const b = d.bilant;
  if (b) {
    const sev = Math.abs(b.z) > 2.5 ? "sever" : Math.abs(b.z) > 1.5 ? "atentie" : "normal";
    const msg = sev === "normal"
      ? `Reziduul modelat intrare→ieșire la Porțile de Fier este <b>în limitele istorice</b>; nu apare o divergență neobișnuită în acest test.`
      : sev === "atentie"
        ? `Reziduul bilanțului e <b>ușor în afara tiparului</b> lunii — de urmărit în zilele următoare.`
        : `Reziduul bilanțului e <b>persistent în afara tiparului istoric</b> — exact genul de divergență care merită investigată și cerută oficial.`;
    cards.push(`<div class="card verdict">
      <h3>Bilanț Baziaș → Gruia ${sevChip(sev)}</h3>
      <p class="v">${msg}</p>
      <div class="evi">timp de propagare estimat: ${zileRo(b.lag_zile)} (corelație ${b.corelatie})<br>
        reziduu acum: ${b.reziduu_curent_pct}% · istoric în această lună: ${b.reziduu_istoric_pct}% ± ${b.sd_pct}%<br>
        abatere: z = ${b.z}</div>
      <p class="met">Metodă: (Gruia − Baziaș decalat) / Baziaș, ${b.fereastra}. Nu separă
        umplerea lacului de captări — pentru asta e nevoie de telemetria barajului (nepublicată).</p>
    </div>`);
  }

  // 3. măsurat vs model
  const m = d.masurat_vs_model;
  if (m) {
    if (m.insuficient) {
      cards.push(`<div class="card verdict">
        <h3>INHGA vs. model independent ${sevChip("info")}</h3>
        <p class="v">${m.nota}.</p>
        <p class="met">Compară debitul oficial la Baziaș (buletinele INHGA, arhivă publică) cu
          modelul Copernicus — o schimbare bruscă a relației ar fi un semnal.</p>
      </div>`);
    } else {
      const sev = Math.abs(m.z) > 2.5 ? "sever" : Math.abs(m.z) > 1.5 ? "atentie" : "normal";
      const v = m.variatie_debit_pct;
      const msg = ratioBreakMessage(m, sev);
      cards.push(`<div class="card verdict">
      <h3>INHGA vs. model separat ${sevChip(sev)}</h3>
        <p class="v">${msg}</p>
        <div class="evi">raport oficial/model: ${m.raport_mediu} ± ${m.sd} (${m.n_etalon || m.n} zile-etalon)<br>
          ultimele 7 zile: ${m.raport_ultimele7} · abatere: z = ${m.z}${v
            ? `<br>variație față de săptămâna anterioară: oficial ${signedPct(v.oficial)} · model ${signedPct(v.model)}` : ""}</div>
        <p class="met">În fereastra-etalon, ${Number(m.raport_mediu) < 0.97
          ? `debitul modelat a fost în medie mai mare decât cel oficial (raport oficial/model ~${m.raport_mediu})`
          : Number(m.raport_mediu) > 1.03
            ? `debitul modelat a fost în medie mai mic decât cel oficial (raport oficial/model ~${m.raport_mediu})`
            : `debitul modelat și cel oficial au fost apropiate în medie (raport oficial/model ~${m.raport_mediu})`}.
          Un bias stabil poate fi normal la modele; schimbarea bruscă a relației este semnalul.</p>
      </div>`);
    }
  }

  // 5. verificarea încrucișată a mirelor (AFDJ vs. rețeaua de navigație)
  const mc = d.mire_crosscheck;
  if (mc) {
    const sev = mc.mediana_abatere_cm <= 10 ? "normal" : mc.mediana_abatere_cm <= 25 ? "atentie" : "sever";
    const msg = sev === "normal"
      ? `AFDJ și rețeaua de navigație DanubeSTREAM raportează cote <b>apropiate</b> pe stațiile și momentele comparate.`
      : `Cele două sisteme diferă mai mult decât ar explica ora citirii — <b>de investigat stațiile din listă</b>.`;
    cards.push(`<div class="card verdict">
      <h3>Mire încrucișate: AFDJ ↔ navigație ${sevChip(sev)}</h3>
      <p class="v">${msg}</p>
      <div class="evi">${mc.statii_comune} stații comune · abatere mediană ${fmt1.format(mc.mediana_abatere_cm)} cm · maximă ${fmt1.format(mc.max_abatere_cm)} cm<br>
        ${mc.top.map((t) => `${t.statie}: AFDJ ${fmtN.format(t.afdj_cm)} vs portal ${fmtN.format(t.portal_cm)} (${t.diferenta_cm > 0 ? "+" : ""}${fmt1.format(t.diferenta_cm)} cm)`).join("<br>")}</div>
      <p class="met">${mc.metoda}.</p>
    </div>`);
  }

  // 6. altimetria este o probă secundară, nu un vot de adevăr
  if (d.satelit) {
    const s = d.satelit;
    const usable = !d.stale && !s.delivery_stale && s.poate_sustine_context && s.mediana_pct != null;
    const sev = usable ? "info" : "atentie";
    cards.push(`<div class="card verdict">
      <h3>Altimetrie satelitară — shadow ${sevChip(sev)}</h3>
      <p class="v">${usable
        ? (s.mediana_pct <= 15
          ? `Observațiile eligibile indică niveluri joase în propriile serii, ca <b>probă secundară datată</b>.`
          : `Observațiile eligibile nu indică un semnal generalizat de niveluri foarte joase.`)
        : d.stale ? "Raportul este expirat. Acoperirea de la data calculului rămâne doar un reper istoric."
        : s.delivery_stale ? "HydroWeb a livrat o copie expirată. Observațiile sunt excluse din evaluare."
        : `Acoperirea sau calitatea nu sunt suficiente pentru un context satelitar distribuit pe întregul curs.`}</p>
      <div class="evi">${d.stale ? "La calcul · " : ""}${s.statii}/${s.statii_total} stații eligibile · ${s.statii_excluse} excluse ·
        ${s.segmente?.length || 0}/3 segmente${s.mediana_pct != null ? ` · mediană P${fmt1.format(s.mediana_pct)} · ${s.sub_p10} sub P10` : ""}</div>
      <p class="met">${s.metoda}. ${s.limita || ""}</p>
    </div>`);
  }

  // perechi măsurat↔model pe alte teritorii
  [["germania", "Germania: miră ↔ model", "WSV (federal german)"],
   ["ungaria", "Ungaria: miră ↔ model", "OVF (Hydroinfo/DanubeHIS)"],
   ["serbia", "Serbia: miră ↔ model", "RHMZ/Hydroinfo"]].forEach(([key, titlu, cine]) => {
    const g = d[key];
    if (!g) return;
    const eligible = g.integrity_eligible !== false;
    const sev = !eligible ? "atentie" : g.coerent ? "normal" : "sever";
    const delivery = key === "ungaria"
      ? `<br>livrări OVF: Hydroinfo ${g.hydroinfo_m3s != null ? fmtN.format(g.hydroinfo_m3s) + " m³/s" : "–"} ·
         DanubeHIS ${g.danubehis_m3s != null ? fmtN.format(g.danubehis_m3s) + " m³/s" : "–"}${g.diferenta_livrari_pct != null
           ? ` · diferență ${g.diferenta_livrari_pct > 0 ? "+" : ""}${fmt1.format(g.diferenta_livrari_pct)}%` : ""}`
      : "";
    cards.push(`<div class="card verdict">
      <h3>${titlu} ${sevChip(sev)}</h3>
      <p class="v">${!eligible
        ? `Valoarea este afișată numai ca <b>context</b>; transportul sursei nu permite folosirea ei ca test de integritate.`
        : g.coerent
        ? `Măsurătoarea ${cine} și modelul sunt <b>compatibile cu banda largă de control</b>.`
        : `Raport măsurat/model în afara plauzibilului — <b>de investigat</b>.`}</p>
      <div class="evi">măsurat ${fmtN.format(g.masurat_m3s)} m³/s · model ${fmtN.format(g.model_m3s)} m³/s · raport ${g.raport}${delivery}</div>
      <p class="met">${g.metoda}.${g.limit ? ` ${g.limit}.` : ""}</p>
    </div>`);
  });

  // Austria — screening de nivel, nu verdict de retenție
  if (d.austria) {
    const a = d.austria;
    const sev = a.suspiciune_retentie ? "sever" : "normal";
    const scad = a.statii.filter((s) => s.trend_cm_30z < 0).length;
    cards.push(`<div class="card verdict">
      <h3>Austria: trendul nivelurilor ${sevChip(sev)}</h3>
      <p class="v">${a.suspiciune_retentie
        ? `Nivelurile austriece cresc pe fond de intrare în scădere — un semnal de <b>investigat</b> cu debite și curbe cotă–volum.`
        : `${scad} din ${a.statii.length} mire austriece sunt în scădere pe ultimele 30 de zile. Screeningul nu arată o creștere generalizată a cotelor, dar <b>nu poate exclude retenția</b>.`}</p>
      <div class="evi">trend median mire AT: ${a.mediana_trend_cm > 0 ? "+" : ""}${fmt1.format(a.mediana_trend_cm)} cm/30 zile ·
        intrare Germania (Hofkirchen): ${a.intrare_trend_pct != null ? (a.intrare_trend_pct > 0 ? "+" : "") + fmt1.format(a.intrare_trend_pct) + "%" : "–"}<br>
        ${a.statii.slice(0, 5).map((s) => `${s.statie} ${s.trend_cm_30z > 0 ? "+" : ""}${fmt1.format(s.trend_cm_30z)}`).join(" · ")}</div>
      <p class="met">${a.metoda} Surse oficiale austriece pentru verificare fină:
        <a href="https://ehyd.gv.at" target="_blank" rel="noopener">eHYD</a> ·
        <a href="https://www.doris.bmk.gv.at" target="_blank" rel="noopener">DoRIS</a> ·
        <a href="https://www.verbund.com/en/group/news-press/press-releases/2026/5/13/corporate-news-results-quarter-12026" target="_blank" rel="noopener">VERBUND — rezultate trimestriale</a>.
        <span class="prov prov-lipsa">reper static</span> Raportul T1 2026 dădea un coeficient
        hidro de 0,78; cifra nu se actualizează odată cu acest panou și trebuie recitită la sursă.</p>
    </div>`);
  }

  // 4. coerența precipitații ↔ debit
  const pr = d.precipitatii;
  if (pr && pr.zone?.length) {
    const minP = Math.min(...pr.zone.map((z) => z.pct ?? 100));
    const debitLow = pr.debit_pct != null && pr.debit_pct <= 10;
    const consistent = debitLow ? minP <= 20 : true;
    const sev = consistent ? "normal" : "atentie";
    const msg = consistent
      ? `Debitul mic este <b>compatibil</b> cu precipitații rare în cel puțin o zonă amonte. Această euristică nu separă efectele solului, zăpezii, stocării sau captărilor.`
      : `Debitul e mai scăzut decât ar sugera precipitațiile din amonte — <b>necorelare de investigat</b> (sol, zăpadă, gestiune sau captări; nedeterminabil doar din date publice).`;
    cards.push(`<div class="card verdict">
      <h3>Precipitații ↔ debit ${sevChip(sev)}</h3>
      <p class="v">${msg}</p>
      <div class="evi">${pr.zone.map((z) => `${z.eticheta}: ${fmt1.format(z.cum90_mm)} mm/90 zile · P${z.pct}`).join("<br>")}<br>
        debit Baziaș: P${pr.debit_pct}</div>
      <p class="met">Euristic: percentila cumulului de precipitații pe 90 de zile (ERA5, 2000–prezent,
        aceeași fereastră calendaristică) față de percentila debitului. Orientativ, nu bilanț hidrologic.</p>
    </div>`);
  }

  $("anom-verdicte").innerHTML = cards.join("");
}

/* ------------------------------------------------------------ statistici -- */
const pctSign = (v) =>
  v == null ? "–" :
  v > 0 ? `<span class="up">+${fmt1.format(v)}%</span>` :
  v < 0 ? `<span class="down">−${fmt1.format(Math.abs(v))}%</span>` : "0%";

async function renderStatistici() {
  let d;
  try { d = await jget("/api/statistici"); }
  catch (e) {
    $("tabel-stat-debit").innerHTML = `<div class="err-box">Statisticile nu au putut fi calculate.</div>`;
    $("tabel-stat-precip").innerHTML = "";
    return;
  }

  const flowPeriod = d.reference_periods?.glofas;
  $("stats-glofas-reference").textContent = flowPeriod
    ? `model GloFAS · referință efectivă ${flowPeriod.effective_start}–${flowPeriod.effective_end}`
    : "model GloFAS · referință efectivă indisponibilă";
  const rainPeriod = d.reference_periods?.era5;
  $("stats-era5-reference").textContent = rainPeriod
    ? `reanaliza ERA5 · referință efectivă ${rainPeriod.effective_start}–${rainPeriod.effective_end}`
    : "reanaliza ERA5 · referință efectivă indisponibilă";

  $("tabel-stat-debit").innerHTML = `<div class="scroll-x"><table class="data">
    <thead><tr><th>Secțiune</th><th class="num">km</th><th class="num">ultima zi<br>m³/s</th>
      <th class="num">observat</th>
      <th class="num">normala zilei<br>m³/s</th><th class="num">abatere</th>
      <th class="num">percentilă</th><th class="num">zile&lt;P10</th>
      <th class="num">ani mai mici</th></tr></thead>
    <tbody>${(d.debit || []).map((r) => `
      <tr><td class="name">${r.name}</td>
        <td class="num">${fmtN.format(r.km)}</td>
        <td class="num">${r.azi_m3s != null ? fmtN.format(r.azi_m3s) : "–"}</td>
        <td class="num">${obsData(r.data)}</td>
        <td class="num">${r.normala_zilei_m3s != null ? fmtN.format(r.normala_zilei_m3s) : "–"}</td>
        <td class="num">${pctSign(r.abatere_pct)}</td>
        <td class="num">${r.percentila != null ? "P" + fmt1.format(r.percentila) : "–"}</td>
        <td class="num">${r.zile_sub_p10}</td>
        <td class="num">${r.ani_mai_mici}/${r.ani_referinta}</td></tr>`).join("")}
    </tbody></table></div>`;

  const b = (x) => x || {};
  $("tabel-stat-precip").innerHTML = `<div class="scroll-x"><table class="data">
    <thead><tr><th>Zonă</th><th class="num">ian→ultima dată mm</th><th class="num">mediană</th>
      <th class="num">abatere</th><th class="num">ani mai uscați</th>
      <th class="num">iarnă mm</th><th class="num">mediană</th><th class="num">abatere</th>
      <th class="num">ninsoare cumulată</th>
      <th class="num">ult. 90 zile</th></tr></thead>
    <tbody>${(d.precipitatii || []).map((r) => `
      <tr><td class="name">${r.zona}</td>
        <td class="num">${b(r.ian_azi).cumul_mm != null ? fmtN.format(r.ian_azi.cumul_mm) : "–"}</td>
        <td class="num">${b(r.ian_azi).mediana_mm != null ? fmtN.format(r.ian_azi.mediana_mm) : "–"}</td>
        <td class="num">${pctSign(b(r.ian_azi).abatere_pct)}</td>
        <td class="num">${b(r.ian_azi).ani_mai_uscati != null ? `${r.ian_azi.ani_mai_uscati}/${r.ian_azi.ani}` : "–"}</td>
        <td class="num">${b(r.iarna).cumul_mm != null ? fmtN.format(r.iarna.cumul_mm) : "–"}</td>
        <td class="num">${b(r.iarna).mediana_mm != null ? fmtN.format(r.iarna.mediana_mm) : "–"}</td>
        <td class="num">${pctSign(b(r.iarna).abatere_pct)}</td>
        <td class="num">${b(r.zapada_iarna).cumul_cm != null ? `${fmtN.format(r.zapada_iarna.cumul_cm)} cm ${pctSign(r.zapada_iarna.abatere_pct)}` : "–"}</td>
        <td class="num">${b(r.ultimele90).pct != null ? "P" + fmt1.format(r.ultimele90.pct) : "–"}</td></tr>`).join("")}
    </tbody></table>
    <p class="sub m-8-0-0">date până la ${d.precipitatii[0]?.pana_la || "–"} (ERA5 are câteva zile întârziere) ·
      „ani mai uscați” = câți ani din referință au avut mai puțină apă în aceeași fereastră ·
      ninsoare = suma ERA5 în cm de zăpadă proaspătă, nu stratul rămas pe sol și nu rezerva de apă din zăpadă</p></div>`;
}

/* ------------------------------------------------------------ unde e apa -- */
async function renderApeMici() {
  const puncte = ["passau", "bazias", "gruia", "zimnicea", "cernavoda", "ceatal_izmail"];
  const rez = await Promise.allSettled(
    puncte.map((p) => jget(`/api/ape-mici?point=${p}`)));
  const ok = rez.filter((r) => r.status === "fulfilled").map((r) => r.value);
  if (!ok.length) {
    $("tabel-ape-mici").innerHTML =
      `<div class="err-box">Indicii de ape mici nu au putut fi calculați acum.</div>`;
    return;
  }
  const rows = ok.map((r) => {
    const f = r.curba_duratei_m3s || {};
    // Sub 7Q10 = an hidrologic mai sever decât unul din zece, în seria modelului.
    const sub = r.sub_7Q10_acum;
    return `<tr>
      <td class="name" data-label="Secțiune"><b>${r.name}</b><br><span class="table-detail">${r.ani_folositi} ani · ${r.perioada?.start}–${r.perioada?.end}</span></td>
      <td class="num" data-label="MAM7 (m³/s)">${fmtV(r.MAM7_m3s)}<br><small>fără sezon rece ${fmtV(r.MAM7_fara_sezon_rece_m3s)}</small></td>
      <td class="num" data-label="7Q10 (m³/s)"><b>${fmtV(r["7Q10_m3s"])}</b></td>
      <td class="num" data-label="Minim an hidrologic curent (m³/s)">${fmtV(r.minim_an_curent_m3s)}${
        sub === true ? `<br><span class="sev sev-sever">sub 7Q10</span>`
        : sub === false ? `<br><span class="table-detail">peste 7Q10</span>` : ""}</td>
      <td class="num" data-label="Q90 (m³/s)">${fmtV(f.Q90)}</td>
      <td class="num" data-label="Q95 (m³/s)">${fmtV(f.Q95)}</td>
      <td class="num" data-label="Q99 (m³/s)">${fmtV(f.Q99)}</td>
    </tr>`;
  }).join("");
  const limite = ok[0]?.limite || "";
  $("tabel-ape-mici").innerHTML = `<div class="scroll-x"><table class="data stack-mobile">
    <thead><tr><th>Secțiune</th><th class="num">MAM7<br>m³/s</th><th class="num">7Q10<br>m³/s</th>
      <th class="num">minim an curent<br>m³/s</th><th class="num">Q90<br>m³/s</th>
      <th class="num">Q95<br>m³/s</th><th class="num">Q99<br>m³/s</th></tr></thead>
    <tbody>${rows}</tbody></table></div>
    <p class="sub m-8-0-0"><b>Limite:</b> ${limite}</p>`;
}

async function renderBilantApa() {
  let d;
  try { d = await jget("/api/bilant-apa"); }
  catch (e) {
    $("bilant-card").innerHTML = `<div class="err-box">Bilanțul nu a putut fi calculat acum.</div>`;
    return;
  }
  if (!d?.bazin_superior || !d?.bazias || !d?.pana_la || !d.bazias.normal_km3) {
    $("bilant-card").innerHTML = `<div class="err-box">Bilanțul are date incomplete momentan — revine la următoarea reîmprospătare.</div>`;
    return;
  }
  const b = d.bazin_superior, bz = d.bazias;
  const maxRef = Math.max(b.ploaie_normal_km3, b.ploaie_km3);
  const bar = (val, normal, color) => {
    const w = (x) => Math.max(1, Math.round(100 * x / maxRef));
    return `<div class="m-4-0-10">
      <div class="bar-track" data-bar-w="${w(normal)}"></div>
      <div class="bar-fill" data-bar-w="${w(val)}" data-bar-c="${color}"></div>
    </div>`;
  };
  const row = (label, val, normal, color, note) => `
    <tr><td class="name w-26">${label}<br><span class="c-muted-sm">${note || ""}</span></td>
        <td class="w-44">${bar(val, normal, color)}</td>
        <td class="num"><b>${fmt1.format(val)}</b> km³</td>
        <td class="num">${fmt1.format(normal)} km³</td>
        <td class="num">${pctSign(Math.round(1000 * (val - normal) / normal) / 10)}</td></tr>`;

  const abaterePct = Math.round(100 * (bz.volum_km3 - bz.normal_km3) / bz.normal_km3);
  const analysisYear = Number(d.pana_la.slice(0, 4));
  const volumStatus = abaterePct < 0
    ? `<b class="c-serious">deficit ${fmt1.format(bz.deficit_fata_de_normala_km3)} km³ (${Math.abs(abaterePct)}%)</b>`
    : abaterePct > 0
      ? `<b class="c-good">surplus ${fmt1.format(-bz.deficit_fata_de_normala_km3)} km³ (${abaterePct}%)</b>`
      : `<b>la nivelul medianei</b>`;
  const fereastra = `1 ian – ${d.pana_la.slice(8)}.${d.pana_la.slice(5, 7)}`;
  // Perioada efectivă vine din date: codificată de mână, eticheta minte de
  // îndată ce arhiva nu ajunge până în 1991.
  const rp = (d.reference_periods || {}).glofas_bazias || {};
  const refBazias = (rp.effective_start && rp.effective_end)
    ? `${rp.effective_start}–${rp.effective_end}` : "disponibili în model";
  $("bilant-card").innerHTML = `
    <p class="lede-inline">
      Prin secțiunea Baziaș ar fi trecut, <b>după modelul GloFAS</b>, în intervalul <b>${fereastra}</b>,
      <b>${fmt1.format(bz.volum_km3)} km³</b>, față de <b>${fmt1.format(bz.normal_km3)} km³</b> —
      mediana <b>exact aceluiași interval</b> în anii ${refBazias} ai aceluiași model —
      ${volumStatus}. Mai jos este screeningul P−Q pentru bazinul superior
      (aceeași fereastră pentru toți anii):</p>
    <div class="scroll-x"><table class="data">
      <thead><tr><th>Rând din bilanț</th><th>normal (gri) vs. ${analysisYear}</th>
        <th class="num">${analysisYear} (${fereastra})</th><th class="num">normal (${fereastra})</th><th class="num">abatere</th></tr></thead>
      <tbody>
        ${row("① Precipitații estimate", b.ploaie_km3, b.ploaie_normal_km3, "#3987e5",
              "6 puncte ERA5 × aria bazinului")}
        ${row("② Debit modelat la Passau", b.rau_passau_km3, b.rau_normal_km3, "#6da7ec",
              "GloFAS, cumulat")}
        ${row("③ Rezidual P−Q", b.rezidual_p_minus_q_km3, b.rezidual_p_minus_q_normal_km3, "#898781",
              "evapotranspirație + stocuri + schimburi + erori")}
      </tbody></table></div>
    <p class="sub m-12-0-0">${(() => {
      const dP = b.ploaie_km3 - b.ploaie_normal_km3;
      const dQ = b.rau_passau_km3 - b.rau_normal_km3;
      const dR = b.rezidual_p_minus_q_km3 - b.rezidual_p_minus_q_normal_km3;
      return `Față de mediană: precipitații ${dP >= 0 ? "+" : ""}<b>${fmt1.format(dP)} km³</b>,
        debit la Passau ${dQ >= 0 ? "+" : ""}<b>${fmt1.format(dQ)} km³</b>, rezidual
        ${dR >= 0 ? "+" : ""}<b>${fmt1.format(dR)} km³</b>. Identitatea P = Q + rezidual se închide
        prin definiție; <b>nu demonstrează cauza</b>. Cele șase puncte nu sunt o medie areală,
        debitul este modelat, iar rezidualul amestecă evapotranspirația, zăpada și celelalte
        stocuri, captările/transferurile și erorile de estimare.`;
    })()}
      ${d.grace ? `Apa totală stocată în casetă (GRACE, ${d.grace.luna}${d.stale || d.grace.stale ? ", cache expirat" : ""}): anomalie ${fmt1.format(d.grace.anomalie_km3)} km³ —
      include apa de suprafață, solul și subteranul, deci NU e o verigă independentă de rezidualul de mai sus.` : ""}
      ${d.consum_uman_nota}. <span class="prov prov-calculat">calculat</span> · ${d.metoda} · date până la ${d.pana_la}</p>`;
}

/* ----------------------------------------------------------- contra-probe -- */
const deacc = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();

async function renderContraProbe(afdj, portal) {
  const li = (k, v) => `<li><span class="k">${k}</span><span class="v">${v}</span></li>`;

  // 1. DanubeSTREAM — toate țările + cross-check cu AFDJ pe stațiile românești
  try {
    const d = portal || await jget("/api/danubeportal");
    const tari = {};
    d.mire.forEach((m) => (tari[m.tara] = (tari[m.tara] || 0) + 1));
    const afdjMap = {};
    (afdj?.statii || []).forEach((s) => (afdjMap[deacc(s.statie)] = s));
    const compar = d.mire
      .filter((m) => m.tara === "RO" && m.cota_cm != null
                     && afdjMap[deacc(m.statie)]?.cota_cm != null)
      .map((m) => ({ m, a: afdjMap[deacc(m.statie)], d: m.cota_cm - afdjMap[deacc(m.statie)].cota_cm }))
      .sort((x, y) => Math.abs(y.d) - Math.abs(x.d));
    const maxAbat = compar.length ? Math.round(Math.max(...compar.map((c) => Math.abs(c.d)))) : null;
    const sel = ["Achleiten", "Bratislava", "Budapest", "Mohács", "Bezdan", "Ruse"];
    const rows = d.mire
      .filter((m) => sel.some((s) => deacc(m.statie).includes(deacc(s))))
      .slice(0, 6)
      .map((m) => `<tr><td class="name">${m.statie} <span class="c-muted">${m.tara}</span></td>
        <td class="num">${m.km != null ? fmtN.format(m.km) : ""}</td>
        <td class="num">${fmtV(m.cota_cm)}</td>
        <td class="num">${(m.masurat_utc || "").slice(11, 16)} UTC</td></tr>`).join("");
    $("cp-danubeportal").innerHTML = `<table class="data">
      <thead><tr><th>Miră</th><th class="num">km</th><th class="num">cotă cm</th><th class="num">ora</th></tr></thead>
      <tbody>${rows}</tbody></table>
      <p class="sub m-10-0-0">${d.mire.length} mire active ·
        ${Object.entries(tari).map(([t, n]) => `${t}:${n}`).join(" ")}</p>
      ${compar.length ? `<p class="sub m-6-0-0">Cross-check RO: ${compar.length} stații comune cu AFDJ,
        abatere maximă <b>${maxAbat} cm</b>${maxAbat <= 15 ? " — diferența e în marja orei de citire; e aceeași miră citită de două sisteme, nu o confirmare independentă" : " — de investigat diferența (momente de citire diferite?)"}</p>` : ""}`;
    pill("DanubeSTREAM", sourceState("DanubeSTREAM", d));
  } catch (e) {
    $("cp-danubeportal").innerHTML = `<div class="err-box">danubeportal.com nu a răspuns.</div>`;
    pill("DanubeSTREAM", "err");
  }

  // 2. SEN Transelectrica
  try {
    const s = await jget("/api/sen");
    const nuclNote = s.nuclear_mw != null && s.nuclear_mw < CNE_ONE_UNIT_MAX_MW
      ? ` — <b>sub producția a două unități la putere nominală</b> (~${fmtN.format(CNE_NAMEPLATE_MW)} MW); ce unitate e oprită și din ce cauză nu rezultă din acest agregat` : "";
    $("cp-sen").innerHTML = [
      li("hidro (toată țara)", `<b>${fmtV(s.hidro_mw)} MW</b> din ${fmtV(s.productie_mw)} MW producție · consum ${fmtV(s.consum_mw)} MW`),
      li("nuclear · CNE", `<b>${fmtV(s.nuclear_mw)} MW</b>${nuclNote}`),
      li("linia Djerdap (PF)", `${fmtV(s.linia_djerdap_mw)} MW schimb RO↔RS pe linia Porților de Fier`),
      li("sold import/export", `${fmtV(s.sold_mw)} MW ${s.sold_mw >= 0 ? "(import)" : "(export)"}`),
      li("actualizat", `${s.actualizat || "–"} <span class="prov prov-masurat">măsurat</span>`),
    ].join("");
    pill("SEN", sourceState("SEN", s));
  } catch (e) {
    $("cp-sen").innerHTML = li("stare", "Transelectrica nu a răspuns.");
    pill("SEN", "err");
  }

  // 3. Satelit: hydroweb.next (activ cu cheia utilizatorului), DAHITI ca rezervă
  try {
    const h = await jget("/api/hydroweb");
    if (h.activ) {
      const ok = h.statii.filter((s) => s.nivel_m != null);
      const rows = ok.map((s) => {
        const p = s.percentila_lunii;
        const quality = s.eligibila_detector
          ? `<span class="prov prov-masurat">eligibil</span>`
          : `<span class="prov prov-lipsa">${(s.quality_flags || ["incomplet"])[0].replaceAll("_", " ")}</span>`;
        return `<tr><td class="name">Dunărea · km ${s.km ?? "–"}</td>
          <td class="num">${fmt1.format(s.nivel_m)}${s.incertitudine_m != null ? " ± " + fmt1.format(s.incertitudine_m) : ""} m</td>
          <td class="num">${s.variatie_fata_de_precedenta_m != null ? arrow(s.variatie_fata_de_precedenta_m * 100) : ""}</td>
          <td class="num">${p != null ? "P" + fmt1.format(p) : "·"}</td>
          <td class="num">${(s.data || "").slice(5)} · ${quality}</td></tr>`;
      }).join("");
      $("cp-dahiti").innerHTML = `${h.stale ? '<p class="sev sev-atentie">Cache HydroWeb expirat · observații excluse</p>' : ""}
        <div class="table-scroll"><table class="data">
        <thead><tr><th>Stație virtuală</th><th class="num">nivel</th><th class="num">Δ cm</th><th class="num">percentila lunii</th><th class="num">data · calitate</th></tr></thead>
        <tbody>${rows}</tbody></table>
        <p class="sub m-8-0-0"><b>${h.statii_eligibile}/${ok.length}</b> observații eligibile ·
        ${h.segmente_eligibile?.length || 0}/3 segmente · acoperire km ${h.acoperire_km?.[0] ?? "–"}–${h.acoperire_km?.[1] ?? "–"}.<br>
        nivelurile sunt față de geoid (alt reper decât mirele) — relevante sunt <b>variația și percentila proprie</b>, care pot fi
        comparate cu mirele oficiale · Δ = față de trecerea anterioară · stațiile excluse nu intră în detector.</p></div>`;
      pill("Satelit", h.stale ? "stale" : h.statii_eligibile < 6 ? "limited" : "ok");
    } else {
      const d = await jget("/api/dahiti");
      $("cp-dahiti").innerHTML = `<ul class="facts">${[
        li("hydroweb.next", `<span class="prov prov-lipsa">inactiv</span> ${h.motiv || ""}`),
        li("DAHITI", d.activ ? `${d.tinte.length} ținte · procesare alternativă, nu misiune independentă` : `<span class="prov prov-lipsa">inactiv</span> ${d.motiv || ""}`),
      ].join("")}</ul>`;
      pill("Satelit", "err");
    }
  } catch (e) {
    $("cp-dahiti").innerHTML = `<ul class="facts">${li("stare", "eroare la interogarea surselor satelitare")}</ul>`;
    pill("Satelit", "err");
  }

  // 3b. NASA OPERA — întinderea apei, shadow mode
  try {
    const o = await jget("/api/opera");
    const zoneRows = Object.values(o.zones || {}).map((z) => {
      const s1 = z.sentinel1 || {};
      const hls = z.hls || {};
      const describe = (x) => x.data
        ? `${x.data} · acoperire ${fmt1.format(x.stats?.coverage_pct || 0)}% · apă ${x.stats?.water_like_pct != null ? fmt1.format(x.stats.water_like_pct) + "% din pixeli clasificați" : "–"}`
        : "fără acoperire recentă";
      return li(z.name, `SAR: ${describe(s1)}<br>optic: ${describe(hls)}`);
    });
    $("cp-opera").innerHTML = [
      ...zoneRows,
      li("statut", `<span class="prov prov-calculat">în umbră</span> ${o.nota}`),
      li("independență", o.independenta),
    ].join("");
    const lower = o.zones?.dunarea_de_jos;
    [["sentinel1", "opera-s1-meta", "opera-s1-map"],
     ["hls", "opera-hls-meta", "opera-hls-map"]].forEach(([kind, metaId, imageId]) => {
      const obs = lower?.[kind];
      if (!obs?.data) return;
      $(metaId).textContent = `${obs.product} · ${obs.data} · ${obs.quality_flags?.length ? obs.quality_flags.join(", ") : "fără semnalizări de calitate"}`;
      $(imageId).src = `/api/opera/map?layer=${kind}&zone=dunarea_de_jos`;
    });
  } catch (e) {
    $("cp-opera").innerHTML = li("stare", "NASA OPERA/GIBS nu a răspuns acum; sursa nu intră în verdict.");
  }

  // 3c. Copernicus Land — zăpadă și umiditatea solului
  for (const kind of ["snow", "soil"]) {
    const img = $(`clms-${kind}-map`);
    img.onload = img.onerror = null;
    img.hidden = true;
    img.removeAttribute("src");
    $(`clms-${kind}-meta`).textContent = kind === "snow" ? "zăpadă · fără hartă" : "sol · fără hartă";
  }
  try {
    const c = await jget("/api/copernicus-land");
    const layers = c.straturi || {};
    $("cp-copernicus-land").innerHTML = Object.entries(layers).map(([kind, x]) =>
      li(kind === "snow" ? "zăpadă" : "sol", x.activ
        ? `<b>${x.data}</b> · ${x.title} · vechime ${zileRo(x.vechime_zile)}${x.quality_notice ? ` · ${srcLink(x.quality_notice, "buletin calitate")}` : ""}`
        : `<span class="prov prov-lipsa">indisponibil</span> ${x.motiv || ""}`)).join("") +
      (c.stale ? li("livrare", "cache expirat · hărți retrase") : "") + li("rol", c.nota);
    [["snow", "clms-snow-meta", "clms-snow-map"],
     ["soil", "clms-soil-meta", "clms-soil-map"]].forEach(([kind, metaId, imageId]) => {
      const x = layers[kind];
      if (c.stale || !x?.activ || !x.id) return;
      const img = $(imageId);
      img.onload = () => {
        img.hidden = false;
        $(metaId).textContent = `${x.title} · ${x.data} · imagine europeană`;
      };
      img.onerror = () => {
        img.hidden = true;
        $(metaId).textContent = `${x.title} · imagine indisponibilă`;
      };
      img.src = `/api/copernicus-land/map?layer=${kind}&product=${encodeURIComponent(x.id)}`;
    });
  } catch (e) {
    $("cp-copernicus-land").innerHTML = li("stare", "Catalogul public Copernicus nu a răspuns acum.");
  }

  // 3d. Catalogul misiunilor NASA — metadata-only până la ingestie
  try {
    const c = await jget("/api/satellite-catalog");
    $("cp-satellite-catalog").innerHTML = Object.values(c.sources || {}).map((s) =>
      li(s.title || "sursă", s.activ
        ? `<b>${s.data}</b> · ${s.signal} · <span class="prov prov-document">doar în catalog</span>`
        : `<span class="prov prov-lipsa">fără granule recente</span> ${s.motiv || ""}`)).join("") +
      li("descărcare", c.download_configurat
        ? "Earthdata token detectat; ingestia valorilor rămâne separată și testată per produs"
        : "opțional: cont Earthdata gratuit; catalogul și prospețimea sunt deja active fără cont") +
      li("integritate", c.nota);
  } catch (e) {
    $("cp-satellite-catalog").innerHTML = li("stare", "NASA CMR nu a răspuns acum.");
  }

  // 3e. dependențe între surse — nu dublăm aceeași probă
  try {
    const r = await jget("/api/evidence-sources");
    $("cp-source-lineage").innerHTML = [
      li("registru", `<b>${r.summary.sources} surse</b> · active, context, opționale și baseline documentat`),
      ...r.dependencies.map((d) => li(d.members.join(" + "),
        `${d.relationship} · <b>se numără ca ${d.count_as} familie</b>`)),
      li("regulă", r.rule),
    ].join("");
  } catch (e) {
    $("cp-source-lineage").innerHTML = li("stare", "registrul de proveniență nu a putut fi afișat");
  }

  // 4b. gravimetrie GRACE
  try {
    const g = await jget("/api/gravimetrie");
    if (!g.activ) {
      $("cp-grav").innerHTML = li("stare", `<span class="prov prov-lipsa">inactiv</span> ${g.motiv || ""}`);
    } else {
      const serie = g.serie;
      const vTot = (s) => s.total ?? s.anomalie_km3;
      const min5 = [...serie].sort((a, b) => vTot(a) - vTot(b)).slice(0, 3);
      const seg = g.segmente
        ? Object.values(g.segmente).map((s) =>
            `${s.nume}: <b>${fmt1.format(s.anomalie_km3)} km³</b> (mai sec doar în ${s.mai_seci}/${s.ani} ani)`)
        : [];
      $("cp-grav").innerHTML = [
        ...(g.stale ? [li("livrare", '<span class="sev sev-atentie">cache expirat · context istoric</span>')] : []),
        li("ultima lună disponibilă", `<b>${g.ultima.luna}</b>: anomalie totală <b>${fmt1.format(g.ultima.anomalie_km3)} km³</b> · mai secetos în aceeași lună doar în <b>${g.ani_mai_seci_aceeasi_luna}/${g.ani_comparati}</b> ani`),
        ...(seg.length ? [li("pe segmente de bazin", seg.join("<br>"))] : []),
        li("minimele seriei", min5.map((s) => `${s.luna}: ${fmt1.format(vTot(s))}`).join(" · ")),
        li("notă", g.nota),
      ].join("");
    }
  } catch (e) {
    $("cp-grav").innerHTML = li("stare", "eroare la interogarea gravimetriei");
  }

  // 4. GRDC
  try {
    const g = await jget("/api/grdc");
    if (!g.activ) {
      $("cp-grdc").innerHTML = [
        li("stare", `<span class="prov prov-lipsa">inactiv</span> ${g.motiv}`),
        li("ce aduce", `seria zilnică măsurată de la Ceatal Izmail (GRDC 6742900) oferă o referință in-situ independentă de istoricul modelat; intervalul exact este afișat numai după import`),
      ].join("");
    } else {
      $("cp-grdc").innerHTML = [
        li("serie", `<b>${g.statie}</b> · ${g.din} → ${g.pana} (${fmtN.format(g.zile)} zile măsurate)`),
        li("ultima valoare vs istoric", g.percentila_vs_masurat != null
          ? `ultima valoare disponibilă (model, ${fmtN.format(g.azi_model_m3s)} m³/s) este la <b>P${fmt1.format(g.percentila_vs_masurat)}</b> din ${fmtN.format(g.mostre_referinta)} mostre măsurate ale acestei ferestre calendaristice`
          : "–"),
        g.record_minim_zi ? li("minim GRDC pentru această zi", `${fmtN.format(g.record_minim_zi.m3s)} m³/s · ${g.record_minim_zi.data} · din ${g.record_minim_zi.ani_cu_aceasta_zi} ani cu observație în această zi`) : "",
        li("notă", g.nota || ""),
      ].join("");
    }
  } catch (e) {
    $("cp-grdc").innerHTML = li("stare", "eroare la citirea GRDC");
  }
}

/* --------------------------------------------- măsurat vs model, zi de zi -- */
let chartMvM;
async function renderMvMChart() {
  try {
    const [of, mo] = await Promise.all([
      jget("/api/inhga/serie?days=92"),
      jget("/api/glofas/recent?point=bazias&days=92"),
    ]);
    if (!of.serie?.length) return;
    const today = aziRo();
    const days = mo.time.filter((t) => t <= today);
    const oMap = Object.fromEntries(of.serie.map((r) => [r.date, r.debit_m3s]));
    // Ambele serii se caută DUPĂ DATĂ. Indexarea pozițională într-o listă deja
    // filtrată ar decala modelul față de măsurătoare la orice timestamp
    // dezordonat — exact divergența pe care graficul o caută.
    const mMap = Object.fromEntries(mo.time.map((t, i) => [t, mo.discharge[i]]));
    const opt = baseOpt();
    opt.grid.right = 40;
    opt.xAxis.data = days.map((t) => t.slice(5));
    opt.yAxis.name = "m³/s"; opt.yAxis.nameTextStyle = { color: MUTED, fontFamily: MONO };
    opt.series = [
      { name: "INHGA (măsurat)", type: "line", data: days.map((t) => oMap[t] ?? null),
        symbol: "none", connectNulls: true, lineStyle: { width: 2.2, color: BLUE }, itemStyle: { color: BLUE } },
      { name: "GloFAS (model)", type: "line", data: days.map((t) => mMap[t] ?? null),
        symbol: "none", lineStyle: { width: 1.6, type: "dashed", color: MUTED }, itemStyle: { color: MUTED } },
    ];
    opt.legend.data = ["INHGA (măsurat)", "GloFAS (model)"];
    chartMvM ||= mkChart($("chart-mvm"));
    chartMvM.setOption(opt, { notMerge: true });
  } catch (e) { /* cardul detectorului acoperă */ }
}

async function renderIstoric() {
  try {
    const h = await jget("/api/istoric");
    const nume = { inhga: "INHGA", afdj: "AFDJ", rhmz: "RHMZ", danubestream: "DanubeSTREAM", sen: "SEN" };
    const txt = Object.entries(h)
      .map(([k, v]) => `${nume[k] || k}: ${zileRo(v.zile)} (din ${v.din})`)
      .join(" · ");
    if (txt) $("istoric-local").innerHTML = `<br>Arhiva locală, construită automat de aplicație: ${txt}.`;
  } catch (e) { /* opțional */ }
}

/* --------------------------------------------------------------- sinteza -- */
async function renderSinteza(inhga) {
  let an = null, bi = null;
  try { [an, bi] = await Promise.all([jget("/api/anomalii"), jget("/api/bilant-apa")]); }
  catch (e) { /* compunem din ce avem */ }

  const parts = [];
  const chips = [];
  let checksHtml = "";

  if (an?.climatologie?.length) {
    const clim = an.climatologie;
    const pcts = clim.map((c) => c.azi?.pct).filter((p) => p != null).sort((a, b) => a - b);
    const medP = pcts[Math.floor(pcts.length / 2)];
    const sub10 = clim.filter((c) => c.azi?.pct != null && c.azi.pct < 10);
    const peste90 = clim.filter((c) => c.azi?.pct != null && c.azi.pct > 90);
    const baz = clim.find((c) => c.id === "bazias");
    const severityFor = (rows) => rows.some((c) => c.severitate === "extrem") ? "extrem"
      : rows.some((c) => c.severitate === "sever") ? "sever" : "atentie";
    const debitTxt = inhga?.debit_bazias_m3s
      ? ` Debit oficial la Baziaș: <b>${fmtN.format(inhga.debit_bazias_m3s)} m³/s</b>${
          inhga.media_multianuala_m3s
            ? ` (${Math.round(100 * inhga.debit_bazias_m3s / inhga.media_multianuala_m3s)}% din media multianuală a lunii)` : ""}.`
      : "";

    // regimul se alege din date — aceeași sinteză trebuie să fie corectă și
    // la secetă, și la normal, și la ape mari; iar FĂRĂ percentile nu se
    // declară niciun regim (altfel am declara „record” pe date lipsă)
    if (!pcts.length) {
      chips.push(`<span class="sev sev-info">percentile indisponibile</span>`);
      parts.push(`Percentilele climatologice nu sunt disponibile momentan —
        starea pe secțiuni, mai jos, pe măsură ce se încarcă.`);
    } else if (sub10.length >= Math.ceil(pcts.length * 0.6)) {
      const lowSev = severityFor(sub10);
      const nExtremLow = sub10.filter((c) => c.azi.pct < 2).length;
      chips.push(`<span class="sev sev-${lowSev}">ape scăzute în model: ${SEV_LABEL[lowSev]}</span>`);
      parts.push(`GloFAS indică debite modelate <b>${nExtremLow >= pcts.length / 2
          ? "foarte aproape de extrema inferioară a climatologiei modelului" : "mult sub normalul sezonului"}</b>:
        <b>${sub10.length} din ${pcts.length} secțiuni</b> evaluate (Germania → deltă) sunt sub percentila 10${
        baz && baz.streak_sub_p10 >= 3 ? `, la Baziaș a <b>${baz.streak_sub_p10}-a zi consecutivă</b>` : ""}.${debitTxt}`);
    } else if (peste90.length >= Math.ceil(pcts.length * 0.6)) {
      const highSev = severityFor(peste90);
      chips.push(`<span class="sev sev-${highSev}">ape ridicate în model: ${SEV_LABEL[highSev]}</span>`);
      parts.push(`GloFAS indică debite modelate <b>mult peste normalul sezonului</b>:
        <b>${peste90.length} din ${pcts.length} secțiuni</b> evaluate sunt peste percentila 90.${debitTxt}
        Pentru avertizări oficiale de inundații: INHGA / Apele Române.`);
    } else if (medP < 25) {
      chips.push(`<span class="sev sev-atentie">model: sub normalul sezonului</span>`);
      parts.push(`GloFAS plasează debitele <b>sub normalul sezonului</b> (mediana percentilelor: P${fmt1.format(medP)};
        ${sub10.length} din ${pcts.length} secțiuni sub percentila 10).${debitTxt}`);
    } else if (medP <= 75) {
      chips.push(`<span class="sev sev-normal">model: marjă sezonieră normală</span>`);
      parts.push(`GloFAS plasează debitele <b>în marja normală</b> a acestor zile din an
        (mediana percentilelor pe cele ${pcts.length} secțiuni evaluate: P${fmt1.format(medP)}).${debitTxt}`);
    } else {
      chips.push(`<span class="sev sev-atentie">model: peste normalul sezonului</span>`);
      parts.push(`GloFAS plasează debitele <b>peste normalul sezonului</b> (mediana percentilelor:
        P${fmt1.format(medP)}; ${peste90.length} secțiuni peste percentila 90).${debitTxt}`);
    }
  }

  if (bi?.bazias) {
    const lipsa = bi.bazias.deficit_fata_de_normala_km3;
    const pct = Math.round(100 * lipsa / bi.bazias.normal_km3);
    const dP = bi.bazin_superior ? bi.bazin_superior.ploaie_normal_km3 - bi.bazin_superior.ploaie_km3 : null;
    const volTxt = `de la 1 ianuarie, prin Baziaș ar fi trecut după model <b>${fmt1.format(bi.bazias.volum_km3)} km³</b>
      față de ${fmt1.format(bi.bazias.normal_km3)} — mediana aceluiași interval în același model`;
    let bilTxt;
    if (pct >= 5) {
      bilTxt = `${volTxt} — <b>deficit ${fmt1.format(lipsa)} km³ (${pct}%)</b>${dP > 0
          ? `. Screeningul pe punctele-proxy ERA5 estimează și un deficit de precipitații de <b>${fmt1.format(dP)} km³</b> în bazinul superior` : ""}.
        Cele două semnale sunt compatibile, dar această aproximație nu atribuie singură cauza.`;
    } else if (pct <= -5) {
      bilTxt = `Volumele: ${volTxt} — <b>un plus de ${fmt1.format(-lipsa)} km³ (${-pct}%)</b>${dP < 0
          ? `; proxy-ul de precipitații este și el peste mediană (+${fmt1.format(-dP)} km³)` : ""}.`;
    } else {
      bilTxt = `Volumele: ${volTxt} — abatere de doar ${pct}%, în marja normală.`;
    }
    let graceTxt = "";
    if (!bi.stale && bi.grace && !bi.grace.stale && bi.grace.ani_comparati > 3) {
      const g = bi.grace;
      graceTxt = g.ani_mai_seci <= 2
        ? ` În ${g.luna}, gravimetria indica pentru caseta orientativă a bazinului o rezervă totală <b>aproape de minimul seriei din 2002 încoace</b> (mai secetoși doar ${g.ani_mai_seci}/${g.ani_comparati} ani).`
        : g.ani_mai_seci <= g.ani_comparati / 2
          ? ` În ${g.luna}, gravimetria arăta ${g.ani_mai_seci}/${g.ani_comparati} ani mai secetoși pentru aceeași lună.`
          : ` În ${g.luna}, gravimetria indica o valoare peste mediana istorică a aceleiași luni.`;
    }
    parts.push(bilTxt + graceTxt);
  }

  if (an) {
    const checks = [];
    const add = (nume, ok) => { if (ok != null) checks.push({ nume, ok }); };
    // JS evaluează `null <= 10` ca TRUE: fără num(), un câmp absent trecea drept
    // verificare PROMOVATĂ și intra în „toate verificările sunt în limite”.
    const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
    const underLimit = (v, limit) => (num(v) === null ? null : num(v) <= limit);
    add("bilanț Porțile de Fier", underLimit(Math.abs(num(an.bilant?.z) ?? NaN), 1.5));
    add("INHGA↔model", an.masurat_vs_model && !an.masurat_vs_model.insuficient
      ? underLimit(Math.abs(num(an.masurat_vs_model.z) ?? NaN), 1.5) : null);
    add("mire încrucișate", underLimit(an.mire_crosscheck?.mediana_abatere_cm, 10));
    add("ploi↔debit", an.precipitatii?.zone?.length && num(an.precipitatii.debit_pct) !== null
      ? !(num(an.precipitatii.debit_pct) <= 10 && Math.min(...an.precipitatii.zone.map((z) => z.pct ?? 100)) > 20) : null);
    // satelitul rămâne shadow: un nivel mic nu este o verificare de integritate „trecută”
    const verificationFamilies = new Set();
    const addIndependent = (name, check) => {
      if (!check || check.integrity_eligible === false) return;
      const family = check.verification_family || name;
      if (verificationFamilies.has(family)) return;
      verificationFamilies.add(family);
      add(name, check.coerent);
    };
    addIndependent("Germania măsurat↔model", an.germania);
    addIndependent("Ungaria măsurat↔model", an.ungaria);
    addIndependent("Serbia măsurat↔model", an.serbia);
    add("retenție Austria", an.austria ? !an.austria.suspiciune_retentie : null);
    const rele = checks.filter((c) => !c.ok);
    if (rele.length === 0 && checks.length) {
      chips.push(`<span class="sev sev-normal">verificări încrucișate: ${checks.length}/${checks.length} în limite</span>`);
      parts.push(`Integritatea datelor: toate cele <b>${checks.length} verificări disponibile</b>
        sunt în limitele lor de toleranță; nu apare o incompatibilitate evidentă între sursele
        comparate. Acest rezultat <b>nu exclude</b> manevre locale, captări, transferuri ori erori
        comune surselor — arată doar ce poate testa setul public actual.`);
    } else if (checks.length) {
      chips.push(`<span class="sev sev-atentie">de investigat: ${rele.map((c) => c.nume).join(", ")}</span>`);
      parts.push(`Atenție: <b>${rele.length} ${rele.length === 1 ? "verificare" : "verificări"} în afara limitelor</b> —
        ${rele.map((c) => c.nume).join(", ")} — detaliile în secțiunea „Detectorul”.`);
    }
    checksHtml = "";
  }

  if (!parts.length) {
    parts.push(`Sursele se încarcă sau nu răspund momentan — detaliile pe secțiuni, mai jos.`);
  }

  // Vârsta VERDICTELOR, nu ora ceasului din browser: raportul de anomalii are
  // TTL de 6 ore, deci o oră de randare ar pretinde o prospețime pe care
  // sinteza nu o are. Dacă vârsta lipsește, nu inventăm una.
  const varsta = Number.isFinite(an?.cache_age_s) ? an.cache_age_s : null;
  const prospetime = varsta == null
    ? "vârsta verdictelor nu e cunoscută"
    : varsta < 90
      ? "verdicte recalculate acum"
      : `verdicte recalculate acum ${varsta < 5400
          ? Math.round(varsta / 60) + " min"
          : Math.round(varsta / 3600) + " h"}`;
  const stale = an?.stale ? " · servit din cache, sursa nu a răspuns" : "";
  // `stale` de pe raport spune doar dacă RAPORTUL e recalculat recent. Dacă
  // intrările lui au venit din cache expirat, verdictele se sprijină pe date
  // vechi chiar cu raportul proaspăt — și asta trebuie spus, nu dedus.
  const inCache = an?.surse_din_cache?.length
    ? ` · intrări din cache: ${an.surse_din_cache.join(", ")}` : "";
  $("sinteza-card").innerHTML = `
    <div class="chips">${chips.join("")}</div>
    ${parts.map((p) => `<p>${p}</p>`).join("")}
    <div class="cine">concluzie compusă automat din reguli explicite și valorile de mai jos ·
      ${prospetime}${stale}${inCache} · pagina se reîmprospătează la 5 minute, verdictele cel mult la 6 ore ·
      fără interpretare AI</div>`;
}

/* ---------------------------------------------------- Copernicus EDO -- */
async function renderEdo() {
  try {
    const d = await jget("/api/edo");
    const attach = (kind, metaId, imageId) => {
      const layer = d.straturi?.[kind];
      if (!layer?.data) return;
      $(metaId).textContent = `${layer.title} · date ${layer.data} · vechime ${zileRo(layer.vechime_zile)} · cadență ${layer.cadenta_zile || 10} zile · decupaj 8–30°E / 42–50°N`;
      const img = $(imageId);
      if (img.dataset.date !== layer.data) {
        img.dataset.date = layer.data;
        img.src = `/api/edo/map?layer=${kind}`;
      }
      img.onerror = () => {
        $(metaId).textContent = `${layer.title} · harta nu a răspuns acum`;
      };
    };
    attach("cdi", "edo-cdi-meta", "edo-cdi-map");
    attach("soil", "edo-soil-meta", "edo-soil-map");
    $("edo-note").innerHTML = `Sursă: ${srcLink(d.url, "Copernicus Emergency Management Service — EDO WMS")}.
      Hărțile sunt context spațial datat și nu intră în verdictele automate.`;
    pill("EDO", d.stale ? "stale" : d.source_fresh === false ? "limited" : "ok");
  } catch (e) {
    $("edo-note").textContent = "Copernicus EDO nu a răspuns acum; celelalte verificări rămân independente.";
    pill("EDO", "err");
  }
}

/* -------------------------------------- test de proporționalitate România -- */
const RO_CLAIM_STYLE = {
  confirmed: ["normal", "confirmat"],
  model_signal: ["atentie", "semnal de model"],
  model_record: ["atentie", "minim în seria modelului"],
  rare_not_unprecedented: ["atentie", "rar, nu fără precedent"],
  not_exceptional: ["info", "nu este excepțional"],
  not_supported: ["info", "nu este susținut"],
  supported_component: ["atentie", "componentă susținută"],
  mixed: ["info", "semnal mixt"],
  not_current: ["normal", "nu apare acum"],
  not_demonstrated: ["info", "nedemonstrat"],
  insufficient: ["info", "date insuficiente"],
};

function roClaimChip(status) {
  const [style, label] = lookup(RO_CLAIM_STYLE, status) || ["info", status || "necunoscut"];
  return `<span class="sev sev-${style}">${label}</span>`;
}

const RO_OPERATION_STYLE = {
  water_shutdown: ["sever", "da · apă"],
  current_water_shutdown: ["sever", "da · apă, curent"],
  operating: ["normal", "nu · funcționare normală"],
  other_cause: ["atentie", "oprire · altă cauză oficială"],
  current_official: ["normal", "stare curentă oficială"],
  unknown: ["info", "stare neverificată"],
};

function roOperationChip(status) {
  const [style, label] = lookup(RO_OPERATION_STYLE, status) || ["info", status || "necunoscut"];
  return `<span class="sev sev-${style}">${label}</span>`;
}

async function renderRomania() {
  const li = (k, v) => `<li><span class="k">${k}</span><span class="v">${v}</span></li>`;
  let d;
  try {
    d = await jget("/api/romania");
  } catch (e) {
    $("ro-headline").innerHTML = `<div class="err-box">Analiza România nu a putut fi recompusă acum; nicio concluzie veche nu este păstrată ca stare curentă.</div>`;
    ["ro-claims", "ro-cernavoda-facts", "ro-cne-facts", "ro-history-table",
      "ro-operational-history", "ro-historical-thresholds", "ro-parameter-coverage",
      "ro-sen-facts", "ro-energy-test", "ro-tributaries", "ro-water-resources",
      "ro-rain", "ro-missing"].forEach((id) => {
        $(id).innerHTML = `<div class="err-box">date indisponibile</div>`;
      });
    pill("România", "err");
    return;
  }

  const sourceDates = d.data_as_of || {};
  const modelFreshness = sourceDates.glofas
    ? `GloFAS ${sourceDates.glofas}${sourceDates.glofas_lag_days > 0 ? ` · decalaj ${sourceDates.glofas_lag_days} zi${sourceDates.glofas_lag_days === 1 ? "" : "le"}` : ""}`
    : "GloFAS fără dată verificabilă";
  $("ro-headline").innerHTML = `
    <p class="proportionality-title">${d.headline}</p>
    <div class="cine">reguli deterministe · generat ${d.generated} · ${modelFreshness} · INHGA ${sourceDates.inhga || "fără dată"} · ${d.stale ? "cache vechi" : "datele păstrează data sursei"} · fără analiză AI</div>`;

  $("ro-claims").innerHTML = (d.claims || []).map((claim) => `
    <article class="card ro-claim">
      <div class="chips">${roClaimChip(claim.status)}</div>
      <h3>${claim.label}</h3>
      <p>${claim.conclusion}</p>
      <p class="claim-limit"><b>Limită:</b> ${claim.limit}</p>
    </article>`).join("");

  const model = d.cernavoda?.model || {};
  const gauge = d.cernavoda?.gauge;
  const history = d.cernavoda?.history || {};
  const gaugeForecast = [24, 48, 72, 96, 120]
    .map((hours) => ({ hours, value: gauge?.tendinte_cm?.[`${hours}h`] }))
    .filter((item) => item.value != null);
  const forecast120 = gaugeForecast.find((item) => item.hours === 120);
  const forecastDelta = gauge?.cota_cm != null && forecast120
    ? forecast120.value - gauge.cota_cm
    : null;
  $("ro-cernavoda-facts").innerHTML = [
    li("debit în celula GloFAS", model.azi_m3s != null
      ? `<b>${fmtN.format(model.azi_m3s)} m³/s</b> · P${fmtV(model.percentila, fmt1)} · ${fmtV(model.zile_sub_p10)} zile sub P10 · ${model.data || sourceDates.glofas || "dată lipsă"} <span class="prov prov-model">model</span>`
      : `<span class="prov prov-lipsa">indisponibil</span>`),
    li("cotă miră AFDJ", gauge?.cota_cm != null
      ? `<b>${fmtN.format(gauge.cota_cm)} cm</b> · variație ${fmtV(gauge.variatie_cm)} cm · ${gauge.actualizat || "dată lipsă"} <span class="prov prov-masurat">măsurat</span>`
      : `<span class="prov prov-lipsa">indisponibilă</span>`),
    li("temperatura apei la miră", gauge?.temp_apa_c != null
      ? `<b>${fmt1.format(gauge.temp_apa_c)}°C</b> · ${gauge.actualizat || "dată lipsă"} <span class="prov prov-masurat">măsurat AFDJ</span><br><span class="table-detail">context local; nu este temperatura certificată în bazinul de aspirație CNE</span>`
      : `<span class="prov prov-lipsa">indisponibilă</span>`),
    li("prognoză cotă AFDJ", gaugeForecast.length
      ? `${gaugeForecast.map((item) => `<b>${item.hours} h</b> ${fmtN.format(item.value)} cm`).join(" · ")}${forecastDelta != null ? ` · Δ120 h ${forecastDelta > 0 ? "+" : ""}${fmtN.format(forecastDelta)} cm` : ""}<br><span class="table-detail">prognoză de nivel la miră; nu este observație și nu reproduce pragul CNE</span>`
      : `<span class="prov prov-lipsa">indisponibilă</span>`),
    li("atenție la cotă", d.cernavoda?.gauge_warning || "zero-ul mirei nu este documentat aici"),
    li("bazin de aspirație CNE", d.cernavoda?.intake_basin?.available
      ? `<b>disponibil</b>`
      : `<span class="prov prov-lipsa">nepublicat în flux</span> · ${d.cernavoda?.intake_basin?.reason || "date lipsă"}`),
  ].join("");

  const en = d.energy || {};
  const snnStale = d.stale || en.snn_stale_cache;
  const reportLink = en.snn_report_url
    ? srcLink(en.snn_report_url, en.snn_report_title || "raport SNN")
    : "raport comparabil indisponibil";
  $("ro-cne-facts").innerHTML = [
    li("ultimul raport relevant", `${reportLink}${en.snn_report_date ? ` · ${en.snn_report_date}` : ""}`),
    li("Unitatea 1", en.u1 ? `<b>${en.u1}</b>` : `<span class="prov prov-lipsa">stare neverificată</span>`),
    li("Unitatea 2", en.u2 ? `<b>${en.u2}</b>` : `<span class="prov prov-lipsa">stare neverificată</span>`),
    li("integritate PDF", en.snn_pdf_sha256 && en.snn_needs_review === false && !snnStale
      ? `<span class="sev sev-normal">SHA-256 verificat</span> · <span class="mono-hash">${en.snn_pdf_sha256.slice(0, 12)}…</span>`
      : `<span class="sev sev-info">neverificată</span>`),
    li("prospețime", en.snn_needs_review
      ? `<span class="sev sev-atentie">raport nou de revizuit</span>`
      : snnStale ? '<span class="sev sev-atentie">cache expirat</span>'
      : en.snn_schedule_only ? '<span class="sev sev-info">program anunțat · realizare neconfirmată</span>'
      : en.snn_status_fresh
        ? `<span class="sev sev-normal">raport proaspăt și revizuit</span>`
        : `<span class="sev sev-info">starea poate fi veche</span>`),
  ].join("");

  const rank = history.rank_low_to_high;
  $("ro-history-summary").innerHTML = rank != null
    ? `La ${history.as_of}, valoarea curentă este <b>${rank === 1 ? "cea mai mică" : `a ${rank}-a cea mai mică`}</b> din ${history.years_compared} valori disponibile pentru aceeași zi. ${history.lower_years?.length
      ? `Mai jos: ${history.lower_years.map((row) => `${row.year} (${fmtN.format(row.value_m3s)} m³/s)`).join(", ")}.`
      : "Niciun an disponibil nu este mai jos pe aceeași dată."} Rang în model, nu record hidrometric.`
    : "Seria nu permite calcularea rangului pentru data curentă.";
  $("ro-history-table").innerHTML = `
    <table class="data ro-history">
      <thead><tr><th>An</th><th class="num">Aceeași zi</th><th class="num">Minim 1 iun.–această dată</th><th class="num">Minim august</th></tr></thead>
      <tbody>${(history.rows || []).map((row) => `<tr${row.year === Number((history.as_of || "").slice(0, 4)) ? ` class="current-year"` : ""}>
        <td class="name">${row.year}</td>
        <td class="num">${row.same_day_m3s != null ? `${fmtN.format(row.same_day_m3s)} m³/s` : "–"}</td>
        <td class="num">${row.summer_to_date_min ? `${fmtN.format(row.summer_to_date_min.value_m3s)} · ${row.summer_to_date_min.date.slice(5)}` : "–"}</td>
        <td class="num">${row.august_min ? `${fmtN.format(row.august_min.value_m3s)} · ${row.august_min.date.slice(5)}${row.august_partial ? " *" : ""}` : "–"}</td>
      </tr>`).join("")}</tbody>
    </table>
    <p class="sub">* anul curent: luna este incompletă. ${history.method || ""}</p>`;

  const operationRows = d.cernavoda?.operational_history || [];
  $("ro-operational-history").innerHTML = operationRows.length ? `
    <table class="data ro-operational-table stack-mobile">
      <thead><tr><th>An / data probei</th><th>Context documentat</th><th>Acțiunea CNE</th><th>Ce putem conchide</th><th>Sursă și acoperire</th></tr></thead>
      <tbody>${operationRows.map((row) => {
        const source = row.source?.url
          ? srcLink(row.source.url, row.source.label || "sursa oficială")
          : `<span class="prov prov-lipsa">sursă curentă indisponibilă</span>`;
        const flow = row.model_context || {};
        let flowSummary = `<span class="prov prov-lipsa">debit GloFAS indisponibil în fereastră</span>`;
        if (flow.available) {
          if (flow.start === flow.end) {
            flowSummary = `<b>${fmtV(flow.start_value_m3s)} m³/s</b>${flow.percentile != null ? ` · P${fmtV(flow.percentile, fmt1)}` : ""}${flow.days_below_p10 != null ? ` · ${zileRo(flow.days_below_p10)} sub P10` : ""}`;
          } else {
            const startValue = flow.start_value_m3s != null ? `${fmtV(flow.start_value_m3s)} m³/s la început` : "început indisponibil";
            const minimum = flow.minimum
              ? `<b>min. ${fmtN.format(flow.minimum.value_m3s)} m³/s</b> la ${flow.minimum.date.slice(5)}`
              : "minim indisponibil";
            const endValue = flow.end_value_m3s != null ? `${fmtN.format(flow.end_value_m3s)} m³/s la final` : "final indisponibil";
            flowSummary = `${startValue} · ${minimum} · ${endValue}`;
          }
        }
        const gauge = row.gauge_context || {};
        const gaugeSource = gauge.source?.url
          ? srcLink(gauge.source.url, gauge.source.label || "sursa cotei")
          : "sursă măsurată indisponibilă";
        const gaugeFacts = (gauge.facts || []).map((fact) => {
          const factDates = fact.dates?.length ? fact.dates.join(", ") : fact.date;
          const date = factDates ? ` · ${factDates}` : "";
          return `${fact.label}: <b>${fmtN.format(fact.value)} ${fact.unit || ""}</b>${date}`;
        }).join(" · ");
        const gaugeSummary = gauge.available && gaugeFacts
          ? gaugeFacts
          : `<span class="prov prov-lipsa">cotă măsurată indisponibilă pentru această fereastră</span>`;
        const gaugeForecast = (gauge.forecast || []).map((item) =>
          `${item.hours} h: <b>${fmtN.format(item.value_cm)} cm</b>`).join(" · ");
        return `<tr${row.current ? ` class="current-year"` : ""}>
          <td class="name" data-label="An / data probei">${row.year}${row.current ? " · acum" : ""}<br><span class="table-detail">${row.reference_date || "dată neprecizată"}</span></td>
          <td data-label="Context documentat">${row.hydrology}
            <div class="episode-gauge"><span class="prov prov-masurat">miră măsurată · ${gauge.period || "perioadă neprecizată"}</span><br>
              ${gaugeSummary}${gaugeForecast ? `<br><span class="prov prov-calculat">prognoză AFDJ</span> ${gaugeForecast}` : ""}<br><span class="table-detail">${gaugeSource}<br>${gauge.source_scope || "acoperire neprecizată"}<br>${gauge.limit || "cotă locală; nu este nivelul bazinului CNE"}</span>
            </div>
            <div class="episode-flow"><span class="prov prov-model">GloFAS · ${flow.label || "fereastră neprecizată"}</span><br>
              ${flowSummary}<br><span class="table-detail">${flow.basis || ""}${flow.complete === false ? ` · acoperire ${flow.days_available || 0}/${flow.days_expected || "?"} zile` : ""}<br>${flow.limit || "debit modelat, nu măsurare la priza CNE"}</span>
            </div>
          </td>
          <td data-label="Acțiunea CNE">${roOperationChip(row.classification)}<br><span class="table-detail">${row.plant_action}</span></td>
          <td data-label="Ce putem conchide">${row.interpretation}</td>
          <td data-label="Sursă și acoperire">${source}<br><span class="table-detail">${row.source_scope || "acoperire neprecizată"}</span></td>
        </tr>`;
      }).join("")}</tbody>
    </table>` : `<div class="err-box">istoricul operațional nu este disponibil</div>`;

  const transparency = d.cernavoda?.parameter_transparency || {};
  const old = transparency.historical_2011 || {};
  const oldSource = old.source?.url
    ? srcLink(old.source.url, old.source.label || "SNN")
    : "sursă indisponibilă";
  $("ro-historical-thresholds").innerHTML = old.published ? `
    <ul class="facts">
      ${li("nivel la comunicat", `<b>${fmtV(old.intake_basin_level_mdmb, fmt2)} mdMB</b><br><span class="table-detail">mdMB — metri deasupra nivelului Mării Baltice, sistemul de referință al cotelor lucrărilor hidrotehnice; nu este cotă la miră și nu se compară cu centimetrii AFDJ</span>`)}
      ${li("interval uzual publicat", `<b>${fmtV(old.usual_level_mdmb?.min, fmt1)}–${fmtV(old.usual_level_mdmb?.max, fmt1)} mdMB</b>`)}
      ${(old.shutdown_levels_mdmb || []).map((threshold) => li(threshold.scope,
        `<b>${fmtV(threshold.value, fmt2)} mdMB</b>`)).join("")}
      ${li("pompe speciale de răcire", `aproximativ <b>${fmtV(old.special_cooling_pumps_around_mdmb, fmt1)} mdMB</b>`)}
      ${li("sursă", `${oldSource} · ${old.published}`)}
    </ul>
    <p class="threshold-warning"><b>Nu este prag curent:</b> ${old.validity}</p>`
    : `<div class="err-box">reperul istoric nu este disponibil</div>`;

  const signalValue = (signal) => signal.value != null
    ? `<b>${fmtN.format(signal.value)} ${signal.unit || ""}</b>`
    : `<span class="prov prov-lipsa">indisponibil</span>`;
  const parameters = transparency.decision_parameters || [];
  $("ro-parameter-coverage").innerHTML = `
    <p class="parameter-verdict"><b>${transparency.verdict || "Acoperirea nu poate fi evaluată."}</b></p>
    <h4>Ce reflectă valorile monitorului</h4>
    <ul class="facts compact-facts">${(transparency.public_signals || []).map((signal) =>
      li(signal.label, `${signalValue(signal)} · ${signal.context}<br><span class="table-detail">${signal.what_it_proves}</span>`)
    ).join("")}</ul>
    <h4>Ce lipsește din decizia tehnică</h4>
    <ul class="parameter-list">${parameters.map((parameter) => `<li>
      <span class="sev sev-${parameter.status === "available" ? "normal" : "info"}">${parameter.status === "available" ? "public" : "nepublicat"}</span>
      <b>${parameter.name}</b><br><span>${parameter.basis}</span><br><small>${parameter.kind}</small>
    </li>`).join("")}</ul>`;

  const energyHistory = en.history || {};
  const market = en.market || {};
  const consumptionDay = market.consumption || {};
  const reserveDay = market.reserve_procurement || {};
  const reserveServices = reserveDay.services || [];
  const weakestReserve = reserveServices.find((service) =>
    service.service === reserveDay.minimum_satisfaction_service) || {};
  const fullySatisfiedServices = reserveServices.filter((service) =>
    service.intervals_below_reported_demand === 0).length;
  const balancing = market.balancing || {};
  const balancingLatest = balancing.latest || {};
  const pzu = market.day_ahead || {};
  const previousMonth = pzu.previous_month || {};
  $("ro-sen-facts").innerHTML = [
    li("nuclear", `<b>${fmtV(en.nuclear_mw)} MW</b> · ${en.nuclear_unit_equivalent || "stare neclară"}`),
    li("hidro", `<b>${fmtV(en.hydro_mw)} MW</b> · toate centralele hidro din SEN`),
    li("sold", en.imports_mw != null
      ? `<b>${fmtN.format(en.imports_mw)} MW</b> ${en.imports_mw >= 0 ? "import" : "export"}${en.imports_share_consumption_pct != null ? ` · ${fmt1.format(en.imports_share_consumption_pct)}% din consum` : ""}`
      : "–"),
    li("actualizat", `${en.sen_updated || "–"} <span class="prov prov-masurat">măsurat</span>`),
    consumptionDay.available ? li("consum DAMAS", `<b>${fmtV(consumptionDay.realized_mw?.median, fmt1)} MW</b> mediană · vârf ${fmtV(consumptionDay.realized_mw?.max, fmt1)} MW · ${fmtV(consumptionDay.realized_intervals)}/${fmtV(consumptionDay.forecast_intervals)} intervale realizate · ${consumptionDay.delivery_date || "dată lipsă"}<br><span class="table-detail">${consumptionDay.limit || "ziua poate fi incompletă"}</span>`) : null,
    reserveDay.available ? li("capacitate de echilibrare contractată", `<b>${reserveDay.minimum_satisfaction_service || "serviciul minim"}</b>: mediană ${fmtV(weakestReserve.satisfaction_pct?.median, fmt1)}%, minim ${fmtV(reserveDay.minimum_satisfaction_pct, fmt1)}%${weakestReserve.intervals_below_reported_demand != null ? ` · ${fmtV(weakestReserve.intervals_below_reported_demand)}/${fmtV(weakestReserve.intervals)} intervale sub cererea publicată` : ""} · ${fullySatisfiedServices}/${reserveServices.length || "?"} servicii integral · ${reserveDay.delivery_date || "dată lipsă"}<br><span class="table-detail">${reserveDay.limit || "nu este rezerva disponibilă în timp real"}</span>`) : null,
    balancing.available ? li("echilibrare DAMAS", `ultimul interval: dezechilibru estimat <b>${fmtV(balancingLatest.estimated_system_imbalance_mw, fmt1)} MW</b> · rezervă activată ${fmtV(balancingLatest.activated_reserve_mw, fmt1)} MW${balancingLatest.estimated_negative_imbalance_price_lei_mwh != null ? ` · preț estimat deficit ${fmtN.format(balancingLatest.estimated_negative_imbalance_price_lei_mwh)} lei/MWh` : ""}<br><span class="table-detail">${fmtRomaniaDateTime(balancing.latest_interval?.to || balancing.delivery_date)} · ${balancing.limit || "valori operative revizuibile"}</span>`) : null,
    pzu.available ? li("PZU · ziua următoare", `<b>${fmtN.format(pzu.base_lei_mwh)} lei/MWh</b> Base · ${pzu.delivery_date || "dată lipsă"}${previousMonth.is_previous_to_delivery && pzu.base_vs_previous_month_pct != null ? ` · ${pzu.base_vs_previous_month_pct >= 0 ? "+" : ""}${fmt1.format(pzu.base_vs_previous_month_pct)}% față de media ponderată ${previousMonth.month} (${fmtN.format(previousMonth.weighted_average_lei_mwh)} lei/MWh)` : ""}<br><span class="table-detail">${pzu.limit || "prețul nu atribuie cauza"}</span>`) : null,
    li("istoric local", `<b>${fmtV(energyHistory.days)} zile</b> din minimum ${fmtV(energyHistory.minimum_days)} pentru comparație · ${energyHistory.from || "–"} → ${energyHistory.to || "–"}`),
  ].filter(Boolean).join("");

  const energyClaim = (d.claims || []).find((claim) => claim.key === "national_energy_crisis");
  $("ro-energy-test").innerHTML = energyClaim ? `
    <div class="chips">${roClaimChip(energyClaim.status)}</div>
    <p><b>${energyClaim.conclusion}</b></p>
    <p class="claim-limit">${energyClaim.limit}</p>
    <ul class="check-list">
      <li class="${en.snn_status_fresh && !en.snn_needs_review && !snnStale ? "ok" : "missing"}">starea unităților: ${en.snn_needs_review ? "raport SNN de revizuit" : snnStale ? "raport servit din cache expirat" : en.snn_schedule_only ? "program anunțat, realizare neconfirmată" : en.snn_status_fresh ? "verificată prin raportul SNN curent" : "raportul SNN poate fi vechi"}</li>
      <li class="${energyHistory.enough_for_comparison ? "ok" : "missing"}">istoric din același endpoint: ${fmtV(energyHistory.days)} / ${fmtV(energyHistory.minimum_days)} zile${energyHistory.enough_for_comparison ? " · prag minim atins, cu limita fotografiilor zilnice" : " · încă se acumulează"}</li>
      <li class="${consumptionDay.available ? "ok" : "missing"}">consum realizat/prognozat DAMAS: ${consumptionDay.available ? `${fmtV(consumptionDay.realized_intervals)}/${fmtV(consumptionDay.forecast_intervals)} intervale pentru ${consumptionDay.delivery_date}` : "indisponibil acum"}</li>
      <li class="${reserveDay.available ? "ok" : "missing"}">rezerve contractate: ${reserveDay.available ? `rezultate de achiziție integrate pentru ${reserveDay.delivery_date}; nu reprezintă marja rămasă` : "indisponibile acum"}</li>
      <li class="${balancing.available ? "ok" : "missing"}">echilibrare: ${balancing.available ? `dezechilibru estimat și rezervă activată integrate; valori volatile` : "indisponibilă acum"}</li>
      <li class="${pzu.available ? "ok" : "missing"}">preț PZU: ${pzu.available ? `${fmtN.format(pzu.base_lei_mwh)} lei/MWh Base pentru ${pzu.delivery_date}; context, nu cauză` : "indisponibil acum"}</li>
      <li class="missing">marja operațională de rezervă rămasă: nu rezultă din capacitatea contractată sau activată</li>
      <li class="missing">măsuri oficiale de urgență sau consum întrerupt: neidentificate în datele ingerate</li>
    </ul>` : `<div class="err-box">test indisponibil</div>`;

  const tributaries = d.romanian_tributaries || {};
  const tributaryMonth = tributaries.forecast_month;
  const bandLabel = (band) => {
    if (!band) return "benzi mixte";
    if (band.operator === "lt") return `&lt;${fmtN.format(band.max)}%`;
    return `${fmtN.format(band.min)}–${fmtN.format(band.max)}%`;
  };
  const basinRows = (items) => (items || []).map((basin) => {
    const basis = basin.basis === "general_band"
      ? "reperul general al lunii; nu este enumerat separat"
      : basin.basis === "explicit_lower"
        ? "excepție explicită sub reperul general"
        : basin.basis === "explicit_higher"
          ? "excepție explicită peste reperul general"
          : "sub-bazine cu semnale diferite";
    const caveat = basin.basis !== "general_band" && basin.caveat
      ? ` · ${basin.caveat}` : "";
    return `<li><span><b>${basin.label}</b><small>${basis}${caveat}</small></span><strong>${bandLabel(basin.band_pct)}</strong></li>`;
  }).join("");
  const tributarySource = tributaries.url
    ? srcLink(tributaries.url, tributaries.title || "buletin INHGA")
    : "sursă indisponibilă";
  const forecastPanel = tributaries.available && tributaryMonth ? `
    <h4 class="tributary-section-title">Prognoza hidrologică a lunii</h4>
    <p class="parameter-verdict"><b>${tributaryMonth.label}</b> · reper general ${bandLabel(tributaryMonth.base_band_pct)} din mediile lunare · publicat ${tributaries.published || "dată lipsă"}</p>
    <div class="tributary-grid">
      <div><h4>Intră în Dunăre înainte de Cernavodă</h4><ul class="tributary-list">${basinRows(tributaryMonth.upstream_cernavoda)}</ul></div>
      <div><h4>Intră în Dunăre după Cernavodă</h4><ul class="tributary-list">${basinRows(tributaryMonth.downstream_cernavoda)}</ul></div>
    </div>
    <p class="sub">${tributarySource}<br>${tributaries.scope || ""}<br><b>Limită:</b> ${tributaries.limit || "prognoză, nu măsurătoare"}</p>
    <details class="official-details"><summary>Textul oficial al lunii</summary><p>${tributaryMonth.official_text || "indisponibil"}</p></details>`
    : `<div class="err-box">Prognoza INHGA pentru afluenții selectați este indisponibilă: ${tributaries.reason || "formatul sau luna nu au putut fi verificate"}. Nu se păstrează o lună veche ca stare curentă.</div>`;

  const observed = tributaries.observed_sections || {};
  const modelClimate = tributaries.model_climatology || {};
  const climateByRiver = Object.fromEntries(
    (modelClimate.sections || []).map((section) => [section.river_id, section]));
  const missingLabels = {
    nera: "Nera", cerna: "Cerna", arges: "Argeș", ialomita: "Ialomița",
  };
  const observedRows = (observed.sections || []).map((section) => {
    const latest = section.latest || {};
    const ytd = section.ytd || {};
    const month = section.current_month || {};
    const previous = section.previous_year_same_window || {};
    const climate = climateByRiver[section.river_id];
    const source = section.url
      ? srcLink(section.url, section.station)
      : section.station;
    const lag = section.lag_days > 2
      ? ` <span class="prov prov-lipsa">întârziere ${zileRo(section.lag_days)}</span>` : "";
    const previousNote = previous.median_change_pct != null
      ? `<br><small>față de mediana aceleiași ferestre ${previous.year}: ${previous.median_change_pct > 0 ? "+" : ""}${fmt1.format(previous.median_change_pct)}% · un singur an, nu climatologie</small>`
      : "";
    const climateCell = climate ? `<b>P${fmt1.format(climate.percentile)}</b>
      <br><small>${climate.deviation_pct > 0 ? "+" : ""}${fmt1.format(climate.deviation_pct)}% vs mediana modelului
      <br>${climate.model_date} · ${climate.reference_years} ani · ±${climate.calendar_window_days} zile</small>`
      : `<span class="table-detail">indisponibil</span>`;
    return `<tr>
      <td class="name" data-label="Râu / secțiune"><b>${section.river}</b><br><span class="table-detail">${source}</span></td>
      <td class="num" data-label="Ultimul Q (m³/s)"><b>${fmtV(latest.value_m3s, fmt2)}</b><br><small>${latest.date || "–"}${lag}</small></td>
      <td class="num" data-label="Raritate GloFAS (model)">${climateCell}</td>
      <td class="num" data-label="Mediană ian.–azi (m³/s)">${fmtV(ytd.median_m3s, fmt2)}${previousNote}</td>
      <td class="num" data-label="Mediană lună (m³/s)">${fmtV(month.median_m3s, fmt2)}<br><small>${month.month || "–"}</small></td>
      <td class="num" data-label="Min–max (m³/s)">${fmtV(ytd.min_m3s, fmt2)}–${fmtV(ytd.max_m3s, fmt2)}</td>
      <td class="num" data-label="Acoperire">${fmtV(ytd.coverage_pct, fmt1)}%<br><small>${ytd.days || 0}/${ytd.expected_days || "?"} zile</small></td>
      <td data-label="Ce acoperă"><span class="table-detail">${section.coverage || "secțiune parțială"}</span></td>
    </tr>`;
  }).join("");
  const missingMeasured = (observed.missing_systems || [])
    .map((id) => missingLabels[id] || id).join(", ");
  const failedMeasured = Object.keys(observed.failed_sections || {})
    .map((id) => missingLabels[id] || id).join(", ");
  const observedSource = observed.source_url
    ? srcLink(observed.source_url, observed.provider || "DanubeHIS")
    : (observed.provider || "DanubeHIS");
  const climateSource = modelClimate.source_url
    ? srcLink(modelClimate.source_url, modelClimate.source || "GloFAS")
    : (modelClimate.source || "GloFAS");
  const climateNote = modelClimate.available
    ? `${climateSource} · ${modelClimate.reference || "referință multidecenală"}.<br><b>Limită model:</b> ${modelClimate.limit}`
    : `<b>Context GloFAS indisponibil:</b> ${modelClimate.reason || "seria nu a putut fi verificată"}.`;
  const observedPanel = observed.available && observedRows ? `
    <h4 class="tributary-section-title">Debite măsurate până acum · context GloFAS separat</h4>
    <div class="table-scroll"><table class="data tributary-observed-table stack-mobile">
      <thead><tr><th>Râu / secțiune</th><th class="num">ultimul Q<br>m³/s</th>
        <th class="num">raritate GloFAS<br><small>model</small></th>
        <th class="num">mediană ian.–azi<br>m³/s</th><th class="num">mediană lună<br>m³/s</th>
        <th class="num">min–max<br>m³/s</th><th class="num">acoperire</th><th>Ce acoperă</th></tr></thead>
      <tbody>${observedRows}</tbody>
    </table></div>
    <p class="sub">${observedSource} · ${observed.kind || "debit la secțiune"}.<br>
      ${missingMeasured ? `<b>Fără Q public comparabil în acest set:</b> ${missingMeasured}.<br>` : ""}
      ${failedMeasured ? `<b>Indisponibile temporar:</b> ${failedMeasured}.<br>` : ""}
      <b>Limită măsurători:</b> ${observed.limit || "secțiuni parțiale, nu aport total la Dunăre"}</p>
    <p class="sub">${climateNote}</p>`
    : `<div class="err-box">Statisticile măsurate pe afluenți sunt indisponibile: ${observed.reason || "sursa nu a putut fi verificată"}.</div>`;
  $("ro-tributaries").innerHTML = `${observedPanel}${forecastPanel}`;

  const water = d.water_resources || {};
  const waterStale = d.stale || water.delivery_stale;
  const waterCurrent = water.current && !waterStale;
  const reservoirs = water.reservoirs || {};
  const restrictions = water.restrictions || {};
  const waterSource = water.url
    ? srcLink(water.url, "comunicatul ANAR")
    : srcLink(safeUrl(water.management_page_url, "https://rowater.ro/activitatea-institutiei/departamente/managementul-situatiilor-de-urgenta/"), "pagina ANAR verificată");
  if (!water.available) {
    $("ro-water-resources").innerHTML = `<div class="${water.status === "no_bulletin" && !waterStale ? "sub" : "err-box"}">
      ${waterStale ? "Verificare expirată. " : ""}Context național indisponibil · ${water.reason || "nu a fost găsit un comunicat relevant"}.
      Lipsa unui comunicat nu dovedește absența restricțiilor. ${waterSource}</div>`;
  } else {
    const currentLabel = waterCurrent
      ? `<span class="sev sev-normal">context curent</span>`
      : `<span class="sev sev-info">numai context istoric</span>`;
    const supply = reservoirs.sufficient_for_centralized_supply == null
      ? "neprecizat"
      : reservoirs.sufficient_for_centralized_supply ? "declarat suficient" : "declarat insuficient";
    const drinking = restrictions.drinking_water == null
      ? "neprecizat"
      : restrictions.drinking_water ? "da" : "nu";
    $("ro-water-resources").innerHTML = `
      <div class="chips">${currentLabel}${waterStale ? ` <span class="sev sev-atentie">livrare cache vechi</span>` : ""}</div>
      <ul class="facts compact-facts">
        ${li("publicat", `<b>${water.published || "–"}</b> · ${fmtV(water.age_days)} zile vechime`)}
        ${li("lacuri menționate", reservoirs.count != null ? `<b>${fmtN.format(reservoirs.count)}</b>` : "număr nepublicat")}
        ${li("coeficient umplere", reservoirs.fill_pct != null ? `<b>${fmt1.format(reservoirs.fill_pct)}%</b>` : `<span class="prov prov-lipsa">nepublicat în comunicat</span>`)}
        ${li("volum național", reservoirs.volume_billion_m3 != null ? `<b>${fmt2.format(reservoirs.volume_billion_m3)} mld. m³</b>` : `<span class="prov prov-lipsa">nepublicat în comunicat</span>`)}
        ${li("alimentare centralizată", supply)}
        ${li("restricții apă populație", drinking)}
      </ul>
      ${(restrictions.official_statements || []).length ? `<h4>Restricții și limite declarate</h4><ul class="check-list">${restrictions.official_statements.map((statement) => `<li>${statement}</li>`).join("")}</ul>` : ""}
      <p class="sub">${waterSource} · ${water.scope || "context oficial"}<br><b>Limită:</b> ${water.limit || "nu este serie zilnică omogenă"}</p>
      ${waterCurrent ? "" : `<p class="threshold-warning"><b>Nu este stare curentă:</b> valorile sunt păstrate numai ca ultim context găsit.</p>`}`;
  }

  const rainClaim = (d.claims || []).find((claim) => claim.key === "romania_scope");
  const rainPoints = rainClaim?.evidence?.points || [];
  $("ro-rain").innerHTML = rainClaim ? `
    <div class="chips">${roClaimChip(rainClaim.status)}</div>
    <p>${rainClaim.conclusion}</p>
    <div class="table-scroll"><table class="data"><thead><tr><th>Zonă</th>
      <th class="num">ian.–azi<br>mm</th><th class="num">mediană<br>mm</th>
      <th class="num">abatere</th><th class="num">ult. 90 zile</th></tr></thead>
      <tbody>${rainPoints.map((point) => `<tr><td class="name">${point.zone}</td>
        <td class="num"><b>${fmtV(point.ytd_mm, fmt1)}</b></td>
        <td class="num">${fmtV(point.ytd_median_mm, fmt1)}</td>
        <td class="num">${point.ytd_deviation_pct > 0 ? "+" : ""}${fmtV(point.ytd_deviation_pct, fmt1)}%</td>
        <td class="num">${fmtV(point.last90_mm, fmt1)} mm · P${fmtV(point.last90_percentile, fmt1)}</td></tr>`).join("")}</tbody>
    </table></div>
    <p class="sub">acumulat până la ${rainClaim.evidence?.data_through || "ultima zi ERA5 disponibilă"} · aceeași fereastră calendaristică în referința 2000–anul trecut</p>
    <p class="claim-limit"><b>Limită:</b> ${rainClaim.limit}</p>` : `<div class="err-box">date indisponibile</div>`;

  $("ro-missing").innerHTML = (d.missing_for_national_verdict || [])
    .map((item, index) => li(`${index + 1}`, item)).join("") || li("stare", "lista nu este disponibilă");
  pill("România", sourceState("România", d));
}

/* --------------------------------------- registrul datelor încă lipsă -- */
const MISSING_STATUS = {
  available: ["normal", "disponibil"],
  partial: ["atentie", "parțial"],
  missing: ["info", "lipsă"],
};

function missingStatusChip(status) {
  const [style, label] = MISSING_STATUS[status] || ["info", status || "necunoscut"];
  return `<span class="sev sev-${style}">${label}</span>`;
}

// Cheile vin din API în engleză; valorile erau deja localizate, deci
// interfața amesteca „sufficient for centralized supply: da”. Ce nu e în hartă
// rămâne la comportamentul de dinainte, ca o cheie nouă să nu dispară.
const REGISTER_KEYS = {
  published: "publicat", age_days: "vechime (zile)", current: "curent",
  reservoir_count: "număr lacuri", fill_pct: "coeficient umplere (%)",
  volume_billion_m3: "volum (mld. m³)",
  sufficient_for_centralized_supply: "suficient pentru alimentare centralizată",
  drinking_water: "restricții apă potabilă",
  decision_reproducible: "decizie reproductibilă",
  decision_parameters: "parametri de decizie",
  public_signals: "semnale publice",
  measured_sections: "secțiuni măsurate",
  measured_systems_target: "sisteme măsurate țintă",
  missing_systems: "sisteme fără secțiune publică",
  national_hydro_mw: "hidro național (MW)",
  entsoe_unit_generation_active: "producție pe unități ENTSO-E",
  glofas_balance_is_model_only: "bilanț GloFAS doar din model",
  copernicus_mode: "mod Copernicus",
  satellite_downloads_configured: "descărcări satelitare configurate",
  days: "zile", minimum_days: "zile minime", sections_available: "secțiuni disponibile",
  delivery_date: "data livrării", available_components: "componente disponibile",
  cernavoda_bala_caveat: "avertisment brațul Bala",
  parameter_transparency: "transparența parametrilor",
};
const registerKey = (k) => REGISTER_KEYS[k] || String(k).replaceAll("_", " ");

function registerValue(value) {
  if (value == null || value === "") return "–";
  if (typeof value === "boolean") return value ? "da" : "nu";
  if (Array.isArray(value)) return value.length ? value.join(", ") : "–";
  return String(value);
}

async function renderMissingData() {
  let d;
  try {
    d = await jget("/api/date-lipsa");
  } catch (e) {
    $("missing-summary").innerHTML = `<div class="err-box">Registrul nu a putut fi recompus acum.</div>`;
    $("missing-register").innerHTML = "";
    pill("Date lipsă", "err");
    return;
  }
  const summary = d.summary || {};
  $("missing-summary").innerHTML = `
    <div class="chips">
      <span class="sev sev-normal">${fmtV(summary.available)} disponibile</span>
      <span class="sev sev-atentie">${fmtV(summary.partial)} parțiale</span>
      <span class="sev sev-info">${fmtV(summary.missing)} lipsă</span>
    </div>
    <p><b>${d.rule || "Sunt acceptate numai valori datate și comparabile."}</b></p>
    <p class="sub">registru recompus ${d.generated || "–"} · starea se schimbă odată cu sursele și configurarea locală</p>`;

  $("missing-register").innerHTML = `<div class="missing-grid">${(d.entries || []).map((entry) => {
    const values = Object.entries(entry.what_we_have || {})
      .filter(([, value]) => value != null && value !== "" && !(Array.isArray(value) && !value.length));
    const sources = (entry.sources_checked || []).filter((source) => source.url);
    return `<article class="card missing-card">
      <p class="eyebrow">${entry.category || "date"}</p>
      <h3>${entry.title || "Verigă neidentificată"} ${missingStatusChip(entry.status)}</h3>
      <dl class="register-facts">
        <dt>De ce ajută</dt><dd>${entry.why || "–"}</dd>
        <dt>Ce trebuie</dt><dd>${entry.need || "–"}</dd>
        <dt>Ce avem</dt><dd>${values.length ? values.map(([key, value]) => `<span><b>${registerKey(key)}:</b> ${registerValue(value)}</span>`).join("") : "nimic comparabil încă"}</dd>
        <dt>Ce lipsește</dt><dd>${entry.gap || "–"}</dd>
        <dt>Surse verificate</dt><dd>${sources.length ? sources.map((source) => `${srcLink(source.url, source.label || source.url)}${source.coverage ? `<small>${source.coverage}</small>` : ""}`).join("") : "nicio adresă publică stabilă"}</dd>
      </dl>
    </article>`;
  }).join("")}</div>`;
  pill("Date lipsă", d.stale ? "stale" : "ok");
}

/* ---------------------------------------------------------------- main -- */
async function main() {
  setupViewNavigation();
  // selectoarele pentru comparația multianuală
  jget("/api/points").then((pts) => {
    const selP = $("sel-punct");
    pts.glofas
      .filter((p) => !p.id.startsWith("brat_"))
      .forEach((p) => selP.add(new Option(p.name, p.id)));
    selP.value = "bazias";
    selP.addEventListener("change", () => loadYears(selP.value));
    const selR = $("sel-precip");
    pts.precip.forEach((p) => selR.add(new Option(p.name, p.id)));
    selR.value = "oltenia";
    selR.addEventListener("change", () => loadPrecip(selR.value));
    loadYears("bazias");
    loadPrecip("oltenia");
  }).catch(() => {});

  refreshData();
  // fluxul continuu: zona de date se recompune singură la 5 minute
  // Panourile se umplu asincron; anunțăm cititorii de ecran când s-a terminat
  // prima rundă, în loc să lăsăm `aria-busy` pornit la nesfârșit.
  const main = document.getElementById("continut");
  if (main) refreshData().finally(() => main.setAttribute("aria-busy", "false"));
  setInterval(refreshData, 5 * 60 * 1000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refreshData();
  });
}

// un renderer care crapă nu are voie să blocheze restul paginii
// Valorile care vin din date se aplică prin CSSOM (setProperty), nu prin
// atribute style= în markup. CSSOM NU intră sub `style-src`, deci politica
// poate rămâne `style-src 'self'`: cât timp există fie și un singur style=
// inline, directiva ar trebui să permită `unsafe-inline` și n-ar mai
// constrânge nimic.
function applyDataStyles(root = document) {
  for (const el of root.querySelectorAll("[data-bar-w]")) {
    el.style.setProperty("--bar-w", `${el.dataset.barW}%`);
  }
  for (const el of root.querySelectorAll("[data-bar-c]")) {
    el.style.setProperty("--bar-c", el.dataset.barC);
  }
}

const safeRun = (fn) => {
  // Izolarea rămâne — un panou stricat nu are voie să doboare pagina — dar
  // eșecul se RAPORTEAZĂ. Un catch complet mut a ascuns un ReferenceError care
  // ținea graficul principal negenerat, iar o verificare headless a raportat
  // „0 erori JS” tocmai pentru că nimeni nu scria nimic.
  const boom = (e) => console.error(`[panou] ${fn.name || "anonim"}:`, e);
  try {
    const p = fn();
    if (p && typeof p.then === "function") {
      return p.then(() => applyDataStyles(), boom);
    } else {
      applyDataStyles();
    }
  } catch (e) { boom(e); }
};

let refreshInFlight = null;
function refreshData() {
  if (document.hidden) return Promise.resolve();
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = refreshPanels().catch((e) => {
    console.error("[refresh]", e);
  }).finally(() => { refreshInFlight = null; });
  return refreshInFlight;
}

async function refreshPanels() {
  const panels = [renderPFChart, renderEntsoe, renderAnomalii, renderStatistici,
   renderBilantApa, renderMvMChart, renderIstoric, renderMissingData,
   renderEdo, renderRomania, renderApeMici].map(safeRun);
  await Promise.allSettled([...panels, safeRun(refreshCore)]);
}

async function refreshCore() {

  const [ovR, afdjR, hidmetR, portalR, hydroinfoR, danubehisR] = await Promise.allSettled([
    jget("/api/overview"), jget("/api/afdj"), jget("/api/hidmet"),
    jget("/api/danubeportal"), jget("/api/hydroinfo"), jget("/api/danubehis"),
  ]);
  const ov = ovR.status === "fulfilled" ? ovR.value : { glofas: [], errors: {} };
  const afdj = afdjR.status === "fulfilled" ? afdjR.value : null;
  const hidmet = hidmetR.status === "fulfilled" ? hidmetR.value : null;
  const portal = portalR.status === "fulfilled" ? portalR.value : null;
  const hydroinfo = hydroinfoR.status === "fulfilled" ? hydroinfoR.value : null;
  const danubehis = danubehisR.status === "fulfilled" ? danubehisR.value : null;

  // overview() colectează erori per sursă; până acum nu le citea nimeni, deci
  // dacă 6 din 28 de puncte GloFAS cădeau, profilul se desena mai scurt fără
  // niciun semn că lipsește ceva.
  const eroriSurse = Object.entries(ov.errors || {});
  const notaErori = $("profil-erori");
  if (notaErori) {
    notaErori.innerHTML = eroriSurse.length
      ? `<span class="prov prov-lipsa">${eroriSurse.length} ${eroriSurse.length === 1 ? "sursă lipsește" : "surse lipsesc"}</span> din profil: ${eroriSurse.map(([k]) => k).join(", ")} — graficul e desenat fără ele.`
      : "";
  }
  pill("INHGA", sourceState("INHGA", ov.inhga));
  pill("AFDJ", sourceState("AFDJ", afdj));
  pill("PEGELONLINE", sourceState("PEGELONLINE", ov.pegelonline));
  pill("RHMZ", hidmet?.transport_verified === false ? "limited" : sourceState("RHMZ", hidmet));
  pill("Hydroinfo", sourceState("Hydroinfo", hydroinfo));
  pill("DanubeHIS", sourceState("DanubeHIS", danubehis));

  const rendered = [() => renderHero(ov.inhga, (ov.glofas || []).find((p) => p.id === "bazias")),
   () => renderProfile(ov, afdj, hidmet, portal, hydroinfo, danubehis),
   () => renderAfdjTable(afdj),
   () => renderHidmetTable(hidmet),
   renderAvize,
   () => renderPFFacts(ov, afdj, hidmet),
   () => renderDelta(afdj),
   () => renderContraProbe(afdj, portal),
   () => renderSinteza(ov.inhga)].map(safeRun);
  await Promise.allSettled(rendered);
}

main();
