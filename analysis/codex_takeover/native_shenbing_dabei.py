"""天地交征：原等级/冷却/Buff及当前描述的地形落点、阵法和回复。

阵法半径使用当前技能原选择范围300厘米；本地按每秒结算，不追补离线时间。
"""
from dataclasses import dataclass,replace
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import copy,json,math,time
from native_shenbing_ground import GroundCast
from native_buff_protocol import build_buff_add,build_buff_remove
from native_dungeon_packets import build_unit_powers
from native_system_chat import build_system_chat
from skill_protocol import build_cast_visual_probe,decode_cast_request
from native_skill_target_point import decode as decode_point
from skill_movement_protocol import MovePoint,with_move_path
from cooldown_protocol import CooldownRow,build_cooldown_instance
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from skill_support import build_cast_failure

CORE=Path(__file__).resolve().parent
GROUP=122501917
SHENJIAN_SKILLS={
    17:20267001,18:20267011,19:20267021,
    20:20267101,21:20267111,22:20267121,23:20267131,
    24:20267201,25:20267221,26:20267231,27:20267241,
    28:20267301,29:20267331,30:20267341,31:20267351,
    32:20267401,
}
CAST_IDS=frozenset((GROUP,*range(122501924,122501933),*SHENJIAN_SKILLS.values()))
SKILL_SOURCE='static/shenbing/ecf7116d434d4b1eb65593a35afe7236_dabei_resources.json'
BUFF_SOURCE='static/shenbing/ecf7116d434d4b1eb65593a35afe7236_dabei_named_buffs.json'
POLICY='LOCAL current-description Dabeifu array;original rank/cooldown/Buff;ground-validated native path'


@lru_cache(maxsize=1)
def material():
    skills=json.loads((CORE/SKILL_SOURCE).read_bytes());buffs=json.loads((CORE/BUFF_SOURCE).read_bytes())
    rows={r['id']:r for r in skills['active']['definitions']['rows']}
    definitions={r['id']:r for r in buffs['advanced']['definitions']['rows']}
    if not skills['active']['definitions']['capture_complete']or not buffs['advanced']['definitions']['capture_complete']:
        raise ValueError('大悲赋原始资源采集不完整')
    for level in range(8,17):
        row=rows[122501916+level]
        if(row['group_at8']!=GROUP or row['byte_at28']!=level or row['behaviorID']!=2500505
            or row['cdLength']!=300000 or row['costMP']!=0 or row['selection']['range']!=300):
            raise ValueError('大悲赋原始技能身份或等级参数变化')
    return dict(rows=rows,buffs=definitions)


def buff_definition(buff):
    if buff in(1299100,1299101,1299102,1299103,1299104,1299105):
        return copy.deepcopy(material()['buffs'][buff])
    if buff in(20267103,20267203,20267303,20267403):
        base=copy.deepcopy(material()['buffs'][1299102]);base['id']=buff;return base
    if buff in(20267104,20267204,20267304,20267404):
        base=copy.deepcopy(material()['buffs'][1299105]);base['id']=buff;return base
    return None


@dataclass(frozen=True)
class Rank:
    root:int
    level:int
    reach:int
    duration:int
    buff:int
    eye:int
    defense:float
    attack:int
    healing:float
    cooldown:int=300000
    radius:int=300
    shayi:int=0
    mp:int=0
    cc_break:bool=False


def rank(level):
    if level<8 or level>32:return None
    if level<=16:
        row=material()['rows'][122501916+level]
        chapter=2 if level<12 else 3 if level<16 else 4
        return Rank(row['id'],level,row['selection']['distanceMax'],(20,25,30)[chapter-2],
                    (1299103,1299104,1299105)[chapter-2],(1299100,1299101,1299102)[chapter-2],
                    (.1,.2,.3)[chapter-2],(0,800,1200)[chapter-2],.03 if chapter==4 else 0.)
    root=SHENJIAN_SKILLS[level]
    if level<20:
        return Rank(root,level,3000,30,1299105,1299102,.3,1200,.03)
    if level<24:
        return Rank(root,level,4000,36,20267104,20267103,.3,1600,.03,shayi=8)
    if level<28:
        return Rank(root,level,4000,40,20267204,20267203,.3,2000,.03,shayi=8,mp=5)
    if level<32:
        return Rank(root,level,4000,45,20267304,20267303,.3,2500,.03,shayi=8,mp=5,cc_break=True)
    return Rank(root,level,4000,50,20267404,20267403,.3,3000,.03,shayi=8,mp=5,cc_break=True)


