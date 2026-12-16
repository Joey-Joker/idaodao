"""Pure local Atlas creation policy; original requirements/resources/codecs.

offline-atlas-creation-v1 is an explicit offline settlement policy, not recovered
server code. Coordinator supplies authoritative scene/region, craft state and bag
counts, atomically applies returned costs/grants/effects, then sends packets.
No persistence, process/UI access, item ID inference or achievement writes.
"""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import hashlib,json,math,struct
from identity_performance_atlas import atlas,geometric_gate,catalog
import identity_performance_atlas_protocol as wire

POLICY='offline-atlas-creation-v1'
COLLECTION_POLICY='offline-atlas-collection-v1'
SOURCE=Path(__file__).resolve().parent/'static/identity/activity_resources_20261101_084232.json'
SOURCE_SHA='202d30f501f5f7d6fdbcf36f0f31bc1fc38292c5b71321ac5d68ee70cec0645e'
ITEM_SOURCE=Path(__file__).resolve().parent/'static/mall/item_catalog.json'
WAIVABLE_TYPES=frozenset((14,54,56))

class AtlasRuleError(ValueError):pass

def _int(n,low=0,high=(1<<31)-1):
    if type(n)is not int or not low<=n<=high:raise AtlasRuleError('atlas integer bounds')
    return n

def _now(value):
    if type(value)is not int or not 0<=value<(1<<31):raise AtlasRuleError('atlas integer epoch seconds required')
    return value

def _cast_seconds(row):
    value=_int(row['cast_time_ms'],1)
    if value%1000:raise AtlasRuleError('atlas unsupported sub-second original cast duration')
    return value//1000

@lru_cache(maxsize=1)
def _conditions():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise AtlasRuleError('atlas condition capture SHA')
    snap=json.loads(raw)['snapshot']['atlas_conditions']
    if snap.get('missing') or snap['schema']!='original-atlas-condition-prefix-rpm-v1':raise AtlasRuleError('atlas condition source incomplete')
    rows={}
    for row in snap['rows']:
        prefix=bytes.fromhex(row['raw'])
        if len(prefix)!=28 or hashlib.sha256(prefix).hexdigest()!=row['raw_sha256']:raise AtlasRuleError('atlas condition source integrity')
        if struct.unpack_from('<i',prefix)[0]!=row['id']or list(struct.unpack_from('<4i',prefix,12))!=[row['condition_type']]+row['parameters']:
            raise AtlasRuleError('atlas condition parsed prefix mismatch')
        rows[row['id']]=deepcopy(row)
    return rows

def initial_state():
    return {'version':1,'collections':{},'collection_exp':0,'collection_records':{},
            'recipes':[],'pending':None,'completed_tokens':[]}

def creation_product(atlas_id,token,*,first_creation):
    """Trusted-server token freezes the explicit first/repeat product policy.

    Actual original weighted recipe products are preserved on repeats. The
    first collectible guarantee is a local rule, not an official drop claim.
    """
    from identity_craft_catalog import catalog as craft_catalog
    _token(token)
    if type(first_creation)is not bool:raise AtlasRuleError('atlas first creation flag')
    row=atlas(atlas_id);c=craft_catalog();products=c.products(row['recipe_id'])
    if c.recipe(row['recipe_id'])['skill_type']!=1:raise AtlasRuleError('atlas original recipe skill mismatch')
    collectible=next((p for p in products if p['template_id']==row['item_id']and p['amount']==1),None)
    if collectible is None:raise AtlasRuleError('atlas original collectible not a recipe product')
    if first_creation:
        chosen=collectible;ticket=None;policy='first-creation-guaranteed-collectible-original-item'
    else:
        total=sum(p['weight']for p in products)
        ticket=int.from_bytes(hashlib.sha256(b'atlas-original-repeat-v1\0'+str(atlas_id).encode()+b'\0'+token.encode()).digest(),'big')%total
        end=0;chosen=None
        for product in products:
            end+=product['weight']
            if ticket<end:chosen=product;break
        if chosen is None:raise AtlasRuleError('atlas original weighted ticket')
        policy='repeat-original-recipe-weights'
    return dict(template_id=chosen['template_id'],amount=chosen['amount'],ticket=ticket,policy=policy)

