"""双阵眼与三系共用原F入口、导航指令和同一份读条结算。"""
import copy
import hashlib
import math

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from native_skill_cooldowns import build_skill_cooldown
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from skill_protocol import decode_cast_request, build_cast_visual_probe
from skill_support import build_cast_failure

RECEIVE=20259051
TRANSFER=20259050
DUANFENG=20259038
WALL=20259039
HEAL=20259041
ACTIONS={'yan_receive':(RECEIVE,-1,'吸功'),'yan_pass0':(TRANSFER,0,'传给甲'),
         'yan_pass1':(TRANSFER,1,'传给乙'),'yan_wall':(WALL,-1,'铁壁'),
         'yan_heal':(HEAL,-1,'愈脉'),'yan_duanfeng':(DUANFENG,-1,'断锋')}
KINDS={RECEIVE:'receive_power',TRANSFER:'transfer',WALL:'wall',HEAL:'heal',DUANFENG:'duanfeng'}
DURATION={RECEIVE:100,TRANSFER:10000,HEAL:1000}
READY={RECEIVE:'receive_at',TRANSFER:'transfer_at',WALL:'wall_at',HEAL:'heal_at'}
ANCHOR_BUFFS=(310051,1016,56037,56004)


def initial_state():
    return dict(phase='waiting',anchors={},ready_ms=0,commands=[])


def validate_power(s,context):
    if (type(s) is not dict or set(s)!={'phase','anchors','ready_ms','commands'}
            or s['phase'] not in ('waiting','open','learned')
            or type(s['ready_ms']) is not int or s['ready_ms']<0
            or type(s['commands']) is not list or len(s['commands'])>256
            or any(type(c) is not str or len(c)!=32 for c in s['commands'])
            or len(set(s['commands']))!=len(s['commands']) or type(s['anchors']) is not dict):
        raise ValueError('燕南天吸功字段不符')
    if len(s['anchors']) not in (0,2):raise ValueError('燕南天吸功阵眼必须成对')
    actors=set()
    for key,node in s['anchors'].items():
        if (set(node)!={'key','actor','template','position','wire'} or node['key']!=key
                or key not in ('power:0','power:1') or node['template']!=20258301+int(key[-1])
                or type(node['actor']) is not int or node['actor']<=0 or node['actor'] in actors
                or str(node['actor']) not in context['hp']):
            raise ValueError('燕南天吸功阵眼来源不符')
        actors.add(node['actor'])
        for field in ('position','wire'):
            p=node[field]
            if (type(p) is not list or len(p)!=4 or type(p[3]) is not int
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in p)):
                raise ValueError('燕南天吸功阵眼坐标不符')


def handle_request(coordinator,mid,inner):
    if mid!=0x172 or len(inner)<39 or int.from_bytes(inner[32:36],'big') not in KINDS:
        return None
    from native_dungeon_yannantian import current
    m=current(coordinator.dungeon) if coordinator.dungeon is not None else None
    if m is None:
        return [build_cast_failure(int.from_bytes(inner[32:36],'big'),int.from_bytes(inner[36:38],'big'))]
    return m.native_power.request(inner)


