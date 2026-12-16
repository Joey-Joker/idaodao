"""阿筑原位置窗口：Timeline、职业/盾/神兵及唯一Store共用草稿。

Event仅是时间轴产出；只有本窗口登记的AzhuHit有来袭权限。封存时重新
驱动Timeline并逐项匹配原事件、地面回答和真实防御事实，不接受末态覆盖。
"""
from dataclasses import dataclass,replace
import copy,hashlib,pickle
from native_dungeon_azhu import Timeline,Event

_SEAL=object()


class WindowPaused(ValueError):
    def __init__(self,reason):
        self.reason=reason;super().__init__('阿筑历史窗口暂停：'+reason)


def _hash(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


@dataclass(frozen=True)
class DrainResult:
    ready:bool
    packets:tuple=()
    window:object=None
    cursor:object=None


@dataclass(frozen=True)
class AzhuHit:
    seal:object
    window:object
    event:object
    view:object
    source_view:dict
    physical:tuple
    wire:tuple
    signature:str
    skill_id:int=66613
    ordinary_skill:int=0

    def __deepcopy__(self,memo):return self
    @property
    def controller(self):return self.window.mechanic
    @property
    def source(self):return self.controller.boss
    @property
    def source_actor(self):return self.source['actor']
    @property
    def serial(self):return self.window.before['serial']
    @property
    def receipt(self):return 'azhu-history:'+self.event.identity
    @property
    def actors(self):return(self.source_actor,)
    def _digest(self):
        return _hash((self.event,self.view.signature,self.source_view,self.physical,self.wire,self.window.scope,self.window.before))
    def validate(self):
        w=self.window
        if(self.seal is not _SEAL or w.hits.get(self.event.identity)is not self
           or type(self.event)is not Event or self.event.kind not in('fan','flower')
           or self._digest()!=self.signature):raise ValueError('阿筑来袭不是原历史窗口签发的完整事件')
        w.validate();self.view.validate(w.read.entry)
        # 连续接触时刻与纳秒接收历史的舍入表示不同；两者都必须来自同一
        # 原Batch，不能拿浮点坐标全等代替原事件身份及封存时几何重放。
        if(not any(event is self.event for event in w.timeline.events)or self.view.at!=w.at(self.event)
           or self.view.position!=w.read.batch.position_at(round(self.view.at*1_000_000_000))['physical']):
            raise ValueError('阿筑事件时刻/位置与原历史不符')
        if self.source_view!=self.view.targets[self.source_actor]or self.source_view['hp'][0]<=0:
            raise ValueError('阿筑历史来源视图不符')
        return self
    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();hp=(defender.hp,defender.max_hp);dp=(defender.dingli,defender.max_dingli)
        if defender.actor_id!=self.view.window.entry.actor or hp!=self.view.powers[0]:raise ValueError('阿筑原受方HP事实不符')
        damage=min(hp[0],self.event.damage);after=(hp[0]-damage,hp[1])
        return dict(policy='offline-document-hazard-v1',environmental=True,original_server_formula=False,
            caster=self.source_actor,target=defender.actor_id,skill_id=self.skill_id,expected_hp=hp,new_hp=after,
            expected_dingli=dp,new_dingli=dp,damage=damage,incoming_damage=self.event.damage,
            incoming_complete=True,incoming_quote_mode=incoming,dingli_damage=0,killed=after[0]==0,non_damaging=False,
            hits=[dict(skill_id=self.skill_id,hit=True,blocked=False,critical=False,hit_chance=1.,block_chance=0.,
                incoming_damage=self.event.damage,damage=damage,new_hp=after[0],new_dingli=dp[0],dingli_damage=0)],
            document_receipt=self.receipt,hazard_actors=self.actors,
            notes=['资料阿筑'+self.event.kind+'；LOCAL连续几何与服务器接收历史，普通招式载体66613'])


def fully_avoided(plan):
    """只读实际免伤/完整取消事实；盾吸收和最终HP差不代表规避。"""
    career=plan.stages[0].transition;mods=career.modifiers
    if(any(a['kind']=='prevent_damage' or a['kind']=='cancel_incoming_damage' and a.get('amount',0)>=plan.original_damage
           for a in career.batch.actions)
       or any(mods.get(k)==0 for k in('incoming_damage_multiplier','damage_taken_multiplier','damage_multiplier'))
       or 'team_liyuan_source'in mods or 'conglong_team_mowu_sources'in mods):return True
    for stage in plan.stages[1:]:
        step=stage.controller
        if step.kind=='qls' and step.qls_runtime.scope==plan.scope and step.wall_at<step.qls_runtime.invulnerable_until:
            return True
    return False


def _replace_store(target,source):
    mechanics=target.travel['instance']['mechanics']
    if source.travel['instance']['mechanics']!=mechanics:raise ValueError('职业来袭修改了未授权的阿筑机制状态')
    target.__dict__.update(copy.deepcopy(vars(source)))
    target.travel['instance']['mechanics']=mechanics
    return target


class Replay:
    def __init__(self,window,store):
        self.window=window;self.draft=store
        from native_azhu_party_timeline import create
        self.timeline=create(window,store)
        self.generator=self.timeline.run_history(window.read.batch,start_ns=window.start_ns);self.index=0;self.reply=None;self.awaiting=False

    def sync_targets(self,targets,changed):
        from native_azhu_party_timeline import ReceiverTimeline
        if type(self.timeline)is ReceiverTimeline:
            self.timeline.sync_targets(targets)
            if self.timeline.complete and self.timeline.boss_actor in changed:
                # 还原只读首领快照时清除中间帧的变更，保留目标身份供停步反馈与代次校验。
                changed[self.timeline.boss_actor].clear()
            return
        actor=self.window.mechanic.boss['actor'];s=self.timeline.state
        values=dict(dingli=(s['dp'],self.window.mechanic.spec['max_dp']),enemy=not s['closed'],visible=True)
        for key,value in values.items():
            if targets[actor].get(key)!=value:targets[actor][key]=value;changed.setdefault(actor,set()).add(key)

    def before(self,plan,store):
        if self.awaiting:_replace_store(self.draft,store)
        while True:
            try:event=self.generator.send(self.reply)
            except StopIteration:raise ValueError('阿筑回放提前结束')
            self.reply=None
            expected,response=self.window.transcript[self.index];self.index+=1
            if event!=expected:raise ValueError('阿筑时间轴回放事件不符')
            if event.kind in('fan','flower','gold'):
                if event.kind=='gold':
                    from native_dungeon_azhu_gold import Proposal,replay
                    if type(plan)is not Proposal or plan.event_id!='azhu-gold:'+event.identity or response is not None:
                        raise ValueError('阿筑金扇回放缺少原提案')
                    replay(plan)
                elif plan.event_id!='azhu-history:'+event.identity or response!=fully_avoided(plan):
                    raise ValueError('阿筑来袭与实际完整规避回放不符')
                self.reply=response;self.awaiting=True;return self.draft
            self.reply=copy.deepcopy(response)

    def finish(self,store):
        if self.awaiting:_replace_store(self.draft,store)
        while True:
            try:event=self.generator.send(self.reply)
            except StopIteration:break
            self.reply=None
            if self.index>=len(self.window.transcript):raise ValueError('阿筑回放产生未记录事件')
            expected,response=self.window.transcript[self.index];self.index+=1
            if event!=expected or event.kind in('fan','flower','gold'):raise ValueError('阿筑完整窗口缺少原结算事件')
            self.reply=copy.deepcopy(response)
        if self.index!=len(self.window.transcript):raise ValueError('阿筑窗口含时间轴未产生的事件')
        self.draft.travel['instance']['mechanics']['state']['serial']=self.window.before['serial']+1
        return self.draft


class Window:
    def __init__(self,mechanic,entry,context,*,previous=None,relay=None):
        from native_career_event_read import EventReadWindow
        self.mechanic=mechanic;self.scope=mechanic.bound_scope;self.before=copy.deepcopy(mechanic.state)
        self.read=EventReadWindow(mechanic.r,entry,context,previous=None if previous is None else previous.read,relay=relay)
        self.read.mechanism=self;self.draft=self.read.working_store
        self.start_ns=max(self.read.cursor.received_ns,round(self.read.since*1_000_000_000))
        from native_azhu_party_history import owner_hub
        from native_azhu_party_receiver import Receiver
        from native_azhu_party_timeline import create
        self.party_hub=mechanic.hub if type(mechanic)is Receiver else owner_hub(mechanic.r)
        self.party_snapshot=None;self.party_frames=None;self.party_signature=None
        self.timeline=create(self,self.draft)
        self.generator=None;self.transcript=[];self.hits={};self.ground=None;self.event=None;self.reply=None
        self.complete=False;self.sealed=None;self.proposed=None;self.cancelled=False;self.installed=False

    def validate(self):
        m=self.mechanic
        from native_azhu_party_receiver import Receiver
        receiver=type(m)is Receiver
        if receiver:m.validate_source()
        if(self.cancelled or m.r.document_mechanics is not m or m.scope()!=self.scope or not receiver and m.r.boss is not m.boss
           or m.state!=self.before):raise ValueError('阿筑窗口原遭遇已变化')
        if self.start_ns!=max(self.read.cursor.received_ns,round(self.read.since*1_000_000_000)):
            raise ValueError('阿筑窗口原恢复时刻已变化')
        return True

    def bind_history(self,batch):
        self.validate()
        if self.party_hub is not None:
            from native_azhu_party_receiver import Receiver
            from native_azhu_party_history import digest
            if type(self.mechanic)is Receiver:
                self.party_frames=self.party_hub.segment(self.start_ns,batch.after.received_ns)
                self.party_signature=digest(self.party_frames)
            else:
                self.party_snapshot=self.party_hub.snapshot(self.start_ns,batch.after.received_ns)
                self.party_signature=self.party_snapshot.signature
                # 待落地目标必须有原真实右端，先等待再启动不可回退的generator。
                for mark in self.before['marks']:
                    at_ns=self.start_ns+round((mark['due']-self.before['elapsed'])*1_000_000)
                    if at_ns>batch.after.received_ns:continue
                    from native_azhu_party_yanwu import target_of
                    participant=target_of(mark)
                    if participant in self.party_snapshot.living(at_ns):
                        path=self.party_snapshot.paths.get(participant)
                        if path is None or path.after.received_ns<at_ns:
                            from npc_position_history import HistoryPaused
                            raise HistoryPaused('azhu-party-await-sample',actor=participant.actor)
        self.read.bind_history(batch);self.read.bind_defense()
        self.generator=self.timeline.run_history(batch,start_ns=self.start_ns)

    def at(self,event):
        from native_azhu_party_timeline import ReceiverTimeline
        if type(self.timeline)is ReceiverTimeline:
            return self.timeline.event_ns[event.identity]/1_000_000_000
        received_ns=self.start_ns+round((event.at-self.before['elapsed'])*1_000_000)
        return received_ns/1_000_000_000

    def accept_store(self,store):return _replace_store(self.draft,store)

    def _sync_targets(self):
        from native_azhu_party_timeline import ReceiverTimeline
        if type(self.timeline)is ReceiverTimeline:
            self.timeline.sync_targets(self.read.working_targets)
            return
        s=self.timeline.state
        self.read.working_targets[self.mechanic.boss['actor']].update(dingli=(s['dp'],self.mechanic.spec['max_dp']),enemy=not s['closed'],visible=True)

    def _hit(self,event):
        with self.read.preparation():return self._prepare_hit(event)

    def _prepare_hit(self,event):
        from native_career_event_read import get
        from native_career_incoming import bind
        from native_dungeon_units import position
        import native_career_action_owner as actions
        r=self.mechanic.r;e=self.read.entry;self._sync_targets();context=self.read.frame(self.at(event));view=get(e,context)
        source=copy.deepcopy(view.targets[self.mechanic.boss['actor']]);physical,wire=position(source,view.at)
        hit=AzhuHit(_SEAL,self,event,view,source,tuple(physical),tuple(wire),'')
        hit=replace(hit,signature=hit._digest());self.hits[event.identity]=hit
        c=bind(r,e,context,attacker=hit.source_actor,skill=hit.skill_id,flow=(len(self.hits)-1)%65536,
            action_owner=actions,environment_source=hit)
        from native_dungeon_damage import player_from_profile
        player=player_from_profile(r.c.profile,e.actor,hp=view.powers[0],dingli=view.powers.get(3,(0,0)),position=view.position)
        defender=c.pre_quote_stats(e.modify_combatant(player,context=c.context))
        c.attach_environment_quote(hit.quote(defender,incoming=True))
        plan=self.read.evaluate(c,hit.receipt)
        return fully_avoided(plan)

    def resume(self):
        self.validate();self.read.validate()
        if self.complete:return True
        if self.generator is None:raise ValueError('阿筑窗口尚未绑定位置历史')
        if self.ground is not None:
            terrain=self.mechanic.r.terrain
            result=terrain.take(self.ground)
            # 桥的新查询会清理过期ticket，原窗口仍按自身查询期限结束等待。
            if result is None and terrain.clock()<self.ground_deadline:return False
            if result is None or result.get('timeout'):
                self.cancel();raise WindowPaused('ground-timeout')
            self.reply=result['points'];self.transcript.append((self.event,copy.deepcopy(self.reply)))
            self.ground=None;self.event=None
        while True:
            try:event=self.generator.send(self.reply)
            except StopIteration:
                self.complete=True;self.draft.travel['instance']['mechanics']['state']['serial']=self.before['serial']+1
                self._sync_targets()
                return True
            self.reply=None
            if event.kind=='ground':
                r=self.mechanic.r
                wire=self.read.batch.position_at(round(self.at(event)*1_000_000_000))['wire']
                from npc_terrain import HEIGHT_QUERY_SECONDS
                self.ground_deadline=r.terrain.clock()+HEIGHT_QUERY_SECONDS
                query=r.terrain.request(r.c.npcs.scene,self.read.entry.actor,r.context['map_id'],event.points,
                    round(wire[2]))
                if query is None:
                    self.cancel();raise WindowPaused('ground-unavailable')
                self.ground=query;self.event=event;return False
            if event.kind in('fan','flower'):self.reply=self._hit(event)
            elif event.kind=='gold':
                from native_dungeon_azhu_gold import prepare
                with self.read.preparation():
                    self._sync_targets();context=self.read.frame(self.at(event));prior=self.read.gold[-1].rng_after if self.read.gold else None
                    self.read.accept_gold(prepare(self,event,context,rng_state=prior))
            elif event.kind!='cue':raise ValueError('未知阿筑时间轴事件')
            self.transcript.append((event,copy.deepcopy(self.reply)))

    def fingerprint(self):
        if self.party_snapshot is not None:self.party_snapshot.validate()
        if self.party_frames is not None:
            from native_azhu_party_history import digest
            if digest(self.party_frames)!=self.party_signature:raise ValueError('共享阿筑封存机关批次被修改')
        return _hash((self.scope,self.before,self.start_ns,self.transcript,self.complete,self.party_signature))

    def replay(self,store):
        self.validate()
        if not self.complete or self.ground is not None:raise ValueError('阿筑窗口尚未完成，不能封存')
        return Replay(self,store)

    def seal(self):
        if self.proposed is None:
            if not self.complete:raise ValueError('阿筑窗口尚未完成')
            self.sealed=self.fingerprint();self.proposed=self.read.seal()
        return self.proposed

    def commit(self):
        from native_career_event_team_source import commit_guard
        draft=self.seal();packets=[]
        def install():
            result=self.read.install_after_store(draft);packets.extend(result['packets']);self.installed=True
        with commit_guard(self.read.team_source):
            if self.party_hub is not None:self.party_hub.validate()
            self.read.validate_result(draft)
            self.read.history.commit(self.read.batch,lambda:self.mechanic.r._commit(draft,after_store=install))
            if self.party_hub is not None:
                from native_azhu_party_receiver import Receiver
                if type(self.mechanic)is Receiver:
                    self.party_hub.life_installed(self)
                    self.party_hub.acknowledge(self.mechanic.member,self.read.batch.after.received_ns)
                else:self.party_hub.committed(self)
        return DrainResult(True,tuple(packets),self,self.read.history.cursor)

    def cancel(self):
        self.cancelled=True
        if self.ground is not None:
            bridge=self.mechanic.r.terrain
            with bridge.lock:bridge.waiting.pop(self.ground,None);bridge.results.pop(self.ground,None)
        if self.generator is not None:self.generator.close()
