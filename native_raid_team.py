"""真实在线连接的队伍注册表；成员快照与出站队列由各自socket线程维护。"""
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass,field,replace
import copy,hashlib,math,socket,threading,time,uuid
import native_raid_team_protocol as wire
from static.dungeons import team_protocol as base

NORMAL_CAPACITY=5 # 原团队按每五个 iMember_idx 席位划分小队。
INVITE_TTL=60 # 本地邀请有效期，未冒称原服计时。
MAX_OUTBOX=512
class TeamRejected(ValueError):pass

@dataclass(frozen=True)
class PeerLease:
    actor:int
    token:str
    owner_thread:int

@dataclass(frozen=True)
class _PetShowNotice:
    source:PeerLease
    scope:tuple
    packet:bytes

def _pet_show_scope(peer):
    m=peer.member
    return m['map_id'],peer.scene,m.get('instance',0),m.get('layer',0),m.get('instance_opened_at',0)

def _pet_show_visible(source,target,scope):
    # 与本地玩家可见策略一致的5000引擎单位；不是2500300技能作用半径。
    return (source is not target and source.ready and target.ready
            and source.connection.fileno()>=0 and target.connection.fileno()>=0
            and _pet_show_scope(source)==scope==_pet_show_scope(target)
            and math.hypot(source.member['x']-target.member['x'],source.member['y']-target.member['y'])<=5000)

@dataclass
class _Peer:
    lease:PeerLease
    connection:socket.socket
    nonce:str
    member:dict
    scene:str
    ready:bool=False
    outbox:deque=field(default_factory=deque)
    team_id:int=0
    combat:dict|None=None
    image_receipts:dict=field(default_factory=dict)
    social_store:object|None=None
    departing:bool=False

@dataclass(frozen=True)
class _Room:
    team_id:int
    team_type:int
    leader:int
    members:tuple
    entered:dict
    revision:int=1
    arranged:dict|None=None

    def member_slots(self):
        if self.arranged is not None:return self.arranged
        return {member.actor:i for i,member in enumerate(self.members)}

@dataclass(frozen=True)
class _Invite:
    token:str
    team_id:int
    inviter:PeerLease
    target:PeerLease
    expires:float

