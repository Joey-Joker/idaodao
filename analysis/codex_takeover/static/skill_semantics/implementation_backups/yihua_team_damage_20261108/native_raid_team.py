"""真实在线连接的队伍注册表；成员快照与出站队列由各自socket线程维护。"""
from collections import deque
from dataclasses import dataclass,field,replace
import copy,hashlib,socket,threading,time,uuid
import native_raid_team_protocol as wire
from static.dungeons import team_protocol as base

NORMAL_CAPACITY=5 # 本地普通队伍规则；团队边界采用原233B数组40。
INVITE_TTL=60 # 本地邀请有效期，未冒称原服计时。
MAX_OUTBOX=512
class TeamRejected(ValueError):pass

@dataclass(frozen=True)
class PeerLease:
    actor:int
    token:str
    owner_thread:int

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

@dataclass(frozen=True)
class _Room:
    team_id:int
    team_type:int
    leader:int
    members:tuple
    entered:dict
    revision:int=1

@dataclass(frozen=True)
class _Invite:
    token:str
    team_id:int
    inviter:PeerLease
    target:PeerLease
    expires:float

class Registry:
    def __init__(self,*,clock=time.monotonic,wall_clock=time.time):
        self.clock=clock;self.wall_clock=wall_clock;self.lock=threading.RLock()
        self.peers={};self.actors={};self.rooms={};self.invites={}
        self.namespace=uuid.uuid4().hex;self.serial=0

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

    def register(self,actor,nonce,connection,member,*,scene,ready=False):
        if not isinstance(connection,socket.socket):raise TeamRejected('必须登记真实游戏socket连接')
        connection.getpeername() # 已连接socket；不接受占位对象或监听器。
        if type(nonce)is not str or not nonce or type(scene)is not str or not scene:raise TeamRejected('实际角色会话/场景身份缺失')
        if type(ready)is not bool:raise TeamRejected('实际场景就绪状态缺失')
        snapshot=self._member(actor,member)
        with self.lock:
            if actor in self.actors:
                old=self.peers[self.actors[actor]]
                if old.connection is connection and old.nonce==nonce and old.lease.owner_thread==threading.get_ident():return old.lease
                raise TeamRejected('同一角色已有在线连接')
            if any(p.connection is connection for p in self.peers.values()):raise TeamRejected('该连接须先注销旧角色')
            lease=PeerLease(actor,uuid.uuid4().hex,threading.get_ident())
            self.peers[lease.token]=_Peer(lease,connection,nonce,snapshot,scene,ready)
            self.actors[actor]=lease.token
            return lease

    def publish(self,lease,member,*,scene,ready=False):
        snapshot=self._member(lease.actor,member)
        if type(scene)is not str or not scene:raise TeamRejected('实际场景身份缺失')
        if type(ready)is not bool:raise TeamRejected('实际场景就绪状态缺失')
        with self.lock:
            p=self._peer(lease,owner=True);p.member=snapshot;p.scene=scene;p.ready=ready

    def publish_combat(self,lease,snapshot):
        with self.lock:
            p=self._peer(lease,owner=True)
            if snapshot is not None and tuple(snapshot['scope'])!=(lease.actor,p.member['map_id'],p.scene,p.member.get('instance',0)):
                raise TeamRejected('技能快照与本连接场景不符')
            p.combat=None if snapshot is None else dict(copy.deepcopy(snapshot),published_at=self.clock())

    def combat_peers(self,lease):
        with self.lock:
            p=self._peer(lease,owner=True);room=self.rooms.get(p.team_id)
            if room is None:return ()
            result=[]
            for member in room.members:
                peer=self.peers[member.token]
                if(member is lease or not peer.ready or peer.connection.fileno()<0 or peer.combat is None):continue
                if tuple(peer.combat['scope'])!=(member.actor,peer.member['map_id'],peer.scene,peer.member.get('instance',0)):continue
                result.append(dict(copy.deepcopy(peer.combat),lease_token=member.token,team_id=room.team_id))
            return tuple(result)

    def poll(self,lease):
        with self.lock:
            p=self._peer(lease,owner=True);packets=list(p.outbox);p.outbox.clear();return packets

    def _deliver(self,batches,*,disconnect=False):
        # 所有包在改变成员关系前编码完成；socket发送仅由接收者owner的poll执行。
        for lease,packets in batches:
            p=self._peer(lease)
            if not disconnect and len(p.outbox)+len(packets)>MAX_OUTBOX:raise TeamRejected('在线队员出站队列已满')
        for lease,packets in batches:self.peers[lease.token].outbox.extend(packets)

    def _packet(self,room):
        return wire.info(room.team_id,room.team_type,room.leader,
            [self._peer(lease).member for lease in room.members],entered=room.entered)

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
            new=replace(room,team_type=team_type,revision=room.revision+1);packet=self._packet(new)
            batches=[(member,([base.change_result(team_type)]if member is lease else[wire.type_changed(team_type)])+[packet])for member in room.members]
            self._deliver(batches);self.rooms[room.team_id]=new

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
            new=replace(room,members=(*room.members,lease),entered=entered,revision=room.revision+1)
            packet=self._packet(new)
            joined=wire.joined(p.member,entered=entered[lease.actor],index=len(room.members))
            batches=[(member,[joined,packet])for member in room.members]
            batches.append((lease,[wire.entered(room.team_id),packet]))
            self._deliver(batches);self.rooms[room.team_id]=new;p.team_id=room.team_id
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
            new=replace(room,members=remaining,leader=leader,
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
        p.team_id=0
        self.invites={k:v for k,v in self.invites.items()if v.inviter is not lease and v.target is not lease}

    def leave(self,lease):
        with self.lock:self._leave(lease,reply=True)

    def dismiss(self,lease):
        with self.lock:
            room=self._room(lease,leader=True)
            self._deliver([(member,([base.dismiss_result()]if member is lease else[])+[base.dismissed(room.team_id)])for member in room.members])
            for member in room.members:self._peer(member).team_id=0
            self.rooms.pop(room.team_id)
            self.invites={k:v for k,v in self.invites.items()if v.team_id!=room.team_id}

    def unregister(self,lease):
        with self.lock:
            if lease.token not in self.peers:return
            p=self._peer(lease,owner=True)
            if p.team_id:self._leave(lease,reply=False)
            self.invites={k:v for k,v in self.invites.items()if v.inviter is not lease and v.target is not lease}
            self.peers.pop(lease.token);self.actors.pop(lease.actor)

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
    def clear_effects(self):
        self.registry.publish_combat(self.lease,None)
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
    def initial(self):self._publish();return self.registry.initial(self.lease)
    def poll_replies(self):
        self._publish()
        from native_career_image_team import poll as image_team_poll
        return self.registry.poll(self.lease)+image_team_poll(self)
    def invite(self,actor):self._publish();return self.registry.invite(self.lease,actor)
    def answer(self,token,accepted):self._publish();return self.registry.answer(self.lease,token,accepted)
    def pending(self):return self.registry.pending(self.lease)
    def detach(self):
        if self.detached:return []
        old=self.team_id;self.registry.unregister(self.lease);self.detached=True
        return [base.dismissed(old)]if old else []
    close=detach
    def handle_request(self,mid,inner):
        if mid not in wire.REQUESTS:return None
        # 原角色选择前的查询使用保留RID10，沿用已留证的SoloTeam阶段处理。
        if len(inner)>=24 and int.from_bytes(inner[16:24],'big')==10:return []
        value=wire.decode_request(mid,inner,self.actor);self._publish()
        try:
            if mid==0x23bd:self.registry.create(self.lease,value)
            elif mid==0x23ab:return [*self.registry.poll(self.lease),*self.registry.initial(self.lease)]
            elif mid==0x235f:self.registry.change_type(self.lease,value)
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
            if mid==0x2329:return [base.dismiss_result(-1)]
            if mid==0x2338:return [base.leave_result(self.team_id,-1)]
            if mid==0x232f:return [wire.invite_result(-1,value['name'])]
            return [wire.entered(value['team_id'],-1)]
        return self.registry.poll(self.lease)
