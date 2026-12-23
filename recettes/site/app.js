import * as R from "./recettes/recettes.js";

const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const fmt = (x, n = 4) => (typeof x === "number" ? (Number.isInteger(x) ? String(x) : String(Number(x.toPrecision(n)))) : String(x ?? "–"));

const EXEMPLE_RELEVE = [
"Date;Libellé;Montant;Catégorie",
"02/03/2026;Courses marché;-23,40;courses",
"03/03/2026;Métro;-17,00;transport",
"05/03/2026;Courses supermarché;-21,80;courses",
"06/03/2026;Bus;-19,50;transport",
"08/03/2026;Courses marché;-24,10;courses",
"09/03/2026;Métro;-16,20;transport",
"11/03/2026;Courses supermarché;-22,60;courses",
"12/03/2026;Bus;-18,90;transport",
"14/03/2026;Courses marché;-23,00;courses",
"15/03/2026;Métro;-17,40;transport",
"15/03/2026;Métro;-17,40;transport",
"17/03/2026;Courses supermarché;-218,00;courses",
"19/03/2026;Salaire;1850,00;salaire",
"20/03/2026;Bus;-18,10;transport",
"22/03/2026;Courses marché;-22,20;courses",
"24/03/2026;Métro;-16,80;transport",
"26/03/2026;Courses supermarché;-21,10;courses",
"28/03/2026;Bus;-19,00;transport",
"30/03/2026;Courses marché;-23,70;courses",
"31/03/2026;Métro;-17,10;transport"].join("\n");

function exempleCourbe() {
  let s = "x,y";
  for (let i = 0; i < 30; i++) { const x = i / 3; s += "\n" + x.toFixed(3) + "," + (1.5 + 0.8 * x + 0.25 * x * x + 0.02 * Math.sin(i * 7)).toFixed(4); }
  return s;
}
function exempleNuage() {
  let s = "x,y,z,r,g,b";
  for (let i = 0; i < 400; i++) { const t = i / 12; s += "\n" + (Math.cos(t) * (1 + t / 20)).toFixed(3) + "," + (Math.sin(t) * (1 + t / 20)).toFixed(3) + "," + (t / 8).toFixed(3) + "," + Math.round(120 + 135 * (i / 400)) + "," + Math.round(200 - 120 * (i / 400)) + ",255"; }
  return s;
}

