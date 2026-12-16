"""用已恢复的完整原武器外装编译两款14门派礼包。"""
from pathlib import Path
import hashlib,json,sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from gift_catalog import compile_row
from gift_career_rules import BRANCH
from native_equipment_catalog import EquipmentCatalog
from native_item_lifetime import initial_fields


def main():
    paths=['static/gifts/item_gift_rows.json','static/mall/item_catalog.json','static/mall/original_resource_audit_20261111.json',
        'static/equipment/timed_weapon_resources_20261112/timed_weapon_56_decoded.json']
    rows=json.loads((ROOT/paths[0]).read_bytes())['items'];items=json.loads((ROOT/paths[1]).read_bytes())['items']
    policies=json.loads((ROOT/paths[2]).read_bytes())['item_policies'];bindings={int(k):r['binding']for k,r in policies.items()}
    equipment=EquipmentCatalog();rules={}
    for tid in(2490515,2490851):
        source=rows[str(tid)];script=source['other_effect'].strip();matches=list(BRANCH.finditer(script))
        assert script==''.join(m[0]for m in matches)+'end'
        branches={}
        for match in matches:
            career=int(match[1]);assert career not in branches
            compiled=compile_row(dict(source,other_effect=match[2]),items,bindings)
            assert len(compiled['grants'])==2
            slots=[]
            for grant in compiled['grants']:
                assert grant['count']==1 and grant['bound']is None and grant['binding']==1
                row=equipment.row(grant['template_id'])
                assert row['legacy_appearance']and len(row['allowed_slots'])==1
                slot=row['allowed_slots'][0];slots.append(slot)
                assert initial_fields(grant['template_id'],1000)==(0,2592000)
                sex=row['sex_demand'][0]if row['sex_demand']else 1
                equipment.require_eligible(grant['template_id'],slot,level=130,career=career,sex=sex,container=1)
            assert set(slots)=={23,24}
            branches[career]=compiled['grants']
        assert set(branches)==set(range(14))
        assert not any(policies[str(tid)][f]for f in ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id'))
        compiled.pop('grants');compiled.update(script=source['other_effect'],mode='native_career',career_grants=branches,
            policy='Complete original14 career branches; both physical weapon skins preserve native positions23/24, BIND_USE and30-day USE lifetime.')
        rules[str(tid)]=compiled
    output=dict(schema='tianya-career-gifts',version=1,sources={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in paths},items=rules)
    path=ROOT/'static/gifts/timed_career_gift_catalog_20261112.json'
    path.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(gifts=len(rules),career_branches=28,weapon_skins=56)))


if __name__=='__main__':main()
