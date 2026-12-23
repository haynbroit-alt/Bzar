// Opérateurs du noyau : chaque ingrédient Bzar devient une brique neutre à interface commune.
// Une recette = une liste d'étapes {op, ...params}. Le noyau compose, l'exécuteur exécute, le juge mesure.
import { parseCsv, transactionsFromCsv, parseAmount, parseDate } from "../ingredients/csv.js";
import { controler } from "../ingredients/controle_journal.js";
import { canonicalize, sealRecord, verifyChain, sha256Text, GENESIS_HASH } from "../ingredients/chaine.js";
import { cholesky, cholSolve } from "../ingredients/cholesky.js";
import { parse as parseExpr, evalPoint, freeNames } from "../ingredients/expressions.js";
import { parseCertificate } from "../ingredients/x509.js";
import { validAddr } from "../ingredients/base58.js";
import { parseRobots, verdictFor } from "../ingredients/robots.js";
import { parseUsdc, formatUsdc } from "../ingredients/montant_exact.js";
import { computeRunway } from "../ingredients/autonomie.js";
import { exportGaussianSplattingGlb, validerGlb } from "../ingredients/glb.js";
import { pemVersDer, ajusterPolynome } from "../recettes/recettes.js";

const nombre = (v) => { if (typeof v === "number") return v; const a = parseAmount(v); if (Number.isFinite(a)) return a; const n = Number(String(v ?? "").trim().replace(",", ".")); return Number.isFinite(n) ? n : NaN; };
const cle = (s) => String(s).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]/g, "");

function table(texte) {
  const rows = parseCsv(texte);
  if (!rows.length) return { colonnes: [], lignes: [] };
  const colonnes = rows[0].map((c) => c.trim());
  return { colonnes, lignes: rows.slice(1).map((r) => Object.fromEntries(colonnes.map((c, i) => [c, (r[i] ?? "").trim()]))) };
}
const colDe = (t, nom) => t.colonnes.find((c) => cle(c) === cle(nom));

