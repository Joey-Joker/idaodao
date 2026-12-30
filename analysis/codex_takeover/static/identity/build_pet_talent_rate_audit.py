"""Summarize retained original rows and bounded native audit; no process IO."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import identity_pet_talent_policy as p
from identity_catalog import IdentityCatalog


def main():
    c=IdentityCatalog();rows=[]
    for tid,maximum in((27,3),(43,5)):
        for lv in range(1,maximum+1):rows.append(p.original(tid,lv,catalog=c))
    files=['pet_talent_attribute_native.txt','pet_talent_getter_xrefs.json','pet_talent_linear_candidates.json','pet_talent_indirect_candidates.txt']
    sources=[dict(path=name,sha256=hashlib.sha256((HERE/name).read_bytes()).hexdigest())for name in files]
    rate=p.original(43,1)['original']
    compiler=(HERE/'resource_tables/compiler_1227730.xml').read_text(encoding='utf8')
    exact='ITAE_FOLLOW_COST_RATE[跟随消耗的体力概率]'
    if exact not in compiler:raise ValueError('original follow probability label changed')
    report=dict(schema='inactive-pet-talent-rate-audit-v1',activated=False,original_rows=rows,original_source_sha256=p.verify_sources(),
      bounded_audit_sources=sources,compiler_follow_label=exact,
      native=dict(c63_receiver='22E86F0 copies97I32 into18E9BB0return+8',
                  attr31_offset='0x84',attr59_offset='0xf4',getter_reference_count=250,
                  candidate_literal_functions=5,verified_rate_formula_consumers=0,
                  limitation='bounded linear scan and reviewed indirect candidates; absence of a hit is not proof no client consumer exists',
                  false_positive='2B78B8C+F4 uses different actor cache67EFA30 and obfuscated level, not C63[59]'),
      rules=dict(attribute_limits=[0,100],selected_rank_only=True,
                 variant_unresolved=['add-percentage-points','relative-percent-on-original-probability'],
                 follow_inference='compiler calls it cost probability; candidate Bernoulli on each original60s/5pet-vitality tick',
                 authoritative_follow_rng_recovered=False,unlearned_wire59=0,unlearned_candidate_cost_chance=100,
                 pet43_direct_prerequisite=dict(talent_id=42,name=c.talent(7,42,1)['szTalenName'],effect='ITAE_HUNTING_BIANXI',not_implemented_in_this_scope=True)),
      policies=dict(variant=[p.NEW_ADD_PP,p.NEW_RELATIVE],follow=p.FOLLOW_CHANCE,no_default_variant_choice=True,production_imports_added=False,paid_gates_changed=False))
    (HERE/'pet_talent_rate_audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(rows=len(rows),activated=False,original_formula_consumers=0,paid_gates_changed=False)))


if __name__=='__main__':main()
