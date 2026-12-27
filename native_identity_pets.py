"""Owned cage adoption and original local-client pet follow, atomic persistence.

Original resource values are retained. Gender-mask/weighted adoption draws and
continuous follow accounting are explicit offline policies, not recovered
official server algorithms. No process access or direct model/native calls.
"""
import copy,hashlib,math,struct
from native_items import NormalItem,decode_use,build_used,build_result
from cultivation_state import validate_json
import identity_pet_cage_extension as cages
import identity_hunting_pet_catalog as catalog
import identity_hunting_pet_protocol as wire
import vitality_state
import pet_lifetime
from native_bag_expansion import BagError,pet_expansion_sizes
from native_purchase_store import PurchaseError,transaction_lock
from identity_state import remaining_receipt_capacity
from cooldown_protocol import CooldownRow, build_cooldown_instance
from identity_pet_management_protocol import info_sync

POLICY='offline-original-pet-cage-frozen-gender-weighted-skills-follow-v1'
MAX_RECEIPTS=4096
SHOW_STATUS_MASK = 2
SHOW_ACTION_ID = 2125001
SHOW_COOLDOWN_MS = 20000
SHOW_READY_FIELD = 'pet_show_ready_at_ms'
# 221B67A passes a 100-unit forward offset. Integer wire coordinates can differ by one unit per axis.
SHOW_MAX_HORIZONTAL_DISTANCE = 102

def initial_state():return dict(version=1,owned={},origins={},receipts={},following={})

def _follow_terms():
    r=catalog.skills()[90011]
    if r['eSkillType']!='PST_FOLLOW'or r['iCostVitalityType']!='PVCT_CONTINUOUS':raise ValueError('original pet follow cost definition changed')
    interval=int(r['iCostVitalityInterval']);amount=int(r['iCostVitalityValue'])
    if not 1<=interval<=86400 or not 1<=amount<2**31:raise ValueError('original pet follow cost bounds')
    return interval,amount

def validate_state(state):
    validate_json(state)
    if type(state)is not dict or set(state)!=set(initial_state())or state['version']!=1:raise ValueError('owned pet state schema')
    if any(type(state[k])is not dict for k in('owned','origins','receipts','following'))or len(state['owned'])>200 or len(state['receipts'])>MAX_RECEIPTS:raise ValueError('owned pet state bounds')
    if set(state['owned'])!=set(state['origins']):raise ValueError('pet provenance keys')
    for key,row in state['owned'].items():
        if key!=str(row['rid']):raise ValueError('owned pet RID key')
        wire.encode_record(row);catalog.row(row['type_id']);vitality_state.validate(row['vitality'])
    follow=state['following']
    if follow and(set(follow)!={'rid','scene','map_id','next_cost','last_update'}or str(follow['rid'])not in state['owned']or type(follow['next_cost'])is not int or type(follow['last_update'])is not int):raise ValueError('owned pet follow scope')
    return copy.deepcopy(state)

def _roll(token,label,maximum):
    if type(maximum)is not int or maximum<1:raise ValueError('pet random domain')
    return int.from_bytes(hashlib.sha256((token+':'+label).encode()).digest(),'big')%maximum

