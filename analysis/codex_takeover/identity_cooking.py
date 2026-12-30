"""Original cooking resource rules and detached transaction quotes.

No process, transport, save or item mutations. Native server discovery/proficiency
awards and critical-probability composition are not present in the recovered XML.
Quotes remain noncommittable until an explicitly named, trusted server award
policy resolves those fields. offline_award implements the offline server owner's
separate, documented reconstruction. It never unlocks the entire cookbook.
"""
from __future__ import annotations
from collections import Counter
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import json

CATALOG_PATH=Path(__file__).resolve().parent/'static'/'identity'/'cooking_catalog.json'
I32_MAX=(1<<31)-1

class CookingRuleError(ValueError):
    def __init__(self,reason):self.reason=reason;super().__init__(reason)

def _integer(v,name,minimum=0,maximum=I32_MAX):
    if type(v) is not int or not minimum<=v<=maximum:raise CookingRuleError('invalid_'+name)
    return v

def _parts(s,cast=int):return [cast(x) for x in str(s).split(';') if x!='']

class CookingCatalog:
    def __init__(self,data=None):
        self.data=deepcopy(data) if data is not None else json.loads(CATALOG_PATH.read_text(encoding='utf8'))
        if self.data.get('schema')!='original-cooking-resource-catalog-v1':raise CookingRuleError('catalog_schema')
    def recipe(self,recipe_id):
        try:return deepcopy(self.data['recipes'][str(recipe_id)])
        except KeyError:raise CookingRuleError('unknown_recipe')
    def material(self,template_id):
        try:return deepcopy(self.data['materials'][str(template_id)])
        except KeyError:raise CookingRuleError('not_original_cooking_material')
    def source(self):return deepcopy(self.data['sources'])

@lru_cache(maxsize=1)
def catalog():return CookingCatalog()

def validate_cooking(value,*,catalog_data=None):
    """Return canonical detached state; every saved key is a JSON string."""
    c=catalog_data or catalog()
    if not isinstance(value,dict) or set(value)-{'recipes'}:raise CookingRuleError('invalid_cooking_state')
    recipes=value.get('recipes',{})
    if not isinstance(recipes,dict) or len(recipes)>200:raise CookingRuleError('invalid_cooking_recipes')
    result={}
    for k,v in recipes.items():
        if type(k) is not str or not k.isascii() or not k.isdecimal() or str(int(k))!=k:raise CookingRuleError('invalid_recipe_state_key')
        c.recipe(int(k));result[k]=_integer(v,'recipe_proficiency')
    return {'recipes':dict(sorted(result.items(),key=lambda v:int(v[0])))}

def info_rows(cooking,*,catalog_data=None):
    return [(int(k),v) for k,v in validate_cooking(cooking,catalog_data=catalog_data)['recipes'].items()]

def is_unlocked(cooking,recipe_id,*,catalog_data=None):
    c=catalog_data or catalog();state=validate_cooking(cooking,catalog_data=c)
    row=c.recipe(recipe_id)
    return state['recipes'].get(str(recipe_id),0)>=int(row['iUnlockProf'])

def recommended_materials(recipe_id,*,catalog_data=None):
    c=catalog_data or catalog();r=c.recipe(recipe_id)
    ids=_parts(r['iMaterialID']);nums=_parts(r['iMaterialNum'])
    modes=_parts(r['enMaterialUseType'],str)
    if not(len(ids)==len(nums)==len(modes)) or len(ids)!=len(set(ids)):raise CookingRuleError('unsupported_recipe_material_layout')
    return [{'template_id':a,'amount':b,'mode':m} for a,b,m in zip(ids,nums,modes)]

def recommended_candidates(material_counts,*,catalog_data=None):
    """Bounded exact original recommendation matching, including first discovery.

This deliberately does not claim to implement all CMUT_ANY/REPLACEABLE category
or priority matching. It returns all exact candidates; ambiguity fails closed.
"""
    c=catalog_data or catalog();actual=Counter(material_counts)
    result=[]
    for rid in c.data['recipes']:
        try:expected=Counter({v['template_id']:v['amount'] for v in recommended_materials(int(rid),catalog_data=c)})
        except CookingRuleError:continue
        if expected==actual:result.append(int(rid))
    return sorted(result)

