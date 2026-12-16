"""原切磋邀请与指定真人对手授权；普通自由模式保护来源尚未闭合。

只有真实连接各自发送成功的579和4652开始通知建立可攻击关系。
准备5秒沿原INSTANCE.10012；邀请超时10秒是明确的LOCAL规则。
"""
from dataclasses import dataclass,replace
import uuid,copy
from fashion_youyu_effects import _check as check_snapshot
from native_raid_team import TeamRejected
from native_local_server import wire
import native_player_combat_protocol as protocol

_SEAL=object()
from native_player_combat_skills import HEGUANG as ROOT,WEIMING,DRIVER,DAOSHENG
PREPARE_SECONDS=5.
INVITE_SECONDS=10.


class Rejected(ValueError):pass


@dataclass(frozen=True)
class Relation:
    seal:object
    service:object
    token:str
    source:object
    target:object
    source_snapshot:object
    target_snapshot:object
    duel:str
    root:int
    flow:int
    request_token:str|None=None
    quotation_id:str|None=None
    driver:dict|None=None
    driver_signature:str|None=None
    heguang:tuple|None=None
    daosheng:str|None=None


@dataclass
class Duel:
    token:str
    inviter:object
    invitee:object
    keys:tuple
    expires:float
    accepted:bool=False
    starts:float|None=None
    started:set=None
    queued:bool=False


@dataclass(frozen=True)
class Frame:
    seal:object
    service:object
    recipient:object
    binding:tuple
    body:bytes
    kind:str
    token:object=None


class Packet(bytes):
    def __new__(cls,frame):
        value=super().__new__(cls,frame.body);value.frame=frame;return value


