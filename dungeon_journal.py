"""Versioned offline dungeon records and atomic, durable pending rewards.

Stored inside the existing role purchase journal's travel object. No separate
writer/database: kills and chosen loot commit together; delivery removes the
pending row in the same commit that adds bag items. A full bag retains loot.
"""
import copy,hashlib,re,time
from collections import Counter
from native_purchase_store import Offer,PurchaseError

POLICY='offline-dungeon-combat-v1'
def empty():return dict(version=1,records={},runs={},pending={},delivered=[])
def _int(v,lo=0,hi=2**31-1):
    if type(v) is not int or not lo<=v<=hi:raise ValueError('Invalid dungeon journal integer')
def _id(s):
    if type(s) is not str or not re.fullmatch(r'[1-9][0-9]{0,19}',s):raise ValueError('Invalid dungeon journal ID')
def validate(d):
    if type(d) is not dict or set(d)-{'heart_sword'}!={'version','records','runs','pending','delivered'} or d['version']!=1:raise ValueError('Invalid dungeon journal schema')
    for name,cap in [('records',128),('runs',256),('pending',512)]:
        if type(d[name]) is not dict or len(d[name])>cap:raise ValueError('Dungeon journal capacity')
    if 'heart_sword' in d:
        from heart_sword_content import panel
        valid={f'{mode}:{floor}' for mode,levels in panel()[0].items() for floor in levels}
        if type(d['heart_sword'])is not dict or not d['heart_sword'].keys()<=valid:raise ValueError('Invalid heart sword level record')
        for stage in d['heart_sword'].values():_int(stage,1,3)
    for key,row in d['records'].items():
        _id(key)
        if type(row) is not dict or set(row)!={'clears','kills','last_clear'}:raise ValueError('Invalid dungeon record')
        _int(row['clears']);_int(row['last_clear'],0,2**63-1)
        if type(row['kills']) is not dict or len(row['kills'])>32:raise ValueError('Invalid dungeon kills')
        for npc,n in row['kills'].items():_id(npc);_int(n)
    for key,row in d['runs'].items():
        _id(key)
        if type(row) is not dict or set(row)!={'map_id','dead','complete','created'}:raise ValueError('Invalid dungeon run')
        _int(row['map_id'],1);_int(row['created'],0,2**63-1)
        if type(row['complete']) is not bool or type(row['dead']) is not list or len(row['dead'])>32 or len(set(row['dead']))!=len(row['dead']):raise ValueError('Invalid run deaths')
        for npc in row['dead']:_int(npc,1)
    for key,row in d['pending'].items():
        if not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('Invalid pending loot identity')
        if type(row) is not dict or set(row)!={'map_id','boss_id','items','created'}:raise ValueError('Invalid pending loot')
        _int(row['map_id'],1);_int(row['boss_id'],1);_int(row['created'],0,2**63-1)
        if type(row['items']) is not list or not 0<=len(row['items'])<=64:raise ValueError('Invalid dungeon loot lines')
        for item in row['items']:
            if type(item) is not dict or set(item)!={'template','count','bound'} or type(item['bound']) is not bool:raise ValueError('Invalid dungeon loot item')
            _int(item['template'],1,2**32-1);_int(item['count'],1,65535)
    if type(d['delivered']) is not list or len(d['delivered'])>512 or len(set(d['delivered']))!=len(d['delivered']) or any(type(k) is not str or not re.fullmatch('[0-9a-f]{64}',k) for k in d['delivered']):raise ValueError('Invalid claimed dungeon loot')

def journal(state):return state.travel.setdefault('dungeons',empty())


def clear_counts(travel):
    counts = Counter()
    saved = travel.get('dungeons')
    if saved:
        from native_all_instance_events import bindings
        events = bindings()
        for map_id, row in saved['records'].items():
            event = events.get(int(map_id))
            if event is not None and row['clears']:
                counts[event] += row['clears']
    return counts


def reward_key(identity):
    if type(identity) is not str or not identity:raise ValueError('Invalid dungeon reward identity')
    return hashlib.sha256(f'{POLICY}:{identity}'.encode()).hexdigest()

def enqueue(state,identity,map_id,boss_id,items,*,now=None):
    """Durably queue an already chosen reward in the caller's proposed state."""
    key=reward_key(identity);d=journal(state)
    if key in d['delivered'] or key in d['pending']:return key,False
    when=int(time.time() if now is None else now)
    d['pending'][key]=dict(map_id=map_id,boss_id=boss_id,items=copy.deepcopy(items),created=when)
    validate(d)
    return key,True