class DabeifuCast(GroundCast):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.field=None;self.applied=None;self.last_tick=None;self.received=[]

    def _owned_rank(self):
        level=self.c.active[2].store.state.shenbing['rows'].get(14,{}).get('level',0)
        plan=rank(level)if 8<=level<=32 else None
        return plan if plan and plan.root in self.c.profile.get('_shenbing_skills',())else None

    def _rank(self):
        plan=self._owned_rank()
        if plan is None:raise ValueError('天地交征需先解锁大悲赋第二章（8级）')
        state=self.c.active[2].store.state
        if state.powers[0][0]<=0:raise ValueError('角色已重伤')
        if state.travel.get('pending')is not None:raise ValueError('正在切换地图')
        return plan

    def _reject(self,spell,flow,reason):
        self.emit('dabei_rejected',spell=spell,flow=flow,reason=str(reason))
        return [build_cast_failure(spell,flow),build_system_chat('【天地交征】'+str(reason),server_time=int(time.time()))]

    def _check_point(self,scope,plan,point):
        sample=self._sample(scope)
        if not sample or point['terrain_layer']!=sample['position'][3]:raise ValueError('无法确认当前地面位置')
        if math.hypot(point['x']-sample['physical_position'][0],point['y']-sample['physical_position'][1])>plan.reach:
            raise ValueError('目标落点超出施放距离')
        entry=self.c.active[0].entry_skills
        blocked_buffs=(199001,)if plan.cc_break else(199001,20990)
        if entry and entry.state and entry.scope==scope and any(entry._buff(entry.state,scope[0],bid,self.clock())for bid in blocked_buffs):
            raise ValueError('当前状态禁止施放天地交征')
        return sample

    def handle(self,mid,packet):
        if mid!=0x172 or len(packet)<39:return None
        spell=int.from_bytes(packet[32:36],'big')
        if spell not in CAST_IDS:return None
        scope=self._scope()
        if scope is None or int.from_bytes(packet[16:24],'big')!=scope[0]:return []
        flow=int.from_bytes(packet[36:38],'big');key=(scope,flow)
        if key in self.seen or self.pending and self.pending['key']==key:return []
        try:
            request=decode_cast_request(packet);plan=self._rank()
            if spell not in(GROUP,plan.root):raise ValueError('天地交征等级已变化，请重新放置技能')
            if self.pending:raise ValueError('正在确认天地交征落点')
            if self.clock()<self.cooldowns.get(scope[0],0):raise ValueError('天地交征尚在冷却')
            point=decode_point(request);sample=self._check_point(scope,plan,point)
            ticket=self.terrain.request(scope[2],scope[0],scope[1],[dict(key='dabei',x=point['x'],y=point['y'],layer=point['terrain_layer'])],sample['position'][2])
            if ticket is None:raise ValueError('暂时无法读取技能落点')
        except ValueError as error:return self._reject(spell,flow,error)
        # TerrainBridge的原请求租期为8秒；ticket被撤销时也要释放本技能的等待。
        self.pending=dict(key=key,spell=spell,request=request,plan=plan,point=point,ticket=ticket,scope=scope,deadline=self.clock()+8)
        return []

    def effective_cooldown_ms(self,plan):
        try:
            ov=self.c.active[2].store.state.travel.get('skill_cd_overrides',{}).get('dabei')
        except Exception:
            ov=None
        if type(ov) is int and ov>=0:return ov*1000
        return plan.cooldown

    def cooldown_update(self,plan,remaining,total=None):
        tot=plan.cooldown if total is None else max(remaining,total if total>0 else plan.cooldown)
        return build_cooldown_instance([CooldownRow(1,sid,remaining,tot)for sid in(GROUP,plan.root)])

    def apply_cd_override(self,actor):
        plan=self._owned_rank()
        if not plan:return []
        cd_ms=self.effective_cooldown_ms(plan)
        if cd_ms<=0:
            self.cooldowns.pop(actor,None)
            return [self.cooldown_update(plan,0)]
        now=self.clock()
        rem_ms=math.ceil((self.cooldowns.get(actor,0)-now)*1000)
        if rem_ms>cd_ms:
            self.cooldowns[actor]=now+cd_ms/1000
            return [self.cooldown_update(plan,cd_ms,total=cd_ms)]
        if rem_ms>0:
            return [self.cooldown_update(plan,rem_ms,total=max(cd_ms,rem_ms))]
        return [self.cooldown_update(plan,0)]

    def _cast(self,job,ground,now):
        plan=job['plan'];scope=job['scope'];sample=self._check_point(scope,plan,job['point'])
        point=job['point'];destination=(point['x'],point['y'],ground['wire_z'],point['terrain_layer'])
        direction=job['request']['caster_direction'];flow=job['request']['request_flow']
        if not math.isfinite(direction):raise ValueError('施放方向无效')
        physical=(*destination[:2],ground['physical_z'],destination[3])
        if math.dist(sample['physical_position'],physical[:3])>plan.reach:raise ValueError('目标落点超出施放距离')
        ack=build_cast_visual_probe(job['spell'],scope[0],flow,routine=1,caster_direction=direction)
        visual=build_cast_visual_probe(plan.root,scope[0],flow,routine=0x101,caster_direction=direction)
        visual=with_move_path(visual,[MovePoint(*sample['position']),MovePoint(*destination)],direction)
        self.serial+=1
        eye=(2<<48)|int.from_bytes(sha256(f'dabei:{self.c.session_nonce}:{self.serial}'.encode()).digest()[:6],'big')
        spawn=build_npc_spawn(NpcSpawn(eye,20161040,*destination[:3],layer=destination[3],name='大悲赋',level=90,direction=direction))
        marker=build_buff_add(eye,plan.eye,scope[0],self.serial,plan.duration*1000)
        cd_ms=self.effective_cooldown_ms(plan)
        if cd_ms>0:self.cooldowns[scope[0]]=now+cd_ms/1000
        else:self.cooldowns.pop(scope[0],None)
        self.seen[job['key']]=True
        if len(self.seen)>256:self.seen.pop(next(iter(self.seen)))
        self.field=dict(scope=scope,plan=plan,position=physical,wire=destination,eye=eye,created=now,until=now+plan.duration,key=f'{scope[0]}:{self.serial}')
        self.field['origin']=(*sample['physical_position'],sample['position'][3])
        self.field['recipients']={}
        for peer in peers(self.c,scope):
            if _inside(peer['position'],self.field['origin'],plan.radius):
                self.field['recipients'][str(peer['scope'][0])]=dict(lease=peer['lease_token'],position=peer['position'])
        self.last_tick=now
        extra=[]
        if plan.cc_break:
            entry=self.c.active[0].entry_skills
            if entry and entry.state and entry.scope==scope:
                own=entry.state.get('buffs',{}).get(str(scope[0]),{})
                for bid_str in list(own):
                    brow=own[bid_str]
                    if bid_str=='20990' or 35 in brow.get('categories',()):
                        own.pop(bid_str,None)
                        if brow.get('native') and brow.get('serial') is not None:
                            extra.append(build_buff_remove(scope[0],int(bid_str),brow['serial']))
                status=entry.state.get('status')
                if isinstance(status,dict) and status.get('control_actor')==scope[0]:
                    status['control_until']=0
        self.emit('dabei_cast_committed',spell=job['spell'],root=plan.root,level=plan.level,target=list(destination),duration=plan.duration,radius=plan.radius)
        return [*extra,ack,visual,spawn,marker,self.cooldown_update(plan,cd_ms,total=cd_ms if cd_ms>0 else plan.cooldown)]

    def sources(self,scope,position,now):
        field=self.field
        sources=[]
        if(field is not None and field['scope']==scope and now<field['until']and self._owned_rank()==field['plan']
            and _inside(position,field['position'],field['plan'].radius)):sources.append(field)
        for peer in peers(self.c,scope):
            for source in peer['sources']:
                if(source['root']==GROUP and source['created']<=now<source['until']and _inside(position,source['position'],source['radius'])):
                    sources.append(dict(source,plan=rank(source['level']),scope=scope,source_actor=peer['scope'][0]))
        return tuple(sources)

    def poll(self):
        scope=self._scope();packets=[];field=self.field
        if field and(scope!=field['scope']or self.clock()>=field['until']or self._owned_rank()!=field['plan']or self.c.active[2].store.state.powers[0][0]<=0):
            if scope==field['scope']:packets.append(build_npc_leave(field['eye']))
            self.field=None
        if self.pending:
            job=self.pending
            if scope!=job['scope']:self.pending=None
            elif self.clock()>=job['deadline']:
                self.pending=None
                packets.extend(self._reject(job['spell'],job['request']['request_flow'],'确认技能落点超时，请重试'))
            else:
                answer=self.terrain.take(job['ticket'])
                if answer is not None:
                    self.pending=None
                    try:
                        if self._rank()!=job['plan']:raise ValueError('天地交征等级已变化')
                        ground=answer['points'][0]if answer.get('points')else{}
                        if not ground.get('ok'):raise ValueError('所选位置没有可用地面')
                        packets.extend(self._cast(job,ground,self.clock()))
                    except ValueError as error:packets.extend(self._reject(job['spell'],job['request']['request_flow'],error))
        sample=self._sample(scope)if scope else None
        position=(*sample['physical_position'],sample['position'][3])if sample else None
        if position:
            for peer in peers(self.c,scope):
                for source in peer['sources']:
                    if(source['root']!=GROUP or source['key']in self.received or not source['created']<=self.clock()<source['until']):continue
                    recipient=source['recipients'].get(str(scope[0]));team=self.c.team
                    if recipient is None or recipient['lease']!=team.lease.token:continue
                    self.received.append(source['key']);self.received=self.received[-256:]
                    if not _inside(position,recipient['position'],60):continue
                    plan=rank(source['level']);physical=source['position'];wire=(round(physical[0]),round(physical[1]),round(physical[2]/sample['z_factor']),physical[3])
                    from native_facing_fact import project as facing_fact
                    facing=facing_fact({'scope':scope},sample).get('original_native_facing_radians')
                    visual=build_cast_visual_probe(plan.root,scope[0],0,routine=0x101,caster_direction=facing)
                    path_direction=facing if facing is not None else math.atan2(physical[1]-position[1],physical[0]-position[0])
                    packets.append(with_move_path(visual,[MovePoint(*sample['position']),MovePoint(*wire)],path_direction))
                    self.emit('dabei_party_transfer',actor=scope[0],source=peer['scope'][0],key=source['key'],destination=list(wire))
        sources=self.sources(scope,position,self.clock())if position else()
        active=max(sources,key=lambda s:s['plan'].level)if sources else None
        if self.applied and(active is None or self.applied['key']!=active['key']):
            if scope==self.applied['scope']:packets.append(build_buff_remove(scope[0],self.applied['plan'].buff,self.applied['instance']))
            self.applied=None
        if active and self.applied is None:
            self.serial+=1;self.applied=dict(active,instance=self.serial)
            self.last_tick=self.clock()
            packets.append(build_buff_add(scope[0],active['plan'].buff,active.get('source_actor',scope[0]),self.serial,max(1,math.ceil((active['until']-self.clock())*1000))))
        if active and(active['plan'].healing or active['plan'].mp or active['plan'].shayi)and self.clock()>=(self.last_tick or 0)+1:
            store=self.c.active[2].store;powers=store.state.powers;changed_powers={}
            proposed=None
            hp_cur,hp_max=powers[0]
            if active['plan'].healing and hp_cur>0 and hp_cur<hp_max:
                from native_dungeon_healing import received
                amount=received(self.c.dungeon,math.floor(hp_max*active['plan'].healing))
                if amount:
                    proposed=copy.deepcopy(store.state)
                    proposed.powers[0]=(min(hp_max,hp_cur+amount),hp_max)
                    changed_powers[0]=proposed.powers[0]
            if active['plan'].mp and 1 in powers and hp_cur>0:
                mp_cur,mp_max=powers[1]
                if mp_cur<mp_max:
                    if proposed is None:proposed=copy.deepcopy(store.state)
                    proposed.powers[1]=(min(mp_max,mp_cur+active['plan'].mp),mp_max)
                    changed_powers[1]=proposed.powers[1]
            if active['plan'].shayi and 4 in powers and hp_cur>0:
                sy_cur,sy_max=powers[4]
                if sy_cur<sy_max:
                    if proposed is None:proposed=copy.deepcopy(store.state)
                    proposed.powers[4]=(min(sy_max,sy_cur+active['plan'].shayi),sy_max)
                    changed_powers[4]=proposed.powers[4]
            if proposed is not None and changed_powers:
                store._commit(proposed);self.c.active[2]._restore()
                packets.append(build_unit_powers(scope[0],powers=changed_powers))
                if 0 in changed_powers:
                    self.emit('dabei_heal_committed',actor=scope[0],before=hp_cur,after=changed_powers[0][0])
            self.last_tick=self.clock()
        return packets


