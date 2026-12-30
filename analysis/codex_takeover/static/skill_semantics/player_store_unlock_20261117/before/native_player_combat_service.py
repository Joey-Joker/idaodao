"""原切磋关系和真实Entry主击的会话桥；不把真人写进NPC池。"""
from dataclasses import asdict
import copy
from native_player_combat_relation import Relations,ROOT,Rejected
from native_player_combat_transfer import Transfers,Prepared,TransferRejected,UncommittedStoreError,Packet as TransferPacket
from fashion_youyu_effects import _profile_hash
from native_player_combat_phase import preflight_source,prepare_source,validate_source,finish_source,validate_result
from native_player_combat_incoming import preflight_snapshot,ATTACK_FACTS,Unsupported

PENDING_VISIBILITY_SECONDS=.5 # LOCAL：等待主击回执时真实姿态的最小发布间隔。


def _encode_source(source):
    return dict(caster=asdict(source.caster),career=asdict(source.career_modifiers),
                event=asdict(source.event_modifiers)if source.event_modifiers is not None else None,
                facts=copy.deepcopy(source.facts))


def _decode_source(data):
    from native_dungeon_damage import Combatant,CombatStats
    from native_career_damage_modifiers import PhaseModifiers
    from native_skill_event_modifiers import EventModifiers,Identity,Operand,Diagnostic
    caster=copy.deepcopy(data['caster']);caster['stats']=CombatStats(**caster['stats'])
    event=data['event']
    if event is not None:
        event=copy.deepcopy(event);event['identity']=Identity(**event['identity'])
        event['operands']=tuple(Operand(**item)for item in event['operands'])
        event['diagnostics']=tuple(Diagnostic(**item)for item in event['diagnostics'])
        event=EventModifiers(**event)
    return Combatant(**caster),PhaseModifiers(**data['career']),event


class Service:
    def __init__(self,casts):
        self.casts=casts;self.relations=Relations(casts);self.transfers=Transfers(self.relations.registry)
        self.relations.transfers=self.transfers
        self.registry=self.relations.registry

    def bind_session(self,c):
        current=c.player_combat;youyu=c.fashion_youyu
        with self.registry.lock:
            ready=(youyu is not None and not youyu.closed and c.world_mobs is youyu.host
                   and c.scene_ready and c.instance_id==0 and c.world_mobs.active())
            if not ready:
                if current is not None:current.close('session_unavailable');c.player_combat=None
                return None
            if current is not None:
                if(current.manager is self and current.entry is youyu.entry and current.host is youyu.host
                   and current.lease is youyu.tx.lease and not current.closed):return current
                current.close('session_replaced');c.player_combat=None
            # 原有鱼owner负责同一连接姿态和已发送579的发布，尚无有效姿态时继续等待。
            if not youyu.publish_current():return None
            current=Owner(self,c,youyu);c.player_combat=current
            return current


