// @ts-check
/**
 * Paie Juste v2 — moteur de calcul (fonctions pures, sans DOM, sans réseau).
 * Arithmétique exacte (fractions BigInt) ; arrondi au centime « half-up » ligne par ligne.
 * Chaque barème cite sa source officielle (voir BAREMES et /methode).
 * ESTIMATION — ce n'est pas un conseil juridique.
 */

// ---------- arithmétique exacte ----------
const gcd = (a, b) => { a = a < 0n ? -a : a; b = b < 0n ? -b : b; while (b) [a, b] = [b, a % b]; return a || 1n; };
class Fr {
  /** @param {bigint} n @param {bigint} [d] */
  constructor(n, d = 1n) { if (d < 0n) { n = -n; d = -d; } const g = gcd(n, d); this.n = n / g; this.d = d / g; }
  add(o) { return new Fr(this.n * o.d + o.n * this.d, this.d * o.d); }
  sub(o) { return new Fr(this.n * o.d - o.n * this.d, this.d * o.d); }
  mul(o) { return new Fr(this.n * o.n, this.d * o.d); }
  div(o) { return new Fr(this.n * o.d, this.d * o.n); }
  lt(o) { return this.n * o.d < o.n * this.d; }
  gt(o) { return this.n * o.d > o.n * this.d; }
  isZero() { return this.n === 0n; }
  toNumber() { return Number(this.n) / Number(this.d); }
}
const fr = (n, d = 1) => new Fr(BigInt(n), BigInt(d));
const ZERO = fr(0);
const fmin = (a, b) => (a.lt(b) ? a : b);
const fmax = (a, b) => (a.gt(b) ? a : b);
/** Nombre JS (validé, ≤ 6 décimales) → fraction exacte. @param {number|string} x */
function dec(x) {
  const s = Number(x).toFixed(6);
  const neg = s.startsWith("-");
  const [i, f] = s.replace("-", "").split(".");
  const v = new Fr(BigInt(i + f), 10n ** 6n);
  return neg ? new Fr(-v.n, v.d) : v;
}
/** Arrondi half-up (loin de zéro) au centime d'une fraction en euros → centimes (entier). @param {Fr} x */
function cents(x) {
  const y = x.mul(fr(100));
  const neg = y.n < 0n;
  const a = neg ? -y.n : y.n;
  const q = (2n * a + y.d) / (2n * y.d); // floor(|y| + 1/2)
  return Number(neg ? -q : q);
}
const eurFr = (c) => fr(c, 100);

// ---------- barèmes officiels ----------
export const DERNIER_MOIS_COUVERT = "2026-12";
export const PREMIER_MOIS_COUVERT = "2025-01";
export const BAREMES = Object.freeze({
  2026: {
    pmss: 4005, // Urssaf — Plafonds de la Sécurité sociale : 48 060 €/an, 4 005 €/mois
    smic: [["2026-01", "12.02"], ["2026-06", "12.31"], ["2026-12", "12.51"]],
  },
  2025: {
    pmss: 3925, // Urssaf : 47 100 €/an, 3 925 €/mois
    smic: [["2025-01", "11.88"]],
  },
});
export const SOURCES = Object.freeze({
  smic: "https://www.urssaf.fr/accueil/outils-documentation/taux-baremes/montant-smic.html",
  plafonds: "https://www.urssaf.fr/accueil/outils-documentation/taux-baremes/plafonds-securite-sociale.html",
  cotisations: "https://www.service-public.gouv.fr/particuliers/vosdroits/F2302",
  tauxUrssaf: "https://www.urssaf.fr/accueil/outils-documentation/taux-baremes/taux-cotisations-secteur-prive.html",
  heuresSup: "https://www.service-public.gouv.fr/particuliers/vosdroits/F2391",
  iccpCdd: "https://www.service-public.gouv.fr/particuliers/vosdroits/F24661",
  finCdd: "https://www.service-public.gouv.fr/particuliers/vosdroits/F40",
  interim: "https://www.service-public.gouv.fr/particuliers/vosdroits/F11215",
});
const MAXH_SEMAINE = 168; // 7 × 24 h
const LEGAL_MIN = 35 * 60;

