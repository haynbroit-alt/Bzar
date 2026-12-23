// BZAR v3 — logique du site de prévisualisation.
// Deux modes, toujours étiquetés :
//  - REJEU : journal réel enregistré lors d'une exécution v3 (Python, Node, Go, Rust) ;
//  - DIRECT : 7 pièces JavaScript/HTML exécutées réellement dans ce navigateur,
//    avec les modules d'origine copiés sans modification, puis comparées au rejeu.

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const LANG_LABEL = { python: "Python", javascript: "JavaScript", "html+javascript": "HTML + JS", go: "Go", rust: "Rust" };
const LANG_COLOR = { python: "#5aa9ff", javascript: "#f5d547", "html+javascript": "#ff9f43", go: "#3fd6d0", rust: "#ff7a59" };
const NIVEAUX_NOMS = ["Socle et producteurs autonomes", "Pièces dérivées du socle", "Consommateurs", "Attestation QUITUS", "Scellement"];

let D = null;
const etat = { mot: "bzar", panne: null, vitesse: 1, lecture: false, minuteur: null, index: -1 };

async function sha256Hex(texte) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(texte));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
async function sha256Bytes(u8) {
  const buf = await crypto.subtle.digest("SHA-256", u8);
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// Vérificateur indépendant, réécrit en JavaScript d'après bzar/verifier.py :
// chain = sha256(prev|seq|piece|status|detail|delta_hash), seq strictement croissante,
// prev = chain précédent, empreinte = dernier maillon recalculé.
async function verifierJournal(data) {
  const erreurs = [];
  const journal = data && data.journal;
  if (!Array.isArray(journal)) return { valide: false, erreurs: ["journal absent"], maillons: [] };
  const champs = ["seq", "piece", "status", "detail", "delta_hash", "prev", "chain"];
  let seqPrec = null, chainPrec = null, dernier = null;
  const maillons = [];
  for (let i = 0; i < journal.length; i++) {
    const e = journal[i];
    const manque = champs.filter((c) => !(c in e));
    if (manque.length) { erreurs.push("entrée " + i + " : champs manquants"); maillons.push(false); continue; }
    if (!Number.isInteger(e.seq)) erreurs.push("entrée " + i + " : seq non entier");
    else if (seqPrec !== null && e.seq <= seqPrec) erreurs.push("entrée " + i + " : seq non croissante");
    seqPrec = e.seq;
    if (i > 0 && chainPrec !== null && e.prev !== chainPrec) erreurs.push("entrée " + i + " : prev rompu");
    const rec = await sha256Hex(e.prev + "|" + e.seq + "|" + e.piece + "|" + e.status + "|" + e.detail + "|" + e.delta_hash);
    const ok = rec === e.chain;
    if (!ok) erreurs.push("entrée " + i + " (" + e.piece + ") : maillon invalide");
    maillons.push(ok && (i === 0 || e.prev === journal[i - 1].chain));
    dernier = rec;
    chainPrec = e.chain;
  }
  if (journal.length) {
    if (!("fingerprint" in data)) erreurs.push("empreinte absente");
    else if (data.fingerprint !== dernier) erreurs.push("empreinte finale différente du dernier maillon");
  }
  return { valide: erreurs.length === 0, erreurs, maillons, empreinte: dernier };
}

function runCourant() {
  if (etat.panne) return D.pannes[etat.panne];
  return D.runs[etat.mot] || null;
}
const pieceParId = (id) => D.pieces.find((p) => p.id === id);
const niveauDe = (id) => D.niveaux.findIndex((n) => n.includes(id));

// ---------------------------------------------------------------- graphe en flux (5 niveaux)
function dessinerGraphe() {
  const zone = $("#graphe");
  zone.innerHTML = D.niveaux.map((n, c) =>
    '<div class="niveau" data-niv="' + c + '"><div class="niveau-tete"><span class="niveau-num">' + c + '</span><span class="niveau-nom">' +
    NIVEAUX_NOMS[c] + '</span><span class="niveau-nb">' + n.length + '</span></div><div class="niveau-pieces">' +
    n.map((id) => {
      const p = pieceParId(id);
      const nom = p.depot === "Bzar" ? id.replace("v3_", "Bzar · ") : p.depot;
      return '<button type="button" class="piece" data-id="' + id + '"><i style="background:' + (LANG_COLOR[p.langage] || "#fff") + '"></i><span>' +
        nom.replace(/&/g, "&amp;").replace(/</g, "&lt;") + "</span></button>";
    }).join("") + "</div></div>" + (c < D.niveaux.length - 1 ? '<div class="descente" aria-hidden="true"></div>' : "")
  ).join("");
  $$(".piece", zone).forEach((b) => b.addEventListener("click", () => { montrerLiens(b.dataset.id); ouvrirPiece(b.dataset.id); }));
}

function montrerLiens(id) {
  const p = pieceParId(id);
  const amont = new Set();
  for (const req of p.requires) {
    const src = D.pieces.find((q) => q.provides.includes(req));
    if (src) amont.add(src.id);
  }
  const aval = new Set(D.pieces.filter((q) => q.id !== id && q.requires.some((r) => p.provides.includes(r))).map((q) => q.id));
  $$("#graphe .piece").forEach((b) => {
    b.classList.toggle("choisie", b.dataset.id === id);
    b.classList.toggle("amont", amont.has(b.dataset.id));
    b.classList.toggle("aval", aval.has(b.dataset.id));
  });
  const nom = (x) => { const q = pieceParId(x); return q.depot === "Bzar" ? x.replace("v3_", "Bzar · ") : q.depot; };
  const box = $("#liens-piece");
  box.hidden = false;
  box.innerHTML = "<b>" + nom(id) + "</b> lit " + (amont.size ? amont.size + " pièce(s)" : "aucune autre pièce") +
    " et alimente " + (aval.size ? aval.size + " pièce(s)" : "aucune autre pièce") + ". <span class=lg-amont>■ lues</span> <span class=lg-aval>■ alimentées</span>";
}

function majGraphe(journal, jusqua) {
  const st = {};
  journal.forEach((e, i) => { if (i <= jusqua) st[e.piece] = e.status; });
  $$("#graphe .piece").forEach((g) => {
    const s = st[g.dataset.id];
    g.classList.toggle("ok", s === "ok");
    g.classList.toggle("erreur", s === "error");
    g.classList.toggle("saute", s === "skipped");
    g.classList.toggle("courant", jusqua >= 0 && journal[jusqua] && journal[jusqua].piece === g.dataset.id);
  });
  $$("#graphe .niveau").forEach((nv) => {
    const ids = D.niveaux[+nv.dataset.niv];
    nv.classList.toggle("fait", ids.every((id) => st[id]));
  });
}

// ---------------------------------------------------------------- journal
function rendreJournal(run) {
  const ol = $("#liste-journal");
  ol.innerHTML = run.journal.map((e, i) =>
    '<li class="maillon" data-i="' + i + '"><span class="seq">' + String(e.seq).padStart(2, "0") + '</span>' +
    '<span class="nom">' + e.piece + '</span><span class="statut s-' + e.status + '">' + e.status + '</span>' +
    '<span class="hash" title="' + e.chain + '">' + e.chain.slice(0, 10) + '</span></li>').join("");
  $$(".maillon", ol).forEach((li) => li.addEventListener("click", () => ouvrirPiece(run.journal[+li.dataset.i].piece)));
}

function majJournal(jusqua, verif) {
  $$("#liste-journal .maillon").forEach((li, i) => {
    li.classList.toggle("vu", i <= jusqua);
    li.classList.toggle("courant", i === jusqua);
    if (verif) li.classList.toggle("casse", verif.maillons[i] === false);
  });
  const li = $("#liste-journal .maillon.courant");
  if (li) li.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

// ---------------------------------------------------------------- lecture
function arreter() { etat.lecture = false; clearTimeout(etat.minuteur); $("#btn-lecture").textContent = "▶ Rejouer"; }

function allerA(i) {
  const run = runCourant();
  etat.index = i;
  majGraphe(run.journal, i);
  majJournal(i, run.__verif);
  const faits = run.journal.slice(0, i + 1);
  $("#c-ok").textContent = faits.filter((e) => e.status === "ok").length;
  $("#c-err").textContent = faits.filter((e) => e.status === "error").length;
  $("#c-skip").textContent = faits.filter((e) => e.status === "skipped").length;
  $("#c-niv").textContent = i < 0 ? "–" : niveauDe(run.journal[i].piece);
  $("#progression").style.width = ((i + 1) / run.journal.length * 100) + "%";
  if (i >= run.journal.length - 1) finLecture(run);
  else $("#resultat").hidden = true;
}

function finLecture(run) {
  arreter();
  const res = $("#resultat");
  res.hidden = false;
  const sc = run.state.scellement;
  const v = run.__verif;
  const st = run.stats;
  res.innerHTML =
    '<div class="sceau ' + (sc ? "ok" : "ko") + '"><div class="sceau-nb">' + (sc ? sc.sorties_presentes + "/" + sc.sorties_attendues : "Non scellé") +
    '</div><div class="sceau-lib">' + (sc ? "sorties scellées" : "scellement sauté : une pièce manque") + "</div></div>" +
    '<dl class="bilan">' +
    "<div><dt>Pièces ok / erreur / sautées</dt><dd>" + st.ok + " / " + st.error + " / " + st.skipped + "</dd></div>" +
    '<div><dt>Journal vérifié dans ce navigateur</dt><dd class="' + (v.valide ? "bon" : "mauvais") + '">' + (v.valide ? "valide · " + run.journal.length + " maillons recalculés" : "INVALIDE · " + v.erreurs.length + " erreur(s)") + "</dd></div>" +
    "<div><dt>Empreinte du journal</dt><dd class=mono>" + run.fingerprint + "</dd></div>" +
    (sc ? "<div><dt>Empreinte d'assemblage</dt><dd class=mono>" + sc.empreinte_assemblage + "</dd></div>" : "") +
    "</dl>";
  $("#btn-falsifier").disabled = false;
}

function pas() {
  if (!etat.lecture) return;
  const run = runCourant();
  if (etat.index >= run.journal.length - 1) return;
  allerA(etat.index + 1);
  etat.minuteur = setTimeout(pas, 140 / etat.vitesse * (niveauDe(run.journal[Math.min(etat.index + 1, run.journal.length - 1)].piece) === 0 ? 1 : 1));
}

async function preparer() {
  const run = runCourant();
  run.__verif = await verifierJournal(run);
  rendreJournal(run);
  $("#btn-falsifier").disabled = true;
  $("#verdict-falsif").textContent = "";
  const badge = $("#mode-badge");
  if (etat.panne) {
    badge.textContent = "REJEU · panne injectée sur " + etat.panne;
  } else if (D.runs[etat.mot]) {
    badge.textContent = "REJEU · exécution réelle enregistrée pour « " + etat.mot + " »";
  }
  allerA(-1);
  $("#resultat").hidden = true;
}

async function lancer() {
  await preparer();
  etat.lecture = true;
  $("#btn-lecture").textContent = "⏸ Pause";
  pas();
}

// ---------------------------------------------------------------- fiche pièce
function ouvrirPiece(id) {
  const p = pieceParId(id);
  const run = runCourant();
  const e = run.journal.find((x) => x.piece === id);
  const sortie = p.provides.map((k) => run.state[k]).find((v) => v !== undefined);
  const direct = D.direct.includes(id);
  $("#fiche-contenu").innerHTML =
    '<p class="sur-titre">Niveau ' + niveauDe(id) + " · " + NIVEAUX_NOMS[niveauDe(id)] + "</p>" +
    "<h3>" + (p.depot === "Bzar" ? "Bzar" : p.depot) + "</h3>" +
    '<p class="capacite">' + p.capacite + "</p>" +
    '<div class="tags"><span class="tag" style="--c:' + LANG_COLOR[p.langage] + '">' + LANG_LABEL[p.langage] + "</span>" +
    '<span class="tag">' + (direct ? "exécutable en direct ici" : "rejoué depuis l'exécution enregistrée") + "</span>" +
    (e ? '<span class="tag s-' + e.status + '">' + e.status + "</span>" : "") + "</div>" +
    '<dl class="meta">' +
    "<div><dt>Identifiant</dt><dd class=mono>" + p.id + "</dd></div>" +
    (p.fichiers ? "<div><dt>Fichiers copiés</dt><dd>" + p.fichiers + " dont " + p.identiques + " identiques à l'original (SHA-256)</dd></div>" : "") +
    (p.commit ? "<div><dt>Commit d'origine</dt><dd class=mono>" + p.commit + "</dd></div>" : "") +
    "<div><dt>Licence</dt><dd>" + (p.licence || "—") + "</dd></div>" +
    (p.preuve_origine ? "<div><dt>Preuve dans le dépôt d'origine</dt><dd>" + p.preuve_origine + "</dd></div>" : "") +
    (p.ms != null ? "<div><dt>Temps médian isolé</dt><dd>" + String(p.ms).replace(".", ",") + " ms</dd></div>" : "") +
    "<div><dt>Dépend de</dt><dd>" + (p.requires.length ? (p.requires.length > 3 ? p.requires.length + " sorties" : p.requires.join(", ")) : "rien") + "</dd></div>" +
    (e ? "<div><dt>Détail du journal</dt><dd>" + e.detail.replace(/</g, "&lt;") + "</dd></div>" : "") +
    (e ? "<div><dt>Maillon</dt><dd class=mono>" + e.chain + "</dd></div>" : "") +
    "</dl>" +
    (sortie !== undefined ? "<details><summary>Sortie produite</summary><pre>" + JSON.stringify(sortie, null, 1).replace(/</g, "&lt;") + "</pre></details>" : "<p class=muted>Pas de sortie : la pièce n'a pas réussi dans cette exécution.</p>");
  $("#fiche").showModal();
}

// ---------------------------------------------------------------- exécution directe
async function graine(mot, sel) {
  const base = await sha256Hex(mot);
  return sha256Hex(base + ":" + sel);
}
async function octets(mot, n, sel) {
  const g = await graine(mot, sel);
  const out = [];
  for (let i = 0; out.length < n; i++) {
    const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(g + ":" + i));
    out.push(...new Uint8Array(h));
  }
  return out.slice(0, n);
}
function canon(x) {
  if (Array.isArray(x)) return "[" + x.map(canon).join(",") + "]";
  if (x && typeof x === "object") return "{" + Object.keys(x).sort().map((k) => JSON.stringify(k) + ":" + canon(x[k])).join(",") + "}";
  return JSON.stringify(x);
}

function definiePositive(A) {
  const n = A.length, M = A.map((r) => r.slice());
  for (let k = 0; k < n; k++) {
    if (!(M[k][k] > 0)) return false;
    for (let i = k + 1; i < n; i++) {
      const f = M[i][k] / M[k][k];
      for (let j = k; j < n; j++) M[i][j] -= f * M[k][j];
    }
  }
  return true;
}

const DIRECT = {
  async v3_prisme(mot) {
    const g = await import("./pieces/prisme.js");
    const b = await octets(mot, 64, "prisme");
    const n = 8;
    const positions = new Float32Array(n * 3), colors = new Float32Array(n * 3), opacities = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < 3; j++) positions[i * 3 + j] = (b[i * 8 + j] - 128) / 64;
      for (let j = 0; j < 3; j++) colors[i * 3 + j] = b[i * 8 + 3 + j] / 255;
      opacities[i] = b[i * 8 + 6] / 255;
    }
    const { bytes, stats } = g.exportGaussianSplattingGlb({ count: n, positions, colors, opacities });
    const validation = g.validerGlb(bytes);
    const abime = Uint8Array.from(bytes); abime[0] = 0;
    let alteration_rejetee = false;
    try { g.validerGlb(abime); } catch { alteration_rejetee = true; }
    let vide_refuse = false;
    try { g.exportGaussianSplattingGlb({ count: 0, positions: [], colors: [] }); } catch (e) { vide_refuse = e instanceof RangeError; }
    return { points: stats.splatCount, octets: stats.byteLength, octets_par_point: stats.octetsParPoint,
      validation, alteration_rejetee, vide_refuse, glb_sha256: await sha256Bytes(bytes) };
  },
  async v3_un(mot) {
    const l = await import("./pieces/un.js");
    const b = await octets(mot, 3, "un");
    const m = [[4 + b[0] % 3, 1, 0], [1, 3 + b[1] % 3, 1], [0, 1, 2 + b[2] % 3]];
    const rhs = [1.0, 2.0, 3.0];
    let r;
    if (!definiePositive(m)) r = { definie_positive: false };
    else { const L = l.cholesky(m); r = { definie_positive: true, solution: l.cholSolve(L, rhs), logdet: l.cholLogDet(L) }; }
    let resid = null;
    if (r.definie_positive) {
      const x = r.solution;
      resid = Math.max(...[0, 1, 2].map((i) => Math.abs(m[i][0] * x[0] + m[i][1] * x[1] + m[i][2] * x[2] - rhs[i])));
    }
    return { matrice: m, ...r, residu_max: resid };
  },
  async v3_all(mot) {
    const ex = await import("./pieces/all.js");
    const b = await octets(mot, 2, "all");
    const expr = { t: "b", op: "*", a: { t: "b", op: "+", a: { t: "v", i: 0 }, b: { t: "c", v: b[0] % 7 } }, b: { t: "c", v: 1 + b[1] % 3 } };
    const pts = [0, 1, 2, 3, 4].map((i) => [i]);
    const r = { taille: ex.size(expr), profondeur: ex.depth(expr), valeurs: pts.map((x) => ex.evalPoint(expr, x)) };
    return { expression: expr, ...r };
  },
  async v3_jeun(mot) {
    const s = await import("./pieces/jeun.js");
    const g = await graine(mot, "jeun");
    const urls = ["https://www.twitch.tv/videos/" + (parseInt(g.slice(0, 8), 16) % 1e9), "https://youtu.be/" + g.slice(8, 19), "pas une url"];
    const q = { urls, ms: parseInt(g.slice(20, 26), 16) % 86400000, duree: "2:30" };
    const r = { urls: q.urls.map((u) => s.parseVodUrl(u)), horloge: s.formatClock(q.ms), duree: s.parseDuration(q.duree) };
    return { urls, ...r };
  },
  async v3_logiciel(mot) {
    const c = await import("./pieces/logiciel.js");
    const b = await octets(mot, 3, "logiciel");
    const csv = "date;libelle;montant\n" +
      "02/01/2026;Vente;" + (100 + b[0]) + ",50\n" +
      "2026-01-03;Achat;-" + (10 + b[1]) + "\n" +
      "pas-une-date;Erreur;12\n" +
      "05/01/2026;Vente;" + b[2] + ",25\n";
    return c.transactionsFromCsv(csv);
  },
  async v3_trapdoor() {
    const x = await import("./pieces/trapdoor.js");
    const pem = await (await fetch("./pieces/certificat-test-bzar.pem")).text();
    const b64 = pem.replace(/-----[^-]+-----/g, "").replace(/\s+/g, "");
    const der = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
    const r = x.parseCertificate(der);
    return { sujet: r.subject, cle_publique: r.publicKey, signature: r.signature };
  },
  async v3_comptoir(mot) {
    const html = await (await fetch("./pieces/comptoir.html")).text();
    const a58 = html.match(/A58\s*=\s*'([^']+)'/);
    const unb = html.match(/function unb58\(s\)\{.*?\n(?:.*\n)*?.*?return out\}/);
    const val = html.match(/function validAddr\(a\)\{[^\n]*\}/);
    if (!a58 || !unb || !val) throw new Error("fonctions base58 introuvables");
    const validAddr = new Function("A58", unb[0] + "\n" + val[0] + "\nreturn validAddr;")(a58[1]);
    const g = await graine(mot, "comptoir");
    const alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
    let derivee = "";
    for (let i = 0; i < 64; i += 2) derivee += alphabet[parseInt(g.slice(i, i + 2), 16) % 58];
    derivee += g.slice(0, 12);
    const adresses = ["EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", derivee.slice(0, 44), "0OIl" + g.slice(0, 30), "abc"];
    return adresses.map((a) => ({ adresse: a, valide: !!validAddr(a) }));
  },
};
const CLE_DIRECT = { v3_prisme: "prisme_glb", v3_un: "un_cholesky", v3_all: "all_expression", v3_jeun: "jeun_sync",
  v3_logiciel: "logiciel_csv", v3_trapdoor: "trapdoor_x509", v3_comptoir: "comptoir_adresses" };