def death(state,instance_id,map_id,boss_id,items,*,boss_template_id=None,final=False,started_at=None,
          tongxin_distance=None,friend_in_team=False,now=None):
    """Mutate only a proposed journal. Caller commits alongside its HP/dead CAS."""
    # 演武共用职业伤害结算，傀儡死亡不计入话本战绩和掉落。
    if map_id==11610:return False
    d=journal(state);when=int(time.time() if now is None else now)
    run=d['runs'].setdefault(str(instance_id),dict(map_id=map_id,dead=[],complete=False,created=when))
    if run['map_id']!=map_id:raise ValueError('Dungeon run identity mismatch')
    if boss_id in run['dead']:return False
    run['dead'].append(boss_id)
    ctx=state.travel.get('instance')
    if ctx and ctx['id']==instance_id and 'tower' in ctx.get('heart_sword',{}):
        mode,floor=ctx['heart_sword']['tower'];key=f'{mode}:{floor}'
        progress=d.setdefault('heart_sword',{})
        progress[key]=max(progress.get(key,0),boss_id)
    record=d['records'].setdefault(str(map_id),dict(clears=0,kills={},last_clear=0))
    record['kills'][str(boss_id)]=record['kills'].get(str(boss_id),0)+1
    if final and not run['complete']:
        if map_id==10127 and record['clears']:
            from native_instances import entry_key
            if entry_key(500509,record['last_clear'])==entry_key(500509,when):
                items=[]
        run['complete']=True;record['clears']+=1;record['last_clear']=when
        from native_all_instance_events import bindings
        event = bindings().get(map_id)
        if event is not None:
            from achievement_events import (record as achievement_event, record_tongxin_event,
                                            record_friend_team_event)
            achievement_event(state,9,(event,))
            record_tongxin_event(state,9,(event,),tongxin_distance)
            record_friend_team_event(state,9,(event,),friend_in_team)
        from native_instance_events import SUPPORTED as timed_maps, logic_id as timed_event_id
        if map_id in timed_maps:
            if started_at is None:
                raise ValueError('Timed dungeon completion missing start time')
            from achievement_events import record_best_event_time
            elapsed_seconds = when - started_at
            # 创建与击杀按整秒采样，同秒通关按最短的 1 秒记录。
            record_best_event_time(state, timed_event_id(map_id), 1 if elapsed_seconds == 0 else elapsed_seconds)
    from native_all_dungeon_content import playable_maps,content
    if map_id in playable_maps():
        if boss_template_id is None:
            boss = next((row for row in content(map_id)['bosses']
                         if boss_id in (row['boss_id'],row['template_id'])),None)
            if boss is not None:
                boss_template_id = boss['template_id']
        if boss_template_id is not None:
            from achievement_events import record as achievement_event
            achievement_event(state,25,(boss_template_id,))
            achievement_event(state,87,(boss_template_id,))
    key=hashlib.sha256(f'{POLICY}:{instance_id}:{boss_id}'.encode()).hexdigest()
    if key not in d['delivered'] and key not in d['pending']:
        d['pending'][key]=dict(map_id=map_id,boss_id=boss_id,items=copy.deepcopy(items),created=when)
    # Old runs are unreachable after normal disconnect return; pending loot has
    # its own independent identity and is never discarded by this bounded log.
    while len(d['runs'])>256:del d['runs'][next(iter(d['runs']))]
    validate(d);return True

def claim(store,*,limit=8,only=None):
    """Deliver chosen loot once. Capacity failures leave the exact roll queued."""
    if not store.state.travel.get('dungeons'):return []
    claimed=[];batch=store.state
    keys=list(store.state.travel['dungeons']['pending']) if only is None else ([only] if only in store.state.travel['dungeons']['pending'] else [])
    for key in keys[:limit]:
        proposed=copy.deepcopy(batch);d=journal(proposed);row=d['pending'][key]
        try:
            for index,item in enumerate(row['items']):
                offer=Offer(f'dungeon.{row["map_id"]}.{row["boss_id"]}.{index}',item['template'],item['count'],'points',0,int(item['bound']))
                store._offer(offer);store._deliver(proposed,offer,1)
        except PurchaseError:continue
        del d['pending'][key];d['delivered'].append(key)
        if len(d['delivered'])>512:
            contexts=[proposed.travel.get('instance')]
            pending=proposed.travel['pending']
            if pending is not None:contexts.append(pending.get('previous_instance'))
            # 当前或切图回滚后仍可领取的实例不能丢失投递凭证。
            retained={reward_key(f'yulingong:{context["id"]}:{context["yulingong"]["node_id"]}')
                      for context in contexts if context and 'yulingong' in context}
            oldest=next(item for item in d['delivered'] if item not in retained)
            d['delivered'].remove(oldest)
        batch=proposed;claimed.append(copy.deepcopy(row))
    if claimed:store._commit(batch)
    return claimed
