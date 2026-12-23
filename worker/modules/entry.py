from workers import WorkerEntrypoint, Response
from urllib.parse import urlparse, parse_qs
import json
from pieces import TOTAL_PIECES
from contracts import MANIFEST
from engine import run_dag, replay
from compose import generate_chain, validate_chain, fitness, evolve
from verifier import verify_journal
from page import PAGE_HTML
from apparence import generer_apparence
def _json_resp(obj,status=200):
    return Response.json(obj,status=status,headers={"access-control-allow-origin":"*","cache-control":"no-store"})
class Default(WorkerEntrypoint):
    async def fetch(self,request):
        parsed=urlparse(request.url);path=parsed.path.rstrip("/") or "/";method=request.method
        if method=="OPTIONS":
            return Response("",status=204,headers={"access-control-allow-origin":"*","access-control-allow-methods":"GET,POST,OPTIONS","access-control-allow-headers":"content-type"})
        try:
            if path=="/" and method=="GET":
                return Response(PAGE_HTML,headers={"content-type":"text/html; charset=utf-8","cache-control":"no-store"})
            if path=="/api/health": return _json_resp({"ok":True,"service":"BZAR","pieces":TOTAL_PIECES,"dynamic":True})
            if path=="/api/manifest" and method=="GET": return _json_resp(MANIFEST)
            body={}
            if method=="POST":
                raw=await request.text(); body=json.loads(raw) if raw else {}
                if not isinstance(body,dict): raise ValueError("objet JSON attendu")
            if path=="/api/run" and method in ("GET","POST"):
                entree=str(body.get("input",parse_qs(parsed.query).get("input",["bzar"])[0]))[:5000]
                result=run_dag(entree,piece_ids=body.get("pieces") or body.get("piece_ids"),parallel=False)
                result["verification"]=verify_journal(result); return _json_resp(result)
            if path=="/api/compose" and method in ("GET","POST"):
                qs=parse_qs(parsed.query);longueur=int(body.get("length",qs.get("length",["12"])[0]));seed=int(body.get("seed",qs.get("seed",["0"])[0]))
                if not 1<=longueur<=85: raise ValueError("length 1..85")
                if body.get("evolve"):
                    return _json_resp(evolve(longueur,generations=min(int(body.get("generations",10)),30),population=min(int(body.get("population",20)),40),seed=seed))
                chaine=generate_chain(longueur,seed=seed)
                return _json_resp({"chaine":chaine,"validation":validate_chain(chaine),"fitness":fitness(chaine),"length":longueur,"seed":seed})
            if path=="/api/apparence" and method in ("GET","POST"):
                # L'objet decide de son apparence : execution des 85 pieces,
                # contrats, journal chaine, empreinte, composition.
                entree=str(body.get("input",parse_qs(parsed.query).get("input",["bzar"])[0]))[:5000]
                return _json_resp(generer_apparence(entree))
            if path=="/api/verify" and method=="POST": return _json_resp(verify_journal(body))
            if path=="/api/replay" and method=="POST": return _json_resp(replay(str(body.get("input","bzar"))[:5000],body.get("journal",[])))
            return _json_resp({"error":"route inconnue","path":path,"method":str(method),"url":str(request.url)[:200],"routes":["GET /","GET /api/health","GET /api/manifest","POST /api/run","POST /api/compose","POST /api/verify","POST /api/replay"]},404)
        except Exception as exc:
            return _json_resp({"error":f"{type(exc).__name__}: {exc}"},400)
