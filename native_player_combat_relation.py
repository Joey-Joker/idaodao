"""原切磋邀请与指定真人对手授权；普通自由模式保护来源尚未闭合。

只有真实连接各自发送成功的579和4652开始通知建立可攻击关系。
准备5秒沿原INSTANCE.10012；邀请超时10秒是明确的LOCAL规则。
"""
from dataclasses import astuple,dataclass,replace
import uuid,copy
from fashion_youyu_effects import _check as check_snapshot, _view_buffs
from fashion_youyu_peers import FRESH_SECONDS
from family_league import CombatSide
import family_free_war
from family_manor_battle import CombatSide as ManorSide
from native_social import free_war_combat_sides
from native_raid_team import TeamRejected
from native_tianxiang_mechanics import CURTAIN
from native_local_server import wire
import native_player_combat_protocol as protocol

_SEAL=object()
from native_player_combat_skills import TAIBAI_TIANFENG
from native_player_combat_skills import HEGUANG as ROOT,WEIMING,DRIVER,DAOSHENG,WUJI,SHANGSHAN,DAFA,RUMENG,CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_BLOOD,CHANGSHENG_HIGH,CONGLONG_TAOTIE,XUEYI_WEIMAN,GUIXUAN,POJUN,ZHENWU_AREA,ZHENWU_AREA_KEYS,ZHENWU_XP,SHENWEI_TIGER,SHENWEI_DRAGON,SHENWEI_LIEFENG,SHENWEI_ARROW
from native_player_combat_skills import TANGMEN_XINGYU,TAIBAI_XP,TAIBAI_FEIYAN,TAIBAI_CANGLONG,TAIBAI_YUNTAI,TAIBAI_YULUO,TAIBAI_HUIFENG,TAIBAI_POXUE,TAIBAI_FENGLEI,YIHUA_WUYUN
from native_player_combat_skills import CHANGSHENG_CORE,CHANGSHENG_BASIC
from native_player_combat_skills import SHENDAO_YINGJI,GAIBANG_ZUIYIN,WUDU_SOUL_ROOTS,WUDU_ATTACK_ROOTS,WUDU_FEIQUE,TIANXIANG_BLOOD,CONGLONG_PULAO,CONGLONG_BAXIA
PREPARE_SECONDS=5.
INVITE_SECONDS=10.
ALLIANCE_MODE=6
LEAGUE_MODE=4  # PKRelationTable: E_PK_MODE_BANGPAI
PK_MIN_LEVEL=40  # GeRuntimeConfig.mPKminLevel


class Rejected(ValueError):pass


def _check_targetability(snapshot,now,requires_selection):
    from native_conglong_targetability import active as conglong_untargetable
    scope=snapshot.context['scope']
    profile=snapshot.context['player_skill_profile']
    if conglong_untargetable(profile,snapshot.state,now,scope):
        raise Rejected('从龙飞鸿无尘期间不能被他人攻击')
    from native_taibai_current_source import feiyan_protected
    if requires_selection and feiyan_protected(profile,snapshot.state,scope,now):
        raise Rejected('飞燕逐月期间无法选为单体目标')


def battlefield_side_facts(side, membership=None):
    if isinstance(side, family_free_war.CombatSide):
        facts = ('family_free_war', *astuple(side))
    elif isinstance(side, ManorSide):
        facts = ('family_manor', *astuple(side))
    else:
        facts = astuple(side) if isinstance(side,CombatSide) else side
    return facts if membership is None else (*facts, ('membership', *membership))