/** SMIC horaire brut (métropole) pour un mois « AAAA-MM », ou null. @param {string} periode */
export function smicHoraire(periode) {
  const b = BAREMES[/** @type {2025|2026} */ (Number(periode.slice(0, 4)))];
  if (!b) return null;
  let v = null;
  for (const [d, h] of b.smic) if (periode >= d) v = h;
  return v === null ? null : Number(v);
}

// ---------- tranches hebdomadaires ----------
const MULT = { n: fr(1), hc1: fr(11, 10), hc2: fr(125, 100), hs1: fr(125, 100), hs2: fr(3, 2) };
const KEYS = /** @type {const} */ (["n", "hc1", "hc2", "hs1", "hs2"]);
const hoursToMin = (h) => cents(dec(h).div(fr(100)).mul(fr(60))) ; // minutes = round-half-up(h × 60)
/** minutes contractuelles → bornes @param {number} H */
function tranches(H) {
  /** @type {Array<[string, number, number|null]>} */
  const t = [];
  if (H < LEGAL_MIN) {
    const d1 = (2 * H + 10) / 20; // floor(H/10 + 1/2)
    const d1i = Math.floor(d1);
    const b1 = Math.min(LEGAL_MIN, H + d1i);
    t.push(["n", 0, H], ["hc1", H, b1], ["hc2", b1, LEGAL_MIN]);
  } else t.push(["n", 0, LEGAL_MIN]);
  t.push(["hs1", LEGAL_MIN, LEGAL_MIN + 480], ["hs2", LEGAL_MIN + 480, null]);
  return t;
}
/** @param {ReturnType<typeof tranches>} t @param {number} total */
function minutesDans(t, total) {
  const o = { n: 0, hc1: 0, hc2: 0, hs1: 0, hs2: 0 };
  for (const [k, a, b] of t) o[/** @type {keyof typeof o} */ (k)] = Math.max(0, (b === null ? total : Math.min(total, b)) - a);
  return o;
}

// ---------- validation ----------
/**
 * @typedef {Object} Entree
 * @property {"cdi"|"cdd"|"interim"} type
 * @property {"horaire"|"mensuel"} mode
 * @property {number} [taux] taux horaire brut (€)
 * @property {number} [mensuel] salaire mensuel brut (€)
 * @property {number} hebdo durée hebdomadaire du contrat (h)
 * @property {number[]} semaines heures travaillées, une valeur par semaine civile (h)
 * @property {string} periode AAAA-MM
 * @property {number} [primes] primes soumises à cotisations (€)
 * @property {number} [frais] indemnités de frais non soumises (€)
 * @property {boolean} [avec_fin] dernier bulletin : indemnité de fin de contrat/mission due
 * @property {boolean} [avec_iccp] CDD : congés payés non pris à indemniser
 * @property {number} [taux_fin] 10 ou 6 (%)
 * @property {boolean} [cadre] @property {boolean} [alsace] @property {number} [mutuelle] @property {number} [pas]
 * @property {boolean} [hs_exo] @property {number} [hs_exo_deja]
 */
