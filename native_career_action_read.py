"""A drained original action has one explicit logical time and history endpoint.

The socket owner brackets the original callback. This is separate from incoming
EventRead and never replaces a clock or manufactures an original native sample.
"""
import copy,uuid
from dataclasses import dataclass
from weakref import WeakValueDictionary

KEY='_career_action_read'
_SEAL=object()
_RELAYS=WeakValueDictionary()


def active(obj):
    value=getattr(obj,'_action_read',None)
    if value is None:return None
    if type(value)is not ActionRead:raise ValueError('Original action read capability required')
    if obj is not value.owner and obj is not value.entry:
        source=getattr(obj,'_career_mirror_source',None)
        if(source is not value.entry or obj.actor!=source.actor or obj.profile is not source.profile):
            raise ValueError('Action read does not own this controller')
    value.validate()
    return value


def now(obj):
    value=active(obj)
    return obj.clock()if value is None else value.at


def get(entry,context):
    value=active(entry)
    token=context.get(KEY)
    if value is None:
        if token is not None:raise ValueError('Original action context is no longer active')
        return None
    if(token is not None and token!=value.token or context.get('scope',value.scope)!=value.scope
       or context.get('now',value.at)!=value.at
       or tuple(context.get('position',value.position))!=value.position):
        raise ValueError('Original action context differs from its authenticated endpoint')
    return value


def values(entry,context):
    value=get(entry,context)
    return(entry.state,entry.clock(),entry.scope)if value is None else(entry.state,value.at,value.scope)