const RECETTES = [
  { id: "releve-controle", ico: "🧾", titre: "Relevé contrôlé et scellé", desc: "Lit un relevé CSV, repère les copies exactes, les montants dix fois trop grands et les montants inhabituels, puis scelle le résultat.",
    ingredients: ["lecture CSV", "contrôle qualité de journal", "écart robuste", "chaîne de scellement SHA-256"],
    champs: [{ nom: "texte", type: "fichier", label: "Relevé CSV (collez ou déposez un fichier)", exemple: () => EXEMPLE_RELEVE }] },
  { id: "courbe-ajustee", ico: "📈", titre: "Courbe ajustée, jugée et prouvée", desc: "Ajuste des polynômes sur vos mesures, choisit le degré sur des points cachés, le compare à la droite, puis scelle le résultat.",
    ingredients: ["lecture CSV", "moindres carrés par Cholesky", "partage en points cachés", "chaîne de scellement SHA-256"],
    champs: [{ nom: "texte", type: "fichier", label: "Mesures : une ligne d'en-tête puis x,y par ligne", exemple: exempleCourbe }] },
  { id: "formule-verifiee", ico: "🧮", titre: "Formule vérifiée sur des mesures", desc: "Évalue votre formule sur chaque ligne de mesures et compare son erreur à celle d'une simple moyenne.",
    ingredients: ["lecture CSV", "analyse et évaluation d'expressions", "chaîne de scellement SHA-256"],
    champs: [{ nom: "formule", type: "texte", label: "Formule", exemple: () => "2*pi*sqrt(L/g)" }, { nom: "texte", type: "fichier", label: "Mesures : colonnes des variables + colonne y", exemple: () => "L,g,y\n1,9.81,2.0061\n2,9.81,2.8370\n0.5,9.81,1.4185\n1.5,9.81,2.4569\n3,9.81,3.4744" }] },
  { id: "certificat-lu", ico: "🔐", titre: "Certificat lu", desc: "Lit un certificat X.509 : clé, signature, dates, jours avant expiration et exposition aux futurs ordinateurs quantiques.",
    ingredients: ["lecture X.509", "chaîne de scellement SHA-256"],
    champs: [{ nom: "texte", type: "fichier", label: "Certificat PEM", exemple: async () => (await fetch("./ingredients/certificat-test.pem")).text() }] },
  { id: "adresses-controlees", ico: "✅", titre: "Adresses contrôlées", desc: "Vérifie une liste d'adresses en base58 (32 octets), explique chaque refus et repère les doublons.",
    ingredients: ["décodage base58", "chaîne de scellement SHA-256"],
    champs: [{ nom: "texte", type: "fichier", label: "Une adresse par ligne", exemple: () => "11111111111111111111111111111111\nTokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA\n0OIlInvalide\nTokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA\nabc" }] },
  { id: "acces-robots", ico: "🤖", titre: "Accès des robots d'IA", desc: "Lit un robots.txt et dit, robot par robot, qui peut visiter une page selon la norme RFC 9309.",
    ingredients: ["analyse robots.txt", "chaîne de scellement SHA-256"],
    champs: [{ nom: "texte", type: "fichier", label: "Contenu du robots.txt", exemple: () => "User-agent: GPTBot\nDisallow: /\n\nUser-agent: CCBot\nDisallow: /\n\nUser-agent: *\nDisallow: /prive\nAllow: /\n\nSitemap: https://exemple.fr/sitemap.xml" }, { nom: "chemin", type: "texte", label: "Page à tester", exemple: () => "/" }] },
  { id: "autonomie-tresorerie", ico: "💶", titre: "Autonomie de trésorerie exacte", desc: "Calcule combien de jours une trésorerie tient, au millionième près, et ce qui se passe si les dépenses montent de 25 %.",
    ingredients: ["montants exacts", "calcul d'autonomie", "chaîne de scellement SHA-256"],
    champs: [{ nom: "solde", type: "texte", label: "Solde disponible", exemple: () => "10000" }, { nom: "depenses", type: "texte", label: "Dépenses mensuelles", exemple: () => "2500" }, { nom: "reserve", type: "texte", label: "Réserve à garder (facultatif)", exemple: () => "1000" }, { nom: "obligations", type: "zone", label: "Engagements à payer, un par ligne : libellé;montant (facultatif)", exemple: () => "loyer;500\nfournisseur;250,50" }] },
  { id: "nuage-3d", ico: "🧊", titre: "Nuage de points vers fichier 3D", desc: "Transforme des points x, y, z (couleur facultative) en fichier .glb lisible par les visionneuses 3D, puis le valide.",
    ingredients: ["lecture CSV", "export glTF binaire", "validation GLB", "chaîne de scellement SHA-256"],
    champs: [{ nom: "texte", type: "fichier", label: "Points : x,y,z ou x,y,z,r,g,b", exemple: exempleNuage }] },
  { id: "verifier-dossier", ico: "🛡️", titre: "Vérifier un dossier scellé", desc: "Recalcule la chaîne SHA-256 d'un dossier produit par une recette et détecte toute modification.",
    ingredients: ["chaîne de scellement SHA-256"],
    champs: [{ nom: "texte", type: "fichier", label: "Dossier JSON téléchargé depuis une recette", exemple: async () => JSON.stringify((await R.releveControle(EXEMPLE_RELEVE)).dossier, null, 1) }] },
];