def _condition_definition(condition_id,provided=None):
    original=_conditions().get(condition_id)
    if provided is None:return original
    if type(provided)is not dict or len(provided)>4:raise AtlasRuleError('atlas condition definition bounds')
    row=provided.get(condition_id,provided.get(str(condition_id)))
    if row is None:return original
    if type(row)is not dict or type(row.get('raw'))is not str:raise AtlasRuleError('atlas condition original raw prefix required')
    try:raw=bytes.fromhex(row['raw'])
    except ValueError:raise AtlasRuleError('atlas condition prefix hex')
    if len(raw)!=28:raise AtlasRuleError('atlas condition prefix size')
    actual_id=struct.unpack_from('<i',raw)[0];kind,*params=struct.unpack_from('<4i',raw,12)
    if actual_id!=condition_id or not 0<=kind<=461:raise AtlasRuleError('atlas condition original ID/type')
    result=dict(id=actual_id,condition_type=kind,parameters=params)
    if original and (original['condition_type']!=kind or original['parameters']!=params):raise AtlasRuleError('atlas condition original resource changed')
    return result

def time_condition_values(atlas_id,game_hour,*,condition_definitions=None):
    """Original type57 comparison, given the actual world-clock hour float.

    This does not turn a wall-clock hour into a game hour. Native1F0C9A0 uses
    float32 intermediates and epsilon at582E448, with separate wrap/equal cases.
    """
    if type(game_hour)not in(int,float)or not math.isfinite(game_hour)or not 0<=game_hour<=24:
        raise AtlasRuleError('original game-clock hour unavailable')
    f32=lambda x:struct.unpack('<f',struct.pack('<f',x))[0]
    hour=f32(game_hour);epsilon=f32(0.016);result={}
    for requirement in atlas(atlas_id)['conditions']:
        if not requirement['id']:continue
        original=_condition_definition(requirement['id'],condition_definitions)
        if original is None:raise AtlasRuleError('atlas condition definition not audited for this map')
        if original['condition_type']!=57:continue
        start,end=original['parameters'][:2];start=f32(start);end=f32(end)
        if start<end:valid=hour>f32(start+epsilon)and hour<f32(end-epsilon)
        elif start>end:valid=hour>=start or hour<=end
        else:valid=hour==start
        result[str(requirement['id'])+':'+str(requirement['param'])]=valid
    return result

