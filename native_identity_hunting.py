"""Pure authoritative shot proposals, to commit with ammo and NPC state atomically.

No process or disk access. Caller supplies a fresh owned native position and a
verified encounter registry, and explicitly approves an offline shot policy.
Client success is telemetry, never reward authority. Capturing/PET is separate.
"""
import copy,math,struct,hashlib,time,uuid,json
from pathlib import Path
from dataclasses import dataclass
from functools import lru_cache
import identity_hunting_catalog as catalog
import identity_hunting_protocol as wire
import identity_tools
import identity_hunting_talent_policy as talent_policy
from cultivation_state import validate_json
from native_family import HOME_MAP, formal_home_member
from native_purchase_store import PurchaseError

POLICY_ID='offline-hunting-ray-charge-gongli-bands-v1'
MAX_RECEIPTS=4096
REWARD_POLICY='offline-hunting-single-original-material-v1'
MODE_POLICY='offline-exact910035-original1140-mode-onehour-v1'
MODE_LIFETIME_MS=3600000 # Explicit local safety expiry, not original duration.
STALE_STORE_CONFLICT='角色存档已在其他会话更新，请重新登录。'

@lru_cache(maxsize=1)
def original_mode_buff():
    path=Path(__file__).resolve().parent/'static/identity/activity_resources_20261101_101219.json'
    blob=path.read_bytes();doc=json.loads(blob)
    if doc.get('read_only')is not True or doc.get('method')!='ReadProcessMemory':raise ValueError('owned hunting mode resource required')
    rows=doc['snapshot']['hunting_mode_buffs']['rows']
    if len(rows)!=1:raise ValueError('ambiguous original hunting mode buff')
    row=rows[0];raw=bytes.fromhex(row['raw'])
    # Historical capture calls +70 "type"; reflection48C3A72 proves Group.
    # Native1A0F863..9C7 compares that Group, so the exact1140 routing is retained.
    if len(raw)!=0xc0 or row['id']!=1140 or row['type']!=1140 or row['name']!='狩猎状态'or struct.unpack_from('<I',raw)[0]!=1140 or struct.unpack_from('<I',raw,0x70)[0]!=1140 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']:raise ValueError('original hunting mode ID/group/SHA changed')
    return dict(id=1140,source_sha256=hashlib.sha256(blob).hexdigest(),raw_sha256=row['raw_sha256'])

@lru_cache(maxsize=1)
def _check_local_material():
    from native_mall_catalog import MallCatalog
    item=MallCatalog().items['530032']
    if item['name']!='精致皮革'or item['kind']!='normal'or item['ext_param_type']!=0:raise ValueError('original local hunting material changed')
    return True

def local_material_reward(entry,shot_id):
    """Approved offline single bound material; deliberately not an original DROP.

    The original current NormalItem resource establishes530032 as an ordinary
    material; this local policy chooses its acquisition event and quantity.
    """
    if entry.get('resource_verified')is not True or type(shot_id)is not str or not shot_id:raise ValueError('hunting reward requires authoritative target/shot')
    _check_local_material()
    return dict(source=REWARD_POLICY,official_drop_recovered=False,grants=[dict(template_id=530032,amount=1,flags=1)])

def approved_local_policy():
    """Parent-approved offline parameters:100m/2s draw/0.1s minimum/10s cap."""
    return ShotPolicy(max_distance=10000,full_draw_ms=2000,min_draw_ms=100,max_draw_ms=10000)

@dataclass(frozen=True)
class ShotPolicy:
    """Explicit local parameters; no unproved original timing/range defaults."""
    max_distance:int
    full_draw_ms:int
    min_draw_ms:int
    max_draw_ms:int
    sample_max_age_ms:int=1000
    policy_id:str=POLICY_ID
    def validate(self):
        if self.policy_id!=POLICY_ID:raise ValueError('offline hunting policy not approved')
        if any(type(v)is not int for v in(self.max_distance,self.full_draw_ms,self.min_draw_ms,self.max_draw_ms,self.sample_max_age_ms)):raise ValueError('hunting local policy scalar')
        if not(1<=self.max_distance<=100000 and 0<=self.min_draw_ms<self.full_draw_ms<=self.max_draw_ms<=60000 and 1<=self.sample_max_age_ms<=1000):raise ValueError('hunting local policy bounds')
        return self

