"""Modern4807 solo digging: original costs/weighted branches, explicit local gaps.

No old map-point prerequisite is imposed on this modern bag-slot/count entry.
The next shovel's two tickets are durably frozen before fees/outcomes; count,
flow, failed delivery, or fee retries cannot reroll an unconsumed ticket.
NPC branches create real owned enemies, never immediate replacement items.
"""
import copy,hashlib,json,math,os,struct,time,uuid
from functools import lru_cache
from pathlib import Path
import identity_treasure as rules
import identity_treasure_protocol as wire
import identity_treasure_rewards as rewards
import identity_treasure_npcs as npc_resources
import identity_practice as practice
import identity_member_benefits as member_benefits
from identity_treasure_catalog import catalog
from native_identity_contracts import Contracts
from native_purchase_store import PurchaseError
from cultivation_state import validate_json
from vitality_state import advance
from npc_protocol import build_npc_leave
from skill_protocol import build_cast_visual_probe,decode_cast_request,response as skill_response
from world_mob_combat import request_target,WorldCombatRejected
from static.world_mobs.world_mob_packets import accepted_identity
from skill_support import build_cast_failure

POLICY='offline-modern-shovel-original-weights-local-base-rank-v1'
TICKET_DOMAIN=100_000_000 # Both original total domains100M/500 divide this.
_ZHENPIN_SHOVEL_TID=2100125
_DIG_SKILL_BY_SHOVEL={2100123:900403,2100125:900410}
_DIG_ANIM_MS=2500


def _build_dig_cast_open(skill_id,actor_id,flow,duration_ms=_DIG_ANIM_MS):
    """0x15f CHANT (0x0003) + event2(duration_ms) for 900403/900410 (usage=2, TieQiao shovel)."""
    ev2=struct.pack('>Bi',2,int(duration_ms))
    body=struct.pack('>IQQBHHB',int(skill_id),int(actor_id),0,0,int(flow)&0xFFFF,0x0003,1)+ev2+struct.pack('>II',0,0)
    return skill_response(0x15f,body)
# 2026-12-28 珍品洛阳铲(2100125) 珍品宝箱产物：
# 固定：500金×7 格（共3500金） + 镇派·衍心卷残页(151203)×10 一组×15 格（共150个）
# 随机：其余 8 种绑定珍品道具按概率出 1~3 格
_ZHENPIN_SILVER_SLOT_AMOUNT=5_000_000  # 500金（10000文=1金）
_ZHENPIN_SILVER_SLOTS=7
_ZHENPIN_ZHENPAI_TID=151203
_ZHENPIN_ZHENPAI_NAME='镇派·衍心卷残页'
_ZHENPIN_ZHENPAI_STACK=10
_ZHENPIN_ZHENPAI_SLOTS=15
_ZHENPIN_BONUS_POOL=(
    (180932,'陨焰之石',1,1,30),
    (581001,'夜耀之晶',1,1,60),
    (180909,'陨焰之石碎片',1,2,120),
    (180908,'冶玲珑·焰',1,2,140),
    (151103,'绝品·衍心卷残页',2,4,160),
    (151303,'研习·彻',2,4,160),
    (151302,'研习·明',3,6,160),
    (151301,'研习·观',5,10,170),
)
_ZHENPIN_POOL_TOTAL=sum(r[4] for r in _ZHENPIN_BONUS_POOL)


def _pick_zhenpin_item(roll,qty_seed):
    acc=0
    for tid,name,lo,hi,w in _ZHENPIN_BONUS_POOL:
        acc+=w
        if roll<acc:
            amt=lo+(qty_seed%(hi-lo+1))
            return tid,name,amt
    tid,name,lo,hi,_=_ZHENPIN_BONUS_POOL[-1]
    return tid,name,lo


