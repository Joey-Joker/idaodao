"""Reproduce a static-only, per-choice Knack execution coverage audit.

This is an evidence inventory. It never creates character progress, selects a
real page, contacts a running process, or claims a native visual was tested.
"""
from __future__ import annotations

import ast
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

DIRECT_FIELDS = {1, 4, 5, 6, 30, 36}
COMBO_ONLY_FIELDS = {23}
CALLBACK_FIELDS = {54, 55, 62, 68, 70, 71, 72, 73}
TIMING_FIELDS = {0, 1, 2, 63, 64, 65, 66, 67}


def read_json(name):
    return json.loads((ROOT / name).read_text(encoding="utf8"))


def reference(file, needle):
    lines = (ROOT / file).read_text(encoding="utf8").splitlines()
    matches = [i for i, line in enumerate(lines, 1) if needle in line]
    if not matches:
        raise AssertionError((file, needle))
    return {"path": file, "line": matches[0], "matched_text": needle}


def collect():
    from career_profiles import load_profiles
    from native_career_enhancements import selected_plan

    catalog = read_json("static/knack/catalog.json")
    groups = read_json("static/knack/deco_groups.json")
    enhancements = read_json("static/combat/career_enhancement_resources.json")
    enum = {v: k for k, v in enhancements["deco_enums"].items()}
    profiles = load_profiles(130)
    names = {c["career"]: c["name"] for c in catalog["careers"]}
    options = {r["iSkillDecoID"]: r for r in catalog["tables"]["KnackCfgTable"]
               if not r["bIsKnackPoint"] and r["iSkillDecoID"]}
    assert len(options) == len(groups["groups"]) == 252
    field_counts = Counter()
    output = []
    for gid_text, physical in groups["groups"].items():
        gid = int(gid_text)
        meta = groups["server_meta"][gid_text]
        option = options[gid]
        career = meta["career"]
        original = profiles[career]
        # Detached synthetic committed selection, only to inspect the pure
        # current adapter. There is no PurchaseStore construction or write.
        profile = dict(original, _knack_deco_groups=[gid], deco_ids=physical)
        plans = [selected_plan(profile, row["id"])
                 for row in original["resources"]["rows"]]
        plans = [p for p in plans if p["physical_row_ids"]]
        fields = sorted({f for pid in physical
                         for f in groups["definitions"][str(pid)]["fields"]})
        field_counts.update(fields)
        direct = sorted({op["field"] for p in plans for op in p["scalar_operations"]
                         if op["field"] in DIRECT_FIELDS})
        supported_rows = [dict(skill_id=p["skill_id"],
                              scalar_operations=p["scalar_operations"],
                              unsupported_fields=p["unsupported_fields"])
                          for p in plans]
        pending = sorted(set(fields) - set(direct) - COMBO_ONLY_FIELDS)
        priority = (len(set(fields) & CALLBACK_FIELDS) * 5
                    + len(set(fields) & (TIMING_FIELDS - {1})) * 3
                    + len(pending))
        output.append(dict(
            career=career, career_name=names[career],
            option_id=option["iKnackID"], name=option["szKnackName"],
            form=option.get("szKnackUIName"), description=option["szKnackTips"],
            required_level=option["iUnlockPosActorLevel"],
            slot=option["iKnackPointPos"], decorator_group=gid,
            physical_rows=physical,
            original_target_skill_groups=meta["target_skill_groups"],
            declared_fields=[dict(id=f, name=enum[f]) for f in fields],
            client_delivery="complete selected physical IDs through absolute 1B8 union",
            server_direct_scalar_fields=[dict(id=f, name=enum[f]) for f in direct],
            combo_only_fields=[dict(id=f, name=enum[f]) for f in fields if f in COMBO_ONLY_FIELDS],
            pending_generic_fields=[dict(id=f, name=enum[f]) for f in pending],
            current_scalar_plan_rows=supported_rows,
            known_motion_suppression=copy.deepcopy(meta.get("behavior_override")),
            status="partial_direct_scalars_and_native_delivery; semantic execution not complete",
            static_review_priority=priority,
            priority_is_heuristic_not_execution_proof=True,
            original_source_rows=[dict(id=pid, sources=groups["definitions"][str(pid)]["sources"])
                                  for pid in physical]))
    output.sort(key=lambda r: (r["career"], r["slot"], r["option_id"]))
    careers = []
    for career, name in sorted(names.items()):
        rows = [r for r in output if r["career"] == career]
        careers.append(dict(career=career, name=name, choice_count=len(rows),
            with_direct_scalars=sum(bool(r["server_direct_scalar_fields"]) for r in rows),
            with_pending_generic_fields=sum(bool(r["pending_generic_fields"]) for r in rows),
            highest_priority=[dict(option_id=r["option_id"], name=r["name"], description=r["description"],
                                  pending_generic_fields=r["pending_generic_fields"])
                              for r in sorted(rows, key=lambda r: (-r["static_review_priority"], r["option_id"]))[:3]]))
    refs = {
        "composition": reference("native_growth_profile.py", "profile['_knack_deco_groups']=knack_groups"),
        "scalar_mask": reference("native_career_enhancements.py", "FIELD_PREFIX="),
        "unsupported_report": reference("native_career_enhancements.py", "else:unsupported.append"),
        "same_row_scalar_application": reference("native_career_enhancements.py", "def _apply_row_operations"),
        "leaf_scalar_projection": reference("native_career_enhancements.py", "def enhance_entry_leaf"),
        "entry_callbacks": reference("native_entry_skills.py", "for frame in row['functions']['PreCastFunc']"),
        "ignored_operation_comment": reference("native_entry_skills.py", "# ChangeSkillBehavior/highlight/ModifyEventSkill/puppet motion"),
        "base_motion_suppression": reference("native_knack_effects.py", "def base_motion_overridden"),
        "authoritative_cd_source": reference("native_entry_runtime.py", "row=e.row(spell);cd=row.get('cdLength',0)"),
        "public_cd_source": reference("native_entry_world.py", "mp,cd=_metadata(e,sid)"),
        "cast_guard": reference("native_entry_runtime.py", "if now<r.cooldowns.get(r._cd_key(sid),0)"),
        "page_change_cancel": reference("native_entry_skills.py", "self.cancel('career_fusion_or_enhancement_changed')"),
    }
    paths = sorted({r["path"] for r in refs.values()} | {
        "static/knack/catalog.json", "static/knack/deco_groups.json",
        "static/combat/career_enhancement_resources.json",
        "native_knack.py", "native_skill_cooldowns.py",
        "native_entry_effects.py", "native_dungeon_runtime.py", "native_world_mob_runtime.py"})
    sources = {p: dict(bytes=(ROOT / p).stat().st_size,
                       sha256=hashlib.sha256((ROOT / p).read_bytes()).hexdigest()) for p in paths}
    return dict(schema="knack-execution-static-audit-v1", live_process_access=False,
                source_edits=False, real_store_access=False,
                choice_count=len(output), physical_row_count=len(groups["definitions"]),
                career_count=len(careers), source_references=refs, sources=sources,
                group_declared_field_counts={enum[k]: v for k, v in sorted(field_counts.items())},
                observations=[
                    "252 choices / 369 physical SkillDeco rows are delivered to the original client; this proves selection delivery only.",
                    "The shared server scalar adapter supports fields 1,4,5,6,30,36 with types ADD/MUL/REPLACE and explicit offline arithmetic/order.",
                    "Field23 is only interpreted by the bounded offline combo_window path. It is not a general original-server combo implementation.",
                    "No shared selected-decorator callback merge is present in EntrySkills.plan: it invokes base row.functions.",
                    "The shared adapter explicitly reports unsupported callback/timing fields. Individual dedicated skill adapters may cover a subset independently.",
                    "DF_PENETRATION is an executable callback field name; its presence alone does not mean numeric armour penetration.",
                    "Physical source hashes retain trailing callback material; most trailing statements are not structurally decoded by deco_groups.json.",
                    "Current entry cooldown guards consume cdLength from base/derived resource rows. The scalar adapter does not derive CD64 or GCD65..67.",
                    "A description can specify a required effect, but omitted numeric operands/timing/formulas remain unknown without source evidence.",
                ],
                common_gaps=[
                    dict(id="selected_callback_overlay", priority="critical", description="Merge each selected original SkillDeco callback into the appropriate base callback before planning; obey append/replace/type/priority semantics; keep original source provenance.", evidence=[refs["entry_callbacks"], refs["unsupported_report"]]),
                    dict(id="effective_cd_gcd", priority="critical", description="Decode original trailing CD/GCD/cast-type scalars, project into one effective skill view used by visual and both private/public authorities; a client-only decorator cannot change the server cooldown guard.", evidence=[refs["authoritative_cd_source"], refs["cast_guard"]]),
                    dict(id="unsupported_operations", priority="critical", description="Enumerate operation support explicitly; do not mark a callback successful while silently discarding an operation. Dedicated effects need the same proposal/commit boundary as resource/damage changes.", evidence=[refs["ignored_operation_comment"]]),
                    dict(id="switch_second_press", priority="critical", description="Second-use switch/stance requests must validate the active owned stage before rejecting against initial-use cooldown; shield removal, resource and knockdown are one committed transition. Exact per-skill rules require original evidence.", evidence=[refs["cast_guard"]]),
                    dict(id="source_bound_control_and_shield", priority="high", description="A native Buff icon alone does not implement damage absorption or crowd control. Quote incoming damage against owned shield state; commit remaining shield/resource/control with HP before emitting results.", evidence=[refs["entry_callbacks"]]),
                ],
                safe_integration=[
                    "Build an immutable effective-skill view per committed profile/choice set; preserve the base rows and other source decorators.",
                    "Decode by original physical row IDs, field masks and append/replace operations; never infer sibling IDs arithmetically.",
                    "Keep narrow per-skill semantic adapters for exact sourced state machines until general expression operands are decoded.",
                    "Route preview/guard/cost/effects/hit/cooldown through the same socket owner and Store proposal; no autonomous timers or shared mutable decorator cache.",
                    "Do not grant hidden children or expose server followups as client-cast permissions.",
                    "Changing a Knack page cancels old owned pending sequences and invalidates staged effects; preserve committed permanent progress.",
                ],
                required_tests=[
                    "Each choice: unselected versus selected target row, wrong career, incomplete committed decorator IDs rejected.",
                    "Append/replace and priority ordering; no double application to an already decorated child; changing choice restores base.",
                    "Public and private share effective CD/GCD, cost, target limits, shield and control; reject creates no resource or CD effects.",
                    "First/second cast, expiry and shield break; duplicate flow, resource shortfall, foreign target, distance, map change, death and page change.",
                    "Store failure before commit leaves HP/resource/shield/status/CD unchanged and retry does not duplicate effects.",
                    "Actual player-owned role/manual validation after an authorized normal restart; static plan counts do not count as visual acceptance.",
                ],
                unknowns=[
                    "Original authoritative stacking/rounding of selected SkillDeco effects beyond explicit offline scalar policy.",
                    "Undecoded trailing callbacks and dynamic formulas for most groups; source bytes retained but not executable typed ASTs.",
                    "Whether every dedicated adapter independently covers every listed generic gap; per-choice dynamic replay still required.",
                    "Knockdown immunity/resistance and NPC/Boss handling where exact current skill source does not specify all operands.",
                ], careers=careers, choices=output)


def main():
    result = collect()
    target = Path(__file__).with_name("knack_execution_audit.json")
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps({k: result[k] for k in ("choice_count", "physical_row_count", "career_count")}, ensure_ascii=False))
    print(str(target))


if __name__ == "__main__":
    main()