class ActionRead:
    def __init__(self,seal,owner,boundary,previous,observation):
        if seal is not _SEAL:raise ValueError('Original action read must be issued by its callback owner')
        from native_career_event_read import EventReadWindow
        self.owner=owner;self.entry=owner.c.active[0].entry_skills
        self.boundary=boundary;self.previous=previous;self.observation=observation
        boundary.validate(owner.document_mechanics)
        if type(previous)is not EventReadWindow or previous.owner is not owner or previous.entry is not self.entry:
            raise ValueError('Original action requires its own completed environment window')
        self.history=owner.terrain.player_history;self.cursor=self.history.cursor
        if self.cursor is None or self.cursor.received_ns!=boundary.received_ns:
            raise ValueError('Original action history must end at the exact received boundary')
        self.at=boundary.received_ns/1_000_000_000;self.scope=previous.scope
        self.clock_pair=previous.clock_pair
        self.clock_god=previous.clock_god
        self.elapsed=owner.document_mechanics.state['elapsed']
        self.position=tuple(self.cursor.physical);self.wire_position=tuple(int(value) for value in self.cursor.wire)
        context=copy.deepcopy(previous.context)
        powers=copy.deepcopy(owner.effect.powers);powers.update(owner.store.state.powers)
        context.update(scope=self.scope,position=self.position,powers=powers,now=self.at)
        context.pop(KEY,None)
        # The existing unmodified continuation CAS certifies the whole prior
        # install before an original action may change any of those values.
        if previous.batch is None and not previous.installed:
            previous.validate()
            if previous.cursor is not self.cursor or round(previous.since*1_000_000_000)!=boundary.received_ns:
                raise ValueError('A zero-length action interval requires the current captured endpoint')
            self.before=previous
        else:self.before=EventReadWindow(owner,self.entry,context,previous=previous)
        self.token=uuid.uuid4().hex;self.running=False;self.finished=False
        self.controls=[];self.completed_entries={};self.incoming=[];self.resources=[];self.facts=[];self.before_flow=owner.flow
        self.completion=None
        self.shared_damage=[];self.party_sources=[];self.party_incoming=[];self.image_receipt=None
        self.entry_steps=[];self.tangmen=[];self.purchases=[];self.npc_steps=[];self.stops=[];self.career_ticks=[];self.expiries=[]
        self.sequence_views=[];self.town_views=[];self.inventories=[];self.fenghuo=[];self.summons=[];self.travel_grounds=[];self.bianfu_steps=[];self.driver_steps=[];self.target_motions=[]
        self.dedicated_steps=[];self.medicines=[];self.feique_steps=[];self.gaibang_steps=[];self.skills_pending=[];self.cultivation_expiries=[];self.fashion_expiries=[];self.children_background=[];self.sister_steps=[]
        if observation is not None:observation.validate(owner,boundary)

    def validate(self):
        if(not self.running or self.finished or getattr(self.owner,'_action_read',None)is not self
           or getattr(self.entry,'_action_read',None)is not self):
            raise ValueError('Original action capability is outside its callback')
        self.boundary.validate(self.owner.document_mechanics)
        if(self.owner.c.active[0].entry_skills is not self.entry or self.owner.terrain.player_history is not self.history
           or self.owner.c.shenbing_combat is not self.clock_god
           or self.history.cursor is not self.cursor or self.history.epoch!=self.before.epoch
           or self.history.pending is not None or not self.owner.active()
           or (self.owner.mall.actor,self.owner.context['map_id'],self.owner.c.npcs.scene,self.owner.context['id'])!=self.scope):
            raise ValueError('Original action role, scene or history endpoint changed')
        return self

    def context(self,context):
        self.validate()
        return dict(context,scope=self.scope,position=self.position,wire_position=self.wire_position,now=self.at,**{KEY:self.token})

    def sample(self,scene,actor,map_id):
        self.validate()
        if (actor,map_id,scene)!=self.scope[:3]:return None
        return dict(physical_position=list(self.position[:3]),position=[int(value) for value in self.wire_position],
                    action_history_geometry=True)

    def target_position(self,node):
        self.validate()
        from native_dungeon_units import rows,position
        if dict(rows(self.owner)).get(node['actor'])is not node:
            raise ValueError('Original action target no longer belongs to this encounter')
        if node.get('step')and self.at<node['step']['begin']:
            raise ValueError('Original action precedes the retained target path')
        return position(node,self.at)

    def validate_current(self,mechanic,elapsed):
        self.validate()
        if mechanic is not self.owner.document_mechanics or elapsed!=self.elapsed:
            raise ValueError('Original action mechanic time differs from its drained endpoint')
        return True

    def record_party_source(self,receipt):
        self.validate()
        from native_azhu_party_service import CompletedSource
        if type(receipt)is not CompletedSource:raise ValueError('共享阿筑来源完成类型不符')
        receipt.validate(self);self.party_sources.append(receipt)
        self._capture_completion()

    def record_party_incoming(self,receipt):
        self.validate()
        from native_azhu_shared_incoming import Completion
        if type(receipt)is not Completion:raise ValueError('阿筑共享来袭完成类型不符')
        receipt.validate(self);self.party_incoming.append(receipt)
        self._capture_completion()

    def record_shared_damage(self,receipt):
        self.validate()
        from native_azhu_shared_damage import CompletedSharedDamage
        if type(receipt)is not CompletedSharedDamage:raise ValueError('阿筑共享目标完成记录类型不符')
        receipt.validate(self);self.shared_damage.append(receipt)
        self._capture_completion()

    def record_control(self,transition):
        self.validate()
        from native_dungeon_azhu_combat import Transition,validate
        if(type(transition)is not Transition or transition.mechanic is not self.owner.document_mechanics
           or transition.store_before is not self.before.before_store
           or transition.payload['controls']not in(['pickup'],['throw'],['engage'])):
            raise ValueError('Action control requires its original Azhu transition')
        validate(transition,self.owner.store.state,after_store=True)
        if transition.mechanic.finished_serial!=transition.payload['state']['serial']:
            raise ValueError('Action control has not completed original installation')
        self.controls.append(transition)
        self._capture_completion()

    def record_entry(self,plan):
        self.validate();e=self.entry;key=(plan['spell'],plan['flow']);cast=self.owner.casts[key]
        receipt='entry:'+cast['entry_prefix']+':cost'
        if(not cast['accepted']or not cast['charged']or cast['entry_controller']!=id(e)
           or cast['entry_generation']!=plan['generation']or e.generation!=plan['generation']
           or key not in e.seen or not e.last_result['accepted']
           or not any(row['root']==key[0]and row['flow']==key[1]and row['generation']==e.generation
                     for row in e.issued.values())or receipt not in self.owner.context['casts']):
            raise ValueError('Original Entry cost has not completed installation')
        self.completed_entries[receipt]=(key,cast,e.generation)
        self._capture_completion()

    def record_phase(self,phase,receipt):
        if not phase.get('done'):raise ValueError('Original Entry phase has not completed installation')
        self._record_local_phase(phase,receipt)

    def record_image(self,receipt):
        self.validate()
        from native_entry_image_action import Completed
        if type(receipt)is not Completed or self.image_receipt is not None:
            raise ValueError('单次原动作只可提交一个镜像回执')
        receipt.validate(self)
        self.image_receipt=receipt
        self._capture_completion()

    def record_mixed_area(self,phase,receipt):
        from native_career_image_area import KEY
        from native_career_image_transfer import OUT,_all_pending,_valid
        pending=_all_pending(self.entry)
        status=self.entry.state['status']
        if (self.owner.store.state is self.before.before_store or receipt not in status[KEY]
                or not pending or phase.get('done')):
            raise ValueError('范围命中的本地存档与待确认的队友镜像不完整')
        for row in pending:
            _valid(row)
            if (row.owner is not self.owner or row.entry is not self.entry or row.phase is not phase
                    or status[OUT].get(row.offer['key'])!=row.offer):
                raise ValueError('镜像命中与已提交的本地阶段不一致')
        self._record_local_phase(phase,receipt)

    def _record_local_phase(self,phase,receipt):
        self.validate();key=(phase['root'],phase['flow']);cast=self.owner.casts[key]
        expected='entry:'+cast['entry_prefix']+f':{phase["ordinal"]}:{phase["skill"]}'
        if(receipt!=expected or not any(row is phase for row in self.entry.issued.values())
           or receipt not in self.owner.context['casts']or cast['entry_controller']!=id(self.entry)):
            raise ValueError('Original Entry phase has not completed installation')
        self.completed_entries[receipt]=(key,cast,self.entry.generation)
        self._capture_completion()

    def record_incoming(self,plan,raw_quote):
        self.validate()
        from native_combat_effect_pipeline import Incoming,POLICY,_thaw
        from native_dungeon_damage import POLICY as npc_policy
        import native_career_incoming as career
        owner=self.owner;e=self.entry;before=self.before.powers
        if(type(plan)is not Incoming or plan.policy!=POLICY or plan.scope!=self.scope
           or owner.store.state is self.before.before_store or owner.flow!=(self.before_flow+1)&65535
           or type(raw_quote)is not dict or raw_quote.get('policy')!=npc_policy
           or raw_quote.get('caster')!=owner.boss['actor']or raw_quote.get('target')!=e.actor
           or tuple(raw_quote.get('expected_hp',()))!=before[0]or raw_quote.get('non_damaging')is not False):
            raise ValueError('Original NPC incoming Store/quote identity did not complete')
        expected=f'npc:{self.scope[2]}:{owner.instance}:{owner.boss["actor"]}:{raw_quote["skill_id"]}:{owner.flow}'
        if(plan.event_id!=expected or _thaw(plan.before)!=before
           or tuple(owner.store.state.powers[0])!=plan.hp_after):
            raise ValueError('Original NPC incoming receipt or final HP differs')
        powers=_thaw(plan.after)
        if 3 in powers:
            transition=next((s.transition for s in plan.stages if type(s.controller)is career.Controller),None)
            protected=career.protect_incoming_dingli(raw_quote,transition)
            current,maximum=powers[3];loss=protected['expected_dingli'][0]-protected['new_dingli'][0]
            powers[3]=(max(0,min(maximum,current-loss)),maximum)
        actual=dict(owner.effect.powers);actual.update(owner.store.state.powers)
        if actual!=powers:raise ValueError('Original NPC final resources are not installed')
        for stage in plan.stages:
            controller=stage.controller
            if type(controller)is career.Controller:
                t=stage.transition;record=getattr(e,'_career_incoming_receipts',{}).get(t.receipt)
                if(controller.owner is not owner or controller.entry is not e or type(t)is not career.Transition
                   or t.seal is not career._SEAL or career._fingerprint(t)!=t.payload_sha256
                   or not record or record['token']is not t.token or record.get('installed')is not True):
                    raise ValueError('Original NPC career effects are not fully installed')
            elif controller not in(getattr(e,'bianfu_controller',None),owner.c.shenbing_combat):
                raise ValueError('Original NPC incoming contains an unrecognized owner')
        self.incoming.append(plan)
        self._capture_completion()

    def validate_sister_incoming(self,plan):
        from native_career_sister_incoming import Incoming,_SEAL as seal,_signature
        from native_career_sister_owner import Proposal,_SEAL as proposal_seal,_signature as proposal_signature
        if type(plan)is not Incoming or plan.seal is not seal or plan.signature!=_signature(plan):
            raise ValueError('Original sister incoming requires its sealed NPC quote')
        p=plan.proposal;service=plan.service;owner=self.owner;e=self.entry
        if(type(p)is not Proposal or p.seal is not proposal_seal or p.signature!=proposal_signature(p)
           or service is not owner.c.sister_owner or p.service is not service
           or service.owner is not owner or service.e is not e or service.scope!=self.scope
           or p.store_identity is not self.before.before_store or p.before_state!=self.before.before_state
           or owner.store.state is not p.after_store_state or owner.store.state is p.store_identity
           or p.event!='incoming' or service.installed.get(p.token)is not True
           or p.token not in owner.context['casts'] or e.state!=p.state
           or e.generation!=p.generation or e.serial!=p.serial_after
           or plan.boss is not owner.boss or owner.rng.getstate()!=plan.rng_after
           or owner.flow!=plan.flow or plan.flow!=((self.before_flow+1)&65535)
           or plan.position!=self.position):
            raise ValueError('Original sister incoming Store and lifecycle installation did not complete')

    def record_sister_incoming(self,plan):
        self.validate()
        self.validate_sister_incoming(plan)
        self.incoming.append(plan)
        self._capture_completion()

    def record_resource(self,producer,receipt):
        self.validate()
        from native_mana_restore import ManaRestore
        from native_power4 import Power4Ticker
        from native_resource_tick_receipt import Receipt,_SEAL as seal,_signature
        c=self.owner.c
        if type(producer)is ManaRestore and producer is c.mana_restore:index=1
        elif type(producer)is Power4Ticker and producer is c.active[1].power4:index=4
        else:raise ValueError('Resource tick requires its original MP or XP4 owner')
        if(type(receipt)is not Receipt or receipt.seal is not seal or receipt.producer is not producer
           or receipt.index!=index or receipt.store is not self.owner.store
           or receipt.before is not self.before.before_store or receipt.after is not self.owner.store.state
           or not any(row is receipt for row in self.owner.store._resource_tick_receipts)
           or receipt.signature!=_signature(receipt.store,producer,index,receipt.before,receipt.after)
           or producer.effect.powers[index]!=receipt.after.powers[index]):
            raise ValueError('Original resource tick receipt or effect installation is incomplete')
        self.resources.append(receipt)
        self._capture_completion()

    def record_facts(self,receipt):
        self.validate()
        from native_skill_facts_action import Applied
        if type(receipt)is not Applied:raise ValueError('地面状态完成记录类型不符')
        receipt.validate(self);self.facts.append(receipt)
        self._capture_completion()

    def record_entry_step(self,receipt):
        self.validate()
        from native_entry_action_phase import CompletedStep
        if type(receipt)is not CompletedStep:raise ValueError('普通阶段完成记录类型不符')
        receipt.validate(self);self.entry_steps.append(receipt)
        self._capture_completion()

    def record_tangmen_step(self,receipt):
        self.validate()
        from native_tangmen_boundary import Completed
        if type(receipt)is not Completed:raise ValueError('唐门步骤完成记录类型不符')
        receipt.validate(self);self.tangmen.append(receipt)
        self._capture_completion()

    def record_sister_step(self,receipt):
        self.validate()
        from native_sister_scheduler import Completed
        if type(receipt)is not Completed:raise ValueError('妹妹步骤完成记录类型不符')
        receipt.validate(self);self.sister_steps.append(receipt)
        self._capture_completion()

    def _capture_completion(self):
        from native_career_event_read import EventReadWindow
        context=copy.deepcopy(self.before.context)
        powers=copy.deepcopy(self.owner.effect.powers);powers.update(self.owner.store.state.powers)
        context.update(position=self.position,wire_position=self.wire_position,powers=powers,now=self.at)
        self.completion=EventReadWindow(self.owner,self.entry,context)

    def record_mall_purchase(self,receipt):
        self.validate()
        from native_mall_action import CompletedPurchase
        if type(receipt)is not CompletedPurchase:raise ValueError('商城完成记录类型不符')
        receipt.validate(self);self.purchases.append(receipt)
        self._capture_completion()

    def record_npc_step(self,receipt):
        self.validate()
        from native_azhu_npc_step import StepReceipt
        if type(receipt)is not StepReceipt:raise ValueError('首领步骤完成记录类型不符')
        receipt.validate(self);self.npc_steps.append(receipt)
        self._capture_completion()

    def record_movement_stop(self,receipt):
        self.validate()
        from native_skill_facts_action import Stopped
        if type(receipt)is not Stopped:raise ValueError('移动停止完成记录类型不符')
        receipt.validate(self);self.stops.append(receipt)
        self._capture_completion()

    def record_career_tick(self,receipt):
        self.validate()
        from native_career_tick_boundary import Completed
        if type(receipt)is not Completed:raise ValueError('职业周期完成记录类型不符')
        receipt.validate(self);self.career_ticks.append(receipt)
        self._capture_completion()

    def record_entry_expiry(self,receipt):
        self.validate()
        from native_entry_expiry_action import CompletedExpiry
        if type(receipt)is not CompletedExpiry:raise ValueError('Entry 到期完成记录类型不符')
        receipt.validate(self);self.expiries.append(receipt)
        self._capture_completion()

    def record_entry_sequence(self,receipt):
        self.validate()
        from native_entry_sequence_action import CompletedSequence
        if type(receipt)is not CompletedSequence:raise ValueError('重施放窗口完成记录类型不符')
        receipt.validate(self);self.sequence_views.append(receipt)
        self._capture_completion()

    def record_entry_town(self,receipt):
        self.validate()
        from native_entry_town_action import CompletedTown
        if type(receipt)is not CompletedTown:raise ValueError('镇派窗口完成记录类型不符')
        receipt.validate(self);self.town_views.append(receipt)
        self._capture_completion()

    def record_inventory(self,receipt):
        self.validate()
        from native_inventory_action import CompletedInventory
        if type(receipt)is not CompletedInventory:raise ValueError('背包完成记录类型不符')
        receipt.validate(self);self.inventories.append(receipt)
        self._capture_completion()

    def record_entry_fenghuo(self,receipt):
        self.validate()
        from native_entry_fenghuo_action import Completed
        if type(receipt)is not Completed:raise ValueError('风火完成记录类型不符')
        receipt.validate(self);self.fenghuo.append(receipt)
        self._capture_completion()

    def record_entry_summon(self,receipt):
        self.validate()
        from native_entry_summon_action import CompletedSummon
        if type(receipt)is not CompletedSummon:raise ValueError('召唤等待完成记录类型不符')
        receipt.validate(self);self.summons.append(receipt)
        self._capture_completion()

    def record_travel_ground(self,receipt):
        self.validate()
        from native_travel_action import CompletedGround
        if type(receipt)is not CompletedGround:raise ValueError('旅行落点完成记录类型不符')
        receipt.validate(self);self.travel_grounds.append(receipt)
        self._capture_completion()

    def record_entry_bianfu(self,receipt):
        self.validate()
        from native_entry_bianfu_action import CompletedBianfu
        if type(receipt)is not CompletedBianfu:raise ValueError('蝙蝠完成记录类型不符')
        receipt.validate(self);self.bianfu_steps.append(receipt)
        self._capture_completion()

    def record_entry_driver(self,receipt):
        self.validate()
        from native_entry_driver_action import Completed
        if type(receipt)is not Completed:raise ValueError('驱影完成记录类型不符')
        receipt.validate(self);self.driver_steps.append(receipt)
        self._capture_completion()

    def record_target_motion(self,receipt):
        self.validate()
        from native_target_motion_action import CompletedMotion
        if type(receipt)is not CompletedMotion:raise ValueError('目标路径完成记录类型不符')
        receipt.validate(self);self.target_motions.append(receipt)
        self._capture_completion()

    def record_entry_dedicated(self,receipt):
        self.validate()
        from native_entry_dedicated_action import CompletedDedicated
        if type(receipt)is not CompletedDedicated:raise ValueError('Skills 专用完成记录类型不符')
        receipt.validate(self);self.dedicated_steps.append(receipt)
        self._capture_completion()

    def record_recovery_medicine(self,receipt):
        self.validate()
        from native_recovery_medicine_action import CompletedMedicine
        if type(receipt)is not CompletedMedicine:raise ValueError('回复药品完成记录类型不符')
        receipt.validate(self);self.medicines.append(receipt)
        self._capture_completion()

    def record_entry_feique(self,receipt):
        self.validate()
        from native_entry_feique_action import Completed,CompletedRequest
        if type(receipt)not in(Completed,CompletedRequest):raise ValueError('飞雀完成记录类型不符')
        receipt.validate(self);self.feique_steps.append(receipt)
        self._capture_completion()

    def record_entry_gaibang(self,receipt):
        self.validate()
        from native_entry_gaibang_action import CompletedGaibang
        if type(receipt)is not CompletedGaibang:raise ValueError('丐帮绝学完成记录类型不符')
        receipt.validate(self);self.gaibang_steps.append(receipt)
        self._capture_completion()

    def record_skills_pending(self,receipt):
        self.validate()
        from native_skills_pending_action import CompletedPending
        if type(receipt)is not CompletedPending:raise ValueError('旧 Skills 待发完成记录类型不符')
        receipt.validate(self);self.skills_pending.append(receipt)
        self._capture_completion()

    def record_cultivation_expiry(self,receipt):
        self.validate()
        from native_cultivation_expiry_action import CompletedCultivationExpiry
        if type(receipt)is not CompletedCultivationExpiry:raise ValueError('物品到期完成记录类型不符')
        receipt.validate(self);self.cultivation_expiries.append(receipt)
        self._capture_completion()

    def record_fashion_expiry(self,receipt):
        self.validate()
        from native_fashion_expiry_action import CompletedFashionExpiry
        if type(receipt)is not CompletedFashionExpiry:raise ValueError('衣柜到期完成记录类型不符')
        receipt.validate(self);self.fashion_expiries.append(receipt)
        self._capture_completion()

    def record_children_background(self,receipt):
        self.validate()
        from native_children_background_action import CompletedChildrenBackground
        if type(receipt)is not CompletedChildrenBackground:raise ValueError('师妹后台完成记录类型不符')
        receipt.validate(self);self.children_background.append(receipt)
        self._capture_completion()

    def validate_completion(self):
        from native_career_lifecycle import runtime_stamp
        from native_dungeon_units import rows
        expected=self.before if self.completion is None else self.completion
        expected.validate()
        if runtime_stamp(self.entry)!=expected.lifecycle_stamp:
            raise ValueError('原动作完成凭据之后的职业阶段或生命周期已变化')
        current=dict(rows(self.owner))
        if set(current)!=set(expected.targets):raise ValueError('原动作完成凭据之后的目标集合已变化')
        for actor,(node,state)in expected.targets.items():
            if current[actor]is not node or node!=state:
                raise ValueError('原动作完成凭据之后的目标状态或身份已变化')