const INGREDIENTS = [
  ["Lecture de relevés CSV", "Lit un CSV avec « ; », « , » ou tabulation, reconnaît dates et montants en français ou en anglais.", "JavaScript", "navigateur"],
  ["Contrôle qualité de journal", "Repère les copies exactes et les montants dix fois trop grands.", "JavaScript", "navigateur"],
  ["Chaîne de scellement SHA-256", "Scelle des enregistrements en chaîne et vérifie qu'aucun n'a été modifié.", "JavaScript", "navigateur"],
  ["Moindres carrés par Cholesky", "Algèbre linéaire : factorisation de Cholesky et résolution de systèmes.", "JavaScript", "navigateur"],
  ["Expressions symboliques", "Analyse une formule texte et l'évalue sans eval().", "JavaScript", "navigateur"],
  ["Lecture X.509", "Lit un certificat : clé, signature, dates, exposition quantique.", "JavaScript", "navigateur"],
  ["Décodage base58", "Décode et valide une adresse encodée en base58.", "JavaScript", "navigateur"],
  ["Analyse robots.txt", "Applique la norme RFC 9309 pour dire si un robot est autorisé.", "JavaScript", "navigateur"],
  ["Montants exacts", "Montants en entiers, sans virgule flottante.", "JavaScript", "navigateur"],
  ["Calcul d'autonomie", "Jours de trésorerie restants, engagements et scénario de stress.", "JavaScript", "navigateur"],
  ["Export glTF binaire", "Produit un fichier 3D .glb et le valide.", "JavaScript", "navigateur"],
  ["Montants en centimes", "Conversion exacte en centimes et format monétaire.", "Python", "machine"],
  ["Retrait des courriels", "Retire les adresses électroniques d'un texte ou d'un jeu de données.", "Python", "machine"],
  ["Solveur SAT", "Solveur CDCL : trouve une solution ou prouve qu'il n'y en a pas.", "Python", "machine"],
  ["Intervalle de confiance bootstrap", "Bootstrap par grappes, déterministe.", "Python", "machine"],
  ["Journal de transparence", "Arbre de Merkle RFC 6962 : preuves d'inclusion et de cohérence.", "Python", "machine"],
  ["Recherche de contre-exemple", "Cherche un contre-exemple fini à une affirmation.", "Go", "machine"],
  ["Vérification d'image de connaissance", "Vérifie l'intégrité d'une image de connaissance.", "Rust", "machine"],
];

let courante = null;
const cartes = $("#cartes");
cartes.innerHTML = RECETTES.map((r) => '<button type="button" class="carte" role="listitem" data-id="' + r.id + '"><span class="ico" aria-hidden="true">' + r.ico + '</span><span><h3>' + esc(r.titre) + '</h3><p>' + esc(r.desc) + '</p></span></button>').join("");
$("#liste-ingredients").innerHTML = INGREDIENTS.map(([n, d, l, o]) => '<div class="ing"><b>' + esc(n) + '</b><span>' + esc(d) + '</span><br><em>' + esc(l) + ' · ' + (o === "navigateur" ? "utilisé dans les recettes du site" : "disponible sur la machine") + '</em></div>').join("");
$("#s-ing").textContent = INGREDIENTS.length;

function champHtml(c) {
  if (c.type === "texte") return '<label>' + esc(c.label) + '<input type="text" name="' + c.nom + '" autocomplete="off" spellcheck="false"></label>';
  return '<label>' + esc(c.label) + '<textarea name="' + c.nom + '" spellcheck="false"></textarea>' + (c.type === "fichier" ? '<input type="file" data-cible="' + c.nom + '" aria-label="Charger un fichier">' : "") + '</label>';
}

function ouvrir(id) {
  courante = RECETTES.find((r) => r.id === id);
  document.querySelectorAll(".carte").forEach((c) => c.classList.toggle("active", c.dataset.id === id));
  $("#atelier").hidden = false;
  $("#a-sur").textContent = "Recette · exécutée dans votre navigateur";
  $("#a-titre").textContent = courante.titre;
  $("#a-desc").textContent = courante.desc;
  $("#a-ingredients").innerHTML = courante.ingredients.map((i) => '<span class="puce">' + esc(i) + '</span>').join("");
  $("#a-form").innerHTML = courante.champs.map(champHtml).join("");
  $("#a-resultat").hidden = true; $("#a-erreur").hidden = true;
  $("#a-form").querySelectorAll("input[type=file]").forEach((inp) => inp.addEventListener("change", async () => {
    const f = inp.files[0]; if (!f) return;
    $("#a-form").elements[inp.dataset.cible].value = await f.text();
  }));
  $("#atelier").scrollIntoView({ behavior: "smooth", block: "start" });
}
cartes.addEventListener("click", (e) => { const b = e.target.closest(".carte"); if (b) ouvrir(b.dataset.id); });
$("#a-fermer").addEventListener("click", () => { $("#atelier").hidden = true; courante = null; document.querySelectorAll(".carte").forEach((c) => c.classList.remove("active")); });

