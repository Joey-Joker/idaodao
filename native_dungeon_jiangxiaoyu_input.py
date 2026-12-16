"""江小鱼原投掷技能入口、原点位实体和客户端临时技能生命周期。"""
import hashlib
import math

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from skill_protocol import decode_cast_request, build_cast_visual_probe
from skill_support import build_cast_failure

ROLL = 20259871


def handle_request(coordinator, mid, inner):
    if mid != 0x172 or len(inner) < 39 or int.from_bytes(inner[32:36], 'big') != ROLL:
        return None
    from native_dungeon_jiangxiaoyu import current
    mechanic = current(coordinator.dungeon)
    if mechanic is None:
        return [build_cast_failure(ROLL, int.from_bytes(inner[36:38], 'big'))]
    return mechanic.native_dice.request(inner)


class NativeDice:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r
        self.query = self.deadline = None
        self.ground = {}
        self.objects = {}
        self.granted = False
        self.poison = False
        self.serial = 0x4a000000 | int(mechanic.token[:6], 16)

    @property
    def data(self):
        from native_dungeon_jiangxiaoyu import resources
        return resources()['native_f']

    def clear(self):
        packets = self.revoke()
        if self.poison:
            packets.append(build_buff_remove(self.r.mall.actor, 56652, self.serial+1))
            self.poison = False
        packets.extend(build_npc_leave(o['actor']) for o in self.objects.values())
        self.objects.clear()
        if self.query is not None:
            self.r.terrain.cancel_height(self.query)
        self.query = self.deadline = None
        self.ground.clear()
        return packets

    def revoke(self):
        if not self.granted:
            return []
        self.granted = False
        return [build_buff_remove(self.r.mall.actor, 56675, self.serial),
                build_skill_change(ROLL, forget=True, source_type=1)]

    def point(self):
        sample = self.r.entry_sample(self.r.scene, self.r.mall.actor, self.r.context['map_id'])
        return None if sample is None else (*sample['physical_position'], sample['position'][3])

    def near(self, key, radius):
        point, origin = self.point(), self.ground.get(key)
        return (point is not None and origin is not None and point[3] == origin['physical'][3]
                and abs(point[2]-origin['physical'][2]) <= self.data['height_cm']
                and math.dist(point[:2], origin['physical'][:2]) <= radius)

    def prepare_ground(self):
        if self.ground:
            return
        layer = self.m.boss['physical'][3]
        points = [dict(key='jiang_dice:'+p['InstanceID'], x=int(p['PosX']), y=int(p['PosY']), layer=layer)
                  for p in self.data['placements'][str(self.r.context['map_id'])]]
        if self.query is None:
            from npc_terrain import HEIGHT_QUERY_SECONDS
            at = self.r.terrain.clock()
            self.query = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'],
                                               points, round(self.m.boss['wire'][2]))
            if self.query is not None:
                self.deadline = at+HEIGHT_QUERY_SECONDS
            return
        answer = self.r.terrain.take(self.query)
        if answer is None:
            if self.r.terrain.clock() >= self.deadline:
                self.r.terrain.cancel_height(self.query)
                self.query = self.deadline = None
            return
        self.query = self.deadline = None
        if answer.get('timeout'):
            return
        if answer['scene'] != self.r.scene:
            raise ValueError('江小鱼骰子地形场景不符')
        values = {row['key']:row for row in answer['points']}
        ground = {}
        for point in points:
            row = values[point['key']]
            if not row['ok']:
                return
            if ((row['x'],row['y']) != (point['x'],point['y'])
                    or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('江小鱼骰子地形坐标不符')
            ground[point['key']] = dict(physical=(row['x'],row['y'],row['physical_z'],point['layer']),
                                       wire=(row['x'],row['y'],round(row['wire_z']),point['layer']))
        self.ground = ground

    def sync(self):
        dice = self.m.saved.get('dice')
        if not self.m.active() or dice is None or self.m.saved['phase'] in ('done','closed'):
            return self.clear()
        if self.m.pending is not None:
            return []
        packets = []
        poisoned = dice['next_poison_ms'] is not None
        if poisoned != self.poison:
            packets.append(build_buff_add(self.r.mall.actor,56652,self.m.boss['actor'],self.serial+1,0,run_forever=True)
                if poisoned else build_buff_remove(self.r.mall.actor,56652,self.serial+1))
            self.poison = poisoned
        if dice['state'] not in ('rolling','antidote'):
            packets.extend(self.revoke())
            packets.extend(build_npc_leave(o['actor']) for o in self.objects.values())
            self.objects.clear()
            if self.query is not None:
                self.r.terrain.cancel_height(self.query)
            self.query = self.deadline = None
            self.ground.clear()
            return packets
        self.prepare_ground()
        if not self.ground:
            return packets
        wanted = ('181','182','183','184') if dice['state']=='rolling' else ('191',)
        for key, obj in list(self.objects.items()):
            if key.removeprefix('jiang_dice:') not in wanted:
                packets.append(build_npc_leave(obj['actor']))
                del self.objects[key]
        for p in self.data['placements'][str(self.r.context['map_id'])]:
            key = 'jiang_dice:'+p['InstanceID']
            if p['InstanceID'] not in wanted or key in self.objects:
                continue
            identity = f'{self.r.instance}:{self.m.token}:{self.m.saved["round"]}:{key}'
            actor = (2<<48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6],'big')
            attrs = self.data['npcs'][p['NPCID']]['attributes']
            position = self.ground[key]
            packets.append(build_npc_spawn(NpcSpawn(actor,int(p['NPCID']),*position['wire'][:3],
                layer=position['wire'][3],name=attrs['szName'],level=int(attrs['nLevel']),
                hp=(int(attrs['nMAX_HP']),)*2,camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))))
            if p['InstanceID']=='191':
                packets.append(build_buff_add(actor,56531,actor,1,0,run_forever=True))
            self.objects[key] = dict(actor=actor,template=int(p['NPCID']),**position)
        available = dice['state']=='rolling' and self.near('jiang_dice:184',self.data['range_cm'])
        if available and not self.granted:
            packets.extend([build_skill_change(ROLL,forget=False,source_type=1),
                build_buff_add(self.r.mall.actor,56675,self.r.mall.actor,self.serial,0,run_forever=True)])
            self.granted = True
        elif not available:
            packets.extend(self.revoke())
        return packets

    def command_valid(self, command):
        if 'native' not in command:
            return True
        if (command['mechanic_token']!=self.m.token or command['mechanic_round']!=self.m.saved['round']):
            return False
        if command['native']['kind']=='pickup':
            return (command['operation']=='jiangxiaoyu_antidote' and 'jiang_dice:191' in self.objects
                    and self.near('jiang_dice:191',self.data['pickup_cm']))
        return (command['operation']=='jiangxiaoyu_roll' and self.granted
                and self.near('jiang_dice:184',self.data['range_cm']))

    def pickup(self):
        if (self.m.command is not None or self.m.pending is not None or self.m.issued is not None
                or self.m.saved['dice']['state']!='antidote' or 'jiang_dice:191' not in self.objects
                or not self.near('jiang_dice:191',self.data['pickup_cm'])
                or not any(o['id']=='jiangxiaoyu_antidote' and o['enabled'] for o in self.m.operations())):
            return
        cid = hashlib.sha256((self.m.token+':native_antidote').encode()).hexdigest()[:32]
        self.m.enqueue(dict(command_id=cid,operation='jiangxiaoyu_antidote',mechanic_token=self.m.token,
            mechanic_round=self.m.saved['round'],native=dict(kind='pickup')))

    def request(self, inner):
        if int.from_bytes(inner[16:24], 'big') != self.r.mall.actor:
            return []
        req = decode_cast_request(inner)
        flow = req['request_flow']
        dice = self.m.saved.get('dice')
        if dice is None:
            return [build_cast_failure(ROLL,flow)]
        cid = hashlib.sha256(self.m.token.encode()+inner).hexdigest()[:32]
        if cid in dice['commands'] or self.m.command is not None and self.m.command['command_id']==cid:
            return []
        actors = {0,self.r.mall.actor,self.m.boss['actor'],*(o['actor'] for o in self.objects.values())}
        target = int(req['target_raw'],16) if req['target_type'] in (1,5) else 0
        if (req['sequence_id'] not in (0,ROLL) or req['target_type'] not in (0,1,3,5,6)
                or target not in actors or req['selected_target_id'] not in actors
                or req['interact_positions'] or not math.isfinite(req['caster_direction'])
                or not math.isfinite(req['caster_level_direction'])
                or not self.m.active() or not self.granted
                or not self.near('jiang_dice:184',self.data['range_cm'])
                or not any(o['id']=='jiangxiaoyu_roll' and o['enabled'] for o in self.m.operations(native=True))):
            return [build_cast_failure(ROLL,flow)]
        self.m.enqueue(dict(command_id=cid,operation='jiangxiaoyu_roll',mechanic_token=self.m.token,
            mechanic_round=self.m.saved['round'],native=dict(kind='roll',flow=flow,direction=req['caster_direction'],target=target)))
        self.r.emit('jiangxiaoyu_native_roll_queued',command_id=cid,flow=flow,skill=ROLL)
        return []

    def complete(self, command, *, rejected=False):
        if 'native' not in command:
            return []
        request = command['native']
        if request['kind']=='pickup':
            return []
        if rejected:
            return [build_cast_failure(ROLL,request['flow'])]
        return [build_cast_visual_probe(ROLL,self.r.mall.actor,request['flow'],routine=0x101,
                                       caster_direction=request['direction'])]
