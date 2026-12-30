"""Pure, versioned OFFLINE reconstruction; never mutates game, wallet or saves.

content(map_id) returns a detached map descriptor. Boss keys are 1-based UI
boss_id, template_id, name, max_hp, original_definition.attributes, model,
position (Z unresolved), skills and ai.original_tree. No claim is made that the
offline sequence, sampling algorithm, ignored control gates or mode scaling is
the missing official server implementation. See offline_content.json policies.

reward_quote(map_id,boss_id,rng) returns physical item grants only. rng must
provide random() and randrange(stop), such as random.Random(seed). The caller
owns death eligibility, single commit/dedup, weekly limits and inventory queue.
An empty result is a legitimate independent-gate outcome, not an error.
"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math

RULE_VERSION='offline-ui-order-and-cached-hierarchical-loot-v2'
CONTENT_PATH=Path(__file__).resolve().parent/'static/dungeons/offline_content.json'

class ContentRejected(ValueError):pass

@lru_cache(maxsize=1)
def _catalog():
    data=json.loads(CONTENT_PATH.read_text(encoding='utf8'))
    if data.get('schema')!='offline-dungeon-content' or data.get('version')!=2 or data.get('rule_version')!=RULE_VERSION:
        raise ContentRejected('unsupported_content_version')
    return data

def _map(map_id):
    if type(map_id) is not int:raise ContentRejected('invalid_map_id')
    try:return _catalog()['maps'][str(map_id)]
    except KeyError:raise ContentRejected('unsupported_map') from None

def content(map_id):return copy.deepcopy(_map(map_id))

def _boss(map_id,boss_id):
    if type(boss_id) is not int:raise ContentRejected('invalid_boss_id')
    for boss in _map(map_id)['bosses']:
        if boss['boss_id']==boss_id:return boss
    raise ContentRejected('unsupported_boss')

def _int(value,name,minimum=0,maximum=2**31-1):
    if type(value) is not int or not minimum<=value<=maximum:raise ContentRejected('invalid_'+name)
    return value

def _chance(value,rng):
    if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=1:
        raise ContentRejected('invalid_probability')
    # Deterministic-gate entropy contract retained from v1 into v2.
    if value==0:return False
    if value==1:return True
    roll=rng.random()
    if type(roll) not in (int,float) or not math.isfinite(roll) or not 0<=roll<1:
        raise ContentRejected('invalid_rng_probability')
    return roll<value

def _draw(rng,stop):
    value=rng.randrange(stop)
    if type(value) is not int or not 0<=value<stop:raise ContentRejected('invalid_rng_integer')
    return value

def reward_quote(map_id,boss_id,rng):
    reward=_boss(map_id,boss_id)['reward']
    if not callable(getattr(rng,'random',None)) or not callable(getattr(rng,'randrange',None)):
        raise ContentRejected('invalid_rng')
    if reward['mode']=='uniform-boss-preview-v1':
        candidates=reward['preview_templates']
        if not candidates:raise ContentRejected('missing_preview_candidates')
        return [dict(template=candidates[_draw(rng,len(candidates))],count=1,bound=True)]
    if reward['mode']!='hierarchical-cached-pool-v2':raise ContentRejected('unsupported_reward_mode')
    pool=reward['resolved_pool'];grants=[]
    if not _chance(pool['m_fPosibility'],rng):return []
    for parcel in pool['parcels']['rows']:
        if parcel['m_nItemGroupListId']:raise ContentRejected('unresolved_parcel_list')
        if not _chance(parcel['m_fPosibility'],rng):continue
        for group in parcel['item_groups']['rows']:
            if group['m_nItemListId']:
                resolution=group.get('external_resolution',{})
                if resolution.get('list_id')!=group['m_nItemListId'] or resolution.get('policy')!='offline-append-inline-and-external-items-v2':
                    raise ContentRejected('unresolved_item_list')
            if not _chance(group['m_fPosibility'],rng):continue
            rounds=_int(group['m_nRound'],'rounds',0,100)
            candidates=group['resolved_items']
            weights=[_int(i['m_nWeight'],'weight',0,100000000) for i in candidates]
            total=sum(weights)
            if not total:continue
            for _ in range(rounds):
                roll=_draw(rng,total);item=None
                for candidate,weight in zip(candidates,weights):
                    if roll<weight:item=candidate;break
                    roll-=weight
                if item['m_enType'] not in (0,1):continue # type2 currency deliberately omitted
                template=_int(item['m_nItemID'],'template',1)
                if str(template) not in _catalog()['item_templates']:raise ContentRejected('unknown_item_template')
                count=_int(item['m_nCount'],'count',0,1000000)
                ext=_int(item['m_nExtCount'],'extended_count',0,1000000)
                if ext:count+=_draw(rng,ext+1)
                if count:
                    grants.append(dict(template=template,count=count,bound=any(x['m_bBound'] for x in (pool,parcel,group,item))))
    # Aggregate identical template+binding while preserving first appearance.
    merged={}
    for grant in grants:
        key=(grant['template'],grant['bound'])
        if key not in merged:merged[key]=grant
        else:merged[key]['count']+=grant['count']
    return list(merged.values())

def validate_sources():
    """Explicit offline audit; does not mmap/read the 2.5GB original at import."""
    base=Path(__file__).resolve().parent;checked=[]
    for relative,expected in _catalog()['sources'].items():
        path=base/relative;raw=path.read_bytes()
        if len(raw)!=expected['length'] or hashlib.sha256(raw).hexdigest()!=expected['sha256']:
            raise ContentRejected('source_hash_mismatch:'+relative)
        checked.append(relative)
    return checked
