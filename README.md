# BZAR — chef-d'œuvre technique, expérience pour IA

Expérience de Qui : prendre le meilleur compartiment technique de chaque
dépôt (55 dépôts examinés, `INVENTAIRE.md`) + 30 projets locaux, les
connecter comme un puzzle, **sans logique métier**. Seule exigence :
ça fonctionne, prouvé par tests et mesures.

## Le site : l'objet décide de son apparence

Correction de Qui, à la lettre : ce n'est pas à l'agent de décider à
quoi ressemble le site, c'est l'objet BZAR qui décide. L'agent écrit
uniquement le mécanisme (transducteurs neutres : octet -> teinte,
octet -> forme, octet -> position, octet -> son). L'apparence est
générée par l'objet lui-même (`POST /api/apparence`,
`worker/modules/apparence.py`) : exécution des 85 pièces, contrats,
journal chaîné, empreinte et composition (graine tirée de
l'empreinte) déterminent contours, couleurs, positions, mouvements,
sons et ordre. Aucune forme imposée : pas de puzzle dessiné, pas de
spirale, pas de grille, pas de silhouette choisie par l'agent.
L'écran n'a pas de forme propre ; seule l'exécution de l'objet
produit ce qui apparaît, et ça peut ne ressembler à rien de connu.
Chaque mot
donne un site différent ; même mot = même site, reproductible par
l'empreinte et le `spec_hash`. Site vivant, pas statique :
https://bzar.lasto.workers.dev/

## L'objet (85 pièces, 3 niveaux)

```
entrée texte
  -> niveau 0 : 75 pièces indépendantes (snapshot commun)
  -> niveau 1 : 8 pièces consommatrices
  -> niveau 2 : 2 pièces finales (noyau souverain, QA)
  -> journal chaîné SHA-256 + empreinte finale revérifiable
```

Chaque pièce calcule/transforme/vérifie quelque chose de distinct :
preuve de travail, scène 72 points, projection 4D, anomalies MAD,
contre-exemple, SAT DPLL exact, prédiction + MAE, argent exact en
rationnels, robots.txt, statut de registre, Dijkstra, Merkle, chi2,
partie double, commission exacte, consensus, ablation… (liste complète
dans `bzar/manifest.json`).

## Architecture v2

- **`bzar/contracts.py`** — contrats typés dérivés du code réel par AST :
  `requires` (clés lues), `provides` (clés écrites), `optional_requires`
  (entrées externes lues via `ctx.get`, défaut dans la pièce),
  provenance, capacité, types d'entrée/sortie observés en échantillon.
- **`bzar/engine.py`** — moteur DAG : niveaux topologiques, exécution
  parallèle sur snapshot, fusion et journal en ordre canonique =>
  **même empreinte quel que soit l'ordre d'achèvement**. Isolation des
  pannes : une pièce qui casse est chaînée en erreur honnête, l'objet
  continue. `replay()` ré-exécute depuis le journal et compare tout.
- **`bzar/verifier.py`** — vérificateur **indépendant** (stdlib seule,
  aucun import BZAR) : recalcule chaque maillon
  `sha256(prev|seq|piece|status|detail|delta_hash)` et l'empreinte.
- **`bzar/compose.py`** — composition automatique pour IA :
  `validate_chain`, `generate_chain` (chaînes valides jusqu'aux 85
  pièces), `evolve` (mutation/sélection, fitness = types + provenances
  + provides + connexions réelles entre pièces).
- **`bzar/cli.py`** — interface MCP-like JSON-RPC 2.0 stdin/stdout :
  `initialize`, `tools/list`, `tools/call`
  (describe / run / compose / validate / replay / verify).
- **`bzar/manifest.json`** — auto-description machine-lisible des
  85 pièces (capacités, types, provenance).
- **`index.html`** — page téléphone : centre vide, un bouton
  « Assembler », les 85 pièces se connectent en direct, empreinte.
  Visualisation ; le moteur Python fait foi.
- **`benchmarks/bench.py`** — mesures réelles, sortie JSON.

## Lancer

```bash
python3 -m bzar            # JSON-RPC ligne par ligne (pour IA)
python3 bzar/pieces.py "mon-texte"          # parcours séquentiel v1
python3 -m unittest discover -s tests -v    # 22 tests
python3 benchmarks/bench.py                 # mesures JSON
python3 bzar/verifier.py resultat.json      # vérification indépendante
# téléphone : ouvrir index.html, un champ, un bouton « Assembler »
```

Zéro dépendance, Python 3 stdlib seulement, zéro dépense.

## Preuves mesurées (machine locale, 23/12/2026)

- 22 tests verts : chaque pièce individuellement, parcours 85,
  déterminisme parallèle (1/3/8/16 workers) = séquentiel, isolation
  de panne, rejeu exact, journal falsifié rejeté, composition valide
  (5/12/30/85), évolution déterministe, fuzz (vide, emoji, 5 000 car.).
- `run_dag` 85 pièces : ~31 ms séquentiel, ~37 ms parallèle (×0,85 :
  les pièces sont trop petites, le parallélisme coûte plus qu'il ne
  rapporte ici — dit net, le déterminisme est le gain, pas la vitesse).
- `generate_chain(85)` ~31 ms ; `evolve` 12 pièces/30 générations
  ~430 ms, score 82 -> 90 (seed 0), 82 -> 94 (seed 7).
- `verify_journal` 85 entrées : ~0,23 ms.
- Page téléphone : 85 labels identiques au moteur, assemblage simulé
  de bout en bout, empreinte JS = empreinte Python sur même payload.

## Honnêteté

- Code **original** : aucun code de dépôt privé copié (Bzar est public).
  Compartiments réimplémentés en miniature, provenance dans l'inventaire.
- 55 dépôts retournés par GitHub ; arborescence lue pour 49,
  métadonnées seulement pour 6 après un 429 (requêtes arrêtées).
- 12 arêtes du DAG cassées et notées (`stats.aretes_cassees`) :
  fournisseur après consommateur dans l'ordre d'origine (`pow`,
  `anomalies`) ; la scène reste dérivée de l'entrée, comme en v1.
- Les pièces lisant le journal voient les niveaux précédents seulement.
- `skipped` ne se déclenche pas avec les 85 pièces réelles (aucune
  lecture directe non gardée) ; mécanisme testé sur spec synthétique.
- Page téléphone non capturée dans un vrai navigateur (aucun headless
  local) : non-débordement garanti par construction, à confirmer sur
  le téléphone de Qui.
- Aucune logique métier, aucune valeur revendiquée : expérience
  technique, les pièces se connectent et l'objet fonctionne.

## BZAR v3 — l'objet puzzle

La v3 garde le moteur v2 intact (DAG déterministe, journal chaîné SHA-256,
vérificateur indépendant) et ajoute `bzar/v3/` : 42 pièces dont 40 sont la
technologie réelle et complète copiée depuis 40 dépôts (voir
`bzar/v3/SOURCES.json`), plus 2 pièces de Bzar (socle, scellement).

Chaque technologie tourne dans son langage d'origine :

| Langage | Exécution | Pièces |
|---|---|---|
| Python | import du module vendored | 25 |
| JavaScript | sous-processus Node (`bridges/js_bridge.mjs`) | 14 |
| HTML + JavaScript | script extrait de la page, exécuté par Node | 1 |
| Go | binaire `origen` compilé depuis les sources vendored | 1 |
| Rust | binaire `knolo_verify` compilé depuis le crate vendored | 1 |

Ordre d'exécution (5 niveaux) : socle → producteurs → consommateurs
(clip_preuve, compta, crawler) → quitus (ATTEST sur les pièces présentes) →
scellement. Si un producteur tombe, ses consommateurs sont sautés, jamais
réussis par défaut ; le journal reste vérifiable.

### Lancer

    pip install -r requirements-v3.txt
    python -m bzar.v3 run bzar --sortie run.json
    python -m bzar.v3 verify run.json
    python -m bzar.v3 replay run.json
    python -m bzar.v3 manifest

Outils externes : Node, Go, Cargo (compilation hors ligne). Les binaires
compilés vont dans le dossier temporaire (ou `BZAR_V3_CACHE`), jamais dans le dépôt.

### Tests et mesures

    python -m unittest discover -s tests      # v2 + v3
    python benchmarks/bench_v3.py             # écrit benchmarks/v3_resultats.json

### Licences

knolo-core est un fork de HiveForensics-AI/knolo-core, sous licence Apache-2.0
(`bzar/v3/vendor/knolo/LICENSE`). Les autres licences présentes dans les dépôts
d'origine sont conservées à côté du code copié.
