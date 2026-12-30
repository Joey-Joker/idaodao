"""Bounded static source report only; no production edits/process/save access."""
from pathlib import Path
import copy,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from identity_catalog import IdentityCatalog,LEVEL_ENUM
import identity_core,identity_activity_effects,identity_performance

KINDS=('ITAE_DOUBLE_PROF_RATE','ITAE_COOK_DOUBLE_PROF_RATIO')
TARGETS=((8,34),(10,24),(2,30),(1,58),(9,22),(7,24),(4,22),(11,22),(11,12))

def original_path(iid,tid):
 """Original paid quote path, first OR branch; not production authorization."""
 c=IdentityCatalog();gender='SEX_FEMALE'if iid==1 else'SEX_MALE';role=dict(level=130,gender=gender)
 core=identity_core.initial_core(130,gender,1000,c)
 core=identity_core.quote(role,core,dict(action='change',identity_id=iid,identity_index=1),1000,c)['progress']
 steps=[];visiting=set()
 allowed={'ITE_LEARN_SKILL','ITE_ADD_SPELL_DECO','ITE_LEARN_CRAFT_SKILL','ITE_LEARN_CRAFT_RECIPE','ITE_ADD_ITEM','ITE_LEARN_MUSIC',
          *identity_activity_effects.SUPPORTED_ACTIVITY_ATTRS,*identity_performance.SUPPORTED_ACTIVITY_ATTRS}
 def talents():return {n['talent_id']:n['talent_level']for n in core['identities'][0]['talents']}
 def learn(t,level):
  nonlocal core
  if talents().get(t,0)>=level:return
  if(t,level)in visiting:raise ValueError('original prerequisite cycle')
  visiting.add((t,level))
  for rank in range(talents().get(t,0)+1,level+1):
   r=c.talent(iid,t,rank);needed=LEVEL_ENUM[r['enIdentityLevel']]
   while c.level_for_talents(iid,talents())<needed:
    upgrade=c.levels[(iid,c.level_for_talents(iid,talents()))]
    for n in range(1,5):
     u=int(upgrade.get('iUpgradeTalentID'+str(n),0));v=int(upgrade.get('iUpgradeTalentLevel'+str(n),0))
     if u:learn(u,v)
   prereq=[(int(r.get('iPreTalentID'+str(n),0)),int(r.get('iPreTalentLevel'+str(n),0)))for n in range(1,5)]
   prereq=[p for p in prereq if p[0]]
   if prereq and not any(talents().get(p,0)>=v for p,v in prereq):learn(*prereq[0])
   core['talent_exp']['exp']=core['talent_exp']['max_exp'] # Audit earned budget, NOT a real saved grant.
   q=identity_core.quote(role,core,dict(action='learn',identity_id=iid,talent_id=t,talent_level=rank),1000,c)
   effects=[e['type']for e in q['effects']]
   steps.append(dict(talent_id=t,level=rank,name=r['szTalenName'],original_row_id=int(r['iID']),cost=q['costs'],effects=effects,
     current_activity_blockers=[e for e in effects if e not in allowed]))
   core=q['progress']
  visiting.remove((t,level))
 learn(tid,1)
 first=next((r for r in steps if r['current_activity_blockers']),None)
 return dict(identity_id=iid,talent_id=tid,original_first_or_paid_quote_steps=steps,
   first_current_activity_blocker=first,production_authorized=False,
   note='Pure original prerequisites/costs, not a blanket SkillData/profile consumer proof or live paid learning; alternate OR paths not excluded')

def report():
 c=IdentityCatalog();rows=[]
 for key,r in c.talents.items():
  effects=[e for e in c.effects(r)if e['type']in KINDS]
  if effects:rows.append(dict(key=list(key),original_row=copy.deepcopy(r),effects=effects))
 files=[*c.base.glob('Anonymous.IdentityTalentTable_*'),*c.base.glob('Anonymous.IdentityAttrTable_*'),
  ROOT/'static/identity/attr_effect_enum.json',ROOT/'static/identity/pet_talent_attribute_native.txt',
  *(ROOT/name for name in('identity_crafting.py','identity_cooking.py','identity_practice.py','native_identity.py','identity_activity_effects.py'))]
 sources=[dict(file=str(p.relative_to(ROOT)),sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in files]
 return dict(schema='read-only-double-proficiency-audit-v1',production_changed=False,sources=sources,rows=rows,
  attributes={k:dict(index=c.attribute_indices[k],rule=c.attribute_rules[k])for k in KINDS},
  paths=[original_path(*p)for p in TARGETS],
  native_transport=dict(handler='0x22e86f0..0x22e8795',enum35='0x4b65bc7',enum89='0x4b66428',
    arithmetic='raw97I32 copy, no division in transport',original_server_rng_formula_recovered=False),
  unit35=dict(values=[1,2,3,4,5],upper=100,description_has_double=True,description_has_numeric_percentage=False,
    denominator100='plausible inference only; explicit local choice required',proficiency_domain='original settlement consumer not recovered'),
  unit89=dict(values=[500,1000,1500,2000,2500],described_percentages=[5,10,15,20,25],upper=10000,
    denominator=10000,domain='cookbook recipe proficiency ONLY; not PracticePlay/craft/identity exp'),
  current_consumers=dict(attr35=False,attr89=False,current_c4f_blocked=True,
    craft='_progress adds raw recipe nExpAdd; NativeIdentity._craft draws mutable self.rng.randrange(total) before commit; no frozen pending ticket',
    cooking='offline_award recipe_prof_before+1; PracticePlay original ratio; neither reads35/89; production consistency check compares practice_gain'),
  proposals=dict(enabled=False,craft='Need explicit35 denominator/domain approval, actual learned aggregate frozen with product draw in durable generation ticket before RNG; add base_gain once more on roll success through original thresholds',
    cook='89 source explicitly supports raw/10000 chance; only committed cookbook +1 becomes+2 on one frozen roll, Practice/vitality/items/exp unchanged; no88/57 expansion',
    replay='Reserve pending seed before any random resolution. Canonical material UID/count generation+recipe/crafting generation binds changed flows to the same ticket; real request receipt still authorizes a single atomic debit/grant/progress commit'))

if __name__=='__main__':
 result=report();out=Path(__file__).with_name('double_proficiency_audit.json');out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps(dict(rows=len(result['rows']),paths=[(r['identity_id'],r['talent_id'],[(n['talent_id'],n['level'])for n in r['original_first_or_paid_quote_steps']],r['first_current_activity_blocker']['current_activity_blockers']if r['first_current_activity_blocker']else[])for r in result['paths']]),ensure_ascii=False))
