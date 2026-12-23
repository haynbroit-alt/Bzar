// @ts-check
/**
 * Compta Juste — MOTEUR DE CALCUL (déterministe, testé). L'IA ne calcule jamais rien : elle ne fait que lire.
 * Entiers uniquement (centimes ; taux en points de base, 1 % = 100). Aucune donnée ne quitte l'appareil.
 */
import { ACTIVITES, SEUILS, echeanceUrssaf } from "./pays/fr.js";
import { nomCle } from "./lecture-texte.js";

/** Arrondi au plus proche (demi vers l'extérieur) de n / d, entiers. */
export function arrondi(n, d) { const s = n < 0 ? -1 : 1; const a = Math.abs(n); return s * Math.floor((2 * a + d) / (2 * d)); }
export const jour = (iso) => Math.round(Date.parse(iso + "T00:00:00Z") / 86400000);
export const isoDe = (j) => new Date(j * 86400000).toISOString().slice(0, 10);
export const ajoutJours = (iso, n) => isoDe(jour(iso) + n);

/** Cotisations d'un chiffre d'affaires (centimes) pour une activité. */
export function cotisations(ca, activite, vl = false) {
  const a = ACTIVITES[activite] || ACTIVITES.service_bic;
  const social = arrondi(ca * a.taux, 10000), lib = vl ? arrondi(ca * a.vl, 10000) : 0, cfp = arrondi(ca * a.cfp, 10000);
  return { social, vl: lib, cfp, total: social + lib };
}

/** Montant qui doit sortir (ou entrer) en banque pour une pièce. */
function attendu(p) {
  if (p.type === "facture_emise") return { sens: 1, montant: p.total, date: p.date, fin: 200 };
  if (p.type === "facture_recue" || p.type === "ticket") return { sens: -1, montant: p.total, date: p.date, fin: 150 };
  if (p.type === "urssaf") return { sens: -1, montant: p.cotisations, date: p.prelevement ? ajoutJours(p.prelevement, -12) : null, fin: 25 };
  if (p.type === "impot") return { sens: -1, montant: p.montant, date: p.date_limite ? ajoutJours(p.date_limite, -60) : null, fin: 90 };
  if (p.type === "saisie") return { sens: p.sens, montant: p.montant, date: p.date, fin: 45 };
  return null;
}
const nombreDans = (lib, num) => !!num && lib.toUpperCase().replace(/\s/g, "").includes(String(num).toUpperCase().replace(/\s/g, ""));
const GENERIQUES = new Set(["SEPA", "PRLV", "VIREMENT", "CARTE", "FACTURE"]);
const motsCles = (s) => nomCle(s).split(" ").filter((w) => w.length >= 4 && !GENERIQUES.has(w));
/**
 * Rapprochement banque ↔ pièces : même montant, bon sens, date plausible ; bonus si le libellé cite le numéro ou le nom.
 * Glouton sur le meilleur score : chaque mouvement et chaque pièce servent au plus une fois.
 * @returns {{parMvt: Map<string,string>, parPiece: Map<string,string>}}
 */
export function rapprocher(pieces, mouvements) {
  const cands = [];
  for (const p of pieces) {
    const a = attendu(p); if (!a || !a.montant || !a.date) continue;
    const mots = motsCles(p.client || p.fournisseur || p.commercant || (p.type === "urssaf" ? "URSSAF" : p.type === "impot" ? "IMPOT DGFIP" : p.libelle || ""));
    for (const m of mouvements) {
      if (Math.sign(m.montant) !== a.sens || Math.abs(m.montant) !== a.montant) continue;
      const ecart = jour(m.date) - jour(a.date); if (ecart < -5 || ecart > a.fin) continue;
      const lib = nomCle(m.libelle);
      let score = 1000 - (ecart >= 0 ? ecart : 50 * -ecart);
      if (nombreDans(m.libelle, p.numero)) score += 600;
      score += 150 * Math.min(3, mots.filter((w) => lib.includes(w)).length);
      if (p.type === "urssaf" && /URSSAF/.test(lib)) score += 300;
      cands.push({ score, p: p.id, m: m.id });
    }
  }
  cands.sort((x, y) => y.score - x.score || (x.p < y.p ? -1 : 1) || (x.m < y.m ? -1 : 1));
  const parMvt = new Map(), parPiece = new Map();
  for (const c of cands) if (!parMvt.has(c.m) && !parPiece.has(c.p)) { parMvt.set(c.m, c.p); parPiece.set(c.p, c.m); }
  return { parMvt, parPiece };
}
const modeDe = (lib) => (/^\s*(VIR|VIREMENT)/i.test(lib) ? "virement" : /^\s*CB\b|CARTE/i.test(lib) ? "carte" : /^\s*(CHQ|CHEQUE|REM CHQ)/i.test(lib) ? "chèque" : /^\s*PRLV/i.test(lib) ? "prélèvement" : /ESPECES|ESP\b/i.test(lib) ? "espèces" : "banque");

