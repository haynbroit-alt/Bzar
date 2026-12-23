from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any
from urllib.parse import urlsplit

from .engine import analyze as _base_analyze
from .engine import normalized_report_hash


BROAD_RESEARCH_AVENUES = [
    {
        "avenue_id": "avenue-friction-mesurable",
        "question": "Où des personnes ou organisations perdent-elles de façon récurrente du temps, de l'argent, de la fiabilité ou des ressources rares ?",
        "status": "hypothesis",
        "domain_selected": False,
    },
    {
        "avenue_id": "avenue-coordination",
        "question": "Quels coûts de coordination ou de transfert se répètent dans des sources publiques de domaines différents ?",
        "status": "hypothesis",
        "domain_selected": False,
    },
    {
        "avenue_id": "avenue-resultats-non-atteints",
        "question": "Où des objectifs, règles ou promesses de service publics ne produisent-ils pas les résultats observables attendus ?",
        "status": "hypothesis",
        "domain_selected": False,
    },
    {
        "avenue_id": "avenue-contre-preuves",
        "question": "Quels problèmes apparents sont rares, déjà résolus, de faible impact ou mieux expliqués par une autre cause ?",
        "status": "hypothesis",
        "domain_selected": False,
    },
]


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]{3,}", text.casefold(), flags=re.UNICODE))


def evaluate_axis_novelty(axis: str, snapshot: dict[str, Any]) -> dict[str, Any]:
    """Comparer au matériel fourni uniquement; un chevauchement lexical ne prouve pas la nouveauté."""
    material: list[str] = [str(snapshot.get("brief", ""))]
    taxonomy = [str(item) for item in snapshot.get("seeded_taxonomy", [])]
    prior_axes = [str(item) for item in snapshot.get("prior_catalog_axes", [])]
    material.extend(taxonomy)
    material.extend(prior_axes)
    for source in snapshot.get("sources", []):
        material.extend([str(source.get("title", "")), str(source.get("text", ""))])
    for observation in snapshot.get("observations", []):
        material.extend([str(observation.get("axis", "")), str(observation.get("text", ""))])
    exact_phrase_match = any(axis.casefold().strip() in item.casefold() for item in material if item.strip())
    axis_tokens = _tokens(axis)
    material_tokens: set[str] = set()
    for item in material:
        material_tokens.update(_tokens(item))
    coverage = len(axis_tokens & material_tokens) / len(axis_tokens) if axis_tokens else 0.0
    if exact_phrase_match:
        surface_relation = "reprise_textuelle_exacte"
    elif coverage >= 0.6:
        surface_relation = "chevauchement_lexical_synthese_possible"
    else:
        surface_relation = "faible_chevauchement_non_verifie"
    supplied_catalog = {item.casefold().strip() for item in taxonomy + prior_axes}
    normalized_axis = axis.casefold().strip()
    if normalized_axis in supplied_catalog:
        relative_status = "present_dans_le_materiel_fourni"
    elif supplied_catalog:
        relative_status = "absent_du_catalogue_fourni"
    else:
        relative_status = "aucun_catalogue_anterieur_fourni"
    return {
        "novelty_state": "unknown",
        "relative_status": relative_status,
        "surface_relation": surface_relation,
        "surface_token_coverage": round(coverage, 4),
        "global_uniqueness_claim_allowed": False,
        "validated_opportunity": False,
        "demand_state": "unknown",
        "method_limit": "Comparaison lexicale locale seulement; aucune similarité sémantique, recherche exhaustive ou preuve d'unicité globale.",
    }