@dataclass(frozen=True)
class ActionRelay:
    _seal:object
    action:ActionRead
    snapshot:object
    receipts:tuple
    outcome:str

    def __deepcopy__(self,memo):return self

    def validate(self,window,owner,entry,context):
        a=self.action;s=self.snapshot
        if(self._seal is not _SEAL or _RELAYS.get(id(self))is not self or not a.finished or a.running or a.previous is not window
           or a.owner is not owner or a.entry is not entry or s.owner is not owner or s.entry is not entry
           or owner.store.state is not s.before_store or owner.terrain.player_history.cursor is not a.cursor
           or any(r not in owner.context['casts']for r in self.receipts)):
            raise ValueError('Original action relay requires its exact successful Store and installed state')
        a.boundary.validate(owner.document_mechanics);s.validate();a.validate_completion()
        for receipt in (*a.facts,*a.entry_steps,*a.tangmen,*a.purchases,*a.npc_steps,*a.stops,*a.career_ticks,*a.expiries,*a.sequence_views,*a.town_views,*a.inventories,*a.fenghuo,*a.summons,*a.sister_steps,*a.travel_grounds,*a.bianfu_steps,*a.driver_steps,*a.target_motions,*a.dedicated_steps,*a.medicines,*a.feique_steps,*a.gaibang_steps,*a.skills_pending,*a.cultivation_expiries,*a.fashion_expiries,*a.children_background,*a.shared_damage,*a.party_sources,*a.party_incoming):receipt.validate(a)
        durable_steps=any(receipt.committed for receipt in (*a.tangmen,*a.purchases,*a.npc_steps,*a.career_ticks,*a.inventories,*a.fenghuo,*a.travel_grounds,*a.bianfu_steps,*a.driver_steps,*a.medicines,*a.feique_steps,*a.gaibang_steps,*a.skills_pending,*a.cultivation_expiries,*a.fashion_expiries,*a.children_background,*a.shared_damage,*a.party_sources,*a.party_incoming))
        memory_steps=bool(a.facts or a.entry_steps or a.tangmen or a.purchases or a.npc_steps or a.stops or a.career_ticks or a.expiries or a.sequence_views or a.town_views or a.inventories or a.fenghuo or a.summons or a.sister_steps or a.travel_grounds or a.bianfu_steps or a.driver_steps or a.target_motions or a.dedicated_steps or a.medicines or a.feique_steps or a.gaibang_steps or a.skills_pending or a.cultivation_expiries or a.fashion_expiries or a.children_background or a.shared_damage or a.party_sources or a.party_incoming)
        if a.image_receipt is not None:
            a.image_receipt.validate(a)
            if self.outcome!='committed':raise ValueError('镜像回执缺少原存档')
            durable_steps=True
        if self.outcome=='uncommitted':
            if self.receipts or a.controls or a.incoming or a.resources or memory_steps or s.before_store is not a.before.before_store:
                raise ValueError('Uncommitted action relay changed the durable Store')
        elif self.outcome=='entry-only':
            if(self.receipts or a.controls or a.incoming or a.resources or durable_steps or not memory_steps
               or s.before_store is not a.before.before_store):raise ValueError('原步骤接力含未认证的存档变更')
        elif self.outcome=='committed':
            if not self.receipts and not a.controls and not a.incoming and not a.resources and not durable_steps:raise ValueError('Committed action relay lacks an original receipt')
            from native_dungeon_azhu_combat import validate
            for transition in a.controls:validate(transition,owner.store.state,after_store=True)
        else:raise ValueError('Unknown original action outcome')
        if context['scope']!=a.scope:raise ValueError('Original action relay scene changed')
        return a.boundary.received_ns