class NativePower:
    def __init__(self,mechanic):
        self.m,self.r=mechanic,mechanic.r
        self.units={}
        self.granted=set()
        self.buffs=set()
        self.query=self.deadline=None
        self.points=[]
        self.seen=[]

    @property
    def saved(self):return self.m.saved['power'] if 'power' in self.m.saved else initial_state()

    def point(self):
        sample=self.r.entry_sample(self.r.scene,self.r.mall.actor,self.r.context['map_id'])
        return None if sample is None else (*sample['physical_position'],sample['position'][3])

    @staticmethod
    def near(point,origin,radius,height):
        return (point[3]==origin[3] and abs(point[2]-origin[2])<=height
            and math.dist(point[:2],origin[:2])<=radius)

    def eligible(self):
        return (self.m.active() and self.m.saved['phase'] in ('fight','swords')
            and not (self.r.intros and self.r.intros.blocked(3)))

    def anchor(self,point):
        t=self.m.trial.saved
        return next((int(k[-1]) for k,n in self.saved['anchors'].items()
            if not t['passed']&(1<<int(k[-1])) and self.near(point,n['position'],500,2000)),-1)

    def allowed(self,point):
        t=self.m.trial.saved
        if not self.eligible() or point is None or t is None or t['link']:return set()
        if self.saved['phase']=='learned':
            return {DUANFENG,WALL,HEAL} if t['injury'] else {DUANFENG}
        if self.saved['phase']=='open' and not t['yellow_end']:
            if t['charged']>=0:return {TRANSFER}
            if self.anchor(point)>=0:return {RECEIVE}
        return set()

    def remaining(self,skill):
        ready=self.saved['ready_ms'] if skill==DUANFENG else self.m.trial.saved[READY[skill]]
        return max(0,ready-self.m.at_ms())

    def valid(self,skill,target,point):
        if skill not in self.allowed(point) or self.remaining(skill) or self.m.trial.active('stun'):return False
        if skill==TRANSFER:
            return (target in (0,1) and not self.m.trial.saved['passed']&(1<<target)
                    and self.near(point,self.m.trial.point(target),5000,2000))
        return skill!=RECEIVE or target==self.anchor(point)

    def operations(self):
        if self.m.closed or not self.m.trial.saved:return []
        point=self.point()
        skills=self.allowed(point)
        idle=not self.busy()
        ops=[]
        for op,(skill,target,label) in ACTIONS.items():
            if skill not in skills:continue
            if skill==RECEIVE:target=self.anchor(point)
            left=self.remaining(skill)
            if left:label+=f'（{math.ceil(left/1000)}秒）'
            ops.append(dict(id=op,label=label,enabled=idle and self.valid(skill,target,point)))
        return ops

    def retire_anchors(self,*,keep=(),send_leave=True):
        packets=[]
        for actor in self.units.keys()-set(keep):
            node=self.units.pop(actor)
            if self.r.dungeon_units.pop(actor) is not node:raise ValueError('燕南天阵眼registry身份改变')
            packets.extend(build_buff_remove(actor,buff,buff) for buff in ANCHOR_BUFFS)
            if send_leave:packets.append(build_npc_leave(actor))
            node['visible']=False
        return packets

    def clear(self,*,send_leave=True):
        if self.query is not None:self.r.terrain.cancel_height(self.query)
        self.query=self.deadline=None
        packets=self.retire_anchors(send_leave=send_leave)
        if self.m.command is not None:
            packets.extend(self.cancel(self.m.command))
        packets.extend(build_skill_change(skill,forget=True,source_type=1) for skill in sorted(self.granted))
        packets.extend(build_buff_remove(self.r.mall.actor,buff,buff) for buff in sorted(self.buffs))
        if DUANFENG in self.granted:packets.append(self.cooldown(clear=True))
        self.granted.clear();self.buffs.clear()
        return packets

    def cooldown(self,*,clear=False):
        from native_dungeon_yannantian import resources
        binding=resources()['native_power_scope']['duanfeng_cooldown']
        remaining=0 if clear else max(0,self.saved['ready_ms']-self.m.at_ms())
        return build_skill_cooldown(binding,remaining_ms=remaining,
            total_ms=binding['native_cd_ms'] if remaining else 0)

    def sync(self):
        if not self.eligible():return self.clear()
        if self.m.pending is not None or self.m.command is not None:return []
        packets=[]
        from native_dungeon_yannantian import resources
        if self.saved['phase']=='open':
            t=self.m.trial.saved
            active=[n for k,n in self.saved['anchors'].items() if not t or not t['passed']&(1<<int(k[-1]))]
            packets.extend(self.retire_anchors(keep=[s['actor'] for s in active]))
            for spec in active:
                actor=spec['actor']
                if actor in self.units:continue
                node=self.m.node(spec);node['visible']=True
                self.units[actor]=self.r.dungeon_units[actor]=node
                attrs=resources()['npcs'][str(spec['template'])]['attributes'];wire=spec['wire']
                packets.append(build_npc_spawn(NpcSpawn(actor,spec['template'],*wire[:3],layer=wire[3],
                    name=attrs['szName'],level=int(attrs['nLevel']),hp=node['hp'],
                    camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))))
                packets.extend(build_buff_add(actor,buff,actor,buff,0,run_forever=True) for buff in ANCHOR_BUFFS)
        else:packets.extend(self.retire_anchors())
        wanted=self.allowed(self.point())
        wanted_buffs=set()
        if DUANFENG in wanted:wanted_buffs.update((56001,56027))
        if WALL in wanted:wanted_buffs.update((56028,56029))
        if RECEIVE in wanted:wanted_buffs.add(56034)
        if TRANSFER in wanted:wanted_buffs.add(56033)
        packets.extend(build_skill_change(s,forget=True,source_type=1) for s in sorted(self.granted-wanted))
        packets.extend(build_buff_remove(self.r.mall.actor,b,b) for b in sorted(self.buffs-wanted_buffs))
        packets.extend(build_buff_add(self.r.mall.actor,b,self.r.mall.actor,b,0,run_forever=True) for b in sorted(wanted_buffs-self.buffs))
        packets.extend(build_skill_change(s,forget=False,source_type=1) for s in sorted(wanted-self.granted))
        if DUANFENG in wanted-self.granted:packets.append(self.cooldown())
        if DUANFENG in self.granted-wanted:packets.append(self.cooldown(clear=True))
        self.granted,self.buffs=wanted,wanted_buffs
        return packets

    def poll_ground(self):
        if not self.eligible() or self.saved['phase']!='open' or self.saved['anchors']:return []
        if self.query is None:
            from npc_terrain import HEIGHT_QUERY_SECONDS
            p=self.m.boss['spawn_physical']
            self.points=[dict(key='power:'+str(i),x=round(p[0]+offset),y=round(p[1]),layer=p[3])
                for i,offset in enumerate((-900,900))]
            self.query=self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],
                self.points,round(self.m.boss['wire'][2]))
            if self.query is not None:self.deadline=self.r.terrain.clock()+HEIGHT_QUERY_SECONDS
            return []
        answer=self.r.terrain.take(self.query)
        if answer is None and self.r.terrain.clock()<self.deadline:return []
        self.r.terrain.cancel_height(self.query);self.query=self.deadline=None
        if answer is None or answer.get('timeout'):return []
        if answer['scene']!=self.r.scene:raise ValueError('燕南天阵眼地形场景改变')
        values={row['key']:row for row in answer['points']};anchors={}
        for i,p in enumerate(self.points):
            row=values[p['key']]
            if not row['ok']:return []
            if ((row['x'],row['y'])!=(p['x'],p['y']) or not math.isfinite(row['physical_z'])
                    or not 0<=round(row['wire_z'])<2**24):raise ValueError('燕南天阵眼地形坐标改变')
            identity=f'{self.r.instance}:{self.m.token}:{p["key"]}'
            actor=(2<<48)|int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6],'big')
            anchors[p['key']]=dict(key=p['key'],actor=actor,template=20258301+i,
                position=[p['x'],p['y'],row['physical_z'],p['layer']],
                wire=[p['x'],p['y'],round(row['wire_z']),p['layer']])
        def change(draft):
            from native_dungeon_yannantian import resources
            context=draft.travel['instance'];context['yannantian']['power']['anchors']=copy.deepcopy(anchors)
            for spec in anchors.values():
                hp=int(resources()['npcs'][str(spec['template'])]['attributes']['nMAX_HP'])
                context['hp'][str(spec['actor'])]=[hp,hp]
        return self.m.marker('power_anchors',change)

    def busy(self):
        skills=self.r.c.active[0]
        pending=skills.entry_skills.pending
        return (self.m.pending is not None or self.m.issued is not None or self.m.command is not None
                or bool(skills.pending) or pending is not None and pending['valid']
                and pending['index']<len(pending['plan']['stages']))

    def queue(self,cid,skill,target,point,flow=None,direction=0.):
        self.m.command=dict(command_id=cid,skill=skill,target=target,flow=flow,direction=direction,
            position=point,due_ms=self.m.at_ms()+DURATION.get(skill,0))
        self.r.emit('yannantian_native_power_queued',command_id=cid,skill=skill,flow=flow,
                    origin='portal' if flow is None else 'native_172')

    def enqueue(self,command):
        if (self.busy() or command['mechanic_token']!=self.m.token or command['mechanic_round']!=self.m.saved['round']
                or command['command_id'] in self.saved['commands'] or command['operation'] not in ACTIONS):
            raise ValueError('燕孤白场次已变化或正在提交')
        skill,target,_=ACTIONS[command['operation']]
        point=self.point()
        if skill==RECEIVE and point is not None:target=self.anchor(point)
        if not self.valid(skill,target,point):raise ValueError('嫁衣神功站位、目标或冷却不符')
        self.queue(command['command_id'],skill,target,point)

    def request(self,inner):
        if int.from_bytes(inner[16:24],'big')!=self.r.mall.actor:return []
        req=decode_cast_request(inner)
        skill,flow=req['spell_id'],req['request_flow']
        cid=hashlib.sha256(self.m.token.encode()+inner).hexdigest()[:32]
        if (cid in self.saved['commands'] or cid in self.seen
                or self.m.command is not None and self.m.command['command_id']==cid):return []
        point=self.point()
        selector=req['target_type']
        if (req['sequence_id'] not in (0,skill) or req['interact_positions']
                or not math.isfinite(req['caster_direction']) or not math.isfinite(req['caster_level_direction'])
                or self.busy() or point is None or skill not in self.granted):
            return [build_cast_failure(skill,flow)]
        target=-1
        if skill==TRANSFER:
            selected=req['selected_target_id']
            if selector in (1,5):
                actor=int(req['target_raw'],16)
                if selected and selected!=actor:return [build_cast_failure(skill,flow)]
                selected=actor
            elif selector not in (3,6):return [build_cast_failure(skill,flow)]
            target=next((i for i in (0,1) if selected==self.m.trial.actor(f'ally{i}')),-1)
        elif selector not in ((3,6) if skill in (HEAL,WALL) else (3,)):
            return [build_cast_failure(skill,flow)]
        elif skill==RECEIVE:target=self.anchor(point)
        if not self.valid(skill,target,point):return [build_cast_failure(skill,flow)]
        self.queue(cid,skill,target,point,flow,req['caster_direction'])
        return [self.visual(self.m.command,0x21)] if skill in DURATION else []

    def visual(self,command,routine):
        return build_cast_visual_probe(command['skill'],self.r.mall.actor,command['flow'],routine=routine,
            caster_direction=command['direction'])

    def cancel(self,command):
        self.seen=(self.seen+[command['command_id']])[-256:]
        self.m.command=None
        if command['flow'] is None:
            self.m.finish_command(command,'rejected','站位或读条中断。')
            return []
        return ([self.visual(command,0x200)] if command['skill'] in DURATION else [])+[
            build_cast_failure(command['skill'],command['flow'])]

    def execute(self,point):
        command=self.m.command
        skill,target=command['skill'],command['target']
        if (not self.valid(skill,target,point) or skill in DURATION and
                (point[3]!=command['position'][3] or math.dist(point[:3],command['position'][:3])>1)):
            return self.cancel(command)
        at=self.m.at_ms()
        if at<command['due_ms']:return []
        targets=[key for key,n in self.m.saved['nodes'].items() if n['kind']=='sword' and not n['claimed']
            and self.near(point,n['position'],700,2200)] if skill==DUANFENG else []
        success=skill!=TRANSFER or target==self.m.trial.saved['charged']
        def change(draft):
            context=draft.travel['instance']
            s=context['yannantian']
            power,t=s['power'],s['trial']
            power['commands']=(power['commands']+[command['command_id']])[-256:]
            if skill==RECEIVE:
                t.update(charged=target,receive_at=at+10000)
            elif skill==TRANSFER:
                t.update(charged=-1,transfer_at=at)
                if success:
                    t['passed']|=1<<target
                    if t['passed']==3:power['phase']='learned'
            elif skill==WALL:
                mask=1+sum(2<<i for i in range(3) if self.m.trial.near(i,point,350))
                t.update(wall_end=at+3000,wall_at=at+30000,protected=mask)
            elif skill==HEAL:
                t['heal_at']=at+30000
                t['injury'][0]=0
                for i in range(3):
                    if self.m.trial.near(i,point,600):t['injury'][i+1]=0
                if not any(t['injury']):t['treated']=True
            else:
                power['ready_ms']=at+30000
                for key in targets:
                    n=s['nodes'][key]
                    n['claimed']=True
                    context['hp'][str(n['actor'])][0]=0
        def install():
            self.m.command=None
            self.r.emit('yannantian_native_power_committed',command_id=command['command_id'],skill=skill,
                flow=command['flow'],targets=targets,position=list(point))
            packets=self.m.refresh_nodes()
            message=self.m.trial.view.status() if success else '传错同伴，本次内力已散，请重新吸取。'
            if command['flow'] is None:self.m.finish_command(command,'executed',message)
            else:packets.append(self.visual(command,0x100 if skill in DURATION else 0x101))
            if skill in (RECEIVE,TRANSFER):packets.extend(self.r._notice(message))
            if skill==DUANFENG:packets.append(self.cooldown())
            return packets
        return self.m.marker(KINDS[skill],change,install)
