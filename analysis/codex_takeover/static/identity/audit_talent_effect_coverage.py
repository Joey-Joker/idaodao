"""Read-only talent/effect/adapter audit. Does not quote grants or edit saves."""
from pathlib import Path
import sys,json,hashlib,collections,re
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from identity_catalog import IdentityCatalog
from identity_performance import SUPPORTED_ACTIVITY_ATTRS
import identity_activity_effects
from identity_effects import compose_sources

ITE_HANDLED={'ITE_LEARN_SKILL','ITE_ADD_SPELL_DECO','ITE_LEARN_CRAFT_SKILL','ITE_LEARN_CRAFT_RECIPE','ITE_ADD_ITEM','ITE_LEARN_MUSIC'}

def audit():
    c=IdentityCatalog();previous_handled=ITE_HANDLED|set(SUPPORTED_ACTIVITY_ATTRS)
    handled=previous_handled|identity_activity_effects.SUPPORTED_ACTIVITY_ATTRS
    rows=[];alltypes=collections.Counter();validtypes=collections.Counter();blocked=collections.defaultdict(list)
    for(iid,tid,lv),r in sorted(c.talents.items()):
        effects=c.effects(r);types=[e['type']for e in effects]
        alltypes.update(types)
        valid=r.get('m_bIsValid','0')in('1','TRUE')and c.identities[iid].get('bValid')=='TRUE'
        paid=any(c.talent_cost(r,1)[k]for k in('talent_exp','money','cultivation_exp','items'))
        bad=sorted(set(types)-handled)
        strict_error=''
        if valid and any(t=='ITE_LEARN_SKILL'for t in types):
            try:compose_sources(dict(identities=[dict(identity_id=iid,identity_state=2,talents=[dict(talent_id=tid,talent_level=lv)])]),strict=True)
            except ValueError as error:strict_error=str(error)
        row=dict(identity_id=iid,identity_name=c.identities[iid]['name'],talent_id=tid,level=lv,
            name=r['szTalenName'],description=r.get('szDescription',''),effect_description=r.get('szEffectDesc',''),
            valid=valid,auto_learn=r.get('m_bAutoLearn','0')in('1','TRUE'),actor_level=int(r.get('iActorLevel',0)),
            identity_min_actor_level=max(c.min_level,int(c.identities[iid].get('nMinActorLevel',0))),
            stage=r['enIdentityLevel'],cost_slot1=c.talent_cost(r,1),paid=paid,types=types,blocked_types=bad,
            source_row_id=int(r['iID']),attributes=[dict(type=r.get('enAttrEffect'+str(i)),index=c.attribute_indices.get(r.get('enAttrEffect'+str(i))),value=r.get('iAttrEffect'+str(i)+'Param1'))for i in(1,2)if r.get('enAttrEffect'+str(i))],
            ite_effects=[e for e in effects if e['type'].startswith('ITE_')],strict_skilldata_error=strict_error,
            previous_blocked_types=sorted(set(types)-previous_handled),
            unlock_condition=r.get('enTalentUnlockConditionType','ITUC_NONE'))
        rows.append(row)
        if valid:
            validtypes.update(types)
            for typ in bad:blocked[typ].append([iid,tid,lv])
    refs=collections.defaultdict(list)
    for p in sorted(ROOT.glob('*.py')):
        if not(p.name.startswith('identity')or p.name.startswith('native_identity')):continue
        for i,line in enumerate(p.read_text(encoding='utf8').splitlines(),1):
            for typ in re.findall(r'\bIT(?:AE|DE|DT|DC|E)_[A-Z0-9_]+\b',line):refs[typ].append(dict(file=p.name,line=i,text=line.strip()[:250]))
    sources=[dict(file=str(p.relative_to(ROOT)),sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in sorted((ROOT/'static/identity/resource_tables').glob('*Identity*'))if p.is_file()]
    result=dict(schema='original-identity-talent-effect-coverage-audit-v1',handled_in_core=sorted(handled),sources=sources,
        counts=dict(all_rows=len(rows),valid_rows=sum(r['valid']for r in rows),blocked_valid_rows=sum(r['valid']and bool(r['blocked_types'])for r in rows),
            blocked_paid_rows=sum(r['valid']and r['paid']and bool(r['blocked_types'])for r in rows),
            blocked_paid_nodes=len({(r['identity_id'],r['talent_id'])for r in rows if r['valid']and r['paid']and r['blocked_types']}),
            previous_blocked_valid_rows=sum(r['valid']and bool(r['previous_blocked_types'])for r in rows),
            previous_blocked_paid_rows=sum(r['valid']and r['paid']and bool(r['previous_blocked_types'])for r in rows),
            valid_rows_strict_skilldata_blocked=sum(r['valid']and bool(r['strict_skilldata_error'])for r in rows)),
        source_scope='Original valid rows and effect-gate potential only; not proof of prerequisite reachability or complete activity gameplay',
        supported_activity_consumers=identity_activity_effects.definitions(),
        effect_types_all=dict(alltypes),effect_types_valid=dict(validtypes),blocked_types=dict(blocked),source_references=dict(refs),rows=rows)
    return result

def main():
    result=audit();path=Path(__file__).with_name('talent_effect_coverage_audit.json')
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result['counts'],ensure_ascii=False));print('ITE types', {k:v for k,v in result['effect_types_valid'].items()if k.startswith('ITE_')})
    for iid in range(1,12):
        rows=[r for r in result['rows']if r['identity_id']==iid and r['valid']and r['paid']and r['blocked_types']]
        if rows:print(iid,rows[0]['identity_name'],'blocked paid rows',len(rows),'nodes',len({r['talent_id']for r in rows}), sorted({typ for r in rows for typ in r['blocked_types']}))
    print('saved',path.name)
if __name__=='__main__':main()