async function exemple() {
  if (!courante) return;
  for (const c of courante.champs) $("#a-form").elements[c.nom].value = await c.exemple();
}
$("#a-exemple").addEventListener("click", exemple);

function kpi(v, l, cls = "") { return '<div class="kpi ' + cls + '"><b>' + esc(v) + '</b><span>' + esc(l) + '</span></div>'; }
function table(cols, rows) {
  if (!rows.length) return "";
  const val = (c, r) => esc(typeof c[0] === "function" ? c[0](r) : r[c[0]]);
  if (window.innerWidth < 720 && cols.length >= 4) {
    return '<div class="fiches">' + rows.map((r) => '<div class="fiche"><div class="fiche-tete"><b>' + val(cols[2], r) + '</b><span>' + val(cols[cols.length - 1], r) + '</span></div><div class="fiche-corps">' + cols.slice(0, 2).concat(cols.slice(3, -1)).map((c) => '<span><i>' + esc(c[1]) + '</i> ' + val(c, r) + '</span>').join("") + '</div></div>').join("") + '</div>';
  }
  return '<div class="defile"><table class="tableau"><thead><tr>' + cols.map((c) => '<th>' + esc(c[1]) + '</th>').join("") + '</tr></thead><tbody>' + rows.map((r) => '<tr>' + cols.map((c) => '<td>' + val(c, r) + '</td>').join("") + '</tr>').join("") + '</tbody></table></div>';
}
function telecharger(nom, contenu, type = "application/json") {
  const blob = new Blob([contenu], { type });
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = nom; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

function dossierHtml(d) {
  if (!d) return "";
  const ok = d.verification?.ok;
  return '<div class="dossier ' + (ok ? "" : "ko") + '"><b>' + (ok ? "Dossier scellé et vérifié" : "Dossier non valide") + '</b> · ' + d.chaine.length + ' maillons SHA-256<div class="sceau">sceau ' + esc(d.sceau) + '</div>' +
  '<ol class="liste-simple">' + d.chaine.map((m) => '<li>' + esc(m.etape) + ' <span class="doux mono">' + esc(String(m.hash).slice(0, 12)) + '</span></li>').join("") + '</ol>' +
  '<div class="actions"><button type="button" class="bouton" data-dl-dossier>Télécharger le dossier</button><button type="button" class="bouton" data-falsif>Modifier un maillon pour tester</button></div><div data-verdict class="doux"></div></div>';
}

function dessinerCourbe(canvas, points, courbe, coupe) {
  const ctx = canvas.getContext("2d");
  const dpr = devicePixelRatio || 1;
  const W = canvas.width = canvas.clientWidth * dpr, H = canvas.height = 240 * dpr;
  const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]).concat(courbe.map((p) => p[1]));
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const px = (x) => 30 * dpr + ((x - x0) / (x1 - x0 || 1)) * (W - 45 * dpr);
  const py = (y) => H - 25 * dpr - ((y - y0) / (y1 - y0 || 1)) * (H - 40 * dpr);
  ctx.clearRect(0, 0, W, H);
  if (coupe !== undefined && points[coupe]) { ctx.fillStyle = "rgba(240,164,58,.08)"; const cx = px(points[coupe][0]); ctx.fillRect(cx, 0, W - cx, H); }
  ctx.strokeStyle = "#f5d547"; ctx.lineWidth = 2.5 * dpr; ctx.beginPath();
  courbe.forEach(([x, y], i) => (i ? ctx.lineTo(px(x), py(y)) : ctx.moveTo(px(x), py(y)))); ctx.stroke();
  points.forEach(([x, y], i) => { ctx.fillStyle = coupe !== undefined && i >= coupe ? "#f0a43a" : "#5aa9ff"; ctx.beginPath(); ctx.arc(px(x), py(y), 3.5 * dpr, 0, Math.PI * 2); ctx.fill(); });
}