def validate_state(state):
    if type(state)is not dict or set(state)-{'first_created'}!=set(initial_state())or type(state['version'])is not int or state['version']!=1:raise AtlasRuleError('atlas state schema')
    if type(state['collections'])is not dict or len(state['collections'])>1000:raise AtlasRuleError('atlas collection bounds')
    for key,value in state['collections'].items():
        if str(_int(int(key),1,1000))!=key:raise AtlasRuleError('atlas collection key')
        atlas(int(key));_int(value,1)
    _int(state['collection_exp'],0,(1<<63)-1)
    if type(state['collection_records'])is not dict or set(state['collection_records'])!=set(state['collections']):raise AtlasRuleError('atlas collection record mismatch')
    expected_exp=0
    for key,record in state['collection_records'].items():
        if record!=collection_manifest(int(key)):raise AtlasRuleError('atlas collection policy/source mismatch')
        expected_exp+=record['source_exp']
    if state['collection_exp']!=expected_exp:raise AtlasRuleError('atlas collection experience ledger mismatch')
    if type(state['recipes'])is not list or len(state['recipes'])>89 or len(set(state['recipes']))!=len(state['recipes']):raise AtlasRuleError('atlas recipe bounds')
    valid_recipes={row['recipe_id']for row in catalog()['rows'].values()}
    for recipe in state['recipes']:
        if _int(recipe,1)not in valid_recipes:raise AtlasRuleError('unknown original atlas recipe')
    # 旧档仅记录首次创作过的配方，不用重登或复作的时间覆盖它。
    times=state.get('first_created',{})
    if type(times)is not dict or not times.keys() <= set(map(str,state['recipes'])):
        raise AtlasRuleError('atlas creation time without recipe')
    for stamp in times.values():_int(stamp,1)
    if type(state['completed_tokens'])is not list or len(state['completed_tokens'])>512 or len(set(state['completed_tokens']))!=len(state['completed_tokens']):raise AtlasRuleError('atlas receipt bounds')
    for token in state['completed_tokens']:_token(token)
    p=state['pending']
    if p is not None:
        if type(p)is not dict or set(p)!={'atlas_id','token','scope','materials','material_signature','tool_signature','started_at','finish_at','waivers','product'}:raise AtlasRuleError('atlas pending schema')
        row=atlas(p['atlas_id']);_token(p['token']);_now(p['started_at']);_now(p['finish_at'])
        if p['finish_at']!=p['started_at']+_cast_seconds(row):raise AtlasRuleError('atlas cast duration')
        if p['product']!=creation_product(p['atlas_id'],p['token'],first_creation=row['recipe_id']not in state['recipes']):raise AtlasRuleError('atlas frozen original product policy mismatch')
        _scope(p['scope']);_materials(p['materials']);_signature(p['tool_signature']);_signature(p['material_signature'])
        if type(p['waivers'])is not list or len(p['waivers'])>4:raise AtlasRuleError('atlas waiver bounds')
    return state

def _token(value):
    if type(value)is not str or not 1<=len(value)<=128:raise AtlasRuleError('atlas command token')
    return value

def _signature(value):
    if value is not None and (type(value)is not str or not 1<=len(value)<=256):raise AtlasRuleError('atlas tool signature')
    return value

def _scope(value):
    if type(value)is not dict or set(value)!={'actor','scene','map_id','region_id'}:raise AtlasRuleError('atlas scope schema')
    _int(value['actor'],1,(1<<64)-1);_int(value['map_id'],1);_int(value['region_id'])
    if type(value['scene'])is not str or not 1<=len(value['scene'])<=128:raise AtlasRuleError('atlas scene')
    return deepcopy(value)

def _materials(value):
    if type(value)is not dict or len(value)>32:raise AtlasRuleError('atlas material state')
    for k,n in value.items():
        if type(k)is not str or not k.isdecimal()or str(int(k))!=k:raise AtlasRuleError('atlas material template')
        _int(int(k),1);_int(n)
    return deepcopy(value)

def _context(context,row):
    if type(context)is not dict or context.get('dead')is not False:raise AtlasRuleError('atlas actor dead/unavailable')
    scope=_scope({k:context[k]for k in('actor','scene','map_id','region_id')})
    if not geometric_gate(row['atlas_id'],scope['map_id'],scope['region_id']):raise AtlasRuleError('atlas map/region mismatch')
    if _int(context['actor_level'],1)<row['actor_level']:raise AtlasRuleError('atlas actor level')
    # This value is projected from the actual saved original CRAFT_ATLAS skill.
    # It is not initialized by this adapter and no talent is auto-granted.
    if _int(context['craft_skill_level'])<row['craft_skill_level']:raise AtlasRuleError('atlas craft skill level')
    # Explicit offline policy approved by the coordinator: this original
    # "creation proficiency requirement" is a ManufactureLevel type1 level.
    if _int(context['craft_proficiency_level'],1)<int(row['original']['m_nExpCondition']):raise AtlasRuleError('atlas creation proficiency level')
    counts=_materials(context['materials']);needed={}
    for item in row['materials']:
        key=str(item['template_id']);amount=counts.get(key,0)
        if amount<item['amount']:raise AtlasRuleError('atlas material insufficient')
        needed[key]=amount
    return scope,needed,_signature(context.get('tool_signature'))