def _inside(point,center,radius):
    return point[3]==center[3]and math.dist(point[:3],center[:3])<=radius


def peers(c,scope):
    from native_raid_team import RaidTeam
    team=c.team
    if type(team)is not RaidTeam or team.detached:return ()
    return tuple(p for p in team.registry.combat_peers(team.lease)
        if p['scope'][1]==scope[1]and p['scope'][3]==scope[3]and p['hp'][0]>0
        and 0<=team.registry.clock()-p['published_at']<=1)


def publish(c,e,snapshot):
    service=getattr(c,'shenbing_dabei',None)
    if service is None or service.field is None:return snapshot
    field=service.field;scope=tuple(snapshot['scope']);plan=field['plan']
    if(field['scope']!=scope or service.clock()>=field['until']or service._owned_rank()!=plan or snapshot['hp'][0]<=0):return snapshot
    out=copy.deepcopy(snapshot)
    out['sources'].append(dict(root=GROUP,key=field['key'],level=plan.level,position=field['position'],
        radius=plan.radius,created=field['created'],until=field['until'],recipients=copy.deepcopy(field['recipients'])))
    return out


def project(e,combatant,*,context=None):
    owner=getattr(e,'_career_cast_owner',None)or getattr(e,'_career_tick_owner',None)
    source=getattr(owner.c,'shenbing_dabei',None)if owner is not None else None
    if source is None or combatant.actor_id!=e.actor:return combatant
    scope=source._scope();fields=source.sources(scope,combatant.position,source.clock())
    if not fields:return combatant
    plan=max(fields,key=lambda s:s['plan'].level)['plan'];stats=combatant.stats
    return replace(combatant,stats=replace(stats,external_defense=stats.external_defense*(1+plan.defense),
        internal_defense=stats.internal_defense*(1+plan.defense),internal_attack=tuple(v+plan.attack for v in stats.internal_attack)))


