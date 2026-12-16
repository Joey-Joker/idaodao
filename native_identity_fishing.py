"""Owned fishing transport adapter; explicit local public-area reconstruction.

Original refresh counts, finite fish counts and exhaustion-to-refill seconds are
retained. Initial selection/location within configured AreaCfg is local policy.
Quest scripts and private planes are not silently accepted. Target XY is native
type2 signed integer data; actor Z is an explicit area-proxy, not a water query.
"""
import copy,hashlib,json,struct,uuid
from identity_fishing_runtime import FishingRuntime,FishingRuleError,initial_state,ACTIVE
from fashion_pet_fishing import assisting
import identity_fishing_protocol as wire
import identity_practice as practice
from vitality_state import advance
from skill_protocol import decode_cast_request,build_cast_visual_probe
from skill_support import build_cast_failure
import identity_tools
from native_purchase_store import PurchaseError

class Fishing:
    def __init__(self,host):
        self.h=host;self.c=host.c;self.runtime=FishingRuntime(host.rng.randrange)
    @property
    def state(self):return self.h.state['activities'].get('fishing',initial_state())
    def _location(self):
        if not self.c.scene_ready or self.c.instance_id or self.h.mall.store.state.travel.get('instance'):raise FishingRuleError('offline_fishing_public_loaded_map_required')
        movement=self.c.movement
        if movement is None or not movement.sampled:raise FishingRuleError('offline_fishing_actual_actor_position_required')
        return self.c.travel.location['map_id'],tuple(movement.position[:3])
    def _tools(self):
        worn=self.h.mall.store.state.equipped
        rod=next((i for i in worn if i.container==7 and i.position==4),None)
        bait=next((i for i in worn if i.container==7 and i.position==6),None)
        if rod is None:raise FishingRuleError('original_fishing_rod_not_equipped')
        role=dict(self.h.role,core=self.h.state['core'])
        now=self.h.mall.store.wall_clock()
        identity_tools.require_eligible(rod.template_id,4,role,item=rod,now=now)
        if bait:identity_tools.require_eligible(bait.template_id,6,role,item=bait,now=now)
        if bait and identity_tools.policies()[bait.template_id].use_count and bait.use_count<=0:raise FishingRuleError('鱼饵已用完')
        return rod.template_id,bait.template_id if bait else 0
    def _water(self,identity,map_id,now):
        maps=identity['activities'].setdefault('fishing_waters',{})
        water=maps.setdefault(str(map_id),{'groups':[]})
        configured={r['refresh_id']:r for r in self.runtime.g.fishing_refreshes(map_id)
                    if r['geometry_complete'] and not r['raw'].get('szShowConditionScript')}
        def pick(refresh,serial,slot):
            ids=refresh['region_ids']
            digest=hashlib.sha256(f"{self.h.mall.actor}:{map_id}:{refresh['refresh_id']}:{serial}:{slot}".encode()).digest()
            return ids[int.from_bytes(digest[:8],'big')%len(ids)]
        if not water['groups']:
            for rid,r in sorted(configured.items()):
                raw=r['raw'];lo,hi=int(raw['nRefreshMin']),int(raw['nRefreshMax'])
                if not 0<=lo<=hi<=20:raise FishingRuleError('original_fishing_refresh_count')
                count=lo+int.from_bytes(hashlib.sha256(f'{self.h.mall.actor}:{map_id}:{rid}:count'.encode()).digest()[:8],'big')%(hi-lo+1)
                for slot in range(count):water['groups'].append(dict(refresh_id=rid,slot=slot,region_id=pick(r,0,slot),remaining=int(raw['nFishCount']),refill_at=0,serial=0))
        for group in water['groups']:
            r=configured.get(group['refresh_id'])
            if r is None:raise FishingRuleError('fishing_saved_refresh_resource_changed')
            if group['remaining']==0 and group['refill_at'] and now>=group['refill_at']:
                group['serial']+=1;group['region_id']=pick(r,group['serial'],group['slot'])
                group['remaining']=int(r['raw']['nFishCount']);group['refill_at']=0
        return water
    def _group_packet(self,identity,map_id,now):
        water=self._water(identity,map_id,now);grouped={}
        for g in water['groups']:
            if g['remaining']>0:grouped.setdefault(g['refresh_id'],set()).add(g['region_id'])
        return wire.group_data([dict(refresh_id=rid,map_id=map_id,region_ids=sorted(ids)) for rid,ids in sorted(grouped.items())])
    def _context(self,*,target=None,identity=None):
        mid,position=self._location();rod,bait=self._tools();identity=self.h.state if identity is None else identity
        if target is None:
            session=self.state['session'];target=session['target']
            rid,aid=session['refresh_id'],session['region_id']
        else:
            water=self._water(identity,mid,int(self.h.clock()));choices=[]
            for g in water['groups']:
                raw=self.runtime.c.refresh(g['refresh_id']);required=int(raw.get('nFishBaitId','0'))
                if g['remaining']<=0 or required and required!=bait:continue
                if self.runtime.g.contains(mid,g['region_id'],target):choices.append(g)
            if not choices:raise FishingRuleError('target_outside_current_original_fish_groups')
            chosen=choices[0];rid,aid=chosen['refresh_id'],chosen['region_id']
        raw=self.runtime.c.refresh(rid)
        if raw.get('szShowConditionScript'):raise FishingRuleError('original_quest_fishing_condition_not_restored')
        return dict(actor_id=self.h.mall.actor,scene_id=self.c.npcs.scene,map_id=mid,plane=0,group_plane=0,plane_bypass=False,
                    position=list(position),target=list(target),refresh_id=rid,region_id=aid,rod_id=rod,bait_id=bait,
                    equipment_verified=True,condition_verified=True)
    def _commit(self,q,operation,command,inner,*,identity=None):
        new=copy.deepcopy(self.h.state) if identity is None else identity
        if new['activities'].get('fishing',initial_state())!=q['expected_activity']:raise FishingRuleError('stale_fishing_activity')
        new['activities']['fishing']=q['after'];packets=list(q['response']);cost=q['vitality_cost']
        visual=q.get('visual_skill') or (97086 if q['after']['session'].get('phase')=='bitten' else None)
        if visual:packets.append(build_cast_visual_probe(visual,self.h.mall.actor,0,routine=0))
        if q.get('practice_event'):
            # This shipped PracticePlay/Level table omits type7 entirely, and
            # all203 original Fish rows have nRewardLilian0. Preserve its
            # existing counters; absence does not justify a made-up level or
            # paying600 exp from a guessed alias, nor blocking a valid catch.
            if cost and 7 in practice.resources()['plays']:
                gongli=getattr(self.c,'profile',{}).get('_ratings',{}).get('gongli',0)
                progress=practice.quote_play(new['activities']['practice'],new['core'],7,cost,int(self.h.clock()),gongli)
                new['activities']['practice']=progress['practice_after'];new['core']=progress['core_after'];packets+=progress['packets']
            s=q['after']['session'];water=self._water(new,s['map_id'],int(self.h.clock()))
            group=next((g for g in water['groups'] if g['refresh_id']==s['refresh_id'] and g['region_id']==s['region_id'] and g['remaining']>0),None)
            if group is None:raise FishingRuleError('original_fish_group_depleted')
            group['remaining']-=1
            if not group['remaining']:group['refill_at']=int(self.h.clock())+int(self.runtime.c.refresh(group['refresh_id'])['nRefreshInterv'])
            if q.get('reward_lilian'):raise FishingRuleError('unexpected_nonzero_original_fish_bonus')
            packets.append(self._group_packet(new,s['map_id'],int(self.h.clock())))
        uses=[]
        if q.get('practice_event'):
            bait=next((i for i in self.h.mall.store.state.equipped if i.container==7 and i.position==6),None)
            if bait and identity_tools.policies()[bait.template_id].use_count:
                # Explicit offline policy: one bait use per settled attempt,
                # success or failure. Casting/canceling never spends bait.
                uses=[dict(guid=bait.guid,template_id=bait.template_id,container=7,position=6,expected_use_count=bait.use_count,amount=1)]
        return self.h._commit(operation,command,inner,self.h._plan(new,vitality_cost=cost,grants=q['item_grants'],response=packets,equipment_uses=uses))
    def close(self):
        if self.state['session'].get('phase')not in ACTIVE:return []
        q=self.runtime.cancel(self.state,now=int(self.h.clock()),reason='scene_or_connection_closed',ack=False)
        try:return self._commit(q,'fish_'+q['receipt_scope']+'_close',{'action':'close'},b'close')
        except PurchaseError as error:
            if str(error)!='角色存档已在其他会话更新，请重新登录。':raise
            self.h.state['activities']['fishing']=q['after']
            return []
    def poll_replies(self):
        if self.state['session'].get('phase')not in ACTIVE:return []
        try:context=self._context()
        except ValueError:context={}
        q=self.runtime.poll(self.state,context,now=int(self.h.clock()))
        if q is None:return []
        phase=q['after']['session']['phase'];return self._commit(q,'fish_'+q['receipt_scope']+'_'+phase,{'action':'tick','phase':phase},phase.encode())
    def handle_request(self,mid,inner):
        if mid==0x172:
            request=decode_cast_request(inner)
            if request['spell_id']!=97085:return None
            self.h.emit('identity_fishing_cast_request',target_type=request['target_type'],target_raw=request['target_raw'],
                        interact_positions=request['interact_positions'],request_flow=request['request_flow'])
            try:
                if int.from_bytes(inner[16:24],'big')!=self.h.mall.actor:return []
                self.h._ready()
                if request['target_type']!=2:raise FishingRuleError('original_fishing_position_target_type2_required')
                layer,x,y,z=struct.unpack('>4i',bytes.fromhex(request['target_raw']))
                if not 0<=layer<=7:raise FishingRuleError('original_fishing_target_layer')
                command={'action':'cast','request_flow':request['request_flow'],'target_words':[layer,x,y,z]}
                previous=self.h.tx.previous('fish_cast',command,inner)
                if previous is not None:return [*self.h.mall.snapshot_packets(),self.h.vitality_packet()]
                _,position=self._location();new=copy.deepcopy(self.h.state)
                context=self._context(target=[x,y,position[2]],identity=new)
                vital=advance(self.h.state['vitality'],int(self.h.clock()),self.h.schedule)
                q=self.runtime.start(self.state,context,now=int(self.h.clock()),nonce=uuid.uuid4().hex,vitality=vital['current'])
                # The original behavior uses the client's already selected target.
                q['response'].insert(0,build_cast_visual_probe(97085,self.h.mall.actor,request['request_flow'],routine=0,caster_direction=request['caster_direction']))
                return self._commit(q,'fish_cast',command,inner,identity=new)
            except ValueError as error:
                self.h.emit('identity_fishing_rejected',reason=str(error),mid=mid)
                return [build_cast_failure(97085,request['request_flow'])]
        if mid not in wire.REQUESTS:return None
        command=None
        try:
            command=wire.decode_request(mid,inner,self.h.mall.actor)
            if mid==0x641b:
                self.h.mall.store.assert_current_save()
                map_id=command['map_id'];new=copy.deepcopy(self.h.state)
                if map_id not in self.runtime.g.map_ids():return [wire.group_data([])]
                packet=self._group_packet(new,map_id,int(self.h.clock()))
                if new!=self.h.state:self.h.mall.store._commit(copy_state(self.h,new));self.h.mall._restore()
                return [packet]
            self.h._ready();scope=self.state['session'].get('server_session','0'*32)
            operation='fish_'+scope+'_'+str(mid)
            previous=self.h.tx.previous(operation,command,inner)
            if previous is not None:return [*previous,*self.h.mall.snapshot_packets(),self.h.vitality_packet()]
            if mid not in (0x6401,0x6403,0x6405):raise FishingRuleError('original_fishing_subsystem_not_restored')
            vital=advance(self.h.state['vitality'],int(self.h.clock()),self.h.schedule)
            context = self._context()
            combat = self.c.active[0]
            penguin = (mid == 0x6401 and combat is not None and
                       assisting(combat.entry_skills, (context['actor_id'], context['map_id'], context['scene_id'], 0)))
            q=self.runtime.command(self.state,command,context,now=int(self.h.clock()),vitality=vital['current'],
                                   penguin_assist=penguin)
            return self._commit(q,operation,command,inner)
        except ValueError as error:
            self.h.emit('identity_fishing_rejected',reason=str(error),mid=mid)
            if command and mid in (0x6401,0x6403,0x6405,0x6407,0x640e,0x6417):return [wire.failure(command,getattr(error,'error',-196001))]
            return []

def copy_state(host,identity):
    proposed=copy.deepcopy(host.mall.store.state);proposed.identity=identity;return proposed