def practice_deco(practice_level,recipe_id,*,catalog_data=None):
    """Source row only. Missing gaps and rounding/award units are not synthesized."""
    c=catalog_data or catalog();gap=_integer(practice_level,'practice_level',1)-int(c.recipe(recipe_id)['iRecipeLevel'])
    hits=[v for v in c.data['practice_decos'].values() if int(v['nPracticeLevelGap'])==gap]
    return {'gap':gap,'row':deepcopy(hits[0]) if len(hits)==1 else None}

def quote_cook(cooking,request,inventory,*,practice_level,talents=None,vitality_current=None,money_current=None,catalog_data=None):
    """Validate original fields and return a side-effect-free candidate quote.

inventory is a sequence of authoritative {container,slot,template_id,amount,uid?}
rows. talents is the authoritative chef talentID -> level map. Material unlock
level uses cooking practice level, not actor level. The caller owns atomic bag,
vitality, money, binding and receipt validation and commits only resolved quotes.
"""
    c=catalog_data or catalog();state=validate_cooking(cooking,catalog_data=c)
    level=_integer(practice_level,'practice_level',1)
    if not isinstance(request,dict):raise CookingRuleError('invalid_request')
    requested=_integer(request.get('recipe_id'),'recipe_id')
    not_bound=_integer(request.get('not_bound',0),'not_bound',0,1)
    fire=_integer(request.get('fire_rid',0),'fire_rid',0,(1<<64)-1)
    mats=request.get('materials')
    if not isinstance(mats,list) or not 1<=len(mats)<=10:raise CookingRuleError('invalid_material_count')
    index={}
    for v in inventory:
        key=(v.get('container'),v.get('slot'))
        if key in index:raise CookingRuleError('duplicate_inventory_slot')
        index[key]=v
    seen_slots=set();seen_templates=set();consumes=[];counts={};talents=talents or {}
    for m in mats:
        if not isinstance(m,dict):raise CookingRuleError('invalid_material')
        container=_integer(m.get('container'),'container');slot=_integer(m.get('slot'),'slot');amount=_integer(m.get('amount'),'amount',1)
        key=(container,slot)
        if container!=2:raise CookingRuleError('material_not_in_bag')
        if key in seen_slots:raise CookingRuleError('duplicate_material_slot')
        seen_slots.add(key)
        item=index.get(key)
        if item is None:raise CookingRuleError('material_slot_empty')
        tid=_integer(item.get('template_id'),'template_id',1)
        if tid in seen_templates:raise CookingRuleError('duplicate_material_template')
        seen_templates.add(tid)
        stock=_integer(item.get('amount'),'inventory_amount',1)
        if stock<amount:raise CookingRuleError('material_amount_lacking')
        row=c.material(tid)
        if int(row['iUnlockLevel'])>level:raise CookingRuleError('material_practice_level_lacking')
        talent=int(row.get('iUnlockTalent','0'));need=int(row.get('iUnlockTalentLevel','0'))
        if talent and _integer(talents.get(str(talent),0),'talent_level')<need:raise CookingRuleError('material_talent_lacking')
        counts[tid]=amount
        consumed={'container':container,'slot':slot,'template_id':tid,'amount':amount,'expected_amount':stock}
        if 'uid' in item:consumed['uid']=deepcopy(item['uid'])
        consumes.append(consumed)
    matches=recommended_candidates(counts,catalog_data=c)
    if requested:
        if not is_unlocked(state,requested,catalog_data=c):raise CookingRuleError('recipe_not_unlocked_use_discovery')
        if requested not in matches:raise CookingRuleError('unsupported_nonrecommended_combination')
        rid=requested
    else:
        if len(matches)!=1:raise CookingRuleError('no_unique_original_recommended_recipe')
        rid=matches[0]
    row=c.recipe(rid)
    cost=int(row['iCostVitality']);money=int(row['iSuiyinCost'])
    if vitality_current is not None and _integer(vitality_current,'vitality_current')<cost:raise CookingRuleError('vitality_lacking')
    if money_current is not None and _integer(money_current,'money_current')<money:raise CookingRuleError('money_lacking')
    gaps=['original_recipe_proficiency_award','original_cooking_practice_award']
    if any(k in row for k in ('fCriticalRate','fFireCriticalRate','iCriticalProductId','iCriticalProductNum')):gaps.append('original_critical_probability_composition')
    if fire:gaps.append('bonfire_ownership_map_distance_and_active_validation')
    before=state['recipes'].get(str(rid),0)
    return {'kind':'original_cooking_candidate_quote','committable':False,'requested_recipe_id':requested,'recipe_id':rid,
      'recipe_name':row['szRecipeName'],'first_discovery':before<int(row['iUnlockProf']),'recipe_prof_before':before,
      'vitality_cost':cost,'money_cost':money,'money_resource_field':'iSuiyinCost','not_bound':not_bound,'fire_rid':fire,
      'consumes':consumes,'grants':[{'template_id':int(row['iProductId']),'amount':int(row['iProductNum'])}],
      'critical':False,'critical_branch_declared':any(k in row for k in ('fCriticalRate','iCriticalProductId')),
      'practice_deco':practice_deco(level,rid,catalog_data=c),'gaps':gaps,'cooking_before':state,
      'original_recipe':row,'sources':c.source(),'match_policy':'exact-original-recommended-ingredients-only-v1'}

