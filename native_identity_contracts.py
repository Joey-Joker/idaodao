"""Owned solo arrest/ordinary escort adapters, with explicit offline policies.

Original NPCs, stations, numbered roads, fees and finite rewards are retained.
Five-BATTLE selection, station-entry proxy, five-field NPC composition, escort
timing/daily quota and one bound completion component are LOCAL reconstruction.
No client completion byte authorizes a death or wallet award. No live process
access. Coordinator supplies the existing scene/terrain bridge and Skills.
"""
import copy,hashlib,json,math,time,uuid
from pathlib import Path
import identity_contract as rules
import identity_contract_npcs as npcs
import identity_contract_protocol as wire
import identity_escort_catalog as escort
import identity_practice as practice
import identity_member_benefits as member_benefits
import cash_dart_protocol as cash_wire
from native_system_chat import build_system_chat
from cultivation_state import validate_json
from vitality_state import advance
from native_world_mob_runtime import WorldMobRuntime,actor_id
from native_dungeon_damage import skill_metadata
from native_dungeon_packets import build_npc_move,build_npc_stop,build_unit_powers
from native_skill_cooldowns import binding as cd_binding,build_skill_cooldown
from npc_protocol import NpcSpawn,build_npc_leave
from static.world_mobs.world_mob_packets import spawn_feedback,accepted_identity
from skill_protocol import decode_cast_request
from skill_support import build_cast_failure
from native_purchase_store import PurchaseError

STALE_STORE_CONFLICT='角色存档已在其他会话更新，请重新登录。'
from world_mob_combat import request_target,WorldCombatRejected

HERE=Path(__file__).resolve().parent/'static/identity'
ARRIVAL_POLICY='offline-original-station-enter-distance-v1'
ESCORT_POLICY='offline-original-ordered-road-single-bound-component-v1'
MEMBER_ESCORT_POLICY='offline-member-multiple-cash-dart-10pct-v1'
REQUESTS=wire.ESCORT_START|wire.ESCORT_CONTROL.keys()|wire.ARREST_REQUESTS.keys()|{cash_wire.OPTION}

def initial_state():
    return dict(arrest=rules.validate_arrest({}),runtime={},escort=dict(day=0,daily_used=0,active={},completed={}))

def validate_state(value):
    validate_json(value)
    if not isinstance(value,dict)or set(value)!=set(initial_state()):raise ValueError('contract activity schema')
    arrest=rules.validate_arrest(value['arrest'])
    e=value['escort']
    if set(e)!={'day','daily_used','active','completed'}or type(e['day'])is not int or type(e['daily_used'])is not int or min(e['day'],e['daily_used'])<0:
        raise ValueError('escort activity schema')
    if len(e['completed'])>4096:raise ValueError('escort receipt bound')
    if e['daily_used']>4:raise ValueError('escort local daily quota')
    rt=value['runtime']
    if bool(rt)!=bool(arrest['active'])or rt and e['active']:raise ValueError('contract exclusive activity state')
    if rt:
        a=arrest['active']
        if (rt.get('id')!=a['id']or rt.get('owner')!=a['actor']or rt.get('map_id')!=a['scene']['map_id']
            or type(rt.get('scene'))is not str or _scene_generation(rt['scene'])!=a['scene']['generation']
            or type(rt.get('stage'))is not int or not 0<=rt['stage']<=5
            or len(rt.get('progress',[]))!=rt['stage']or rt.get('arrival_policy')!=ARRIVAL_POLICY):
            raise ValueError('owned arrest runtime identity')
        allowed={str(t['rid']):t for stage in a['stages']for t in stage['targets']}
        if set(rt['pools'])-allowed.keys()or set(rt['deaths'])-allowed.keys():raise ValueError('foreign arrest runtime target')
        for rid,p in rt['pools'].items():
            if p.get('generation')!=allowed[rid]['generation']:raise ValueError('stale arrest runtime generation')
            for k in('hp','dingli'):
                pair=p[k]
                if type(pair)is not list or len(pair)!=2 or any(type(n)is not int for n in pair)or not 0<=pair[0]<=pair[1]<2**31:
                    raise ValueError('arrest runtime power bounds')
        if len(rt['receipts'])>512 or len(set(rt['receipts']))!=len(rt['receipts']):raise ValueError('arrest cast receipts')
    if e['active']:
        a=e['active'];r=escort.catalog().route(a['route_key'])
        multiple=a.get('member_multiple',1);cash=a.get('is_cash',False);coupons=a.get('cash_coupons_reward',0)
        if type(multiple)is not int or multiple not in member_benefits.MULTIPLES or type(cash)is not bool:raise ValueError('escort member multiple/cash state')
        if type(coupons)is not int or coupons!=(member_benefits.cash_configuration()['coupons']*multiple if cash else 0):raise ValueError('escort frozen cash coupon reward')
        policy=MEMBER_ESCORT_POLICY if multiple!=1 or cash else ESCORT_POLICY
        if(a.get('policy_id')!=policy or a.get('map_id')!=r['map_id']
            or a.get('reward_bound_silver')!=int(r['original']['mCompleteRewardCargoMoney'])*multiple
            or type(a.get('index'))is not int or not 0<=a['index']<len(r['points'])
            or a.get('visited')!=list(range(1,a['index']+1))or type(a.get('stopped'))is not bool
            or type(a.get('speed'))is not int or not 0<a['speed']<=65535
            or type(a.get('owner'))is not int or ((a['owner']>>48)&15)!=1):
            raise ValueError('owned original escort runtime state')
    return copy.deepcopy(value)