class Owner:
    def __init__(self,manager,c,youyu):
        self.manager=manager;self.c=c;self.host=youyu.host;self.entry=youyu.entry;self.lease=youyu.tx.lease
        self.closed=False;self.relations={};self.sources={};self.raw={}
        self.retry_at=0.;self.retry_error=None
        self.tx=manager.transfers.bind(self.lease,self.host,self.entry,snapshot=self._snapshot,
            validate_request=self._validate_request,prepare_target=self._prepare_target,prepare_source=self._prepare_source)

    @property
    def blocked(self):return self.tx.blocked

    def relation_for(self,actor):return self.relations.get(actor)

    def _snapshot(self):
        e=self.entry;w=self.host;powers=dict(w.c.active[1].bag.effect_handler.powers);powers.update(w.store.state.powers)
        # 不把自然流逝的clock或新地形采样计入保留态；技能状态、资源与RNG必须保持。
        return dict(scope=(e.actor,w.map_id,w.scene,0),profile_sha=_profile_hash(e.profile),
            entry_id=id(e),generation=e.generation,serial=e.serial,cancellation=e.cancellation_serial,
            state=copy.deepcopy(e.state),powers=copy.deepcopy(powers),rng=w.rng.getstate(),
            cooldowns=dict(w.cooldowns))

    def request(self,mid,raw):
        return self.manager.relations.request(self.lease,mid,raw)

    def poll(self):
        with self.manager.registry.lock:
            out=[];before_store=self.host.store.state;before_source=self.tx.active
            if self.manager.registry.clock()>=self.retry_at:
                try:
                    out.extend(self.tx.poll());self.retry_error=None
                except UncommittedStoreError as error:
                    self.retry_at=self.manager.registry.clock()+.25
                    if self.retry_error!=str(error):
                        self.host.emit('player_combat_store_retry',actor=self.entry.actor,error=str(error),delay=.25)
                    self.retry_error=str(error)
            if(self.host.store.state is not before_store or before_source is not None and self.tx.active is None):
                # 只在本次真实提交/ACK安装后发布新状态；空poll和普通NPC不增加快照。
                # 发布在释放保留态的同一临界区，切磋清理不能看见中间的旧视图。
                self.c.fashion_youyu.publish_current()
            elif self.tx.active is not None:
                job=self.manager.transfers.jobs[self.tx.active]
                published=self.manager.relations.peers.views.get(self.lease.token)
                now=self.manager.registry.clock()
                if(job.status=='pending'and now<job.request.deadline and published is not None
                   and now-published[1]>=PENDING_VISIBILITY_SECONDS):
                    # 只更新本owner当前真实视图；Request内的DEFAULT来源快照不替换。
                    # 缺少新鲜Terrain时沿原publish_current撤销视图，不刷新旧样本时间。
                    self.c.fashion_youyu.publish_current()
            out.extend(self.manager.relations.poll(self.lease))
            return out

    def send(self,connection,packet):
        from native_player_combat_relation import Packet as RelationPacket
        if type(packet)is TransferPacket:return self.tx.send(connection,packet)
        if type(packet)is RelationPacket:return self.manager.relations.send(self.lease,connection,packet)
        return False

    def preflight(self,request):
        from world_mob_combat import request_target
        target=request_target(request)
        if (target>>48)&15!=1:return None
        if self.blocked:raise ValueError('前一真人命中尚未完成')
        self.c.fashion_youyu.publish_current()
        relation=self.manager.relations.authorize(self.lease,target,root=request['spell_id'],flow=request['request_flow'])
        try:self.tx.preflight(relation.target)
        except TransferRejected:
            self.manager.relations.grants.pop(relation.token,None);raise
        previous=self.relations.get(target)
        if previous is not None:self.manager.relations.grants.pop(previous.token,None)
        self.relations[target]=relation
        check=preflight_snapshot(relation.target_snapshot,self.manager.registry.clock(),ATTACK_FACTS)
        if not check['ready']:raise Unsupported((*check['blocked'],*check['required_quotes']))
        context=self.context(request['spell_id'],request['request_flow'],target)
        preflight_source(self.host,self.entry,context)
        return relation

    def context(self,root,flow,target):
        relation=self.relation_for(target)
        if relation is None:raise ValueError('原真人cast关系不可用')
        self.manager.relations.validate(relation,self.lease)
        own=self.c.fashion_youyu.tx.context()
        other=relation.target_snapshot if target==relation.target.actor else relation.source_snapshot
        out=dict(own,root=root,spell=root,flow=flow,target=target,target_powers=copy.deepcopy(other.context['powers']),
            target_position=tuple(other.context['position']),target_is_player=True,target_is_enemy=True,
            target_is_boss=False,target_is_head=False,target_is_elite=False,battle=True)
        import math
        out['distance']=math.dist(out['position'][:3],out['target_position'][:3])
        return out

    def accept(self,packet,phase,cast):
        if cast.get('player_relation')is None:return None
        if phase['kind']!='default':return [packet]
        key=f"player:{phase['root']}:{phase['flow']}:{phase['generation']}:{phase['ordinal']}"
        if key in self.sources or phase.get('done'):return []
        target=cast['entry_scope']['boss']
        # 付款已经改变源Entry的generation/state；主击只能绑定当前正式发布的快照。
        self.c.fashion_youyu.publish_current()
        relation=self.manager.relations.authorize(self.lease,target,root=phase['root'],flow=phase['flow'])
        previous=self.relations.get(target)
        if previous is not None:self.manager.relations.grants.pop(previous.token,None)
        self.relations[target]=relation
        context=self.context(phase['root'],phase['flow'],target)
        source=prepare_source(self.host,self.entry,phase,context)
        data=_encode_source(source)
        payload=dict(relation=relation.token,source_snapshot=relation.source_snapshot.signature,
                     source=data,rng=self.host.rng.getstate(),key=key)
        self.sources[key]=source;self.raw[key]=packet
        try:self.tx.submit(key,relation.target,payload,deadline=phase['expires'])
        except Exception:
            self.sources.pop(key);self.raw.pop(key);raise
        return []

    def _validate_request(self,request):
        relation=self.manager.relations.grants.get(request.payload['relation'])
        if relation is None:raise TransferRejected('真人阶段关系已撤销')
        try:self.manager.relations.validate(relation,self.lease,check_snapshots=self.lease is relation.source)
        except Rejected as error:raise TransferRejected(str(error))from error
        if(request.source.lease_token!=relation.source.token or request.target.lease_token!=relation.target.token
           or request.payload['key']!=request.key):raise ValueError('真人阶段连接或身份改变')
        if self.lease is relation.source:
            source=self.sources[request.key];validate_source(source)
            if request.payload['source']!=_encode_source(source)or request.payload['rng']!=self.host.rng.getstate():
                raise ValueError('真人主击原数值或RNG已改变')
            if request.payload['source_snapshot']!=relation.source_snapshot.signature:
                raise ValueError('真人主击已封存来源快照改变')
        else:self.relations[relation.source.actor]=relation

    def _prepare_target(self,request):
        from native_player_combat_receiver import prepare
        relation=self.manager.relations.grants[request.payload['relation']]
        try:
            if not self.c.fashion_youyu.publish_current():raise TransferRejected('原切磋受方当前姿态不可用')
            current=self.manager.casts.snapshots[self.lease.token]
            relation=self.manager.relations.refresh_target(relation,self.lease,current,request)
            self.relations[relation.source.actor]=relation
            caster,career,event=_decode_source(request.payload['source'])
            draft=prepare(self.host,self.entry,relation,caster=caster,event_modifiers=event,
                career_modifiers=career,rng_state=request.payload['rng'],event_id=request.token,
                source_facts=request.payload['source']['facts'])
            value=dict(draft.value,quotation=dict(request=request.token,key=request.key,relation=relation.token,
                quotation_id=relation.quotation_id,source=vars(request.source),target=vars(request.target),
                source_snapshot=relation.source_snapshot.signature,target_snapshot=current.signature,
                target_scope=tuple(current.context['scope']),target_entry=current.entry_id))
            from dataclasses import replace
            return replace(draft,value=value)
        except (Unsupported,Rejected)as error:raise TransferRejected(str(error))from error

    def _prepare_source(self,request,ack):
        source=self.sources[request.key];e=self.entry;w=self.host
        self.tx.validate_ack(request,ack)
        # 受方Store已成功的ACK可跨切磋结束/受方离线；不重新借用已撤销关系授权。
        if ack.accepted:
            receipt=ack.value['quotation']
            if(receipt['request']!=request.token or receipt['key']!=request.key
               or receipt['relation']!=request.payload['relation']or not receipt['quotation_id']
               or receipt['source']!=vars(request.source)or receipt['target']!=vars(request.target)
               or receipt['source_snapshot']!=request.payload['source_snapshot']or not receipt['target_snapshot']
               or receipt['target_scope']!=request.target.scope or receipt['target_entry']!=request.target.entry_id):
                raise ValueError('玩家当前状态命中回执与原Request身份不符')
            result=finish_source(source,ack.value['plan'],target_facts=ack.value['target_facts']);changes=dict(result.changes)
            from native_dungeon_packets import append_damage_feedback,build_unit_powers
            plan=ack.value['plan'];raw=self.raw[request.key]
            hit=plan['hits'][0]
            if hit['hit']and plan['damage']>0:
                raw=append_damage_feedback(raw,[(plan['target'],plan['damage'],plan['new_hp'][0],int(hit['critical']))])
            packets=[raw,build_unit_powers(plan['target'],hp=plan['new_hp'],dingli=plan['new_dingli'])]
            if changes:packets.append(build_unit_powers(e.actor,powers=changes))
            def validate():validate_result(result)
        else:
            from skill_support import build_cast_failure
            result=None;changes={};packets=[build_cast_failure(ROOT,source.phase['flow'])]
            def validate():validate_source(source,stage='settle')
        def install():
            if result is not None:
                e.state=copy.deepcopy(result.state);w.c.active[1].bag.effect_handler.powers.update(changes)
                w.rng.setstate(ack.value['after_rng'])
            source.phase['done']=True;source.cast['hit']=True
            self.sources.pop(request.key);self.raw.pop(request.key)
            self.manager.relations.grants.pop(request.payload['relation'],None)
            if ack.accepted and ack.value['defeat']:self.manager.relations.finish(self.lease,'LOCAL_duel_defeat')
        return Prepared(None,validate,install,{},tuple(packets),changes)

    def close(self,reason):
        if self.closed:return
        self.tx.close(reason);self.manager.relations.close(self.lease)
        self.sources.clear();self.raw.clear();self.relations.clear();self.closed=True
