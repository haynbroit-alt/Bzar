// Recettes Bzar : combinaisons d'ingrédients neutres, exécutables dans le navigateur et sous Node.
// Chaque recette prend les données du visiteur et rend un résultat + un dossier scellé vérifiable.
import { parseCsv, transactionsFromCsv } from "../ingredients/csv.js";
import { controler } from "../ingredients/controle_journal.js";
import { canonicalize, sealRecord, verifyChain, sha256Text, GENESIS_HASH } from "../ingredients/chaine.js";
import { cholesky, cholSolve } from "../ingredients/cholesky.js";
import { parse as parseExpr, evalPoint, freeNames } from "../ingredients/expressions.js";
import { parseCertificate } from "../ingredients/x509.js";
import { validAddr, unb58 } from "../ingredients/base58.js";
import { parseRobots, verdictFor } from "../ingredients/robots.js";
import { parseUsdc, formatUsdc, formatDaysTenths } from "../ingredients/montant_exact.js";
import { computeRunway, computeStressRunway } from "../ingredients/autonomie.js";
import { exportGaussianSplattingGlb, validerGlb } from "../ingredients/glb.js";

// ---------------------------------------------------------------- utilitaires communs
export async function empreinteTexte(texte) { return sha256Text(String(texte)); }
export async function empreinteOctets(octets) {
  const d = await crypto.subtle.digest("SHA-256", octets);
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// Dossier scellé : une chaîne SHA-256 (ingrédient « chaîne de scellement ») dont chaque maillon
// est une étape de la recette. Le dernier maillon est le sceau du dossier.
export async function scellerDossier(recette, etapes) {
  const chaine = [];
  let prev = GENESIS_HASH;
  for (let i = 0; i < etapes.length; i++) {
    const rec = await sealRecord({ seq: i + 1, recette, ...etapes[i] }, prev);
    chaine.push(rec);
    prev = rec.hash;
  }
  const v = await verifyChain(chaine);
  return { format: "bzar-dossier-v1", recette, chaine, sceau: prev, verification: v };
}

export async function verifierDossier(dossier) {
  if (!dossier || !Array.isArray(dossier.chaine)) return { ok: false, errors: ["Dossier illisible."] };
  const v = await verifyChain(dossier.chaine);
  const errors = [...v.errors];
  if (v.head !== dossier.sceau) errors.push("Le sceau ne correspond pas au dernier maillon.");
  return { ok: errors.length === 0, errors, sceau: v.head };
}

const arrondi = (x, n = 6) => (Number.isFinite(x) ? Number(x.toPrecision(n)) : x);

// ---------------------------------------------------------------- 1. relevé contrôlé et scellé
export async function releveControle(texte) {
  const { items, skipped } = transactionsFromCsv(texte);
  const journal = items.map((t, i) => ({
    id: "L" + (i + 1), jour: t.date, source: "releve", libelle: t.label, montant: t.amount,
    quantite: null, objet: t.category, contrepartie: t.counterparty || t.label, auteur: null, reference: null,
  }));
  const ctrl = controler({ journal });
  const gardes = new Set(ctrl.observe.journal.map((r) => r.id));
  const copies = journal.filter((r) => !gardes.has(r.id));
  const corriges = ctrl.observe.journal.filter((r, i) => {
    const orig = journal.find((j) => j.id === r.id);
    return orig && orig.montant !== r.montant;
  }).map((r) => ({ ligne: r.id, date: r.jour, libelle: r.libelle, montant_corrige: r.montant,
    montant_lu: journal.find((j) => j.id === r.id).montant }));
  // Repère simple de comparaison : écart robuste (médiane ± k·MAD) sur la valeur absolue.
  const abs = items.map((t) => Math.abs(t.amount)).sort((a, b) => a - b);
  const med = abs.length ? abs[Math.floor(abs.length / 2)] : 0;
  const ecarts = abs.map((x) => Math.abs(x - med)).sort((a, b) => a - b);
  const mad = ecarts.length ? ecarts[Math.floor(ecarts.length / 2)] : 0;
  const seuilRobuste = med + 6 * (mad || med || 1);
  const inhabituels = items.map((t, i) => ({ t, i })).filter(({ t }) => Math.abs(t.amount) > seuilRobuste)
    .map(({ t, i }) => ({ ligne: "L" + (i + 1), date: t.date, libelle: t.label, montant: t.amount }));
  const total = items.reduce((s, t) => s + t.amount, 0);
  const entrees = items.filter((t) => t.amount > 0).reduce((s, t) => s + t.amount, 0);
  const sorties = items.filter((t) => t.amount < 0).reduce((s, t) => s + t.amount, 0);
  const empreinteEntree = await empreinteTexte(texte);
  const resultat = {
    operations_lues: items.length,
    lignes_ignorees: skipped,
    periode: items.length ? [items.map((t) => t.date).sort()[0], items.map((t) => t.date).sort().at(-1)] : null,
    total: arrondi(total, 12), entrees: arrondi(entrees, 12), sorties: arrondi(sorties, 12),
    copies_exactes: copies.map((r) => ({ ligne: r.id, date: r.jour, libelle: r.libelle, montant: r.montant })),
    montants_dix_fois_trop_grands: corriges,
    montants_inhabituels: inhabituels,
    seuil_inhabituel: arrondi(seuilRobuste, 8),
    rapport_controle: ctrl.rapport,
  };
  const dossier = await scellerDossier("releve-controle", [
    { etape: "empreinte du fichier fourni", empreinte_entree: empreinteEntree, octets: new TextEncoder().encode(texte).length },
    { etape: "lecture du relevé", operations_lues: items.length, lignes_ignorees: skipped.length },
    { etape: "contrôle qualité", copies_retirees: ctrl.rapport.copies_retirees, montants_corriges: ctrl.rapport.montants_corriges, alerte: ctrl.rapport.alerte },
    { etape: "résultat", empreinte_resultat: await sha256Text(canonicalize(resultat)) },
  ]);
  return { resultat, dossier, empreinte_entree: empreinteEntree };
}

// ---------------------------------------------------------------- 2. courbe ajustée, jugée sur des points cachés, prouvée
function lirePoints(texte) {
  const rows = parseCsv(texte);
  const pts = [];
  rows.forEach((r, i) => {
    const nums = r.map((c) => Number(String(c).trim().replace(",", ".")));
    if (nums.length >= 2 && Number.isFinite(nums[0]) && Number.isFinite(nums[1]) && String(r[0]).trim() !== "") pts.push([nums[0], nums[1]]);
  });
  return pts;
}

// Moindres carrés polynomiaux résolus par Cholesky sur les équations normales (colonnes normalisées).
export function ajusterPolynome(pts, degre) {
  const n = pts.length, p = degre + 1;
  const xs = pts.map((q) => q[0]);
  const mx = xs.reduce((a, b) => a + b, 0) / n;
  const sx = Math.sqrt(xs.reduce((a, b) => a + (b - mx) ** 2, 0) / n) || 1;
  const ligne = (x) => { const z = (x - mx) / sx; return Array.from({ length: p }, (_, k) => z ** k); };
  const A = Array.from({ length: p }, () => new Array(p).fill(0)), b = new Array(p).fill(0);
  for (const [x, y] of pts) {
    const r = ligne(x);
    for (let i = 0; i < p; i++) { b[i] += r[i] * y; for (let j = 0; j < p; j++) A[i][j] += r[i] * r[j]; }
  }
  for (let i = 0; i < p; i++) A[i][i] += 1e-12;
  const c = cholSolve(cholesky(A), b);
  return { coefs_normalises: c, predire: (x) => ligne(x).reduce((s, v, k) => s + v * c[k], 0), centre: mx, echelle: sx };
}

const rmse = (errs) => Math.sqrt(errs.reduce((s, e) => s + e * e, 0) / Math.max(1, errs.length));

export async function courbeAjustee(texte, options = {}) {
  const pts = lirePoints(texte).sort((a, b) => a[0] - b[0]);
  if (pts.length < 6) throw new Error("Il faut au moins 6 points (x, y), un par ligne.");
  const degreMax = Math.min(options.degreMax ?? 5, Math.floor(pts.length / 3) - 1);
  // Partage difficile : on ajuste sur les x les plus petits (70 %) et on juge sur les x les plus grands (30 %), jamais vus.
  const coupe = Math.max(3, Math.floor(pts.length * 0.7));
  const train = pts.slice(0, coupe), test = pts.slice(coupe);
  if (test.length < 2) throw new Error("Pas assez de points pour garder une partie cachée.");
  const candidats = [];
  for (let d = 1; d <= Math.max(1, degreMax); d++) {
    const m = ajusterPolynome(train, d);
    candidats.push({ degre: d, rmse_cache: rmse(test.map(([x, y]) => m.predire(x) - y)) });
  }
  const meilleur = candidats.reduce((a, b) => (b.rmse_cache < a.rmse_cache ? b : a));
  const droite = candidats[0];
  // Modèle final réajusté sur tous les points, avec le degré choisi sur la partie cachée.
  const final = ajusterPolynome(pts, meilleur.degre);
  const residus = pts.map(([x, y]) => final.predire(x) - y);
  const xs = pts.map((p) => p[0]);
  const courbe = [];
  const x0 = xs[0], x1 = xs.at(-1);
  for (let k = 0; k <= 60; k++) { const x = x0 + ((x1 - x0) * k) / 60; courbe.push([arrondi(x, 8), arrondi(final.predire(x), 8)]); }
  const resultat = {
    points: pts.length,
    partage: { ajustement: train.length, caches: test.length, regle: "70 % des x les plus petits pour ajuster, 30 % des x les plus grands, cachés, pour juger" },
    comparaison: candidats.map((c) => ({ degre: c.degre, rmse_sur_points_caches: arrondi(c.rmse_cache, 6) })),
    degre_choisi: meilleur.degre,
    gain_vs_droite: droite.rmse_cache > 0 ? arrondi(1 - meilleur.rmse_cache / droite.rmse_cache, 4) : 0,
    rmse_final_tous_points: arrondi(rmse(residus), 6),
    coefficients_base_normalisee: final.coefs_normalises.map((c) => arrondi(c, 10)),
    normalisation: { centre: arrondi(final.centre, 10), echelle: arrondi(final.echelle, 10) },
    courbe,
    domaine_x: [x0, x1],
    avertissement: "Au-delà du plus grand x fourni, la courbe est une extrapolation : rien ne la garantit.",
  };
  const empreinteEntree = await empreinteTexte(texte);
  const dossier = await scellerDossier("courbe-ajustee", [
    { etape: "empreinte des mesures fournies", empreinte_entree: empreinteEntree, points: pts.length },
    { etape: "partage", ...resultat.partage },
    { etape: "comparaison sur points cachés", comparaison: resultat.comparaison, degre_choisi: meilleur.degre },
    { etape: "résultat", empreinte_resultat: await sha256Text(canonicalize({ c: resultat.coefficients_base_normalisee, d: meilleur.degre })) },
  ]);
  return { resultat, dossier, empreinte_entree: empreinteEntree, points: pts };
}

// ---------------------------------------------------------------- 3. formule vérifiée sur des mesures
export async function formuleVerifiee(formule, texteDonnees) {
  const noms = freeNames(formule);
  if (!noms.length) throw new Error("La formule doit contenir au moins une variable.");
  const rows = parseCsv(texteDonnees);
  if (rows.length < 2) throw new Error("Données : une ligne d'en-têtes puis des lignes de valeurs.");
  const head = rows[0].map((h) => h.trim());
  const colY = head.findIndex((h) => /^(y|mesure|mesuree|mesurée|observe|valeur)$/i.test(h));
  const idx = noms.map((n) => head.indexOf(n));
  if (idx.some((i) => i < 0)) throw new Error("Colonnes manquantes pour : " + noms.filter((n, k) => idx[k] < 0).join(", "));
  if (colY < 0) throw new Error("Colonne « y » (mesure) introuvable.");
  const expr = parseExpr(formule, noms);
  const lignes = [];
  rows.slice(1).forEach((r, i) => {
    const xs = idx.map((k) => Number(String(r[k]).trim().replace(",", ".")));
    const y = Number(String(r[colY]).trim().replace(",", "."));
    if (xs.some((v) => !Number.isFinite(v)) || !Number.isFinite(y)) return;
    const prevu = evalPoint(expr, xs);
    lignes.push({ ligne: i + 2, valeurs: Object.fromEntries(noms.map((n, k) => [n, xs[k]])), mesure: y, prevu, ecart: prevu - y });
  });
  if (!lignes.length) throw new Error("Aucune ligne numérique lisible.");
  const e = lignes.map((l) => l.ecart);
  const rmseF = rmse(e);
  const moy = lignes.reduce((s, l) => s + l.mesure, 0) / lignes.length;
  const rmseConst = rmse(lignes.map((l) => l.mesure - moy));
  const maxAbs = Math.max(...e.map(Math.abs));
  const resultat = {
    formule, variables: noms, lignes_evaluees: lignes.length,
    rmse_formule: arrondi(rmseF, 6),
    rmse_reference_moyenne: arrondi(rmseConst, 6),
    ecart_max: arrondi(maxAbs, 6),
    meilleure_que_la_moyenne: rmseF < rmseConst,
    lignes: lignes.map((l) => ({ ...l, prevu: arrondi(l.prevu, 8), ecart: arrondi(l.ecart, 8) })),
  };
  const empreinteEntree = await empreinteTexte(formule + "\n" + texteDonnees);
  const dossier = await scellerDossier("formule-verifiee", [
    { etape: "empreinte de la formule et des mesures", empreinte_entree: empreinteEntree },
    { etape: "évaluation", lignes_evaluees: lignes.length, rmse_formule: resultat.rmse_formule },
    { etape: "résultat", empreinte_resultat: await sha256Text(canonicalize({ f: formule, r: resultat.rmse_formule })) },
  ]);
  return { resultat, dossier, empreinte_entree: empreinteEntree };
}

// ---------------------------------------------------------------- 4. certificat : lecture et exposition quantique
export function pemVersDer(pem) {
  const m = String(pem).match(/-----BEGIN CERTIFICATE-----([\s\S]*?)-----END CERTIFICATE-----/);
  const b64 = (m ? m[1] : String(pem)).replace(/\s+/g, "");
  if (!b64 || !/^[A-Za-z0-9+/=]+$/.test(b64)) throw new Error("Certificat illisible : collez un bloc PEM « BEGIN CERTIFICATE ».");
  const bin = atob(b64);
  return Uint8Array.from(bin, (c) => c.charCodeAt(0));
}

export async function certificatLu(pem, maintenant = null) {
  const der = pemVersDer(pem);
  const c = parseCertificate(der);
  const nom = (n) => (n && typeof n === "object" ? n.CN || n.O || Object.values(n).join(", ") : String(n ?? ""));
  const fin = Date.parse(c.notAfter), debut = Date.parse(c.notBefore);
  const ref = maintenant ? Date.parse(maintenant) : Date.now();
  const joursRestants = Number.isFinite(fin) ? Math.floor((fin - ref) / 86400000) : null;
  const q = c.publicKey.quantum;
  const resultat = {
    sujet: nom(c.subject), emetteur: nom(c.issuer),
    debut_validite: c.notBefore, fin_validite: c.notAfter,
    jours_avant_expiration: joursRestants,
    expire: joursRestants !== null ? joursRestants < 0 : null,
    pas_encore_valide: Number.isFinite(debut) ? debut > ref : null,
    cle_publique: c.publicKey.algorithm, famille_cle: c.publicKey.family,
    signature: c.signature.algorithm,
    auto_emis: c.selfIssued,
    noms_dns: c.dnsNames || [],
    exposition_quantique: q === "shor" ? "exposé : cassable par un futur ordinateur quantique (algorithme de Shor)"
      : q === "pq" ? "post-quantique : résistant aux attaques quantiques connues" : "famille inconnue",
    numero_serie: c.serial, octets: c.derBytes,
    limites: "Lecture seule : la chaîne de confiance, la signature et le nom d'hôte ne sont pas vérifiés.",
  };
  const empreinteEntree = await empreinteOctets(der);
  const dossier = await scellerDossier("certificat-lu", [
    { etape: "empreinte du certificat (DER)", empreinte_entree: empreinteEntree },
    { etape: "lecture", cle: resultat.cle_publique, signature: resultat.signature, exposition: q },
  ]);
  return { resultat, dossier, empreinte_entree: empreinteEntree };
}

// ---------------------------------------------------------------- 5. adresses contrôlées et liste scellée
export async function adressesControlees(texte) {
  const lignes = String(texte).split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  if (!lignes.length) throw new Error("Collez une adresse par ligne.");
  const vus = new Map();
  const details = lignes.map((a, i) => {
    const valide = validAddr(a);
    const octets = valide ? unb58(a).length : null;
    const doublon = vus.has(a);
    if (!doublon) vus.set(a, i + 1);
    let raison = null;
    if (!valide) {
      if (/[0OIl]/.test(a)) raison = "caractère interdit en base58 (0, O, I ou l)";
      else if (!/^[1-9A-HJ-NP-Za-km-z]+$/.test(a)) raison = "caractère hors alphabet base58";
      else raison = "longueur décodée différente de 32 octets";
    }
    return { ligne: i + 1, adresse: a, valide, octets, doublon, raison };
  });
  const resultat = {
    total: details.length,
    valides: details.filter((d) => d.valide).length,
    invalides: details.filter((d) => !d.valide).length,
    doublons: details.filter((d) => d.doublon).length,
    details,
  };
  const empreinteEntree = await empreinteTexte(lignes.join("\n"));
  const dossier = await scellerDossier("adresses-controlees", [
    { etape: "empreinte de la liste fournie", empreinte_entree: empreinteEntree, lignes: lignes.length },
    { etape: "contrôle", valides: resultat.valides, invalides: resultat.invalides, doublons: resultat.doublons },
  ]);
  return { resultat, dossier, empreinte_entree: empreinteEntree };
}

// ---------------------------------------------------------------- 6. accès des robots d'IA (robots.txt)
export const ROBOTS_IA = ["GPTBot", "ChatGPT-User", "OAI-SearchBot", "ClaudeBot", "Claude-User", "anthropic-ai",
  "Google-Extended", "Googlebot", "Bingbot", "CCBot", "PerplexityBot", "Bytespider", "Applebot-Extended",
  "meta-externalagent", "Amazonbot", "cohere-ai", "DuckAssistBot", "MistralAI-User"];

export async function accesRobots(texte, chemin = "/") {
  const parsed = parseRobots(texte);
  const lignes = ROBOTS_IA.map((token) => {
    const v = verdictFor(parsed, token.toLowerCase(), chemin || "/");
    return { robot: token, autorise: v.allowed, groupe: v.matched_group, regle: v.rule || null };
  });
  const resultat = {
    chemin: chemin || "/",
    groupes: parsed.groups.length,
    robots_autorises: lignes.filter((l) => l.autorise).length,
    robots_bloques: lignes.filter((l) => !l.autorise).length,
    verdicts: lignes,
    sitemaps: parsed.sitemaps,
  };
  const empreinteEntree = await empreinteTexte(texte);
  const dossier = await scellerDossier("acces-robots", [
    { etape: "empreinte du robots.txt fourni", empreinte_entree: empreinteEntree },
    { etape: "verdicts", chemin: resultat.chemin, autorises: resultat.robots_autorises, bloques: resultat.robots_bloques },
  ]);
  return { resultat, dossier, empreinte_entree: empreinteEntree };
}

// ---------------------------------------------------------------- 7. autonomie de trésorerie exacte
export async function autonomieTresorerie(entree) {
  const txt = (v) => String(v ?? "").trim().replace(/\s/g, "").replace(",", ".");
  const solde = parseUsdc(txt(entree.solde));
  const dep = txt(entree.depenses) ? parseUsdc(txt(entree.depenses)) : null;
  const reserve = txt(entree.reserve) ? parseUsdc(txt(entree.reserve)) : 0n;
  const obligations = String(entree.obligations || "").split(/\r?\n/).map((l) => l.trim()).filter(Boolean)
    .map((l, i) => { const [lib, m] = l.split(/[;\t]/).map((s) => s.trim()); if (m === undefined) throw new Error("Engagement ligne " + (i + 1) + " : « libellé;montant » attendu."); return { id: "o" + (i + 1), label: lib || "engagement", remainingMicro: parseUsdc(txt(m)), status: "open" }; });
  const base = { confirmedMicro: solde, reserveMicro: reserve, monthlyBurnMicro: dep, obligations, snapshotState: "complete" };
  const r = computeRunway(base);
  const stress = computeStressRunway(base, { burnIncreasePercent: 25 });
  const jours = (d) => (d === null ? null : formatDaysTenths(d));
  const resultat = {
    solde: formatUsdc(r.confirmedMicro),
    engagements_ouverts: formatUsdc(r.obligationsMicro),
    reserve: formatUsdc(r.reserveMicro),
    disponible: formatUsdc(r.availableMicro),
    deficit: formatUsdc(r.deficitMicro),
    autonomie: jours(r.runwayDaysTenths),
    autonomie_si_depenses_plus_25: jours(stress.runwayDaysTenths),
    convention: "Un mois modélisé = 30 jours ; montants exacts au millionième, sans virgule flottante.",
  };
  const empreinteEntree = await empreinteTexte(canonicalize({ s: solde.toString(), d: dep === null ? null : dep.toString(), r: reserve.toString(), o: obligations.map((o) => o.remainingMicro.toString()) }));
  const dossier = await scellerDossier("autonomie-tresorerie", [
    { etape: "empreinte des montants fournis", empreinte_entree: empreinteEntree },
    { etape: "calcul exact", disponible: r.availableMicro.toString(), autonomie_dixiemes: r.runwayDaysTenths === null ? null : r.runwayDaysTenths.toString() },
  ]);
  return { resultat, dossier, empreinte_entree: empreinteEntree };
}

// ---------------------------------------------------------------- 8. nuage de points 3D vers fichier 3D (.glb)
export async function nuageVersGlb(texte) {
  const rows = parseCsv(texte);
  const positions = [], colors = [];
  rows.forEach((r) => {
    const n = r.map((c) => Number(String(c).trim().replace(",", ".")));
    if (n.length >= 3 && n.slice(0, 3).every(Number.isFinite) && String(r[0]).trim() !== "") {
      positions.push(n[0], n[1], n[2]);
      if (n.length >= 6 && n.slice(3, 6).every(Number.isFinite)) colors.push(...n.slice(3, 6).map((c) => (c > 1 ? c / 255 : c)));
      else colors.push(0.55, 0.75, 1);
    }
  });
  const count = positions.length / 3;
  if (!count) throw new Error("Aucun point lisible : attendu x, y, z (et éventuellement r, g, b) par ligne.");
  const { bytes, stats } = exportGaussianSplattingGlb({ count, positions, colors });
  const v = validerGlb(bytes);
  const empreinteEntree = await empreinteTexte(texte);
  const empreinteFichier = await empreinteOctets(bytes);
  const resultat = { points: count, octets: bytes.byteLength, validation: v, empreinte_fichier: empreinteFichier,
    format: "glTF binaire 2.0 avec KHR_gaussian_splatting, lisible aussi comme nuage de points coloré" };
  const dossier = await scellerDossier("nuage-3d", [
    { etape: "empreinte des points fournis", empreinte_entree: empreinteEntree, points: count },
    { etape: "fichier produit", empreinte_fichier: empreinteFichier, octets: bytes.byteLength },
  ]);
  return { resultat, dossier, fichier: bytes, empreinte_entree: empreinteEntree };
}

// ---------------------------------------------------------------- 9. vérification d'un dossier ou d'un journal chaîné
export async function verifierTexte(texte) {
  let obj;
  try { obj = JSON.parse(texte); } catch { throw new Error("JSON illisible."); }
  const dossier = Array.isArray(obj) ? { chaine: obj, sceau: obj.at(-1)?.hash } : obj;
  const v = await verifierDossier(dossier);
  return { resultat: { valide: v.ok, maillons: dossier.chaine?.length ?? 0, sceau_recalcule: v.sceau, erreurs: v.errors,
    recette: dossier.recette || null } };
}

export const RECETTES = {
  "releve-controle": (e) => releveControle(e.texte),
  "courbe-ajustee": (e) => courbeAjustee(e.texte, { degreMax: e.degreMax }),
  "formule-verifiee": (e) => formuleVerifiee(e.formule, e.texte),
  "certificat-lu": (e) => certificatLu(e.texte, e.maintenant || null),
  "adresses-controlees": (e) => adressesControlees(e.texte),
  "acces-robots": (e) => accesRobots(e.texte, e.chemin),
  "autonomie-tresorerie": (e) => autonomieTresorerie(e),
  "nuage-3d": (e) => nuageVersGlb(e.texte),
  "verifier-dossier": (e) => verifierTexte(e.texte),
};