/** @param {Partial<Entree>} e @returns {Record<string,string>} */
export function valider(e) {
  /** @type {Record<string,string>} */
  const err = {};
  const num = (v, min, max, key, label, requis = false) => {
    if (v === undefined || v === null || (typeof v === "number" && Number.isNaN(v))) { if (requis) err[key] = `${label} : valeur requise.`; return; }
    if (typeof v !== "number" || !Number.isFinite(v)) { err[key] = `${label} : nombre invalide.`; return; }
    if (v < min) err[key] = `${label} : doit être supérieur ou égal à ${min}.`;
    else if (v > max) err[key] = `${label} : valeur trop élevée (max. ${max}).`;
  };
  if (!["cdi", "cdd", "interim"].includes(/** @type {string} */ (e.type))) err.type = "Type de contrat invalide.";
  if (!["horaire", "mensuel"].includes(/** @type {string} */ (e.mode))) err.mode = "Mode de rémunération invalide.";
  if (!e.periode || !/^\d{4}-(0[1-9]|1[0-2])$/.test(e.periode)) err.periode = "Mois invalide.";
  else if (e.periode < PREMIER_MOIS_COUVERT || e.periode > DERNIER_MOIS_COUVERT)
    err.periode = `Barèmes disponibles de janvier 2025 à décembre 2026 uniquement.`;
  if (e.mode === "mensuel") {
    num(e.mensuel, 0, 1e6, "mensuel", "Salaire mensuel brut", true);
  } else num(e.taux, 0, 1000, "taux", "Taux horaire brut", true);
  num(e.hebdo, 0.5, 48, "hebdo", "Durée hebdomadaire du contrat", true);
  if (!Array.isArray(e.semaines) || e.semaines.length < 1 || e.semaines.length > 6) err.semaines = "Indiquez 1 à 6 semaines.";
  else e.semaines.forEach((h, i) => num(h, 0, MAXH_SEMAINE, "semaine" + i, `Semaine ${i + 1}`, true));
  num(e.primes ?? 0, 0, 1e6, "primes", "Primes");
  num(e.frais ?? 0, 0, 1e6, "frais", "Frais");
  num(e.mutuelle ?? 0, 0, 1e5, "mutuelle", "Mutuelle");
  num(e.pas ?? 0, 0, 100, "pas", "Taux de prélèvement à la source");
  num(e.hs_exo_deja ?? 0, 0, 1e6, "hs_exo_deja", "HS déjà exonérées");
  if (e.taux_fin !== undefined && ![6, 10].includes(e.taux_fin)) err.taux_fin = "Taux d'indemnité de fin : 6 % ou 10 %.";
  return err;
}

/** Cotisations salariales, net et impôt à partir d'un brut (centimes). Partagé par calculer() et calculerMois().
 * @param {number} brut @param {number} hs @param {number} hc @param {number} frais @param {any} e */
function cotiser(brut, hs, hc, frais, e) {
  const annee = Number(e.periode.slice(0, 4));
  const PM = fr(BAREMES[/** @type {2025|2026} */ (annee)].pmss);
  const P4 = PM.mul(fr(4)); // assiette CSG/CRDS à 98,25 % jusqu'à 4 plafonds
  const b = eurFr(brut);
  // cotisations salariales
  const t1 = fmin(b, PM);
  const t2 = fmax(ZERO, fmin(b, PM.mul(fr(8))).sub(PM));
  /** @type {Array<{cle:string,label:string,base:number,taux:string,montant:number}>} */
  const lignes = [];
  const add = (cle, label, baseFr, tauxFr, tauxTxt) => {
    const m = cents(baseFr.mul(tauxFr));
    lignes.push({ cle, label, base: cents(baseFr), taux: tauxTxt, montant: m });
    return m;
  };
  let cot = 0;
  cot += add("vp", "Vieillesse plafonnée", t1, fr(69, 1000), "6,90 %");
  cot += add("vd", "Vieillesse déplafonnée", b, fr(4, 1000), "0,40 %");
  cot += add("a1", "Retraite complémentaire Agirc-Arrco T1", t1, fr(315, 10000), "3,15 %");
  cot += add("c1", "Contribution d'équilibre générale (CEG) T1", t1, fr(86, 10000), "0,86 %");
  if (t2.gt(ZERO)) {
    cot += add("a2", "Retraite complémentaire Agirc-Arrco T2", t2, fr(864, 10000), "8,64 %");
    cot += add("c2", "CEG T2", t2, fr(108, 10000), "1,08 %");
  }
  if (b.gt(PM)) cot += add("cet", "Contribution d'équilibre technique (CET)", fmin(b, PM.mul(fr(8))), fr(14, 10000), "0,14 %");
  if (e.cadre) cot += add("apec", "APEC (cadres)", fmin(b, PM.mul(fr(4))), fr(24, 100000), "0,024 %");
  if (e.alsace) cot += add("am", "Maladie supplémentaire Alsace-Moselle", b, fr(13, 1000), "1,30 %");
  const assiette = fr(9825, 10000).mul(fmin(b, P4)).add(fmax(ZERO, b.sub(P4)));
  const csgd = add("csgd", "CSG déductible", assiette, fr(68, 1000), "6,80 %");
  const csgn = add("csgn", "CSG non déductible", assiette, fr(24, 1000), "2,40 %");
  const crds = add("crds", "CRDS", assiette, fr(5, 1000), "0,50 %");
  cot += csgd + csgn + crds;
  // réduction de cotisations salariales sur heures supplémentaires / complémentaires (F2391) : 11,31 %
  const hsBase = eurFr(hs + hc);
  const reduc = cents(hsBase.mul(fr(1131, 10000)));
  const mut = cents(dec(e.mutuelle ?? 0));
  if (reduc) lignes.push({ cle: "reduc", label: "Réduction de cotisations sur heures sup/complémentaires", base: hs + hc, taux: "−11,31 %", montant: -reduc });
  if (mut) lignes.push({ cle: "mut", label: "Mutuelle / prévoyance (part salariale saisie)", base: 0, taux: "saisie", montant: mut });
  const cotisations = cot - reduc + mut;
  const netAvantImpot = brut - cotisations;
  // exonération d'impôt des HS (approximative) : plafond 7 500 € / an (F2391)
  const hsFiscal = cents(hsBase.sub(hsBase.mul(fr(1131, 10000))).add(eurFr(reduc)).sub(hsBase.mul(fr(9825, 10000)).mul(fr(68, 1000))));
  let exo = 0;
  if (e.hs_exo) {
    const reste = Math.max(0, cents(fr(7500).sub(dec(e.hs_exo_deja ?? 0))));
    exo = Math.min(Math.max(0, hsFiscal), reste);
  }
  const netImposable = netAvantImpot + csgn + crds - exo;
  const pas = cents(eurFr(Math.max(0, netImposable)).mul(dec(e.pas ?? 0)).div(fr(100)));
  const netVerse = netAvantImpot - pas + frais;
  return { lignes, reduc, mut, cotisations, netAvantImpot, hsFiscal, exo, netImposable, pas, netVerse };
}

