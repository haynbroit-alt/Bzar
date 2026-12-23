
# Bras supplémentaire HORS protocole gelé : noyau avec bibliothèque (variante "complet"), la variante retenue l'ayant désactivée.
import sys, json
ICI="/workspace/bzar-v3/Bzar/recettes/noyau"
sys.path.insert(0, ICI)
import experience as E, noyau, taches
R=json.load(open(ICI+"/resultats_ab.json"))
m=[x for x in R["meta"] if x["variante"]["nom"]=="complet"][0]
dev=E.completer_glb(taches.generer(taches.FAMILLES_ENTRAINEMENT,3,101,E.cert))
# bibliothèque de développement : recettes de la variante complet qui réussissent au moins une instance
ev=E.evaluer(m["recettes"],dev)[1]
bib=[]
for f,ts in E.groupes(dev).items():
    s=sum(ev[t["id"]]["juste"] for t in ts)
    if m["recettes"].get(f) and s: bib.append({"famille":f,"consigne":ts[0]["consigne"],"recette":m["recettes"][f],"score":s/len(ts)})
test=E.completer_glb(taches.generer(taches.FAMILLES_TEST,6,303,E.cert))
gt=E.groupes(test); adapt={f:t[:3] for f,t in gt.items()}; final=[t for f,ts in gt.items() for t in ts[3:]]
cpt=noyau.Compteur(); j=[]
rn,_=E.resoudre_familles("noyau",adapt,cpt,m["variante"],graine=11,biblio_init=bib,journal=j)
ok,det=E.evaluer(rn,final)
R["supplement_hors_protocole"]={"noyau_avec_bibliotheque":{"ok":ok,"sur":len(final),"recettes":rn,"detail":det,"bibliotheque_initiale":len(bib),**cpt.stats()}}
json.dump(R,open(ICI+"/resultats_ab.json","w"),ensure_ascii=False,indent=1)
print("suppl",ok,len(final),cpt.stats(),len(bib))
