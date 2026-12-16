"""原炼药资格及寒热区域投药；状态/消费仍由万春流原Store事务提交。"""
import hashlib
import math

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from native_skill_target_point import decode as decode_point
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from skill_protocol import decode_cast_request, build_cast_visual_probe
from skill_support import build_cast_failure

REFINE = 20258552
THROW = {20258504:'cold', 20258505:'hot'}
MEDICINE = {'cold':55501, 'hot':55502}
SKILLS = {REFINE, *THROW}


class NativeMedicine:
    def __init__(self, mechanic):
        self.m, self.r = mechanic, mechanic.r
        self.granted = set()
        self.buffs = set()
        self.query = None
        self.visuals = {}

    def point(self):
        sample = self.r.entry_sample(self.r.scene,self.r.mall.actor,self.r.context['map_id'])
        return None if sample is None else (*sample['physical_position'],sample['position'][3])

    def clear(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query)
            self.query = None
        packets = [build_skill_change(skill,forget=True,source_type=1) for skill in sorted(self.granted)]
        packets += [build_buff_remove(self.r.mall.actor,buff,buff) for buff in sorted(self.buffs)]
        for actor, item in self.visuals.items():
            packets += [build_buff_remove(actor,item['buff'],item['buff']),build_npc_leave(actor)]
        self.granted.clear();self.buffs.clear();self.visuals.clear()
        return packets

    def available(self):
        s=self.m.saved
        if (not self.m.active() or s['phase']!='fight' or (self.r.intros and self.r.intros.blocked(2))
                or self.m.pending is not None or self.m.command is not None or self.m.issued is not None
                or self.m.expired() or s['ground_task'] is not None or self.m.at_ms()<s['gcd_until_ms']):
            return set()
        point=self.point()
        if point is None:return set()
        operations=self.m.operations(point,self.m.medicine_sites())
        allowed={REFINE} if any(op['id']=='wanchunliu_refine' and op['enabled'] for op in operations) else set()
        if s['requests']['state']!='ready':
            allowed.update(skill for skill,color in THROW.items()
                if s['medicine']==color and self.m.at_ms()>=s['ready_ms']['throw_'+color])
        return allowed

    def sync(self):
        if not self.m.active() or self.m.saved['phase']!='fight':return self.clear()
        packets=[]
        for actor,item in list(self.visuals.items()):
            if self.r.clock()>=item['until']:
                packets += [build_buff_remove(actor,item['buff'],item['buff']),build_npc_leave(actor)]
                del self.visuals[actor]
        if self.m.pending is not None or self.m.command is not None:return packets
        allowed=self.available()
        wanted_buffs={55537,55538} if REFINE in allowed else set()
        color=self.m.saved['medicine']
        if color in MEDICINE:wanted_buffs.add(MEDICINE[color])
        for skill in sorted(self.granted-allowed):
            packets.append(build_skill_change(skill,forget=True,source_type=1))
        for buff in sorted(self.buffs-wanted_buffs):
            packets.append(build_buff_remove(self.r.mall.actor,buff,buff))
        for buff in sorted(wanted_buffs-self.buffs):
            packets.append(build_buff_add(self.r.mall.actor,buff,self.r.mall.actor,buff,0,run_forever=True))
        for skill in sorted(allowed-self.granted):
            packets.append(build_skill_change(skill,forget=False,source_type=1))
        self.granted,self.buffs=allowed,wanted_buffs
        return packets

    def request(self, inner):
        if int.from_bytes(inner[16:24],'big')!=self.r.mall.actor:return []
        req=decode_cast_request(inner);skill,flow=req['spell_id'],req['request_flow']
        cid=hashlib.sha256(self.m.token.encode()+inner).hexdigest()[:32]
        if cid in self.m.saved['commands'] or self.m.command is not None and self.m.command['command_id']==cid:return []
        if (req['sequence_id'] not in (0,skill) or req['interact_positions']
                or not math.isfinite(req['caster_direction']) or not math.isfinite(req['caster_level_direction'])
                or skill not in self.granted or skill not in self.available()):
            return [build_cast_failure(skill,flow)]
        data=dict(skill=skill,flow=flow,direction=req['caster_direction'])
        if skill==REFINE:
            furnace=next(n for n in self.m.saved['nodes'].values() if n['kind']=='furnace')
            actors={0,self.r.mall.actor,furnace['actor']}
            target=int(req['target_raw'],16) if req['target_type'] in (1,5) else 0
            if req['target_type'] not in (0,1,3,5,6) or target not in actors:
                return [build_cast_failure(skill,flow)]
            operation='wanchunliu_refine'
        else:
            # 原1A76D18..27选点和1A76D63..71当前选中对象独立；后者不参与区域判定。
            if req['target_type']!=2:
                return [build_cast_failure(skill,flow)]
            target=decode_point(req);point=self.point()
            from native_dungeon_wanchunliu import rules
            if (point is None or target['terrain_layer']!=point[3]
                    or math.dist(point[:2],(target['x'],target['y']))>rules()['throw_range_cm']):
                return [build_cast_failure(skill,flow)]
            data.update(point=dict(key='medicine_throw:'+cid,x=target['x'],y=target['y'],layer=target['terrain_layer']),
                encoded_z=target['encoded_z'],selected_target_id=req['selected_target_id'],requeries=0,ground=None)
            operation='wanchunliu_throw_area'
        self.m.enqueue(dict(command_id=cid,operation=operation,mechanic_token=self.m.token,
            mechanic_round=self.m.saved['round'],native_medicine=data))
        self.r.emit('wanchunliu_native_medicine_queued',command_id=cid,skill=skill,flow=flow,
            operation=operation,origin='native_172')
        return []

    def prepare_area(self, command, point):
        from native_dungeon_wanchunliu import rules
        from npc_terrain import HEIGHT_QUERY_SECONDS
        data=command['native_medicine'];aim=data['point'];s=self.m.saved
        if (s['medicine']!=THROW[data['skill']] or point[3]!=aim['layer']
                or math.dist(point[:2],(aim['x'],aim['y']))>rules()['throw_range_cm']):return False
        if data['ground'] is None:
            if self.query is None:
                sample=self.r._sample()
                if sample is None:return False
                self.query=self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],[aim],round(sample[1][2]))
                if self.query is None:return False
                data['deadline']=self.r.terrain.clock()+HEIGHT_QUERY_SECONDS
                return None
            answer=self.r.terrain.take(self.query)
            if answer is None and self.r.terrain.clock()<data['deadline']:return None
            self.r.terrain.cancel_height(self.query);self.query=None
            if answer is None or answer.get('timeout'):
                if data['requeries']>=1:return False
                data['requeries']+=1
                self.r.emit('wanchunliu_throw_ground_retry',command_id=command['command_id'],count=data['requeries'])
                return None
            if answer['scene']!=self.r.scene:raise ValueError('投药地形场景不符')
            row,=answer['points']
            if (row['key'],row['x'],row['y'])!=(aim['key'],aim['x'],aim['y']):raise ValueError('投药地形选点不符')
            if not row['ok']:return False
            data['ground']=dict(center=(aim['x'],aim['y'],row['physical_z'],aim['layer']),
                wire=(aim['x'],aim['y'],row['wire_z'],aim['layer']))
        ground=data['ground'];center=ground['center']
        if not self.m.near(point,center,rules()['throw_range_cm']):return False
        return dict(position=center,range=rules()['throw_range_cm'],
            targets=[key for key,node in s['nodes'].items() if node['kind'] in ('cold','hot')
                and not node['claimed'] and self.m.near(node['position'],center,rules()['throw_area_cm'])])

    def complete(self, command, status):
        if 'native_medicine' not in command:return []
        if self.query is not None:
            self.r.terrain.cancel_height(self.query);self.query=None
        data=command['native_medicine'];skill,flow=data['skill'],data['flow']
        if status!='executed':return [build_cast_failure(skill,flow)]
        if skill==REFINE:
            return [build_cast_visual_probe(skill,self.r.mall.actor,flow,routine=0x101,caster_direction=data['direction'])]
        from native_dungeon_wanchunliu import resources,rules
        color=THROW[skill];template,buff=(20258102,55524) if color=='cold' else (20258103,55525)
        actor=(2<<48)|int.from_bytes(hashlib.sha256(('wan_medicine:'+command['command_id']).encode()).digest()[:6],'big')
        attrs=resources()['npcs'][str(template)]['attributes'];wire=data['ground']['wire']
        # 原投药逻辑的空实体/攻击盒；展示保留2秒是本地生命周期，不恢复原服务端调度。
        self.visuals[actor]=dict(buff=buff,until=self.r.clock()+rules()['throw_cd_ms']/1000)
        packets=[build_npc_spawn(NpcSpawn(actor,template,*wire[:3],layer=wire[3],name=attrs['szName'],
            level=int(attrs['nLevel']),hp=(int(attrs['nMAX_HP']),)*2,camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))),
            build_buff_add(actor,buff,self.r.mall.actor,buff,0,run_forever=True),
            build_cast_visual_probe(skill,self.r.mall.actor,flow,routine=0x101,
                caster_direction=data['direction'],target=actor)]
        self.r.emit('wanchunliu_native_throw_installed',command_id=command['command_id'],skill=skill,
            center=data['ground']['center'],wire=wire,visual_actor=actor,encoded_z_ignored=data['encoded_z'],
            selected_target_id=data['selected_target_id'])
        return packets