class Registry:
    def __init__(self,*,clock=time.monotonic,wall_clock=time.time):
        from fashion_multi_invites import Invitations
        from fashion_lotus_guests import LotusGuests
        from fashion_ground_passenger import GroundPassengers
        from fashion_mahjong import Tiles
        from fashion_ruxi import Audience
        from fashion_zhuoji import Chickens
        from fashion_peanut import Peanuts
        from fashion_xiangsi_trees import SummonViews
        from fashion_rest_summon_views import RestSummonViews
        from fashion_fish_views import FishViews
        from fashion_couch_views import CouchViews, DancerViews
        from fashion_xiangsi import BIRTH as XIANGSI_BIRTH, original as xiangsi_source
        from fashion_star_stack import BASE as STAR_BASE
        from fashion_wenxin import Invitations as WenxinInvitations, WenxinViews
        from fashion_sheyue import CannonViews
        from fashion_sheyue_passenger import Guests as CannonGuests
        from native_drunk_party import PartyVisits
        from native_rally_invites import RallyInvites
        from native_jinlan_creation import JinlanCreations
        from native_personal_friends import PersonalFriends
        from native_tongxin_ceremony import TongxinCeremonies
        from native_tongxin_prepare import TongxinPreparation
        from housing_villa_union import VillaUnions
        self.clock=clock;self.wall_clock=wall_clock;self.lock=threading.RLock()
        # 人数查询只拿此锁；临界区不调用业务回调或申请其他锁。
        self.presence_lock=threading.Lock()
        self.peers={};self.actors={};self.rooms={};self.invites={}
        self._activations={}
        self.interaction_invites=Invitations(self)
        self.lotus_guests=LotusGuests(self)
        self.ground_passengers=GroundPassengers(self)
        self.mahjong_tiles=Tiles(self)
        self.ruxi_audience=Audience(self)
        self.zhuoji=Chickens(self)
        self.peanuts=Peanuts(self)
        self.xiangsi=SummonViews(self,key='xiangsi',birth=XIANGSI_BIRTH,
            mark_statuses=lambda bid:xiangsi_source()['buffs'][str(bid)]['native_status_parameters'])
        self.star_stacks=SummonViews(self,key='star_stack',birth=STAR_BASE,mark_statuses=lambda bid:())
        self.rest_summons=RestSummonViews(self)
        self.fish_views=FishViews(self)
        self.couch_views=CouchViews(self)
        self.couch_dancers=DancerViews(self)
        self.wenxin_invites=WenxinInvitations(self)
        self.wenxin_views=WenxinViews(self)
        self.cannon_views=CannonViews(self)
        self.cannon_guests=CannonGuests(self)
        self.wenxin_rooms={}
        self.drunk_visits=PartyVisits(self)
        self.rally_invites=RallyInvites(self)
        self.jinlan=JinlanCreations(self)
        self.personal_friends=PersonalFriends(self)
        self.tongxin_prepare=TongxinPreparation(self)
        self.tongxin_ceremony=TongxinCeremonies(self)
        self.villa_unions=VillaUnions(self)
        self.rest_drags={}
        self.xiaoye_gather_ready={}
        self.xiaoye_reminded={}
        self.namespace=uuid.uuid4().hex;self.serial=0
        from native_yulingong_team import TeamHost
        from native_yulingong_team_run import TeamRuns
        self.yulingong_host=TeamHost(self)
        self.yulingong_runs=TeamRuns(self.yulingong_host)

    def _peer(self,lease,*,owner=False):
        p=self.peers.get(lease.token)
        if p is None or p.lease is not lease:raise TeamRejected('在线连接凭据已失效')
        if owner and threading.get_ident()!=lease.owner_thread:raise TeamRejected('队伍操作必须回到所属socket线程')
        if p.connection.fileno()<0:raise TeamRejected('游戏连接已经关闭')
        return p

    def _member(self,actor,member):
        if member['actor']!=actor or(actor>>48)&15!=1:raise TeamRejected('角色与连接成员身份不一致')
        wire.member_record(member) # 原wire边界校验；只保存owner刚提供的快照。
        return copy.deepcopy(member)

    @contextmanager
    def activation(self,actor,nonce,connection):
        owner=(connection,nonce,threading.get_ident())
        with self.lock:
            token=self.actors.get(actor)
            if token is not None:
                peer=self.peers[token]
                if (peer.connection is not connection or peer.nonce!=nonce
                        or peer.lease.owner_thread!=owner[2]):
                    raise TeamRejected('同一角色已有在线连接')
            reservation=self._activations.get(actor)
            if reservation is not None and reservation!=owner:
                raise TeamRejected('同一角色正在由其他连接激活')
            created=reservation is None
            if created:self._activations[actor]=owner
        try:
            yield
        finally:
            if created:
                with self.lock:del self._activations[actor]

    def register(self,actor,nonce,connection,member,*,scene,ready=False):
        if not isinstance(connection,socket.socket):raise TeamRejected('必须登记真实游戏socket连接')
        connection.getpeername() # 已连接socket；不接受占位对象或监听器。
        if type(nonce)is not str or not nonce or type(scene)is not str or not scene:raise TeamRejected('实际角色会话/场景身份缺失')
        if type(ready)is not bool:raise TeamRejected('实际场景就绪状态缺失')
        snapshot=self._member(actor,member)
        with self.lock:
            reservation=self._activations.get(actor)
            if reservation is not None and reservation!=(connection,nonce,threading.get_ident()):
                raise TeamRejected('同一角色正在由其他连接激活')
            if actor in self.actors:
                old=self.peers[self.actors[actor]]
                if old.connection is connection and old.nonce==nonce and old.lease.owner_thread==threading.get_ident():return old.lease
                raise TeamRejected('同一角色已有在线连接')
            if any(p.connection is connection for p in self.peers.values()):raise TeamRejected('该连接须先注销旧角色')
            lease=PeerLease(actor,uuid.uuid4().hex,threading.get_ident())
            peer=_Peer(lease,connection,nonce,snapshot,scene,ready)
            with self.presence_lock:
                self.peers[lease.token]=peer
                self.actors[actor]=lease.token
            return lease

    def publish(self,lease,member,*,scene,ready=False):
        snapshot=self._member(lease.actor,member)
        if type(scene)is not str or not scene:raise TeamRejected('实际场景身份缺失')
        if type(ready)is not bool:raise TeamRejected('实际场景就绪状态缺失')
        with self.lock:
            p=self._peer(lease,owner=True)
            with self.presence_lock:p.member=snapshot;p.scene=scene;p.ready=ready
            from native_azhu_team_history import record as record_team_history
            record_team_history(self,p.team_id)

    def bind_social_store(self,lease,store):
        with self.lock:
            peer=self._peer(lease,owner=True)
            if store.actor!=lease.actor:
                raise ValueError('社交存档与角色连接不一致')
            if peer.social_store is not None and peer.social_store is not store:
                self.jinlan.depart(lease)
                self.villa_unions.depart(lease)
                self.personal_friends.depart(lease)
            peer.social_store=store

    def social_peer(self,actor):
        peer=self.peers.get(self.actors.get(actor))
        if peer is not None and peer.ready and peer.connection.fileno()>=0 and peer.social_store is not None:
            return peer

    def publish_combat(self,lease,snapshot):
        with self.lock:
            p=self._peer(lease,owner=True)
            if snapshot is not None and tuple(snapshot['scope'])!=(lease.actor,p.member['map_id'],p.scene,p.member.get('instance',0)):
                raise TeamRejected('技能快照与本连接场景不符')
            from native_azhu_shared_admission import observe_combat
            p.combat=None if snapshot is None else dict(copy.deepcopy(snapshot),published_at=self.clock())
            observe_combat(self,p,snapshot)

    def combat_peers(self,lease,*,same_subteam=False):
        with self.lock:
            return self._combat_peers(self._peer(lease,owner=True),same_subteam=same_subteam)

    def _combat_peers(self,p,*,same_subteam=False):
        room=self.rooms.get(p.team_id)
        if room is None:return ()
        members=room.members
        if same_subteam and room.team_type==2:
            slots=room.member_slots()
            subteam=slots[p.lease.actor]//NORMAL_CAPACITY
            members=tuple(member for member in members if slots[member.actor]//NORMAL_CAPACITY==subteam)
        result=[]
        for member in members:
            peer=self.peers[member.token]
            if(member is p.lease or not peer.ready or peer.connection.fileno()<0 or peer.combat is None):continue
            if tuple(peer.combat['scope'])!=(member.actor,peer.member['map_id'],peer.scene,peer.member.get('instance',0)):continue
            result.append(dict(copy.deepcopy(peer.combat),lease_token=member.token,team_id=room.team_id))
        return tuple(result)

    def poll(self,lease):
        with self.lock:
            self.rally_invites.expire()
            self.jinlan.expire()
            self.personal_friends.expire()
            self.tongxin_prepare.expire()
            self.villa_unions.expire()
            p=self._peer(lease,owner=True);packets=[]
            for packet in p.outbox:
                if isinstance(packet,_PetShowNotice):
                    source=self.peers.get(packet.source.token)
                    if source is None or source.lease is not packet.source or not _pet_show_visible(source,p,packet.scope):
                        continue
                    packet=packet.packet
                packets.append(packet)
            p.outbox.clear();return packets

    def pet_show_relay(self,lease,packet,commit):
        with self.lock:
            source=self._peer(lease,owner=True)
            if not source.ready:raise TeamRejected('宠物嬉戏场景尚未就绪')
            scope=_pet_show_scope(source)
            targets=[p for p in self.peers.values() if _pet_show_visible(source,p,scope)]
            if any(len(p.outbox)>=MAX_OUTBOX for p in targets):
                raise TeamRejected('宠物嬉戏观察者出站队列已满')
            result=commit()
            notice=_PetShowNotice(lease,scope,packet)
            for target in targets:target.outbox.append(notice)
            return result

    def _deliver(self,batches,*,disconnect=False):
        # 所有包在改变成员关系前编码完成；socket发送仅由接收者owner的poll执行。
        for lease,packets in batches:
            p=self._peer(lease)
            if not disconnect and len(p.outbox)+len(packets)>MAX_OUTBOX:raise TeamRejected('在线队员出站队列已满')
        for lease,packets in batches:self.peers[lease.token].outbox.extend(packets)

    def _packet(self,room):
        return wire.info(room.team_id,room.team_type,room.leader,
            [self._peer(lease).member for lease in room.members],entered=room.entered,slots=room.member_slots())

    def _room(self,lease,*,leader=False):
        p=self._peer(lease,owner=True);room=self.rooms.get(p.team_id)
        if room is None:raise TeamRejected('当前角色没有队伍')
        if leader and room.leader!=lease.actor:raise TeamRejected('此操作需要真实队长')
        return room

    @staticmethod
    def _capacity(room):return NORMAL_CAPACITY if room.team_type==1 else wire.MAX_MEMBERS

    def initial(self,lease):
        with self.lock:
            p=self._peer(lease,owner=True)
            return [self._packet(self.rooms[p.team_id])]if p.team_id else []

    def create(self,lease,flag=1):
        with self.lock:
            p=self._peer(lease,owner=True)
            if flag not in(0,1):raise TeamRejected('原创建标记只支持已观测0/1')
            if p.team_id:
                self._deliver([(lease,[self._packet(self.rooms[p.team_id]),base.create_result(0,flag)])]);return p.team_id
            self.serial+=1
            team_id=(3<<48)|int.from_bytes(hashlib.sha256(f'{self.namespace}:{self.serial}'.encode()).digest()[:6],'big')
            room=_Room(team_id,1,lease.actor,(lease,),{lease.actor:int(self.wall_clock())})
            packet=self._packet(room)
            self._deliver([(lease,[packet,base.create_result(0,flag)])])
            self.rooms[team_id]=room;p.team_id=team_id
            return team_id

    def change_type(self,lease,team_type):
        with self.lock:
            room=self._room(lease,leader=True)
            if team_type not in(1,2)or(team_type==1 and len(room.members)>NORMAL_CAPACITY):raise TeamRejected('队伍类型/人数不符')
            arranged=room.arranged if team_type==2 else None
            new=replace(room,team_type=team_type,arranged=arranged,revision=room.revision+1);packet=self._packet(new)
            batches=[(member,([base.change_result(team_type)]if member is lease else[wire.type_changed(team_type)])+[packet])for member in room.members]
            self._deliver(batches);self.rooms[room.team_id]=new
            from native_azhu_team_history import record as record_team_history
            record_team_history(self,room.team_id)

    def arrange_positions(self,lease,positions):
        with self.lock:
            room=self._room(lease,leader=True)
            if room.team_type!=2:raise TeamRejected('团队换位需要团队模式')
            slots=dict(positions)
            if len(slots)!=len(positions) or set(slots)!={member.actor for member in room.members}:
                raise TeamRejected('团队换位须包含全部真实队员各一次')
            indices=set(slots.values())
            if len(indices)!=len(slots) or any(not 0<=index<wire.MAX_MEMBERS for index in indices):
                raise TeamRejected('团队换位席位重复或越界')
            new=replace(room,arranged=slots,revision=room.revision+1)
            notice=wire.positions_arranged(room.team_id,slots)
            batches=[(member,[wire.arrange_result(0),notice] if member is lease else [notice]) for member in room.members]
            self._deliver(batches);self.rooms[room.team_id]=new
            from native_azhu_team_history import record as record_team_history
            record_team_history(self,room.team_id)

    def _expire(self):
        now=self.clock()
        self.invites={key:value for key,value in self.invites.items()if value.expires>now}

    def invite(self,lease,target_actor):
        with self.lock:
            room=self._room(lease,leader=True);self._expire()
            target_token=self.actors.get(target_actor)
            if target_token is None:raise TeamRejected('被邀请角色尚未连接本机服务器')
            p=self._peer(self.peers[target_token].lease)
            if p.team_id:raise TeamRejected('被邀请角色已经在队伍中')
            if len(room.members)>=self._capacity(room):raise TeamRejected('当前队伍人数已满')
            old=next((v for v in self.invites.values()if v.team_id==room.team_id and v.target is p.lease and v.inviter is lease),None)
            if old is None:
                if len(self.invites)>=512:raise TeamRejected('待处理邀请数量已满')
                invitation=_Invite(uuid.uuid4().hex,room.team_id,lease,p.lease,self.clock()+INVITE_TTL)
            else:invitation=old
            packet=wire.invite_notify(self._peer(lease).member,room.team_id,room.team_type,room.leader,len(room.members))
            self._deliver([(lease,[wire.invite_result(0,p.member['name'])]),(p.lease,[packet])])
            self.invites[invitation.token]=invitation
            return invitation.token

    def pending(self,lease):
        with self.lock:
            self._peer(lease,owner=True);self._expire()
            return tuple(dict(token=v.token,team_id=v.team_id,inviter=v.inviter.actor,
                inviter_name=self._peer(v.inviter).member['name'],expires=v.expires)
                for v in self.invites.values()if v.target is lease)

    def answer(self,lease,token,accepted):
        if type(accepted)is not bool:raise TeamRejected('邀请选择必须是明确同意或拒绝')
        with self.lock:
            p=self._peer(lease,owner=True);self._expire();invitation=self.invites.get(token)
            if invitation is None or invitation.target is not lease:raise TeamRejected('邀请已失效或不属于当前连接')
            room=self.rooms.get(invitation.team_id)
            if room is None or invitation.inviter not in room.members or room.leader!=invitation.inviter.actor:raise TeamRejected('原邀请队长/队伍已变更')
            if not accepted:self.invites.pop(token);return False
            if p.team_id:raise TeamRejected('当前角色已加入其他队伍')
            if len(room.members)>=self._capacity(room):raise TeamRejected('当前队伍人数已满')
            entered={**room.entered,lease.actor:int(self.wall_clock())}
            arranged=room.arranged
            index=len(room.members)
            if arranged is not None:
                occupied=set(arranged.values())
                index=next(slot for slot in range(wire.MAX_MEMBERS) if slot not in occupied)
                arranged={**arranged,lease.actor:index}
            new=replace(room,members=(*room.members,lease),entered=entered,arranged=arranged,revision=room.revision+1)
            packet=self._packet(new)
            joined=wire.joined(p.member,entered=entered[lease.actor],index=index)
            batches=[(member,[joined,packet])for member in room.members]
            batches.append((lease,[wire.entered(room.team_id),packet]))
            self._deliver(batches);self.rooms[room.team_id]=new;p.team_id=room.team_id
            self.villa_unions.team_changed(room.team_id)
            from native_azhu_team_history import record as record_team_history
            record_team_history(self,room.team_id)
            self.invites={k:v for k,v in self.invites.items()if v.target is not lease}
            return True

    def answer_native(self,lease,value):
        with self.lock:
            self._peer(lease,owner=True);self._expire()
            if value['server']!=0:raise TeamRejected('邀请应答的本地队伍服务器不符')
            choices=[v for v in self.invites.values()if v.target is lease and v.team_id==value['team_id']and v.inviter.actor==value['inviter']]
            if len(choices)!=1:raise TeamRejected('找不到此连接的原邀请')
            # 原字段是iRet；当前本地服务以0表示成功同意，非0为拒绝。
            return self.answer(lease,choices[0].token,value['result']==0)

    def _leave(self,lease,*,reply):
        p=self._peer(lease,owner=True);room=self.rooms.get(p.team_id)
        if room is None:raise TeamRejected('当前角色没有队伍')
        remaining=tuple(v for v in room.members if v is not lease)
        own=([base.leave_result(room.team_id)]if reply else[])+[base.dismissed(room.team_id)]
        batches=[(lease,own)]if reply else[]
        if remaining:
            leader=room.leader if room.leader!=lease.actor else remaining[0].actor
            arranged=None if room.arranged is None else {actor:slot for actor,slot in room.arranged.items() if actor!=lease.actor}
            new=replace(room,members=remaining,leader=leader,arranged=arranged,
                entered={a:t for a,t in room.entered.items()if a!=lease.actor},revision=room.revision+1)
            packet=self._packet(new)
            notice=[wire.left(lease.actor,room.team_id)]
            if leader!=room.leader:notice.append(wire.leader_changed(room.team_id,leader))
            batches.extend((member,[*notice,packet])for member in remaining)
        # 正常操作受队列背压约束；断线撤销不能被另一队员未读取通知阻止。
        # 一个最多40人room的关闭通知仅能额外加入有限的离队/换队长/Info。
        self._deliver(batches,disconnect=not reply)
        if remaining:self.rooms[room.team_id]=new
        else:self.rooms.pop(room.team_id)
        self.villa_unions.team_changed(room.team_id)
        p.team_id=0
        from native_azhu_team_history import record as record_team_history
        record_team_history(self,room.team_id)
        self.invites={k:v for k,v in self.invites.items()if v.inviter is not lease and v.target is not lease}

    def leave(self,lease):
        with self.lock:self._leave(lease,reply=True)

    def dismiss(self,lease):
        with self.lock:
            room=self._room(lease,leader=True)
            self._deliver([(member,([base.dismiss_result()]if member is lease else[])+[base.dismissed(room.team_id)])for member in room.members])
            for member in room.members:self._peer(member).team_id=0
            self.rooms.pop(room.team_id)
            self.villa_unions.team_changed(room.team_id)
            from native_azhu_team_history import record as record_team_history
            record_team_history(self,room.team_id)
            self.invites={k:v for k,v in self.invites.items()if v.team_id!=room.team_id}

    def unregister(self,lease):
        with self.lock:
            if lease.token not in self.peers:return
            p=self._peer(lease,owner=True)
            with self.presence_lock:p.departing=True
            try:
                if p.team_id:self._leave(lease,reply=False)
                self.invites={k:v for k,v in self.invites.items()if v.inviter is not lease and v.target is not lease}
                self.interaction_invites.depart(lease,None)
                self.lotus_guests.depart(lease,None)
                self.ground_passengers.depart(lease,None)
                self.mahjong_tiles.depart(lease,None)
                self.ruxi_audience.depart(lease,None)
                self.zhuoji.depart(lease,None)
                self.peanuts.depart(lease,None)
                self.xiangsi.depart(lease,None)
                self.star_stacks.depart(lease,None)
                self.rest_summons.depart(lease,None)
                self.fish_views.depart(lease,None)
                self.couch_views.depart(lease,None)
                self.couch_dancers.depart(lease,None)
                self.wenxin_invites.depart(lease,None)
                self.wenxin_views.depart(lease,None)
                self.cannon_guests.depart(lease,None)
                self.cannon_views.depart(lease,None)
                self.rally_invites.departed(lease)
                self.jinlan.depart(lease)
                self.villa_unions.depart(lease)
                self.personal_friends.depart(lease)
                self.tongxin_ceremony.depart(lease)
                self.rest_drags.pop(lease.token,None)
                with self.presence_lock:
                    self.peers.pop(lease.token);self.actors.pop(lease.actor)
                self.tongxin_prepare.expire()
            finally:
                with self.presence_lock:p.departing=False

    def room_snapshot(self,team_id):
        with self.lock:
            room=self.rooms.get(team_id)
            if room is None:return None
            peers=[self._peer(lease)for lease in room.members]
            return dict(team_id=team_id,team_type=room.team_type,leader=room.leader,revision=room.revision,
                members=tuple(p.lease.actor for p in peers),leases=tuple(p.lease for p in peers),
                member_snapshots=tuple(copy.deepcopy(p.member)for p in peers),
                member_readiness={p.lease.actor:p.ready for p in peers},
                scopes=tuple((p.lease.actor,p.member['map_id'],p.scene,p.member.get('instance',0))for p in peers))

    def online(self):
        with self.lock:
            return tuple(dict(actor=p.lease.actor,name=p.member['name'],scene=p.scene,
                team_id=p.team_id,map_id=p.member['map_id'],level=p.member['level'],ready=p.ready)for p in self.peers.values()if p.connection.fileno()>=0)

    def scene_population(self, map_id, instance):
        with self.presence_lock:
            return sum(not peer.departing and peer.connection.fileno() >= 0 and peer.member['map_id'] == map_id
                       and peer.member.get('instance', 0) == instance for peer in self.peers.values())

    def scene_actors(self, map_id, instance, opened_at):
        with self.presence_lock:
            return {peer.lease.actor for peer in self.peers.values()
                    if not peer.departing and peer.ready and peer.connection.fileno() >= 0 and peer.member['map_id'] == map_id
                    and peer.member.get('instance') == instance and peer.member.get('instance_opened_at') == opened_at}

    def xiaoye_gather(self, lease, *, instance, guild, battle, eligible, packet):
        from family_xiaoye import GATHER_COOLDOWN_SECONDS

        with self.lock:
            source = self._peer(lease, owner=True)
            if not source.ready or source.member.get('instance') != instance:
                raise TeamRejected('召集前须完成枭野位面加载。')
            key = guild, battle
            now = self.clock()
            if now < self.xiaoye_gather_ready.get(key, 0):
                raise TeamRejected('召集帮众冷却中。')
            batches = [(peer.lease, [packet]) for peer in self.peers.values()
                       if peer.lease is not lease and peer.lease.actor in eligible and peer.ready
                       and peer.connection.fileno() >= 0 and peer.member.get('instance') != instance]
            if not batches:
                raise TeamRejected('当前没有可召集的在线帮众。')
            self._deliver(batches)
            self.xiaoye_gather_ready[key] = now + GATHER_COOLDOWN_SECONDS

    def xiaoye_remind(self, lease, *, leader, guild, week, packet):
        with self.lock:
            self._peer(lease, owner=True)
            key = lease.actor, guild
            if self.xiaoye_reminded.get(key) == week:
                return
            token = self.actors.get(leader)
            if token is None:
                raise TeamRejected('帮主当前不在线。')
            peer = self.peers[token]
            if not peer.ready or peer.connection.fileno() < 0:
                raise TeamRejected('帮主当前未进入游戏场景。')
            self._deliver([(peer.lease, [packet])])
            self.xiaoye_reminded[key] = week

    def member_multiple_relay(self,lease,actors,packet,*,leader_only,commit):
        with self.lock:
            room=self._room(lease,leader=leader_only)
            peers={member.actor:member for member in room.members}
            if len(actors)>5 or not set(actors)<=set(peers):raise TeamRejected('会员倍率同步成员已经离队')
            batches=[(peers[actor],[packet])for actor in actors if actor!=lease.actor]
            for member,packets in batches:
                peer=self._peer(member)
                if len(peer.outbox)+len(packets)>MAX_OUTBOX:raise TeamRejected('在线队员出站队列已满')
            commit()
            self._deliver(batches)

class RaidTeam:
    """Coordinator适配器：本连接请求直接返回，其他成员由各自poll出队。"""
    def __init__(self,registry,coordinator,emit,*,effects=None):
        self.registry=registry;self.c=coordinator;self.emit=emit;self.actor=coordinator.role['actor_id'];self.detached=False
        self.effects=effects
        self.lease=registry.register(self.actor,coordinator.session_nonce,coordinator.connection,
            coordinator.team_member(),scene=coordinator.npcs.scene,ready=coordinator.scene_ready)
    def _publish(self):
        if self.detached:raise TeamRejected('队伍连接已注销')
        self.registry.publish(self.lease,self.c.team_member(),scene=self.c.npcs.scene,ready=self.c.scene_ready)
        if self.effects is not None:self.registry.publish_combat(self.lease,self.effects())
    def refresh_effects(self):
        self._publish()
    def clear_effects(self, *, location=None, instance=0):
        # 角色重选或切图开始时立即撤下旧场景可用性。
        with self.registry.lock:
            peer=self.registry._peer(self.lease,owner=True)
            peer.combat=None
            with self.registry.presence_lock:
                peer.ready=False
                from native_azhu_team_history import record as record_team_history
                record_team_history(self.registry,peer.team_id)
                if location is not None:
                    peer.member.update(map_id=location['map_id'], x=location['x'], y=location['y'], instance=instance)
    def own_membership(self):
        with self.registry.lock:
            p=self.registry._peer(self.lease,owner=True)
            if(self.detached or self.c.team is not self or p.connection is not self.c.connection
                or p.nonce!=self.c.session_nonce or self.actor!=self.c.role['actor_id']):
                raise TeamRejected('队伍自身成员与当前角色连接不符')
            room=self.registry.rooms.get(p.team_id)
            if room is not None and self.lease not in room.members:raise TeamRejected('队伍自身成员关系已变更')
            return p.team_id,room.team_type if room else 1
    @property
    def team_id(self):
        with self.registry.lock:return self.registry._peer(self.lease,owner=True).team_id
    @property
    def team_type(self):
        view=self.registry.room_snapshot(self.team_id);return view['team_type']if view else 1
    @property
    def leader(self):
        view=self.registry.room_snapshot(self.team_id);return view['leader']if view else 0
    @property
    def member_actor_ids(self):
        view=self.registry.room_snapshot(self.team_id);return view['members']if view else ()
    def tongxin_partner_distance(self):
        with self.registry.lock:
            own=self.registry._peer(self.lease,owner=True)
            room=self.registry.rooms.get(own.team_id)
            if room is None or not own.ready or own.social_store is None:return None
            relation=own.social_store.state.social['tongxin']
            if relation is None:return None
            partner_lease=next((lease for lease in room.members if lease.actor==relation['partner']),None)
            if partner_lease is None:return None
            partner=self.registry._peer(partner_lease)
            if not partner.ready or partner.social_store is None:return None
            if((own.member['map_id'],own.scene,own.member.get('instance',0))
                !=(partner.member['map_id'],partner.scene,partner.member.get('instance',0))):return None
            reciprocal=partner.social_store.state.social['tongxin']
            if reciprocal is None or (relation['partner'],reciprocal['partner'],relation['id'])!=(partner_lease.actor,self.actor,reciprocal['id']):return None
            return math.hypot(own.member['x']-partner.member['x'],own.member['y']-partner.member['y'])
    def has_friend_in_team(self):
        with self.registry.lock:
            own=self.registry._peer(self.lease,owner=True)
            room=self.registry.rooms.get(own.team_id)
            if room is None or not own.ready or own.social_store is None:return False
            friends=own.social_store.state.social['personal_friends']
            for lease in room.members:
                if lease.actor==self.actor:continue
                peer=self.registry._peer(lease)
                if not peer.ready:continue
                if((own.member['map_id'],own.scene,own.member.get('instance',0))
                    !=(peer.member['map_id'],peer.scene,peer.member.get('instance',0))):continue
                if f'{lease.actor:016x}' in friends:return True
            return False
    def initial(self):self._publish();return self.registry.initial(self.lease)
    def poll_replies(self):
        self._publish()
        from native_career_image_team import poll as image_team_poll
        return self.registry.poll(self.lease)+image_team_poll(self)
    def pet_show_relay(self,packet,commit):
        self._publish()
        return self.registry.pet_show_relay(self.lease,packet,commit)
    def invite(self,actor):self._publish();return self.registry.invite(self.lease,actor)
    def answer(self,token,accepted):self._publish();return self.registry.answer(self.lease,token,accepted)
    def pending(self):return self.registry.pending(self.lease)
    def detach(self):
        if self.detached:return []
        old=self.team_id;self.registry.unregister(self.lease);self.detached=True
        return [base.dismissed(old)]if old else []
    close=detach
    def handle_request(self,mid,inner):
        from native_jinlan_creation import REQUESTS as JINLAN_REQUESTS
        from native_personal_friends import REQUESTS as FRIEND_REQUESTS
        from native_tongxin_prepare import REQUEST as TONGXIN_PREPARE
        from native_tongxin_protocol import CARVE, CONFIRM, ENTER_CEREMONY

        if mid == TONGXIN_PREPARE:
            self._publish()
            return self.registry.tongxin_prepare.handle(self.lease, inner)
        if mid == ENTER_CEREMONY:
            self._publish()
            return self.registry.tongxin_ceremony.open(self, inner)
        if mid in (CARVE, CONFIRM):
            return self.registry.tongxin_ceremony.handle(self, mid, inner)
        if mid in JINLAN_REQUESTS:
            return self.registry.jinlan.handle(self,mid,inner)
        if mid in FRIEND_REQUESTS:
            return self.registry.personal_friends.handle(self,mid,inner)
        if mid not in wire.REQUESTS:return None
        # 原角色选择前的查询使用保留RID10，沿用已留证的SoloTeam阶段处理。
        if len(inner)>=24 and int.from_bytes(inner[16:24],'big')==10:return []
        value=wire.decode_request(mid,inner,self.actor);self._publish()
        try:
            if mid==0x23bd:self.registry.create(self.lease,value)
            elif mid==0x23ab:return [*self.registry.poll(self.lease),*self.registry.initial(self.lease)]
            elif mid==0x235f:self.registry.change_type(self.lease,value)
            elif mid==wire.POS_ARRANGE_REQ:self.registry.arrange_positions(self.lease,value)
            elif mid==0x2329:
                if value!=self.team_id:raise TeamRejected('解散请求队伍身份不符')
                self.registry.dismiss(self.lease)
            elif mid==0x2338:
                if value!=self.actor:raise TeamRejected('离队请求须携带本角色RID')
                self.registry.leave(self.lease)
            elif mid==0x232f:
                peers=self.registry.online()
                found=[p for p in peers if(p['actor']==value['target']if value['target']else p['name']==value['name'])]
                if len(found)!=1 or(value['name']and value['name']!=found[0]['name']):raise TeamRejected('邀请目标身份/名称不符')
                self.registry.invite(self.lease,found[0]['actor'])
            elif mid==0x2332:self.registry.answer_native(self.lease,value)
        except TeamRejected as error:
            self.emit('raid_team_rejected',actor=self.actor,mid=mid,reason=str(error))
            if mid==0x23bd:return [base.create_result(-1,value)]
            if mid==0x235f:return [base.change_result(value,-1)]
            if mid==wire.POS_ARRANGE_REQ:return [wire.arrange_result(-1)]
            if mid==0x2329:return [base.dismiss_result(-1)]
            if mid==0x2338:return [base.leave_result(self.team_id,-1)]
            if mid==0x232f:return [wire.invite_result(-1,value['name'])]
            return [wire.entered(value['team_id'],-1)]
        return self.registry.poll(self.lease)
