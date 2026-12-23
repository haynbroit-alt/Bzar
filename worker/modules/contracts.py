import json as _json
from data import MANIFEST_JSON
from pieces import PIECES
MANIFEST=_json.loads(MANIFEST_JSON)
_FUNCS={f.__name__:f for f in PIECES}
class PieceSpec:
    def __init__(self,d):
        self.id=d["id"];self.function=_FUNCS[d["function"]];self.label=d.get("label","")
        self.provenance=d.get("provenance","");self.capability=d.get("capability","")
        self.requires=tuple(d.get("requires",[]));self.provides=tuple(d.get("provides",[]))
        self.reads_required=tuple(d.get("reads_required",[]));self.optional_requires=tuple(d.get("optional_requires",[]))
        self.input_types=d.get("input_types",{});self.output_types=d.get("output_types",{})
def build_specs(): return [PieceSpec(d) for d in MANIFEST["pieces"]]