def adoption_record(resource,gender_rule,token,now,*,purity_value=None):
    """Frozen local ticket; original min/max counts, pool weights/max levels."""
    r=resource['original'];a=resource['arrays'];pid=int(r['dwPetID'])
    if gender_rule not in(1,2,3):raise ValueError('pet gender mask unsupported')
    gender=(0 if gender_rule==1 else 1)if gender_rule!=3 else _roll(token,'gender',2)
    minimum=int(r['iMinCommSkillNum']);maximum=int(r['iMaxCommSkillNum'])
    if not 0<=minimum<=maximum<=8:raise ValueError('original pet common skill limits')
    ids=a['mCommSkillArray'];weights=a['mCommSkillWeightArray'];levels=a['mCommSkillMaxLvArray']
    if len(ids)!=len(weights)or len(ids)!=len(levels)or any(w<0 for w in weights):raise ValueError('original pet weighted pool shape')
    pool=list(zip(ids,weights,levels));assigned=int(r.get('iAssignCommSkillNum',0))
    count=assigned if assigned else minimum+_roll(token,'common_count',maximum-minimum+1);chosen=[]
    if not 0<=count<=maximum:raise ValueError('original pet assigned skill count')
    for i in range(count):
        total=sum(w for _,w,_ in pool)
        if not total:raise ValueError('original pet pool exhausted')
        ticket=_roll(token,'common_'+str(i),total)
        for index,(sid,weight,max_level)in enumerate(pool):
            if ticket<weight:
                if sid not in catalog.skills()or not 1<=max_level<=100:raise ValueError('original pet skill definition unavailable')
                chosen.append(dict(skill_id=sid,max_level=max_level));pool.pop(index);break
            ticket-=weight
    if int(r['iSpecSkillProb'])!=0:raise ValueError('original special skill pool unresolved')
    rid=0x6000000000000000|(_roll(token,'pet_rid',2**60))
    maximum_v=int(r['iVitalityMaxValue']);seconds=int(r['iRestoreInterval']);count_v=int(r['iRestoreCount'])
    purity=int(r['iPurityMin']) if purity_value is None else purity_value
    if type(purity)is not int or not int(r['iPurityMin'])<=purity<2**31:raise ValueError('original pet purity minimum/I32 bounds')
    row=dict(rid=rid,type_id=pid,name=r['szPetName'],gender=gender,propagate_count=0,birth_time=now,life_state=0,status_mask=0,
        max_common_skills=maximum,common_skills=chosen,max_special_skills=len(a['mSpecSkillMaxLvArray']),special_skills=[],
        vitality=dict(current=maximum_v,maximum=maximum_v,next_restore=2**32-1,last_update=now,restore_sec=seconds,restore_count=count_v),
        frozen_time=now,purity_value=purity,quick_grow_count=0)
    wire.encode_record(row);return row

