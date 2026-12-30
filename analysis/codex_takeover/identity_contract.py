"""Original arrest resources + explicitly reconstructed solo BATTLE contracts.

Original costs/targets/stations and ordinary one-star rewards are preserved.
This creates a new five-BATTLE chain; it never relabels a generated non-BATTLE
stage. Groups, high-level entry extension and conservative daily quota are local
policy. No client finish packet can authorize progress or a reward.
"""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import hashlib,json,re
from identity_member_benefits import MULTIPLES

PATH=Path(__file__).resolve().parent/'static/identity/contract_catalog.json'
POLICY_ID='offline-original-five-battle-solo-arrest-v1'
TYPES={'AT_LOW':1,'AT_MEDIUM':2,'AT_HIGH':3}

class ContractRuleError(ValueError):pass
def _int(v,name,lo=0,hi=2**63-1):
    if type(v)is not int or not lo<=v<=hi:raise ContractRuleError('invalid_'+name)
    return v
def _id(v,name):
    if type(v)is not str or not 1<=len(v)<=160:raise ContractRuleError('invalid_'+name)
    return v
def _sha(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def _one(rows,reason):
    if len(rows)!=1:raise ContractRuleError(reason)
    return deepcopy(rows[0])
def _canonical(v):
    if v is None or type(v)in(str,int,bool):return
    if isinstance(v,list):
        for x in v:_canonical(x)
        return
    if isinstance(v,dict)and all(type(k)is str for k in v):
        for x in v.values():_canonical(x)
        return
    raise ContractRuleError('noncanonical_contract_json')

class ContractCatalog:
    def __init__(self,data=None):
        self.data=deepcopy(data)if data is not None else json.loads(PATH.read_text('utf8'))
        if self.data.get('schema')!='original-escort-arrest-contract-resources-v1':raise ContractRuleError('contract_catalog_schema')
        self.arrest=self.data['arrest']
    def row(self,table,key,value):return _one([r for r in self.arrest[table]if r.get(key)==str(value)],'missing_or_ambiguous_'+table)
    def config(self,name):return int(self.row('ArrestCfgTable','enArrestCfgType',name)['nCfgParam1'])
    def tier(self,level):
        _int(level,'actor_level',31,200)
        rows=[r for r in self.arrest['ArrestEntryCfgTable']if int(r['nStartLevel'])<=level<=int(r['nEndLevel'])]
        if rows:return _one(rows,'ambiguous_original_arrest_tier')
        # Explicit approved local high-level continuation, original high tier.
        if level>90:return self.row('ArrestEntryCfgTable','enArrestType','AT_HIGH')
        raise ContractRuleError('no_original_arrest_tier')
    def options(self,map_id,level):
        tier=self.tier(level);kind=tier['enArrestType']
        path=_one([r for r in self.arrest['ArrestPlanePathTable']if int(r['nMapId'])==map_id and r['enArrestType']==kind], 'unsupported_original_arrest_map')
        stations=[]
        for i in range(1,6):
            region=int(path['nRegion%d'%i]);rows=[r for r in self.arrest['ArrestPlaneTable']if int(r['nMapId'])==map_id and int(r['nRegionId'])==region]
            if not rows:raise ContractRuleError('missing_original_arrest_station')
            stations.append(dict(index=i,region_id=region,choices=deepcopy(rows)))
        return dict(tier=kind,arrest_type=TYPES[kind],high_level_local_extension=level>90,service_npc_id=int(path['nNPCId']),
            plane_id=int(self.row('ArrestPlaneIDTable','nMapId',map_id)['nPlaneId']),stations=stations,
            enemy_rows=deepcopy([r for r in self.arrest['ArrestEnemyNPCTable']if r['enPlayType']=='APT_BATTLE']))
    def practice(self):return _one([r for r in self.data['practice']if r['enumPlayType']=='RES_PRACTICE_PLAY_TYPE_JINA'],'original_jina_cost_missing')
    def ordinary_reward(self,level):
        r=_one([r for r in self.arrest['ArrestEstimateRewardTable']if int(r['nStar'])==1 and int(r['nStartLevel'])<=level<=int(r['nEndLevel'])], 'original_arrest_reward_missing')
        out=[]
        for i in range(1,7):
            kind=r.get('enRewardType%d'%i)
            if not kind or kind=='REWARD_TYPE_NONE':continue
            if kind!='REWARD_TYPE_ITEM':raise ContractRuleError('unsupported_original_arrest_reward_type')
            out.append(dict(template_id=int(r['nReward%dParam1'%i]),amount=int(r['nReward%dParam2'%i])))
        return dict(row_id=int(r['nId']),items=out)

@lru_cache(maxsize=1)
def catalog():return ContractCatalog()

def validate_arrest(value):
    if not isinstance(value,dict)or set(value)-{'day','daily_used','revision','active','completed'}:raise ContractRuleError('invalid_arrest_state')
    _canonical(value)
    out={k:_int(value.get(k,0),k)for k in('day','daily_used','revision')}
    out['active']=deepcopy(value.get('active',{}));out['completed']=deepcopy(value.get('completed',{}))
    if not isinstance(out['active'],dict)or not isinstance(out['completed'],dict)or len(out['completed'])>4096:raise ContractRuleError('invalid_arrest_history')
    for key,stamp in out['completed'].items():_id(key,'receipt');_int(stamp,'receipt_time')
    if out['active']:
        a=out['active'];_id(a.get('id'),'active_id')
        multiple=a.get('member_multiple',1)
        if type(multiple)is not int or multiple not in MULTIPLES:raise ContractRuleError('invalid_arrest_member_multiple')
        for key in('actor','level','source_map_id','started'):_int(a.get(key),'active_'+key)
        _scene(a.get('scene'))
        if not isinstance(a.get('stages'),list)or len(a['stages'])!=5:raise ContractRuleError('invalid_active_arrest_stages')
        c=catalog();opts=c.options(a['source_map_id'],a['level'])
        if a.get('policy_id')!=POLICY_ID or a.get('arrest_type')!=opts['arrest_type']or a['scene']['map_id']not in(a['source_map_id'],opts['plane_id']):
            raise ContractRuleError('invalid_active_arrest_source')
        allkeys=set()
        for index,stage in enumerate(a['stages'],1):
            if stage.get('index')!=index or stage.get('play_type')!='APT_BATTLE'or stage.get('play_type_id')!=2 or stage.get('event_id')!=17099:
                raise ContractRuleError('invalid_active_battle_stage')
            plane=c.row('ArrestPlaneTable','nId',stage.get('plane_row_id'))
            allowed_planes={int(r['nId'])for r in opts['stations'][index-1]['choices']}
            if int(plane['nId'])not in allowed_planes or any(stage.get(k)!=int(plane[n])for k,n in(('x','nPosX'),('y','nPosY'),('map_region_id','nMapRegionId'),('region_id','nRegionId'))):
                raise ContractRuleError('invalid_active_arrest_station')
            enemy=c.row('ArrestEnemyNPCTable','nId',stage.get('enemy_row_id'))
            allowed=[int(v)for k in('nEnemyBossId','nEnemyId')for v in enemy.get(k,'').split(';')if v]
            if enemy['enPlayType']!='APT_BATTLE'or stage.get('allowed_npc_ids')!=allowed:raise ContractRuleError('invalid_active_battle_enemy_source')
            for target in _targets(stage.get('targets'),allowed,a['actor'],a['id']):
                key=(target['rid'],target['generation'])
                if key in allkeys:raise ContractRuleError('reused_arrest_target_across_stages')
                allkeys.add(key)
    return out

def _scene(scene):
    if not isinstance(scene,dict)or set(scene)!={'map_id','instance_id','generation'}:raise ContractRuleError('invalid_contract_scene')
    return {k:_int(v,'scene_'+k)for k,v in scene.items()}
def _context(c,*,start=False):
    for k in('actor','level','now','day'):_int(c.get(k),k)
    _scene(c.get('scene'))
    if c.get('alive')is not True or c.get('identity_unlocked')is not True:raise ContractRuleError('live_bukuai_identity_required')
    if start and c.get('service_npc_verified')is not True:raise ContractRuleError('original_arrest_service_required')

def _targets(rows,allowed,actor,cid):
    if not isinstance(rows,list)or not 1<=len(rows)<=64:raise ContractRuleError('arrest_wave_needs_real_targets')
    out=[];keys=set()
    for row in rows:
        if row.get('npc_id')not in allowed or row.get('resource_verified')is not True:raise ContractRuleError('not_verified_original_battle_target')
        if row.get('owner')!=actor or row.get('contract_id')!=cid:raise ContractRuleError('foreign_arrest_target')
        _id(row.get('spawn_token'),'spawn_token');_int(row.get('rid'),'target_rid',1);_int(row.get('generation'),'target_generation')
        if not re.fullmatch('[0-9a-f]{64}',str(row.get('resource_sha256',''))):raise ContractRuleError('missing_target_resource_source')
        key=(row['rid'],row['generation'])
        if key in keys:raise ContractRuleError('duplicate_arrest_target')
        keys.add(key)
        out.append({k:deepcopy(row[k])for k in('rid','generation','spawn_token','npc_id','owner','contract_id','resource_verified','resource_sha256')})
    return out

def quote_arrest_start(state,command,context,*,contract_id,selection,build_scene,catalog_data=None):
    """Freeze5 original BATTLE stations and trusted verified scene targets.

    selection is server-owned5 rows {plane_row_id,enemy_row_id}. build_scene is
    a trusted scene planner (no persistent writes): receives a frozen blueprint,
    returns verified/source_id/scene/stages with navigation_verified and targets.
    A target contains RID,generation,spawn_token,NPCID,owner,contract_id and an
    original verified resourceSHA. No invented HP, party or defeat scaling.
    Caller atomically debits quote costs, commits state and spawns this plan.
    """
    c=catalog_data or catalog();_context(context,start=True);before=validate_arrest(state);after=deepcopy(before)
    if before['active']:raise ContractRuleError('arrest_already_active')
    _id(contract_id,'contract_id')
    if contract_id in before['completed']:raise ContractRuleError('arrest_contract_replayed')
    if context['day']<before['day']:raise ContractRuleError('arrest_clock_reversed')
    if context['day']!=before['day']:after.update(day=context['day'],daily_used=0)
    quota=min(c.config('ACT_ACTOR_DAILY_ARREST_TIMES')//5,c.config('ACT_ACTOR_DAILY_ESTIMATE_TIMES'))
    if after['daily_used']>=quota:raise ContractRuleError('local_arrest_daily_chain_limit')
    options=c.options(context['scene']['map_id'],context['level'])
    if context.get('service_npc_id')!=options['service_npc_id']:raise ContractRuleError('wrong_original_arrest_service')
    if command.get('arrest_type')!=options['arrest_type']:raise ContractRuleError('arrest_tier_mismatch')
    multiple=command.get('multiplier')
    if type(multiple)is not int or multiple not in MULTIPLES or multiple!=context.get('member_multiple',1):raise ContractRuleError('unverified_arrest_member_multiplier')
    practice=c.practice();cost=int(practice['nHuoliCost'])*multiple
    if _int(context.get('vitality_current'),'vitality')<cost:raise ContractRuleError('insufficient_vitality')
    entry=c.tier(context['level'])
    if entry.get('nNeedItemId')or entry.get('nNeedItemCount'):raise ContractRuleError('unresolved_original_arrest_entry_items')
    battle=c.row('ArrestPlayTable','enPlayType','APT_BATTLE')
    if int(battle['nNo_Index'])!=-1 or int(battle['nMax_time'])<5:raise ContractRuleError('original_five_battle_not_allowed')
    if not isinstance(selection,list)or len(selection)!=5:raise ContractRuleError('five_server_selected_stations_required')
    stages=[]
    for slot,chosen in zip(options['stations'],selection):
        plane=_one([r for r in slot['choices']if int(r['nId'])==chosen.get('plane_row_id')],'wrong_original_arrest_station')
        enemy=_one([r for r in options['enemy_rows']if int(r['nId'])==chosen.get('enemy_row_id')],'not_original_battle_enemy_row')
        allowed=[]
        for k in('nEnemyBossId','nEnemyId'):allowed.extend(int(v)for v in enemy.get(k,'').split(';')if v)
        if not allowed:raise ContractRuleError('empty_original_arrest_enemy_row')
        stages.append(dict(index=slot['index'],plane_row_id=int(plane['nId']),region_id=slot['region_id'],
            map_region_id=int(plane['nMapRegionId']),x=int(plane['nPosX']),y=int(plane['nPosY']),
            play_type='APT_BATTLE',play_type_id=2,event_id=int(battle['nEvent_id']),enemy_row_id=int(enemy['nId']),allowed_npc_ids=allowed))
    blueprint=dict(id=contract_id,actor=context['actor'],level=context['level'],source_map_id=context['scene']['map_id'],
        original_plane_id=options['plane_id'],arrest_type=options['arrest_type'],started=context['now'],stages=stages,
        policy_id=POLICY_ID,high_level_local_extension=options['high_level_local_extension'],member_multiple=multiple)
    world=build_scene(deepcopy(blueprint),deepcopy(context))
    if not isinstance(world,dict)or world.get('verified')is not True or not world.get('source_id'):
        raise ContractRuleError('arrest_scene_plan_not_verified')
    scene=_scene(world.get('scene'))
    if scene['map_id']not in(blueprint['source_map_id'],options['plane_id']):raise ContractRuleError('wrong_arrest_scene_map')
    world_stages=world.get('stages')
    if not isinstance(world_stages,list)or len(world_stages)!=5:raise ContractRuleError('missing_verified_arrest_stages')
    allkeys=set()
    for stage,resolved in zip(stages,world_stages):
        if resolved.get('index')!=stage['index']or resolved.get('plane_row_id')!=stage['plane_row_id']or resolved.get('play_type')!='APT_BATTLE':
            raise ContractRuleError('arrest_stage_source_mismatch')
        if resolved.get('navigation_verified')is not True:raise ContractRuleError('arrest_original_position_not_navigable')
        targets=_targets(resolved.get('targets'),stage['allowed_npc_ids'],context['actor'],contract_id)
        for target in targets:
            key=(target['rid'],target['generation'])
            if key in allkeys:raise ContractRuleError('reused_arrest_target_across_stages')
            allkeys.add(key)
        stage['targets']=targets
    blueprint['scene']=scene;blueprint['scene_source_id']=str(world['source_id'])
    after['active']=blueprint;after['daily_used']+=1;after['revision']+=1
    _canonical(after)
    return dict(kind='arrest_start',policy_id=POLICY_ID,committable=True,state_before=before,state_after=after,
        state_sha256=_sha(before),start_scene=context['scene'],actor=context['actor'],level=context['level'],day=context['day'],
        vitality_cost=cost,practice_gain=0,consumes=[],grants=[],money_grants=[],scene_plan=world,
        local_daily_chains=quota,notes=['Solo new five-BATTLE contract; no non-BATTLE stage conversion.',
        'Above90 continues originalAT_HIGH as explicit local policy.','Daily4 is a conservative local chain quota, not a claim about native25-unit accounting.'])

def quote_arrest_finish(state,context,*,verify_progress,catalog_data=None):
    """Only trusted world deaths for the frozen exact5-stage generation can pay."""
    c=catalog_data or catalog();_context(context);before=validate_arrest(state);a=before['active']
    if not a:raise ContractRuleError('no_active_arrest')
    if context['actor']!=a['actor']or context['scene']!=a['scene']:raise ContractRuleError('arrest_scene_or_owner_changed')
    p=verify_progress(deepcopy(a),deepcopy(context))
    if not isinstance(p,dict)or p.get('verified')is not True or p.get('contract_id')!=a['id']or p.get('actor')!=a['actor']or p.get('scene')!=a['scene']:
        raise ContractRuleError('arrest_world_progress_not_verified')
    rows=p.get('stages')
    if not isinstance(rows,list)or len(rows)!=5:raise ContractRuleError('arrest_requires_all_five_stages')
    last=a['started'];death_receipts=set()
    for stage,got in zip(a['stages'],rows):
        local_arrival=(got.get('arrival_policy')=='offline-original-station-enter-distance-v1'
            and got.get('station_row_id')==stage['plane_row_id']
            and got.get('arrival_radius')==c.config('ACT_PLANE_ENTER_DISTANCE')
            and got.get('server_position_verified')is True)
        if got.get('index')!=stage['index']or got.get('play_type')!='APT_BATTLE' or not(got.get('inside_original_region_verified')is True or local_arrival):
            raise ContractRuleError('arrest_original_stage_not_completed')
        entered=_int(got.get('entered_at'),'stage_entered');ended=_int(got.get('completed_at'),'stage_completed')
        if not last<=entered<=ended<=context['now']:raise ContractRuleError('arrest_stage_order_invalid')
        last=ended
        targets=got.get('targets')
        if not isinstance(targets,list)or len(targets)!=len(stage['targets']):raise ContractRuleError('arrest_targets_incomplete')
        expected={(t['rid'],t['generation'],t['spawn_token'],t['npc_id'])for t in stage['targets']};seen=set()
        for target in targets:
            key=tuple(target.get(k)for k in('rid','generation','spawn_token','npc_id'))
            receipt=_id(target.get('death_receipt'),'death_receipt')
            if key not in expected or key in seen or target.get('dead')is not True or receipt in death_receipts:
                raise ContractRuleError('arrest_death_generation_not_verified')
            seen.add(key);death_receipts.add(receipt)
    reward=c.ordinary_reward(a['level']);multiple=a.get('member_multiple',1);after=deepcopy(before)
    after['active']={};after['completed'][a['id']]=context['now'];after['revision']+=1
    # Binding is not specified by the original estimate table. Parent item
    # grant builder must preserve its original binding rule; do not invent one.
    return dict(kind='arrest_finish',policy_id=POLICY_ID,committable=True,state_before=before,state_after=after,
        state_sha256=_sha(before),actor=a['actor'],scene=a['scene'],contract_id=a['id'],progress_sha256=_sha(p),
        vitality_cost=0,practice_gain=int(c.practice()['nPracticeInc'])*multiple,consumes=[],grants=[dict(row,amount=row['amount']*multiple)for row in reward['items']],money_grants=[],member_multiple=multiple,
        reward_source_row=reward['row_id'],identity_exp=None,notes=['Only original one-star ordinary rewards; no leader/perfect/drop extras.'])

def apply_quote(state,quote,context,*,verify_progress=None):
    """Pure CAS. Parent atomically checks world/bag/vitality and saves together."""
    _context(context);before=validate_arrest(state)
    if quote.get('policy_id')!=POLICY_ID or quote.get('committable')is not True or _sha(before)!=quote.get('state_sha256'):
        raise ContractRuleError('stale_or_unresolved_arrest_quote')
    if context['actor']!=quote['actor']:raise ContractRuleError('arrest_owner_changed')
    if quote['kind']=='arrest_start':
        if context['scene']!=quote['start_scene']or context['level']!=quote['level']or context['day']!=quote['day']:
            raise ContractRuleError('arrest_start_context_changed')
        if context.get('service_npc_verified')is not True or context.get('vitality_current',-1)<quote['vitality_cost']:
            raise ContractRuleError('arrest_start_resource_changed')
    elif quote['kind']=='arrest_finish':
        if verify_progress is None:raise ContractRuleError('arrest_finish_requires_current_world_proof')
        fresh=quote_arrest_finish(before,context,verify_progress=verify_progress)
        if fresh['progress_sha256']!=quote['progress_sha256']:raise ContractRuleError('arrest_progress_changed')
    else:raise ContractRuleError('unknown_arrest_quote')
    return validate_arrest(quote['state_after'])