def _scene_generation(scene):return int.from_bytes(hashlib.sha256(scene.encode()).digest()[:4],'big')
def _distance(a,b):return sum((a[i]-b[i])**2 for i in range(3))
def _point(row):return (int(float(row['PosX'])),int(float(row['PosY'])),int(float(row['PosZ'])),int(row.get('AlignedLayer','0')))

class _Combat(WorldMobRuntime):
    """Existing audited hit/shape scheduler, exclusive owned target registry.

    MP, HP and death receipts publish in ONE store commit in accepted()/poll().
    A disk error restores both registry and cast/CD state before raising.
    """
    def __init__(self,owner):
        self.owner=owner;super().__init__(owner.c,owner.terrain,owner.h.emit,catalog=object(),clock=owner.mono,rng=owner.h.rng)
        self.staged_mp=None
    def _entry(self,key,credit_floor=0):return self.entries[key]
    def _charge(self,key,cast,*,packet=None):
        if cast['charged']:return []
        meta=skill_metadata(key[0],self.c.profile);current,maximum=self.staged_mp or self.store.state.powers[1]
        if current<meta['mp_cost']:
            cast['hit']=True;cast['charge_failed']=True;return [build_cast_failure(*key)]
        self.staged_mp=(current-meta['mp_cost'],maximum)
        binding=cd_binding(key[0]);cd=binding['cd_id']if binding else key[0]
        self.cooldowns[cd]=self.clock()+meta['cooldown_ms']/1000;cast['charged']=True;cast.pop('rollback',None)
        packets=[build_unit_powers(self.mall.actor,powers={1:self.staged_mp})]if meta['mp_cost']else[]
        if binding and meta['cooldown_ms']:packets.append(build_skill_cooldown(binding,total_ms=meta['cooldown_ms']))
        return packets
    def atomic(self,method,*args):
        fields=('state','entries','casts','cooldowns','landings','visible','heights','pending','retry_at')
        old={k:copy.deepcopy(getattr(self,k))for k in fields if k not in('casts','landings')};self.staged_mp=None
        old['casts']={}
        for key,cast in self.casts.items():
            old['casts'][key]=copy.deepcopy({k:v for k,v in cast.items()if k!='rollback'})
            rollback=cast.get('rollback')
            if rollback is not None:
                old['casts'][key]['rollback']={k:(v if k in('owner','effect')else copy.deepcopy(v))for k,v in rollback.items()}
        # Feique owner objects must retain identity, not a deepcopy of Skills.
        old['landings']={k:dict(v)for k,v in self.landings.items()}
        try:
            from native_entry_owned_authority import owned_entry_atomic_rollback
            with owned_entry_atomic_rollback(self.c):
                packets=method(*args)
                changed=self.state!=old['state'] or self.staged_mp is not None
                if changed:self.owner._persist_combat(self)
                return packets
        except Exception:
            for cast in self.casts.values():self._restore_failed_feique(cast)
            for k,v in old.items():setattr(self,k,v)
            raise
        finally:self.staged_mp=None