@dataclass(frozen=True)
class Relation:
    seal:object
    service:object
    token:str
    source:object
    target:object
    source_snapshot:object
    target_snapshot:object
    duel:str|None
    root:int
    flow:int
    request_token:str|None=None
    quotation_id:str|None=None
    driver:dict|None=None
    driver_signature:str|None=None
    heguang:tuple|None=None
    daosheng:str|None=None
    counter:dict|None=None
    zhenwu_area:tuple|None=None
    battlefield:tuple|None=None
    weiming_shadow:tuple|None=None
    wanxiang_counter:dict|None=None
    # 五毒结构化战场按(帮派、入帮秒、退出次数)绑定本次成员代次。
    battlefield_memberships:tuple|None=None
    requires_selection:bool=True

    @property
    def battlefield_facts(self):
        if self.battlefield is None:return None
        if self.battlefield_memberships is not None:
            return tuple(battlefield_side_facts(side, member)
                         for side, member in zip(self.battlefield, self.battlefield_memberships))
        return tuple(battlefield_side_facts(side) for side in self.battlefield)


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
        self.counter_continuations={};self.shouzhong_counters={};self.pojun_controls={};self.pojun_pulls={}
        self.guixuan_knockdowns={}
        self.heguang_pojun_controls={}
        self.gaibang_counters={}
        self.stores={}
        self.battlefield_identities={}

    def publish_battlefield(self,binding,root,side):
        with self.registry.lock:
            peer=self.transfers._live(binding)
            self.registry._peer(peer.lease,owner=True)
            if side is None:
                self.battlefield_identities.pop(binding.lease_token,None)
            else:
                self.battlefield_identities[binding.lease_token]=(binding,root,side)

    def structured_battlefield(self,source,target,now):
        """已有效果的绑定身份与当前资格；不提供新命中的姿态授权。"""
        from native_social import structured_battlefield_memberships

        with self.registry.lock:
            self.transfers._live(source);self.transfers._live(target)
            a=self.battlefield_identities.get(source.lease_token)
            b=self.battlefield_identities.get(target.lease_token)
            if(a is None or b is None or a[0]is not source or b[0]is not target
               or a[1]!=b[1] or source.scope[1]!=target.scope[1]
               or not source.scope[3] or source.scope[3]!=target.scope[3]):return None
            sides=a[2],b[2]
            if isinstance(sides[0],(CombatSide,ManorSide)):
                if any(not isinstance(side,type(sides[0])) or side.instance!=source.scope[3] for side in sides):return None
            else:
                from family_xiaoye import instance_id
                if any(side[0]!=source.scope[1] or instance_id(*side[:2])!=source.scope[3] for side in sides):return None
            members=structured_battlefield_memberships(a[1],(source.actor,target.actor),sides,int(now))
            return None if members is None else (sides,members)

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

    def _awaiting_counter_view(self,duel):
        counter=self.counter_continuations.get(duel.token)
        if counter is None:return False
        job=self.transfers.jobs.get(counter['origin']['token'])
        if (self.registry.clock()>=counter['deadline'] or job is None
            or job.status not in('acknowledged','settled') or not job.target_committed):
            self.counter_continuations.pop(duel.token,None)
            return False
        self.transfers._check(job)
        self.transfers._live(job.request.source);self.transfers._live(job.request.target)
        if job.ack.value.get('counter')!=counter['origin']:
            raise Rejected('原上善来袭回执已改变')
        return any(p.token not in self.peers.views for p in(duel.inviter,duel.invitee))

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
            if request.key.startswith(ZHENWU_AREA_KEYS):
                from native_player_combat_zhenwu_area import bind_request as bind_area
                current=replace(current,zhenwu_area=bind_area(current,job.request))
            self.grants[grant.token]=current
            self.validate(current,lease)
            return current

    def _view(self,lease,*,owner=False):return self.peers._view(lease,owner=owner)

    def _snapshot(self,lease,*,published=None,view=None):
        snapshot=self.casts.snapshots.get(lease.token)
        if snapshot is None:raise Rejected('真人战斗缺少本连接已发表技能快照')
        if published is not None:
            if (snapshot is not published or snapshot.lease is not lease or snapshot.service is not self.peers
                or view.key(lease)!=snapshot.view_key or view.physical!=tuple(snapshot.context['position'])
                or view.position!=tuple(snapshot.context['wire_position'])
                or _view_buffs(snapshot.state,lease.actor)!=tuple(sorted(view.buffs,key=lambda row:row.id))
                or not 0<=self.registry.clock()-snapshot.observed_at<=FRESH_SECONDS):
                raise Rejected('本次发布的真人来源快照已改变')
        else:check_snapshot(snapshot)
        if snapshot.lease is not lease or snapshot.service is not self.peers:
            raise Rejected('真人战斗快照连接归属改变')
        return snapshot

    def _check_story_target(self, lease):
        from native_story_quick_buffs import story_stealth_active
        store = self.stores.get(lease.token)
        if store is not None and story_stealth_active(store):
            raise Rejected('目标正处于剧情潜行状态')

    def combat_opponents(self,lease,*,incoming=False):
        with self.registry.lock:
            try:
                view = self._view(lease)
            except TeamRejected:
                return ()
            if self._battle_side(lease) is not None or (
                    view.scope[3] == 0 and view.scope[1] in family_free_war.public_maps()
                    and self._can_have_family(lease)):
                shown=self.peers.shown.get(lease.token,{})
                peers=sorted({other.token:other for other,_ in shown.values()}.values(),key=lambda p:p.actor)
                out=[]
                for other in peers:
                    try:
                        a, b = self._pair(lease, other, battlefield=True)
                        side = self._battlefield(other, lease, b, a) if incoming else self._battlefield(lease, other, a, b)
                    except (Rejected, TeamRejected):
                        continue
                    out.append((other,None,side))
            else:
                out=[]
            duel=self.duels.get(self.members.get(lease.token))
            if duel is None or not duel.accepted:return tuple(out)
            other=duel.invitee if lease is duel.inviter else duel.inviter
            if duel.started!={lease.token,other.token} or self.members.get(other.token)!=duel.token:return tuple(out)
            return ((other,duel.token,None), *(row for row in out if row[0] is not other))

    def liyuan_opponents(self,lease,status='liyuan_area'):
        with self.registry.lock:
            now=self.registry.clock()
            shown = self.peers.shown.get(lease.token, {})
            active = {}
            for other, _ in shown.values():
                candidate = self.casts.snapshots.get(other.token)
                if candidate is not None:
                    own = candidate.state.get('career_semantics', {}).get('0', {})
                    area = own.get('statuses', {}).get(status)
                    if area is not None and now < area['until']:
                        active[other.token] = area
            if not active:
                return ()
            out=[]
            for other,_,battlefield in self.combat_opponents(lease,incoming=True):
                area = active.get(other.token)
                if area is None:continue
                try:
                    self._pair(lease,other,battlefield=battlefield is not None)
                    out.append((self._snapshot(other),area))
                except (ValueError,TeamRejected):
                    continue
            return tuple(out)

    def _pair(self,a,b,*,require_shown=True,battlefield=False):
        if a is b:raise Rejected('切磋必须指定另一个真实玩家')
        av=self._view(a);bv=self._view(b)
        if not battlefield and (av.scope[3] or bv.scope[3]):raise Rejected('当前位面无法发起切磋')
        if not self.peers._visible(av,bv):raise Rejected('切磋对手不在相同地图、实例与物理层的可见范围')
        if require_shown and(bv.key(b)not in self.peers.shown.get(a.token,{})
           or av.key(a)not in self.peers.shown.get(b.token,{})):
            raise Rejected('双方尚未确认送达原玩家入场通知')
        return av,bv

    def _battle_side(self,lease):
        snapshot=self.casts.snapshots.get(lease.token)
        if snapshot is None:return None
        manor=snapshot.context.get('manor_pvp')
        if manor is not None:return ManorSide(*manor)
        league=snapshot.context.get('league_pvp')
        return CombatSide(*league) if league is not None else snapshot.context.get('xiaoye_pvp')

    def _can_have_family(self, lease):
        store = self.stores.get(lease.token)
        return store is not None and (store.state.social['family_id'] or store.state.social['applications'])

    def _free_war(self, source, target, a, b):
        if (a.scope[3] or b.scope[3] or a.scope[1] != b.scope[1]
                or a.scope[1] not in family_free_war.public_maps()
                or a.physical[3] != b.physical[3]
                or a.scope[1] in family_free_war.PROTECTED_CITY_MAPS and (a.maincity_protect or b.maincity_protect)
                or not self._can_have_family(source) or not self._can_have_family(target)):
            return None
        source_store, target_store = self.stores[source.token], self.stores[target.token]
        if source_store.path.parent != target_store.path.parent:
            return None
        return free_war_combat_sides(target_store.path.parent, source.actor, target.actor,
                                     a.scope[1], target_store.wall_clock)

    def _battlefield(self,source,target,a=None,b=None):
        side,other=self._battle_side(source),self._battle_side(target)
        if side is None and other is None:
            if a is None:
                a, b = self._pair_lifetime(source, target)
            war = self._free_war(source, target, a, b)
            if war is None:
                raise Rejected('双方在当前地点没有可交战的帮派自由宣战。')
            return war
        if isinstance(side, CombatSide) or isinstance(other, CombatSide):
            if (not isinstance(side, CombatSide) or not isinstance(other, CombatSide)
                    or side.instance != other.instance or side.pair != other.pair or side.side == other.side):
                raise Rejected('天地风云联赛仅可攻击同场的另一阵营。')
            return side,other
        if isinstance(side, ManorSide) or isinstance(other, ManorSide):
            if (not isinstance(side, ManorSide) or not isinstance(other, ManorSide)
                    or side.instance != other.instance or side.pair != other.pair or side.side == other.side):
                raise Rejected('领地战仅可攻击同场的另一阵营。')
            return side, other
        if side is None or other is None or side[:2]!=other[:2] or side[3]==other[3]:
            raise Rejected('枭野决战仅可攻击当前位面的敌对盟会角色')
        return side,other

    def _validate_snapshots(self,grant):
        try:
            if grant.request_token is None:
                check_snapshot(grant.source_snapshot)
            else:
                self._reservation(grant)
                from fashion_youyu_effects import _snapshot_hash
                if grant.source_snapshot.signature!=_snapshot_hash(grant.source_snapshot):
                    raise ValueError('已保留玩家来源快照被篡改')
                source=self.peers.views[grant.source.token][0]
                if source.key(grant.source)!=grant.source_snapshot.view_key:
                    raise Rejected('已保留玩家来源身份改变')
            check_snapshot(grant.target_snapshot)
        except ValueError as error:
            raise Rejected('原玩家快照已失效或签名不符')from error

    def _queue(self,recipient,body,kind,token=None):
        self.registry._peer(recipient)
        view=self._view(recipient)
        frame=Frame(_SEAL,self,recipient,view.key(recipient),body,kind,token)
        self.pending.setdefault(recipient.token,[]).append(frame)
        return frame

    def _cancel(self,duel,reason):
        if self.duels.pop(duel.token,None)is not duel:return
        self.counter_continuations.pop(duel.token,None)
        for token,item in tuple(self.heguang_continuations.items()):
            if item[0]==duel.token:self.heguang_continuations.pop(token)
        for lease,other in ((duel.inviter,duel.invitee),(duel.invitee,duel.inviter)):
            for pending in(self.heguang_pojun_controls,self.pojun_controls,self.shouzhong_counters,self.pojun_pulls):
                queue=pending.get(lease.token)
                if queue is not None:
                    for event,pulse in tuple(queue.items()):
                        if pulse.duel==duel.token:queue.pop(event)
                    if not queue:pending.pop(lease.token)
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
                if self._awaiting_heguang_view(duel) or self._awaiting_counter_view(duel):continue
                # 源等ACK期间不发布新状态。只在原Request期限内保留真实预约关系；
                # 此旧视图仅证明生命周期，受方以封存主击原点和当前目标验证范围。
                established=duel.started=={duel.inviter.token,duel.invitee.token}
                pending=self._pending_duel(duel)
                if pending:
                    grant,job=pending;facts=job.request.payload['source']['facts']
                    if((grant.counter is not None or grant.root in(DAOSHENG,WUJI,SHANGSHAN,TAIBAI_FENGLEI,*ZHENWU_AREA,*WUDU_ATTACK_ROOTS)or grant.root==DRIVER and grant.driver['parent']in(DAFA,DAOSHENG,ROOT)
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
            peer=self.registry._peer(lease,owner=True);self._prune()
            if mid==0xc78:
                mode=value['mode']
                side=self._battle_side(lease)
                if side is not None:
                    forced=LEAGUE_MODE if isinstance(side,(CombatSide,ManorSide)) else ALLIANCE_MODE
                    error=0 if mode==forced else -120008
                    self._queue(lease,protocol.mode_result(error,forced),'mode')
                    return self.poll(lease)
                if mode not in(1,3):raise Rejected('当前真人战斗首片仅同步和平与自由模式')
                if mode==3 and peer.member['level']<PK_MIN_LEVEL:
                    self._queue(lease,protocol.mode_result(-120008,self.modes.get(lease.token,1)),'mode')
                    return self.poll(lease)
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

    def _pk_key(self,recipient,subject,view):
        view_key=view.key(subject)
        entry=None
        if recipient is not subject:
            entry=self.peers.shown_entries.get(recipient.token,{}).get(view_key)
            if entry is None:return None
        side=self._battle_side(subject)
        mode=LEAGUE_MODE if isinstance(side,(CombatSide,ManorSide)) else ALLIANCE_MODE if side is not None else self.modes.get(subject.token,1)
        ward = 0
        if isinstance(side, CombatSide):
            membership = (side.guild, side.alliance)
        elif isinstance(side, ManorSide):
            membership = (side.guild, self.stores[subject.token].state.social['alliance_id'])
        elif side is not None:
            membership = side[2:]
        elif not view.scope[3] and view.scope[1] in family_free_war.public_maps() and subject.token in self.stores:
            store = self.stores[subject.token]
            social = store.state.social
            membership = (social['family_id'], social['alliance_id'])
            if recipient is not subject and view.alive and social['free_war_ward'] is not None:
                ward = family_free_war.active_ward(social, view.scope[1], int(store.wall_clock()*1000))
        else:
            membership = None
        social = view.social
        if (membership is None or social is None
                or (int.from_bytes(social.family[:8], 'big'), social.alliance[0]) != membership):
            social = None
        return view_key,mode,side,view.maincity_protect,entry,social,ward

    def poll(self,lease):
        with self.registry.lock:
            self.registry._peer(lease,owner=True);self._prune()
            try:own=self._view(lease)
            except TeamRejected:return []
            subjects=[(lease,own)]
            for peer in self.registry.peers.values():
                if peer.lease is lease:continue
                try:view=self._view(peer.lease)
                except (ValueError,TeamRejected):continue
                subjects.append((peer.lease,view))
            for subject,view in subjects:
                key=self._pk_key(lease,subject,view)
                if key is None:continue
                view_key,mode,_,maincity,entry,social,ward=key
                previous = self.sent_pk.get((lease.token,subject.token))
                if previous==key:continue
                if any(f.kind=='pk'and f.token==(subject.token,key)for f in self.pending.get(lease.token,())):continue
                old_ward = previous[-1] if previous is not None and (previous[0], previous[4]) == (view_key, entry) else 0
                if old_ward != ward:
                    if old_ward:
                        self._queue(lease, family_free_war.ward_packet(subject.actor, old_ward),
                                    'war_ward', (subject.token, key))
                    if ward:
                        now_ms = int(self.stores[subject.token].wall_clock()*1000)
                        if now_ms < ward:
                            self._queue(lease, family_free_war.ward_packet(subject.actor, ward, now_ms=now_ms),
                                        'war_ward', (subject.token, key))
                # 未接通的普通PK状态仍沿原空可选字段。
                info=protocol.PkInfo(mode,0,0,0,0,0,0,0,maincity,0)
                if social is not None and subject is not lease:
                    self._queue(lease,social.update(subject.actor),
                                'battlefield_side',(subject.token,key))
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
            try:current_binding=self._view(lease).key(lease)
            except TeamRejected:pending.remove(frame);return True
            if frame.binding!=current_binding:pending.remove(frame);return True
            if frame.kind=='start'and frame.token not in self.duels:pending.remove(frame);return True
            if frame.kind in ('pk','battlefield_side','war_ward'):
                subject_token,key=frame.token
                subject_peer=self.registry.peers.get(subject_token)
                try:
                    current=self._pk_key(lease,subject_peer.lease,self._view(subject_peer.lease)) if subject_peer is not None else None
                except TeamRejected:
                    current=None
                if current!=key:
                    pending.remove(frame);return True
            connection.sendall(wire(packet));pending.remove(frame)
            if frame.kind=='start':self.duels[frame.token].started.add(lease.token)
            elif frame.kind=='pk':
                subject,key=frame.token;self.sent_pk[(lease.token,subject)]=key
            return True

    def authorize(self,lease,target_actor,*,root,flow,driver=None,driver_owner=None,field_pulse=False,pojun_second=False,
                  published_source_snapshot=None,requires_selection=True):
        with self.registry.lock:
            self.registry._peer(lease,owner=True);self._prune()
            from native_player_combat_skills import CONGLONG_HUALONG,SHENWEI_POJUN,WUDU_SOUL_ROOTS
            from native_player_combat_skills import WANXIANG_GUARD,SHENDAO_ZHUO,SHENDAO_XIAO
            from native_player_combat_skills import CHANGSHENG_RUSH,CHANGSHENG_GUARD,TANGMEN_BIND
            if root not in(SHENDAO_XIAO,SHENDAO_ZHUO,ROOT,WEIMING,DRIVER,DAOSHENG,WUJI,SHANGSHAN,RUMENG,TANGMEN_BIND,CURTAIN,CHANGSHENG_CORE,CHANGSHENG_BASIC,CHANGSHENG_RUSH,CHANGSHENG_GUARD,CHANGSHENG_BURST,CHANGSHENG_RIGHT,CHANGSHENG_BLOOD,CHANGSHENG_HIGH,CONGLONG_TAOTIE,CONGLONG_HUALONG,XUEYI_WEIMAN,SHENWEI_TIGER,SHENWEI_DRAGON,SHENWEI_LIEFENG,SHENWEI_ARROW,TANGMEN_XINGYU,YIHUA_WUYUN,TAIBAI_POXUE,TAIBAI_FENGLEI,TAIBAI_TIANFENG,WANXIANG_GUARD,SHENWEI_POJUN,*WUDU_ATTACK_ROOTS,*ZHENWU_AREA):raise Rejected('真人切磋尚未接入此根技能')
            if type(flow)is not int or not 0<=flow<65536:raise Rejected('原技能流水号无效')
            token=self.registry.actors.get(target_actor)
            if token is None:raise Rejected('所选玩家已离线')
            target=self.registry.peers[token].lease
            a,b=self._pair(lease,target,battlefield=True)
            duel=None
            battlefield=None
            if a.scope[3]:
                if (root not in (SHENDAO_XIAO,SHENDAO_ZHUO,SHENDAO_YINGJI,GAIBANG_ZUIYIN,ROOT,WEIMING,DAOSHENG,DRIVER,WUJI,SHANGSHAN,DAFA,GUIXUAN,ZHENWU_XP,CONGLONG_TAOTIE,CONGLONG_HUALONG,XUEYI_WEIMAN,TAIBAI_XP,TAIBAI_FEIYAN,TAIBAI_CANGLONG,TAIBAI_YUNTAI,TAIBAI_YULUO,TAIBAI_HUIFENG,TAIBAI_POXUE,TAIBAI_FENGLEI,TAIBAI_TIANFENG,WANXIANG_GUARD,TANGMEN_BIND,TIANXIANG_BLOOD,CONGLONG_PULAO,CONGLONG_BAXIA,WUDU_FEIQUE,*WUDU_SOUL_ROOTS)
                    and not (root==POJUN and (field_pulse or pojun_second)) and root!=SHENWEI_POJUN):raise Rejected('该技能尚未接入帮派战场真人命中')
                battlefield=self._battlefield(lease,target,a,b)
            else:
                duel=self.duels.get(self.members.get(lease.token))
                if(duel is None or self.members.get(target.token)!=duel.token or not duel.accepted
                   or duel.started!={lease.token,target.token}):
                    if root==CURTAIN:raise Rejected('玉帘拂衣需要双方已开始的切磋')
                    if root in(TANGMEN_XINGYU,YIHUA_WUYUN):raise Rejected('手动连招需要双方已开始的切磋')
                    duel = None
                    battlefield = self._free_war(lease, target, a, b)
                    if battlefield is None and self.modes.get(lease.token,1)==3:
                        raise Rejected('自由模式原保护来源尚未闭合；当前使用双方接受的原切磋入口')
                    if battlefield is None:
                        raise Rejected('当前没有可交战的帮派自由宣战或双方切磋授权。')
            source_snapshot=(self._snapshot(lease,published=published_source_snapshot,view=a)
                             if published_source_snapshot is not None else self._snapshot(lease))
            target_snapshot=self._snapshot(target)
            self._check_story_target(target)
            if root==CONGLONG_BAXIA:
                profile=source_snapshot.profile
                if profile['id']!=10 or not profile.get('_description_semantics_enabled') or root not in profile['skills']:
                    raise Rejected('霸下斩需要已习得原武功的从龙角色')
            if root in(SHENDAO_YINGJI,SHENDAO_ZHUO,SHENDAO_XIAO):
                profile=source_snapshot.profile
                if profile['id']!=8 or not profile.get('_description_semantics_enabled') or root not in profile['skills']:
                    raise Rejected('神刀玩家命中需要已习得对应原武功')
            if root==GAIBANG_ZUIYIN:
                from native_gaibang_zuiyin import enabled
                if not enabled(source_snapshot.profile):raise Rejected('醉饮主动范围需要已学破军诀要')
            if root==WUDU_FEIQUE:
                from native_wudu_description_source import feique_pojun
                if not feique_pojun(source_snapshot.profile):raise Rejected('飞雀地面范围需要飞雀夺怀·破军')
            if root==CONGLONG_PULAO:
                from native_career_missing_selection import pulao_pojun
                if not pulao_pojun(source_snapshot.profile):raise Rejected('裂蒲牢真人范围需要已选择破军诀要')
            if root==TIANXIANG_BLOOD:
                from native_career_mechanic_state import selected_knack
                if source_snapshot.profile['id']!=7 or not selected_knack(source_snapshot.profile,12104201):
                    raise Rejected('当前绝命伞真人范围事务须使用已选择的原46302武曲')
            _check_targetability(target_snapshot,self.registry.clock(),requires_selection)
            grant=Relation(_SEAL,self,uuid.uuid4().hex,lease,target,source_snapshot,
                           target_snapshot,duel.token if duel else None,root,flow,battlefield=battlefield,
                           requires_selection=requires_selection)
            if root in (*WUDU_SOUL_ROOTS,WUDU_FEIQUE) and battlefield is not None and a.scope[3]:
                source_binding=self.transfers.bindings[lease.token]
                target_binding=self.transfers.bindings[target.token]
                current=self.structured_battlefield(source_binding,target_binding,self.stores[lease.token].wall_clock())
                if current is None or current[0]!=battlefield:
                    raise Rejected('五毒战场当前活动或成员资格已变更。')
                grant=replace(grant,battlefield_memberships=current[1])
            if root in (TAIBAI_YUNTAI,TAIBAI_XP,TAIBAI_FEIYAN,TAIBAI_CANGLONG):
                profile=source_snapshot.context['player_skill_profile']
                if profile['id']!=1 or not profile.get('_description_semantics_enabled') or root not in profile['skills']:
                    raise Rejected('太白范围攻击需要已习得原武功的太白角色')
            if root==TAIBAI_HUIFENG:
                from native_player_combat_taibai_area import huifeng_enabled
                if not huifeng_enabled(source_snapshot.context['player_skill_profile']):raise Rejected('回风落雁玩家范围需要已习得原武功的太白角色')
            if root==TAIBAI_YULUO:
                from native_player_combat_taibai_area import enabled
                if not enabled(source_snapshot.context['player_skill_profile']):raise Rejected('真人雨落需要已习得原武功的太白角色')
            if root==DRIVER:
                from native_player_combat_service import Owner
                from native_player_combat_driver import authority
                from native_player_combat_phase import _sha
                if(type(driver_owner)is not Owner or driver_owner.lease is not lease
                   or driver_owner.manager.relations is not self):raise Rejected('驱影关系需要本连接原owner签发')
                value=authority(driver_owner,driver,target=target_actor,flow=flow,snapshot=grant.source_snapshot,
                                target_snapshot=grant.target_snapshot,battlefield=bool(battlefield))
                grant=replace(grant,driver=copy.deepcopy(value),driver_signature=_sha(value))
            self.grants[grant.token]=grant
            return grant

    def validate(self,grant,lease,*,check_snapshots=True):
        with self.registry.lock:
            self.registry._peer(lease,owner=True)
            if(type(grant)is not Relation or grant.seal is not _SEAL or grant.service is not self
               or self.grants.get(grant.token)is not grant or lease not in(grant.source,grant.target)):
                raise Rejected('真实玩家关系凭据无效')
            if check_snapshots:
                self._check_story_target(grant.target)
                _check_targetability(grant.target_snapshot,self.registry.clock(),grant.requires_selection)
            if grant.root==DRIVER:
                from native_player_combat_phase import _sha
                if grant.driver_signature!=_sha(grant.driver):raise Rejected('驱影关系的原影子来源已改变')
                if grant.request_token is not None:
                    job=self._reservation(grant)
                    if job.request.payload.get('driver')!=grant.driver:raise Rejected('驱影来源与原Request不符')
            if grant.battlefield is not None:
                if(not check_snapshots and grant.request_token is not None
                   and any(p.token not in self.peers.views for p in(grant.source,grant.target))):
                    job=self._reservation(grant)
                    if not job.target_committed or job.status!='target_committed':
                        raise Rejected('战场姿态视图已撤销，当前命中尚未提交')
                    self.transfers._live(job.request.source);self.transfers._live(job.request.target)
                    return grant
                if check_snapshots and grant.request_token is None:
                    a,b=self._pair(grant.source,grant.target,battlefield=True)
                else:
                    a,b=self._pair_lifetime(grant.source,grant.target)
                if self._battlefield(grant.source,grant.target,a,b)!=grant.battlefield:
                    raise Rejected('帮派战场身份已改变')
                if (a.key(grant.source),b.key(grant.target))!=(grant.source_snapshot.view_key,grant.target_snapshot.view_key):
                    raise Rejected('帮派战场角色生命周期已改变')
                if check_snapshots:self._validate_snapshots(grant)
                return grant
            duel=self.duels.get(grant.duel)
            if(duel is None or duel.started!={grant.source.token,grant.target.token}
               or self.members.get(grant.source.token)!=duel.token
               or self.members.get(grant.target.token)!=duel.token):raise Rejected('原切磋授权已撤销')
            if(not check_snapshots and grant.request_token is not None
               and any(p.token not in self.peers.views for p in(duel.inviter,duel.invitee))):
                job=self._reservation(grant)
                if(not job.target_committed or job.status!='target_committed'
                   or not(grant.counter is not None or grant.weiming_shadow is not None or grant.root in(DAOSHENG,WUJI,SHANGSHAN,TAIBAI_FENGLEI,CHANGSHENG_CORE,CHANGSHENG_BASIC,*ZHENWU_AREA,*WUDU_ATTACK_ROOTS)or grant.root==DRIVER and grant.driver['parent']in(DAFA,DAOSHENG,ROOT) or grant.root==ROOT
                       and job.request.payload['source']['facts'].get('zhenwu_empowered_heguang')is True)):
                    raise Rejected('源姿态视图已过期，当前命中不具备已提交事务继续安装资格')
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
            if check_snapshots:self._validate_snapshots(grant)
            return grant

    def finish(self,lease,reason='finished'):
        with self.registry.lock:
            self.registry._peer(lease,owner=True)
            duel=self.duels.get(self.members.get(lease.token))
            if duel is not None:self._cancel(duel,reason)

    def close(self,lease):
        with self.registry.lock:
            self.stores.pop(lease.token, None)
            self.battlefield_identities.pop(lease.token,None)
            self.finish(lease,'disconnect_or_scene_change')
            for token,grant in tuple(self.grants.items()):
                if grant.battlefield is not None and lease in (grant.source,grant.target):
                    self.grants.pop(token)
            self.pending.pop(lease.token,None);self.modes.pop(lease.token,None)
            self.guixuan_knockdowns.pop(lease.token,None)
            for event,pulse in tuple(self.gaibang_counters.items()):
                if pulse.source==lease:self.gaibang_counters.pop(event)
                elif lease.token in pulse.contacts and lease.actor not in pulse.results:
                    pulse.results[lease.actor]=False
            for pending in(self.heguang_pojun_controls,self.pojun_controls,self.shouzhong_counters,self.pojun_pulls):
                for token,queue in tuple(pending.items()):
                    for event,pulse in tuple(queue.items()):
                        if lease in (pulse.source,pulse.target):queue.pop(event)
                    if not queue:pending.pop(token)
            for key in tuple(self.sent_pk):
                if lease.token in key:self.sent_pk.pop(key)