def _zhenpin_chest_outcome(unit_id,ordinal,ticket,row):
    mt=int(ticket['main_ticket']);mat=int(ticket['material_ticket'])
    slots=[]
    # 1. 500金 × 7 格（item_type=3, item_id=0=银两）
    for _ in range(_ZHENPIN_SILVER_SLOTS):
        slots.append(dict(item_type=3,template_id=0,amount=_ZHENPIN_SILVER_SLOT_AMOUNT,flags=0,name='银两'))
    # 2. 镇派·衍心卷残页×10 一组 × 15 格（item_type=1, flags=1）
    for _ in range(_ZHENPIN_ZHENPAI_SLOTS):
        slots.append(dict(item_type=1,template_id=_ZHENPIN_ZHENPAI_TID,amount=_ZHENPIN_ZHENPAI_STACK,flags=1,name=_ZHENPIN_ZHENPAI_NAME))
    # 3. 其余 8 种道具随机 1~3 格
    bonus_count=1
    if (mt//13)%10<6:
        bonus_count+=1
    if (mt//97)%4==0:
        bonus_count+=1
    bonus_summary=[]
    for b in range(bonus_count):
        roll=((mt//(1 if b==0 else (1000 if b==1 else 100000)))+mat*37+b*251)%_ZHENPIN_POOL_TOTAL
        qty_seed=(mt//(7+b*11))+mat+b
        tid,name,amt=_pick_zhenpin_item(roll,qty_seed)
        slots.append(dict(item_type=1,template_id=tid,amount=amt,flags=1,name=name))
        bonus_summary.append(f'{name}×{amt}')
    total_silver=_ZHENPIN_SILVER_SLOT_AMOUNT*_ZHENPIN_SILVER_SLOTS
    summary=[f'银两 {total_silver//10000}金',f'{_ZHENPIN_ZHENPAI_NAME}×{_ZHENPIN_ZHENPAI_STACK*_ZHENPIN_ZHENPAI_SLOTS}',*bonus_summary]
    out=dict(ordinal=ordinal,unit_id=unit_id,main_ticket=mt,material_ticket=mat,
        original_reward_row=int(row['iUniqueId']),
        selected_branch=dict(type='TREASURE_REWARD_TYPE_ZHENPIN_CHEST',id=_ZHENPIN_SHOVEL_TID,weight=_ZHENPIN_POOL_TOTAL),
        kind='zhenpin-chest',silver_gain=total_silver,items=summary)
    return out,dict(slots=slots)

@lru_cache(maxsize=1)
def _source_epoch():
    """Bind loaded resource caches to their actual immutable file epoch.

    A source change requires a reviewed reload, not silently mixing new files
    and an old cached table in an already queued paid operation.
    """
    from identity_contract_npcs import templates
    from identity_treasure_catalog import PATH
    root=Path(__file__).resolve().parent/'static/identity';t=templates();npc=npc_resources.resources()
    files=[PATH,rewards.PATH,root/'treasure_npc_original.json',root/'activity_resources_20261101_080013.json',
        t.path,t.path.parent/t.data['source']['file']]
    if json.loads(PATH.read_bytes())!=catalog().data or json.loads(rewards.PATH.read_bytes())!=rewards.policy() or json.loads(t.path.read_bytes())!=t.data:
        raise ValueError('loaded treasure resource cache differs from source files')
    expected={root/'treasure_npc_original.json':next(iter(npc.values()))['original_catalog_sha256'],
        root/'activity_resources_20261101_080013.json':next(iter(npc.values()))['capture_sha256'],
        t.path.parent/t.data['source']['file']:t.data['source']['sha256']}
    extra=npc_resources.source_files()
    files.extend(p for p in extra if p not in files);expected.update(extra)
    out={}
    for p in files:
        sha=hashlib.sha256(p.read_bytes()).hexdigest()
        if p in expected and expected[p]!=sha:raise ValueError('loaded treasure NPC source epoch changed')
        stat=p.stat();out[p]=dict(sha256=sha,stat=(stat.st_size,stat.st_mtime_ns))
    return out

def initial_state():return dict(version=1,day=0,daily_count=0,cursor=0,tickets={},active={},completed={})

def validate_state(value):
    validate_json(value)
    if type(value)is not dict or set(value)!=set(initial_state())or value['version']!=1:raise ValueError('modern treasure state schema')
    for k in('day','daily_count','cursor'):
        if type(value[k])is not int or value[k]<0:raise ValueError('modern treasure nonnegative progress')
    if value['daily_count']>20 or len(value['tickets'])>20 or len(value['completed'])>64:raise ValueError('modern treasure progress bound')
    for key,row in value['tickets'].items():
        if not key.isdecimal()or int(key)<value['cursor']or set(row)!={'main_ticket','material_ticket'}:raise ValueError('modern treasure ticket ordinal')
        if type(row['main_ticket'])is not int or not 0<=row['main_ticket']<TICKET_DOMAIN or type(row['material_ticket'])is not int or not 0<=row['material_ticket']<3:
            raise ValueError('modern treasure frozen ticket bounds')
    if value['active']:
        a=value['active']
        if(a.get('policy')!=POLICY or type(a.get('scene'))is not str or type(a.get('owner'))is not int
            or ((a['owner']>>48)&15)!=1 or not 1<=len(a.get('targets',[]))<=20):raise ValueError('modern treasure owned encounter')
        targets={str(r['rid']):r for r in a['targets']}
        if len(targets)!=len(a['targets'])or set(a['deaths'])-targets.keys()or set(a['pools'])!=targets.keys():raise ValueError('modern treasure target set')
        for rid,p in a['pools'].items():
            if p['generation']!=targets[rid]['generation']:raise ValueError('modern treasure target generation')
            for k in('hp','dingli'):
                pair=p[k]
                if type(pair)is not list or len(pair)!=2 or any(type(n)is not int for n in pair)or not 0<=pair[0]<=pair[1]<2**31:
                    raise ValueError('modern treasure target pools')
        if len(a['receipts'])>512 or len(set(a['receipts']))!=len(a['receipts']):raise ValueError('modern treasure cast receipts')
    return copy.deepcopy(value)

class Treasure:
    def __init__(self,host,*,terrain=None,monotonic=time.monotonic):
        self.h=host;self.c=host.c;self.mono=monotonic
        self.terrain=terrain or getattr(getattr(self.c,'world_mobs',None),'terrain',None)
        self.combat=Contracts.create_encounter_runtime(self);self.pending=None;self.session=uuid.uuid4().hex;self.cast_requests={}
        self._dig_visual=None;self._dig_flow=0
        from native_zhenpin_chests import ZhenpinGroundChests
        self.chests=ZhenpinGroundChests(self)
        self._sources=copy.deepcopy(_source_epoch());self._source_stats={p:v['stat']for p,v in self._sources.items()}
        self.resource_epoch=hashlib.sha256(json.dumps({p.name:v['sha256']for p,v in self._sources.items()},sort_keys=True).encode()).hexdigest()
    @property
    def state(self):return validate_state(self.h.state['activities'].get('treasure')or initial_state())
    def _identity(self,state):
        validate_state(state);out=copy.deepcopy(self.h.state);out['activities']['treasure']=copy.deepcopy(state);return out
    def _save(self,state):
        proposed=copy.deepcopy(self.h.mall.store.state);proposed.identity=self._identity(state)
        self.h.mall.store._commit(proposed);self.h.mall._restore()
    def _public(self):
        self.h._ready()
        if self.c.instance_id or self.h.mall.store.state.travel.get('instance'):raise ValueError('modern treasure public loaded map required')
        if not self.terrain:raise ValueError('modern treasure actual scene sampler unavailable')
        sample=self.terrain.player_sample(self.c.npcs.scene,self.h.mall.actor,self.c.travel.location['map_id'])
        if sample is None:raise ValueError('modern treasure actual actor position required')
        return sample
    def _check_sources(self):
        for p,source in self._sources.items():
            try:
                stat=p.stat();current=(stat.st_size,stat.st_mtime_ns)
                if current!=self._source_stats[p]:
                    if hashlib.sha256(p.read_bytes()).hexdigest()!=source['sha256']:raise ValueError('treasure resource source changed; reviewed reload required')
                    self._source_stats[p]=current
            except OSError:raise ValueError('treasure resource source unavailable')from None
    def _context(self):
        self._check_sources()
        sample=self._public();now=int(self.h.clock());level=self.h.role['level'];mid=self.c.travel.location['map_id']
        if not any(r['identity_id']==9 and r['identity_state']==2 for r in self.h.state['core']['identities']):raise ValueError('selected 游侠 identity required')
        # Explicit approved modern compatibility: original BASE row1. Higher
        # skill-level relationships are not recovered or auto-unlocked.
        row=catalog().reward(mid,level,1,team_count=1)
        if int(row['iRewardYuanqi'])!=0:raise ValueError('original nonzero treasure yuanqi reward unresolved')
        return dict(actor=self.h.mall.actor,map_id=mid,scene=self.c.npcs.scene,layer=sample['position'][3],
            position=list(sample['physical_position']),now=now,day=(now+28800)//86400,actor_level=level,skill_level=1,
            row=row,resource_epoch=self.resource_epoch,local_reward_rank_policy='selected-youxia-original-base-rank1-modern-compatibility')
    def _inventory(self):
        return [dict(r,count=r['amount'])for r in self.h._inventory()]
    def _cost(self,command,context):
        self.c.membership.multiple(member_benefits.TREASURE,command['count'])
        inventory=self._inventory()
        cost=rules.quote_cost(command,inventory,vitality_current=advance(self.h.state['vitality'],context['now'],self.h.schedule)['current'])
        by_slot={(r['container'],r['slot']):r for r in inventory}
        for row in cost['consumes']:row['expected_flags']=by_slot[(row['container'],row['slot'])]['flags']
        tid=cost['consumes'][0]['template_id']
        tool=catalog().data['tools'].get(str(tid))
        if tool is None and tid==2100125 and os.environ.get('TD_FAST_MOVEMENT')=='1':
            tool={'level_min':1}
        if tool is None or context['actor_level']<tool['level_min']:raise ValueError('original shovel level requirement')
        return cost
    def _guard(self):
        if self.state['active']:raise ValueError('finish or cancel owned treasure enemies first')
        contracts=self.h.state['activities'].get('contracts',{})
        if(getattr(getattr(self.h,'contracts',None),'pending',None)or contracts.get('arrest',{}).get('active')or contracts.get('escort',{}).get('active')):
            raise ValueError('another owned contract or navigation is active')
    def _freeze(self,count,context):
        s=self.state
        if context['day']<s['day']:raise ValueError('modern treasure clock reversed')
        used=s['daily_count']if context['day']==s['day']else 0
        if used+count>int(catalog().config['iNormalDailyCount']):raise ValueError('original daily twenty shovels limit')
        changed=False
        for i in range(s['cursor'],s['cursor']+count):
            if str(i)not in s['tickets']:
                s['tickets'][str(i)]=dict(main_ticket=self.h.rng.randrange(TICKET_DOMAIN),material_ticket=self.h.rng.randrange(3));changed=True
        # Persist BEFORE fee/delivery/NPC resolution. Future count or flow uses
        # the same next shovel ordinals until a FULL atomic batch consumes them.
        if changed:self._save(s)
        return self.state
    def _outcomes(self,state,command,context,*,shovel_tid=None):
        results=[];grants=[];encounters=[];row=context['row'];branches=catalog().branches(row)
        if os.environ.get('TD_FAST_MOVEMENT')=='1' and shovel_tid==_ZHENPIN_SHOVEL_TID:
            chest_loot=[]
            for ordinal in range(state['cursor'],state['cursor']+command['count']):
                ticket=state['tickets'][str(ordinal)];unit_id=f"{context['actor']}:{ordinal}"
                out,loot_row=_zhenpin_chest_outcome(unit_id,ordinal,ticket,row)
                results.append(out);chest_loot.append(loot_row)
            return dict(outcomes=results,grants=[],encounters=[],original_branches=branches,
                chest_loot=chest_loot,
                original_row_sha256=hashlib.sha256(json.dumps(row,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
        if TICKET_DOMAIN%sum(r['weight']for r in branches):raise ValueError('original weight domain not covered by frozen ticket')
        for ordinal in range(state['cursor'],state['cursor']+command['count']):
            ticket=state['tickets'][str(ordinal)];branch=catalog().select_branch(row,ticket['main_ticket']);unit_id=f"{context['actor']}:{ordinal}"
            out=dict(ordinal=ordinal,unit_id=unit_id,main_ticket=ticket['main_ticket'],material_ticket=ticket['material_ticket'],
                original_reward_row=int(row['iUniqueId']),selected_branch=branch)
            if branch['type']=='TREASURE_REWARD_TYPE_DROP':
                frozen=rewards.freeze_material_ticket(unit_id,ticket['material_ticket'])
                resolved=rewards.resolve_missing_drop(branch,frozen=frozen,point_id=unit_id)
                if resolved is None:raise ValueError('selected original treasure DROP not restored or approved')
                grants.extend({k:g[k]for k in('template_id','amount','flags')}for g in resolved['grants'])
                out.update(kind='local-material',original_drop_restored=False,policy_id=resolved['source_id'])
            elif branch['type']=='TREASURE_REWARD_TYPE_NPC':
                d=npc_resources.definition(branch['id'],context['actor_level'])
                encounters.append(dict(key=str(ordinal),definition=d));out.update(kind='original-NPC',npc_id=branch['id'])
            else:raise ValueError('selected original treasure branch type unresolved')
            results.append(out)
        return dict(outcomes=results,grants=grants,encounters=encounters,original_branches=branches,
            original_row_sha256=hashlib.sha256(json.dumps(row,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
    def _same_context(self,j):
        try:context=self._context()
        except ValueError:return False
        return all(j[k]==context[k]for k in('actor','map_id','scene','layer','actor_level','resource_epoch'))
    def _prepare(self,command,inner):
        if self.pending:
            if self.pending['inner']==inner:return []
            raise ValueError('modern treasure NPC preflight pending')
        self._guard();context=self._context();cost=self._cost(command,context)
        shovel_tid=cost['consumes'][0]['template_id']
        state=self._freeze(command['count'],context);outcomes=self._outcomes(state,command,context,shovel_tid=shovel_tid)
        job=dict(context,id=uuid.uuid4().hex,inner=inner,command=command,cursor=state['cursor'],outcome=outcomes,cost_snapshot=cost)
        if not outcomes['encounters']:return self._commit(job,None)
        points=[];rows=[]
        for index,e in enumerate(outcomes['encounters']):
            angle=index*2*math.pi/len(outcomes['encounters']);x=round(context['position'][0]+120*math.cos(angle));y=round(context['position'][1]+120*math.sin(angle))
            p=dict(key=e['key'],x=x,y=y,layer=context['layer']);points.append(p);rows.append(dict(p,definition=e['definition']))
        job.update(points=points,rows=rows,deadline=self.mono()+15)
        token=self.terrain.request(job['scene'],job['actor'],job['map_id'],points,self._public()['position'][2])
        if not token:raise ValueError('modern treasure NPC actual navigation unavailable')
        job['token']=token;self.pending=job;return []
    def _commit(self,j,plan):
        if not self._same_context(j):raise ValueError('modern treasure actor scene/level changed')
        self._guard();ctx=self._context();cost=self._cost(j['command'],ctx);state=self.state
        if cost!=j['cost_snapshot']:raise ValueError('modern treasure selected shovel instances changed during preflight')
        if state['cursor']!=j['cursor']:raise ValueError('modern treasure shovel cursor changed')
        shovel_tid=cost['consumes'][0]['template_id']
        current=self._outcomes(state,j['command'],ctx,shovel_tid=shovel_tid)
        if current!=j['outcome']:raise ValueError('modern treasure frozen outcome changed')
        if any(r['kind']=='original-NPC'for r in current['outcomes'])and plan is None:raise ValueError('modern treasure NPC preflight mandatory')
        if plan and math.dist(ctx['position'],j['position'])>int(catalog().config['iDigDistance']):raise ValueError('modern treasure navigation preflight actor moved away')
        day=ctx['day'];used=state['daily_count']if day==state['day']else 0
        if day<state['day']or used+j['command']['count']>20:raise ValueError('original daily twenty shovels limit')
        state.update(day=day,daily_count=used+j['command']['count'],cursor=state['cursor']+j['command']['count'])
        state['tickets']={k:v for k,v in state['tickets'].items()if int(k)>=state['cursor']}
        record=dict(at=ctx['now'],count=j['command']['count'],outcomes=current['outcomes'],original_row_sha256=current['original_row_sha256'],
            status='enemies-active'if plan else'complete',policy=POLICY,deaths={},resource_epoch=self.resource_epoch)
        state['completed'][j['id']]=record
        while len(state['completed'])>64:del state['completed'][next(iter(state['completed']))]
        if plan:
            targets=[dict(rid=r['actor'],generation=1,npc_id=r['definition']['npc_id'],source=r['definition']['source'])for r in plan['rows']]
            pools={str(r['actor']):dict(generation=1,hp=[r['definition']['hp']]*2,dingli=[int(r['definition']['attributes'].get('nMAX_DINGLI',0))]*2)for r in plan['rows']}
            state['active']=dict(id=j['id'],owner=ctx['actor'],scene=ctx['scene'],map_id=ctx['map_id'],layer=ctx['layer'],session=self.session,
                actor_level=ctx['actor_level'],resource_epoch=self.resource_epoch,policy=POLICY,targets=targets,pools=pools,deaths={},receipts=[])
        new=self._identity(state);member_benefits.remember(new,member_benefits.TREASURE,j['command']['count'])
        gongli=getattr(self.c,'profile',{}).get('_ratings',{}).get('gongli',0)
        progress=practice.quote_play(new['activities']['practice'],new['core'],0,cost['vitality_cost'],ctx['now'],gongli)
        new['activities']['practice']=progress['practice_after'];new['core']=progress['core_after']
        consumes=[]
        inventory={(r['container'],r['slot']):r for r in self.h._inventory()}
        for r in cost['consumes']:
            consumes.append(dict(container=r['container'],slot=r['slot'],template_id=r['template_id'],uid=r['uid'],amount=r['amount'],
                expected_amount=r['expected_count'],expected_flags=inventory[(r['container'],r['slot'])]['flags']))
        packets=self.h._commit('treasure_single',j['command'],j['inner'],self.h._plan(new,vitality_cost=cost['vitality_cost'],consumes=consumes,
            grants=current['grants'],response=[wire.single_result(),*progress['packets']]))
        pending_chest=None
        if current.get('chest_loot'):
            pending_chest=(ctx['scene'],ctx['map_id'],ctx['layer'],list(ctx['position']),current['chest_loot'])
        if os.environ.get('TD_FAST_MOVEMENT')=='1':
            packets+=self._start_dig_visual(shovel_tid,ctx['actor'],pending_chest=pending_chest)
        elif pending_chest is not None:
            packets+=self.chests.spawn(pending_chest[0],pending_chest[1],pending_chest[2],pending_chest[3],loot_rows=pending_chest[4])
        if plan:
            packets+=Contracts.activate_treasure_encounters(self.combat,plan)
            packets+=self.combat.atomic(self.combat.poll_replies)
        self.h.emit('identity_treasure_committed',policy=POLICY,original_drop_restored=False,batch=j['id'],count=j['command']['count'],
            original_reward_row=int(ctx['row']['iUniqueId']),npc_branches=len(current['encounters']),original_branches=current['original_branches'])
        from native_treasure_scan import on_dig_committed
        packets+=on_dig_committed(self.h.mall.actor,ctx['map_id'],int(getattr(self.c,'instance_id',0)or 0))
        return packets
    def _persist_combat(self,c):
        state=self.state;a=state['active']
        if not a or a['owner']!=self.h.mall.actor or a['scene']!=c.scene:raise ValueError('owned treasure enemy scene changed')
        for mob in c.state['mobs'].values():
            rid=str(mob['actor']);a['pools'][rid]=dict(generation=mob['generation'],hp=list(mob['hp']),dingli=list(mob['dingli']))
            if not mob['alive']:a['deaths'][rid]=f"{c.scene}:{mob['actor']}:{mob['generation']}"
        a['receipts']=list(c.state['receipts'])[-512:]
        record=state['completed'][a['id']];record['deaths']=copy.deepcopy(a['deaths'])
        if len(a['deaths'])==len(a['targets']):record['status']='enemies-defeated'
        proposed=copy.deepcopy(self.h.mall.store.state);proposed.identity=self._identity(state)
        if c.staged_mp is not None:proposed.powers[1]=c.staged_mp
        if proposed!=self.h.mall.store.state:self.h.mall.store._commit(proposed);self.h.mall._restore()
    def owns_request(self,mid,inner):
        if mid!=0x172 or not self.combat.active():return False
        req=decode_cast_request(inner)
        try:target=request_target(req)
        except WorldCombatRejected:target=0
        if target:return target in self.combat.state['mobs']
        from native_career_bianfu_request import owns_canonical_recast
        return req['spell_id']in(17106001,17104001)or owns_canonical_recast(self.combat,inner,req)
    def preflight(self,mid,inner):
        if not self.owns_request(mid,inner):return None
        req=decode_cast_request(inner);key=(req['spell_id'],req['request_flow']);digest=hashlib.sha256(inner).hexdigest()
        active=self.state['active']
        if not active or not self._same_context(dict(active,actor=active['owner'])):
            return [*self.close(),build_cast_failure(*key)]
        if key in self.cast_requests and(key not in self.combat.casts or self.cast_requests[key]!=digest):return []
        result=self.combat.preflight(mid,inner)
        if result is None:
            self.cast_requests[key]=digest
            while len(self.cast_requests)>4096:del self.cast_requests[next(iter(self.cast_requests))]
        return result
    def owns_feedback(self,packet):
        if int.from_bytes(packet[4:8],'big')!=0x15f:return False
        try:info=accepted_identity(packet)
        except ValueError:return False
        return info['caster']==self.h.mall.actor and any(k[1]==info['request_flow']for k in self.combat.casts)
    def accepted(self,packets):
        active=self.state['active']
        if active and not self._same_context(dict(active,actor=active['owner'])):return [*packets,*self.close()]
        return self.combat.atomic(self.combat.accepted,packets)
    def _start_dig_visual(self,shovel_tid,actor,*,pending_chest=None):
        out=self._finish_dig_visual(force=True,spawn_chest=True)
        skill_id=_DIG_SKILL_BY_SHOVEL.get(shovel_tid,900403)
        self._dig_flow=(getattr(self,'_dig_flow',0)%65000)+1
        flow=self._dig_flow
        self._dig_visual=(self.mono()+_DIG_ANIM_MS/1000.0,skill_id,actor,flow,pending_chest)
        out.append(_build_dig_cast_open(skill_id,actor,flow,_DIG_ANIM_MS))
        return out
    def _finish_dig_visual(self,*,force=False,spawn_chest=True):
        vis=getattr(self,'_dig_visual',None)
        if not vis:return []
        deadline,skill_id,actor,flow,pending_chest=vis
        if not force and self.mono()<deadline:return []
        self._dig_visual=None
        out=[build_cast_visual_probe(skill_id,actor,flow,routine=0x0400)]
        if spawn_chest and pending_chest is not None and hasattr(self,'chests'):
            scene,map_id,layer,pos,loot_rows=pending_chest
            out+=self.chests.spawn(scene,map_id,layer,pos,loot_rows=loot_rows)
        return out
    def poll_replies(self):
        packets=self._finish_dig_visual()
        from native_treasure_scan import poll_buffs
        packets+=poll_buffs(self.h.mall.actor)
        if hasattr(self,'chests'):packets+=self.chests.poll()
        if self.pending:
            j=self.pending
            if not self._same_context(j)or self.mono()>j['deadline']:self.pending=None;return [wire.single_result(-1)]
            answer=self.terrain.take(j['token'])
            if answer is not None:
                self.pending=None
                try:
                    rows=answer.get('points',[])
                    if(answer.get('scene')!=j['scene']or answer.get('actor',str(j['actor']))!=str(j['actor'])or answer.get('map_id',j['map_id'])!=j['map_id']
                        or len(rows)!=len(j['points'])or {r['key']for r in rows}!={r['key']for r in j['points']}):
                        raise ValueError('modern treasure native navigation answer mismatch')
                    plan=Contracts.prepare_treasure_encounters(scene=j['scene'],map_id=j['map_id'],owner=j['actor'],encounter_id=j['id'],
                        rows=j['rows'],heights={r['key']:r for r in rows})
                    packets+=self._commit(j,plan)
                except ValueError as error:
                    self.h.emit('identity_treasure_rejected',reason=str(error));packets.append(wire.single_result(-1))
        a=self.state['active']
        if not a:return packets
        if a['session']!=self.session or not self._same_context(dict(a,actor=a['owner'])):return packets+self.close()
        if len(a['deaths'])==len(a['targets']):
            state=self.state;state['active']={};self._save(state)
            packets+=[build_npc_leave(rid)for rid in self.combat.visible];self.combat.reset();return packets
        return packets+self.combat.atomic(self.combat.poll_replies)
    def close(self):
        self.pending=None;state=self.state;a=state['active']
        if a:
            record=state['completed'][a['id']];record['status']='encounter-cancelled';record['deaths']=copy.deepcopy(a['deaths'])
            state['active']={}
            try:self._save(state)
            except PurchaseError as error:
                if str(error)!='角色存档已在其他会话更新，请重新登录。':raise
        out=self._finish_dig_visual(force=True,spawn_chest=False)
        from native_treasure_scan import poll_buffs
        out+=poll_buffs(self.h.mall.actor,force=True)
        out+=[build_npc_leave(rid)for rid in self.combat.visible];self.combat.reset()
        if hasattr(self,'chests'):out+=self.chests.close()
        return out
    def initial(self):
        # 4808 plus bag/vitality/practice synchronizes the modern operation.
        # Legacy47E4/47FC counter IDs are not guessed to fabricate UI ownership.
        return []
    def handle_request(self,mid,inner):
        if hasattr(self,'chests'):
            chest_reply=self.chests.handle(mid,inner)
            if chest_reply is not None:return chest_reply
        if mid!=wire.SINGLE_REQUEST:return None
        try:
            command=wire.decode_request(mid,inner,self.h.mall.actor);self.h._ready()
            previous=self.h.tx.previous('treasure_single',command,inner)
            if previous is not None:return [*previous,*self.h.mall.snapshot_packets(),self.h.vitality_packet()]
            return self._prepare(command,inner)
        except ValueError as error:
            self.h.emit('identity_treasure_rejected',reason=str(error));return [wire.single_result(-1)]