class Contracts:
    def __init__(self,host,*,terrain=None,monotonic=time.monotonic,regions=None):
        self.h=host;self.c=host.c;self.mono=monotonic
        self.terrain=terrain or getattr(getattr(self.c,'world_mobs',None),'terrain',None)
        self.regions=regions;self.pending=None;self.combat=_Combat(self);self.escort_visual={};self.last_tick=self.mono()
        self._session=uuid.uuid4().hex;self.cast_requests={}
        self.cash_choices={}
    @property
    def state(self):return validate_state(self.h.state['activities'].get('contracts',initial_state()))
    def _identity(self,activity):
        validate_state(activity);new=copy.deepcopy(self.h.state);new['activities']['contracts']=copy.deepcopy(activity);return new
    def _save(self,activity):
        proposed=copy.deepcopy(self.h.mall.store.state);proposed.identity=self._identity(activity)
        self.h.mall.store._commit(proposed);self.h.mall._restore()
    def _public(self):
        self.h._ready()
        if self.c.instance_id or self.h.mall.store.state.travel.get('instance'):raise ValueError('contract requires a public map')
        if not self.terrain:raise ValueError('contract terrain bridge unavailable')
        sample=self.terrain.player_sample(self.c.npcs.scene,self.h.mall.actor,self.c.travel.location['map_id'])
        if not sample:raise ValueError('contract requires current native actor sample')
        return sample
    def _has_identity(self,iid):
        return any(r['identity_id']==iid and r['identity_state']==2 for r in self.h.state['core']['identities'])
    def _scene(self):
        return dict(map_id=self.c.travel.location['map_id'],instance_id=0,generation=_scene_generation(self.c.npcs.scene))
    def _context(self,*,service=None):
        self._public();now=int(self.h.clock())
        return dict(actor=self.h.mall.actor,level=self.h.role['level'],now=now,day=(now+28800)//86400,
            alive=True,identity_unlocked=self._has_identity(4),scene=self._scene(),
            service_npc_verified=service is not None,service_npc_id=service,
            vitality_current=advance(self.h.state['vitality'],now,self.h.schedule)['current'])
    def _service(self,template_id,rid=None):
        candidates=[rid]if rid else sorted(self.c.npcs.by_actor)
        for actor in candidates:
            p=self.c.npcs.interaction_point(actor)
            if p and p['template_id']==template_id:return p
        raise ValueError('actual original contract publisher must be visible within native talk distance')
    def _scope(self):return self.state['runtime'].get('id')or self.state['escort']['active'].get('id')or 'none'
    def _commit(self,activity,op,command,inner,*,cost=0,grants=(),materials=(),wallet=None,response=(),practice_type=None,practice_spend=0,cash_coupons=0):
        new=self._identity(activity);packets=list(response)
        if cash_coupons:
            progress=member_benefits.state(new);progress['cash_coupons']+=cash_coupons
            member_benefits.validate(progress);new['activities']['member_benefits']=progress
            packets.append(cash_wire.balance(progress['cash_coupons']))
            packets.append(build_system_chat('现金镖完成：获得'+str(cash_coupons)+'个本地现金镖券，累计'+str(progress['cash_coupons'])+'个。',server_time=int(self.h.clock())))
        if practice_type is not None:
            gongli=getattr(self.c,'profile',{}).get('_ratings',{}).get('gongli',0)
            q=practice.quote_play(new['activities']['practice'],new['core'],practice_type,practice_spend,int(self.h.clock()),gongli)
            new['activities']['practice']=q['practice_after'];new['core']=q['core_after'];packets+=q['packets']
        return self.h._commit(op,command,inner,self.h._plan(new,vitality_cost=cost,grants=list(grants),
            template_costs=list(materials),wallet_grants=wallet or{},response=packets))
    def _same_context(self,job):
        try:sample=self._public()
        except ValueError:return False
        return(job['owner']==self.h.mall.actor and job['scene']==self.c.npcs.scene and job['map_id']==self.c.travel.location['map_id']
            and ('layer'not in job or job['layer']==sample['position'][3]))
    def _start_pending(self,job,points):
        treasure=getattr(self.h,'treasure',None)
        if getattr(treasure,'pending',None)or self.h.state['activities'].get('treasure',{}).get('active'):
            raise ValueError('owned treasure encounter or navigation is active')
        if self.pending:
            if self.pending['inner']==job['inner']and self.pending['kind']==job['kind']:return []
            raise ValueError('contract navigation preflight already pending')
        if self.state['arrest']['active']or self.state['escort']['active']:raise ValueError('one owned contract at a time')
        job.update(owner=self.h.mall.actor,scene=self.c.npcs.scene,map_id=self.c.travel.location['map_id'],
            layer=self._public()['position'][3],deadline=self.mono()+30,points=points,heights={},offset=0,token=None)
        self.pending=job
        try:self._request_preflight()
        except Exception:self.pending=None;raise
        return []
    def _request_preflight(self):
        j=self.pending;batch=j['points'][j['offset']:j['offset']+32]
        sample=self._public()
        j['token']=self.terrain.request(j['scene'],j['owner'],j['map_id'],batch,sample['position'][2])
        if not j['token']:raise ValueError('contract navigation request unavailable')
    def _prepare_arrest(self,command,inner):
        ctx=self._context();opts=rules.catalog().options(ctx['scene']['map_id'],ctx['level'])
        self._service(opts['service_npc_id']);ctx.update(service_npc_verified=True,service_npc_id=opts['service_npc_id'])
        if command['arrest_type']!=opts['arrest_type']:raise ValueError('original arrest tier required')
        ctx['member_multiple']=self.c.membership.action_multiple(command['multiplier'])
        if not ctx['identity_unlocked']:raise ValueError('捕快 identity required')
        selection=[];points=[];definitions={};cid=uuid.uuid4().hex
        sample=self._public();layer=sample['position'][3]
        for station in opts['stations']:
            row=station['choices'][self.h.rng.randrange(len(station['choices']))]
            enemy=opts['enemy_rows'][self.h.rng.randrange(len(opts['enemy_rows']))]
            selection.append(dict(plane_row_id=int(row['nId']),enemy_row_id=int(enemy['nId'])))
            ids=[int(v)for k in('nEnemyBossId','nEnemyId')for v in enemy.get(k,'').split(';')if v]
            for i,nid in enumerate(ids):
                # Explicit local small formation around the original station;
                # every point is individually grounded BEFORE charging.
                angle=i*2*math.pi/len(ids);key=f"{station['index']}:{i}"
                definitions[key]=npcs.compose(nid,ctx['level'],opts['tier'])
                points.append(dict(key=key,x=int(row['nPosX'])+round(120*math.cos(angle)),
                    y=int(row['nPosY'])+round(120*math.sin(angle)),layer=layer))
        return self._start_pending(dict(kind='arrest',id=cid,command=command,inner=inner,selection=selection,
            context=ctx,definitions=definitions,opts=opts),points)
    def _build_arrest(self,j):
        ctx=self._context(service=j['opts']['service_npc_id']);self._service(j['opts']['service_npc_id'])
        ctx['member_multiple']=self.c.membership.action_multiple(j['command']['multiplier'])
        if ctx['scene']!=j['context']['scene']:raise ValueError('arrest preflight scene changed')
        def build(blueprint,context):
            stages=[]
            for stage in blueprint['stages']:
                targets=[]
                for point in j['points']:
                    if int(point['key'].split(':')[0])!=stage['index']:continue
                    key=point['key'];d=j['definitions'][key];rid=actor_id(j['scene'],j['map_id'],j['id']+':'+key,1)
                    targets.append(dict(rid=rid,generation=1,spawn_token=j['id']+':'+key,npc_id=d['npc_id'],
                        owner=j['owner'],contract_id=j['id'],resource_verified=True,resource_sha256=d['source']['npc_property_sha256']))
                    # Build the actual original spawn codec now, before debit.
                    self._spawn(d,rid,point,j['heights'][key],int(key.split(':')[0])*100+int(key.split(':')[1]))
                stages.append(dict(index=stage['index'],plane_row_id=stage['plane_row_id'],play_type='APT_BATTLE',navigation_verified=True,targets=targets))
            return dict(verified=True,source_id=npcs.COMPOSITION_POLICY,scene=context['scene'],stages=stages)
        q=rules.quote_arrest_start(self.state['arrest'],j['command'],ctx,contract_id=j['id'],selection=j['selection'],build_scene=build)
        activity=self.state;activity['arrest']=q['state_after']
        activity['runtime']=dict(id=j['id'],owner=j['owner'],session=self._session,scene=j['scene'],map_id=j['map_id'],
            layer=j['layer'],stage=0,progress=[],pools={},deaths={},receipts=[],arrival_policy=ARRIVAL_POLICY)
        result=self._commit(activity,'arrest_start',j['command'],j['inner'],cost=q['vitality_cost'],response=[wire.arrest_scalar(0x5160,0)])
        self._arrest_plan=j
        self.h.emit('identity_arrest_started',policy=rules.POLICY_ID,npc_policy=npcs.COMPOSITION_POLICY,
            official_formula_recovered=False,arrival_policy=ARRIVAL_POLICY,contract=j['id'])
        return result
    def _spawn(self,d,rid,point,ground,instance):
        return spawn_feedback(NpcSpawn(rid,d['npc_id'],point['x'],point['y'],ground['wire_z'],layer=point['layer'],
            name=d['name'],level=d['level'],instance_id=instance,hp=(d['hp'],d['hp']),camp=d['camp'],nature=d['nature']),
            dingli=(int(d['attributes'].get('nMAX_DINGLI',0)),)*2)
    def _enter_stage(self,index):
        a=self.state;active=a['arrest']['active'];stage=active['stages'][index-1];j=self._arrest_plan;rt=a['runtime']
        now=int(self.h.clock());progress=dict(index=index,play_type='APT_BATTLE',entered_at=now,completed_at=0,targets=[],
            arrival_policy=ARRIVAL_POLICY,station_row_id=stage['plane_row_id'],arrival_radius=rules.catalog().config('ACT_PLANE_ENTER_DISTANCE'),
            server_position_verified=True)
        rt['progress'].append(progress);rt['stage']=index
        packets=self._commit(a,'arrest_enter_'+str(index),{'id':active['id'],'stage':index},(active['id']+':enter:'+str(index)).encode())
        leaves=[build_npc_leave(rid)for rid in self.combat.visible];self.combat.reset();c=self.combat
        c.scene=j['scene'];c.map_id=j['map_id'];c.resource={'kind':'owned-original-arrest'}
        c.state=dict(map_id=c.map_id,scene=c.scene,owner=self.h.mall.actor,mobs={},receipts=[],deaths=[])
        for t in stage['targets']:
            key=t['spawn_token'].split(':',1)[1];point=next(p for p in j['points']if p['key']==key);d=j['definitions'][key];ground=j['heights'][key]
            e=dict(point_id=key,generation=1,actor=t['rid'],hp=(d['hp'],d['hp']),dingli=(int(d['attributes'].get('nMAX_DINGLI',0)),)*2,
                alive=True,dead_at=None,respawn_at=None)
            c.entries[key]=e;c.points[key]=dict(point,point_id=index*100+int(key.split(':')[1]),template_id=d['npc_id'],
                definition_key=key,heading_radians=0.,respawn_seconds=None)
            c.definitions[key]=dict(d,native_verified=True,original_definition=dict(attributes=d['attributes']),attributes=d['attributes'])
            c.heights[key]=ground
        packets+=leaves+self._stage_info(stage)
        # Original camp preserved; own local hostile relationship only.
        from camp_protocol import build_camp_info
        values=[0]*256;flags=bytearray(32)
        for d in c.definitions.values():
            camp=d['camp'];values[camp]=-1200;flags[camp//8]|=1<<(camp%8)
        packets.append(build_camp_info(values,bytes(flags),required_camp_ids=range(256)))
        packets+=c.atomic(c.poll_replies);return packets
    def _stage_info(self,stage):
        a=self.state['arrest']['active']
        return [wire.arrest_battle_plane_info(group_type=0,arrest_type=a['arrest_type'],round_number=stage['index'],
            map_id=a['source_map_id'],map_region_id=stage['map_region_id'],x=stage['x'],y=stage['y'],
            random_npc=[0,0,0],states=[0]*5)]
    def _persist_combat(self,c):
        a=self.state;rt=a['runtime']
        if not rt or rt['id']!=self._scope():raise ValueError('contract combat owner changed')
        progress=rt['progress'][-1]
        for mob in c.state['mobs'].values():
            rid=str(mob['actor']);rt['pools'][rid]=dict(hp=list(mob['hp']),dingli=list(mob['dingli']),generation=mob['generation'])
            if not mob['alive']:
                token=f"{c.scene}:{mob['actor']}:{mob['generation']}";rt['deaths'][rid]=token
        rt['receipts']=list(c.state['receipts'])[-512:]
        stage=a['arrest']['active']['stages'][rt['stage']-1]
        if all(str(t['rid'])in rt['deaths']for t in stage['targets']):
            progress['completed_at']=int(self.h.clock());progress['targets']=[dict(t,dead=True,death_receipt=rt['deaths'][str(t['rid'])])for t in stage['targets']]
        proposed=copy.deepcopy(self.h.mall.store.state);proposed.identity=self._identity(a)
        if c.staged_mp is not None:proposed.powers[1]=c.staged_mp
        self.h.mall.store._commit(proposed);self.h.mall._restore()
    def _finish_arrest(self):
        ctx=self._context();a=self.state
        proof=lambda active,context:dict(verified=True,contract_id=active['id'],actor=active['actor'],scene=active['scene'],stages=copy.deepcopy(a['runtime']['progress']))
        q=rules.quote_arrest_finish(a['arrest'],ctx,verify_progress=proof);a['arrest']=q['state_after'];a['runtime']={}
        bindings=json.loads((HERE/'contract_reward_items.json').read_text('utf8'))['items']
        grants=[dict(g,flags=bindings[str(g['template_id'])]['acquisition_flags'])for g in q['grants']]
        cid=q['contract_id'];packets=self._commit(a,'arrest_finish',{'id':cid},cid.encode(),grants=grants,
            response=[wire.arrest_scalar(0x516c,0)],practice_type=6,practice_spend=800*q['member_multiple'])
        packets+=[build_npc_leave(rid)for rid in self.combat.visible];self.combat.reset();return packets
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
        req=decode_cast_request(inner);key=(req['spell_id'],req['request_flow'])
        # A cached15F from an earlier station may not authorize a fresh target.
        # Keep the entry-flow lease across per-stage combat registry resets.
        if key in self.cast_requests and key not in self.combat.casts:return []
        digest=hashlib.sha256(inner).hexdigest()
        if key in self.cast_requests and self.cast_requests[key]!=digest:return []
        result=self.combat.preflight(mid,inner)
        if result is None:
            self.cast_requests[key]=digest
            while len(self.cast_requests)>4096:del self.cast_requests[next(iter(self.cast_requests))]
        return result
    def accepted(self,packets):return self.combat.atomic(self.combat.accepted,packets)
    def owns_feedback(self,packet):
        """Delayed15F routing hint; actual caster/skill gates still in accepted."""
        if int.from_bytes(packet[4:8],'big')!=0x15f:return False
        try:info=accepted_identity(packet)
        except ValueError:return False
        return info['caster']==self.h.mall.actor and any(key[1]==info['request_flow']for key in self.combat.casts)
    def _escort_route(self,command):
        if not self._has_identity(8):raise ValueError('镖师 identity required')
        self._public();p=self.c.npcs.interaction_point(command['npc'])
        if not p:raise ValueError('actual original escort publisher interaction required')
        rows=[r for r in escort.catalog().options(self.c.travel.location['map_id'],self.h.role['level'])
            if r['npc_id']==p['template_id']and r['path_id']==command['path_id']and r['dart_id']==command['dart_id']]
        if len(rows)!=1:raise ValueError('original escort route missing or ambiguous')
        r=rows[0];raw=r['original']
        if raw.get('mIdentityDaily')or not raw.get('mCostItem')or int(raw.get('mCompleteRewardCargoMoney','0'))<=0:
            raise ValueError('ordinary paid original escort required')
        if command['cash_upgrade']not in(0,1):raise ValueError('escort cash upgrade option')
        self.c.membership.action_multiple(command['multiplier'])
        return r
    def _prepare_escort(self,command,inner):
        r=self._escort_route(command);state=self.state;e=state['escort'];day=(int(self.h.clock())+28800)//86400
        if day<e['day']or day==e['day']and e['daily_used']>=4:raise ValueError('local escort daily four-route limit')
        raw=r['original'];cart_id=int(raw['mDartNpcId']);rows=json.loads((HERE/'escort_cart_sources.json').read_text('utf8'))['rows']
        cart=next(x for x in rows if x['id']==cart_id);attr=cart['attributes'];attached=attr.get('AttachNpcIDName')or attr.get('AttachNpcID')
        # Attachment is matched by original symbol, never adjacent template ID.
        wagon=next((x for x in rows if x['attributes']['dwNpcIDName']==attached),None)
        speed=int(attr.get('nPatrolSpeed','0'))or int(attr.get('nSpeed','0'))
        if speed<=0:raise ValueError('original escort cart speed unavailable')
        points=[dict(key=str(i),x=_point(p)[0],y=_point(p)[1],layer=_point(p)[3])for i,p in enumerate(r['points'])]
        return self._start_pending(dict(kind='escort',id=uuid.uuid4().hex,command=command,inner=inner,route=r,
            cart=cart,wagon=wagon,speed=speed),points)
    def _cart_packets(self,j,point,ground):
        out=[];cart_rid=actor_id(j['scene'],j['map_id'],j['id']+':cart',1)
        for label,resource in(('cart',j['cart']),('wagon',j['wagon'])):
            if resource is None:continue
            a=resource['attributes'];rid=cart_rid if label=='cart'else actor_id(j['scene'],j['map_id'],j['id']+':wagon',1)
            out+=spawn_feedback(NpcSpawn(rid,resource['id'],point['x'],point['y'],ground['wire_z'],layer=point['layer'],
                name=a['szName'],level=int(a['nLevel']),hp=(int(a['nMAX_HP']),)*2,camp=int(a.get('dwGang','10')),nature=int(a.get('dwAttitude','5'))))
        return out
    def _build_escort(self,j):
        r=self._escort_route(j['command']);a=self.state;e=a['escort'];day=(int(self.h.clock())+28800)//86400
        if day!=e['day']:e.update(day=day,daily_used=0)
        if e['daily_used']>=4:raise ValueError('local escort daily four-route limit')
        multiple=j['command']['multiplier']
        enabled=self.cash_choices.get(r['key'],True)
        cash=bool(j['command']['cash_upgrade'])or enabled and member_benefits.cash_upgrade(self.c.membership.grade(),self.h.rng)
        cash_config=member_benefits.cash_configuration()if cash else None
        first=j['points'][0];packets=self._cart_packets(j,first,j['heights']['0'])
        # Free start cannot occur if the paid flag, vitality, response or full
        # navigation preflight cannot commit. Everything is saved first.
        cid=j['id'];rid=actor_id(j['scene'],j['map_id'],cid+':cart',1)
        e['active']=dict(id=cid,owner=j['owner'],session=self._session,scene=j['scene'],map_id=j['map_id'],route_key=r['key'],
            index=0,visited=[],cart_rid=rid,session_id=int(cid[:15],16),stopped=False,started=int(self.h.clock()),last_moved=int(self.h.clock()),
            layer=j['layer'],policy_id=MEMBER_ESCORT_POLICY if multiple!=1 or cash else ESCORT_POLICY,speed=j['speed'],not_before=0,
            reward_bound_silver=int(r['original']['mCompleteRewardCargoMoney'])*multiple,
            member_multiple=multiple,is_cash=cash,cash_coupons_reward=cash_config['coupons']*multiple if cash else 0)
        e['daily_used']+=1;self._escort_plan=j
        sync=self._escort_sync(e['active'],r)
        materials=[dict(template_id=int(r['original']['mCostItem']),count=int(r['original']['mCostItemCount'])*multiple)]
        if j['command']['cash_upgrade']:materials.append(dict(template_id=cash_config['upgrade_item'],count=cash_config['upgrade_item_count']))
        if cash:packets.append(build_system_chat('本次镖车已升级为现金镖；完成后可获得'+str(e['active']['cash_coupons_reward'])+'个本地现金镖券。',server_time=int(self.h.clock())))
        result=self._commit(a,'escort_start',j['command'],j['inner'],cost=400*multiple,
            materials=materials,
            response=[wire.escort_result(0x4903),sync])
        self.escort_visual=dict(position=(first['x'],first['y'],j['heights']['0']['wire_z'],first['layer']),
            physical=(first['x'],first['y'],j['heights']['0']['physical_z']),rids=[rid]+([actor_id(j['scene'],j['map_id'],cid+':wagon',1)]if j['wagon']else[]))
        self.last_tick=self.mono();return result+packets
    def _escort_sync(self,a,r):
        # Native status/type enum not fully recovered: zero is the audited
        # optional/default representation, not a claim about native state1.
        return wire.escort_sync(dict(session_id=a['session_id'],cart_rid=a['cart_rid'],dart_type=0,map_id=a['map_id'],
            npc_id=r['npc_id'],path_id=r['path_id'],dart_id=r['dart_id'],status=0,mult_num=a.get('member_multiple',1),
            is_cash=int(a.get('is_cash',False)),cash_upgrade_id=member_benefits.cash_configuration()['upgrade_id']if a.get('is_cash',False)else 0,
            cash_value=a.get('cash_coupons_reward',0)))
    def _poll_escort(self):
        a=self.state;e=a['escort']['active']
        if not e:return []
        j=self._escort_plan;r=j['route'];sample=self._public();pos=sample['physical_position'];layer=sample['position'][3]
        v=self.escort_visual;now=self.mono();elapsed=min(1.,max(0.,now-self.last_tick));self.last_tick=now
        if e['stopped']or int(self.h.clock())<e.get('not_before',0)or layer!=v['position'][3]or _distance(pos,v['physical'])>2500**2:return []
        index=e['index'];p=j['points'][index];ground=j['heights'][str(index)];target=(p['x'],p['y'],ground['physical_z'])
        distance=math.sqrt(_distance(v['physical'],target));step=min(distance,e['speed']*elapsed)
        after=tuple(round(v['physical'][i]+(target[i]-v['physical'][i])*step/distance)for i in range(3))if distance else target
        factor=ground.get('z_factor',1);wirepos=(after[0],after[1],round(after[2]/factor),p['layer'])
        packets=[]
        if wirepos!=v['position']:
            direction=math.atan2(after[1]-v['physical'][1],after[0]-v['physical'][0])
            packets=[build_npc_move(rid,v['position'],wirepos,direction,speed=e['speed'])for rid in v['rids']]
        if step>=distance and (pos[0]-p['x'])**2+(pos[1]-p['y'])**2<int(r['points'][index]['LRange'])**2:
            e['visited'].append(index+1);e['last_moved']=int(self.h.clock());e['index']+=1
            # Authored points use only StayProb100 when StayTime is nonzero.
            # Interpreting its tiny0/2 values as seconds is explicit local timing.
            e['not_before']=int(self.h.clock())+int(r['points'][index]['StayTime'])
            if e['index']==len(r['points']):
                cid=e['id'];reward=e['reward_bound_silver'];a['escort']['completed'][cid]=int(self.h.clock());a['escort']['active']={}
                result=self._commit(a,'escort_finish',{'id':cid},cid.encode(),wallet={'bound_silver':reward},
                    response=[wire.escort_result(0x4906)],practice_type=2,practice_spend=400*e.get('member_multiple',1),cash_coupons=e.get('cash_coupons_reward',0))
                result+=[build_npc_leave(rid)for rid in v['rids']];self.escort_visual={};return result
            self._save(a)
        # Only install local movement after any durable progress save succeeds.
        v.update(position=wirepos,physical=after);return packets
    def _poll_preflight(self):
        j=self.pending
        if not self._same_context(j)or self.mono()>j['deadline']:
            self.pending=None
            return [wire.arrest_scalar(0x5160,-1)]if j['kind']=='arrest'else[wire.escort_result(0x4903,-1)]
        answer=self.terrain.take(j['token'])
        if answer is None:return []
        wanted=j['points'][j['offset']:j['offset']+32];rows=answer.get('points',[])
        if(answer.get('scene')!=j['scene']or answer.get('actor',str(j['owner']))!=str(j['owner'])or answer.get('map_id',j['map_id'])!=j['map_id']
            or len(rows)!=len(wanted)or {r.get('key')for r in rows}!={p['key']for p in wanted}or not all(r.get('ok')is True for r in rows)):
            self.pending=None;raise ValueError('contract navigation preflight failed; no fee charged')
        for row in rows:
            if(type(row.get('wire_z'))is not int or type(row.get('physical_z'))not in(int,float)
                or not math.isfinite(row['physical_z'])):raise ValueError('contract native height missing')
            j['heights'][row['key']]=row
        j['offset']+=len(wanted)
        if j['offset']<len(j['points']):self._request_preflight();return []
        try:return self._build_arrest(j)if j['kind']=='arrest'else self._build_escort(j)
        finally:self.pending=None
    def poll_replies(self):
        packets=[]
        if self.pending:
            kind=self.pending['kind']
            try:packets+=self._poll_preflight()
            except ValueError as error:
                self.h.emit('identity_contract_preflight_rejected',reason=str(error));self.pending=None
                packets.append(wire.arrest_scalar(0x5160,-1)if kind=='arrest'else wire.escort_result(0x4903,-1))
        a=self.state;rt=a['runtime'];e=a['escort']['active']
        active=rt or e
        if not active:return packets
        if active.get('session')!=self._session or not self._same_context(active):return packets+self.close()
        if e:return packets+self._poll_escort()
        stage=rt['stage']
        if stage and rt['progress'][-1]['completed_at']:
            if stage==5:return packets+self._finish_arrest()
        elif stage:
            return packets+self.combat.atomic(self.combat.poll_replies)
        target=a['arrest']['active']['stages'][stage];sample=self._public();pos=sample['physical_position']
        if (pos[0]-target['x'])**2+(pos[1]-target['y'])**2<=rules.catalog().config('ACT_PLANE_ENTER_DISTANCE')**2:
            return packets+self._enter_stage(stage+1)
        return packets+self._stage_info(target)if self.mono()-getattr(self,'last_info',-1e20)>2 and self._mark_info()else packets
    def _mark_info(self):self.last_info=self.mono();return True
    def close(self):
        self.pending=None;a=self.state;changed=bool(a['arrest']['active']or a['escort']['active']);packets=[]
        if changed:
            if a['arrest']['active']:
                a['arrest']['active']={};a['arrest']['revision']+=1;a['runtime']={}
            a['escort']['active']={}
            try:self._save(a)
            except PurchaseError as error:
                if str(error)!=STALE_STORE_CONFLICT:raise
        packets+=[build_npc_leave(rid)for rid in sorted(self.combat.visible)];self.combat.reset()
        packets+=[build_npc_leave(rid)for rid in self.escort_visual.get('rids',[])];self.escort_visual={};return packets
    def handle_request(self,mid,inner):
        if mid not in REQUESTS:return None
        try:
            command=cash_wire.decode(mid,inner,self.h.mall.actor)if mid==cash_wire.OPTION else wire.decode_request(mid,inner,self.h.mall.actor)
            self.h._ready()
            self.h.mall.store.assert_current_save()
            if mid==cash_wire.OPTION:
                route=self._escort_route(dict(command,multiplier=1,cash_upgrade=0))
                if self.pending or self.state['escort']['active']:raise ValueError('接镖后不可更改现金镖参与选择')
                if command['enabled']and not self.c.membership.grade():raise ValueError('现金镖自动升级需要天涯会员')
                self.cash_choices[route['key']]=bool(command['enabled'])
                return[cash_wire.option_result(self.h.mall.actor,command['enabled'])]
            if mid==0x516d:
                state=self.state['arrest'];day=(int(self.h.clock())+28800)//86400
                return [wire.arrest_scalar(0x516e,max(0,4-(state['daily_used']if day==state['day']else 0)))]
            if mid==0x5161:
                ctx=self._context();opts=rules.catalog().options(ctx['scene']['map_id'],ctx['level']);self._service(opts['service_npc_id'])
                if command['arrest_type']!=opts['arrest_type']or not ctx['identity_unlocked']:raise ValueError('original arrest tier/identity gate')
                a=self.state['arrest'];remaining=ctx['day']!=a['day']or a['daily_used']<4
                return [wire.arrest_member_check(0,[dict(actor=ctx['actor'],remain_times=int(remaining),in_cd=0,have_item=1,actor_state=1)])]
            if mid in wire.ESCORT_START|{0x515f}:
                op='arrest_start'if mid==0x515f else'escort_start';previous=self.h.tx.previous(op,command,inner)
                if previous is not None:
                    if mid in wire.ESCORT_START:
                        previous=[packet for packet in previous if int.from_bytes(packet[4:8],'big')!=0x490a]
                        active=self.state['escort']['active']
                        previous.append(self._escort_sync(active,escort.catalog().route(active['route_key']))if active else wire.escort_result(0x4906))
                    return [*previous,*self.h.mall.snapshot_packets(),self.h.vitality_packet()]
                return self._prepare_arrest(command,inner)if mid==0x515f else self._prepare_escort(command,inner)
            if mid in(0x5163,0x5166):
                # Local public-stage approach replaces unavailable private-plane
                # orchestration. These bytes never mark a stage completed.
                return [wire.arrest_scalar(0x5164 if mid==0x5163 else 0x5167,0)]if self.state['arrest']['active']else[]
            if mid in wire.ESCORT_CONTROL:
                a=self.state;e=a['escort']['active']
                if not e or e['session_id']!=command['session_id']:raise ValueError('owned active escort session required')
                if mid==0x48fc:return self.close()+[wire.escort_result(0x4907)]
                e['stopped']=mid==0x48fd;self._save(a)
                return [wire.escort_result(0x4908 if e['stopped']else 0x4909)]
            raise ValueError('contract native member-check flow not restored')
        except ValueError as error:
            self.h.emit('identity_contract_rejected',mid=mid,reason=str(error))
            if mid==cash_wire.OPTION:return[cash_wire.option_result(self.h.mall.actor,0,-120008),build_system_chat(str(error),server_time=int(self.h.clock()))]
            if mid in wire.ESCORT_START:return [wire.escort_result(0x4903,-1)]
            if mid==0x515f:return [wire.arrest_scalar(0x5160,-1)]
            if mid==0x5161:return [wire.arrest_member_check(-1,[])]
            return []

    @staticmethod
    def create_encounter_runtime(owner):
        """New helper: owner supplies h,c,terrain,mono,_persist_combat(runtime).

        Reuses the same atomic combat/landing engine in a separate owned
        registry. Caller must provide exclusive Coordinator routing.
        """
        return _Combat(owner)

    @staticmethod
    def prepare_treasure_encounters(*,scene,map_id,owner,encounter_id,rows,heights):
        """Pure bounded dynamic spawn preflight; no registry/store mutation.

        rows contain key,definition (materialized original attributes), x,y,
        layer. Every point needs an existing trusted native terrain answer.
        All original spawn packets are built before a parent fee can commit.
        """
        if not isinstance(rows,list)or not 1<=len(rows)<=32 or len({r['key']for r in rows})!=len(rows):raise ValueError('owned encounter count')
        plan=dict(scene=scene,map_id=map_id,owner=owner,id=encounter_id,rows=[],packets=[])
        for index,row in enumerate(rows):
            key=row['key'];d=row['definition'];ground=heights.get(key)
            if(not ground or ground.get('ok')is not True or type(ground.get('wire_z'))is not int
                or type(ground.get('physical_z'))not in(int,float)or not math.isfinite(ground['physical_z'])):
                raise ValueError('owned encounter actual grounded point required')
            if d.get('resource_verified')is not True or d.get('hp',0)<=0 or d['attributes'].get('nTmplID')not in(0,'0'):
                raise ValueError('owned encounter materialized original definition required')
            rid=actor_id(scene,map_id,encounter_id+':'+key,1);p=dict(key=key,x=row['x'],y=row['y'],layer=row['layer'])
            packets=spawn_feedback(NpcSpawn(rid,d['npc_id'],p['x'],p['y'],ground['wire_z'],layer=p['layer'],
                name=d['name'],level=d['level'],instance_id=index+1,hp=(d['hp'],)*2,camp=d['camp'],nature=d['nature']),
                dingli=(int(d['attributes'].get('nMAX_DINGLI',0)),)*2)
            plan['rows'].append(dict(key=key,point=p,ground=copy.deepcopy(ground),definition=copy.deepcopy(d),actor=rid,index=index+1,generation=1))
            plan['packets']+=packets
        return plan

    @staticmethod
    def activate_treasure_encounters(combat,plan):
        """New helper installs a previously preflighted, committed encounter."""
        combat.reset();combat.scene=plan['scene'];combat.map_id=plan['map_id'];combat.resource={'kind':'owned-original-treasure'}
        combat.state=dict(map_id=plan['map_id'],scene=plan['scene'],owner=plan['owner'],mobs={},receipts=[],deaths=[])
        for r in plan['rows']:
            key=r['key'];d=r['definition'];p=r['point'];ground=r['ground'];rid=r['actor']
            e=dict(point_id=key,generation=r['generation'],actor=rid,hp=(d['hp'],)*2,dingli=(int(d['attributes'].get('nMAX_DINGLI',0)),)*2,
                alive=True,dead_at=None,respawn_at=None)
            combat.entries[key]=e;combat.points[key]=dict(p,point_id=r['index'],template_id=d['npc_id'],definition_key=key,heading_radians=0.,respawn_seconds=None)
            combat.definitions[key]=dict(d,native_verified=True,original_definition=dict(attributes=d['attributes']),attributes=d['attributes'])
            combat.heights[key]=ground
        # Visibility remains governed by the inherited actual actor sample;
        # poll builds its same audited58D/DA3 packets and durable HP snapshot.
        from camp_protocol import build_camp_info
        values=[0]*256;flags=bytearray(32)
        public=getattr(combat.c,'world_mobs',None)
        active=getattr(public,'active',None)
        if callable(active)and getattr(public,'scene',None)==plan['scene']and active():
            for definition in getattr(public,'definitions',{}).values():
                camp=definition['camp'];values[camp]=-1200;flags[camp//8]|=1<<(camp%8)
        for r in plan['rows']:
            camp=r['definition']['camp'];values[camp]=-1200;flags[camp//8]|=1<<(camp%8)
        return [build_camp_info(values,bytes(flags),required_camp_ids=range(256))]