export const OPS = {
  lire_csv: { desc: "lit un CSV/TSV (séparateur détecté) -> table {colonnes, lignes}", run: (e) => table(typeof e === "string" ? e : e.texte) },
  lire_releve: { desc: "lit un relevé bancaire CSV (dates, montants, libellés) -> table normalisée date/montant/libelle", run: (e) => {
    const { items, skipped } = transactionsFromCsv(typeof e === "string" ? e : e.texte);
    return { colonnes: ["date", "montant", "libelle", "categorie", "tiers"], lignes: items.map((t) => ({ date: t.date, montant: t.amount, libelle: t.label, categorie: t.category, tiers: t.counterparty })), ignorees: skipped.length };
  } },
  lire_lignes: { desc: "découpe un texte en lignes non vides -> liste", run: (e) => String(typeof e === "string" ? e : e.texte).split(/\r?\n/).map((l) => l.trim()).filter(Boolean) },
  lire_json: { desc: "lit un JSON -> objet", run: (e) => JSON.parse(typeof e === "string" ? e : e.texte) },
  colonne: { desc: "colonne(nom) -> liste des valeurs de la colonne", run: (e, p) => { const c = colDe(e, p.nom); if (!c) throw new Error("colonne absente : " + p.nom); return e.lignes.map((l) => l[c]); } },
  nombres: { desc: "convertit une liste en nombres", run: (e) => e.map(nombre) },
  compter: { desc: "nombre d'éléments (lignes d'une table ou éléments d'une liste)", run: (e) => Array.isArray(e) ? e.length : e.lignes.length },
  compter_lignes_ignorees: { desc: "nombre de lignes ignorées par lire_releve", run: (e) => e.ignorees ?? 0 },
  somme: { desc: "somme d'une liste de nombres", run: (e) => e.map(nombre).reduce((a, b) => a + b, 0) },
  moyenne: { desc: "moyenne d'une liste de nombres", run: (e) => { const v = e.map(nombre); return v.reduce((a, b) => a + b, 0) / v.length; } },
  mediane: { desc: "médiane d'une liste de nombres", run: (e) => { const v = e.map(nombre).sort((a, b) => a - b); const n = v.length; return n % 2 ? v[(n - 1) / 2] : (v[n / 2 - 1] + v[n / 2]) / 2; } },
  minimum: { desc: "minimum", run: (e) => Math.min(...e.map(nombre)) },
  maximum: { desc: "maximum", run: (e) => Math.max(...e.map(nombre)) },
  absolu: { desc: "valeur absolue de chaque nombre", run: (e) => e.map((x) => Math.abs(nombre(x))) },
  compter_positifs: { desc: "nombre de valeurs > 0", run: (e) => e.map(nombre).filter((x) => x > 0).length },
  compter_negatifs: { desc: "nombre de valeurs < 0", run: (e) => e.map(nombre).filter((x) => x < 0).length },
  somme_positifs: { desc: "somme des valeurs > 0", run: (e) => e.map(nombre).filter((x) => x > 0).reduce((a, b) => a + b, 0) },
  somme_negatifs: { desc: "somme des valeurs < 0", run: (e) => e.map(nombre).filter((x) => x < 0).reduce((a, b) => a + b, 0) },
  valeurs_distinctes: { desc: "nombre de valeurs distinctes", run: (e) => new Set(e.map(String)).size },
  compter_doublons_liste: { desc: "nombre d'éléments répétés dans une liste", run: (e) => e.length - new Set(e.map((x) => String(x).trim())).size },
  filtrer_seuil: { desc: "filtrer_seuil(colonne, comparateur '>' ou '<', valeur) -> table filtrée", run: (e, p) => { const c = colDe(e, p.colonne); return { ...e, lignes: e.lignes.filter((l) => p.comparateur === "<" ? nombre(l[c]) < Number(p.valeur) : nombre(l[c]) > Number(p.valeur)) }; } },
  filtrer_egal: { desc: "filtrer_egal(colonne, valeur) -> table filtrée", run: (e, p) => { const c = colDe(e, p.colonne); return { ...e, lignes: e.lignes.filter((l) => cle(l[c]) === cle(p.valeur)) }; } },
  grouper_somme: { desc: "grouper_somme(cle, valeur) -> objet {groupe: somme}", run: (e, p) => { const k = colDe(e, p.cle), v = colDe(e, p.valeur); const o = {}; for (const l of e.lignes) o[l[k]] = (o[l[k]] || 0) + nombre(l[v]); return o; } },
  grouper_compte: { desc: "grouper_compte(cle) -> objet {groupe: nombre}", run: (e, p) => { const k = colDe(e, p.cle); const o = {}; for (const l of e.lignes) o[l[k]] = (o[l[k]] || 0) + 1; return o; } },
  copies_exactes_journal: { desc: "ingrédient contrôle qualité : copies exactes (lignes identiques) dans une table de relevé -> table + rapport", run: (e) => {
    const journal = e.lignes.map((l, i) => ({ id: "L" + i, jour: l.date ?? null, source: "x", libelle: l.libelle ?? null, montant: nombre(l.montant), quantite: null, objet: l.categorie ?? null, contrepartie: l.tiers || l.libelle || null, auteur: null, reference: null }));
    const c = controler({ journal });
    return { copies: c.rapport.copies_retirees, montants_x10: c.rapport.montants_corriges, lignes: e.lignes.length };
  } },
  compter_copies: { desc: "extrait le nombre de copies exactes", run: (e) => e.copies },
  compter_montants_x10: { desc: "extrait le nombre de montants dix fois trop grands", run: (e) => e.montants_x10 },
  anomalies_robustes: { desc: "valeurs dont l'écart à la médiane dépasse 6 fois l'écart absolu médian -> nombre", run: (e) => {
    const v = e.map(nombre).map(Math.abs).sort((a, b) => a - b); const med = v[Math.floor(v.length / 2)];
    const d = v.map((x) => Math.abs(x - med)).sort((a, b) => a - b); const mad = d[Math.floor(d.length / 2)] || med || 1;
    return v.filter((x) => x > med + 6 * mad).length;
  } },
  valider_adresses: { desc: "ingrédient base58 : liste d'adresses -> liste de booléens valides", run: (e) => e.map((a) => validAddr(String(a).trim())) },
  compter_vrais: { desc: "nombre de vrais dans une liste de booléens", run: (e) => e.filter(Boolean).length },
  compter_faux: { desc: "nombre de faux dans une liste de booléens", run: (e) => e.filter((x) => !x).length },
  certificat: { desc: "ingrédient X.509 : certificat PEM -> champs lus", run: (e) => parseCertificate(pemVersDer(typeof e === "string" ? e : e.texte)) },
  champ: { desc: "champ(chemin) : lit un champ, chemin pointé ex. publicKey.algorithm", run: (e, p) => String(p.chemin).split(".").reduce((o, k) => (o == null ? o : o[k]), e) },
  jours_avant: { desc: "jours_avant(date_reference) : jours entre la date de référence et la date en entrée", run: (e, p) => Math.floor((Date.parse(e) - Date.parse(p.reference)) / 86400000) },
  robots: { desc: "ingrédient robots.txt : texte -> règles analysées", run: (e) => parseRobots(typeof e === "string" ? e : e.texte) },
  robot_autorise: { desc: "robot_autorise(robot, chemin) -> vrai/faux", run: (e, p) => verdictFor(e, String(p.robot).toLowerCase(), p.chemin || "/").allowed },
  robots_ia_bloques: { desc: "nombre de robots d'IA bloqués parmi une liste connue", run: (e, p) => ["GPTBot", "ChatGPT-User", "ClaudeBot", "Google-Extended", "CCBot", "PerplexityBot", "Bytespider", "anthropic-ai"].filter((t) => !verdictFor(e, t.toLowerCase(), p?.chemin || "/").allowed).length },
  montant_exact: { desc: "ingrédient montants exacts : texte -> millionièmes entiers", run: (e) => parseUsdc(String(e).trim().replace(",", ".")).toString() },
  autonomie: { desc: "ingrédient autonomie : autonomie(solde, depenses_mensuelles) -> jours", run: (e, p, ctx) => {
    const solde = parseUsdc(String(ctx.entree.solde).replace(",", "."));
    const dep = parseUsdc(String(ctx.entree.depenses).replace(",", "."));
    const r = computeRunway({ confirmedMicro: solde, monthlyBurnMicro: dep, snapshotState: "complete" });
    return r.runwayDaysTenths === null ? null : Number(r.runwayDaysTenths) / 10;
  } },
  ajuster_polynome: { desc: "ingrédient Cholesky : ajuster_polynome(degre) sur une table x,y -> modèle", run: (e, p) => { const cx = colDe(e, "x"), cy = colDe(e, "y"); const pts = e.lignes.map((l) => [nombre(l[cx]), nombre(l[cy])]).filter((q) => q.every(Number.isFinite)); return { modele: ajusterPolynome(pts, Number(p.degre) || 1), pts, degre: Number(p.degre) || 1 }; } },
  predire: { desc: "predire(x) -> valeur prédite par le modèle", run: (e, p) => e.modele.predire(Number(p.x)) },
  rmse_modele: { desc: "erreur RMSE du modèle sur ses points", run: (e) => Math.sqrt(e.pts.reduce((s, [x, y]) => s + (e.modele.predire(x) - y) ** 2, 0) / e.pts.length) },
  choisir_degre: { desc: "choisit le degré 1..5 par erreur sur les 30 % de x les plus grands, cachés -> degré", run: (e) => {
    const cx = colDe(e, "x"), cy = colDe(e, "y");
    const pts = e.lignes.map((l) => [nombre(l[cx]), nombre(l[cy])]).filter((q) => q.every(Number.isFinite)).sort((a, b) => a[0] - b[0]);
    const coupe = Math.max(3, Math.floor(pts.length * 0.7)); const tr = pts.slice(0, coupe), te = pts.slice(coupe);
    let best = 1, be = Infinity;
    for (let d = 1; d <= 5; d++) { const m = ajusterPolynome(tr, d); const er = Math.sqrt(te.reduce((s, [x, y]) => s + (m.predire(x) - y) ** 2, 0) / te.length); if (er < be * (1 - 1e-9)) { be = er; best = d; } }
    return best;
  } },
  formule: { desc: "ingrédient expressions : formule(texte) évaluée sur chaque ligne d'une table -> RMSE contre la colonne y", run: (e, p, ctx) => {
    const noms = freeNames(p.texte); const expr = parseExpr(p.texte, noms);
    const cy = colDe(e, "y"); let s = 0, n = 0;
    for (const l of e.lignes) { const xs = noms.map((nm) => nombre(l[colDe(e, nm)])); const y = nombre(l[cy]); if (xs.some((v) => !Number.isFinite(v)) || !Number.isFinite(y)) continue; s += (evalPoint(expr, xs) - y) ** 2; n++; }
    return Math.sqrt(s / n);
  } },
  nuage_glb: { desc: "ingrédient export 3D : table x,y,z -> taille du fichier .glb produit en octets", run: (e) => {
    const cx = colDe(e, "x"), cy = colDe(e, "y"), cz = colDe(e, "z");
    const positions = []; for (const l of e.lignes) { const q = [nombre(l[cx]), nombre(l[cy]), nombre(l[cz])]; if (q.every(Number.isFinite)) positions.push(...q); }
    const { bytes } = exportGaussianSplattingGlb({ count: positions.length / 3, positions }); return bytes.byteLength;
  } },
  nuage_valide: { desc: "vrai si le fichier 3D produit serait valide", run: (e) => { const cx = colDe(e, "x"), cy = colDe(e, "y"), cz = colDe(e, "z"); const positions = []; for (const l of e.lignes) positions.push(nombre(l[cx]), nombre(l[cy]), nombre(l[cz])); const { bytes } = exportGaussianSplattingGlb({ count: positions.length / 3, positions }); return !!validerGlb(bytes).ok; } },
  verifier_chaine: { desc: "ingrédient chaîne de scellement : vérifie un dossier scellé -> vrai/faux", run: async (e) => { const d = Array.isArray(e) ? { chaine: e, sceau: e.at(-1)?.hash } : e; const v = await verifyChain(d.chaine); return v.ok && v.head === d.sceau; } },
  empreinte: { desc: "empreinte SHA-256 de l'entrée", run: async (e) => sha256Text(typeof e === "string" ? e : canonicalize(e)) },
  arrondir: { desc: "arrondir(decimales)", run: (e, p) => Number(Number(e).toFixed(Number(p.decimales ?? 2))) },
  longueur_texte: { desc: "nombre de caractères", run: (e) => String(typeof e === "string" ? e : e.texte).length },
};