function afficher(id, sortie) {
  const r = sortie.resultat;
  let h = "";
  if (id === "releve-controle") {
    h = '<div class="kpis">' + kpi(r.operations_lues, "opérations lues") + kpi(fmt(r.total), "total") + kpi(r.copies_exactes.length, "copies exactes", r.copies_exactes.length ? "alerte" : "bon") + kpi(r.montants_dix_fois_trop_grands.length, "montants ×10", r.montants_dix_fois_trop_grands.length ? "alerte" : "bon") + '</div>';
    if (r.periode) h += '<p class="doux">Période : ' + esc(r.periode[0]) + ' → ' + esc(r.periode[1]) + ' · entrées ' + fmt(r.entrees) + ' · sorties ' + fmt(r.sorties) + ' · lignes ignorées : ' + r.lignes_ignorees.length + '</p>';
    h += table([["ligne", "Ligne"], ["date", "Date"], ["libelle", "Libellé"], ["montant", "Montant"], [() => "copie exacte", "Anomalie"]], r.copies_exactes);
    h += table([["ligne", "Ligne"], ["date", "Date"], ["libelle", "Libellé"], ["montant_lu", "Montant lu"], ["montant_corrige", "Divisé par 10"], [() => "montant ×10 probable", "Anomalie"]], r.montants_dix_fois_trop_grands);
    h += table([["ligne", "Ligne"], ["date", "Date"], ["libelle", "Libellé"], ["montant", "Montant"], [() => "montant inhabituel", "Anomalie"]], r.montants_inhabituels);
    if (!r.copies_exactes.length && !r.montants_dix_fois_trop_grands.length && !r.montants_inhabituels.length) h += '<p class="doux">Aucune anomalie repérée.</p>';
  } else if (id === "courbe-ajustee") {
    h = '<canvas class="graphe" id="graphe-courbe" aria-label="Mesures et courbe ajustée"></canvas><p class="doux">Points bleus : utilisés pour ajuster. Points orange (zone teintée) : cachés pendant le choix du degré. Courbe jaune : modèle final.</p>';
    h += '<div class="kpis">' + kpi(r.points, "points") + kpi(r.degre_choisi, "degré choisi") + kpi(Math.round(r.gain_vs_droite * 1000) / 10 + " %", "gain d'erreur vs la droite") + kpi(fmt(r.rmse_final_tous_points), "erreur finale (RMSE)") + '</div>';
    h += table([["degre", "Degré"], ["rmse_sur_points_caches", "Erreur sur les points cachés"]], r.comparaison);
    h += '<p class="doux">' + esc(r.partage.regle) + '. ' + esc(r.avertissement) + '</p>';
  } else if (id === "formule-verifiee") {
    h = '<div class="kpis">' + kpi(r.lignes_evaluees, "lignes évaluées") + kpi(fmt(r.rmse_formule), "erreur de la formule") + kpi(fmt(r.rmse_reference_moyenne, 5), "erreur de la moyenne") + kpi(r.meilleure_que_la_moyenne ? "oui" : "non", "mieux que la moyenne", r.meilleure_que_la_moyenne ? "bon" : "alerte") + '</div>';
    h += table([["ligne", "Ligne"], ["mesure", "Mesure"], ["prevu", "Formule"], ["ecart", "Écart"]], r.lignes.slice(0, 50));
  } else if (id === "certificat-lu") {
    h = '<div class="kpis">' + kpi(r.cle_publique, "clé publique") + kpi(r.signature, "signature") + kpi(r.jours_avant_expiration ?? "–", "jours avant expiration", r.expire ? "alerte" : "bon") + kpi(r.auto_emis ? "oui" : "non", "auto-signé") + '</div>';
    h += '<p><b>' + esc(r.exposition_quantique) + '</b></p>';
    h += table([[(x) => x[0], "Champ"], [(x) => x[1], "Valeur"]], [["Sujet", r.sujet], ["Émetteur", r.emetteur], ["Début", r.debut_validite], ["Fin", r.fin_validite], ["Noms DNS", (r.noms_dns || []).join(", ") || "–"], ["N° de série", r.numero_serie]]);
    h += '<p class="doux">' + esc(r.limites) + '</p>';
  } else if (id === "adresses-controlees") {
    h = '<div class="kpis">' + kpi(r.total, "lignes") + kpi(r.valides, "valides", "bon") + kpi(r.invalides, "invalides", r.invalides ? "alerte" : "") + kpi(r.doublons, "doublons", r.doublons ? "alerte" : "") + '</div>';
    h += table([["ligne", "Ligne"], ["adresse", "Adresse"], [(x) => (x.valide ? "valide" : "invalide"), "État"], [(x) => [x.raison, x.doublon ? "doublon" : null].filter(Boolean).join(" · ") || "–", "Détail"]], r.details);
  } else if (id === "acces-robots") {
    h = '<div class="kpis">' + kpi(r.chemin, "page testée") + kpi(r.robots_autorises, "robots autorisés", "bon") + kpi(r.robots_bloques, "robots bloqués", r.robots_bloques ? "alerte" : "") + kpi(r.groupes, "groupes de règles") + '</div>';
    h += table([["robot", "Robot"], [(x) => (x.autorise ? "autorisé" : "bloqué"), "Verdict"], [(x) => x.groupe ?? "aucune règle", "Groupe"], [(x) => x.regle ?? "–", "Règle"]], r.verdicts);
  } else if (id === "autonomie-tresorerie") {
    h = '<div class="kpis">' + kpi(r.disponible, "disponible") + kpi(r.autonomie ?? "–", "autonomie", "bon") + kpi(r.autonomie_si_depenses_plus_25 ?? "–", "si dépenses +25 %") + kpi(r.deficit, "déficit") + '</div>';
    h += '<p class="doux">Solde ' + esc(r.solde) + ' · engagements ' + esc(r.engagements_ouverts) + ' · réserve ' + esc(r.reserve) + '. ' + esc(r.convention) + '</p>';
  } else if (id === "nuage-3d") {
    h = '<div class="kpis">' + kpi(r.points, "points") + kpi(r.octets, "octets") + kpi(r.validation?.ok ? "valide" : "invalide", "fichier 3D", r.validation?.ok ? "bon" : "alerte") + '</div><p class="doux">' + esc(r.format) + ' · empreinte <span class="mono">' + esc(r.empreinte_fichier) + '</span></p><div class="actions"><button type="button" class="bouton primaire" data-dl-glb>Télécharger le .glb</button></div>';
  } else if (id === "verifier-dossier") {
    h = '<div class="kpis">' + kpi(r.valide ? "intact" : "modifié", "état du dossier", r.valide ? "bon" : "alerte") + kpi(r.maillons, "maillons") + kpi(r.recette ?? "–", "recette d'origine") + '</div>';
    if (r.sceau_recalcule) h += '<p class="doux">Sceau recalculé : <span class="mono">' + esc(r.sceau_recalcule) + '</span></p>';
    if (r.erreurs?.length) h += '<ul class="liste-simple">' + r.erreurs.map((e) => '<li>' + esc(e) + '</li>').join("") + '</ul>';
  }
  h += dossierHtml(sortie.dossier);
  const z = $("#a-resultat"); z.innerHTML = h; z.hidden = false;
  if (id === "courbe-ajustee") dessinerCourbe($("#graphe-courbe"), sortie.points, r.courbe, r.partage.ajustement);
  z.querySelector("[data-dl-dossier]")?.addEventListener("click", () => telecharger("bzar-dossier-" + id + ".json", JSON.stringify(sortie.dossier, null, 1)));
  z.querySelector("[data-dl-glb]")?.addEventListener("click", () => telecharger("bzar-nuage.glb", sortie.fichier, "model/gltf-binary"));
  z.querySelector("[data-falsif]")?.addEventListener("click", async () => {
    const f = structuredClone(sortie.dossier);
    const m = f.chaine[Math.min(1, f.chaine.length - 1)];
    const k = Object.keys(m).find((x) => !["hash", "prevHash", "seq"].includes(x));
    m[k] = typeof m[k] === "number" ? m[k] + 1 : String(m[k]) + " (modifié)";
    const v = await R.verifierDossier(f);
    const el = z.querySelector("[data-verdict]");
    el.textContent = v.ok ? "Modification non détectée" : "Modification détectée : " + v.errors[0];
    el.style.color = v.ok ? "var(--err)" : "var(--skip)";
  });
}