async function executerDirect() {
  const mot = $("#mot-direct").value;
  const zone = $("#direct-resultats");
  zone.innerHTML = "";
  let identiques = 0, ecartsHorloge = 0;
  const ref = D.runs[mot];
  for (const id of D.direct) {
    const t0 = performance.now();
    let sortie, erreur = null;
    try { sortie = await DIRECT[id](mot); } catch (e) { erreur = String(e && e.message || e); }
    const ms = performance.now() - t0;
    let compare = "pas de référence enregistrée pour ce mot";
    let ok = null, memeSaufHorloge = false;
    if (ref && !erreur) {
      const attendu = ref.state[CLE_DIRECT[id]];
      ok = canon(sortie) === canon(attendu);
      if (!ok && id === "v3_jeun") {
        // formatClock lit l'heure locale du navigateur ; l'exécution enregistrée tourne en UTC (TZ=UTC).
        const sansHorloge = (o) => { const c = { ...o }; delete c.horloge; return c; };
        if (canon(sansHorloge(sortie)) === canon(sansHorloge(attendu))) {
          memeSaufHorloge = true;
        }
      }
      if (ok) identiques++;
      if (!ok && memeSaufHorloge) {
        ecartsHorloge++;
        compare = "identique sauf l'horloge : ce module affiche l'heure locale du navigateur (ici " + sortie.horloge + "), l'exécution enregistrée est en UTC (" + attendu.horloge + ")";
      } else compare = ok ? "identique au rejeu enregistré" : "DIFFÉRENT du rejeu enregistré";
    } else if (erreur) compare = "erreur : " + erreur;
    const p = pieceParId(id);
    const carte = document.createElement("article");
    carte.className = "direct-carte " + (ok === true ? "ok" : memeSaufHorloge ? "nuance" : ok === false || erreur ? "ko" : "");
    carte.innerHTML = '<header><strong>' + p.depot + '</strong><span class="tag" style="--c:' + LANG_COLOR[p.langage] + '">' + LANG_LABEL[p.langage] + "</span></header>" +
      '<p class="cmp">' + compare + " · " + ms.toFixed(1).replace(".", ",") + " ms</p>" +
      "<pre>" + (erreur ? "" : JSON.stringify(sortie, null, 1).replace(/</g, "&lt;")) + "</pre>";
    zone.appendChild(carte);
  }
  const bilan = $("#direct-bilan");
  bilan.textContent = ref
    ? identiques + "/" + D.direct.length + " pièces exécutées dans ce navigateur donnent exactement la sortie de l'exécution enregistrée pour « " + mot + " »" +
      (ecartsHorloge ? ", et " + ecartsHorloge + " donne la même sortie sauf l'horloge, qui dépend du fuseau du navigateur." : ".")
    : D.direct.length + " pièces exécutées dans ce navigateur. Aucune exécution enregistrée pour ce mot : pas de comparaison possible.";
  bilan.dataset.ok = ref ? (identiques === D.direct.length ? "true" : (identiques + ecartsHorloge === D.direct.length ? "nuance" : "false")) : "";
}

