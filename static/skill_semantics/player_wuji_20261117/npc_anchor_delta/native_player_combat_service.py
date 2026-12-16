"""原切磋关系和真实Entry主击的会话桥；不把真人写进NPC池。"""
from dataclasses import asdict
import copy
from native_player_combat_relation import Relations,ROOT,Rejected
from native_player_combat_transfer import Transfers,Prepared,TransferRejected,UncommittedStoreError,Packet as TransferPacket
from fashion_youyu_effects import _profile_hash
from native_player_combat_phase import preflight_source,prepare_source,validate_source,finish_source,validate_result
from native_player_combat_incoming import preflight_snapshot,attack_facts,Unsupported
from native_player_combat_skills import WEIMING,DRIVER,DAOSHENG,WUJI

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
        ready=(youyu is not None and not youyu.closed and c.world_mobs is youyu.host
                   and c.scene_ready and c.instance_id==0 and c.world_mobs.active())
        if not ready:
            if current is not None:current.close('session_unavailable');c.player_combat=None
            return None
        if current is not None:
            if(current.manager is self and current.entry is youyu.entry and current.host is youyu.host
               and current.lease is youyu.tx.lease and not current.closed):return current
            current.close('session_replaced');c.player_combat=None
        with self.registry.lock:
            # 原有鱼owner负责同一连接姿态和已发送579的发布，尚无有效姿态时继续等待。
            if not youyu.publish_current():return None
            current=Owner(self,c,youyu);c.player_combat=current
            return current


