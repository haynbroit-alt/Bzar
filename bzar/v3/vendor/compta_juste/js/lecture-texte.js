// @ts-check
/**
 * Compta Juste — lecture SUR L'APPAREIL du texte d'une pièce (PDF avec texte) ou d'un relevé CSV.
 * Règles locales uniquement : aucun envoi, aucune IA. Montants en centimes (entiers).
 * Types : facture_emise, facture_recue, devis, ticket, releve, urssaf, impot, inconnu.
 */
import { MOTS_ARNAQUE } from "./pays/fr.js";
const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const sansAccent = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
export const chiffres = (s) => (s || "").replace(/\D/g, "");
/** Nom comparable : majuscules, sans accents ni forme juridique. */
export function nomCle(s) {
  return sansAccent(String(s || "")).toUpperCase().replace(/\b(SAS|SARL|SA|EURL|SASU|EI|SNC|SCI|M|MME|MR)\b\.?/g, " ").replace(/[^A-Z0-9 ]/g, " ").replace(/\s+/g, " ").trim();
}
const RE_MONTANT = /(?<![\d,.])[+-]?\s?\d{1,3}(?:[ \u00a0\u202f]\d{3})*,\d{2}(?![\d])|(?<![\d,.])[+-]?\s?\d{1,3}(?:\.\d{3})+,\d{2}(?![\d])|(?<![\d,.])[+-]?\s?\d{1,3}(?:[ \u00a0]\d{3})+\.\d{2}(?![\d])|(?<![\d,.])[+-]?\d+\.\d{2}(?![\d])/g;
/** « 1 234,56 », « -45,60 », « 1234.56 » → centimes. */
export function centimes(s) {
  let t = String(s).replace(/[\s\u00a0\u202f€]|EUR/g, "");
  if (/^[+-]?\d{1,3}(?:\.\d{3})+,\d{1,2}$/.test(t)) t = t.replace(/\./g, ""); // 1.234,56
  const neg = t.startsWith("-"); const u = t.replace(/^[+-]/, "");
  const m = u.match(/^(\d+)(?:[.,](\d{1,2}))?$/); if (!m) return null;
  const c = Number(m[1]) * 100 + Number((m[2] || "0").padEnd(2, "0"));
  return neg ? -c : c;
}
const RE_DATE_NUM = /\b\d{1,2}[\/.]\d{1,2}[\/.]\d{2,4}\b|\b\d{4}-\d{2}-\d{2}\b/g;
const RE_ENTIER_EUR = /(?<![\d,.])([+-]?(?:\d{1,3}(?:[ .\u00a0\u202f]\d{3})+|\d+))\s?(?:€|EUR\b|euros?\b)/gi;
export function montants(ligne) {
  const l = String(ligne).replace(RE_DATE_NUM, " ");
  const avec = [...l.matchAll(RE_MONTANT)].map((m) => ({ i: m.index || 0, c: centimes(m[0]) }));
  const sans = [...l.replace(RE_MONTANT, (x) => " ".repeat(x.length)).matchAll(RE_ENTIER_EUR)].map((m) => ({ i: m.index || 0, c: centimes(m[1].replace(/[ .\u00a0\u202f]/g, "")) }));
  return [...avec, ...sans].sort((a, b) => a.i - b.i).map((x) => x.c).filter((x) => x !== null);
}
const pad = (n) => String(n).padStart(2, "0");
/** Toutes les dates d'une ligne, au format AAAA-MM-JJ. */
export function dates(ligne) {
  const out = []; const l = ligne.toLowerCase();
  for (const m of l.matchAll(/\b(\d{1,2})[\/.](\d{1,2})[\/.](\d{4}|\d{2})(?![\d\/]|\.\d)/g)) out.push(`${m[3].length === 2 ? "20" + m[3] : m[3]}-${pad(m[2])}-${pad(m[1])}`);
  for (const m of l.matchAll(/\b(\d{4})-(\d{2})-(\d{2})\b/g)) out.push(`${m[1]}-${m[2]}-${m[3]}`);
  for (const m of l.matchAll(/\b(\d{1,2})(?:er)?\s+(janv\.?|janvier|févr\.?|fevr\.?|février|fevrier|mars|avr\.?|avril|mai|juin|juil\.?|juillet|août|aout|sept\.?|septembre|oct\.?|octobre|nov\.?|novembre|déc\.?|dec\.?|décembre|decembre)\s+(\d{4})\b/g)) {
    const k = moisNo(m[2]); if (k > 0) out.push(`${m[3]}-${pad(k)}-${pad(m[1])}`);
  }
  return out.filter(valideDate);
}
/** Numéro du mois (1-12) d'un nom complet ou abrégé (« janv. », « sept »). */
export function moisNo(s) { const t = sansAccent(String(s).toLowerCase().replace(/\.$/, "")); const k = MOIS.findIndex((x) => sansAccent(x).startsWith(t) && t.length >= 3); return k + 1; }
function valideDate(d) { const [a, m, j] = d.split("-").map(Number); const x = new Date(Date.UTC(a, m - 1, j)); return a > 1990 && a < 2100 && x.getUTCMonth() === m - 1 && x.getUTCDate() === j; }
/** Valeur sur la ligne d'un libellé (ou la suivante). */
function apres(lignes, re, extraire) {
  for (let i = 0; i < lignes.length; i++) {
    if (!re.test(lignes[i])) continue;
    const reste = lignes[i].replace(re, "§").split("§").slice(1).join(" ");
    const v = extraire(reste); if (v !== null && v !== undefined) return v;
    if (lignes[i + 1]) { const w = extraire(lignes[i + 1]); if (w !== null && w !== undefined) return w; }
  }
  return null;
}
const dernierMontant = (s) => { const m = montants(s); return m.length ? m[m.length - 1] : null; };
const premiereDate = (s) => dates(s)[0] || null;
const RE_TOTAL = [/net\s+à\s+payer/i, /total\s+à\s+payer/i, /somme\s+à\s+r[ée]gler/i, /montant\s+à\s+r[ée]gler/i, /total\s+net/i, /montant\s+d[uû](?![a-z])/i, /reste\s+à\s+payer/i, /montant\s+total(\s+ttc)?/i, /total\s+ttc/i, /montant\s+ttc/i, /^\s*total\s+eur\b/i,
  /(?<!sous-)\btotal\b(?!\s*h\.?t)(?!\s*hors)/i, /^\s*montant\b(?!\s+h\.?t)/i, /^\s*(?:à|a)\s+payer\b/i];