class NativePets:
    def __init__(self,host):
        self.h=host;self.c=host.c;self.next_poll=0
        from native_identity_pet_propagation import Propagation
        self.propagation=Propagation(self)
        from native_identity_pet_management import Management
        self.management=Management(self)
        from native_identity_pet_items import PetItems
        self.consumables=PetItems(self)
        from native_identity_pet_learning import PetLearning
        self.learning = PetLearning(self)
        # A saved old connection never authorizes offline follow consumption.
        # Initial() revokes it through the same owner transaction before sync.
    @property
    def state(self):return validate_state(self.h.state['activities'].get('pets',initial_state()))
    def _identity(self,state):
        new=copy.deepcopy(self.h.state);new['activities']['pets']=validate_state(state);return new
    def _commit(self,state,operation,command,inner,*,packets=(),consumes=(),costs=None,pet_life_stages=(),propagation_state=None):
        new=self._identity(state)
        if propagation_state is not None:new['activities']['pet_propagation']=propagation_state
        plan=dict(response=list(packets),consumes=list(consumes),pet_life_stages=pet_life_stages)
        if costs is not None:plan['costs']=dict(costs)
        return self.h._commit(operation,command,inner,self.h._plan(new,**plan))
    def _scope(self):
        self.h._ready();mid=self.c.travel.location['map_id'];scene=self.c.npcs.scene
        if not scene or type(mid)is not int:raise ValueError('pet current owner scene required')
        return scene,mid
    def capability(self):
        try:
            scene,mid=self._scope();state=self.state;capacity=catalog.capacity(self.h.role,self.h.state['core'],self.h.catalog)
            available=[]
            for item in self.h.mall.store.state.items:
                if type(item)is not NormalItem or item.container!=2 or item.count<1:continue
                try:cages.cage(item.template_id)
                except ValueError:continue
                available.append(str(item.guid))
            return dict(actor=str(self.h.mall.actor),scene=scene,map_id=mid,can_add_pet=len(state['owned'])<capacity,
                capacity=capacity,owned_count=len(state['owned']),cage_guids=available)
        except ValueError:return None
    def initial(self):
        packets=self.propagation.cancel_invalid_pending()
        packets.extend(self.close())
        store=self.h.mall.store
        with transaction_lock(store):
            store.assert_current_save()
            state=self.state;now=int(self.h.clock());changed=[]
            for row in state['owned'].values():
                if row['status_mask']&pet_lifetime.CARRY_MASK:
                    if now<row['birth_time']:
                        row['birth_time']=now;row['frozen_time']=0;changed.append(row)
                    elif pet_lifetime.elapsed(row,now)>=int(catalog.row(row['type_id'])['original']['iLifeTime']):
                        pet_lifetime.pause(row,now);changed.append(row)
                elif not row['frozen_time']:
                    pet_lifetime.pause(row,now);changed.append(row)
            if changed and state!=self.state:
                # Clock normalization has no new action to receipt or replay.
                proposed=copy.deepcopy(store.state)
                proposed.identity['activities']['pets']=state
                store._commit(proposed);self.h.mall._restore()
                packets.extend(info_sync(row)for row in changed)
        return [*packets,wire.pet_bag(self.state['owned'].values()),
                *self._show_cooldown(int(self.h.clock()*1000))]
    def _adopt(self,inner):
        with transaction_lock(self.h.mall.store):
            return self._adopt_locked(inner)
    def _adopt_locked(self,inner):
        try:req=decode_use(inner)
        except ValueError as error:
            self.h.emit('identity_pet_rejected',action='adopt_protocol',reason=str(error));return []
        command=dict(req,target=req['target'].hex())
        old=self.h.tx.previous('pet_adopt',command,inner)
        if old is not None:
            # Born appends a client cache row. Replay a full snapshot instead
            # so duplicate requests cannot duplicate the visible owned list.
            return [*[p for p in old if int.from_bytes(p[4:8],'big')!=0x48dd],
                wire.pet_bag(self.state['owned'].values()),*self.h.mall.snapshot_packets()]
        item=next((i for i in self.h.mall.store.state.items if(i.container,i.position)==(req['container'],req['position'])),None)
        if type(item)is not NormalItem:return None
        try:source=cages.cage(item.template_id)
        except ValueError:return None
        try:
            self._scope()
            if req['action']!=3 or req['batch']not in(0,1)or req['target_type']!=0 or req['slots']or req['amounts']or req['reward']:raise ValueError('original single self-use pet cage required')
            now=int(self.h.clock());raw=source['raw'];level=self.h.role['level']
            if level<raw['min_level']or raw['max_level']and level>raw['max_level']:raise ValueError('original cage use level')
            state=self.state
            if len(state['owned'])>=catalog.capacity(self.h.role,self.h.state['core'],self.h.catalog):raise ValueError('original pet capacity full')
            if len(state['receipts'])>=MAX_RECEIPTS:raise ValueError('pet adoption receipts full')
            token=hashlib.sha256((str(self.h.mall.actor)+':'+str(item.guid)+':'+str(item.count)+':'+str(item.template_id)+':'+POLICY).encode()).hexdigest()
            if token in state['receipts']:raise ValueError('pet cage generation already adopted')
            purity=None
            if item.subtype==17:
                ext=cages.validate_item(item.template_id,item.pet_pro)
                if any(ext[k]!=self.h.mall.actor for k in ('invitor_actor','acceptor_actor')):raise ValueError('foreign local bred pet cage')
                purity=ext['purity_value']
            elif item.pet_pro is not None:raise ValueError('invalid pet cage item extension')
            resource=catalog.row(source['pet_id']);row=adoption_record(resource,source['gender_rule'],token,now,purity_value=purity);key=str(row['rid'])
            if key in state['owned']:raise ValueError('pet RID collision')
            state['owned'][key]=row;state['origins'][key]=dict(cage_id=item.template_id,cage_guid=str(item.guid),ticket=token,source_sha256=resource['source_sha256'],policy=POLICY)
            if item.subtype==17:state['origins'][key]['pet_pro']=copy.deepcopy(item.pet_pro)
            state['receipts'][token]=dict(at=now,pet=key)
            consumed=dict(container=item.container,slot=item.position,uid=item.guid,template_id=item.template_id,expected_amount=item.count,expected_flags=item.flags,amount=1)
            out=self._commit(state,'pet_adopt',command,inner,consumes=[consumed],packets=[build_used(item.template_id,1,item.flags&1),build_result(3,0,item.template_id,req['callback']),wire.pet_born(row)])
            self.h.emit('identity_pet_adopted',pet=key,template_id=row['type_id'],policy=POLICY)
            return out
        except ValueError as error:
            self.h.emit('identity_pet_rejected',action='adopt',reason=str(error))
            return [build_result(3,-120008,item.template_id,req['callback'])]
    def _show_cooldown(self, now_ms):
        remaining = self.h.state['activities'].get(SHOW_READY_FIELD,0) - now_ms
        if remaining <= 0:
            return []
        return [build_cooldown_instance([CooldownRow(5,SHOW_ACTION_ID,min(remaining,SHOW_COOLDOWN_MS),SHOW_COOLDOWN_MS)])]

    def _show(self, command, inner):
        rid, skill, position = command['rid'], command['skill_id'], command['position']
        store = self.h.mall.store
        try:
            self._scope()
            with transaction_lock(store):
                store.assert_current_save()
                state = self.state
                pet = state['owned'].get(str(rid))
                if pet is None:
                    raise ValueError('pet not owned')
                if self.h.tx.previous('pet_show', command, inner) is not None:
                    return [wire.vitality_notify(rid,pet['vitality']),info_sync(pet)]
                now_ms = int(self.h.clock()*1000)
                now = now_ms//1000
                pet_lifetime.require_alive(pet, now)
                owned_skills = {row['skill_id'] for row in pet['common_skills']}
                owned_skills.update(catalog.row(pet['type_id'])['arrays']['mNaturalSkillArray'])
                if not pet['status_mask'] & SHOW_STATUS_MASK or skill not in owned_skills:
                    raise ValueError('original selected show pet and skill required')
                location = self.c.travel.current_location()
                x, y, _, reserved = position
                if reserved or (x-location['x'])**2+(y-location['y'])**2 > SHOW_MAX_HORIZONTAL_DISTANCE**2:
                    raise ValueError('pet show target outside the native placement range')
                cooldown = self._show_cooldown(now_ms)
                if cooldown:
                    return [wire.show_reply(rid,skill,position,error=-120008),*cooldown]
                terms = catalog.skills()[skill]
                if terms['eSkillType']!='PST_SHOW' or terms['iCostVitalityType']!='PVCT_ONCE':
                    raise ValueError('original single-use pet show cost changed')
                advance, state, _ = self._advance(now=now)
                pet = state['owned'][str(rid)]
                pet['vitality'] = vitality_state.consume(pet['vitality'],int(terms['iCostVitalityValue']),now,[])
                ground = [x,y,location['z'],0]
                identity = self._identity(state)
                identity['activities'][SHOW_READY_FIELD] = now_ms + SHOW_COOLDOWN_MS
                packets = [*advance,wire.show_reply(rid,skill,ground),wire.vitality_notify(rid,pet['vitality']),info_sync(pet)]
                commit = lambda: self.h._commit('pet_show',command,inner,self.h._plan(identity,response=packets),now_ms=now_ms)
                from native_raid_team import RaidTeam
                team = getattr(self.c,'team',None)
                if isinstance(team,RaidTeam):
                    return team.pet_show_relay(wire.show_notice(self.h.mall.actor,pet,skill,ground),commit)
                return commit()
        except ValueError as error:
            self.h.emit('identity_pet_rejected',action=command['action'],reason=str(error))
            return [wire.show_reply(rid,skill,position,error=-120008)]

    def handle_request(self,mid,inner):
        if int.from_bytes(inner[16:24],'big')!=self.h.mall.actor:return []if mid in(0x48db,)else None
        if mid==0x3e80 and len(inner)>28 and inner[28]in(3,7,8):return self._adopt(inner)
        if mid!=0x48db:return None
        result=self.consumables.handle_request(mid,inner)
        if result is not None:return result
        result=self.management.handle_request(mid,inner)
        if result is not None:return result
        result=self.propagation.handle_request(mid,inner)
        if result is not None:return result
        try:command=wire.decode_request(inner,self.h.mall.actor)
        except ValueError as error:
            self.h.emit('identity_pet_rejected',action='protocol',reason=str(error));return []
        if command['action'] == 'learn_skill':
            return self.learning.learn(command, inner)
        if command['action'] == 'show_pet':
            return self._show(command, inner)
        try:
            scene,mid_map=self._scope();state=self.state;now=int(self.h.clock())
            if command['action']=='get_pet_bag':
                self.h.mall.store.assert_current_save()
                return [wire.pet_bag_reply(state['owned'].values())]
            old=self.h.tx.previous('pet_'+command['action'],command,inner)
            if old is not None:
                pet=state['owned'].get(str(command['rid']))
                if command['action']=='use_pet_skill':
                    follow=state['following']
                    active=bool(follow and follow['rid']==command['rid']and(follow['scene'],follow['map_id'])==(scene,mid_map))
                    packets=[wire.skill_reply(command['rid'],90011 if active else 90041,self.h.mall.actor)]
                    if not active and command['skill_id']==90011:return packets
                    if pet:packets.extend([wire.vitality_notify(pet['rid'],pet['vitality']),info_sync(pet)])
                    else:packets.append(wire.pet_bag(state['owned'].values()))
                    return packets
                if command['action']=='set_pet_status':
                    typ=command['status_type']
                    if pet is None:
                        return [wire.status_reply(command['rid'],typ,False,error=-135009),wire.pet_bag(state['owned'].values())]
                    packets = [wire.status_reply(pet['rid'], typ, bool(pet['status_mask'] & (1 << (typ-1)))),
                               wire.pet_bag(state['owned'].values())]
                    if typ == 1:
                        packets.extend(self.h.attribute_packets())
                        if any(s['skill_id'] in pet_expansion_sizes() for s in pet['common_skills']):
                            packets.extend(self.h.mall.snapshot_packets())
                    return packets
                return old
            key=str(command['rid']);row=state['owned'].get(key)
            if row is None:raise ValueError('pet not owned')
            if command['action']=='set_pet_status':
                typ=command['status_type'];flag=bool(command['set_flag'])
                if typ not in(1,2,3,6):raise ValueError('pet status not audited')
                mask=1<<(typ-1)
                if typ==6:
                    if flag:pet_lifetime.resume(row,now)
                    else:pet_lifetime.pause(row,now)
                else:
                    if flag:pet_lifetime.require_alive(row,now)
                    if typ==3 and flag:
                        for other in state['owned'].values():other['status_mask']&=~mask
                    row['status_mask']=(row['status_mask']|mask)if flag else(row['status_mask']&~mask)
                packets=[wire.status_reply(row['rid'],typ,flag)]
            else:
                skill=command['skill_id'];native=catalog.row(row['type_id'])
                if skill not in native['arrays']['mNaturalSkillArray']or skill not in(90011,90041)or command['target']not in(0,self.h.mall.actor):raise ValueError('original owned follow/cancel skill required')
                advance=[]
                if skill==90041:
                    if state['following']and state['following']['rid']!=row['rid']:raise ValueError('different pet following')
                    advance,state,_=self._advance(now=now);row=state['owned'][key]
                row['vitality']=vitality_state.advance(row['vitality'],now,[])
                if skill==90011:
                    pet_lifetime.require_alive(row,now)
                    interval,amount=_follow_terms()
                    if row['vitality']['current']<amount:raise ValueError('pet vitality not enough')
                    if state['following']:raise ValueError('pet already following; cancel first')
                    pet_lifetime.resume(row,now)
                    state['following']=dict(rid=row['rid'],scene=scene,map_id=mid_map,next_cost=now+interval,last_update=now)
                else:
                    state['following']={}
                packets=[*advance,wire.vitality_notify(row['rid'],row['vitality']),wire.skill_reply(row['rid'],skill,self.h.mall.actor),info_sync(row)]
            return self._commit(state,'pet_'+command['action'],command,inner,packets=packets)
        except BagError as error:
            self.h.emit('identity_pet_rejected',action=command['action'],reason=str(error))
            from native_system_chat import build_system_chat
            status=wire.status_reply(command['rid'],command['status_type'],bool(command['set_flag']),error=-120008)
            return [status,build_system_chat(str(error),server_time=now)]
        except ValueError as error:
            self.h.emit('identity_pet_rejected',action=command['action'],reason=str(error))
            if command['action']=='set_pet_status':return [wire.status_reply(command['rid'],command['status_type'],bool(command['set_flag']),error=-120008)]
            if command['action']=='use_pet_skill':return [wire.skill_reply(command['rid'],command['skill_id'],self.h.mall.actor,error=-120008)]
            return []
    def _advance(self,*,cancel=False,now=None):
        state=self.state;follow=state['following'];now=int(self.h.clock()) if now is None else now;packets=[];changed=False
        if not follow:return [],state,False
        row=state['owned'][str(follow['rid'])]
        if now<follow['last_update']and not cancel:return [],state,False
        if remaining_receipt_capacity(self.h.state)<=0:cancel=True
        try:scene,mid=self._scope();same=(scene,mid)==(follow['scene'],follow['map_id'])
        except ValueError:same=False
        # No retrospective offline/other-scene following. Bounded catch-up only
        # for the active owner's verified current connection/scene.
        if now-follow['last_update']>120:same=False
        expired=False
        if same and not cancel:
            interval,amount=_follow_terms()
            while now>=follow['next_cost']:
                at=follow['next_cost'];row['vitality']=vitality_state.advance(row['vitality'],at,[])
                if row['vitality']['current']<amount:cancel=True;break
                row['vitality']=vitality_state.consume(row['vitality'],amount,at,[]);follow['next_cost']+=interval;changed=True
            if pet_lifetime.elapsed(row,now)>=int(catalog.row(row['type_id'])['original']['iLifeTime']):cancel=True;expired=True
        if cancel or not same:
            if expired:pet_lifetime.pause(row,now if same else follow['last_update'])
            state['following']={};packets.append(wire.skill_reply(row['rid'],90041,self.h.mall.actor));changed=True
            packets.append(info_sync(row))
        else:follow['last_update']=now
        if changed:packets.insert(0,wire.vitality_notify(row['rid'],row['vitality']))
        return packets,state,changed
    def poll_replies(self):
        now=int(self.h.clock())
        if now<self.next_poll:return []
        self.next_poll=now+1;packets,state,changed=self._advance()
        if not changed:return []
        marker=hashlib.sha256((str(now)+':'+repr(self.state['following'])).encode()).hexdigest()
        return self._commit(state,'pet_follow_tick',dict(action='follow_tick',at=now),marker.encode(),packets=packets)
    def close(self):
        packets,state,changed=self._advance(cancel=True)
        if not changed:return []
        marker=str(state['owned'][str(self.state['following']['rid'])]['rid'])+':'+str(int(self.h.clock()))
        try:return self._commit(state,'pet_follow_close',dict(action='close'),marker.encode(),packets=packets)
        except PurchaseError as error:
            if str(error)!='角色存档已在其他会话更新，请重新登录。':raise
            return []