class Owner:
    def __init__(self,manager,c,youyu):
        self.manager=manager;self.c=c;self.host=youyu.host;self.entry=youyu.entry;self.lease=youyu.tx.lease
        self.closed=False;self.relations={};self.sources={};self.raw={};self.wuji_qisha={};self.wuji_area=None
        self.retry_at=0.;self.retry_error=None
        self.tx=manager.transfers.bind(self.lease,self.host,self.entry,snapshot=self._snapshot,
            validate_request=self._validate_request,prepare_target=self._prepare_target,prepare_source=self._prepare_source)

    @property
    def blocked(self):return self.wuji_area is not None or self.tx.blocked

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
        out=[]
        from native_player_combat_wuji_area import resume
        out.extend(resume(self))
        if self.manager.registry.clock()>=self.retry_at:
            try:
                out.extend(self.tx.poll());self.retry_error=None
            except UncommittedStoreError as error:
                self.retry_at=self.manager.registry.clock()+.25
                if self.retry_error!=str(error):
                    self.host.emit('player_combat_store_retry',actor=self.entry.actor,error=str(error),delay=.25)
                self.retry_error=str(error)
        with self.manager.registry.lock:
            if self.tx.active is not None:
                job=self.manager.transfers.jobs[self.tx.active]
                published=self.manager.relations.peers.views.get(self.lease.token)
                now=self.manager.registry.clock()
                if(job.status in('pending','target_committing')and now<job.request.deadline and published is not None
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
        from world_mob_combat import request_target,WorldCombatRejected
        try:target=request_target(request)
        except WorldCombatRejected as error:
            if request['spell_id']!=DRIVER or str(error)!='explicit_world_mob_target_required':raise
            target=0
        driver=None
        if request['spell_id']==DRIVER:
            from native_player_combat_driver import preflight_window
            driver=preflight_window(self.host,self.entry)
            if target not in(0,driver.target):raise ValueError('驱影只能攻击原父技能目标')
            target=driver.target
        if (target>>48)&15!=1:return None
        if self.blocked:raise ValueError('前一真人命中尚未完成')
        self.c.fashion_youyu.publish_current()
        relation=self.manager.relations.authorize(self.lease,target,root=request['spell_id'],flow=request['request_flow'],
            driver=driver,driver_owner=self if driver is not None else None)
        try:self.tx.preflight(relation.target)
        except TransferRejected:
            self.manager.relations.grants.pop(relation.token,None);raise
        previous=self.relations.get(target)
        if previous is not None:self.manager.relations.grants.pop(previous.token,None)
        self.relations[target]=relation
        check=preflight_snapshot(relation.target_snapshot,self.manager.registry.clock(),attack_facts(request['spell_id']))
        if not check['ready']:raise Unsupported((*check['blocked'],*check['required_quotes']))
        context=self.context(request['spell_id'],request['request_flow'],target)
        if driver is None:preflight_source(self.host,self.entry,context)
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
        if root==WUJI:
            from native_player_combat_wuji import cast_facts
            cast=self.host.casts.get((root,flow))
            if cast is None or cast.get('charged')is not True:out=cast_facts(self.entry,out)
        return out

    def accept(self,packet,phase,cast):
        if cast.get('player_relation')is None:return None
        if phase['kind']!='default':return [packet]
        key=f"player:{phase['root']}:{phase['flow']}:{phase['generation']}:{phase['ordinal']}"
        if key in self.sources or phase.get('done'):return []
        target=cast['entry_scope']['boss']
        # 付款已经改变源Entry的generation/state；主击只能绑定当前正式发布的快照。
        relation=(self.manager.relations.grants[phase['player_motion_relation']]
                  if 'player_motion_relation'in phase else None)
        if relation is None:
            self.c.fashion_youyu.publish_current()
            try:relation=self.manager.relations.authorize(self.lease,target,root=phase['root'],flow=phase['flow'])
            except ValueError as error:
                if(phase['root']!=ROOT or phase['ordinal']<=1
                   or str(error)not in('有鱼当前角色尚未发布原生快照','双方尚未确认送达原玩家入场通知')):raise
                from native_player_combat_heguang import phase_facts
                _,facts=phase_facts(self.entry,phase,dict(scope=self.entry.scope))
                with self.manager.registry.lock:
                    continuity=self.manager.relations.heguang_continuations.get(self.lease.token)
                if(not facts['zhenwu_empowered_heguang']or cast.get('hit')
                   or cast.get('player_heguang_completed')!=phase['ordinal']-1 or continuity is None
                   or continuity[3]!=phase['ordinal']or self.manager.registry.clock()>=continuity[4]):raise
                from native_career_action_owner import StaleOwnerPosition
                # 慢受方Store撤销过期姿态后，等其本人下一轮重发新样本；
                # 只复用原已付款phase的有界重试，不读取远端Entry或接受旧位置。
                raise StaleOwnerPosition(str(error))from error
            previous=self.relations.get(target)
            if previous is not None:self.manager.relations.grants.pop(previous.token,None)
            self.relations[target]=relation
            if phase['root']in(WEIMING,DAOSHENG)or phase['root']==WUJI and phase['ordinal']==1:
                phase['player_motion_relation']=relation.token
        context=self.context(phase['root'],phase['flow'],target)
        if phase['root']==WUJI and phase['ordinal']==1:
            from native_player_combat_wuji import prepare_phase
            prepared=prepare_phase(self,packet,phase,context)
            return []if prepared is None else[prepared[0],*prepared[1]]
        if phase['root']in(WEIMING,DAOSHENG):
            if phase['root']==WEIMING:from native_player_combat_weiming import prepare_phase
            else:from native_player_combat_daosheng import prepare_phase
            prepared=prepare_phase(self,packet,phase,context)
            if prepared is None:return []
            packet,_=prepared
            self.c.fashion_youyu.publish_current()
            previous=relation
            relation=self.manager.relations.authorize(self.lease,target,root=phase['root'],flow=phase['flow'])
            self.manager.relations.grants.pop(previous.token,None);self.relations[target]=relation
            phase['player_motion_relation']=relation.token
            context=self.context(phase['root'],phase['flow'],target)
        if phase['root']==WUJI:
            from native_player_combat_wuji import prepare_phase
            issued_packet=packet
            packet,_=prepare_phase(self,packet,phase,context)
            from native_player_combat_wuji_area import begin
            area_packets=begin(self,issued_packet,packet,phase,context)
            if area_packets is not None:return area_packets
        source=prepare_source(self.host,self.entry,phase,context)
        data=_encode_source(source)
        payload=dict(relation=relation.token,source_snapshot=relation.source_snapshot.signature,
                     source=data,rng=self.host.rng.getstate(),key=key)
        self.sources[key]=source;self.raw[key]=packet
        try:self.tx.submit(key,relation.target,payload,deadline=phase['expires'])
        except Exception:
            self.sources.pop(key);self.raw.pop(key);raise
        with self.manager.registry.lock:
            self.manager.relations.heguang_continuations.pop(self.lease.token,None)
            if hasattr(self.entry,'_player_heguang_continuation'):del self.entry._player_heguang_continuation
        return list(prepared[1])if phase['root']in(WEIMING,DAOSHENG)else[]

    def _validate_request(self,request):
        relation=self.manager.relations.grants.get(request.payload['relation'])
        if relation is None:raise TransferRejected('真人阶段关系已撤销')
        try:self.manager.relations.validate(relation,self.lease,check_snapshots=self.lease is relation.source)
        except Rejected as error:raise TransferRejected(str(error))from error
        if(request.source.lease_token!=relation.source.token or request.target.lease_token!=relation.target.token
           or request.payload['key']!=request.key):raise ValueError('真人阶段连接或身份改变')
        if relation.root==DRIVER and(request.payload.get('driver')!=relation.driver or relation.driver is None):
            raise ValueError('真人驱影Request必须绑定原已签发影子段')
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
            def install():
                draft.install()
                # 与实际安装和ACK同一临界区发表新状态，锁外写盘不暴露半提交视图。
                self.c.fashion_youyu.publish_current()
            return replace(draft,value=value,install=install)
        except (Unsupported,Rejected)as error:raise TransferRejected(str(error))from error

    def _prepare_source(self,request,ack):
        source=self.sources[request.key];e=self.entry;w=self.host
        self.tx.validate_ack(request,ack)
        # 受方Store已成功的ACK可跨切磋结束/受方离线；不重新借用已撤销关系授权。
        extra_effects=None;driver_visual=None;driver_window=None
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
            if source.facts['root']==DRIVER:
                from native_player_combat_driver import visuals,feedback
                visual_packets,driver_visual=visuals(source,result.facts)
                packets=[*visual_packets,feedback(raw),*packets[1:]]
            if changes:packets.append(build_unit_powers(e.actor,powers=changes))
            if source.facts['root']==WEIMING:
                from native_player_combat_weiming import source_effects
                extra_effects=source_effects(result,plan['quoted_at'])
                packets.extend(extra_effects.packets)
            def validate():
                validate_result(result)
                if extra_effects is not None:
                    from native_career_effects import validate as validate_effects
                    validate_effects(extra_effects)
        else:
            from skill_support import build_cast_failure
            result=None;changes={};packets=[build_cast_failure(source.phase['root'],source.phase['flow'])]
            def validate():validate_source(source,stage='settle')
        if source.facts['root']in(WEIMING,DAOSHENG):
            from native_player_combat_driver import window_change
            driver_window,window_packets=window_change(self,source,request,ack)
            packets.extend(window_packets)
        def install():
            if result is not None:
                if extra_effects is None:e.state=copy.deepcopy(result.state)
                else:
                    from native_career_effects import install as install_effects
                    install_effects(extra_effects)
                w.c.active[1].bag.effect_handler.powers.update(changes)
                w.rng.setstate(ack.value['after_rng'])
            if source.facts['root']==DRIVER:
                from native_player_combat_driver import install as install_driver
                install_driver(self,source,ack,driver_visual)
                from native_player_combat_wuji import record_qisha
                record_qisha(self,source,request,ack,result)
            else:
                source.phase['done']=True
                source.cast['hit']=source.phase['last']or not ack.accepted or ack.value['defeat']
                if source.facts['root']==ROOT:
                    source.cast['player_heguang_completed']=source.phase['ordinal']
                    if(ack.accepted and not source.phase['last']and not ack.value['defeat']):
                        self.manager.relations.retain_heguang(request)
                        if self.lease.token in self.manager.relations.heguang_continuations:
                            e._player_heguang_continuation=(self.manager.relations,self.lease.token)
                    if not ack.accepted or ack.value['defeat']:e.cancel('player_heguang_terminated')
            if source.facts['root']in(WEIMING,DAOSHENG):
                from native_player_combat_weiming import record
                record(self,source,request,ack)
                if driver_window is not None:
                    driver,window,marker=driver_window
                    driver.window=window;driver.marker=marker
            self.sources.pop(request.key);self.raw.pop(request.key)
            self.manager.relations.grants.pop(request.payload['relation'],None)
            if ack.accepted and ack.value['defeat']:self.manager.relations.finish(self.lease,'LOCAL_duel_defeat')
            # 源收益安装与释放保留态之间发表，其他连接不能清理中间旧视图。
            self.c.fashion_youyu.publish_current()
        return Prepared(None,validate,install,{},tuple(packets),changes)

    def close(self,reason):
        if self.closed:return
        self.tx.close(reason);self.manager.relations.close(self.lease)
        if self.wuji_area is not None:
            self.wuji_area.phase['done']=True;self.wuji_area.cast['hit']=True
        self.wuji_area=None
        self.sources.clear();self.raw.clear();self.relations.clear();self.closed=True
