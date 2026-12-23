// BZAR v3 — pont Node pour les pièces JavaScript (et HTML) vendored.
// Entrée : un objet JSON sur stdin {piece, ...}. Sortie : {ok:true, resultat} ou {ok:false, erreur}.
// Chaque gestionnaire appelle la technologie d'origine, sans la réécrire.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

const HERE = dirname(fileURLToPath(import.meta.url));
const V = join(HERE, "..", "vendor");
const imp = (p) => import(pathToFileURL(join(V, p)).href);

// BigInt -> chaîne décimale (JSON ne sait pas sérialiser BigInt) ; -0 -> 0.
function jsonSafe(x) {
  if (typeof x === "bigint") return x.toString();
  if (typeof x === "number" && Object.is(x, -0)) return 0;
  if (Array.isArray(x)) return x.map(jsonSafe);
  if (x instanceof Map) return Object.fromEntries([...x].map(([k, v]) => [String(k), jsonSafe(v)]));
  if (x instanceof Set) return [...x].map(jsonSafe);
  if (x && typeof x === "object") return Object.fromEntries(Object.entries(x).map(([k, v]) => [k, jsonSafe(v)]));
  return x;
}

const H = {};

// Paie-juste : chaîne scellée SHA-256 + calcul de période (heures, brut) depuis des pointages.
H.paie_juste = async (q) => {
  const chain = await imp("paie_juste/js/chain.js");
  const calc = await imp("paie_juste/js/calc.js");
  const comp = await imp("paie_juste/js/compute.js");
  const recs = [];
  let prev = chain.GENESIS_HASH;
  const push = async (type, data) => {
    const r = await chain.sealRecord({ seq: recs.length + 1, id: "r" + (recs.length + 1), type,
      t: "2026-11-10T08:00:00.000Z", data }, prev);
    recs.push(r); prev = r.hash; return r;
  };
  await push("genesis", {});
  const c = await push("contrat", q.contrat);
  for (const p of q.pointages) await push("punch", { contratId: c.id, action: p.action, at: p.at });
  const st = calc.deriveState(recs);
  const periode = comp.computePeriod(st, c.id, q.periode);
  const verif = await chain.verifyChain(recs);
  const forge = recs.map((r) => ({ ...r, data: { ...r.data } }));
  if (forge.length > 3) forge[3].data = { ...forge[3].data, at: "2026-11-09T03:00:00.000Z" };
  const verifForge = await chain.verifyChain(forge);
  return { enregistrements: recs.length, chaine_valide: !!verif.ok, falsification_detectee: !verifForge.ok,
    periode, tete: recs[recs.length - 1].hash };
};

// paie-juste-v3 : moteur de calcul exact du bulletin (centimes).
H.paie_juste_v3 = async (q) => {
  const e = await imp("paie_juste_v3/js/engine.js");
  return e.calculer(q.entree);
};

// compta-juste : bilan micro-entreprise (recettes, cotisations, seuils) en centimes.
H.compta_juste = async (q) => {
  const m = await imp("compta_juste/js/moteur.js");
  return m.bilan(q.donnees, q.profil, q.aujourdhui);
};

// ai-crawler-check : analyse robots.txt et verdict par robot.
H.ai_crawler_check = async (q) => {
  const r = await imp("ai_crawler_check/src/robots.js");
  const parsed = r.parseRobots(q.robots);
  const verdicts = {};
  for (const token of q.robots_ia) verdicts[token] = r.verdictFor(parsed, token, q.chemin || "/");
  return { resume: r.summarize(q.robots), verdicts };
};

// usdc-runway : runway en micro-USDC (entiers BigInt exacts).
H.usdc_runway = async (q) => {
  const m = await imp("usdc_runway/src/runway.js");
  const money = await imp("usdc_runway/src/money.js");
  const r = m.computeRunway({
    confirmedMicro: BigInt(q.solde_micro), frozenMicro: 0n, reserveMicro: BigInt(q.reserve_micro),
    monthlyBurnMicro: BigInt(q.depense_micro), obligations: q.obligations || [], expectedPayments: [],
    snapshotState: "complete",
  });
  return { ...r, disponible_formate: r.availableMicro === null ? null : money.formatUsdc(r.availableMicro) };
};

// All : expressions symboliques — évaluation et recherche.
H.all = async (q) => {
  const ex = await imp("all/src/expr.js");
  const e = q.expression;
  return { taille: ex.size(e), profondeur: ex.depth(e), valeurs: q.points.map((x) => ex.evalPoint(e, x)) };
};

// A : bilan de matière (LAVOISIER) sur un monde généré par le générateur d'origine.
H.a = async (q) => {
  const g = await imp("a/src/bench/generator.js");
  const b = await imp("a/src/bilan/index.js");
  const ev = await imp("a/src/bench/evaluate.js");
  const { observed, truth } = g.generate(q.graine, { archetype: "negoce", nHidden: 0, level: "propre" });
  const decl = b.bilan(observed);
  const mesure = ev.evaluate(truth, decl);
  return { lignes_journal: observed.journal.length, enregistrements: Object.keys(decl.records || {}).length, mesure };
};