def perform(owner,boundary,previous,observation,callback,*args,resume=None):
    """Called by the Coordinator around its original request or phase callback."""
    if getattr(callback,'__self__',None)is not owner.c:
        raise ValueError('Original action callback must belong to its Coordinator')
    if active(owner)is not None:raise ValueError('Original action callbacks cannot overlap')
    action=ActionRead(_SEAL,owner,boundary,previous,observation)if resume is None else resume
    if resume is not None:
        from native_azhu_party_receiver import Receiver
        if(type(owner.document_mechanics)is not Receiver or action.owner is not owner
           or action.boundary is not boundary or action.previous is not previous
           or action.finished or action.running or callback!=owner.c._action_azhu_party_source):
            raise ValueError('共享阿筑来源等待须恢复原同一ActionRead')
    before_receipts=set(owner.context['casts'])
    prior_boundary=getattr(owner,'azhu_time_boundary',None)
    owner._action_read=action;action.entry._action_read=action;owner.azhu_time_boundary=action;action.running=True
    try:
        packets=callback(*args)
        action.validate()
        receipts=tuple(r for r in owner.context['casts']if r not in before_receipts and r.startswith('entry:'))
        if set(receipts)!=set(action.completed_entries):
            raise ValueError('Original Store receipt lacks the complete Entry installation receipt')
        durable_steps=any(receipt.committed for receipt in (*action.tangmen,*action.purchases,*action.npc_steps,*action.career_ticks,*action.inventories,*action.fenghuo,*action.travel_grounds,*action.bianfu_steps,*action.driver_steps,*action.medicines,*action.feique_steps,*action.gaibang_steps,*action.skills_pending,*action.cultivation_expiries,*action.fashion_expiries,*action.children_background,*action.shared_damage,*action.party_sources,*action.party_incoming))
        memory_steps=bool(action.facts or action.entry_steps or action.tangmen or action.purchases or action.npc_steps or action.stops or action.career_ticks or action.expiries or action.sequence_views or action.town_views or action.inventories or action.fenghuo or action.summons or action.sister_steps or action.travel_grounds or action.bianfu_steps or action.driver_steps or action.target_motions or action.dedicated_steps or action.medicines or action.feique_steps or action.gaibang_steps or action.skills_pending or action.cultivation_expiries or action.fashion_expiries or action.children_background or action.shared_damage or action.party_sources or action.party_incoming)
        outcome='committed'if receipts or action.controls or action.incoming or action.resources or durable_steps or action.image_receipt else'entry-only'if memory_steps else'uncommitted'
        if outcome=='uncommitted'and owner.store.state is not action.before.before_store:
            raise ValueError('Original action changed Store without a completed owned receipt')
        action.validate_completion()
        from native_career_event_read import EventReadWindow
        context=copy.deepcopy(action.before.context)
        powers=copy.deepcopy(owner.effect.powers);powers.update(owner.store.state.powers)
        context.update(position=action.position,wire_position=action.wire_position,powers=powers,now=action.at)
        snapshot=EventReadWindow(owner,action.entry,context)
        action.finished=True
        relay=ActionRelay(_SEAL,action,snapshot,receipts,outcome);_RELAYS[id(relay)]=relay
        return packets,relay
    finally:
        action.running=False;owner._action_read=None;action.entry._action_read=None;owner.azhu_time_boundary=prior_boundary
