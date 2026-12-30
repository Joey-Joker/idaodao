"""移花已提交镜像的队友视图；各连接只发送自己的原socket。

LOCAL：同队、同地图/实例/层，50米可见，队友快照最多1秒。
本体身份始终携带源连接/场景/代次；此层只交付实体，不扣任一方HP。
"""
from dataclasses import dataclass,asdict
import copy,math
from native_career_image_owner import ImageOwner,NS,_hash
from native_career_target_registry import selected
from native_item_effects import build_power_sync
from native_raid_team import RaidTeam,TeamRejected

POLICY='LOCAL actual party mirror delivery;50m same map/instance/layer;peer fresh1s;receiver-owned sendall'
KEY='yihua_mirrors';ATTR='_career_image_team_delivery'


def publish(c,e,value):
    owner=getattr(c,'career_image_owner',None)
    if type(owner)is not ImageOwner or owner.e is not e or owner.owner.c is not c:return value
    if tuple(value['scope'])!=owner.scope:return value
    facts=owner.augment(dict(scope=owner.scope),purpose='jieyu').get('image')
    if not facts or facts['purpose']!='jieyu':return value
    row=(e.state or{})[NS]['entities']['jieyu'];target=selected(owner._live(),row['subject'])
    # 仅发布源方已经完成地形、Store、原发送和下一Tick确认的实体。
    item=dict(actor=row['actor'],source_actor=e.actor,source_scope=owner.scope,source_generation=id(e),
        subject=row['subject'],subject_generation=target.generation,subject_identity=id(target.node),
        parent_cast=row['parent_cast'],source_root=row['source_root'],transport_write=row['transport_write'],
        config=row['config'],index=row['index'],wire=tuple(row['wire']),
        physical=tuple(row['physical']),until=row['until'],hp=tuple(target.before['hp']),
        spawn=owner._packet(row,2),remove=owner._packet(row,0),policy=POLICY)
    # World的已验证整图安装会替换同代NPC字典；原镜像生命周期不因此变更。
    item['identity']=_hash({k:v for k,v in item.items()if k not in('hp','spawn','remove','subject_identity')})
    if target.registry.private:npc=owner.owner._npc(target.node)
    else:
        from world_mob_combat import _mob,_context
        npc=e.modify_combatant(_mob(target.node,_context(owner.owner.state),generation=target.generation,
                                   service_actor_ids=owner.owner.c.npcs.by_actor))
    item['combat']=dict(hp=(npc.hp,npc.max_hp),dingli=(npc.dingli,npc.max_dingli),level=npc.level,
        stats=asdict(npc.stats),position=tuple(npc.position),hp_floor=npc.hp_floor,
        broken_dingli_multiplier=npc.broken_dingli_multiplier)
    item['subject_facts']={k:copy.deepcopy(target.before[k])for k in(
        'original_definition','is_elite','is_boss','super_armor','superarmor','control_immune','super_armor_until',
        'owned_facing_verified','owned_facing_radians','owned_facing_origin')if k in target.before}
    if 'original_definition'not in item['subject_facts']and target.before.get('row',{}).get('original_definition'):
        item['subject_facts']['original_definition']=copy.deepcopy(target.before['row']['original_definition'])
    if item['subject_facts'].get('owned_facing_verified')is True:
        item['subject_facts']['owned_facing_origin']='LOCAL镜像沿真实本体已发布朝向；镜像自身原生朝向未现场观测；'+target.before['owned_facing_origin']
    item['combat_revision']=_hash((item['combat'],item['subject_facts']))
    value[KEY]=(item,)
    return value


def _binding(team):
    c=team.c
    if team.effects is None:return None
    if team.detached or c.team is not team or c.connection is None or c.role is None:return None
    if not c.scene_ready or not c.active:return None
    e=c.active[0].entry_skills
    if e is None or e.profile.get('_description_semantics_enabled')is not True:return None
    context=c.instances.context
    return (team.lease.token,id(c.connection),c.session_nonce,e.actor,id(e),
            c.travel.location['map_id'],c.npcs.scene,context['id']if context else 0)


@dataclass(frozen=True)
class Frame:
    owner:object
    key:tuple
    kind:str
    packet:bytes
    offer:dict


