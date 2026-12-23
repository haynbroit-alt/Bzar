// Pont JSON : lit {recettes:[{id, recette}], taches:[{id, entree}]} et exécute chaque recette sur chaque tâche.
import { executerRecette } from "./operateurs.js";
let brut = "";
for await (const c of process.stdin) brut += c;
const req = JSON.parse(brut);
const out = {};
for (const r of req.recettes) {
  out[r.id] = {};
  for (const t of req.taches) {
    let res;
    try {
      let minuteur;
      res = await Promise.race([executerRecette(r.recette, t.entree), new Promise((ok) => { minuteur = setTimeout(() => ok({ ok: false, erreur: "délai dépassé" }), 5000); })]);
      clearTimeout(minuteur);
    } catch (e) { res = { ok: false, erreur: String(e) }; }
    out[r.id][t.id] = res;
  }
}
process.stdout.write(JSON.stringify(out));