// ---------- calcul ----------
/**
 * @param {Entree} e
 * @returns {{ok:false, erreurs:Record<string,string>} | {ok:true, r:Resultat}}
 */
export function calculer(e) {
  const erreurs = valider(e);
  if (Object.keys(erreurs).length) return { ok: false, erreurs };
  const H = hoursToMin(e.hebdo);
  const t = tranches(H);
  // taux horaire
  let th;
  if (e.mode === "horaire") th = dec(e.taux ?? 0);
  else {
    const m = minutesDans(t, H);
    let eq = ZERO;
    for (const k of KEYS) eq = eq.add(fr(m[k], 60).mul(MULT[k]));
    th = dec(e.mensuel ?? 0).div(eq.mul(fr(52, 12)));
  }
  const tot = { n: 0, hc1: 0, hc2: 0, hs1: 0, hs2: 0 };
  const cov = { n: 0, hc1: 0, hc2: 0, hs1: 0, hs2: 0 };
  const alertes = [];
  e.semaines.forEach((h, i) => {
    const m = hoursToMin(h);
    for (const [k, v] of Object.entries(minutesDans(t, m))) tot[/** @type {keyof typeof tot} */ (k)] += v;
    if (e.mode === "mensuel") for (const [k, v] of Object.entries(minutesDans(t, Math.min(m, H)))) cov[/** @type {keyof typeof cov} */ (k)] += v;
    if (h > 48) alertes.push({ niveau: "attention", code: "max48", texte: `Semaine ${i + 1} : plus de 48 h. La durée hebdomadaire maximale est de 48 h (Code du travail L3121-20) : vérifiez la saisie.` });
    if (H < LEGAL_MIN && h * 60 > H + H / 3 && h * 60 <= LEGAL_MIN)
      alertes.push({ niveau: "attention", code: "tiers", texte: `Semaine ${i + 1} : les heures complémentaires dépassent le tiers de la durée du contrat. La loi l'interdit (L3123-28) : vérifiez un avenant ou une requalification.` });
    else if (H < LEGAL_MIN && h * 60 > H + H / 10 && h * 60 <= LEGAL_MIN)
      alertes.push({ niveau: "info", code: "dixieme", texte: `Semaine ${i + 1} : au-delà de 10 % de la durée du contrat, les heures complémentaires ne sont possibles que si un accord de branche étendu le prévoit (jusqu'à 1/3, L3123-28).` });
  });
  const pay = { n: tot.n - cov.n, hc1: tot.hc1 - cov.hc1, hc2: tot.hc2 - cov.hc2, hs1: tot.hs1 - cov.hs1, hs2: tot.hs2 - cov.hs2 };
  const amt = (k) => cents(fr(pay[k], 60).mul(th).mul(MULT[k]));
  const mensuelC = e.mode === "mensuel" ? cents(dec(e.mensuel ?? 0)) : 0;
  const base = e.mode === "mensuel" ? mensuelC + amt("n") : amt("n");
  const hc = amt("hc1") + amt("hc2");
  const hs = amt("hs1") + amt("hs2");
  const primes = cents(dec(e.primes ?? 0));
  const frais = cents(dec(e.frais ?? 0));
  const brutSalaire = base + hc + hs + primes;
  let fin = 0, iccp = 0;
  const precaire = e.type === "cdd" || e.type === "interim";
  if (precaire) {
    if (e.avec_fin) fin = cents(eurFr(brutSalaire).mul(dec(e.taux_fin ?? 10)).div(fr(100)));
    const avecIccp = e.type === "interim" ? !!e.avec_fin : !!e.avec_iccp;
    // ICCP = 10 % × (brut + indemnité de fin) — service-public F24661 ; L1251-19 pour l'intérim
    if (avecIccp) iccp = cents(eurFr(brutSalaire).add(eurFr(fin)).div(fr(10)));
  }
  const brut = brutSalaire + fin + iccp;
  const { lignes, reduc, mut, cotisations, netAvantImpot, hsFiscal, exo, netImposable, pas, netVerse } = cotiser(brut, hs, hc, frais, e);
  // SMIC
  const smic = smicHoraire(e.periode);
  const thArr = Math.round(th.toNumber() * 10000) / 10000;
  const sousSmic = smic !== null && thArr > 0 ? thArr < smic - 0.004 : null;
  if (e.mode === "mensuel" && H > LEGAL_MIN)
    alertes.push({ niveau: "info", code: "hebdo35", texte: "Contrat à plus de 35 h : le salaire mensuel est supposé inclure les heures supplémentaires contractuelles, majorées de 25 %/50 %." });
  return {
    ok: true,
    r: {
      tauxHoraire: thArr, smic, sousSmic,
      minutes: tot, minutesPayees: pay,
      base, hc, hs, primes, fin, iccp, brutSalaire, brut,
      lignes, reduc, mutuelle: mut, cotisations, netAvantImpot, netImposable, pas, frais, netVerse, hsFiscal, exo,
      alertes,
    },
  };
}