export function catalogue() {
  return Object.entries(OPS).map(([nom, o]) => nom + " : " + o.desc).join("\n");
}

// Exécute une recette (liste d'étapes). Retourne {ok, sortie, erreur, etapes}.
export async function executerRecette(recette, entree) {
  if (!Array.isArray(recette) || !recette.length) return { ok: false, erreur: "recette vide" };
  if (recette.length > 12) return { ok: false, erreur: "recette trop longue" };
  let cur = entree;
  const ctx = { entree, parametre: entree && typeof entree === "object" && !Array.isArray(entree) ? entree.parametre : undefined };
  for (let i = 0; i < recette.length; i++) { let et = recette[i];
    et = et;
    if (et && typeof et === "object") { et = { ...et }; for (const k of Object.keys(et)) if (et[k] === "$parametre") et[k] = ctx.parametre; }
    const op = et && OPS[et.op];
    if (!op) return { ok: false, erreur: "étape " + (i + 1) + " : opérateur inconnu " + JSON.stringify(et && et.op), etapes: i };
    try { cur = await op.run(cur, et, ctx); } catch (err) { return { ok: false, erreur: "étape " + (i + 1) + " (" + et.op + ") : " + (err && err.message || err), etapes: i }; }
  }
  if (typeof cur === "bigint") cur = cur.toString();
  return { ok: true, sortie: cur, etapes: recette.length };
}