def initial_state():return dict(version=1,pending={},animals={},receipts={})

def validate_state(state):
    validate_json(state)
    if type(state)is not dict or set(state)!=set(initial_state())or state['version']!=1:raise ValueError('hunting state schema')
    if any(type(state[k])is not dict for k in('pending','animals','receipts'))or len(state['receipts'])>MAX_RECEIPTS or len(state['animals'])>10000:raise ValueError('hunting state bounds')
    for key,row in state['animals'].items():
        if not key or set(row)!={'hp','max_hp','generation','dead','rewarded'}or type(row['hp'])is not int or type(row['max_hp'])is not int or not 0<=row['hp']<=row['max_hp']or row['max_hp']<=0:raise ValueError('hunting animal life')
        if type(row['dead'])is not bool or type(row['rewarded'])is not bool or row['dead']!=(row['hp']==0)or row['rewarded']and not row['dead']:raise ValueError('hunting animal receipt')
        if type(row['generation'])is not int or row['generation']<1:raise ValueError('hunting generation')
    p=state['pending']
    if p:
        old_fields={'id','scope','started_ms','tool_signature','direction'}
        if set(p)not in(old_fields,old_fields|{'talent_core'})or type(p['started_ms'])is not int or type(p['direction'])is not str or len(p['direction'])!=24:raise ValueError('hunting pending schema')
        if 'talent_core'in p:talent_policy.talent_values(p['talent_core'])
    return copy.deepcopy(state)

def _scope(ctx):
    if any(type(ctx.get(k))is not int or ctx[k]<=0 for k in('actor','map_id'))or not all(type(ctx.get(k))is str and ctx[k]for k in('scene','connection')):raise ValueError('hunting owned context')
    return dict(actor=ctx['actor'],map_id=ctx['map_id'],scene=ctx['scene'],connection=ctx['connection'])

def _direction(values):
    if len(values)!=3 or any(type(v)not in(int,float)or not math.isfinite(v)for v in values):raise ValueError('hunting direction')
    length=math.sqrt(sum(v*v for v in values))
    if not 0.5<=length<=1.5:raise ValueError('hunting normalized aim required')
    return [float(v/length)for v in values]

def hunting_instance(coordinator, store):
    context = store.state.travel['instance']
    if coordinator.travel.location['map_id'] == HOME_MAP:
        if context is not None and coordinator.instance_id == context['id']:
            return formal_home_member(coordinator)
    elif context is None and coordinator.instance_id == 0:
        return 0
    return None

def _ready(ctx,now_ms,policy):
    scope=_scope(ctx);policy.validate()
    if type(now_ms)is not int or now_ms<0:raise ValueError('hunting server epoch milliseconds')
    instance = ctx.get('instance_id')
    allowed = bool(instance and instance == ctx.get('family_home')) if ctx['map_id'] == HOME_MAP else instance == 0
    if ctx.get('dead') is not False or not allowed:
        raise ValueError('hunting requires a living player in a public map or their family home')
    if type(ctx.get('sampled_at_ms'))is not int or not 0<=now_ms-ctx['sampled_at_ms']<=policy.sample_max_age_ms:raise ValueError('hunting native position stale')
    p=ctx.get('position')
    if type(p)not in(list,tuple)or len(p)!=4 or any(type(v)is not int for v in p):raise ValueError('hunting native position/layer required')
    chosen=next((r for r in ctx['core'].get('identities',[])if r['identity_id']==7 and r['identity_state']==2),None)
    if chosen is None or not any(r['talent_id']==120 and r['talent_level']>=1 for r in chosen['talents']):raise ValueError('original 狩猎 talent120 required')
    if type(ctx.get('level'))is not int or ctx['level']<1 or type(ctx.get('gongli'))is not int or ctx['gongli']<0:raise ValueError('hunting actor original level/gongli')
    signature=[]
    for slot,key in((1,'bow'),(2,'quiver')):
        t=ctx.get(key,{})
        if(t.get('container'),t.get('position'))!=(7,slot)or not str(t.get('guid','')).isdigit():raise ValueError('original identity hunting tools7/1,7/2 required')
        r=identity_tools.row(t['template_id'])
        if slot not in r['equipment']['positions']:raise ValueError('original hunting tool slot mismatch')
        signature.append([t['template_id'],str(t['guid'])])
    q=ctx['quiver'];maximum=struct.unpack_from('<i',bytes.fromhex(identity_tools.row(q['template_id'])['raw']),0xbc)[0]
    if type(q.get('use_count'))is not int or not 1<=q['use_count']<=maximum:raise ValueError('箭袋为空或原使用次数无效')
    return scope,signature