/** Net estimé pour un brut donné (centimes) : mêmes cotisations que calculer(). @param {number} brutC @param {number} hsC @param {number} hcC @param {any} e */
export function estimerNet(brutC, hsC, hcC, e) {
  const k = cotiser(brutC, hsC, hcC, 0, e);
  return { cotisations: k.cotisations, netAvantImpot: k.netAvantImpot, lignes: k.lignes };
}

/**
 * Calcul à partir des quantités MENSUELLES lues sur un bulletin (mode « facile » : photo de la fiche).
 * Montant de chaque ligne = heures × taux horaire × majoration, arrondi au centime (half-up).
 * @param {{periode:string, type:"cdi"|"cdd"|"interim", taux:number, heures_base:number, hs25?:number, hs50?:number,
 *   hc10?:number, hc25?:number, primes?:number, avec_fin?:boolean, taux_fin?:number, avec_iccp?:boolean,
 *   cadre?:boolean, alsace?:boolean, mutuelle?:number, pas?:number}} e
 */
export function calculerMois(e) {
  /** @type {Record<string,string>} */
  const erreurs = {};
  const num = (v, min, max, key, requis = false) => {
    if (v === undefined || v === null) { if (requis) erreurs[key] = "requis"; return; }
    if (typeof v !== "number" || !Number.isFinite(v) || v < min || v > max) erreurs[key] = "invalide";
  };
  if (!["cdi", "cdd", "interim"].includes(e.type)) erreurs.type = "invalide";
  if (!e.periode || !/^\d{4}-(0[1-9]|1[0-2])$/.test(e.periode) || e.periode < PREMIER_MOIS_COUVERT || e.periode > DERNIER_MOIS_COUVERT) erreurs.periode = "hors barèmes";
  num(e.taux, 0.01, 1000, "taux", true);
  num(e.heures_base, 0, 744, "heures_base", true);
  for (const k of ["hs25", "hs50", "hc10", "hc25"]) num(e[k] ?? 0, 0, 300, k);
  num(e.primes ?? 0, 0, 1e6, "primes"); num(e.mutuelle ?? 0, 0, 1e5, "mutuelle"); num(e.pas ?? 0, 0, 100, "pas");
  if (e.taux_fin !== undefined && ![6, 10].includes(e.taux_fin)) erreurs.taux_fin = "invalide";
  if (Object.keys(erreurs).length) return { ok: false, erreurs };
  const th = dec(e.taux);
  const ligne = (h, m) => cents(dec(h ?? 0).mul(th).mul(m));
  const base = ligne(e.heures_base, MULT.n);
  const hs25 = ligne(e.hs25, MULT.hs1), hs50 = ligne(e.hs50, MULT.hs2);
  const hc10 = ligne(e.hc10, MULT.hc1), hc25 = ligne(e.hc25, MULT.hc2);
  const hs = hs25 + hs50, hc = hc10 + hc25;
  const primes = cents(dec(e.primes ?? 0));
  const brutSalaire = base + hs + hc + primes;
  let fin = 0, iccp = 0;
  if (e.type !== "cdi") {
    if (e.avec_fin) fin = cents(eurFr(brutSalaire).mul(dec(e.taux_fin ?? 10)).div(fr(100)));
    const avecIccp = e.type === "interim" ? !!e.avec_fin : !!e.avec_iccp;
    if (avecIccp) iccp = cents(eurFr(brutSalaire).add(eurFr(fin)).div(fr(10))); // F24661, L1251-19
  }
  const brut = brutSalaire + fin + iccp;
  const c = cotiser(brut, hs, hc, 0, e);
  const smic = smicHoraire(e.periode);
  const sousSmic = smic !== null ? e.taux < smic - 0.004 : null;
  return { ok: true, r: { tauxHoraire: e.taux, smic, sousSmic, base, hs25, hs50, hc10, hc25, hs, hc, primes, brutSalaire, fin, iccp, brut,
    lignes: c.lignes, reduc: c.reduc, mutuelle: c.mut, cotisations: c.cotisations, netAvantImpot: c.netAvantImpot, netImposable: c.netImposable, pas: c.pas, netVerse: c.netVerse } };
}

