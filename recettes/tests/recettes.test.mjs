// Tests des recettes Bzar. Critères écrits avant l'exécution ; aucun seuil n'est ajusté après coup.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import * as R from "../recettes/recettes.js";

const cert = fs.readFileSync(new URL("../ingredients/certificat-test.pem", import.meta.url), "utf8");

function releve(n, { doublons = 0, x10 = 0, sep = ";" } = {}) {
  const lignes = [["Date", "Libellé", "Montant", "Catégorie"].join(sep)];
  const base = [];
  for (let i = 0; i < n; i++) {
    const cat = i % 2 ? "courses" : "transport";
    const m = -(15 + ((i * 7) % 6));
    base.push([String((i % 28) + 1).padStart(2, "0") + "/03/2026", "Op " + cat + " " + (i % 4), m.toFixed(2).replace(".", ","), cat]);
  }
  for (let k = 0; k < doublons; k++) base.push([...base[k * 3]]);
  for (let k = 0; k < x10; k++) { const l = [...base[k * 3 + 1]]; l[2] = (Number(l[2].replace(",", ".")) * 10).toFixed(2).replace(".", ","); l[1] = l[1] + " bis"; base.push(l); }
  return lignes.concat(base.map((b) => b.join(sep))).join("\n") + "\n";
}

test("relevé : lecture, totaux, lignes ignorées", async () => {
  const t = "Date;Libellé;Montant\n01/01/2026;A;10,50\n02/01/2026;B;-3,25\nxx/01/2026;C;1\n";
  const r = await R.releveControle(t);
  assert.equal(r.resultat.operations_lues, 2);
  assert.equal(r.resultat.lignes_ignorees.length, 1);
  assert.equal(r.resultat.total, 7.25);
  assert.equal(r.dossier.verification.ok, true);
});

test("relevé : copies exactes détectées", async () => {
  const r = await R.releveControle(releve(30, { doublons: 3 }));
  assert.equal(r.resultat.copies_exactes.length, 3);
});

test("relevé : sans anomalie, aucune copie signalée", async () => {
  const r = await R.releveControle(releve(30));
  assert.equal(r.resultat.copies_exactes.length, 0);
});

test("relevé : fichier vide ou sans colonnes -> erreur claire", async () => {
  await assert.rejects(() => R.releveControle("rien du tout"));
});

test("relevé : déterministe (même sceau deux fois)", async () => {
  const t = releve(25, { doublons: 2 });
  const a = await R.releveControle(t), b = await R.releveControle(t);
  assert.equal(a.dossier.sceau, b.dossier.sceau);
});

test("dossier : falsification détectée, sceau changé détecté", async () => {
  const a = await R.releveControle(releve(20));
  assert.equal((await R.verifierDossier(a.dossier)).ok, true);
  const f = structuredClone(a.dossier); f.chaine[1].operations_lues = 1;
  assert.equal((await R.verifierDossier(f)).ok, false);
  const s = structuredClone(a.dossier); s.sceau = "0".repeat(64);
  assert.equal((await R.verifierDossier(s)).ok, false);
  const o = structuredClone(a.dossier); o.chaine.reverse();
  assert.equal((await R.verifierDossier(o)).ok, false);
});

function courbe(f, n = 30, bruit = 0) {
  let s = "x,y\n";
  for (let i = 0; i < n; i++) { const x = i / 3; s += x + "," + (f(x) + bruit * Math.sin(i * 12.9898) ) + "\n"; }
  return s;
}

test("courbe : parabole -> degré 2 choisi, bat la droite sur les points cachés", async () => {
  const r = await R.courbeAjustee(courbe((x) => 2 + 0.5 * x + 0.3 * x * x));
  assert.equal(r.resultat.degre_choisi, 2);
  assert.ok(r.resultat.gain_vs_droite > 0.9);
});

test("courbe : droite -> degré 1 choisi (pas de complexité gratuite)", async () => {
  const r = await R.courbeAjustee(courbe((x) => 1 + 2 * x));
  assert.equal(r.resultat.degre_choisi, 1);
});

test("courbe : trop peu de points -> erreur", async () => {
  await assert.rejects(() => R.courbeAjustee("x,y\n1,1\n2,2\n"));
});