def _condition_gate(context,row):
    values=context.get('condition_values',{})
    if type(values)is not dict:raise AtlasRuleError('atlas condition state')
    waived=[]
    for requirement in row['conditions']:
        if not requirement['id']:continue
        key=str(requirement['id'])+':'+str(requirement['param'])
        value=values.get(key)
        if value is not None and type(value)is not bool:raise AtlasRuleError('atlas condition bool')
        original=_condition_definition(requirement['id'],context.get('condition_definitions'))
        if original is None:raise AtlasRuleError('atlas condition definition not audited for this map')
        if value is True:continue
        if value is False:raise AtlasRuleError('atlas original condition not satisfied: '+key)
        kind=original['condition_type']
        if kind not in WAIVABLE_TYPES:raise AtlasRuleError('atlas time/condition state unavailable: '+key)
        waived.append(dict(condition_id=requirement['id'],condition_param=requirement['param'],
            condition_type=kind,original_parameters=deepcopy(original['parameters']),
            label=requirement['label'],name=requirement['name'],
            policy=POLICY,status='waived_offline',reason='authoritative offline weather/exploration state unavailable'))
    return waived

def _result(state,packets=(),**extra):
    return dict(progress=state,packets=list(packets),costs={},grants=[],effects=[],
        diagnostics=[],policy=POLICY,**extra)

def _cancel(state,reason):
    old=state['pending'];state['pending']=None
    result=_result(state)
    if old:result['diagnostics'].append(dict(event='atlas_creation_cancelled',reason=reason,atlas_id=old['atlas_id'],token=old['token']))
    return result

def reconcile(context,state,now):
    """Revocation checks only; never completes/spends as a side effect."""
    validate_state(state);_now(now);current=deepcopy(state);p=current['pending']
    if p is None:return _result(current)
    try:
        scope,counts,tool=_context(context,atlas(p['atlas_id']))
        if scope!=p['scope']or counts!=p['materials']or tool!=p['tool_signature']or _signature(context.get('material_signature'))!=p['material_signature']:
            return _cancel(current,'scope_tool_or_materials_changed')
        _condition_gate(context,atlas(p['atlas_id']))
    except (ValueError,KeyError,TypeError):return _cancel(current,'context_or_requirement_revoked')
    return _result(current)