def _result(state,packets=(),**extra):
    return dict(state_after=validate_state(state),packets=list(packets),tool_use_debits=[],damage=[],grants=[],policy_id=POLICY_ID,official_formula_recovered=False,**extra)

def reconcile(context,state,now_ms):
    state=validate_state(state)
    if state['pending']:
        try:same=context is not None and _scope(context)==state['pending']['scope']and context.get('dead')is False
        except(ValueError,KeyError):same=False
        if not same:state['pending']={}
    return _result(state)

def damage_percent(animal,gongli):
    """Approved local use of original six band values, not recovered server code."""
    low=int(animal['nMinStandardGongli']);high=int(animal['nMaxStandardGongli'])
    if high<=low:raise ValueError('original animal gongli bounds')
    percent=max(0,min(100,100*(gongli-low)/(high-low)))
    rows=sorted(catalog.catalog()['damage_effects'].values(),key=lambda r:int(r['iGongliMaxPercent']))
    return next(int(r['iDamagePercent'])for r in rows if percent<=int(r['iGongliMaxPercent']))

def _target(ctx,entry,state):
    if type(entry)is not dict or entry.get('resource_verified')is not True or entry.get('owner')!=ctx['actor']or entry.get('scene')!=ctx['scene']or entry.get('map_id')!=ctx['map_id']:raise ValueError('hunting target not in owned verified encounter')
    if type(entry.get('rid'))is not int or entry['rid']<=0 or type(entry.get('generation'))is not int or entry['generation']<1:raise ValueError('hunting target identity')
    a=catalog.target_resource_requirements(entry['animal_id'],ctx['level'],'shoot')['original']
    original=entry.get('original_definition',{}).get('attributes',{})
    if int(original.get('dwAnimalID',0))!=entry['animal_id']or original.get('enumNpcType')!='ET_ANIMAL'or int(original.get('dwNpcID',0))!=entry['template_id']:raise ValueError('hunting original NPC/animal join')
    hp=int(original.get('nMAX_HP',0));radius=int(original.get('nPhysicalRadius',0))
    if hp<=0 or radius<=0 or int(original.get('nTmplID',0))!=0:raise ValueError('hunting original direct hp/radius required')
    key=str(entry['rid'])+':'+str(entry['generation']);life=state['animals'].get(key)
    if life is None:life=dict(hp=hp,max_hp=hp,generation=entry['generation'],dead=False,rewarded=False)
    if life['max_hp']!=hp or life['generation']!=entry['generation']:raise ValueError('hunting target source changed')
    position=entry.get('position')
    if type(position)not in(list,tuple)or len(position)!=4 or any(type(v)is not int for v in position):raise ValueError('hunting target current position')
    return a,key,life,radius,position

