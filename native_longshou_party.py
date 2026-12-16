"""龙首山谢晋、阿筑第一首领及雷藏末段的真实队伍准入。

雷藏仅加入团长已经生成的第三首领。队长退出关闭遭遇，掉落沿原个人journal。
Registry锁只保护身份/消息队列；本人的Store与socket操作在锁外执行。
"""
from collections import deque
from dataclasses import dataclass,field
import copy,hashlib,math,uuid
from native_raid_team import RaidTeam,TeamRejected,MAX_OUTBOX

MAP=10906
PLANE=504306
BOSS=1
TEMPLATE=10105406
LEIZANG={512015:(11617,20251625,5,2),512016:(11618,20251601,10,4)}
POLICY='LOCAL shared Longshou Xiejin;one NPC owner;leader personal loot;reset only all members inactive'
FRESH_SECONDS=1.
_SEAL=object()


class Frame(bytes):
    def __new__(cls,raw,member,generation,*,spawn=False):
        value=super().__new__(cls,raw)
        value.member=member;value.generation=generation;value.spawn=spawn
        return value


@dataclass
class Encounter:
    team_id:int
    instance:int
    owner_lease:object
    map_id:int=MAP
    plane_id:int=PLANE
    boss_id:int=BOSS
    template_id:int=TEMPLATE
    created:int=0
    members:dict=field(default_factory=dict)
    generation:int=0
    npc:dict|None=None
    npc_identity:int=0
    closed:bool=False
    threat:dict=field(default_factory=dict)
    threat_receipts:set=field(default_factory=set)
    selected:str|None=None
    inactive_at:float|None=None
    leizang:object=None
    leizang_final:object=None
    bamen:object=None
    miaotianwang:object=None
    azhu_admission:bool=False
    azhu_sources_revision:int=0
    azhu_team_history:object=None
    azhu_party:object=None


@dataclass(frozen=True)
class SharedNpcTarget:
    seal:object
    member:object
    registry:object
    actor:int
    generation:int
    before:dict
    physical:tuple
    wire:tuple


def manager(team):
    if type(team)is not RaidTeam:raise TeamRejected('共享谢晋需要真实连接队伍')
    registry=team.registry
    with registry.lock:
        value=getattr(registry,'_longshou_party',None)
        if value is None:value=Manager(registry);registry._longshou_party=value
        return value


def admission(team,plane):
    from native_miaotianwang_shared import available,admit as admit_miao
    if available(team,plane):return admit_miao(team,plane)
    from native_shenwumen_bamen_party import ROUTES,admit
    if plane in ROUTES and type(team)is RaidTeam:return admit(manager(team),team,plane)
    if plane in LEIZANG and type(team)is RaidTeam:
        return manager(team).admit_leizang(team,plane)
    if plane!=PLANE or type(team)is not RaidTeam:return None
    team_id,_=team.own_membership()
    room=team.registry.room_snapshot(team_id)
    if room is None or len(room['members'])<2:return None
    return manager(team).admit(team)


def party_mode(team,plane):
    from native_miaotianwang_shared import available
    if available(team,plane):return 'shared_miaotianwang'
    from native_shenwumen_bamen_party import ROUTES
    if plane in ROUTES and type(team)is RaidTeam:
        team_id,_=team.own_membership();room=team.registry.room_snapshot(team_id)
        if room is not None and len(room['members'])>1:return 'shared_bamen'
    if plane in LEIZANG and type(team)is RaidTeam:
        team_id,_=team.own_membership();room=team.registry.room_snapshot(team_id)
        if room is not None and room['leader']!=team.actor:
            service=manager(team)
            with team.registry.lock:
                encounter=service.encounters.get(team_id)
                if encounter is not None and not encounter.closed and encounter.azhu_admission:
                    return 'shared_azhu'
            return 'shared_leizang'
        return 'solo'
    if plane!=PLANE or type(team)is not RaidTeam:return 'solo'
    team_id,_=team.own_membership();room=team.registry.room_snapshot(team_id)
    return 'shared_longshou'if room is not None and len(room['members'])>1 else'solo'