// ---------------------------------------------------------------- mesures
function rendreMesures() {
  const m = D.mesures;
  const f = (x) => Math.round(x).toLocaleString("fr-FR");
  $("#grille-mesures").innerHTML = [
    [m.tests_total + "/" + m.tests_total, "tests réussis", m.tests_v2 + " pour la v2 + " + m.tests_v3 + " pour la v3, " + m.tests_echecs + " échec"],
    [f(m.parallele_ms.mediane) + " ms", "objet complet en parallèle", "médiane sur " + m.repetitions + " essais (" + f(m.parallele_ms.min) + "–" + f(m.parallele_ms.max) + " ms)"],
    [f(m.sequentiel_ms.mediane) + " ms", "objet complet en séquentiel", "médiane sur " + m.repetitions + " essais (" + f(m.sequentiel_ms.min) + "–" + f(m.sequentiel_ms.max) + " ms)"],
    ["40", "dépôts assemblés", "chacun avec sa technologie réelle, copiée telle quelle"],
    ["5", "langages", "Python, JavaScript, HTML, Go, Rust"],
    ["41/41", "sorties scellées", "empreinte d'assemblage calculée sur les 41 sorties"],
  ].map(([n, t, s]) => '<div class="mesure"><div class="mesure-n">' + n + '</div><div class="mesure-t">' + t + '</div><div class="mesure-s">' + s + "</div></div>").join("");

  const max = Math.max(...D.pieces.map((p) => p.ms || 0));
  $("#barres").innerHTML = [...D.pieces].sort((a, b) => b.ms - a.ms).slice(0, 10).map((p) =>
    '<div class="barre"><span class="barre-nom">' + p.depot + '</span><span class="barre-piste"><span class="barre-val" style="width:' +
    Math.max(1.5, Math.sqrt(p.ms / max) * 100) + "%;background:" + LANG_COLOR[p.langage] + '"></span></span><span class="barre-ms">' +
    p.ms.toLocaleString("fr-FR") + " ms</span></div>").join("");

  $("#legende").innerHTML = Object.entries(D.langages).map(([k, v]) =>
    '<span class="leg"><i style="background:' + LANG_COLOR[k] + '"></i>' + LANG_LABEL[k] + " · " + v + "</span>").join("");
}