def quote(context,state,command,now_ms,*,policy,shot_id=None,targets=(),reward_resolver=None):
    """Return proposal only. Commit state+tool debit+grants before notifications.

    targets is a server registry snapshot, never client-supplied target data.
    reward_resolver(entry, shot_id) must resolve the original NPC DropList or an
    explicitly approved local reward policy and return its provenance. Unknown
    drops refuse lethal settlement before ammo debit. Caller must merge NPC HP
    and tool_use_debits in the SAME PurchaseStore transaction.
    """
    state=validate_state(state);scope,tools=_ready(context,now_ms,policy)
    action=command.get('action')
    if action=='shoot_success':
        return _result(state,diagnostics=['client success is telemetry only'])
    if action=='hunting_ground_info':return _result(state,[wire.ground_info()])
    direction=_direction([command.get('angle_'+axis)for axis in'xyz'])
    if action=='shoot_prepare':
        if type(shot_id)is not str or not 1<=len(shot_id)<=128:raise ValueError('server-generated hunting shot token required')
        if shot_id in state['receipts']:raise ValueError('hunting shot token already settled')
        if state['pending']:raise ValueError('hunting draw already active')
        talent_policy.talent_values(context['core'])
        state['pending']=dict(id=shot_id,scope=scope,started_ms=now_ms,tool_signature=tools,direction=struct.pack('>3f',*direction).hex(),talent_core=copy.deepcopy(context['core']))
        return _result(state,[wire.result(0),wire.prepare_sync(scope['actor'],direction)])
    if action!='shoot_release':raise ValueError('unsupported hunting action')
    pending=state['pending']
    if not pending or pending['scope']!=scope or pending['tool_signature']!=tools:raise ValueError('hunting draw scope or tools changed')
    if 'talent_core'not in pending:raise ValueError('legacy hunting draw has no frozen talents; draw again')
    elapsed=now_ms-pending['started_ms']
    if not policy.min_draw_ms<=elapsed<=policy.max_draw_ms:raise ValueError('hunting server draw window')
    if len(state['receipts'])>=MAX_RECEIPTS:raise ValueError('hunting receipts full')
    strength=min(1,elapsed/policy.full_draw_ms)
    # Authoritative local ray chooses nearest intersecting original target;
    # requested target/success/strength never determines hit or reward.
    intersect=[];origin=context['position']
    for entry in list(targets):
        try:a,key,life,radius,pos=_target(context,entry,state)
        except ValueError:continue
        if life['dead']or pos[3]!=origin[3]:continue
        delta=[pos[i]-origin[i]for i in range(3)];along=sum(delta[i]*direction[i]for i in range(3))
        if not 0<along<=policy.max_distance:continue
        perp=sum(v*v for v in delta)-along*along
        if perp<=radius*radius:intersect.append((along,entry,a,key,life))
    intersect.sort(key=lambda r:(r[0],r[1]['rid']))
    rid=0;damage=[];grants=[];critical=False;talent_quote=None
    if intersect:
        _,entry,a,key,life=intersect[0];rid=entry['rid']
        talent_quote=talent_policy.calculate_approved(pending['talent_core'],actor=context['actor'],shot_id=pending['id'],target=rid,
            generation=entry['generation'],animal_id=entry['animal_id'],gongli=context['gongli'],max_hp=life['max_hp'],current_hp=life['hp'],
            draw_ms=elapsed,full_draw_ms=policy.full_draw_ms)
        amount=talent_quote['damage'];critical=talent_quote['crit']
        life=copy.deepcopy(life);before=life['hp'];life['hp']=max(0,before-amount);life['dead']=life['hp']==0
        if life['dead']:
            if reward_resolver is None:raise ValueError('original hunting drop settlement unavailable')
            r=reward_resolver(copy.deepcopy(entry),pending['id'])
            if type(r)is not dict or r.get('source')not in('original-drop-resolver','offline-hunting-single-original-material-v1')or type(r.get('grants'))is not list:raise ValueError('hunting drop resolver provenance')
            grants=copy.deepcopy(r['grants']);life['rewarded']=True
        state['animals'][key]=life;damage=[dict(rid=rid,generation=entry['generation'],expected_hp=before,hp=life['hp'],max_hp=life['max_hp'],dead=life['dead'],shot_id=pending['id'])]
    state['receipts'][pending['id']]=dict(at_ms=now_ms,target=str(rid),ammo_guid=str(context['quiver']['guid']),hit=bool(rid))
    if talent_quote:
        state['receipts'][pending['id']]['talent_result']=dict(policy=talent_policy.APPROVED_POLICY,crit=critical,
            roll=talent_quote['roll']['value'],roll_sha256=talent_quote['roll']['sha256'],c63=talent_quote['c63_values'],
            normal_damage=talent_quote['normal_damage'],nominal_damage=talent_quote['nominal_damage'])
    state['pending']={}
    result=_result(state,[wire.result(1),wire.release_sync(scope['actor'],direction,strength,rid),wire.hit_sync(scope['actor'],rid,bool(rid),crit=critical)])
    result.update(tool_use_debits=[dict(container=7,position=2,guid=context['quiver']['guid'],template_id=context['quiver']['template_id'],expected_use_count=context['quiver']['use_count'],amount=1)],damage=damage,grants=grants,crit=critical,talent_quote=talent_quote)
    return result