def resolve_award(quote,*,recipe_prof_after,practice_gain,critical,policy_id,bonfire_verified=False):
    """Complete a quote using a separate, trusted server award policy.

The policy must be chosen by the server, never accepted from a wire request.
This function supplies no default discovery +1, RNG roll or practice formula.
"""
    if quote.get('kind')!='original_cooking_candidate_quote' or quote.get('committable'):raise CookingRuleError('invalid_quote')
    after=_integer(recipe_prof_after,'recipe_proficiency_after')
    if after<quote['recipe_prof_before']:raise CookingRuleError('recipe_proficiency_regression')
    gain=_integer(practice_gain,'practice_gain')
    if type(critical) is not bool:raise CookingRuleError('invalid_critical')
    if not isinstance(policy_id,str) or not policy_id.strip():raise CookingRuleError('missing_server_award_policy')
    if quote['fire_rid'] and not bonfire_verified:raise CookingRuleError('bonfire_not_verified')
    out=deepcopy(quote);row=out['original_recipe']
    if critical:
        if not all(k in row for k in ('iCriticalProductId','iCriticalProductNum')):raise CookingRuleError('critical_output_unknown')
        out['grants']=[{'template_id':int(row['iCriticalProductId']),'amount':int(row['iCriticalProductNum'])}]
    out['critical']=critical;out['recipe_prof_after']=after;out['practice_gain']=gain
    out['cooking_after']=deepcopy(out['cooking_before']);out['cooking_after']['recipes'][str(out['recipe_id'])]=after
    out['cooking_after']=validate_cooking(out['cooking_after'])
    out['award_policy']=policy_id;out['gaps']=[];out['committable']=True
    return out

def offline_award(quote,cooking,*,completed_count=1,catalog_data=None,bonfire_verified=False):
    """Explicit local reconstruction chosen by the offline server owner.

    One successfully committed request discovers that recipe (+1 absolute book
    proficiency). Cooking practice uses original PracticePlay nPracticeInc /
    nHuoliCost times this recipe's one vitality debit. Critical/bonus composition
    is not reconstructed; only the original normal output is granted. This is
    not evidence of the original server's award formula. Caller must atomically
    commit all quoted debits, grants, state and a durable request receipt before
    sending success. Merely asking for a quote never awards progression.
    """
    c=catalog_data or catalog()
    if _integer(completed_count,'completed_count',1)!=1:raise CookingRuleError('one_cook_per_request_required')
    state=validate_cooking(cooking,catalog_data=c)
    if quote.get('cooking_before')!=state:raise CookingRuleError('stale_cooking_quote')
    action=c.data['practice_actions'].get('RES_PRACTICE_PLAY_TYPE_COOK')
    if not action:raise CookingRuleError('original_cooking_practice_action_missing')
    denominator=int(action['nHuoliCost']);numerator=int(action['nPracticeInc'])
    cost=_integer(quote.get('vitality_cost'),'vitality_cost',1)
    if denominator<=0 or numerator<0 or cost*numerator%denominator:raise CookingRuleError('unsupported_original_practice_ratio')
    result=resolve_award(quote,recipe_prof_after=quote['recipe_prof_before']+1,
        practice_gain=cost*numerator//denominator,critical=False,
        policy_id='offline-original-cost-cook-progress-v1',bonfire_verified=bonfire_verified)
    result['offline_progress_policy']={'completed_count':1,'original_practice_base_cost':denominator,
        'original_practice_base_gain':numerator,'recipe_vitality_charged_once':cost}
    result['limitations']=['recipe proficiency +1 is an explicit local reconstruction',
        'original critical probability, bonfire bonuses, identity bonuses and practice-deco composition are not reproduced']
    return result