/**
 * @typedef {Object} Resultat
 * @property {number} tauxHoraire @property {number|null} smic @property {boolean|null} sousSmic
 * @property {Record<string,number>} minutes @property {Record<string,number>} minutesPayees
 * @property {number} base @property {number} hc @property {number} hs @property {number} primes
 * @property {number} fin @property {number} iccp @property {number} brutSalaire @property {number} brut
 * @property {Array<{cle:string,label:string,base:number,taux:string,montant:number}>} lignes
 * @property {number} reduc @property {number} mutuelle @property {number} cotisations @property {number} netAvantImpot
 * @property {number} netImposable @property {number} pas @property {number} frais @property {number} netVerse
 * @property {number} hsFiscal @property {number} exo
 * @property {Array<{niveau:string,code:string,texte:string}>} alertes
 */

/**
 * Compare un montant lu sur le bulletin à un montant attendu (en centimes).
 * @param {number} attenduC @param {number|null|undefined} bulletinEuros
 * @param {{seuilC:number, seuilPct?:number}} [opts]
 */
export function comparer(attenduC, bulletinEuros, opts = { seuilC: 100 }) {
  if (bulletinEuros === null || bulletinEuros === undefined || Number.isNaN(bulletinEuros)) return null;
  const recuC = cents(dec(bulletinEuros));
  const ecartC = attenduC - recuC; // > 0 : le bulletin est inférieur à l'attendu
  const seuil = Math.max(opts.seuilC, Math.round(Math.abs(attenduC) * (opts.seuilPct ?? 0)));
  const verdict = ecartC >= seuil ? "inferieur" : ecartC <= -seuil ? "superieur" : "conforme";
  return { attenduC, recuC, ecartC, verdict };
}