def session(c):return getattr(c,'shared_npc',None)


def publish_leizang(runtime):
    """团长原poll发布已生成的雷藏，跨线程读取只使用场次快照。"""
    r=runtime;ctx=r.context
    if(r.shared_npc is not None or not r.active()or ctx['plane_id']not in LEIZANG):return
    team=r.c.team
    if type(team)is not RaidTeam or r.boss is None:return
    mid,template,_,_=LEIZANG[ctx['plane_id']]
    if(r.index!=2 or(r.boss['row']['boss_id'],r.boss['row']['template_id'])!=(3,template)
        or ctx['map_id']!=mid or r.boss['hp'][0]<=0):return
    # 原未完成来袭须先按原身份提交，不能在IO重试中换成共享owner。
    if r.document_mechanics is not None and r.document_mechanics.pending is not None:return
    manager(team).publish_leizang(team,r)


def loaded(runtime):
    member=session(runtime.c)
    if member is None:return None
    member.loaded(runtime)
    return None if member.encounter.azhu_admission and member.is_owner else member


def send_owned_response(c,connection,packet):
    if type(packet)is not Frame:return False
    packet.member.send(connection,packet)
    return True


class Manager:
    def __init__(self,registry):
        self.registry=registry;self.encounters={}

    def admit(self,team):
        with self.registry.lock:
            room=self.registry._room(team.lease)
            if room.team_type!=1 or not 2<=len(room.members)<=5:
                raise TeamRejected('共享谢晋需要2至5人的原普通队伍')
            encounter=self.encounters.get(room.team_id)
            if encounter is not None and not encounter.closed and encounter.plane_id!=PLANE:
                raise TeamRejected('当前队伍已有其他共享话本场次')
            if encounter is None or encounter.closed:
                if room.leader!=team.actor:raise TeamRejected('请队长先进入龙首山')
                instance=int.from_bytes(hashlib.sha256(('shared-xiejin:'+uuid.uuid4().hex).encode()).digest()[:8],'big')or 1
                encounter=Encounter(room.team_id,instance,team.lease)
                self.encounters[room.team_id]=encounter
            if encounter.owner_lease not in room.members:raise TeamRejected('共享谢晋原队长已经离队')
            self.registry._peer(encounter.owner_lease)
            if team.lease.token in encounter.members:raise TeamRejected('当前连接已预约共享谢晋')
            member=Member(self,encounter,team)
            encounter.members[team.lease.token]=member
            return member

    def publish_leizang(self,team,r):
        with self.registry.lock:
            peer=self.registry._peer(team.lease,owner=True)
            room=self.registry.rooms.get(peer.team_id)
            if room is None or room.team_type!=2 or room.leader!=team.actor or len(room.members)<2:return
            previous=self.encounters.get(room.team_id)
            if previous is not None and not previous.closed:
                raise TeamRejected('当前团队已有其他共享话本场次')
            ctx=r.context;mid,template,_,_=LEIZANG[ctx['plane_id']]
            encounter=Encounter(room.team_id,ctx['id'],team.lease,map_id=mid,
                plane_id=ctx['plane_id'],boss_id=3,template_id=template,created=ctx['created'])
            member=Member(self,encounter,team)
            encounter.members[team.lease.token]=member
            self.encounters[room.team_id]=encounter
            member.committed();member.loaded(r);r.shared_npc=member

    def admit_leizang(self,team,plane):
        with self.registry.lock:
            room=self.registry._room(team.lease)
            if room.team_type!=2:raise TeamRejected('浪客营共享准入需要原团队')
            encounter=self.encounters.get(room.team_id)
            if(encounter is None or encounter.closed or encounter.plane_id!=plane
                or encounter.owner_lease.actor!=room.leader
                or encounter.owner_lease not in room.members):
                raise TeamRejected('请等待团长完成本图阿筑或雷藏的原场次发布')
            owner=encounter.members[encounter.owner_lease.token]
            final=encounter.leizang_final
            if (final is not None and final.generation==encounter.generation
                    and final.final.deadline is not None and self.registry.clock()>=final.final.deadline):
                raise TeamRejected('共享枭者狂本轮已截止，请等待原场次重置')
            peer=self.registry._peer(encounter.owner_lease)
            if(not owner.ready or not peer.ready or peer.scene!=owner.scene
                or(peer.member['map_id'],peer.member.get('instance',0))!=(encounter.map_id,encounter.instance)
                or encounter.npc is None or encounter.npc['hp'][0]<=0):
                raise TeamRejected('团长浪客营场次已经失效')
            prior=encounter.members.get(team.lease.token)
            if prior is not None and not prior.closed:raise TeamRejected('当前连接已预约共享首领')
            _,_,maximum,career_maximum=LEIZANG[plane]
            members=[m for m in encounter.members.values()if not m.closed and m.lease in room.members]
            if len(members)>=maximum:raise TeamRejected('本图实际入场人数已满')
            own=self.registry._peer(team.lease,owner=True)
            careers=[self.registry._peer(m.lease).member['career']for m in members]
            if careers.count(own.member['career'])>=career_maximum:
                raise TeamRejected('本图同门派实际入场人数已满')
            member=Member(self,encounter,team);encounter.members[team.lease.token]=member
            return member


