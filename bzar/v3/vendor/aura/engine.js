/*
 * Aura : moteur de décision sous incertitude.
 * Sans dépendance, sans eval, sans réseau. Fonctionne dans un navigateur et dans Node.
 *
 * Idée : l'utilisateur donne des fourchettes ("90 % sûr entre X et Y") et une formule.
 * Le moteur tire 20 000 scénarios (échantillonnage hypercube latin, graine fixe),
 * calcule la probabilité de dépasser le seuil, puis chiffre la valeur de l'information :
 * combien vaudrait la vérité sur chaque hypothèse prise seule, et à partir de quelle
 * valeur elle fait basculer la décision.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.Aura = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  class AuraError extends Error {
    constructor(message) { super(message); this.name = 'AuraError'; }
  }

  const Z95 = 1.6448536269514722; // quantile 95 % de la loi normale
  const LIMITS = {
    maxVars: 30, maxFormula: 500, maxTokens: 400, maxDepth: 40,
    minN: 1000, maxN: 200000, maxCells: 4000000,
    maxName: 40, maxTitle: 80, maxField: 24, maxUnit: 10, maxCode: 20000,
  };
  const DISTS = ['auto', 'normal', 'lognormal', 'uniform'];
  const hasOwn = (o, k) => Object.prototype.hasOwnProperty.call(o, k);

  // ---------------------------------------------------------------- nombres

  // Accepte "1 200", "1,5", "30%", "10k", "2M". Renvoie NaN si illisible.
  function parseNumber(input) {
    if (typeof input === 'number') return Number.isFinite(input) ? input : NaN;
    if (typeof input !== 'string') return NaN;
    const s = input.replace(/[\s  ]/g, '').replace(',', '.').replace(/[−–]/g, '-');
    const m = /^([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(k|m|%)?$/i.exec(s);
    if (!m) return NaN;
    let v = parseFloat(m[1]);
    const suf = m[2] ? m[2].toLowerCase() : '';
    if (suf === 'k') v *= 1e3; else if (suf === 'm') v *= 1e6; else if (suf === '%') v /= 100;
    return Number.isFinite(v) ? v : NaN;
  }

  // Nom d'hypothèse -> identifiant utilisable dans la formule.
  function slug(name) {
    let s = String(name == null ? '' : name).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
    s = s.replace(/œ/g, 'oe').replace(/æ/g, 'ae').replace(/ß/g, 'ss');
    s = s.replace(/[^a-z0-9_]+/g, '_').replace(/_+/g, '_').replace(/^_|_$/g, '');
    if (/^[0-9]/.test(s)) s = '_' + s;
    return s;
  }

  // ---------------------------------------------------------------- aléatoire

  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function shuffle(arr, rand) {
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(rand() * (i + 1));
      const t = arr[i]; arr[i] = arr[j]; arr[j] = t;
    }
  }

  // Inverse de la fonction de répartition normale (Acklam, erreur relative < 1.2e-9).
  function qnorm(p) {
    const a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00];
    const b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01];
    const c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00];
    const d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00];
    const plow = 0.02425, phigh = 1 - plow;
    let q, r;
    if (p <= 0) return -Infinity;
    if (p >= 1) return Infinity;
    if (p < plow) {
      q = Math.sqrt(-2 * Math.log(p));
      return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) /
        ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    }
    if (p > phigh) {
      q = Math.sqrt(-2 * Math.log(1 - p));
      return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) /
        ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    }
    q = p - 0.5; r = q * q;
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q /
      (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
  }

  // Intervalle de Wilson à 95 % pour une proportion k/n.
  function wilson(k, n) {
    if (n <= 0) return [0, 1];
    const z = 1.96, p = k / n, d = 1 + z * z / n, c = p + z * z / (2 * n);
    const h = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n));
    return [Math.max(0, (c - h) / d), Math.min(1, (c + h) / d)];
  }

  function quantileSorted(ys, q) {
    const pos = (ys.length - 1) * q, lo = Math.floor(pos), hi = Math.ceil(pos);
    return ys[lo] + (ys[hi] - ys[lo]) * (pos - lo);
  }

  // ---------------------------------------------------------------- formule

  const FUNCS = {
    min: { n: [1, 30], f: Math.min },
    max: { n: [1, 30], f: Math.max },
    abs: { n: [1, 1], f: Math.abs },
    sqrt: { n: [1, 1], f: Math.sqrt },
    ln: { n: [1, 1], f: Math.log },
    log10: { n: [1, 1], f: Math.log10 },
    exp: { n: [1, 1], f: Math.exp },
    round: { n: [1, 1], f: Math.round },
    pow: { n: [2, 2], f: Math.pow },
  };

  function tokenize(src) {
    const s = src.replace(/[×·∗]/g, '*').replace(/÷/g, '/').replace(/[−–—]/g, '-');
    const toks = [];
    let i = 0;
    while (i < s.length) {
      const ch = s[i];
      if (/\s/.test(ch)) { i++; continue; }
      if (/[0-9.]/.test(ch)) {
        const m = /^(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/.exec(s.slice(i));
        if (!m) throw new AuraError('Nombre illisible près de « ' + s.slice(i, i + 6) + ' ».');
        toks.push({ t: 'num', v: parseFloat(m[0]), raw: m[0] });
        i += m[0].length; continue;
      }
      if (/[\p{L}_]/u.test(ch)) {
        const m = /^[\p{L}_][\p{L}\p{N}_]*/u.exec(s.slice(i));
        toks.push({ t: 'id', v: m[0], raw: m[0] });
        i += m[0].length; continue;
      }
      if ('+-*/^(),;'.indexOf(ch) >= 0) { toks.push({ t: ch, raw: ch }); i++; continue; }
      if (ch === '%') throw new AuraError('Le signe % n\'est pas permis dans la formule. Écris 0.3 au lieu de 30 %.');
      throw new AuraError('Caractère non autorisé « ' + ch + ' » dans la formule.');
    }
    return toks;
  }

  function lev(a, b) {
    const m = a.length, n = b.length;
    if (!m) return n; if (!n) return m;
    let prev = Array.from({ length: n + 1 }, (_, j) => j);
    for (let i = 1; i <= m; i++) {
      const cur = [i];
      for (let j = 1; j <= n; j++) {
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      }
      prev = cur;
    }
    return prev[n];
  }

  // Compile une formule en fonction JS. `names` = identifiants des hypothèses (dans l'ordre).
  // Renvoie { fn(valeurs) -> nombre, used:Set<index> }. Aucune évaluation de texte.
  function compile(src, names) {
    if (typeof src !== 'string' || !src.trim()) throw new AuraError('La formule est vide.');
    if (src.length > LIMITS.maxFormula) throw new AuraError('La formule est trop longue (' + LIMITS.maxFormula + ' caractères maximum).');
    const index = new Map();
    names.forEach((n, i) => index.set(n, i));
    const used = new Set();
    const toks = tokenize(src);
    if (toks.length > LIMITS.maxTokens) throw new AuraError('La formule est trop complexe.');
    let p = 0, depth = 0;
    const peek = () => toks[p];

    function unexpected(t) {
      if (!t) return new AuraError('La formule se termine trop tôt.');
      if (t.t === ',' || t.t === ';') return new AuraError('Séparateur inattendu. Pour un nombre décimal, écris 0.2 avec un point.');
      if (t.t === ')') return new AuraError('Parenthèse fermante en trop.');
      if (t.t === 'num' || t.t === 'id') return new AuraError('Il manque un opérateur (+ - * /) avant « ' + t.raw + ' ».');
      return new AuraError('Symbole inattendu « ' + t.raw + ' ».');
    }
    function expect(type) {
      const t = toks[p];
      if (!t || t.t !== type) {
        if (!t) throw new AuraError(type === ')' ? 'Il manque une parenthèse fermante.' : 'La formule se termine trop tôt.');
        throw type === ')' ? new AuraError('Il manque une parenthèse fermante avant « ' + t.raw + ' ».') : unexpected(t);
      }
      p++;
    }
    function unknownVar(id) {
      let best = null, bd = 99;
      for (const n of names) {
        const d = lev(slug(id), n);
        if (d < bd) { bd = d; best = n; }
      }
      const hint = best && bd <= Math.max(2, Math.floor(best.length / 3)) ? ' Voulais-tu écrire « ' + best + ' » ?' : '';
      const known = names.length ? ' Hypothèses connues : ' + names.join(', ') + '.' : '';
      return new AuraError('« ' + id + ' » n\'est pas une hypothèse.' + hint + (hint ? '' : known));
    }

    function expr() {
      if (++depth > LIMITS.maxDepth) throw new AuraError('La formule est trop imbriquée.');
      let l = term();
      while (peek() && (peek().t === '+' || peek().t === '-')) {
        const op = toks[p++].t, a = l, b = term();
        l = op === '+' ? (v) => a(v) + b(v) : (v) => a(v) - b(v);
      }
      depth--;
      return l;
    }
    function term() {
      let l = unary();
      while (peek() && (peek().t === '*' || peek().t === '/')) {
        const op = toks[p++].t, a = l, b = unary();
        l = op === '*' ? (v) => a(v) * b(v) : (v) => a(v) / b(v);
      }
      return l;
    }
    function unary() {
      const t = peek();
      if (t && (t.t === '-' || t.t === '+')) {
        p++;
        const a = unary();
        return t.t === '-' ? (v) => -a(v) : a;
      }
      return power();
    }
    function power() {
      const base = primary();
      if (peek() && peek().t === '^') {
        p++;
        const e = unary(); // associatif à droite : a^b^c = a^(b^c)
        return (v) => Math.pow(base(v), e(v));
      }
      return base;
    }
    function primary() {
      const t = toks[p++];
      if (!t) throw new AuraError('La formule se termine trop tôt.');
      if (t.t === 'num') { const c = t.v; return () => c; }
      if (t.t === '(') { const e = expr(); expect(')'); return e; }
      if (t.t === 'id') {
        const nm = slug(t.v);
        if (peek() && peek().t === '(') {
          if (!hasOwn(FUNCS, nm)) throw new AuraError('Fonction inconnue « ' + t.v + ' ». Fonctions permises : ' + Object.keys(FUNCS).join(', ') + '.');
          p++;
          const args = [];
          if (peek() && peek().t === ')') { /* aucun argument */ } else {
            args.push(expr());
            while (peek() && (peek().t === ',' || peek().t === ';')) { p++; args.push(expr()); }
          }
          expect(')');
          const spec = FUNCS[nm];
          if (args.length < spec.n[0] || args.length > spec.n[1]) {
            throw new AuraError('« ' + nm + ' » attend ' + (spec.n[0] === spec.n[1] ? spec.n[0] : 'entre ' + spec.n[0] + ' et ' + spec.n[1]) + ' valeur(s).');
          }
          const f = spec.f;
          if (args.length === 1) { const a0 = args[0]; return (v) => f(a0(v)); }
          if (args.length === 2) { const a0 = args[0], a1 = args[1]; return (v) => f(a0(v), a1(v)); }
          return (v) => f.apply(null, args.map((a) => a(v)));
        }
        if (!index.has(nm)) throw unknownVar(t.v);
        const k = index.get(nm);
        used.add(k);
        return (v) => v[k];
      }
      throw unexpected(t);
    }

    const fn = expr();
    if (p < toks.length) throw unexpected(toks[p]);
    return { fn, used };
  }

  // ---------------------------------------------------------------- hypothèses

  function prepareVars(vars, warnings) {
    if (!Array.isArray(vars) || !vars.length) throw new AuraError('Ajoute au moins une hypothèse.');
    if (vars.length > LIMITS.maxVars) throw new AuraError('Trop d\'hypothèses (' + LIMITS.maxVars + ' maximum).');
    const seen = new Set();
    return vars.map((rawIn, i) => {
      const raw = rawIn && typeof rawIn === 'object' ? rawIn : {};
      const name = slug(raw.name);
      if (!name) throw new AuraError('Hypothèse n°' + (i + 1) + ' : donne-lui un nom (lettres, chiffres, _).');
      if (name.length > LIMITS.maxName) throw new AuraError('« ' + name.slice(0, 20) + '… » : nom trop long.');
      if (seen.has(name)) throw new AuraError('Deux hypothèses portent le même nom « ' + name + ' ».');
      seen.add(name);
      let lo = parseNumber(raw.low), hi = parseNumber(raw.high);
      if (!Number.isFinite(lo) || !Number.isFinite(hi)) throw new AuraError('« ' + name + ' » : les deux bornes doivent être des nombres (exemples : 120, 1,5, 30 %, 10k).');
      if (lo > hi) { const t = lo; lo = hi; hi = t; warnings.push('« ' + name + ' » : bornes inversées, je les ai échangées.'); }
      const dist = DISTS.indexOf(raw.dist) >= 0 ? raw.dist : 'auto';
      let kind;
      if (lo === hi) kind = 'fixed';
      else if (dist === 'uniform') kind = 'uniform';
      else if (dist === 'normal') kind = 'normal';
      else if (dist === 'lognormal') {
        if (lo > 0) kind = 'lognormal';
        else { kind = 'normal'; warnings.push('« ' + name + ' » : forme log-normale impossible avec une borne ≤ 0, loi normale utilisée.'); }
      } else kind = lo > 0 ? 'lognormal' : 'normal';
      let mu = 0, sigma = 0;
      if (kind === 'lognormal') { mu = (Math.log(lo) + Math.log(hi)) / 2; sigma = (Math.log(hi) - Math.log(lo)) / (2 * Z95); }
      else if (kind === 'normal') { mu = (lo + hi) / 2; sigma = (hi - lo) / (2 * Z95); }
      let cost = null;
      if (raw.cost !== undefined && raw.cost !== null && String(raw.cost).trim() !== '') {
        const c = parseNumber(raw.cost);
        if (Number.isFinite(c) && c >= 0) cost = c;
        else warnings.push('« ' + name + ' » : coût de test illisible, ignoré.');
      }
      return { name, lo, hi, kind, dist, mu, sigma, cost };
    });
  }

  function inverse(v, u) {
    if (u < 1e-9) u = 1e-9; else if (u > 1 - 1e-9) u = 1 - 1e-9;
    switch (v.kind) {
      case 'lognormal': return Math.exp(v.mu + v.sigma * qnorm(u));
      case 'normal': return v.mu + v.sigma * qnorm(u);
      case 'uniform': return v.lo + u * (v.hi - v.lo);
      default: return v.lo;
    }
  }

  // ---------------------------------------------------------------- simulation

  function simulate(model, opts) {
    opts = opts || {};
    if (!model || typeof model !== 'object') throw new AuraError('Modèle manquant.');
    const warnings = [];
    const vars = prepareVars(model.vars, warnings);
    const names = vars.map((v) => v.name);
    const { fn, used } = compile(model.formula, names);
    vars.forEach((v, j) => { if (!used.has(j) && v.kind !== 'fixed') warnings.push('« ' + v.name + ' » n\'est pas utilisée dans la formule.'); });
    const thrRaw = model.threshold;
    const thr = thrRaw === undefined || thrRaw === null || String(thrRaw).trim() === '' ? 0 : parseNumber(thrRaw);
    if (!Number.isFinite(thr)) throw new AuraError('Le seuil doit être un nombre.');

    const V = vars.length;
    let N = Math.round(Number(opts.n || model.n || 20000));
    if (!Number.isFinite(N)) N = 20000;
    N = Math.max(LIMITS.minN, Math.min(LIMITS.maxN, N, Math.floor(LIMITS.maxCells / V)));
    const seedIn = Number.isInteger(opts.seed) ? opts.seed : (Number.isInteger(model.seed) ? model.seed : 20240607);
    const seed = seedIn >>> 0;
    const rand = mulberry32(seed);

    // Échantillonnage hypercube latin : une seule valeur par strate de probabilité et par hypothèse.
    // Le rang d'un tirage est alors connu exactement (perm[i]), sans tri.
    const X = vars.map(() => new Float64Array(N));
    const P = vars.map(() => null);
    vars.forEach((v, j) => {
      if (v.kind === 'fixed') { X[j].fill(v.lo); return; }
      const perm = new Int32Array(N);
      for (let i = 0; i < N; i++) perm[i] = i;
      shuffle(perm, rand);
      P[j] = perm;
      for (let i = 0; i < N; i++) X[j][i] = inverse(v, (perm[i] + rand()) / N);
    });

    const y = new Float64Array(N);
    const ok = new Uint8Array(N);
    const vals = new Array(V);
    let nValid = 0;
    for (let i = 0; i < N; i++) {
      for (let j = 0; j < V; j++) vals[j] = X[j][i];
      const r = fn(vals);
      if (Number.isFinite(r)) { y[i] = r; ok[i] = 1; nValid++; }
    }
    const invalid = N - nValid;
    if (nValid < N * 0.5) {
      throw new AuraError('La formule donne un résultat impossible (division par zéro, racine d\'un négatif…) dans ' + Math.round(100 * invalid / N) + ' % des scénarios.');
    }
    if (invalid / N > 0.001) {
      warnings.push(Math.round(1000 * invalid / N) / 10 + ' % des scénarios donnent un résultat impossible (division par zéro, racine d\'un négatif…). Ils sont ignorés.');
    }

    // Statistiques du résultat
    let sum = 0;
    for (let i = 0; i < N; i++) if (ok[i]) sum += y[i];
    const meanY = sum / nValid;
    let ss = 0;
    for (let i = 0; i < N; i++) if (ok[i]) { const d = y[i] - meanY; ss += d * d; }
    const sd = Math.sqrt(ss / Math.max(1, nValid - 1));
    const zMean = meanY - thr;
    const zVar = sd * sd;

    const idx = new Int32Array(nValid);
    for (let i = 0, k = 0; i < N; i++) if (ok[i]) idx[k++] = i;
    idx.sort((a, b) => y[a] - y[b]);
    const ys = new Float64Array(nValid);
    const ry = new Int32Array(N);
    for (let k = 0; k < nValid; k++) { ys[k] = y[idx[k]]; ry[idx[k]] = k; }

    let nSuccess = 0, evpiSum = 0;
    for (let k = 0; k < nValid; k++) { if (ys[k] > thr) nSuccess++; if (ys[k] - thr > 0) evpiSum += ys[k] - thr; }
    const pSuccess = nSuccess / nValid;
    const evpi = Math.max(0, evpiSum / nValid - Math.max(zMean, 0));

    // Histogramme : on affiche 99 % des scénarios (de P0,5 à P99,5). Les queues sont écartées, pas repliées,
    // pour ne pas fabriquer de faux pics sur les bords.
    const hLo = quantileSorted(ys, 0.005), hHi = quantileSorted(ys, 0.995);
    const HB = 40;
    const counts = new Array(HB).fill(0);
    const span = hHi - hLo;
    let shown = 0;
    for (let k = 0; k < nValid; k++) {
      if (ys[k] < hLo || ys[k] > hHi) continue;
      shown++;
      counts[span > 0 ? Math.min(HB - 1, Math.floor((ys[k] - hLo) / span * HB)) : 0]++;
    }

    // Analyse par hypothèse
    const B = nValid >= 8000 ? 25 : 10;
    const bin = (rank) => Math.min(B - 1, Math.floor(rank * B / N));
    const goDefault = zMean > 0;
    const varsOut = vars.map((v, j) => {
      const out = {
        name: v.name, low: v.lo, high: v.hi, kind: v.kind, cost: v.cost,
        fixed: v.kind === 'fixed', used: used.has(j),
        evppi: 0, s1: 0, rho: 0, breakeven: null, breakevenReason: null, pFail: null, failSide: null,
        net: 0, ratio: null,
      };
      if (out.fixed) { out.breakevenReason = 'fixed'; return out; }
      const perm = P[j], xj = X[j];
      const cnt = new Float64Array(B), sz = new Float64Array(B), sx = new Float64Array(B);
      const fc = [new Float64Array(B), new Float64Array(B)], fs = [new Float64Array(B), new Float64Array(B)];
      let sa = 0, sb = 0, saa = 0, sbb = 0, sab = 0;
      for (let i = 0; i < N; i++) {
        if (!ok[i]) continue;
        const b = bin(perm[i]), z = y[i] - thr, f = i & 1;
        cnt[b]++; sz[b] += z; sx[b] += xj[i];
        fc[f][b]++; fs[f][b] += z;
        const ra = perm[i], rb = ry[i];
        sa += ra; sb += rb; saa += ra * ra; sbb += rb * rb; sab += ra * rb;
      }
      // Part de variance du résultat expliquée par cette hypothèse seule (indice du premier ordre),
      // moins le bruit attendu sous l'hypothèse nulle, (B-1)/n.
      let vv = 0;
      for (let b = 0; b < B; b++) if (cnt[b]) { const m = sz[b] / cnt[b] - zMean; vv += cnt[b] / nValid * m * m; }
      out.s1 = zVar > 0 ? Math.max(0, vv / zVar - (B - 1) / nValid) : 0;

      // Valeur de l'information parfaite sur cette seule hypothèse (EVPPI), estimée par validation croisée :
      // la règle "go si la moyenne conditionnelle est > 0" est apprise sur une moitié des tirages et
      // jouée sur l'autre. C'est une borne basse honnête : le bruit ne peut pas la gonfler.
      let pol = 0;
      for (let i = 0; i < N; i++) {
        if (!ok[i]) continue;
        const b = bin(perm[i]), o = 1 - (i & 1);
        const go = fc[o][b] > 0 ? fs[o][b] > 0 : goDefault;
        if (go) pol += y[i] - thr;
      }
      out.evppi = Math.max(0, pol / nValid - Math.max(zMean, 0));

      // Corrélation de rang (sens de l'effet)
      const cov = sab / nValid - (sa / nValid) * (sb / nValid);
      const va = saa / nValid - (sa / nValid) * (sa / nValid), vb = sbb / nValid - (sb / nValid) * (sb / nValid);
      out.rho = va > 0 && vb > 0 ? cov / Math.sqrt(va * vb) : 0;

      // Valeur de bascule : où la moyenne conditionnelle du résultat croise le seuil
      if (out.s1 < 0.02) out.breakevenReason = 'negligible';
      else {
        const xs = [], zs = [];
        for (let b = 0; b < B; b++) if (cnt[b]) { xs.push(sx[b] / cnt[b]); zs.push(sz[b] / cnt[b]); }
        const sm = zs.map((_, b) => {
          const a = Math.max(0, b - 1), c = Math.min(zs.length - 1, b + 1);
          let t = 0; for (let k = a; k <= c; k++) t += zs[k];
          return t / (c - a + 1);
        });
        const cross = [];
        for (let b = 0; b + 1 < sm.length; b++) {
          if ((sm[b] <= 0) !== (sm[b + 1] <= 0)) {
            cross.push(xs[b] + (0 - sm[b]) * (xs[b + 1] - xs[b]) / (sm[b + 1] - sm[b]));
          }
        }
        if (cross.length === 1) {
          out.breakeven = cross[0];
          let below = 0, tot = 0;
          for (let i = 0; i < N; i++) if (ok[i]) { tot++; if (xj[i] < out.breakeven) below++; }
          const pBelow = below / tot;
          out.failSide = out.rho >= 0 ? 'below' : 'above';
          out.pFail = out.rho >= 0 ? pBelow : 1 - pBelow;
        } else if (cross.length === 0) out.breakevenReason = sm[0] > 0 ? 'always_positive' : 'always_negative';
        else out.breakevenReason = 'multiple';
      }
      out.net = out.evppi - (out.cost || 0);
      out.ratio = out.cost > 0 ? out.evppi / out.cost : null;
      return out;
    });

    // Décision
    const robustness = sd > 0 ? evpi / sd : 0;
    const robust = sd === 0 || robustness < 0.05;
    const lean = zMean > 0 ? 'GO' : 'NO_GO';
    // Candidats au test : hypothèses dont la vérité pèserait au moins 2 % de l'écart-type du résultat.
    let best = null, nCand = 0;
    varsOut.forEach((v) => {
      if (v.fixed || v.evppi < 0.02 * sd) return;
      nCand++;
      if (!best || v.net > best.net) best = v;
    });
    let decision;
    if (robust) decision = { action: lean, reason: 'robust', testVar: null };
    else if (best && best.net > 0) decision = { action: 'TESTER', reason: 'test', testVar: best.name, lean };
    else if (nCand > 0) decision = { action: lean, reason: 'test_not_worth', testVar: null };
    else decision = { action: lean, reason: 'diffuse', testVar: null };

    const result = {
      meta: { n: N, nValid, seed, bins: B },
      threshold: thr,
      stats: {
        mean: meanY, sd, min: ys[0], max: ys[nValid - 1],
        p05: quantileSorted(ys, 0.05), p25: quantileSorted(ys, 0.25), p50: quantileSorted(ys, 0.5),
        p75: quantileSorted(ys, 0.75), p95: quantileSorted(ys, 0.95),
      },
      pSuccess,
      pCI: wilson(nSuccess, nValid),
      ev: zMean,
      evpi,
      robustness,
      hist: { lo: hLo, hi: hHi, counts, shown: shown / nValid },
      vars: varsOut,
      ranking: varsOut.filter((v) => !v.fixed).sort((a, b) => b.evppi - a.evppi).map((v) => v.name),
      decision,
      warnings,
    };
    if (opts.keepSamples) result._samples = { X, y, ok, perm: P };
    return result;
  }

  // ---------------------------------------------------------------- calibration (paris passés)

  // bets : [{ p: probabilité annoncée (0..1), hit: true|false }]. Score de Brier : 0 = parfait, 0,25 = pile ou face.
  function calibrate(bets) {
    const r = (Array.isArray(bets) ? bets : []).filter((b) => b && Number.isFinite(b.p) && b.p >= 0 && b.p <= 1 && typeof b.hit === 'boolean');
    const n = r.length;
    if (!n) return { n: 0 };
    let sb = 0, sp = 0, sh = 0;
    const buckets = [0, 1, 2, 3, 4].map((i) => ({ lo: i / 5, hi: (i + 1) / 5, n: 0, sp: 0, sh: 0 }));
    r.forEach((b) => {
      sb += (b.p - (b.hit ? 1 : 0)) * (b.p - (b.hit ? 1 : 0)); sp += b.p; sh += b.hit ? 1 : 0;
      const k = buckets[Math.min(4, Math.floor(b.p * 5))]; k.n++; k.sp += b.p; k.sh += b.hit ? 1 : 0;
    });
    const brier = sb / n;
    return {
      n, brier, skill: 1 - brier / 0.25, meanP: sp / n, hitRate: sh / n, bias: sp / n - sh / n, reliable: n >= 10,
      buckets: buckets.filter((k) => k.n).map((k) => ({ lo: k.lo, hi: k.hi, n: k.n, meanP: k.sp / k.n, freq: k.sh / k.n })),
    };
  }

  // ---------------------------------------------------------------- modèles : import / export

  function cleanText(v, max, fallback) {
    if (typeof v !== 'string' && typeof v !== 'number') return fallback;
    const s = String(v).trim();
    return s.length > max ? s.slice(0, max) : s;
  }

  // Reconstruit un modèle propre depuis n'importe quel objet : aucun champ inconnu ne passe.
  function sanitizeModel(obj) {
    if (!obj || typeof obj !== 'object' || Array.isArray(obj)) throw new AuraError('Modèle illisible.');
    if (!Array.isArray(obj.vars)) throw new AuraError('Modèle illisible : liste d\'hypothèses absente.');
    if (obj.vars.length > LIMITS.maxVars) throw new AuraError('Modèle refusé : trop d\'hypothèses.');
    const vars = obj.vars.map((v) => {
      const r = v && typeof v === 'object' ? v : {};
      return {
        name: cleanText(r.name, LIMITS.maxName, ''),
        low: cleanText(r.low, LIMITS.maxField, ''),
        high: cleanText(r.high, LIMITS.maxField, ''),
        dist: DISTS.indexOf(r.dist) >= 0 ? r.dist : 'auto',
        cost: cleanText(r.cost, LIMITS.maxField, ''),
      };
    });
    return {
      title: cleanText(obj.title, LIMITS.maxTitle, 'Sans titre') || 'Sans titre',
      formula: cleanText(obj.formula, LIMITS.maxFormula, ''),
      unit: cleanText(obj.unit, LIMITS.maxUnit, ''),
      threshold: cleanText(obj.threshold, LIMITS.maxField, '0') || '0',
      vars,
    };
  }

  function toB64(str) {
    const bytes = new TextEncoder().encode(str);
    if (typeof Buffer !== 'undefined') return Buffer.from(bytes).toString('base64');
    let bin = '';
    bytes.forEach((b) => { bin += String.fromCharCode(b); });
    return btoa(bin);
  }
  function fromB64(s) {
    if (!/^[A-Za-z0-9+/_-]*={0,2}$/.test(s)) throw new AuraError('Code illisible.');
    const std = s.replace(/-/g, '+').replace(/_/g, '/');
    let bytes;
    if (typeof Buffer !== 'undefined') bytes = new Uint8Array(Buffer.from(std, 'base64'));
    else { const bin = atob(std); bytes = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i); }
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  }

  function encodeModel(model) {
    return 'AURA1:' + toB64(JSON.stringify(sanitizeModel(model)));
  }
  function decodeModel(text) {
    if (typeof text !== 'string') throw new AuraError('Code illisible.');
    const s = text.replace(/\s+/g, '');
    if (s.length > LIMITS.maxCode) throw new AuraError('Code trop long.');
    if (s.slice(0, 6) !== 'AURA1:') throw new AuraError('Ce texte ne commence pas par AURA1: ce n\'est pas un modèle Aura.');
    let json, obj;
    try { json = fromB64(s.slice(6)); obj = JSON.parse(json); } catch (e) {
      if (e instanceof AuraError) throw e;
      throw new AuraError('Code corrompu ou incomplet.');
    }
    return sanitizeModel(obj);
  }

  // ---------------------------------------------------------------- exemples (chiffres fictifs à remplacer)

  const EXAMPLES = [
    {
      id: 'prospection',
      label: 'Prospection B2B',
      model: {
        title: 'Prospection B2B, un mois d\'effort',
        formula: 'contacts*taux_rdv*taux_signature*mensualite*marge*duree_mois - frais',
        unit: '€', threshold: '0',
        vars: [
          { name: 'contacts', low: '100', high: '400', dist: 'auto', cost: '40' },
          { name: 'taux_rdv', low: '2%', high: '8%', dist: 'auto', cost: '120' },
          { name: 'taux_signature', low: '10%', high: '40%', dist: 'auto', cost: '300' },
          { name: 'mensualite', low: '100', high: '500', dist: 'auto', cost: '80' },
          { name: 'duree_mois', low: '2', high: '10', dist: 'auto', cost: '500' },
          { name: 'marge', low: '50%', high: '85%', dist: 'auto', cost: '30' },
          { name: 'frais', low: '600', high: '3000', dist: 'auto', cost: '50' },
        ],
      },
    },
    {
      id: 'boutique',
      label: 'Boutique en ligne',
      model: {
        title: 'Boutique en ligne, un mois de publicité',
        formula: 'pub/cout_clic*taux_achat*panier*(1-cout_part-retours) - pub - outils',
        unit: '€', threshold: '0',
        vars: [
          { name: 'pub', low: '300', high: '1500', dist: 'auto', cost: '' },
          { name: 'cout_clic', low: '0,3', high: '1,2', dist: 'auto', cost: '40' },
          { name: 'taux_achat', low: '0,8%', high: '3%', dist: 'auto', cost: '200' },
          { name: 'panier', low: '25', high: '60', dist: 'auto', cost: '30' },
          { name: 'cout_part', low: '30%', high: '50%', dist: 'auto', cost: '20' },
          { name: 'retours', low: '3%', high: '15%', dist: 'auto', cost: '60' },
          { name: 'outils', low: '60', high: '60', dist: 'auto', cost: '' },
        ],
      },
    },
    {
      id: 'mini-outil',
      label: 'Mini-outil pour TPE',
      model: {
        title: 'Mini-outil sur mesure pour une TPE, un mois',
        formula: 'prospects*taux_rdv*taux_signature*(prix - heures*valeur_heure) - outils',
        unit: '€', threshold: '0',
        vars: [
          { name: 'prospects', low: '10', high: '60', dist: 'auto', cost: '20' },
          { name: 'taux_rdv', low: '1%', high: '8%', dist: 'auto', cost: '40' },
          { name: 'taux_signature', low: '15%', high: '40%', dist: 'auto', cost: '60' },
          { name: 'prix', low: '250', high: '900', dist: 'auto', cost: '30' },
          { name: 'heures', low: '4', high: '14', dist: 'auto', cost: '30' },
          { name: 'valeur_heure', low: '15', high: '40', dist: 'auto', cost: '10' },
          { name: 'outils', low: '10', high: '60', dist: 'auto', cost: '10' },
        ],
      },
    },
    {
      id: 'service-48h',
      label: 'Décision chiffrée 48 h',
      model: {
        title: 'Service de décision chiffrée en 48 h, un mois',
        formula: 'contacts*taux_reponse*taux_achat*(prix - heures*valeur_heure) - outils',
        unit: '€', threshold: '0',
        vars: [
          { name: 'contacts', low: '30', high: '150', dist: 'auto', cost: '20' },
          { name: 'taux_reponse', low: '1%', high: '6%', dist: 'auto', cost: '40' },
          { name: 'taux_achat', low: '5%', high: '25%', dist: 'auto', cost: '60' },
          { name: 'prix', low: '80', high: '250', dist: 'auto', cost: '30' },
          { name: 'heures', low: '1,5', high: '5', dist: 'auto', cost: '30' },
          { name: 'valeur_heure', low: '15', high: '40', dist: 'auto', cost: '10' },
          { name: 'outils', low: '10', high: '40', dist: 'auto', cost: '10' },
        ],
      },
    },
    {
      id: 'pack-modeles',
      label: 'Pack de modèles',
      model: {
        title: 'Pack de modèles à petit prix, un mois',
        formula: 'visiteurs*taux_achat*prix*(1-commission) - outils',
        unit: '€', threshold: '0',
        vars: [
          { name: 'visiteurs', low: '20', high: '400', dist: 'auto', cost: '30' },
          { name: 'taux_achat', low: '0,5%', high: '3%', dist: 'auto', cost: '50' },
          { name: 'prix', low: '9', high: '29', dist: 'auto', cost: '20' },
          { name: 'commission', low: '3%', high: '8%', dist: 'auto', cost: '5' },
          { name: 'outils', low: '10', high: '30', dist: 'auto', cost: '5' },
        ],
      },
    },
  ];

  return {
    AuraError, LIMITS, EXAMPLES,
    parseNumber, slug, qnorm, wilson, compile, simulate, calibrate,
    sanitizeModel, encodeModel, decodeModel,
  };
});