def quote(context,state,command,now):
    """Commands: atlas_create(token,id), atlas_tick(token), collect_list, cancel.

    Start emits a cast instruction for the coordinator, not an immediate success
    response. Completion must be an atomic material/item/recipe transaction before
    the original45C6 response is delivered. Failed commit must retain old state.
    """
    validate_state(state);_now(now)
    if type(command)is not dict:raise AtlasRuleError('atlas command')
    action=command.get('action');current=deepcopy(state)
    if action=='atlas_collect_list':
        times=[current['collections'].get(str(i),0)for i in range(1,1001)]
        return _result(current,[wire.collection_list(times)])
    if action=='atlas_cancel':return _cancel(current,'requested_cancel')
    if action=='atlas_collect':raise AtlasRuleError('atlas collection reward domains unresolved; book not consumed')
    if action not in('atlas_create','atlas_tick'):raise AtlasRuleError('atlas unsupported action')
    token=_token(command['token'])
    if token in current['completed_tokens']:return _result(current,idempotent=True)
    if action=='atlas_create':
        row=atlas(command['atlas_id']);scope,counts,tool=_context(context,row)
        waived=_condition_gate(context,row)
        if current['pending']:
            if current['pending']['token']==token and current['pending']['atlas_id']==row['atlas_id']:
                return _result(current,idempotent=True)
            raise AtlasRuleError('atlas creation already pending')
        current['pending']=dict(atlas_id=row['atlas_id'],token=token,scope=scope,
            materials=counts,material_signature=_signature(context.get('material_signature')),tool_signature=tool,started_at=now,
            finish_at=_now(now+_cast_seconds(row)),waivers=waived,
            product=creation_product(row['atlas_id'],token,first_creation=row['recipe_id']not in current['recipes']))
        result=_result(current)
        result['effects']=[dict(type='atlas_cast',skill_id=row['cast_skill_id'],duration_ms=row['cast_time_ms'])]
        result['diagnostics']=[dict(event='atlas_creation_started',atlas_id=row['atlas_id'],token=token,waived_offline=waived)]
        return result
    checked=reconcile(context,current,now);current=checked['progress'];p=current['pending']
    if p is None:return checked
    if p['token']!=token:raise AtlasRuleError('atlas pending token mismatch')
    if now<p['finish_at']:return _result(current,waiting=True)
    row=atlas(p['atlas_id']);current['pending']=None
    current['completed_tokens']=(current['completed_tokens']+[token])[-512:]
    new_recipe=row['recipe_id']not in current['recipes']
    if new_recipe:
        current['recipes'].append(row['recipe_id'])
        current.setdefault('first_created',{})[str(row['recipe_id'])]=now
    product=p['product']
    result=_result(current,[wire.create_result(row['atlas_id'],product['template_id'])])
    result['costs']={'items':deepcopy(row['materials'])}
    result['grants']=[dict(template_id=product['template_id'],amount=product['amount'],bound=row['item_bound'])]
    result['effects']=[dict(type='learn_recipe',recipe_id=row['recipe_id'])]if new_recipe else[]
    result['diagnostics']=[dict(event='atlas_creation_completed',atlas_id=row['atlas_id'],token=token,
        waived_offline=p['waivers'],product=deepcopy(product),
        proficiency_policy='original-m_nExp-to-ManufactureLevel-type1',pending_domains=['original-perfect-quality/RNG-algorithm'])]
    return result

def collection_manifest(atlas_id):
    """Original amounts with explicitly local money/experience domain mapping."""
    row=atlas(atlas_id);raw=row['original'];money_type=int(raw['m_nCollectMoneyType'])
    if money_type!=1:raise AtlasRuleError('atlas collection money type not supported by local policy')
    return dict(policy=COLLECTION_POLICY,source_exp=int(raw.get('m_nCollectExp',0)),
        source_money_type=money_type,source_money=int(raw.get('m_nCollectMoney',0)),
        source_prize=int(raw.get('m_nCollectPrize',0)),source_prize_count=int(raw.get('m_nCollectPrizeNum',0)),
        source_prize_bound=raw.get('m_bCollectPrizeBound')=='TRUE',
        wallet='bound_silver',exp_domain='independent_collection_exp',
        original_server_money_exp_domains_verified=False)

@lru_cache(maxsize=1)
def _collection_book_map():
    """89 exact resource-linked collectible books, validated by original item data.

    Original collectible book records have ext_param_type1/type_param=AtlasID.
    Recipe products without that original extension (e.g. 95% copied books)
    do not become collectible merely because a recipe can produce them.
    """
    source=json.loads(ITEM_SOURCE.read_text(encoding='utf-8'))['items'];result={}
    for row in catalog()['rows'].values():
        for tid in {row['item_id'],*row['extra_item_ids']}:
            original=source.get(str(tid))
            if not original or original['template_id']!=tid or original.get('kind')!='normal' or original.get('ext_param_type')!=1 or original.get('type_param')!=row['atlas_id']:
                raise AtlasRuleError('original collectible book extension changed')
            if tid in result and result[tid]!=row['atlas_id']:raise AtlasRuleError('ambiguous original collectible book')
            result[tid]=row['atlas_id']
    return result

def collection_book_map():return dict(_collection_book_map())