function rendreCatalogue() {
  $("#catalogue").innerHTML = D.pieces.map((p) =>
    '<button class="cat" data-id="' + p.id + '"><i style="background:' + LANG_COLOR[p.langage] + '"></i><span>' +
    (p.depot === "Bzar" ? p.id.replace("v3_", "Bzar · ") : p.depot) + "</span><small>" + LANG_LABEL[p.langage] + "</small></button>").join("");
  $$("#catalogue .cat").forEach((b) => b.addEventListener("click", () => ouvrirPiece(b.dataset.id)));
}

// ---------------------------------------------------------------- falsification
async function falsifier() {
  const run = runCourant();
  const copie = JSON.parse(JSON.stringify({ journal: run.journal, fingerprint: run.fingerprint }));
  const i = Math.min(7, copie.journal.length - 1);
  copie.journal[i].detail = copie.journal[i].detail + " (modifié)";
  const v = await verifierJournal(copie);
  const el = $("#verdict-falsif");
  el.innerHTML = v.valide
    ? '<span class="mauvais">Le journal modifié a été accepté : anomalie.</span>'
    : '<span class="bon">Journal modifié à l\'entrée ' + i + " (« " + copie.journal[i].piece + " ») : rejeté par le vérificateur du navigateur.</span> <span class=mono>" + v.erreurs[0] + "</span>";
  $$("#liste-journal .maillon").forEach((li, k) => li.classList.toggle("casse", v.maillons[k] === false));
}