function total(lignes) { for (const re of RE_TOTAL) { const v = apres(lignes, re, dernierMontant); if (v !== null) return v; } return null; }
function siren(texte) {
  const m = texte.match(/\b(?:SIRE[NT])\s*(?:client\s*)?:?\s*((?:\d[ \u00a0]?){9}(?:(?:\d[ \u00a0]?){5})?)/i);
  return m ? chiffres(m[1]).slice(0, 9) : null;
}
function iban(texte) { const m = texte.match(/\bIBAN\s*:?\s*([A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,3})?)(?![A-Z0-9])/); return m ? m[1].replace(/\s+/g, " ").trim() : null; }
const VAL = "([A-Z0-9][A-Z0-9\\-\\/]*\\d[A-Z0-9\\-\\/]*)";
function numeroPiece(lignes, mot) {
  const t = lignes.join("\n").replace(/[ \t]+/g, " ");
  const surs = [new RegExp(`${mot}(?: [a-zé]+)? ?n[°o] ?:? ?${VAL}`, "i"), new RegExp(`(?<!(?:devis|commande|client|tva|siren|siret|contrat) )(?:num[ée]ro|n°) (?:de )?(?:${mot} )?:? ?${VAL}`, "i"), new RegExp(`${mot} num[ée]ro ${VAL}`, "i"),
    new RegExp(`^${mot} ${VAL}(?: |$)`, "im"), new RegExp(`\\br[ée]f(?:[ée]rence)?\\.? ?(?:de (?:la )?${mot} ?)?: ?${VAL}`, "i")];
  for (const p of surs) { const m = t.match(p); if (m) return m[1]; }
  const pats = [new RegExp(`(?:^| )${mot.toUpperCase()} ${VAL}(?: |$)`, "m"), /^ ?([A-Z]{2,6}-\d{4}-\d{2,5}) [—-]/m];
  for (const p of pats) { const m = t.match(p); if (m) return m[1]; }
  return null;
}
/** Type de la pièce d'après ses mots. @param {string} texte @param {{siren?:string}} profil */
export function typeDe(texte, profil = {}) {
  const t = sansAccent(texte.toLowerCase()); const debut = t.split("\n").slice(0, 10).join("\n");
  if (/releve de compte|releve bancaire|extrait de compte/.test(debut)) return "releve"; // avant Urssaf : un relevé contient souvent « PRLV URSSAF »
  if (/\burssaf\b/.test(debut)) return "urssaf";
  if (/avis d'impot|cotisation fonciere des entreprises|impot sur le revenu/.test(debut)) return "impot";
  if (/\bdevis\b/.test(debut) && !/\bfacture\b/.test(debut)) return "devis";
  const sansMot = /\b[a-z]{2,6}-\d{4}-\d{2,5}\b/.test(debut) && /\bclient\b/.test(t) && /\btotal\b/.test(t) && !/\bdevis\b/.test(debut);
  if (/\bfacture\b/.test(debut) || sansMot) { const s = chiffres(profil.siren || ""); return estEmise(texte, s, profil.nom) ? "facture_emise" : "facture_recue"; }
  if (/ticket|merci de votre (visite|achat)|total eur\b|sans contact|\bcaisse\b/.test(debut)) return "ticket";
  return "inconnu";
}
/** Une facture est « émise » si le SIREN de l'utilisateur figure dans l'en-tête (pas seulement comme client). */
function estEmise(texte, s, nom) {
  const l = texte.split("\n").slice(0, 8);
  if (s && l.some((x) => chiffres(x).includes(s) && !/client/i.test(x))) return true;
  const n = nomCle(nom || ""); return !!n && n.length > 3 && l.slice(0, 3).some((x) => nomCle(x).includes(n) && !/client|factur[ée]e?\s+à|destinataire|adress[ée]e?\s+à|pour\s*:/i.test(x));
}
const lignesDe = (texte) => texte.split("\n").map((l) => l.replace(/\s+$/, "")).filter((l) => l.trim());
function apresLibelle(lignes, re) {
  for (let i = 0; i < lignes.length; i++) {
    const m = lignes[i].match(re); if (!m) continue;
    const reste = lignes[i].slice(m.index + m[0].length).replace(/^\s*:?\s*/, "").split(/\s{3,}/)[0].trim();
    if (reste) return reste;
    if (lignes[i + 1]) {
      // le libellé peut être dans une colonne : prendre le morceau de la ligne suivante le plus proche horizontalement
      const col = m.index; const suiv = lignes[i + 1]; const morceaux = [...suiv.matchAll(/\S+(?: \S+)*/g)];
      const best = morceaux.sort((a, b) => Math.abs((a.index || 0) - col) - Math.abs((b.index || 0) - col))[0];
      if (best) return best[0].trim();
    }
  }
  return null;
}
/** Libellés connus des tableaux « en-tête au-dessus, valeur en dessous » ou « libellé … valeur » → ligne canonique « Libellé : valeur ». */
const CANON = [[/^(?:n°|num[ée]ro|n° (?:de )?facture|n° devis|n° de devis|facture n°)$/i, "Numéro"], [/^date(?: de (?:la )?facture| d'émission)?$/i, "Date"], [/^(?:date d')?[ée]ch[ée]ance$/i, "Échéance"],
  [/^client$/i, "Client"], [/^(?:montant dû|montant à payer|net à payer|à payer|somme à payer)$/i, "Montant à payer"], [/^date limite(?: de paiement)?$/i, "Date limite de paiement"],
  [/^(?:ca|chiffre d'affaires)(?: déclaré)?$/i, "Chiffre d'affaires"], [/^cotisations?(?: dues)?$/i, "Montant des cotisations"]];
const canon = (s) => { const t = s.trim().replace(/\s*:$/, ""); for (const [re, c] of CANON) if (re.test(t)) return c; return null; };
/** @param {{str:string,x:number,fin:number}[][]} rows */
export function paires(rows) {
  const out = [];
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i]; const labs = r.map((c) => canon(c.str));
    if (labs.filter(Boolean).length >= 2 && rows[i + 1]) { // en-têtes → valeurs de la ligne suivante, par centre le plus proche
      const heads = r.map((c, k) => ({ c, lab: labs[k], m: (c.x + c.fin) / 2 }));
      for (const v of rows[i + 1]) { const mv = (v.x + v.fin) / 2; const h = heads.reduce((a, b) => (Math.abs(b.m - mv) < Math.abs(a.m - mv) ? b : a)); if (h.lab) out.push(`${h.lab} : ${v.str}`); }
      continue;
    }
    for (let k = 0; k < r.length - 1; k++) if (labs[k] && !labs[k + 1] && r[k + 1].x - r[k].fin > 15) out.push(`${labs[k]} : ${r[k + 1].str}`); // libellé … valeur sur la même ligne
  }
  return out;
}
/** Lit une page de texte (PDF) et rend une pièce. @param {string} texte @param {{siren?:string, nom?:string}} profil @param {{str:string,x:number,fin:number}[][]} [rows] */
export function lirePiece(texte, profil = {}, rows = []) {
  const type = typeDe(texte, profil); const L0 = lignesDe(texte); const L = [...paires(rows || []), ...L0]; const T = L.join("\n");
  const p = { type, lu: "appareil" };
  if (type === "facture_emise" || type === "facture_recue") {
    p.numero = numeroPiece(L, "facture");
    p.date = apres(L, /date\s+d'[ée]mission|date\s+de\s+facturation|date(?:\s+de\s+(?:la\s+)?facture)?\s*:|[ée]mise?\s+le|[ée]tablie?\s+le|facture\s+(?:n°\s*)?\S+\s+du\b|,\s*le\s+(?=\d)/i, premiereDate)
      || (T.match(/^\s*[A-Z]{2,6}-\d{4}-\d{2,5}\s+[—-]\s+(\d{4}-\d{2}-\d{2})/m) || [])[1] || null;
    p.echeance = apres(L, /date\s+d'[ée]ch[ée]ance|[ée]ch[ée]ance|r[ée]gler\s+avant|à\s+payer\s+avant|au\s+plus\s+tard\s+le|date\s+limite\s+de\s+paiement|date\s+de\s+r[èe]glement|payable\s+(?:avant|le)/i, (x) => dates(x).slice(-1)[0] || null);
    p.total = total(L);
    p.total_ht = apres(L, /(?:sous-)?total\s+h\.?t\.?|montant\s+h\.?t\.?\b|total\s+hors\s+taxes/i, dernierMontant);
    p.tva = L.filter((l) => /^\s*(?:dont\s+)?tva\b|\btva\s*(?:à\s*)?\(?\d/i.test(l) && !/non\s+applicable|n°|intracom/i.test(l)).map(dernierMontant).find((x) => x !== null) || 0;
    if (type === "facture_emise") {
      p.client = apresLibelle(L, /factur[ée]e?\s+à|adress[ée]e?\s+à|à\s+l'attention\s+de|destinataire|\bclient\b(?!\s+pro)|^\s*pour\s*:/i);
      const moi = chiffres(profil.siren || "");
      const sc = T.match(/SIREN\s+client\s*:?\s*([\d ]{9,11})/i) || [...T.matchAll(/(?:n°\s*)?SIRE[NT]\s*:?\s*((?:\d ?){9})/gi)].find((m) => chiffres(m[1]) !== moi);
      p.client_siren = sc ? chiffres(sc[1]).slice(0, 9) : null;
      p.client_pro = !!p.client_siren || /\b(SAS|SARL|SA|EURL|SASU|SCI|SNC|CABINET|AGENCE|SOCI[EÉ]T[EÉ])\b/i.test(p.client || "");
      p.mentions = { numero: !!p.numero, date: !!p.date, siren: !!chiffres(profil.siren || "") && chiffres(T).includes(chiffres(profil.siren || "")), ei: /\bEI\b|entrepreneur\s+individuel/i.test(T),
        client: !!p.client, designation: /désignation|designation|description|prestation|libell[ée]|quantit[ée]|\d+\s*[x×]\s*\S/i.test(T) || L.some((l) => montants(l).length && /[a-zà-ÿ]{3,}\s+[a-zà-ÿ]{3,}/i.test(l) && !/total|tva|montant|net|somme|reste|sous|p[ée]nalit|indemnit/i.test(l)), total: p.total !== null, tva293b: /293\s?B/i.test(T),
        echeance: !!p.echeance, penalites: /p[ée]nalit|int[ée]r[êe]ts?\s+de\s+retard/i.test(T), indemnite40: /indemnit[ée]\s+forfaitaire|40\s?(?:€|euros)/i.test(T) };
    } else {
      p.fournisseur = L0[0].trim();
      const tl = sansAccent(T.toLowerCase()); p.mots_suspects = MOTS_ARNAQUE.filter((m) => tl.includes(sansAccent(m)));
      p.siren = siren(T); p.iban = iban(T);
      const dv = T.match(/devis\s+n°\s*:?\s*([A-Z0-9][A-Z0-9\-\/]+)/i) || T.match(/r[ée]f\.?\s*(?:du\s+)?devis\s*:?\s*([A-Z0-9][A-Z0-9\-\/]+)/i); p.devis_ref = dv ? dv[1] : null;
      p.mode = /prélèvement|prelevement/i.test(T) ? "prelevement" : /carte|\bCB\b/i.test(T) ? "carte" : /virement/i.test(T) ? "virement" : /espèces|especes/i.test(T) ? "especes" : null;
    }
  } else if (type === "devis") {
    p.numero = numeroPiece(L, "devis"); p.date = apres(L, /date\s*:|[ée]tabli\s+le/i, premiereDate) || L.map(premiereDate).find(Boolean) || null; p.total = total(L);
    const de = apresLibelle(L, /^\s*de\s*:|[ée]metteur/i); p.emetteur = (de || L0[0]).replace(/\s+—\s+EI$/, "").trim();
    p.sens = estEmise(T, chiffres(profil.siren || ""), profil.nom) ? "emis" : "recu";
  } else if (type === "ticket") {
    p.commercant = L0[0].trim(); p.date = L.map(premiereDate).find(Boolean) || null; p.total = total(L);
    p.mode = /\bCB\b|carte/i.test(T) ? "carte" : /espèces|especes/i.test(T) ? "especes" : null;
  } else if (type === "urssaf") {
    const per = T.match(/période[^:\n]*:\s*(janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre)\s+(\d{4})/i);
    const tri = T.match(/(\d)\s*(?:e|er|ème)\s+trimestre\s+(\d{4})/i);
    const num = T.match(/(?:période|mois)[^:\n]*:\s*(\d{2})\/(\d{4})/i) || (() => { const x = T.match(/période[^:\n]*:\s*du\s+\d{1,2}\/(\d{2})\/(\d{4})/i); return x; })();
    p.periode = per ? `${per[2]}-${pad(moisNo(per[1]))}` : num ? `${num[2]}-${num[1]}` : tri ? `${tri[2]}-T${tri[1]}` : null;
    p.ca = apres(L, /chiffre\s+d'affaires|recettes\s+déclarées/i, dernierMontant);
    p.cotisations = apres(L, /montant\s+des\s+cotisations|cotisations\s+dues|cotisations\s+et\s+contributions|total\s+des\s+cotisations|montant\s+à\s+payer/i, dernierMontant);
    p.prelevement = apres(L, /prélèvement|prélev[ée]|date\s+de\s+paiement|date\s+d'exigibilité/i, premiereDate);
  } else if (type === "impot") {
    p.impot = /cotisation\s+foncière/i.test(T) ? "cfe" : /impôt\s+sur\s+le\s+revenu/i.test(T) ? "ir" : "autre";
    const a = T.match(/avis\s+d'impôt\s+(\d{4})/i) || T.match(/\bCFE\s+(20\d{2})/) || T.match(/(?:cotisation\s+foncière\s+des\s+entreprises|impôt\s+sur\s+le\s+revenu)\s+(20\d{2})/i); p.annee = a ? Number(a[1]) : null;
    p.montant = apres(L, /montant\s+à\s+payer|reste\s+à\s+payer|somme\s+à\s+payer|total\s+à\s+payer|montant\s+de\s+(?:votre|l')\s*imp[ôo]t/i, dernierMontant);
    p.date_limite = apres(L, /date\s+limite\s+de\s+paiement|au\s+plus\s+tard\s+le|à\s+payer\s+avant/i, premiereDate);
  }
  return p;
}

/** Relevé bancaire PDF : lignes avec position des cases. Montant signé, ou colonnes Débit / Crédit. */
export function lireReleve(rows) {
  let colD = null, colC = null; const mvts = [];
  const an = (rows.slice(0, 8).map((r) => r.map((c) => c.str).join(" ").match(/\b(20\d{2})\b/)).find(Boolean) || [])[1];
  for (const r of rows) {
    const txt = r.map((c) => c.str).join(" ");
    if (/d[ée]bit/i.test(txt) && /cr[ée]dit/i.test(txt)) { for (const c of r) { if (/d[ée]bit/i.test(c.str)) colD = c.fin; if (/cr[ée]dit/i.test(c.str)) colC = c.fin; } continue; }
    const jm = an && (r[0]?.str || "").trim().match(/^(\d{1,2})[\/.](\d{1,2})$/);
    const d = dates(r[0]?.str || "")[0] || (jm ? `${an}-${pad(jm[2])}-${pad(jm[1])}` : null); if (!d || r.length < 2 || (jm && !valideDate(d))) continue;
    const dern = r[r.length - 1]; const m = centimes(dern.str.replace(/^\+/, "")); if (m === null) continue;
    let k = 1; while (k < r.length - 1 && /^\d{1,2}[\/.]\d{1,2}(?:[\/.]\d{2,4})?$/.test(r[k].str.trim())) k++; // date de valeur
    const libelle = r.slice(k, -1).map((c) => c.str).join(" ").trim();
    let montant = m;
    if (colD !== null && colC !== null && !/^[+-]/.test(dern.str)) montant = Math.abs(dern.fin - colD) < Math.abs(dern.fin - colC) ? -Math.abs(m) : Math.abs(m);
    mvts.push({ date: d, libelle, montant });
  }
  return mvts;
}
/** Relevé CSV (; ou ,) : colonnes Date, Libellé/Description, Montant ou Débit + Crédit. */
export function lireCsv(texte) {
  const lignes = texte.replace(/^\uFEFF/, "").split(/\r?\n/).filter((l) => l.trim());
  if (!lignes.length) return [];
  const sep = (lignes[0].match(/;/g) || []).length >= (lignes[0].match(/,/g) || []).length ? ";" : ",";
  const decoupe = (l) => { const out = []; let cur = "", q = false; for (const ch of l) { if (ch === '"') q = !q; else if (ch === sep && !q) { out.push(cur); cur = ""; } else cur += ch; } out.push(cur); return out.map((x) => x.trim()); };
  const tete = decoupe(lignes[0]).map((h) => sansAccent(h.toLowerCase()));
  const iD = tete.findIndex((h) => /^date/.test(h)), iL = [/libelle|description|label/, /operation|nature/].map((re) => tete.findIndex((h) => re.test(h) && !/^date/.test(h))).find((i) => i >= 0) ?? -1;
  const iM = tete.findIndex((h) => /^montant|^amount/.test(h)), iDe = tete.findIndex((h) => /^debit/.test(h)), iCr = tete.findIndex((h) => /^credit/.test(h));
  if (iD < 0 || iL < 0 || (iM < 0 && (iDe < 0 || iCr < 0))) return [];
  const num = (s) => (s ? centimes(s.replace(/\s/g, "")) : null);
  return lignes.slice(1).map(decoupe).map((c) => {
    const d = dates(c[iD] || "")[0]; if (!d) return null;
    let m = iM >= 0 ? num(c[iM]) : null;
    if (iM < 0) { const de = num(c[iDe]), cr = num(c[iCr]); m = de ? -Math.abs(de) : cr ? Math.abs(cr) : null; }
    return m === null ? null : { date: d, libelle: c[iL], montant: m };
  }).filter(Boolean);
}