def quote_collection(state,atlas_id,book,now,*,known_templates,bag_slots=32):
    """One actual owned original book, one collection, one atomic reward plan."""
    validate_state(state);_now(now)
    if now==0:raise AtlasRuleError('atlas positive collection timestamp required')
    row=atlas(atlas_id);key=str(atlas_id)
    if key in state['collections']:raise AtlasRuleError('atlas already collected; book not consumed')
    if type(book)is not dict or book.get('container')!=2:raise AtlasRuleError('atlas original bag book required')
    tid=_int(book['template_id'],1);count=_int(book['count'],1,65535)
    if collection_book_map().get(tid)!=atlas_id:raise AtlasRuleError('atlas original collectible book template mismatch')
    from original_bag_layout import total_slots
    _int(book['position'],0,total_slots(bag_slots)-1);_int(book['guid'],1,(1<<64)-1);_int(book['flags'],0,255)
    manifest=collection_manifest(atlas_id)
    prize=manifest['source_prize'];amount=manifest['source_prize_count']
    if tid not in known_templates or prize not in known_templates:raise AtlasRuleError('atlas original book/reward template unknown')
    _int(prize,1);_int(amount,1,65535);_int(manifest['source_money']);_int(manifest['source_exp'])
    proposed=deepcopy(state);proposed['collections'][key]=now
    proposed['collection_records'][key]=manifest
    proposed['collection_exp']+=manifest['source_exp'];validate_state(proposed)
    return dict(progress=proposed,packets=[wire.collected(atlas_id,now)],
        consumes=[dict(container=2,slot=book['position'],template_id=tid,amount=1,
            expected_amount=count,expected_flags=book['flags'],uid=book['guid'])],
        grants=[dict(template_id=prize,amount=amount,flags=int(manifest['source_prize_bound']))],
        wallet_grants={'bound_silver':manifest['source_money']},
        metadata=manifest,policy=COLLECTION_POLICY)

def advance_creation_craft(craft,atlas_id):
    """Pure approved creation progression using actual ManufactureLevel rows."""
    from identity_craft_catalog import catalog as craft_catalog
    from identity_crafting import validate_crafting,book_rows,proficiency_rows
    import identity_craft_protocol as craft_wire
    c=craft_catalog();row=atlas(atlas_id);current=validate_crafting(craft,catalog_data=c)
    skill=current['skills'].get('1');prof=current['proficiency'].get('1')
    if skill is None or skill['level']<row['craft_skill_level']:raise AtlasRuleError('atlas actual creation skill not learned')
    if prof is None or prof['level']<int(row['original']['m_nExpCondition']):raise AtlasRuleError('atlas creation proficiency level')
    result=deepcopy(current);rid=row['recipe_id'];new_recipe=rid not in skill['recipes']
    if c.recipe(rid)['skill_type']!=1:raise AtlasRuleError('atlas original recipe skill mismatch')
    products=c.products(rid)
    if not any(p['template_id']==row['item_id']and p['amount']==1 for p in products):raise AtlasRuleError('atlas original collectible product changed')
    if new_recipe:result['skills']['1']['recipes']=sorted(result['skills']['1']['recipes']+[rid])
    gain=_int(int(row['original']['m_nExp']));level=prof['level'];exp=prof['exp']+gain
    while True:
        threshold=int(c.proficiency(1,level)['iUpgradeExp'])
        if threshold==0:exp=0;break
        if exp<threshold:break
        if(1,level+1)not in c.levels:raise AtlasRuleError('atlas next original proficiency level missing')
        exp-=threshold;level+=1
    result['proficiency']['1']={'level':level,'exp':exp}
    validate_crafting(result,catalog_data=c)
    return dict(progress=result,packets=[craft_wire.skill_book(book_rows(result,catalog_data=c)),
        craft_wire.proficiency(proficiency_rows(result,catalog_data=c))],
        metadata=dict(policy=POLICY,proficiency_gain=gain,requirement_domain='ManufactureLevel-type1-level',
            gain_domain='ManufactureLevel-type1-exp',recipe_id=rid,new_recipe=new_recipe,
            original_server_requirement_domain_verified=False))