/**
 * Livre des recettes et registre des achats, à partir des pièces, des mouvements et des saisies du jour le jour.
 * @param {{pieces:any[], mouvements:any[], saisies:any[], confirmations?:Record<string,string>}} d
 */
export function livres(d) {
  const saisies = (d.saisies || []).map((s) => ({ ...s, type: "saisie", sens: s.sens }));
  const tout = [...d.pieces, ...saisies];
  const R = rapprocher(tout, d.mouvements);
  const mv = new Map(d.mouvements.map((m) => [m.id, m]));
  const recettes = [], achats = [];
  for (const p of tout) {
    const mid = R.parPiece.get(p.id); const m = mid ? mv.get(mid) : null;
    if (p.type === "facture_emise" && m) recettes.push({ date: m.date, contrepartie: p.client || "", ref: p.numero || p.nom, mode: modeDe(m.libelle), montant: m.montant, ht: m.montant - (p.tva || 0), piece: p.id, mvt: m.id });
    if ((p.type === "facture_recue" || p.type === "ticket") && m) achats.push({ date: m.date, contrepartie: p.fournisseur || p.commercant || "", ref: p.numero || p.nom, mode: modeDe(m.libelle), montant: -m.montant, piece: p.id, mvt: m.id });
    if (p.type === "ticket" && !m && p.mode === "especes" && p.total) achats.push({ date: p.date, contrepartie: p.commercant || "", ref: p.nom, mode: "espèces", montant: p.total, piece: p.id, mvt: null });
    if (p.type === "saisie" && p.sens > 0) recettes.push({ date: m ? m.date : p.date, contrepartie: p.libelle || "", ref: "Saisie n° " + p.seq, mode: m ? modeDe(m.libelle) : p.mode || "", montant: p.montant, ht: p.montant, piece: p.id, mvt: m?.id || null, saisie: true });
    if (p.type === "saisie" && p.sens < 0) achats.push({ date: m ? m.date : p.date, contrepartie: p.libelle || "", ref: "Saisie n° " + p.seq, mode: m ? modeDe(m.libelle) : p.mode || "", montant: p.montant, piece: p.id, mvt: m?.id || null, saisie: true });
  }
  for (const [mid, quoi] of Object.entries(d.confirmations || {})) {
    const m = mv.get(mid); if (!m || R.parMvt.has(mid)) continue;
    if (quoi === "recette" && m.montant > 0) recettes.push({ date: m.date, contrepartie: m.libelle, ref: "Relevé bancaire", mode: modeDe(m.libelle), montant: m.montant, ht: m.montant, piece: null, mvt: mid });
    if (quoi === "achat" && m.montant < 0) achats.push({ date: m.date, contrepartie: m.libelle, ref: "Relevé bancaire", mode: modeDe(m.libelle), montant: -m.montant, piece: null, mvt: mid });
  }
  const tri = (a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : a.ref < b.ref ? -1 : 1);
  recettes.sort(tri); achats.sort(tri);
  return { recettes, achats, R };
}