async function lancer() {
  if (!courante) return;
  $("#a-erreur").hidden = true;
  const e = {};
  for (const c of courante.champs) e[c.nom] = $("#a-form").elements[c.nom].value;
  try {
    const sortie = await R.RECETTES[courante.id](e);
    afficher(courante.id, sortie);
  } catch (err) {
    $("#a-resultat").hidden = true;
    $("#a-erreur").textContent = err?.message || String(err);
    $("#a-erreur").hidden = false;
  }
}
$("#a-lancer").addEventListener("click", lancer);

async function noyau() {
  try {
    const d = await (await fetch("./data/noyau.json")).json();
    const t = d.test;
    const noms = { appel_unique: "Un seul appel au modèle", recette_fixe: "Recette écrite à la main", noyau: "Noyau (variante retenue, sans bibliothèque)", noyau_avec_bibliotheque: "Noyau avec bibliothèque (essai ajouté après, hors protocole)" };
    t.noyau_avec_bibliotheque = d.supplement_hors_protocole.noyau_avec_bibliotheque;
    let h = '<div class="carte-h ko"><h3>Verdict : échec pour l\'instant</h3><p>Le noyau ne fait pas mieux qu\'un seul appel à l\'IA sur les tâches gardées de côté, et la bibliothèque le dégrade.</p></div>';
    h += '<h3>Familles de tâches jamais vues · ' + esc(t.appel_unique.sur) + ' instances de test final</h3><div class="barres">';
    for (const k of ["appel_unique", "noyau", "noyau_avec_bibliotheque", "recette_fixe"]) {
      if (!t[k]) continue;
      h += '<div class="barre"><span>' + esc(noms[k]) + '</span><b>' + t[k].ok + '/' + t[k].sur + '</b><div class="piste"><div class="remplissage" style="width:' + (100 * t[k].ok) / t[k].sur + '%"></div></div></div>';
    }
    h += '</div>';
    const fams = Object.keys(d.par_famille.appel_unique || {});
    h += table([[(x) => x, "Famille"], ...["appel_unique", "noyau"].map((k) => [(x) => (d.par_famille[k]?.[x] ?? "–") + "/3", k === "noyau" ? "Noyau" : "Un appel"])], fams);
    h += '<h3>Méta-boucle sur les tâches de développement</h3>' + table([[(x) => x.variante.nom, "Façon de travailler"], [(x) => x.dev_ok + "/" + x.sur, "Réussies"], ["appels_llm", "Appels au modèle"]], d.meta);
    h += '<p class="doux"><a href="./DOSSIER_ARXIV.md">Dossier arXiv (105 références vérifiées)</a> · <a href="./data/criteres_geles.json">Critères gelés</a></p><p class="doux">La recette écrite à la main réussit par construction la famille « taille_glb » : sa propre sortie sert de réponse attendue.</p><p class="doux">Variante retenue : <b>' + esc(d.variante_choisie) + '</b>. Modèle : ' + esc(d.modele) + '. Critères gelés avant l\'expérience (empreinte ' + esc(d.criteres_sha256.slice(0, 12)) + ').</p>';
    if (t.noyau.recettes) {
      h += '<h3>Recettes composées par le noyau</h3>' + Object.entries(t.noyau.recettes).map(([f, r]) => '<p><b>' + esc(f) + '</b><br><span class="mono doux">' + esc(JSON.stringify(r)) + '</span></p>').join("");
    }
    $("#noyau-resultats").innerHTML = h;
  } catch { $("#noyau-resultats").innerHTML = '<p class="doux">Résultats pas encore disponibles.</p>'; }
}

async function infos() {
  try { const d = await (await fetch("./data/tests.json")).json(); $("#s-tests").textContent = d.reussis + "/" + d.total;
    $("#prouve").innerHTML = d.prouve.map((x) => '<li>' + esc(x) + '</li>').join("");
    $("#pas-prouve").innerHTML = d.pas_prouve.map((x) => '<li>' + esc(x) + '</li>').join("");
  } catch {}
}

noyau(); infos();
const q = new URLSearchParams(location.search);
if (q.get("recette")) { ouvrir(q.get("recette")); if (q.get("exemple") !== "0") { await exemple(); if (q.get("lancer") !== "0") await lancer(); } }
document.documentElement.dataset.pret = "1";