class Member:
    def __init__(self,manager,encounter,team):
        self.manager=manager;self.encounter=encounter;self.team=team;self.lease=team.lease
        self.runtime=None;self.admitted=False;self.ready=False;self.scene=None
        self.bamen_delivered={};self.bamen_view=None
        self.closed=False;self.return_pending=False;self.snapshot=None
        self.outbox=deque();self.delivered=0;self.combat=None;self.incoming=None;self.revive_pending=False

    @property
    def instance(self):return self.encounter.instance
    @property
    def is_owner(self):return self.lease is self.encounter.owner_lease
    @property
    def blocked(self):
        from native_leizang_shared import blocked as leizang_blocked
        from native_leizang_shared_final import blocked as final_blocked
        from native_leizang_stacks_shared import blocked as stack_blocked
        from native_shenwumen_bamen_party import failure_pending
        from native_miaotianwang_shared import blocked as miao_blocked
        from native_haochuzi_shared import blocked as food_blocked
        return(food_blocked(self)or miao_blocked(self)or failure_pending(self)or stack_blocked(self)or final_blocked(self)or leizang_blocked(self)or self.combat is not None and self.combat.blocked or self.incoming is not None and self.incoming.blocked)

    def _own(self,*,live=True):
        peer=self.manager.registry._peer(self.lease,owner=True)
        c=self.team.c
        if self.team.detached or c.team is not self.team or c.connection is not peer.connection:
            raise TeamRejected('共享谢晋成员连接已替换')
        if live:
            room=self.manager.registry.rooms.get(self.encounter.team_id)
            if(self.closed or self.encounter.closed or room is None or self.lease not in room.members
                or self.encounter.owner_lease not in room.members
                or (self.encounter.plane_id in LEIZANG or self.encounter.bamen is not None or self.encounter.miaotianwang is not None)and room.leader!=self.encounter.owner_lease.actor):
                raise TeamRejected('共享谢晋成员已退出')
            self.manager.registry._peer(self.encounter.owner_lease)
        return peer

    def committed(self):
        c=self.team.c;ctx=c.instances.context
        encounter=self.encounter
        if not ctx or(ctx['id'],ctx['map_id'],ctx['plane_id'])!=(self.instance,encounter.map_id,encounter.plane_id):
            raise ValueError('共享谢晋预约没有对应本人入本Store')
        with self.manager.registry.lock:
            if encounter.plane_id in LEIZANG or encounter.bamen is not None or encounter.miaotianwang is not None:
                self._own(live=False)
                self._retire_unavailable_leizang()
                if self.closed:
                    self.admitted=True;c.shared_npc=self;self.return_pending=True
                    return
            self._own();self.admitted=True;c.shared_npc=self

    def _retire_unavailable_leizang(self):
        # 调用方持Registry锁；Store已入场的本人仍须绑定退场租约。
        if (self.encounter.plane_id not in LEIZANG and self.encounter.bamen is None and self.encounter.miaotianwang is None)or self.closed:return
        registry=self.manager.registry;encounter=self.encounter
        room=registry.rooms.get(encounter.team_id)
        owner=registry.peers.get(encounter.owner_lease.token)
        if(encounter.closed or room is None or encounter.owner_lease not in room.members
            or room.leader!=encounter.owner_lease.actor or owner is None
            or owner.lease is not encounter.owner_lease or owner.connection.fileno()<0):
            self._retire('owner_unavailable',all_members=True)
        elif self.lease not in room.members:self._retire('left_team')

    def abort(self):
        with self.manager.registry.lock:
            self.encounter.members.pop(self.lease.token,None);self.closed=True
            if self.is_owner:self._retire('entry_failed')

    def loaded(self,runtime):
        ctx=runtime.context;encounter=self.encounter
        if(runtime.c is not self.team.c or session(runtime.c)is not self or not self.admitted
            or not ctx or(ctx['id'],ctx['map_id'],ctx['plane_id'],ctx['phase'])!=(self.instance,encounter.map_id,encounter.plane_id,'active')):
            raise ValueError('共享谢晋需要本人实际加载完成')
        with self.manager.registry.lock:
            self._retire_unavailable_leizang()
            if (encounter.plane_id in LEIZANG or encounter.bamen is not None or encounter.miaotianwang is not None)and self.closed:return
            self._own();self.runtime=runtime;self.scene=runtime.scene;self.ready=True;self.delivered=0
            from native_azhu_team_history import record as record_team_history
            record_team_history(self.manager.registry,self.encounter.team_id)
            self.outbox.clear();self.bamen_delivered.clear();self.bamen_view=None
            if self.encounter.npc is not None:self._queue_snapshot()
        self.publish()

    def publish(self):
        with self.manager.registry.lock:
            self._retire_unavailable_leizang()
            if self.closed or not self.ready:return
            room=self.manager.registry.rooms.get(self.encounter.team_id)
            if(self.encounter.closed or room is None or self.encounter.owner_lease not in room.members
                or (self.encounter.plane_id in LEIZANG or self.encounter.bamen is not None or self.encounter.miaotianwang is not None)and room.leader!=self.encounter.owner_lease.actor):
                self._retire('owner_left_team',all_members=True);return
            if self.lease not in room.members:self._retire('left_team');return
        r=self.runtime;ctx=r.context
        if not ctx or ctx['id']!=self.instance or r.scene!=self.scene or not r.active():
            self.close('scene_changed');return
        sample=r._sample()
        now=self.manager.registry.clock();entry=r.c.active[0].entry_skills
        attackable_until=0
        if entry is not None and entry.profile.get('_description_semantics_enabled')is True and entry.profile['id']==10:
            from native_conglong_targetability import until as conglong_wuchen_until
            scope=(r.mall.actor,r.context['map_id'],r.c.npcs.scene,self.instance)
            attackable_until=conglong_wuchen_until(entry.profile,entry.fresh_state(scope),scope)
        value=None if sample is None else dict(actor=self.lease.actor,position=tuple(sample[0]),wire=tuple(sample[1]),
            hp=tuple(r.store.state.powers[0]),scene=self.scene,entry=id(entry),
            untargetable_to_others_until=attackable_until,at=now)
        if value is not None:
            from native_leizang_shared import paralyzed as leizang_paralyzed
            value['leizang_paralyzed']=leizang_paralyzed(r)
            from native_miaotianwang_shared import local_view
            value['miaotianwang']=local_view(r)
            value['haochuzi']=copy.deepcopy(r.context.get('haochuzi'))
            if self.encounter.plane_id in LEIZANG and not self.encounter.azhu_admission:
                from native_leizang_seals_shared import selection_view
                value['leizang_seal_form']=selection_view(r)
                from native_leizang_stacks_shared import selection_view as stack_selection_view
                value['leizang_stack_form']=stack_selection_view(r)
            from native_wudu_soul_shared import source_view
            value['wudu_souls']=source_view(r,entry,now)
            from native_tangmen_bind_shared import source_view as tangmen_bind_source_view
            value['tangmen_binds']=tangmen_bind_source_view(r,entry,now)
        with self.manager.registry.lock:
            self._retire_unavailable_leizang()
            if (self.encounter.plane_id in LEIZANG or self.encounter.bamen is not None or self.encounter.miaotianwang is not None)and self.closed:return
            self._own();self.snapshot=value
            from native_azhu_party_history import record_member
            record_member(self)

    def _queue(self,packets,*,spawn=False):
        if len(self.outbox)+len(packets)>MAX_OUTBOX:raise TeamRejected('共享谢晋出站队列已满')
        generation=self.encounter.generation
        frames=tuple(Frame(p,self,generation,spawn=spawn and i==len(packets)-1)for i,p in enumerate(packets))
        self.outbox.extend(frames)
        return frames

    def _queue_snapshot(self):
        if self.encounter.bamen is not None:return self.encounter.bamen.queue_snapshot(self)
        return self._queue_boss_snapshot()

    def _queue_boss_snapshot(self):
        from npc_protocol import NpcSpawn,build_npc_spawn
        from native_dungeon_packets import build_unit_powers
        from native_dungeon_units import position
        b=self.encounter.npc;row=b['row'];attrs=row['original_definition']['attributes'];_,p=position(b,self.runtime.clock())
        npc=NpcSpawn(b['actor'],row['template_id'],*p[:3],layer=p[3],name=row['name'],level=row['level'],
            instance_id=self.encounter.boss_id,hp=tuple(b['hp']),camp=int(attrs.get('dwGang',9)),nature=int(attrs.get('dwAttitude',3)))
        return self._queue((build_npc_spawn(npc),build_unit_powers(b['actor'],hp=b['hp'],dingli=b['dingli'])),spawn=True)

    def broadcast(self,packets):
        if self.encounter.miaotianwang is not None:self.encounter.miaotianwang.synchronize()
        if self.encounter.bamen is not None:return self.encounter.bamen.broadcast(self,packets)
        if not self.is_owner:raise ValueError('队员不能发布共享NPC状态')
        r=self.runtime;b=r.boss
        if b is None:return packets
        if(b['row']['boss_id'],b['row']['template_id'])!=(self.encounter.boss_id,self.encounter.template_id):
            raise ValueError('共享NPC与原场次首领身份不符')
        view=copy.deepcopy(b)
        def shared(packet):
            if type(packet)is Frame:return False
            mid=int.from_bytes(packet[4:8],'big')
            if mid==0x58d:return int.from_bytes(packet[58:66],'big')==b['actor']
            if mid in(0x597,0xda3,0x161,0x162,0x168,7,0xb):return int.from_bytes(packet[12:20],'big')==b['actor']
            if mid==0x533:return int.from_bytes(packet[16:24],'big')==b['actor']
            if mid==0x15f:return int.from_bytes(packet[16:24],'big')==b['actor']
            return False
        raw=tuple(packet for packet in packets if shared(packet))
        with self.manager.registry.lock:
            self._own()
            new=self.encounter.npc_identity!=id(b)
            if new:
                self.encounter.generation+=1;self.encounter.npc_identity=id(b)
                self.encounter.threat.clear();self.encounter.threat_receipts.clear();self.encounter.selected=None
                for member in self.encounter.members.values():member.delivered=0
            self.encounter.npc=view
            owner_frames=()
            for member in self.encounter.members.values():
                if member.closed or not member.ready:continue
                if new:
                    leaves=tuple(p for p in raw if int.from_bytes(p[4:8],'big')==0x597)
                    frames=member._queue(leaves)+member._queue_snapshot()
                    extras=tuple(p for p in raw if int.from_bytes(p[4:8],'big')not in(0x58d,0xda3,0x597))
                    frames+=member._queue(extras)
                else:frames=member._queue(raw)
                if member is self:owner_frames=frames
        # Shared originals are replaced by the actual owned frames, not sent twice.
        return [*(p for p in packets if not shared(p)),*owner_frames]

    def poll(self):
        from native_shenwumen_bamen_party import poll_failure, finish_owner as finish_bamen_owner
        from native_azhu_shared_admission import finish_owner
        finish_owner(self)
        finish_bamen_owner(self)
        if self.admitted and not self.closed:
            ctx=self.team.c.instances.context
            if not ctx or ctx['id']!=self.instance:self.close('entry_or_scene_retired')
        if not self.closed:
            from native_azhu_party_receiver import loaded as load_azhu_receiver
            load_azhu_receiver(self)
            self.publish()
        if (not self.closed and self.encounter.azhu_admission
                and not self.is_owner and self.blocked):
            # 等待唯一目标结算时仍由本人发布已提交阵法及真实位置。
            self.team.refresh_effects()
        with self.manager.registry.lock:
            self._own(live=False)
            room=self.manager.registry.rooms.get(self.encounter.team_id)
            if not self.closed and(room is None or self.encounter.owner_lease not in room.members):
                self._retire('owner_left_team',all_members=True)
            elif not self.closed and self.lease not in room.members:self._retire('left_team')
            packets=[]
        if self.encounter.miaotianwang is not None:
            packets.extend(self.encounter.miaotianwang.poll(self))
            if self.encounter.miaotianwang.active_rescue is not None:
                return self._poll_packets(packets)
        from native_haochuzi_shared import current as shared_food
        food=shared_food(self.runtime)
        if food is not None:
            packets.extend(food.poll(self))
            if food.active_request is not None:return self._poll_packets(packets)
        packets.extend(poll_failure(self))
        if not self.closed and self.encounter.bamen is not None and self.encounter.bamen.reservation is not None:
            return self._poll_packets(packets)
        if self.encounter.plane_id in LEIZANG and not self.encounter.azhu_admission and not self.closed:
            from native_leizang_shared_final import poll as poll_final,blocked as final_blocked
            packets.extend(poll_final(self))
            if final_blocked(self) and self.encounter.leizang_final.reservation is not None:
                return self._poll_packets(packets)
            from native_leizang_shared import poll as poll_leizang
            packets.extend(poll_leizang(self))
            from native_leizang_seals_shared import poll as poll_seals
            packets.extend(poll_seals(self))
            from native_leizang_stacks_shared import poll as poll_stacks
            packets.extend(poll_stacks(self))
        if self.encounter.azhu_admission and self.is_owner and self.combat is None:
            from native_longshou_party_combat import bind
            bind(self)
        if self.encounter.azhu_admission:
            if self.incoming is not None and not self.closed:
                from native_azhu_shared_incoming import poll
                packets.extend(poll(self))
        elif self.incoming is not None or self.combat is not None:
            from native_longshou_party_incoming import poll as poll_incoming
            packets.extend(poll_incoming(self))
        if self.combat is not None:
            from native_azhu_party_service import poll_member
            packets.extend(poll_member(self))
        packets.extend(poll_failure(self))
        if self.encounter.plane_id in LEIZANG and not self.encounter.azhu_admission and not self.closed:
            packets.extend(poll_final(self))
            if final_blocked(self):return self._poll_packets(packets)
        if self.revive_pending and not self.blocked:
            packets.extend(self.runtime._retry(preserve_encounter=True));self.revive_pending=False
        if self.return_pending:
            if self.blocked:return self._poll_packets(packets)
            c=self.team.c
            if c.travel and c.travel.mall.store.state.travel.get('pending')is not None:return self._poll_packets(packets)
            if c.instances and c.instances.context and c.instances.context['id']==self.instance:
                packets.extend(c.instances._leave(('shared-xiejin-return:'+str(self.instance)).encode()))
            self.return_pending=False
        return self._poll_packets(packets)

    def _poll_packets(self,packets):
        with self.manager.registry.lock:
            return [*self.outbox,*(p for p in packets if type(p)is not Frame)]

    def send(self,connection,packet):
        registry=self.manager.registry
        with registry.lock:
            peer=self._own(live=False)
            if connection is not peer.connection:raise TeamRejected('共享NPC只能发送本人socket')
            if packet.member is not self:raise ValueError('共享NPC帧所属成员不符')
            self._retire_unavailable_leizang()
            if not self.outbox or self.outbox[0]is not packet:
                if any(p is packet for p in self.outbox):raise ValueError('共享NPC帧必须按顺序发送')
                return
        from native_local_server import wire
        connection.sendall(wire(packet))
        with registry.lock:
            if self.outbox and self.outbox[0]is packet:self.outbox.popleft()
            if self.encounter.bamen is not None and packet.generation==self.encounter.generation and 'bamen_view'in packet.__dict__:
                self.bamen_view=copy.deepcopy(packet.bamen_view)
            if packet.spawn and not self.closed and not self.encounter.closed and packet.generation==self.encounter.generation:
                if self.encounter.bamen is not None:
                    self.encounter.bamen.delivered(self,packet)
                else:
                    self.delivered=packet.generation
                    self.runtime.document_control.actor=self.encounter.npc['actor']

    def target(self,registry,actor):
        if self.encounter.bamen is not None:return self.encounter.bamen.target(self,registry,actor)
        from native_dungeon_units import position
        with self.manager.registry.lock:
            self._own();b=self.encounter.npc
            if(not self.ready or self.delivered!=self.encounter.generation or b is None
                or b['actor']!=actor or b['hp'][0]<=0):raise ValueError('共享NPC尚未实际交付或已经失效')
            before=copy.deepcopy(b)
            physical,wire=position(before,self.runtime.clock())
            return SharedNpcTarget(_SEAL,self,registry,actor,self.encounter.generation,before,physical,wire)

    def choose(self,*,poses=None,at=None):
        from native_dungeon_units import position
        with self.manager.registry.lock:
            self._own();now=self.manager.registry.clock();candidates={}
            if at is None:at=now
            room=self.manager.registry.rooms[self.encounter.team_id]
            for member in self.encounter.members.values():
                v=member.snapshot
                peer=self.manager.registry.peers.get(member.lease.token)
                if(member.lease not in room.members or member.closed or not member.ready or not v
                    or peer is None or peer.lease is not member.lease or peer.connection.fileno()<0
                    or v['hp'][0]<=0 or not 0<=now-v['at']<=FRESH_SECONDS):continue
                if at<v['untargetable_to_others_until']:continue
                if poses is not None:
                    pose=poses.get(member.lease.token)
                    if pose is None:continue
                    v=dict(v,position=pose[0],wire=pose[1])
                if self.encounter.npc is not None and(member.delivered!=self.encounter.generation
                    or v['position'][3]!=self.encounter.npc['physical'][3]):continue
                if self.encounter.npc is not None:
                    npc=self.encounter.npc;attrs=npc['row']['original_definition']['attributes']
                    if math.dist(v['position'][:3],npc.get('leash_center',npc['spawn_physical'])[:3])>max(3000,int(attrs.get('nChaseRange',8000))):continue
                candidates[member]=v
            if not candidates:return None
            boss=self.encounter.npc
            runtime=self.runtime
            if boss is None and runtime.index<len(runtime.rows):
                point=runtime.rows[runtime.index]['position']
                spawn_xy=(point['x'],point['y'])
                member=min(candidates,key=lambda peer:(
                    math.dist(candidates[peer]['position'][:2],spawn_xy),peer.lease.actor))
            else:
                selected=self.encounter.selected
                physical=position(boss,at)[0] if boss is not None else None
                def order(member):
                    score=self.encounter.threat.get(member.lease.token,0)
                    distance=0 if physical is None else math.dist(candidates[member]['position'][:3],physical[:3])
                    return(-score,0 if member.lease.token==selected and score else 1,distance if not score else 0,member.lease.actor)
                member=min(candidates,key=order)
            self.encounter.selected=member.lease.token
            return copy.deepcopy(candidates[member])

    def reset_if_inactive(self):
        if not self.is_owner:raise ValueError('只有唯一NPC owner可以重置谢晋')
        now=self.manager.registry.clock()
        with self.manager.registry.lock:
            self._own()
            if self.encounter.inactive_at is None:self.encounter.inactive_at=now
            due=now-self.encounter.inactive_at>=5
        if not due:return []
        r=self.runtime;b=r.boss
        if b is None or b['hp'][0]<=0:return []
        from npc_protocol import build_npc_leave
        packets=[build_npc_leave(b['actor']),*r._spawn(r.rows[self.encounter.boss_id-1],
            dict(wire_z=b['spawn_wire'][2],physical_z=b['spawn_physical'][2]),reset_health=True)]
        r._cancel_walk_query()
        with self.manager.registry.lock:
            self.encounter.inactive_at=None
            for member in self.encounter.members.values():
                if not member.closed and member.ready and member.snapshot and member.snapshot['hp'][0]<=0:
                    member.revive_pending=True
        return packets

    def _retire(self,reason,*,all_members=False):
        from npc_protocol import build_npc_leave
        members=tuple(self.encounter.members.values())if self.is_owner or all_members else(self,)
        if self.is_owner or all_members:self.encounter.closed=True
        if self.encounter.miaotianwang is not None:
            self.encounter.miaotianwang.retire(None if self.is_owner or all_members else self,reason)
        if self.encounter.bamen is not None and self.encounter.bamen.haochuzi is not None:
            self.encounter.bamen.haochuzi.retire(None if self.is_owner or all_members else self,reason)
        if self.encounter.leizang is not None:
            self.encounter.leizang.retire(reason,None if self.is_owner or all_members else self)
        for member in members:
            if member.closed:continue
            if member.incoming is not None:
                from native_longshou_party_incoming import close as close_incoming
                close_incoming(member,reason)
            if member.combat is not None:member.combat.close(reason)
            member.closed=True;member.ready=False;member.delivered=0;member.snapshot=None
            from native_azhu_party_history import record_member
            record_member(member)
            member.outbox.clear();member.return_pending=member.admitted
            if self.encounter.bamen is not None:
                member._queue(tuple(build_npc_leave(actor)for actor in self.encounter.bamen.nodes))
                member.bamen_delivered.clear()
            elif self.encounter.npc is not None:member._queue((build_npc_leave(self.encounter.npc['actor']),))
        if self.encounter.closed and self.encounter.azhu_party is not None:
            self.encounter.azhu_party.retire()
        from native_azhu_team_history import record as record_team_history
        record_team_history(self.manager.registry,self.encounter.team_id)
        self.team.emit('shared_xiejin_retired',instance=self.instance,actor=self.lease.actor,reason=reason,owner=self.is_owner)

    def close(self,reason='exit'):
        with self.manager.registry.lock:
            if self.closed:return
            self._retire(reason)


def validate_target(target):
    if type(target)is not SharedNpcTarget or target.seal is not _SEAL:raise ValueError('共享NPC来源凭据缺失')
    current=target.member.target(target.registry,target.actor)
    if current.generation!=target.generation or current.before!=target.before:raise ValueError('共享NPC代次或状态已经变化')
    return True