/** Somme sur une période (préfixe AAAA ou AAAA-MM, ou liste de mois). */
export const somme = (liste, cle, filtre) => liste.filter(filtre).reduce((s, x) => s + x[cle], 0);
export const moisDe = (iso) => iso.slice(0, 7);
export function trimestreMois(annee, t) { return [1, 2, 3].map((k) => `${annee}-${String((t - 1) * 3 + k).padStart(2, "0")}`); }

/** Projection linéaire : date (AAAA-MM-JJ) où le CA de l'année atteindra le seuil, à ce rythme. */
export function dateDepassement(ca, seuil, aujourdhui) {
  if (ca >= seuil) return "atteint";
  if (ca <= 0) return "pas_cette_annee";
  const a = Number(aujourdhui.slice(0, 4)); const j0 = jour(`${a}-01-01`); const jours = jour(aujourdhui) - j0 + 1;
  const j = Math.ceil((seuil * jours) / ca); const d = isoDe(j0 + j - 1);
  return d.slice(0, 4) === String(a) ? d : "pas_cette_annee";
}

/** Tableau de bord : combien j'ai gagné, combien mettre de côté, seuils, chiffre Urssaf à déclarer. */
export function bilan(d, profil, aujourdhui) {
  const L = livres(d); const annee = aujourdhui.slice(0, 4);
  const act = ACTIVITES[profil.activite] || ACTIVITES.service_bic;
  const dansAnnee = (x) => x.date.slice(0, 4) === annee && x.date <= aujourdhui;
  const caHT = somme(L.recettes, "ht", dansAnnee), encaisse = somme(L.recettes, "montant", dansAnnee), depenses = somme(L.achats, "montant", dansAnnee);
  const cot = profil.type === "particulier" ? { social: 0, vl: 0, cfp: 0, total: 0 } : cotisations(caHT, profil.activite, profil.vl);
  const piecesUrssaf = new Set(d.pieces.filter((p) => p.type === "urssaf").map((p) => p.id));
  const mv = new Map(d.mouvements.map((m) => [m.id, m]));
  let urssafPaye = 0; for (const [pid, mid] of L.R.parPiece) if (piecesUrssaf.has(pid)) { const m = mv.get(mid); if (m && m.date.slice(0, 4) === annee) urssafPaye += -m.montant; }
  // période à déclarer maintenant
  const [a, m] = aujourdhui.split("-").map(Number);
  let periode, moisP, echeance;
  if (profil.periodicite === "trimestre") { const t = Math.floor((m - 1) / 3); const tp = t === 0 ? 4 : t; const ap = t === 0 ? a - 1 : a; moisP = trimestreMois(ap, tp); periode = `${tp}e trimestre ${ap}`; echeance = echeanceUrssaf("trimestre", ap, tp * 3); }
  else { const mp = m === 1 ? 12 : m - 1; const ap = m === 1 ? a - 1 : a; moisP = [`${ap}-${String(mp).padStart(2, "0")}`]; periode = moisP[0]; echeance = echeanceUrssaf("mois", ap, mp); }
  const caPeriode = somme(L.recettes, "ht", (x) => moisP.includes(moisDe(x.date)));
  const g = act.groupe; const sTva = SEUILS.tva[g], sMicro = SEUILS.micro[g];
  return {
    annee, caHT, encaisse, depenses, cotisations: cot, aMettreDeCote: cot.total, urssafPaye, resteAPayerUrssaf: Math.max(0, cot.total - urssafPaye),
    reste: caHT - depenses - cot.total,
    declaration: { periode, mois: moisP, ca: caPeriode, cotisations: cotisations(caPeriode, profil.activite, profil.vl), echeance },
    seuils: {
      tva_base: { seuil: sTva.base, ca: caHT, part: caHT / sTva.base, date: dateDepassement(caHT, sTva.base, aujourdhui) },
      tva_majore: { seuil: sTva.majore, ca: caHT, part: caHT / sTva.majore, date: dateDepassement(caHT, sTva.majore, aujourdhui) },
      micro: { seuil: sMicro, ca: caHT, part: caHT / sMicro, date: dateDepassement(caHT, sMicro, aujourdhui) },
    },
    livres: L,
  };
}