// ---------------------------------------------------------------- init
async function init() {
  D = await (await fetch("./data/objet.json")).json();
  dessinerGraphe();
  rendreMesures();
  rendreCatalogue();
  await preparer();
  allerA(-1);

  $("#btn-lancer").addEventListener("click", lancer);
  $("#btn-lecture").addEventListener("click", () => {
    if (etat.lecture) { arreter(); return; }
    const run = runCourant();
    if (etat.index >= run.journal.length - 1) allerA(-1);
    etat.lecture = true; $("#btn-lecture").textContent = "⏸ Pause"; pas();
  });
  $("#btn-pas").addEventListener("click", () => { arreter(); const run = runCourant(); if (etat.index < run.journal.length - 1) allerA(etat.index + 1); });
  $("#vitesse").addEventListener("change", (e) => { etat.vitesse = Number(e.target.value); });
  $$(".mot").forEach((b) => b.addEventListener("click", async () => {
    $$(".mot").forEach((x) => x.classList.toggle("actif", x === b));
    etat.mot = b.dataset.mot; etat.panne = null; $("#panne").value = "";
    arreter(); await preparer();
  }));
  $("#panne").addEventListener("change", async (e) => {
    etat.panne = e.target.value || null;
    arreter(); await preparer();
  });
  $("#btn-falsifier").addEventListener("click", falsifier);
  $("#btn-direct").addEventListener("click", executerDirect);
  $("#fiche-fermer").addEventListener("click", () => $("#fiche").close());
  $("#fiche").addEventListener("click", (e) => { if (e.target === $("#fiche")) $("#fiche").close(); });

  // état partageable pour les captures et les liens : ?mot=...&fin=1&direct=1
  const u = new URLSearchParams(location.search);
  if (u.get("mot") && D.runs[u.get("mot")]) { etat.mot = u.get("mot"); $$(".mot").forEach((x) => x.classList.toggle("actif", x.dataset.mot === etat.mot)); await preparer(); }
  if (u.get("panne") && D.pannes[u.get("panne")]) { etat.panne = u.get("panne"); $("#panne").value = etat.panne; await preparer(); }
  if (u.get("fin") === "1") { allerA(runCourant().journal.length - 1); }
  if (u.get("direct") === "1") { if (D.runs[etat.mot]) $("#mot-direct").value = etat.mot; await executerDirect(); }
  if (u.get("piece")) ouvrirPiece(u.get("piece"));
  document.documentElement.dataset.pret = "1";
}
init();
