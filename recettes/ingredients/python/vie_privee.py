"""Detect natural persons in winner and supplier names.

A published SIOS record may name a company, never a private individual. Detection uses:
legal-form signals, person-name patterns, and source flags such as persona natural / PF.
"""
import re
import unicodedata

PERSON_FLAGS = re.compile(
    r"persona\s*natural|personne\s*(physique|naturelle)|natural\s*person|individual|"
    r"sole\s*trader|self[-\s]?employed|pessoa\s*f[ií]sica|\bpf\b|particulier|"
    r"trabajador\s*independiente|persona\s*f[ií]sica|c[eé]dula",
    re.I,
)
LEGAL_FORM = re.compile(
    r"\b(sarl|sarlu|sa|sas|sasu|suarl|sprl|sprlu|srl|ltda?|llc|inc|gmbh|plc|bv|nv|ag|spa|pty|"
    r"eurl|sci|snc|scop|scic|ltd|limited|incorporated|corporation|corp|company|compagnie|"
    r"cie|co|kg|ug|oy|ab|asa|kft|zrt|sl|slu|scoop|eirl|ulc|lp|llp|"
    r"ltee|ltée|limitee|limitée|enr|senc|"
    r"cabinet|groupe|groupement|group|consult\w*|conseil\w*|bureau|ets|etablissement\w*|"
    r"entreprise\w*|ingenierie|engineering|international\w*|audit\w*|associes|associates|"
    r"partners|societe|service\w*|technolog\w*|expert\w*|universit\w*|institut\w*|ong|"
    r"association|agence|agency|centre|center|fondation|foundation|office|laboratoire|"
    r"cooperative|holdings?|studio|atelier|construction|solutions?|department|ville|"
    r"enterprise|enterprises|systems?|avocats?|law|firm|investments?|manufacturing|"
    r"industries|trading|traders|canada|indonesia|consulting|imprimerie|consortium|reseau|réseau|"
    r"excavation|plomberie|transport|equipements|équipements)\b",
    re.I,
)
HONORIFIC = re.compile(r"^(m\.|mr\.?|mme\.?|mlle\.?|monsieur|madame|mademoiselle|dr\.?|pr\.?|m)\s+", re.I)
NAME_WORD = re.compile(r"^[^\W\d_]+(?:['’\-][^\W\d_]+)*$", re.UNICODE)
FIRST_NAMES = set("""
jean marie pierre paul jacques michel andre philippe alain bernard louis francois laurent nicolas
thomas julien antoine alexandre maxime sebastien vincent olivier christophe david stephane
patrick daniel robert richard joseph charles henry albert arthur louis luc marc yves
john james william michael robert david richard joseph thomas charles daniel matthew anthony
mark steven paul andrew joshua kenneth kevin brian george edward ronald timothy jason jeffrey
mary patricia jennifer linda elizabeth barbara susan jessica sarah karen nancy lisa betty
margaret sandra ashley kimberley emily donna michelle carol amanda melissa deborah
hans peter klaus juergen wolfgang dieter
carlos juan jose luis miguel pedro diego andres jorge manuel antonio francisco javier
mateu pablo ricardo fernando rafael alejandro
arun vishal lalit bhupendra balwant kulvinder kulbir ayalew
mohamed mohammed ahmed ali omar hassan karim youssef fatima amina
ivan sergei dmitri vladimir oleksandr andriy
wei ming chen
""".split())


def _best_name(companies, member):
    names = (companies.get(member) or {}).get("names") or {}
    if hasattr(names, "most_common"):
        top = names.most_common(1)
        return top[0][0] if top else ""
    if isinstance(names, dict) and names:
        return max(names, key=names.get)
    return ""


def _fold(text):
    return unicodedata.normalize("NFKC", text or "").strip()


def source_says_person(flag):
    return bool(flag) and bool(PERSON_FLAGS.search(str(flag)))


def is_natural_person(name, flag=None):
    """True when the winner/supplier should not be named in the published dataset."""
    if source_says_person(flag):
        return True
    name = _fold(name)
    if len(name) < 2:
        return False
    if HONORIFIC.match(name):
        return True
    if LEGAL_FORM.search(name) or re.search(r"\d", name) or "&" in name:
        return False
    base = re.split(r"\s+[-–]\s+|\s*,\s*", name)[0]
    words = [w for w in re.split(r"[\s]+", base) if w]
    if not (2 <= len(words) <= 4 and all(NAME_WORD.fullmatch(w) for w in words)):
        return False
    folded = [unicodedata.normalize("NFKD", w).encode("ascii", "ignore").decode("ascii").lower() for w in words]
    return any(w in FIRST_NAMES for w in folded)


def redact_natural_persons(contracts, companies):
    """Withhold contracts won by a natural person; mask losing natural persons and drop their prices.

    Returns (kept_contracts, withheld_by_source, masked_by_source).
    """
    withheld, masked = {}, {}
    kept = []
    for contract in contracts:
        src = contract.get("src", "bm")
        winner_person = False
        for bid in contract.get("w") or []:
            members = []
            for member in bid.get("m") or []:
                if member is None:
                    winner_person = True
                    members.append(None)
                    continue
                name = _best_name(companies, member)
                if is_natural_person(name):
                    winner_person = True
                    members.append(None)
                else:
                    members.append(member)
            bid["m"] = members
        if winner_person:
            withheld[src] = withheld.get(src, 0) + 1
            print(f"   {src}: contrat {contract.get('id')} écarté (personne physique titulaire)")
            continue
        masked_here = False
        for bid in contract.get("o") or []:
            members = []
            hit = False
            for member in bid.get("m") or []:
                if member is None:
                    members.append(None)
                    hit = True
                    continue
                name = _best_name(companies, member)
                if is_natural_person(name):
                    members.append(None)
                    hit = True
                else:
                    members.append(member)
            bid["m"] = members
            if hit:
                for key in ("e", "o", "s"):
                    bid.pop(key, None)
                masked_here = True
        if masked_here:
            masked[src] = masked.get(src, 0) + 1
            print(f"   {src}: contrat {contract.get('id')} : soumissionnaire personne physique masqué")
        kept.append(contract)
    return kept, withheld, masked

EMAIL_RE = re.compile(r"(?:mailto:)?[\w.%+-]+@[\w-]+(?:\.[\w-]+)+", re.I)


def strip_emails(text):
    """Remove any e-mail address from a text value and normalize whitespace."""
    if not isinstance(text, str) or "@" not in text:
        return text
    return re.sub(r"\s+", " ", EMAIL_RE.sub(" ", text)).strip()


def scrub_emails(value):
    """Recursively remove e-mail addresses from every string in a nested structure."""
    if isinstance(value, str):
        return strip_emails(value)
    if isinstance(value, list):
        return [scrub_emails(item) for item in value]
    if isinstance(value, dict):
        return {k: scrub_emails(v) for k, v in value.items()}
    return value


def scrub_dataset_emails(data):
    """Strip e-mail addresses from all text fields of contracts and companies before writing."""
    if not isinstance(data, dict):
        return data
    if "contracts" in data:
        data["contracts"] = scrub_emails(data["contracts"])
    if "companies" in data:
        data["companies"] = scrub_emails(data["companies"])
    return data
