"""Pure, deterministic document readiness & unlock engine (A5)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from src.docs.parse import load_doc_master
from src.rules.match import F, T, U, cond_eval as rule_cond_eval, derive as derive_profile

BUCKETS = ("ready", "ready_listed", "missing_1", "missing_2", "missing_3plus", "check_manually")
_ELIG_RANK = {"eligible": 0, "likely_eligible": 1, "possibly_eligible": 2}


def _eval_doc_cond(cond: dict[str, Any] | None, derived_profile: dict[str, Any]) -> str:
    if not cond:
        return T
    var = cond.get("var")
    # Treat missing profile field safely as U
    if var != "category" and derived_profile.get(var) is None:
        return U
    res, _ = rule_cond_eval(cond, derived_profile, apply_strength=False)
    return res


def _build_bit_index(master: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, int], set[str]]:
    by_id = {e["id"]: e for e in master}
    valid_held_ids = {e["id"] for e in master if e.get("kind") == "document" and not e.get("is_generic")}
    bit_of = {e["id"]: (1 << i) for i, e in enumerate(master)}
    return by_id, bit_of, valid_held_ids


def _rank_unlocks_bitmask(
    missing_schemes: list[list[int]],
    held_mask: int,
    bit_to_id: dict[int, str],
    valid_held_bits: list[tuple[int, str]],
) -> list[dict[str, Any]]:
    """Fast bitmask calculation of unlocks(D) and needed_by(D)."""
    if not missing_schemes:
        return []
    # For each scheme, compute masks of unsatisfied gating nodes
    # A scheme unlocks with D iff every missing node contains D's bit!
    unlock_counts: dict[str, int] = defaultdict(int)
    needed_counts: dict[str, int] = defaultdict(int)

    for node_masks in missing_schemes:
        unsat = [nm for nm in node_masks if (nm & held_mask) == 0]
        if not unsat:
            continue
        union_m = 0
        inter_m = unsat[0]
        for nm in unsat:
            union_m |= nm
            inter_m &= nm
        # Remove already held and generic-only bits implicitly via valid_held_bits intersection
        m = union_m
        while m:
            lsb = m & -m
            m ^= lsb
            did = bit_to_id.get(lsb)
            if did:
                needed_counts[did] += 1
        m = inter_m
        while m:
            lsb = m & -m
            m ^= lsb
            did = bit_to_id.get(lsb)
            if did:
                unlock_counts[did] += 1

    all_dids = set(needed_counts.keys()) | set(unlock_counts.keys())
    ranked = [
        {"doc_id": did, "unlocks": unlock_counts[did], "needed_by": needed_counts[did]}
        for did in all_dids
    ]
    # Keep only valid selectable non-generic document ids not already held
    valid_id_set = {did for b, did in valid_held_bits if (b & held_mask) == 0}
    ranked = [r for r in ranked if r["doc_id"] in valid_id_set]
    ranked.sort(key=lambda x: (-x["unlocks"], -x["needed_by"], x["doc_id"]))
    return ranked


def evaluate_doc_unlock(
    candidates: list[dict[str, Any]],
    req_by_slug: dict[str, dict[str, Any]],
    held: set[str] | list[str],
    profile: dict[str, Any] | None = None,
    *,
    master: list[dict[str, Any]] | None = None,
    strong_only: bool = False,
    lang: str = "en",
    bucket: str = "ready",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """Evaluate readiness buckets, top suggestions, and greedy 5-step unlock plan."""
    if master is None:
        master = load_doc_master()
    by_id, bit_of, valid_held_ids = _build_bit_index(master)
    bit_to_id = {b: did for did, b in bit_of.items() if did in valid_held_ids}
    valid_held_bits = [(bit_of[did], did) for did in sorted(valid_held_ids)]

    held_set = {d for d in held if d in valid_held_ids}
    held_mask = 0
    for d in held_set:
        held_mask |= bit_of[d]

    derived = derive_profile(profile or {})
    name_key = "name_hi" if lang == "hi" else "name_en"
    htg_key = "how_to_get_hi" if lang == "hi" else "how_to_get_en"

    counts = {b: 0 for b in BUCKETS}
    bucket_items: dict[str, list[dict[str, Any]]] = {b: [] for b in BUCKETS}
    missing_masks_all: list[list[int]] = []

    for cand in candidates:
        elig_status = cand.get("status") or cand.get("eligibility_status") or "possibly_eligible"
        if elig_status in ("not_eligible", "organisation_only"):
            continue
        if strong_only and elig_status not in ("eligible", "likely_eligible"):
            continue

        slug = cand["slug"]
        req = req_by_slug.get(slug)
        if not req:
            status = "not_published"
            nodes: list[dict[str, Any]] = []
            trivial: list[str] = []
            unrecognised: list[str] = []
            ambiguous: list[Any] = []
            vague_tail = False
        else:
            status = req.get("status") or "not_published"
            nodes = req.get("nodes") or []
            trivial = req.get("trivial") or []
            unrecognised = req.get("unrecognised") or []
            ambiguous = req.get("ambiguous") or []
            vague_tail = bool(req.get("vague_tail"))

        gating: list[dict[str, Any]] = []
        maybe: list[dict[str, Any]] = []
        optional_nodes: list[dict[str, Any]] = []

        for n in nodes:
            if n.get("optional"):
                optional_nodes.append(n)
                continue
            if n.get("maybe"):
                maybe.append(n)
                continue
            cres = _eval_doc_cond(n.get("condition"), derived)
            if cres == T:
                gating.append(n)
            elif cres == U:
                maybe.append(n)
            # cres == F -> dropped (does not apply to user)

        gaps: list[str] = []
        if vague_tail:
            gaps.append("vague_tail")
        if unrecognised:
            gaps.append("unrecognised")
        if ambiguous:
            gaps.append("ambiguous")
        if maybe:
            gaps.append("maybe")

        missing_nodes: list[dict[str, Any]] = []
        missing_node_masks: list[int] = []
        for n in gating:
            n_mask = 0
            for did in n.get("docs") or []:
                n_mask |= bit_of.get(did, 0)
            if (n_mask & held_mask) == 0:
                missing_nodes.append(n)
                missing_node_masks.append(n_mask)

        # Determine readiness & bucket (exact A5 rules)
        if status in ("not_published", "unparsed"):
            readiness = "check_manually"
            bkt = "check_manually"
        elif status == "none_required":
            readiness = "ready_listed"
            bkt = "ready_listed"
            gaps.append("none_required")
        elif not gating and (status == "parsed_with_gaps" or maybe or ambiguous):
            readiness = "check_manually"
            bkt = "check_manually"
        elif not gating:
            readiness = "ready_listed"
            bkt = "ready_listed"
        elif not missing_nodes:
            if status == "parsed_clean" and not maybe:
                readiness = "ready"
                bkt = "ready"
            else:
                readiness = "ready_listed"
                bkt = "ready_listed"
        else:
            n_miss = len(missing_nodes)
            readiness = f"missing_{n_miss}"
            bkt = "missing_1" if n_miss == 1 else ("missing_2" if n_miss == 2 else "missing_3plus")
            missing_masks_all.append(missing_node_masks)

        counts[bkt] += 1

        # Build lightweight entry only when it could belong to requested bucket
        if bkt == bucket:
            missing_out = []
            for n in missing_nodes:
                opts = [by_id[d][name_key] for d in (n.get("docs") or []) if d in by_id and not by_id[d].get("is_generic")]
                if not opts:
                    opts = [by_id[d][name_key] for d in (n.get("docs") or []) if d in by_id]
                lbl_id = n.get("label_doc") or (n["docs"][0] if n.get("docs") else "")
                lbl = by_id[lbl_id][name_key] if lbl_id in by_id else lbl_id
                missing_out.append({
                    "label": lbl,
                    "label_doc": lbl_id,
                    "options": opts,
                    "any_of": n.get("type") == "any_of" and len(opts) > 1,
                })
            triv_names = [by_id[t][name_key] for t in trivial if t in by_id]
            opt_names = [by_id[o["label_doc"]][name_key] for o in optional_nodes if o.get("label_doc") in by_id]
            ev_lines = list(dict.fromkeys([n.get("evidence_line", "") for n in gating + maybe if n.get("evidence_line")]))
            item_name = (cand.get("name_hi") if lang == "hi" and cand.get("name_hi") else cand.get("name")) or slug
            bucket_items[bkt].append({
                "slug": slug,
                "name": item_name,
                "name_en": cand.get("name") or slug,
                "eligibility_status": elig_status,
                "readiness": readiness,
                "missing_count": len(missing_nodes),
                "missing": missing_out,
                "trivial": triv_names,
                "may_be_needed": opt_names,
                "gaps": gaps,
                "evidence_lines": ev_lines,
                "url": cand.get("url") or "",
                "documents_text": cand.get("documents_text") or "",
                "documents_text_hi": cand.get("documents_text_hi") or "",
                "translation_status": cand.get("translation_status") or "",
                "doc_status": status,
                "_sort_key": (_ELIG_RANK.get(elig_status, 9), len(gaps), (item_name or "").lower()),
            })

    # Compute unlock ranking
    ranked = _rank_unlocks_bitmask(missing_masks_all, held_mask, bit_to_id, valid_held_bits)
    if not held_set:
        # Empty held -> return 10 most-needed documents (by needed_by desc, unlocks desc, id asc)
        most_needed = sorted(ranked, key=lambda x: (-x["needed_by"], -x["unlocks"], x["doc_id"]))[:10]
        suggestions = [
            {
                "doc_id": r["doc_id"],
                "name": by_id[r["doc_id"]][name_key],
                "unlocks": r["unlocks"],
                "needed_by": r["needed_by"],
                "how_to_get": by_id[r["doc_id"]].get(htg_key) or "",
            }
            for r in most_needed
        ]
        plan: list[dict[str, Any]] = []
    else:
        suggestions = [
            {
                "doc_id": r["doc_id"],
                "name": by_id[r["doc_id"]][name_key],
                "unlocks": r["unlocks"],
                "needed_by": r["needed_by"],
                "how_to_get": by_id[r["doc_id"]].get(htg_key) or "",
            }
            for r in ranked[:8]
        ]
        # Greedy 5-step plan
        plan = []
        plan_mask = held_mask
        active_masks = list(missing_masks_all)
        for _ in range(5):
            active_masks = [nm_list for nm_list in active_masks if any((nm & plan_mask) == 0 for nm in nm_list)]
            if not active_masks:
                break
            step_rank = _rank_unlocks_bitmask(active_masks, plan_mask, bit_to_id, valid_held_bits)
            if not step_rank:
                break
            best = step_rank[0]
            if best["unlocks"] >= 1:
                progress_step = False
                newly_ready = best["unlocks"]
            else:
                by_need = sorted(step_rank, key=lambda x: (-x["needed_by"], x["doc_id"]))
                if by_need[0]["needed_by"] < 3:
                    break
                best = by_need[0]
                progress_step = True
                newly_ready = 0
            did = best["doc_id"]
            plan_mask |= bit_of[did]
            plan.append({
                "doc_id": did,
                "name": by_id[did][name_key],
                "newly_ready": newly_ready,
                "needed_by": best["needed_by"],
                "progress_step": progress_step,
            })

    selected_list = bucket_items.get(bucket, [])
    selected_list.sort(key=lambda x: x.pop("_sort_key"))
    total_in_bucket = len(selected_list)
    page = max(1, int(page))
    page_size = max(1, min(100, int(page_size)))
    start = (page - 1) * page_size
    page_items = selected_list[start:start + page_size]

    return {
        "held_empty": not bool(held_set),
        "counts": counts,
        "suggestions": suggestions,
        "plan": plan,
        "schemes": page_items,
        "total_in_bucket": total_in_bucket,
        "bucket": bucket,
        "page": page,
        "page_size": page_size,
    }