def _aware_iso_datetime(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return False
    return parsed.tzinfo is not None


def _valid_search_surface(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    source_id = item.get("id")
    url = item.get("url")
    if not isinstance(source_id, str) or not source_id.strip():
        return False
    if not isinstance(url, str) or not url.strip():
        return False
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and bool(parsed.hostname) and _aware_iso_datetime(item.get("checked_at"))


def _valid_query_entry(item: Any, source_ids: set[str]) -> bool:
    if not isinstance(item, dict):
        return False
    query = item.get("query")
    refs = item.get("searched_source_ids")
    return (
        isinstance(query, str)
        and bool(query.strip())
        and _aware_iso_datetime(item.get("executed_at"))
        and isinstance(refs, list)
        and bool(refs)
        and all(isinstance(ref, str) and ref in source_ids for ref in refs)
    )


def assess_prior_art(search: dict[str, Any] | None) -> dict[str, Any]:
    search = search if isinstance(search, dict) else {}
    scope = search.get("scope")
    search_date = search.get("search_date")
    has_scope = isinstance(scope, str) and bool(scope.strip())
    has_date = False
    if isinstance(search_date, str):
        try:
            has_date = date.fromisoformat(search_date).isoformat() == search_date
        except ValueError:
            has_date = False

    raw_sources = search.get("searched_sources")
    sources = raw_sources if isinstance(raw_sources, list) else []
    valid_sources = [item for item in sources if _valid_search_surface(item)]
    source_ids = {item["id"] for item in valid_sources}
    source_records_valid = bool(sources) and len(valid_sources) == len(sources) and len(source_ids) == len(sources)

    raw_queries = search.get("query_log")
    queries = raw_queries if isinstance(raw_queries, list) else []
    valid_queries = [item for item in queries if _valid_query_entry(item, source_ids)]
    query_records_valid = bool(queries) and len(valid_queries) == len(queries)
    match_value = search.get("close_match_found")
    has_match_result = type(match_value) is bool
    complete = (
        search.get("status") == "completed"
        and has_scope
        and has_date
        and source_records_valid
        and query_records_valid
        and has_match_result
    )

    if complete:
        state = "limited_search_match_found" if match_value else "limited_search_no_match"
        if match_value:
            wording = "Selon le journal fourni, non vérifié indépendamment, une correspondance proche a été consignée dans les sources identifiées."
        else:
            wording = "Selon le journal fourni, non vérifié indépendamment, aucune correspondance proche n'a été consignée dans les sources identifiées."
    else:
        state = "unknown_or_incomplete"
        wording = None

    return {
        "novelty_state": state,
        "status": search.get("status", "not_run"),
        "scope": scope if has_scope else None,
        "search_date": search_date if has_date else None,
        "search_record_complete": complete,
        "evidence_status": "provided_unverified" if complete else "incomplete_or_absent",
        "searched_source_count": len(valid_sources),
        "query_count": len(valid_queries),
        "close_match_found": match_value if complete else None,
        "query_log_present": query_records_valid,
        "bounded_wording_allowed": wording,
        "global_uniqueness_claim_allowed": False,
        "demand_state": "unknown",
        "buyer_confirmed": False,
        "cash_received": False,
        "validated_opportunity": False,
    }


def evaluate_repeated_observations(case: dict[str, Any]) -> dict[str, Any]:
    """Conserver les observations répétées sans confondre leur nombre et leurs origines."""
    observations = list(case.get("observations", []))
    parent: dict[str, str] = {}

    def find(item: str) -> str:
        parent.setdefault(item, item)
        if parent[item] != item:
            parent[item] = find(parent[item])
        return parent[item]

    def union(left: str, right: str) -> None:
        a, b = find(left), find(right)
        if a != b:
            low, high = sorted((a, b))
            parent[high] = low

    origin_by_hash: dict[str, str] = {}
    for item in observations:
        origin = str(item.get("origin_id") or item.get("source_id") or "").strip().casefold()
        if origin:
            find(origin)
        digest = str(item.get("content_hash") or "").strip().casefold()
        if digest:
            if digest in origin_by_hash:
                union(origin, origin_by_hash[digest])
            elif origin:
                origin_by_hash[digest] = origin
    origins = {
        find(str(item.get("origin_id") or item.get("source_id")).strip().casefold())
        for item in observations
        if item.get("origin_id") or item.get("source_id")
    }
    complaint_count = sum(1 for item in observations if item.get("type") == "complaint")
    if complaint_count >= 2 and len(origins) == 1:
        pattern = "motif_possible_dans_une_seule_source"
    elif complaint_count >= 2 and len(origins) > 1:
        pattern = "motif_possible_dans_plusieurs_origines_declarees"
    elif complaint_count:
        pattern = "plainte_isolee_ou_origine_non_resolue"
    else:
        pattern = "aucun_motif_de_plainte"
    return {
        "candidate_id": case.get("candidate_id"),
        "observations_preserved": len(observations),
        "observation_records": observations,
        "independent_origin_count": len(origins),
        "pain_pattern": pattern,
        "novelty": "unknown",
        "market_size": "unknown",
        "willingness_to_pay": "unknown",
        "buyer_confirmed": False,
        "cash_received": False,
        "execution_ready": False,
        "interpretation": "Des plaintes répétées ne prouvent ni la nouveauté, ni la demande, ni une volonté de payer.",
    }


def zero_cost_policy(profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Décrire les frontières v0; une clé ou un adaptateur configuré ne vaut pas autorisation."""
    profile = profile if isinstance(profile, dict) else {}
    configured = list(profile.get("write_or_transaction_adapters", []))
    return {
        "budget_eur": 0,
        "external_llm_default": False,
        "allowed_adapters": ["raisonnement_local"],
        "network_read_adapter_installed": False,
        "configured_write_or_transaction_adapters_blocked": configured,
        "adaptateurs_ecriture_ou_transaction_configures_bloques": configured,
        "credentials_are_not_authorization": True,
        "external_llm_calls": 0,
        "paid_api_calls": 0,
        "paid_data_calls": 0,
        "email_send_calls": 0,
        "publish_calls": 0,
        "checkout_calls": 0,
        "account_creation_calls": 0,
        "run_cost_eur": 0,
        "read_only_research_only": True,
        "network_reads_executed": 0,
        "research_executed": False,
    }


def _hypothesis_provenance(snapshot: dict[str, Any], candidate: dict[str, Any]) -> list[dict[str, Any]]:
    ids = set(candidate.get("hypothesis_refs", []))
    result = []
    for item in snapshot.get("hypotheses", []):
        if str(item.get("id")) in ids:
            result.append({
                "id": str(item.get("id")),
                "generated_by": str(item.get("generated_by", "unknown")),
                "derived_from_source_ids": sorted(map(str, item.get("source_ids", []))),
                "generation_claim_verified": False,
            })
    return result


def analyze(snapshot: dict[str, Any]) -> dict[str, Any]:
    """API canonique : moteur local, audit de nouveauté bornée et frontières d'action explicites."""
    report = _base_analyze(snapshot)
    for signal in report.get("signals", []):
        signal.setdefault("record_accepted", True)
        signal.setdefault("buyer_confirmed", False)
        signal.setdefault("buyer_confirmed_for_this_work", False)
        signal["selected_by_engine"] = False
        signal["offer_accepted"] = False
        signal["contract_accepted"] = False
        signal["payment_initiated"] = False
        signal["cash_received"] = False
        signal["reward_guaranteed"] = False
        signal["testing_authorized"] = False
        signal["execution_ready"] = False

    for candidate in report.get("hypotheses", []):
        candidate["novelty"] = "unknown"
        candidate["novelty_audit"] = evaluate_axis_novelty(candidate["axis"], snapshot)
        candidate["hypothesis_provenance"] = _hypothesis_provenance(snapshot, candidate)
        candidate["buyer_confirmed"] = False
        candidate["demand_state"] = "unknown"
        candidate["market_size"] = "unknown"
        candidate["cash_received"] = False
        candidate["execution_ready"] = False

    avenues = [dict(item) for item in BROAD_RESEARCH_AVENUES]
    next_experiment = report.get("next_experiment", {})
    if next_experiment.get("target_axis"):
        question = f"Quelles observations réfuteraient le plus fortement l'hypothèse portant sur : {next_experiment['target_axis']} ?"
        reason = next_experiment.get("why_this_next", "Réduire l'incertitude par une étape publique et sans contact.")
    else:
        question = "Quelles frictions récurrentes et mesurables apparaissent dans des sources publiques de domaines différents, et qu'est-ce qui réfuterait chaque hypothèse ?"
        reason = "Cette question conserve plusieurs avenues ouvertes, évite une taxonomie sectorielle et reste réfutable; elle n'est pas exécutée dans le v0."
    report["research_avenues"] = avenues
    report["research_priority"] = {
        "selected_research_question": question,
        "selection_reason": reason,
        "classification": "priorite_de_recherche_pas_un_marche_produit_acheteur_plateforme_ou_strategie",
        "selected_domain": None,
        "more_than_one_avenue_considered": len(avenues) > 1,
        "user_topic_required": False,
        "status": "proposee_non_executee",
    }
    report["prior_art_assessment"] = assess_prior_art(snapshot.get("prior_art_search"))
    report["runtime_policy"] = zero_cost_policy(snapshot.get("run_profile"))
    report["actions"].update({
        "external_llm_calls": 0,
        "paid_api_calls": 0,
        "paid_data_calls": 0,
        "email_send_calls": 0,
        "publish_calls": 0,
        "checkout_calls": 0,
        "run_cost_eur": 0,
    })
    report["live_exploration_gate"]["status"] = "NOT_RUN"
    report["live_exploration_gate"]["live_autonomous_discovery_demonstrated"] = False
    report["normalized_report_hash"] = normalized_report_hash(report)
    return report
