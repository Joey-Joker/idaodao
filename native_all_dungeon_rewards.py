"""Pure, versioned all-map offline reward quotes; no save, wallet or game writes.

Routes by encounter identity using native_all_dungeon_content.reward_route.
Caller owns kill/instance deduplication and a single pending-inventory commit.
selectionUnknown remains true: this is explicit offline sampling, not recovered
official dispatch, eligibility or AddRewardConfig trigger semantics.
"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math
from native_all_dungeon_content import reward_route

POLICY='offline-all-cached-hierarchical-loot-v1'
SCRIPT_POLICY='offline-uniform-original-script-physical-candidate-one-bound-item-v1'
PATH=Path(__file__).resolve().parent/'static/dungeons/drop_rules/all_normalized_pools.json'
class RewardRejected(ValueError):pass

@lru_cache(maxsize=1)
def catalog():
    d=json.loads(PATH.read_bytes())
    if d.get('schema')!='all-original-cache-normalized-rewards' or d.get('version')!=1 or d.get('policy')!=POLICY or d.get('closure',{}).get('complete') is not True:raise RewardRejected('unsupported_reward_catalog')
    return d

def _draw(rng,stop):
    if type(stop) is not int or stop<1:raise RewardRejected('invalid_draw_bound')
    n=rng.randrange(stop)
    if type(n) is not int or not 0<=n<stop:raise RewardRejected('invalid_rng_integer')
    return n

def _gate(rng,p):
    if type(p) not in (int,float) or not math.isfinite(p) or not 0<=p<=1:raise RewardRejected('invalid_probability')
    if p in (0,1):return bool(p)
    n=rng.random()
    if type(n) not in (int,float) or not math.isfinite(n) or not 0<=n<1:raise RewardRejected('invalid_rng_probability')
    return n<p

def sample_pool(pool,rng):
    """Explicit offline physical-only draw; also useful for deterministic CPU QA."""
    if not _gate(rng,pool['probability']):return []
    grants={}
    for parcel in pool['parcels']:
        if not _gate(rng,parcel['probability']):continue
        for group in parcel['groups']:
            if not _gate(rng,group['probability']):continue
            items=group['items'];total=sum(i['weight'] for i in items)
            if not total:continue
            if type(group['rounds']) is not int or not 0<=group['rounds']<=100:raise RewardRejected('invalid_round_bound')
            for _ in range(group['rounds']):
                roll=_draw(rng,total);chosen=None
                for item in items:
                    if roll<item['weight']:chosen=item;break
                    roll-=item['weight']
                if chosen is None:raise RewardRejected('invalid_weight_total')
                if not chosen['physical']:continue
                count=chosen['count']+(_draw(rng,chosen['extra_count']+1) if chosen['extra_count'] else 0)
                if not count:continue
                bound=any(x['bound'] for x in (pool,parcel,group,chosen));key=(chosen['template'],bound)
                grants[key]=grants.get(key,0)+count
    # The existing pending-loot journal records count<=65535 per line. Split
    # large legitimate original counts, preserving the total rather than clamp.
    result=[]
    for (template,bound),remaining in grants.items():
        while remaining:
            count=min(remaining,65535);result.append(dict(template=template,count=count,bound=bound));remaining-=count
    if len(result)>64:raise RewardRejected('reward_journal_line_bound')
    return result

def reward_details(map_id,boss_id,rng):
    if not callable(getattr(rng,'random',None)) or not callable(getattr(rng,'randrange',None)):raise RewardRejected('invalid_rng')
    route=reward_route(map_id,boss_id);kind=route['kind']
    result=dict(policy=POLICY,selectionUnknown=True,route=route,grants=[])
    if kind=='none':return result
    supplement=catalog().get('supplemental_routes',{}).get(str(map_id))
    if supplement is not None:
        result['policy']=supplement['policy'];result['original_event_reward_evidence']=copy.deepcopy(supplement)
        if 'boss_groups' in supplement:
            binding=supplement['boss_groups'].get(str(boss_id))
            if binding is None:raise RewardRejected('exact_npc_symbol_binding_missing')
            result['grants']=sample_pool(catalog()['normalized_pools'][str(binding['group_id'])],rng)
            result['selected_original_npc_symbol_binding']=copy.deepcopy(binding)
            return result
        if boss_id==supplement['final_encounter_id']:result['grants']=copy.deepcopy(supplement['grants'])
        else:result['reason']='offline_original_config_reserved_for_final_encounter'
        return result
    if kind=='original_ui_drop_group':
        pool=catalog()['normalized_pools'].get(str(route['group_id']))
        if pool is None:raise RewardRejected('original_group_not_captured')
        result['grants']=sample_pool(pool,rng);return result
    if kind!='offline_original_script_candidates':raise RewardRejected('unknown_reward_route')
    candidates=route['candidates'];result['policy']=SCRIPT_POLICY
    if not candidates:
        result['reason']='no_proven_original_physical_reward_source';return result
    # One eligible original physical template per encounter, uniformly chosen.
    # Count1/boundTrue are the documented reconstruction, not original count.
    unique={}
    for item in candidates:
        template=item['template']
        if str(template) not in catalog()['item_templates']:raise RewardRejected('script_template_not_validated')
        unique.setdefault(template,item)
    selected=list(unique.values())[_draw(rng,len(unique))]
    result['selected_original_script_source']=copy.deepcopy(selected)
    result['grants']=[dict(template=selected['template'],count=1,bound=True)]
    return result

def reward_quote(map_id,boss_id,rng):return reward_details(map_id,boss_id,rng)['grants']

def reward_policy_summary(map_id):
    """Detached portal-readable policy/differences, without consuming entropy."""
    reward_route(map_id,1) # Validate an actual supported map.
    if map_id==10127:
        return dict(map_id=map_id,policy=SCRIPT_POLICY,selectionUnknown=True,final_encounter_id=3,
                    candidates=reward_route(map_id,3)['candidates'],weekly_first_clear=True)
    supplement=catalog().get('supplemental_routes',{}).get(str(map_id))
    if supplement is not None:
        return dict(map_id=map_id,selectionUnknown=True,**copy.deepcopy(supplement))
    return dict(map_id=map_id,policy=POLICY,selectionUnknown=True,differences=copy.deepcopy(catalog()['offline_differences']))

def item_policies(existing=None):
    """Exact original template policies; no template-number inference/defaults.

    0/1 are the established ordinary item unbound/bound wire flags, matching the
    existing MallCatalog policy. Equipment durability0 is retained when explicit
    in the original item catalog; missing equipment durability is rejected.
    Returns a detached merged mapping. Caller chooses its registration boundary.
    """
    from native_purchase_store import ItemPolicy
    raw_path=Path(__file__).resolve().parent/'static/mall/item_catalog.json'
    raw=raw_path.read_bytes();expected=next(r['sha256'] for r in catalog()['other_sources'] if r['path']=='static/mall/item_catalog.json')
    if hashlib.sha256(raw).hexdigest()!=expected:raise RewardRejected('original_item_catalog_hash_changed')
    original=json.loads(raw)['items'];result={} if existing is None else dict(existing)
    for key,row in catalog()['item_templates'].items():
        if original.get(key)!=row:raise RewardRejected('reward_template_differs_from_original:'+key)
        kind=row['kind'];stack=row['stack_limit']
        if kind not in ('normal','equipment') or type(stack) is not int or not 1<=stack<=65535:raise RewardRejected('unsupported_original_item_policy:'+key)
        durability=row['durability']
        if kind=='equipment':
            if stack!=1 or type(durability) is not int or not 0<=durability<=65535:raise RewardRejected('invalid_original_equipment_policy:'+key)
        else:
            if durability is not None and (type(durability) is not int or durability!=0):raise RewardRejected('unexpected_normal_durability:'+key)
            durability=0 # Structural N/A for NormalItem, not invented gear wear.
        policy=ItemPolicy(kind,stack,durability,allowed_flags=(0,1));tid=int(key)
        if tid in result and result[tid]!=policy:raise RewardRejected('existing_policy_conflict:'+key)
        result[tid]=policy
    return result

def validate_sources():
    for ref in [*catalog()['source_captures'],*catalog()['other_sources']]:
        path=Path(ref['path']);path=path if path.is_absolute() else PATH.parents[3]/path
        if hashlib.sha256(path.read_bytes()).hexdigest()!=ref['sha256']:raise RewardRejected('source_hash_mismatch:'+str(path))
    return True