test("courbe : moindres carrés Cholesky retrouve les coefficients d'une droite", () => {
  const pts = [[0, 1], [1, 3], [2, 5], [3, 7]];
  const m = R.ajusterPolynome(pts, 1);
  for (const [x, y] of pts) assert.ok(Math.abs(m.predire(x) - y) < 1e-6);
});

test("formule : pendule exact, meilleur que la moyenne", async () => {
  const r = await R.formuleVerifiee("2*pi*sqrt(L/g)", "L,g,y\n1,9.81,2.006066\n2,9.81,2.837011\n0.5,9.81,1.418503\n1.5,9.81,2.4569");
  assert.ok(r.resultat.rmse_formule < 1e-3);
  assert.equal(r.resultat.meilleure_que_la_moyenne, true);
});

test("formule : variable sans colonne -> erreur", async () => {
  await assert.rejects(() => R.formuleVerifiee("a+b", "a,y\n1,2\n"));
});

test("certificat : lecture RSA 2048, exposé quantique, dates", async () => {
  const r = await R.certificatLu(cert, "2026-12-23T22:00:00Z");
  assert.equal(r.resultat.cle_publique, "RSA 2048");
  assert.match(r.resultat.exposition_quantique, /exposé/);
  assert.equal(r.resultat.expire, false);
  assert.equal(r.resultat.auto_emis, true);
});

test("certificat : expiré après sa fin de validité", async () => {
  const r = await R.certificatLu(cert, "2040-01-01T00:00:00Z");
  assert.equal(r.resultat.expire, true);
});

test("certificat : texte quelconque -> erreur", async () => {
  await assert.rejects(() => R.certificatLu("pas un certificat !!"));
});

test("adresses : valides, invalides, doublons", async () => {
  const r = await R.adressesControlees("11111111111111111111111111111111\n0OIl\n11111111111111111111111111111111\nabc");
  assert.equal(r.resultat.total, 4);
  assert.equal(r.resultat.invalides, 2);
  assert.equal(r.resultat.doublons, 1);
});

test("robots : GPTBot bloqué, les autres suivent *", async () => {
  const r = await R.accesRobots("User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nDisallow: /prive\n");
  const g = r.resultat.verdicts.find((v) => v.robot === "GPTBot");
  assert.equal(g.autorise, false);
  assert.equal(g.regle, "Disallow: /");
  assert.equal(r.resultat.verdicts.find((v) => v.robot === "ClaudeBot").autorise, true);
  const p = await R.accesRobots("User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nDisallow: /prive\n", "/prive/x");
  assert.equal(p.resultat.verdicts.find((v) => v.robot === "ClaudeBot").autorise, false);
});

test("autonomie : calcul exact 102,0 j et stress +25 %", async () => {
  const r = await R.autonomieTresorerie({ solde: "10000", depenses: "2500", reserve: "1000", obligations: "loyer;500" });
  assert.match(r.resultat.disponible, /8.500,00/);
  assert.equal(r.resultat.autonomie, "102,0 j");
  assert.equal(r.resultat.autonomie_si_depenses_plus_25, "81,6 j");
});

test("autonomie : montant invalide -> erreur", async () => {
  await assert.rejects(() => R.autonomieTresorerie({ solde: "abc", depenses: "1" }));
});

test("nuage 3D : GLB valide, déterministe", async () => {
  const t = "x,y,z,r,g,b\n0,0,0,255,0,0\n1,0,0,0,255,0\n0,1,0,0,0,255\n";
  const a = await R.nuageVersGlb(t), b = await R.nuageVersGlb(t);
  assert.equal(a.resultat.points, 3);
  assert.equal(a.resultat.validation.ok, true);
  assert.equal(a.resultat.empreinte_fichier, b.resultat.empreinte_fichier);
  assert.equal(String.fromCharCode(...a.fichier.slice(0, 4)), "glTF");
});

test("vérifier : dossier texte valide puis altéré", async () => {
  const a = await R.releveControle(releve(20));
  assert.equal((await R.verifierTexte(JSON.stringify(a.dossier))).resultat.valide, true);
  const f = structuredClone(a.dossier); f.chaine[0].points = 0; f.chaine[2].alerte = !f.chaine[2].alerte;
  assert.equal((await R.verifierTexte(JSON.stringify(f))).resultat.valide, false);
  await assert.rejects(() => R.verifierTexte("{"));
});