class Relations:
    def __init__(self,casts):
        self.casts=casts;self.peers=casts.transactions.peers;self.registry=self.peers.registry
        self.modes={};self.duels={};self.members={};self.pending={};self.sent_pk={};self.grants={}
        self.transfers=None;self.heguang_continuations={}

    def retain_heguang(self,request):
        """成功ACK的下一道只保留两秒关系生命期；不复用旧姿态报价。"""
        job=self.transfers.jobs[request.token];self.transfers._check(job)
        facts=job.request.payload['source']['facts'];grant=self.grants.get(job.request.payload['relation'])
        # 已提交命中可在受方离场后结算收益；撤销的切磋不续开下一道。
        if grant is None:return
        if(job.status!='acknowledged'or not job.target_committed or not job.ack.accepted
           or job.ack.value['defeat']or grant.root!=ROOT or facts.get('zhenwu_empowered_heguang')is not True
           or facts['ordinal']not in(1,2)or facts['last_phase']is not False):
            raise ValueError('和光续道须有原已提交且非末道的成功回执')
        self.heguang_continuations[grant.source.token]=(grant.duel,request.source,request.target,
            facts['ordinal']+1,self.registry.clock()+2.)

    def _awaiting_heguang_view(self,duel):
        for token,item in tuple(self.heguang_continuations.items()):
            if item[0]!=duel.token:continue
            if self.registry.clock()>=item[4]:self.heguang_continuations.pop(token);continue
            self.transfers._live(item[1]);self.transfers._live(item[2])
            if(duel.started!={item[1].lease_token,item[2].lease_token}
               or self.members.get(item[1].lease_token)!=duel.token
               or self.members.get(item[2].lease_token)!=duel.token):
                raise Rejected('冲盈和光后续段关系生命周期改变')
            if any(binding.lease_token not in self.peers.views for binding in item[1:3]):return True
        return False

    def _pair_lifetime(self,a,b):
        views=[]
        for participant in(a,b):
            peer=self.registry._peer(participant)
            published=self.peers.views.get(participant.token)
            if published is None:raise Rejected('原切磋玩家视图生命周期已撤销')
            view=published[0]
            if not peer.ready or view.scope!=(participant.actor,peer.member['map_id'],peer.scene,peer.member.get('instance',0)):
                raise Rejected('原切磋玩家场景生命周期已改变')
            views.append(view)
        return tuple(views)

    def _pending_duel(self,duel):
        manager=self.transfers
        if manager is None:return False
        for source,target in((duel.inviter,duel.invitee),(duel.invitee,duel.inviter)):
            token=manager.reserved.get(source.token)
            if token is None:continue
            job=manager.jobs[token];request=job.request
            pending=job.status=='pending'and self.registry.clock()<request.deadline
            committing=job.status=='target_committing'
            committed=job.status in('target_committed','acknowledged')and job.target_committed
            if not(pending or committing or committed)or request.target.lease_token!=target.token:continue
            grant=self.grants.get(request.payload['relation'])
            if grant is None or grant.duel!=duel.token:continue
            manager._check(job);manager._live(request.source);manager._live(request.target)
            return grant,job
        return False

    def _reservation(self,grant):
        manager=self.transfers
        job=manager.jobs.get(grant.request_token)
        if(job is None or manager.reserved.get(grant.source.token)!=grant.request_token
           or job.request.source.lease_token!=grant.source.token or job.request.target.lease_token!=grant.target.token
           or job.request.payload['relation']!=grant.token
           or job.request.source.entry_id!=grant.source_snapshot.entry_id
           or job.request.target.entry_id!=grant.target_snapshot.entry_id
           or job.status not in('pending','target_committing','target_committed')):
            raise Rejected('当前玩家报价没有原已付款源保留事务')
        manager._check(job)
        return job

    def refresh_target(self,grant,lease,snapshot,request):
        """只由受方owner对同一已付款Request签发当前状态报价版本。"""
        with self.registry.lock:
            self.validate(grant,lease,check_snapshots=False)
            if lease is not grant.target:raise Rejected('只有原指定受方owner可以重报当前状态')
            check_snapshot(snapshot)
            if(snapshot.lease is not lease or snapshot.entry_id!=grant.target_snapshot.entry_id
               or snapshot.context['scope']!=grant.target_snapshot.context['scope']):
                raise Rejected('玩家重报价不能替换目标Entry或场景')
            current=replace(grant,target_snapshot=snapshot,request_token=request.token,quotation_id=uuid.uuid4().hex)
            job=self._reservation(current)
            if job.request.key!=request.key:raise Rejected('玩家重报价Request身份改变')
            from native_player_combat_heguang import bind_request
            current=replace(current,heguang=bind_request(current,job.request))
            if current.root==DAOSHENG:
                from native_player_combat_daosheng import bind_request as bind_daosheng
                current=replace(current,daosheng=bind_daosheng(current,job.request))
            self.grants[grant.token]=current
            self.validate(current,lease)
            return current

    def _view(self,lease,*,owner=False):return self.peers._view(lease,owner=owner)

    def _snapshot(self,lease):
        snapshot=self.casts.snapshots.get(lease.token)
        if snapshot is None:raise Rejected('真人战斗缺少本连接已发表技能快照')
        check_snapshot(snapshot)
        if snapshot.lease is not lease or snapshot.service is not self.peers:
            raise Rejected('真人战斗快照连接归属改变')
        return snapshot

    def _pair(self,a,b,*,require_shown=True):
        if a is b:raise Rejected('切磋必须指定另一个真实玩家')
        av=self._view(a);bv=self._view(b)
        if av.scope[3] or bv.scope[3]:raise Rejected('真人主击首片仅支持公共世界切磋')
        if not self.peers._visible(av,bv):raise Rejected('切磋对手不在相同地图、实例与物理层的可见范围')
        if require_shown and(bv.key(b)not in self.peers.shown.get(a.token,{})
           or av.key(a)not in self.peers.shown.get(b.token,{})):
            raise Rejected('双方尚未确认送达原玩家入场通知')
        return av,bv

    def _queue(self,recipient,body,kind,token=None):
        self.registry._peer(recipient)
        view=self._view(recipient)
        frame=Frame(_SEAL,self,recipient,view.key(recipient),body,kind,token)
        self.pending.setdefault(recipient.token,[]).append(frame)
        return frame

    def _cancel(self,duel,reason):
        if self.duels.pop(duel.token,None)is not duel:return
        for token,item in tuple(self.heguang_continuations.items()):
            if item[0]==duel.token:self.heguang_continuations.pop(token)
        for lease,other in ((duel.inviter,duel.invitee),(duel.invitee,duel.inviter)):
            if self.members.get(lease.token)==duel.token:self.members.pop(lease.token)
            self.pending[lease.token]=[f for f in self.pending.get(lease.token,())
                                      if f.token!=duel.token or f.kind not in('invite','start')]
            try:
                body=(protocol.duel_event(3,other.actor,reason=0)if duel.accepted
                      else protocol.duel_cancel(0,duel.inviter.actor,duel.invitee.actor))
                self._queue(lease,body,'finish',duel.token)
            except (TeamRejected,ValueError):
                # 已离线或已经换场景的一方没有旧角色UI可清理。
                pass
        for token,grant in tuple(self.grants.items()):
            if grant.duel==duel.token:self.grants.pop(token)

    def _prune(self):
        now=self.registry.clock()
        for duel in tuple(self.duels.values()):
            try:
                if self._awaiting_heguang_view(duel):continue
                # 源等ACK期间不发布新状态。只在原Request期限内保留真实预约关系；
                # 此旧视图仅证明生命周期，受方以封存主击原点和当前目标验证范围。
                established=duel.started=={duel.inviter.token,duel.invitee.token}
                pending=self._pending_duel(duel)
                if pending:
                    grant,job=pending;facts=job.request.payload['source']['facts']
                    if((grant.root==DAOSHENG or grant.root==DRIVER and facts.get('driver_parent_root')==DAOSHENG
                        or grant.root==ROOT and facts.get('zhenwu_empowered_heguang')is True)
                       and(job.status=='target_committing'or job.target_committed
                           and job.status in('target_committed','acknowledged'))
                       and any(p.token not in self.peers.views for p in(duel.inviter,duel.invitee))):
                        # 原Store正在提交或已成功时仍保留源事务；下一道另受两秒窗口约束。
                        # _pending_duel已校验Request及两端当前连接/Entry/scope绑定。
                        continue
                a,b=(self._pair_lifetime(duel.inviter,duel.invitee)if pending
                     else self._pair(duel.inviter,duel.invitee,require_shown=not established))
                if(a.key(duel.inviter),b.key(duel.invitee))!=duel.keys:
                    raise Rejected('切磋角色生命周期已改变')
            except (ValueError,TeamRejected):self._cancel(duel,'scope_or_visibility_changed');continue
            if not duel.accepted and now>=duel.expires:self._cancel(duel,'invite_timeout');continue
            if duel.accepted and not duel.queued and now>=duel.starts:
                for lease,other in ((duel.inviter,duel.invitee),(duel.invitee,duel.inviter)):
                    self._queue(lease,protocol.duel_event(2,other.actor),'start',duel.token)
                duel.queued=True

    def request(self,lease,mid,packet):
        if mid not in(0xc78,0x4650):return None
        value=protocol.decode_request(mid,packet,lease.actor)
        with self.registry.lock:
            self.registry._peer(lease,owner=True);self._prune()
            if mid==0xc78:
                mode=value['mode']
                if mode not in(1,3):raise Rejected('当前真人战斗首片仅同步和平与自由模式')
                self.modes[lease.token]=mode
                self._queue(lease,protocol.mode_result(0,mode),'mode')
                return self.poll(lease)
            target_token=self.registry.actors.get(value['peer'])
            if target_token is None:raise Rejected('切磋对手没有实际在线连接')
            target=self.registry.peers[target_token].lease
            a,b=self._pair(lease,target);action=value['action']
            if action==0:
                if lease.token in self.members or target.token in self.members:
                    raise Rejected('切磋参与者已有邀请或进行中的切磋')
                token=uuid.uuid4().hex
                duel=Duel(token,lease,target,(a.key(lease),b.key(target)),
                          self.registry.clock()+INVITE_SECONDS,started=set())
                self.duels[token]=duel;self.members[lease.token]=self.members[target.token]=token
                self._queue(lease,protocol.duel_result(0,0,target.actor),'result',token)
                self._queue(target,protocol.duel_event(0,lease.actor),'invite',token)
            else:
                token=self.members.get(lease.token);duel=self.duels.get(token)
                if(duel is None or duel.invitee is not lease or duel.inviter is not target
                   or duel.accepted):raise Rejected('没有当前对手发给本连接的未处理切磋邀请')
                self._queue(lease,protocol.duel_result(action,0,target.actor),'result',token)
                if action==1:self._cancel(duel,'rejected')
                elif action==2:
                    duel.accepted=True;duel.starts=self.registry.clock()+PREPARE_SECONDS
                    for participant in(duel.inviter,duel.invitee):
                        self._queue(participant,protocol.duel_cancel(0,duel.inviter.actor,duel.invitee.actor),'cancel_invite',token)
                else:raise Rejected('当前原切磋操作仅支持邀请、拒绝与接受')
            return self.poll(lease)

    def poll(self,lease):
        with self.registry.lock:
            self.registry._peer(lease,owner=True);self._prune()
            try:own=self._view(lease)
            except TeamRejected:return []
            subjects=[lease]
            for peer in self.registry.peers.values():
                if peer.lease is lease:continue
                try:view=self._view(peer.lease)
                except (ValueError,TeamRejected):continue
                if view.key(peer.lease)in self.peers.shown.get(lease.token,{}):subjects.append(peer.lease)
            for subject in subjects:
                view=self._view(subject);mode=self.modes.get(subject.token,1)
                key=(view.key(subject),mode)
                if self.sent_pk.get((lease.token,subject.token))==key:continue
                if any(f.kind=='pk'and f.token==(subject.token,key)for f in self.pending.get(lease.token,())):continue
                # 其余字段沿当前离线579的空可选状态；不据这些0授予普通PK。
                info=protocol.PkInfo(mode,0,0,0,0,0,0,0,0,0)
                self._queue(lease,protocol.pk_update(subject.actor,info),'pk',(subject.token,key))
            return [Packet(frame)for frame in self.pending.get(lease.token,())if frame.binding==own.key(lease)]

    def send(self,lease,connection,packet):
        if type(packet)is not Packet:return False
        with self.registry.lock:
            peer=self.registry._peer(lease,owner=True);frame=packet.frame
            if connection is not peer.connection:raise Rejected('切磋通知只能由本连接owner发送')
            if frame.seal is not _SEAL or frame.service is not self or frame.recipient is not lease:
                raise Rejected('切磋出站帧归属不符')
            pending=self.pending.get(lease.token,[])
            if frame not in pending:return True
            if frame.binding!=self._view(lease).key(lease):pending.remove(frame);return True
            if frame.kind=='start'and frame.token not in self.duels:pending.remove(frame);return True
            connection.sendall(wire(packet));pending.remove(frame)
            if frame.kind=='start':self.duels[frame.token].started.add(lease.token)
            elif frame.kind=='pk':
                subject,key=frame.token;self.sent_pk[(lease.token,subject)]=key
            return True

    def authorize(self,lease,target_actor,*,root,flow,driver=None,driver_owner=None):
        with self.registry.lock:
            self.registry._peer(lease,owner=True);self._prune()
            if root not in(ROOT,WEIMING,DRIVER,DAOSHENG):raise Rejected('真人切磋尚未接入此根技能')
            if type(flow)is not int or not 0<=flow<65536:raise Rejected('原技能流水号无效')
            token=self.registry.actors.get(target_actor)
            if token is None:raise Rejected('所选玩家已离线')
            target=self.registry.peers[token].lease;self._pair(lease,target)
            duel=self.duels.get(self.members.get(lease.token))
            if(duel is None or self.members.get(target.token)!=duel.token or not duel.accepted
               or duel.started!={lease.token,target.token}):
                if self.modes.get(lease.token,1)==3:
                    raise Rejected('自由模式原保护来源尚未闭合；当前使用双方接受的原切磋入口')
                raise Rejected('未获双方原切磋开始通知的指定对手授权')
            grant=Relation(_SEAL,self,uuid.uuid4().hex,lease,target,self._snapshot(lease),
                           self._snapshot(target),duel.token,root,flow)
            if root==DRIVER:
                from native_player_combat_service import Owner
                from native_player_combat_driver import authority
                from native_player_combat_phase import _sha
                if(type(driver_owner)is not Owner or driver_owner.lease is not lease
                   or driver_owner.manager.relations is not self):raise Rejected('驱影关系需要本连接原owner签发')
                value=authority(driver_owner,driver,target=target_actor,flow=flow,snapshot=grant.source_snapshot,
                                target_snapshot=grant.target_snapshot)
                grant=replace(grant,driver=copy.deepcopy(value),driver_signature=_sha(value))
            self.grants[grant.token]=grant
            return grant

    def validate(self,grant,lease,*,check_snapshots=True):
        with self.registry.lock:
            self.registry._peer(lease,owner=True)
            if(type(grant)is not Relation or grant.seal is not _SEAL or grant.service is not self
               or self.grants.get(grant.token)is not grant or lease not in(grant.source,grant.target)):
                raise Rejected('真实玩家关系凭据无效')
            if grant.root==DRIVER:
                from native_player_combat_phase import _sha
                if grant.driver_signature!=_sha(grant.driver):raise Rejected('驱影关系的原影子来源已改变')
                if grant.request_token is not None:
                    job=self._reservation(grant)
                    if job.request.payload.get('driver')!=grant.driver:raise Rejected('驱影来源与原Request不符')
            duel=self.duels.get(grant.duel)
            if(duel is None or duel.started!={grant.source.token,grant.target.token}
               or self.members.get(grant.source.token)!=duel.token
               or self.members.get(grant.target.token)!=duel.token):raise Rejected('原切磋授权已撤销')
            if(not check_snapshots and grant.request_token is not None
               and any(p.token not in self.peers.views for p in(duel.inviter,duel.invitee))):
                job=self._reservation(grant)
                if(not job.target_committed or job.status!='target_committed'
                   or not(grant.root==DAOSHENG or grant.root==DRIVER and grant.driver['parent']==DAOSHENG or grant.root==ROOT
                       and job.request.payload['source']['facts'].get('zhenwu_empowered_heguang')is True)):
                    raise Rejected('缺失玩家视图只可安装原已提交的道生、本次道生驱影或冲盈和光命中')
                # 原 Store 已成功，姿态过期不撤销本次安装；两端绑定仍须存活。
                # 后续道重新 authorize，不能用这里的旧视图身份签发新命中。
                self.transfers._live(job.request.source);self.transfers._live(job.request.target)
                views={grant.source.token:grant.source_snapshot.view_key,grant.target.token:grant.target_snapshot.view_key}
                keys=(views[duel.inviter.token],views[duel.invitee.token])
            else:
                if check_snapshots and grant.request_token is None:a,b=self._pair(duel.inviter,duel.invitee)
                else:a,b=self._pair_lifetime(duel.inviter,duel.invitee)
                keys=(a.key(duel.inviter),b.key(duel.invitee))
            if keys!=duel.keys:
                self._cancel(duel,'scope_changed')
                raise Rejected('原切磋角色生命周期已改变')
            if check_snapshots:
                try:
                    if grant.request_token is None:check_snapshot(grant.source_snapshot)
                    else:
                        self._reservation(grant)
                        from fashion_youyu_effects import _snapshot_hash
                        if grant.source_snapshot.signature!=_snapshot_hash(grant.source_snapshot):
                            raise ValueError('已保留玩家来源快照被篡改')
                        source=self.peers.views[grant.source.token][0]
                        # LOCAL：DEFAULT签发的主击原点已封存；后续原生移动不撤回该主击。
                        # 当前View仅证明同一角色生命周期，不冒充封存原点的当前姿态。
                        if source.key(grant.source)!=grant.source_snapshot.view_key:
                            raise Rejected('已保留玩家来源身份改变')
                    check_snapshot(grant.target_snapshot)
                except ValueError as error:
                    if str(error)!='Youyu owner snapshot retired':raise
                    raise Rejected('原切磋玩家快照已过期或姿态已改变')from error
            return grant

    def finish(self,lease,reason='finished'):
        with self.registry.lock:
            self.registry._peer(lease,owner=True)
            duel=self.duels.get(self.members.get(lease.token))
            if duel is not None:self._cancel(duel,reason)

    def close(self,lease):
        with self.registry.lock:
            self.finish(lease,'disconnect_or_scene_change')
            self.pending.pop(lease.token,None);self.modes.pop(lease.token,None)
            for key in tuple(self.sent_pk):
                if lease.token in key:self.sent_pk.pop(key)