class Delivery:
    def __init__(self,team):
        self.team=team;self.binding=_binding(team)
        self.delivered={};self.pending={};self.history={}

    def wanted(self):
        team=self.team
        if _binding(team)!=self.binding:return {}
        team_id,_=team.own_membership()
        if not team_id:return {}
        with team.registry.lock:
            peer=team.registry._peer(team.lease,owner=True)
            own=copy.deepcopy(peer.combat)
        now=team.registry.clock()
        if not own or not 0<=now-own['published_at']<=1 or own['hp'][0]<=0:return {}
        expected=(self.binding[3],self.binding[5],self.binding[6],self.binding[7])
        if tuple(own['scope'])!=expected or own['generation']!=self.binding[4]:return {}
        result={}
        for peer in team.registry.combat_peers(team.lease):
            scope=tuple(peer['scope'])
            if(scope[1]!=expected[1]or scope[3]!=expected[3]or peer['hp'][0]<=0
                or not 0<=now-peer['published_at']<=1):continue
            for row in peer.get(KEY,()):
                if(tuple(row['source_scope'])!=scope or row['source_actor']!=scope[0]
                    or row['source_generation']!=peer['generation']or now>=row['until']
                    or row['physical'][3]!=own['position'][3]
                    or math.dist(row['physical'][:3],own['position'][:3])>5000):continue
                key=(peer['lease_token'],row['identity'])
                result[key]=dict(copy.deepcopy(row),source_lease=peer['lease_token'],team_id=team_id)
        return result

    def _frame(self,key,kind,offer):
        packet=build_power_sync(offer['actor'],{0:offer['hp']})if kind=='hp'else offer[kind]
        frame=self.pending.get(packet)
        if frame is None or(frame.key,frame.kind)!=(key,kind):
            frame=Frame(self,key,kind,packet,copy.deepcopy(offer));self.pending[packet]=frame
            self.history[packet]=frame
            while len(self.history)>512:self.history.pop(next(iter(self.history)))
        return packet

    def poll(self):
        wanted=self.wanted();packets=[]
        for packet,frame in list(self.pending.items()):
            if(frame.kind=='remove'and frame.key in wanted
                or frame.kind!='remove'and frame.key not in wanted
                or frame.kind=='hp'and frame.key in wanted and frame.offer['hp']!=wanted[frame.key]['hp']):self.pending.pop(packet)
        for key,row in self.delivered.items():
            if key not in wanted:packets.append(self._frame(key,'remove',row['offer']))
        for key,row in wanted.items():
            existing=self.delivered.get(key)
            if existing is None:packets.append(self._frame(key,'spawn',row))
            if existing is None or existing['hp']!=row['hp']:
                packets.append(self._frame(key,'hp',row))
        return packets

    def send(self,connection,frame):
        from native_local_server import wire
        if connection is not self.team.c.connection or _binding(self.team)!=self.binding:return
        if self.pending.get(frame.packet)is not frame:return
        wanted=self.wanted();current=wanted.get(frame.key);existing=self.delivered.get(frame.key)
        if frame.kind=='remove':
            if current is not None or existing is None:self.pending.pop(frame.packet);return
        elif current is None:self.pending.pop(frame.packet);return
        elif frame.kind=='spawn':
            if existing is not None:self.pending.pop(frame.packet);return
        elif existing is None or tuple(frame.offer['hp'])!=tuple(current['hp']):
            self.pending.pop(frame.packet);return
        connection.sendall(wire(frame.packet))
        if frame.kind=='spawn':self.delivered[frame.key]=dict(offer=copy.deepcopy(current),hp=None)
        elif frame.kind=='hp':existing.update(offer=copy.deepcopy(current),hp=tuple(current['hp']))
        else:self.delivered.pop(frame.key)
        self.pending.pop(frame.packet)


def poll(team):
    c=team.c;binding=_binding(team)
    if binding is None:return []
    owner=getattr(c,ATTR,None)
    if owner is None or owner.binding!=binding:
        if owner is not None:
            retired=getattr(c,ATTR+'_retired',[]);retired.append(owner)
            setattr(c,ATTR+'_retired',retired[-16:])
        owner=Delivery(team);setattr(c,ATTR,owner)
    return owner.poll()


def send_owned_response(c,connection,packet):
    current=getattr(c,ATTR,None)
    for owner in ([current]if current is not None else[])+list(getattr(c,ATTR+'_retired',())):
        frame=owner.history.get(packet)
        if frame is None:continue
        if owner is not current:return True
        try:owner.send(connection,frame)
        except TeamRejected:return True # 离队/注销后的已排队帧被消费，不落入普通发送。
        return True
    return False