def defense_disabled(c,position,*,actor=None):
    """只判敌方阵法对明确防御招式的禁用；不修改基础防御/格挡。

    默认是当前连接玩家；NPC调用方须传已验证敌方actor。玩家来源只读取
    当前注册表中的真实敌方连接快照，同队、自身、过期和跨实例均不适用。
    """
    service=getattr(c,'shenbing_dabei',None)
    if service is None:return False
    scope=service._scope()
    if scope is None:return False
    target=scope[0]if actor is None else actor
    if (target>>48)&15==2:
        return bool(service.sources(scope,position,service.clock()))
    if target!=scope[0]:return False
    from native_raid_team import RaidTeam
    team=c.team
    if type(team)is not RaidTeam or team.detached:return False
    registry=team.registry;now=service.clock()
    with registry.lock:
        own=registry._peer(team.lease,owner=True)
        for peer in registry.peers.values():
            if(peer is own or not peer.ready or peer.connection.fileno()<0 or peer.combat is None
                or own.team_id and peer.team_id==own.team_id):continue
            snapshot=peer.combat;ps=tuple(snapshot['scope'])
            if(ps!=(peer.lease.actor,peer.member['map_id'],peer.scene,peer.member.get('instance',0))
                or ps[1]!=scope[1]or ps[3]!=scope[3]or snapshot['hp'][0]<=0
                or not 0<=registry.clock()-snapshot['published_at']<=1):continue
            if any(s['root']==GROUP and s['created']<=now<s['until']and _inside(position,s['position'],s['radius'])for s in snapshot['sources']):return True
    return False


def blocks_buff(e,state,target,definition,source,now):
    """当前描述敌方阵法禁防；仅采用原BuffIn已明确列出的两个防御组。

    原BuffIn中的9980比较字段仍未恢复，不将其猜作剩余时长，也不由该
    条件推断友敌。敌我由真实同服连接和队伍确认；自身/同队阵法不禁防。
    """
    if target!=e.actor or definition.get('group')not in(161022,181072):return False
    owner=getattr(e,'_career_cast_owner',None)or getattr(e,'_career_tick_owner',None)
    if owner is None:return False
    service=getattr(owner.c,'shenbing_dabei',None)
    if service is None:return False
    scope=service._scope();sample=service._sample(scope)if scope else None
    return bool(sample and defense_disabled(owner.c,(*sample['physical_position'],sample['position'][3])))