class NativeHunting:
    """Actual host adapter, with bounded original point spawns and atomic arrows.

    Root mounts handle_request/poll_replies/close, and excludes owns_target IDs
    from other world-combat routes. Does not install hooks or own a process.
    """
    def __init__(self,host,*,terrain=None,policy=None,reward_resolver=None,resources=None,monotonic=time.monotonic):
        import identity_hunting_resources
        self.h=host;self.c=host.c;self.terrain=terrain or getattr(getattr(self.c,'world_mobs',None),'terrain',None)
        self.policy=policy;self.reward_resolver=reward_resolver;self.resources=resources or identity_hunting_resources
        self.mono=monotonic;self.connection=uuid.uuid4().hex;self.scene=None;self.map_id=None
        self.points={};self.visible={};self.heights={};self.pending=None;self.retry_at=0.;self.next_poll=0.;self.suppressed=set()
        self.mode=None;self.mode_replies={}
        from native_identity_hunting_detection import HuntingDetection
        self.detection=HuntingDetection(host,sample_provider=self._sample,connection=self.connection)
        factory=getattr(self.terrain,'enable_world_names',None)
        self.names=factory()if callable(factory)else None
    @property
    def state(self):return validate_state(self.h.state['activities'].get('hunting',initial_state()))
    def _identity(self,state):
        new=copy.deepcopy(self.h.state);new['activities']['hunting']=validate_state(state);return new
    def _sample(self):
        self.h._ready()
        instance = hunting_instance(self.c, self.h.mall.store)
        if instance is None or not self.terrain:raise ValueError('hunting native scene required')
        sample=self.terrain.player_sample(self.c.npcs.scene,self.h.mall.actor,self.c.travel.location['map_id'])
        if sample is None:raise ValueError('hunting current native player sample required')
        return dict(sample, hunting_instance=instance)
    def _context(self):
        sample=self._sample();worn=self.h.mall.store.state.equipped;tools={}
        for key,slot in(('bow',1),('quiver',2)):
            item=next((i for i in worn if i.container==7 and i.position==slot),None)
            if item is None:raise ValueError('original hunting bow and quiver must be equipped')
            identity_tools.require_eligible(item.template_id,slot,dict(self.h.role,core=self.h.state['core']),
                item=item,now=self.h.mall.store.wall_clock())
            tools[key]=dict(container=7,position=slot,guid=item.guid,template_id=item.template_id,use_count=getattr(item,'use_count',0))
        instance = sample['hunting_instance']
        return dict(actor=self.h.mall.actor,scene=self.c.npcs.scene,connection=self.connection,map_id=self.c.travel.location['map_id'],
            instance_id=instance,family_home=instance or None,
            dead=False,core=self.h.state['core'],level=self.h.role['level'],gongli=int(getattr(self.c,'profile',{}).get('_ratings',{}).get('gongli',0)),
            position=[*map(math.trunc,sample['physical_position']),sample['position'][3]],sampled_at_ms=int(self.h.clock()*1000),**tools)
    def _mounted(self,context):
        mode=self.mode
        if (mode is None or (mode['scene'],mode['map_id'])!=(context['scene'],context['map_id'])
                or int(self.h.clock()*1000)>=mode['expires_ms']):return False
        entry=self.c.active[0].entry_skills;state=entry.state
        scope=(context['actor'],context['map_id'],context['scene'],context['instance_id'])
        if state is None or entry.scope!=scope:return False
        ride=state['buffs'].get(str(context['actor']),{}).get('11017')
        return bool(ride and ride['id']==11017 and ride['until']>entry.clock()
            and ride['native']is True and ride['source']==context['actor'] and ride['group']==11017)
    def owns_target(self,rid):return rid in self.visible
    def suppress_captured(self,rid):
        from npc_protocol import build_npc_leave
        if type(rid)is not int or rid<=0:raise ValueError('captured animal RID')
        self.suppressed.add(rid)
        return [build_npc_leave(rid)]if self.visible.pop(rid,None)is not None else[]
    def targets(self):
        result=[]
        for rid,v in self.visible.items():
            p=v['point'];d=p['definition'];g=self.heights[p['key']]
            result.append(dict(rid=rid,generation=1,owner=self.h.mall.actor,scene=self.scene,map_id=self.map_id,resource_verified=True,
                template_id=p['template_id'],animal_id=p['animal_id'],position=[p['x'],p['y'],math.trunc(g['physical_z']),p['layer']],
                original_definition=copy.deepcopy(d['original_definition']),point_key=p['key']))
        return result
    def _commit(self,q,command,inner,context):
        from native_dungeon_packets import build_unit_powers,build_unit_dead
        before=self.state;token=before['pending'].get('id')or q['state_after']['pending'].get('id')or uuid.uuid4().hex
        operation='hunt_'+token+'_'+command['action'];packets=list(q['packets']);now=int(self.h.clock())
        for d in q['damage']:
            packets.append(build_unit_powers(d['rid'],hp=(d['hp'],d['max_hp'])))
            if d['dead']:packets.append(build_unit_dead(d['rid'],timestamp=now))
        new=self._identity(q['state_after']);cost=0
        if any(d['dead'] for d in q['damage']):
            # Explicit approved offline event: one original SHOULIE unit per
            # server-confirmed death, never per client success or nonlethal hit.
            # PurchaseStore consumes vitality, arrow, life and reward together;
            # a failed balance/IO check publishes neither damage nor rewards.
            import identity_practice as practice
            action=practice.resources()['plays'][5];cost=int(action['nHuoliCost'])
            progress=practice.quote_play(new['activities']['practice'],new['core'],5,cost,now,
                int(getattr(self.c,'profile',{}).get('_ratings',{}).get('gongli',0)))
            new['activities']['practice']=progress['practice_after'];new['core']=progress['core_after'];packets+=progress['packets']
        plan=self.h._plan(new,response=packets,grants=q['grants'],equipment_uses=q['tool_use_debits'],vitality_cost=cost)
        if any(d['dead'] for d in q['damage']) and self._mounted(context):plan['hunting_mounted']=True
        # Identity receipts are canonical JSON without floats. Preserve native
        # float32 bits, rather than rounding the aim or storing host floats.
        receipt_command={k:struct.pack('>f',v).hex()if type(v)is float else v for k,v in command.items()}
        packets=self.h._commit(operation,receipt_command,inner,plan)
        for d in q['damage']:
            if d['dead']and d['rid']in self.visible:self.visible[d['rid']]['dead_at']=self.mono()
        self.h.emit('identity_hunting_committed',action=command['action'],policy=POLICY_ID,official_formula_recovered=False,
            target=[r['rid']for r in q['damage']],ammo_spent=sum(r['amount']for r in q['tool_use_debits']))
        return packets
    def handle_request(self,mid,inner):
        detected=self.detection.handle_request(mid,inner)
        if detected is not None:return detected
        if mid==0x172:
            from skill_protocol import decode_cast_request,build_cast_visual_probe
            from skill_support import build_cast_failure
            from native_buff_protocol import build_buff_add
            request=decode_cast_request(inner)
            if request['spell_id']!=910035:return None
            if int.from_bytes(inner[16:24],'big')!=self.h.mall.actor:return []
            key=hashlib.sha256(inner).hexdigest()
            try:
                if self.policy is None:raise ValueError('hunting mode policy disabled')
                ctx=self._context();_ready(ctx,int(self.h.clock()*1000),self.policy)
                if key in self.mode_replies:
                    self.h.mall.store.assert_current_save()
                    return list(self.mode_replies[key])
                if request['sequence_id']!=910035 or request['target_type']not in(0,3,6)or request['selected_target_id']not in(0,self.h.mall.actor)or request['interact_positions']:raise ValueError('original hunting mode self-cast required')
                buff=original_mode_buff();instance=0x48554e54
                packets=[build_cast_visual_probe(910035,self.h.mall.actor,request['request_flow'],routine=0x101),
                    build_buff_add(self.h.mall.actor,buff['id'],self.h.mall.actor,instance,MODE_LIFETIME_MS)]
                self.mode=dict(scene=ctx['scene'],map_id=ctx['map_id'],instance=instance,expires_ms=int(self.h.clock()*1000)+MODE_LIFETIME_MS)
                if len(self.mode_replies)>=32:self.mode_replies.clear()
                self.mode_replies[key]=list(packets)
                self.h.emit('identity_hunting_mode',policy=MODE_POLICY,buff=buff['id'],source_sha256=buff['source_sha256'])
                return packets
            except ValueError as error:
                self.h.emit('identity_hunting_mode_rejected',reason=str(error))
                return [build_cast_failure(910035,request['request_flow'])]
        if mid not in wire.REQUESTS:return None
        command=wire.decode_request(mid,inner,self.h.mall.actor)
        try:
            if command['action']=='hunting_ground_info':
                self.h._ready();return [wire.ground_info()]
            if self.policy is None:raise ValueError('offline hunting shot policy not enabled')
            if command['action']=='shoot_release':
                state=self.state
                for shot_id in state['receipts']:
                    operation='hunt_'+shot_id+'_shoot_release'
                    token=self.h.tx.token(operation,inner)
                    if token not in self.h.mall.store.state.identity['history']:continue
                    receipt_command={k:struct.pack('>f',v).hex()if type(v)is float else v
                                     for k,v in command.items()}
                    plan=self.h._plan(copy.deepcopy(self.h.state))
                    return self.h._commit(operation,receipt_command,inner,plan)
            context=self._context();state=self.state
            if command['action']=='shoot_success':
                self.h.emit('identity_hunting_client_success_ignored',target=command['target'],spell_id=command['spell_id'])
                return [wire.result(2)] # Acknowledgement only; no economic effect.
            q=quote(context,state,command,int(self.h.clock()*1000),policy=self.policy,shot_id=uuid.uuid4().hex,
                targets=self.targets(),reward_resolver=self.reward_resolver)
            return self._commit(q,command,inner,context)
        except ValueError as error:
            self.h.emit('identity_hunting_rejected',action=command['action'],reason=str(error))
            # Native22E0FED explicitly recognizes this negative cancellation
            # code and exits draw mode. Do not strand the original UI drawing.
            state=self.state
            if state['pending']:
                try:self.h.mall.store.assert_current_save()
                except PurchaseError:return [wire.result(command['request_type'],wire.NATIVE_CANCEL)]
                state['pending']={};proposed=copy.deepcopy(self.h.mall.store.state);proposed.identity=self._identity(state)
                self.h.mall.store._commit(proposed);self.h.mall._restore()
            return [wire.result(command['request_type'],wire.NATIVE_CANCEL)]
    def _scope(self):
        return self.c.npcs.scene,self.c.travel.location['map_id']
    def initial(self):return self.detection.initial()
    def close(self,*,clear_detection=True):
        from npc_protocol import build_npc_leave
        from native_buff_protocol import build_buff_remove
        state=self.state
        if state['pending']:
            state['pending']={};proposed=copy.deepcopy(self.h.mall.store.state);proposed.identity=self._identity(state)
            try:self.h.mall.store._commit(proposed)
            except PurchaseError:
                try:self.h.mall.store.assert_current_save()
                except PurchaseError:pass
                else:raise
            else:self.h.mall._restore()
        try:detection_packets=self.detection.close()if clear_detection else[]
        except PurchaseError as error:
            if str(error)!=STALE_STORE_CONFLICT:raise
            detection_packets=[]
        packets=[build_npc_leave(rid)for rid in sorted(self.visible)]
        if self.mode:
            packets.append(build_buff_remove(self.h.mall.actor,1140,self.mode['instance']));self.mode=None;self.mode_replies.clear()
        self.visible={};self.points={};self.heights={};self.pending=None;self.scene=None;self.map_id=None
        if self.names:self.names.revoke()
        return [*packets,*detection_packets]
    def poll_replies(self):
        from native_world_mob_runtime import actor_id
        from npc_protocol import NpcSpawn,build_npc_leave
        from static.world_mobs.world_mob_packets import spawn_feedback
        now=self.mono()
        if now<self.next_poll:return []
        self.next_poll=now+.25
        packets=self.detection.poll_replies()
        try:sample=self._sample()
        except ValueError:return [*packets,*(self.close(clear_detection=False)if self.visible or self.state['pending']or self.mode else[])]
        if self.policy is None:return packets
        scene,mid=self._scope()
        if self.mode and ((self.mode['scene'],self.mode['map_id'])!=(scene,mid)or int(self.h.clock()*1000)>=self.mode['expires_ms']):
            from native_buff_protocol import build_buff_remove
            packets.append(build_buff_remove(self.h.mall.actor,1140,self.mode['instance']));self.mode=None;self.mode_replies.clear()
        if(scene,mid)!=(self.scene,self.map_id):
            if self.scene is not None:packets+=self.close(clear_detection=False)
            self.scene,self.map_id=scene,mid
            self.points={p['key']:p for p in self.resources.map_points(mid)}
        ppos=sample['physical_position'];layer=sample['position'][3]
        nearby=sorted((p for p in self.points.values()if p['layer']==layer and(p['x']-ppos[0])**2+(p['y']-ppos[1])**2<=12000**2),
            key=lambda p:((p['x']-ppos[0])**2+(p['y']-ppos[1])**2,p['key']))[:8]
        ids={actor_id(scene,mid,'hunting:'+p['key'],1):p for p in nearby}
        for rid,v in list(self.visible.items()):
            if rid not in ids or v.get('dead_at')is not None and now-v['dead_at']>=3:
                packets.append(build_npc_leave(rid));del self.visible[rid]
        if self.pending:
            token,scope,wanted=self.pending;answer=self.terrain.take(token)
            if answer is not None:
                self.pending=None
                if scope==(scene,mid)and answer.get('scene')==scene:
                    for row in answer.get('points',[]):
                        if(row.get('key')in wanted and row.get('ok')is True and type(row.get('wire_z'))is int
                            and type(row.get('physical_z'))in(int,float)and math.isfinite(row['physical_z'])):
                            self.heights[row['key']]=dict(row)
                self.retry_at=now+2
        state=self.state
        for rid,p in ids.items():
            if rid in self.visible or rid in self.suppressed or p['key']not in self.heights:continue
            d=p['definition'];g=self.heights[p['key']];life=state['animals'].get(str(rid)+':1')
            if life and life['dead']:continue
            hp=(life['hp'],life['max_hp'])if life else(d['hp'],d['hp'])
            packets+=spawn_feedback(NpcSpawn(rid,p['template_id'],p['x'],p['y'],g['wire_z'],layer=p['layer'],name=d['name'],
                direction=p['heading_radians'],level=d['level'],instance_id=p['point_id'],hp=hp,camp=d['camp'],nature=d['nature']))
            self.visible[rid]=dict(point=p,dead_at=None)
            if self.names:self.names.request(scene,self.h.mall.actor,mid,rid,p['template_id'],1)
        missing=[dict(key=p['key'],x=p['x'],y=p['y'],layer=p['layer'])for p in nearby if p['key']not in self.heights]
        if missing and not self.pending and now>=self.retry_at:
            token=self.terrain.request(scene,self.h.mall.actor,mid,missing,sample['position'][2])
            if token:self.pending=(token,(scene,mid),{p['key']for p in missing})
            else:self.retry_at=now+1
        if self.names:
            for event in self.names.take_events():self.h.emit('identity_hunting_name_result',**{k:v for k,v in event.items()if k!='kind'})
        # Expired draw is revoked by a durable state update, never completed.
        state=self.state
        if state['pending']and int(self.h.clock()*1000)-state['pending']['started_ms']>self.policy.max_draw_ms:
            state['pending']={};proposed=copy.deepcopy(self.h.mall.store.state);proposed.identity=self._identity(state)
            self.h.mall.store._commit(proposed);self.h.mall._restore()
        return packets