// 1 : algèbre linéaire — Cholesky et résolution.
const estNombre = (x) => typeof x === "number" && Number.isFinite(x);
function verifierSysteme(A, rhs) {
  if (!Array.isArray(A) || A.length === 0 || !A.every((row) => Array.isArray(row) && row.length === A.length && row.every(estNombre)))
    throw new Error("matrice carrée de nombres finis attendue");
  const n = A.length;
  for (let i = 0; i < n; i++) for (let j = 0; j < i; j++)
    if (Math.abs(A[i][j] - A[j][i]) > 1e-12 * Math.max(1, Math.abs(A[i][j]))) throw new Error("matrice non symétrique");
  if (!Array.isArray(rhs) || rhs.length !== n || !rhs.every(estNombre)) throw new Error("second membre invalide");
}
// Définie positive <=> tous les mineurs principaux dominants > 0 (critère de Sylvester),
// calculés par élimination de Gauss sans pivot sur une copie. Indépendant de Cholesky.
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
H.un = async (q) => {
  const l = await imp("un/src/linalg.js");
  verifierSysteme(q.matrice, q.second_membre);
  if (!definiePositive(q.matrice)) return { definie_positive: false };
  const L = l.cholesky(q.matrice);
  return { definie_positive: true, solution: l.cholSolve(L, q.second_membre), logdet: l.cholLogDet(L) };
};

// Jeun : logique pure MULTIVERSE — URL de VOD, horloge commune.
H.jeun = async (q) => {
  const s = await imp("jeun/sync.js");
  return { urls: q.urls.map((u) => s.parseVodUrl(u)), horloge: s.formatClock(q.ms), duree: s.parseDuration(q.duree) };
};

// Tr : contrôle qualité d'un journal (copies exactes, montants x10).
H.tr = async (q) => {
  const c = await imp("tr/src/controle-journal.js");
  return c.controler(q.observe);
};

// Aura : simulation Monte-Carlo sous incertitude (moteur UMD).
H.aura = async (q) => {
  const require = createRequire(import.meta.url);
  const A = require(join(V, "aura/engine.js"));
  return A.simulate(q.modele);
};

// trapdoor-check : lecture X.509 minimale (famille de signature, exposition quantique).
H.trapdoor_check = async (q) => {
  const x = await imp("trapdoor_check/src/x509.js");
  const der = Buffer.from(q.der_base64, "base64");
  return x.parseCertificate(new Uint8Array(der));
};

// Logiciel- : lecture d'un relevé CSV (dates, montants FR/EN, lignes ignorées).
H.logiciel = async (q) => {
  const c = await imp("logiciel/src/core/csv.js");
  return c.transactionsFromCsv(q.csv);
};

// Comptoir (HTML) : validation d'adresse Solana (base58, 32 octets) extraite de la page.
H.comptoir = async (q) => {
  const html = readFileSync(join(V, "comptoir/index.html"), "utf8");
  const a58 = html.match(/A58\s*=\s*'([^']+)'/);
  const unb = html.match(/function unb58\(s\)\{.*?\n(?:.*\n)*?.*?return out\}/);
  const val = html.match(/function validAddr\(a\)\{[^\n]*\}/);
  if (!a58 || !unb || !val) throw new Error("fonctions base58 introuvables dans index.html");
  const ctx = vm.createContext({});
  vm.runInContext(`var A58='${a58[1]}';${unb[0]}\n${val[0]};globalThis.__v=validAddr;`, ctx);
  return { adresses: q.adresses.map((a) => ({ adresse: a, valide: !!ctx.__v(a) })) };
};

// PRISME : export glTF binaire (.glb) + KHR_gaussian_splatting, puis validation par le validateur d'origine.
H.prisme = async (q) => {
  const { createHash } = await import("node:crypto");
  const g = await imp("prisme/glbGaussianExporter.js");
  const n = q.points.length;
  const positions = new Float32Array(n * 3), colors = new Float32Array(n * 3), opacities = new Float32Array(n);
  q.points.forEach((p, i) => { positions.set(p.slice(0, 3), i * 3); colors.set(p.slice(3, 6), i * 3); opacities[i] = p[6]; });
  const { bytes, stats } = g.exportGaussianSplattingGlb({ count: n, positions, colors, opacities });
  const validation = g.validerGlb(bytes);
  const abime = Uint8Array.from(bytes); abime[0] = 0;
  let alteration_rejetee = false;
  try { g.validerGlb(abime); } catch { alteration_rejetee = true; }
  let vide_refuse = false;
  try { g.exportGaussianSplattingGlb({ count: 0, positions: [], colors: [] }); } catch (e) { vide_refuse = e instanceof RangeError; }
  return { points: stats.splatCount, octets: stats.byteLength, octets_par_point: stats.octetsParPoint,
    validation, alteration_rejetee, vide_refuse, glb_sha256: createHash("sha256").update(bytes).digest("hex") };
};

let brut = "";
process.stdin.setEncoding("utf8");
for await (const chunk of process.stdin) brut += chunk;
try {
  const q = JSON.parse(brut);
  if (!H[q.piece]) throw new Error("pièce JS inconnue: " + q.piece);
  const resultat = jsonSafe(await H[q.piece](q));
  process.stdout.write(JSON.stringify({ ok: true, resultat }));
} catch (e) {
  process.stdout.write(JSON.stringify({ ok: false, erreur: String((e && e.message) || e).slice(0, 300) }));
}
