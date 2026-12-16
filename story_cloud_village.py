"""云城荒村18712：原NPC、调查动作与公共场景真实战斗。"""
import copy
import hashlib
import json
import math
from pathlib import Path

import entity_protocol as entity
import quest_protocol as quest
from identity_fishing_regions import contains_row
from intro_protocol import build_generic_event
from npc_protocol import build_npc_leave_talk, build_npc_talk_response, decode_npc_talk_request
from skill_protocol import request_body
from static.dungeons.designer_event_protocol import actor_membership, full_data, notify_section


SOURCE = json.loads((Path(__file__).parent/'static/cloud_village_sources.json').read_text('utf8'))
MAP, EVENT, QUEST = 10046, 18712, 2802
INTRO, ASK, TRANSFORM, FIRST = 0, 1, 2, 3
STONE_TALK, STONE, STONE_MOVIE, SECOND = 11, 12, 13, 14
SEARCH, PAGE, LETTER, READ, RIBBON, RIBBON_SPEECH, DONE = 46, 47, 48, 49, 50, 51, 52


def _nearest(origin, slots, count):
    return tuple(sorted(slots, key=lambda slot: (
        (int(SOURCE['placements'][str(slot)]['PosX'])-origin[0])**2
        +(int(SOURCE['placements'][str(slot)]['PosY'])-origin[1])**2, slot))[:count])


# 原表没有服务器波次分组。离线取原扫地者最近三点及陨石最近剩余五点。
FIRST_SLOTS = _nearest((241277,146609), range(40,49), 3)
SECOND_SLOTS = _nearest((241406,148132), set(range(40,49))-set(FIRST_SLOTS), 5)
COMBAT_POINTS = {slot: (int(a['TypeId']),int(a['PosX']),int(a['PosY']))
                 for slot in (*FIRST_SLOTS,1106,*SECOND_SLOTS)
                 for a in (SOURCE['placements'][str(slot)],)}
TRANSFORM_CUES = ((693583,651359,693286,762392),
                  (693744,651362,693290,762396),
                  (693591,651365,693294,762400))
STONE_CUES = ((762224,762079,762410),(762228,762083,762413),(762232,762087,762416))
# 原Common只有动作回调；这三个时段属于离线演出调度。
PREPARE_SECONDS, PLAY_SECONDS, RESTORE_SECONDS = .5, 15, .5


def active_groups(row, map_id):
    if map_id!=MAP or row.get('quest')!=QUEST:
        return set()
    bits = row['bits']
    for start, slots in ((FIRST,FIRST_SLOTS),(SECOND,SECOND_SLOTS)):
        mask = bits-start
        if 0<=mask<(1<<len(slots)):
            return {slot for i,slot in enumerate(slots) if not mask&(1<<i)}
    return {1106} if bits==STONE else set()


def credit_kill(row, map_id, point, template):
    if point not in active_groups(row,map_id) or COMBAT_POINTS[point][0]!=template:
        return
    bits = row['bits']
    if bits==STONE:
        row['bits'] = STONE_MOVIE
        return
    slots = FIRST_SLOTS if FIRST<=bits<STONE_TALK else SECOND_SLOTS
    row['bits'] += 1<<slots.index(point)


def add_mobs(world):
    if world.map_id!=MAP:
        return
    for slot,(template,x,y) in COMBAT_POINTS.items():
        key = str(slot)
        placement = SOURCE['placements'][key]
        attrs = SOURCE['definitions'][str(template)]['attributes']
        if key in world.points:
            p = world.points[key]
            if (p['template_id'],p['x'],p['y'],p['layer'])!=(template,x,y,0):
                raise ValueError(f'荒村原战斗点冲突 {slot}')
        definition = f'cloud-village.{template}'
        world.points[key] = dict(point_id=slot,template_id=template,x=x,y=y,layer=0,
                                 definition_key=definition,heading_radians=math.radians(int(placement['Direction'])),
                                 respawn_seconds=None,story_group=True)
        world.definitions[definition] = dict(name=attrs['szName'],hp=int(attrs['nMAX_HP']),
            level=int(attrs['nLevel']),camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']),
            attributes=attrs,original_definition=dict(attributes=attrs),native_verified=False,spawn_allowed=True)


def add_npcs(catalog):
    manifest,functions = catalog.setdefault(MAP,(dict(map_id=MAP,npcs=[],definitions={}),dict(npcs={})))
    for slot in (39,1028,1029,1031,2141):
        a = SOURCE['placements'][str(slot)]
        template = int(a['TypeId'])
        attrs = SOURCE['definitions'][str(template)]['attributes']
        gate = dict(story_before_progress=TRANSFORM) if slot==39 else dict(story_min_progress=SEARCH)
        point = dict(instance_id=slot,template_id=template,
            position=dict(x=int(a['PosX']),y=int(a['PosY']),z=int(a['PosZ'])),
            heading=math.radians(int(a['Direction'])),layer=int(a['AlignedLayer']),
            story_stage=QUEST,**gate)
        old = next((p for p in manifest['npcs'] if p['instance_id']==slot),None)
        if old is not None:
            if old['template_id']!=template or old['position']['x']!=point['position']['x'] or old['position']['y']!=point['position']['y']:
                raise ValueError(f'荒村原交互点冲突 {slot}')
            old.update(point)
        else:
            manifest['npcs'].append(point)
        manifest['definitions'][str(template)] = dict(id=template,name=attrs['szName'],type=1,
            level=int(attrs['nLevel']),avatar_id=int(attrs['iAvatarID']),selectable=1)
        functions['npcs'].setdefault(str(template),dict(unconditional_roots=[]))


class CloudVillage:
    def __init__(self,quick):
        self.quick = quick
        self.scene = None
        self.panel = None
        self.lines = []
        self.next_at = 0
        self.collecting = None
        self.visible = False
        self.letter = None

    def cues(self,*numbers):
        return [build_generic_event(0,EVENT,number) for number in numbers]

    def valid(self,row):
        c,store = self.quick.c,self.quick.mall.store
        return (row.get('quest')==QUEST and c.scene_ready and c.npcs.map_id==c.travel.location['map_id']==MAP
                and not store.state.travel['instance'] and not store.state.travel['pending']
                and store.state.powers[0][0]>0)

    def set_step(self,step):
        store = self.quick.mall.store
        state = copy.deepcopy(store.state)
        state.story_opening['bits'] = step
        store._commit(state)

    def section(self,bits):
        if bits<FIRST:return 1,0
        if bits<STONE_TALK:return 2,(bits-FIRST).bit_count()
        if bits<SECOND:return 3,int(bits==STONE_MOVIE)
        if bits<SEARCH:return 4,(bits-SECOND).bit_count()
        if bits<RIBBON:return 5,int(bits==READ)
        return 6,int(bits==DONE)

    def panel_packets(self,bits):
        current = self.section(bits)
        if self.panel==current:return []
        counts = [0]*32
        for slot,total in enumerate((1,3,1,5,1,1)):
            counts[slot] = total if slot+1<current[0] else current[1] if slot+1==current[0] else 0
        packets = [full_data(EVENT,int(self.quick.clock()),event_ints=counts)]
        if self.panel is None:packets.append(actor_membership(self.quick.mall.actor,EVENT))
        if self.panel is None or self.panel[0]!=current[0]:
            packets.append(notify_section(current[0],int(self.quick.clock())))
        self.panel = current
        return packets

    def schedule(self,lines,end):
        self.lines = [*lines,(0,(),end)]
        self.next_at = 0
        return self.play()

    def play(self):
        now = self.quick.clock()
        if now<self.next_at:return []
        while self.lines:
            line = self.lines[0]
            if len(line)==3:
                self.set_step(line[2])
                self.lines.pop(0)
                return []
            self.lines.pop(0)
            duration,numbers = line
            self.next_at = now+duration
            packets = self.cues(*numbers)
            if duration or packets:return packets
        return []

    def cancel_collect(self):
        if self.collecting is None:return []
        self.collecting = None
        return [entity.build_collect_phase(900202,self.quick.mall.actor,self.letter.actor,0x200)]

    def cancel(self):
        if self.scene is None:return []
        packets = self.cancel_collect()
        if self.visible:packets.append(entity.build_leave(self.letter.actor))
        packets.extend(self.cues(761285,761182,761334,761422,762216,762350,762353,762364))
        gender = self.quick.c.profile['_role_gender']
        packets.extend(self.cues(TRANSFORM_CUES[gender][-1],STONE_CUES[gender][-1]))
        packets.append(actor_membership(self.quick.mall.actor,EVENT,leave=True))
        self.scene,self.panel,self.letter = None,None,None
        self.lines,self.visible = [],False
        return packets

    def near_letter(self,sample):
        return (sample and sample['position'][3]==self.letter.layer
                and math.dist(sample['physical_position'],(self.letter.x,self.letter.y,self.letter.z))<=400)

    def handle(self,mid,inner):
        row = self.quick.mall.store.state.story_opening
        if mid==0x17c and self.collecting is not None:
            if int.from_bytes(inner[16:24],'big')!=self.quick.mall.actor or request_body(mid,inner)!=b'\0':
                raise ValueError('荒村信笺调查取消请求无效')
            return self.cancel_collect()
        if mid==entity.ACTIVATE_REQ and self.letter is not None:
            selected = entity.decode_activate(inner,self.quick.mall.actor)
            if self.letter.actor not in selected:return None
            if (not self.valid(row) or self.scene!=self.quick.c.npcs.scene or selected!=(self.letter.actor,)
                    or row['bits']!=LETTER or not self.visible or self.lines
                    or self.quick.c.movement.moving or not self.near_letter(self.quick.c.npcs._refresh_native_position())):
                return [entity.build_activate_notify(self.letter.actor,self.quick.mall.actor,-1)]
            if self.collecting is not None:return []
            self.collecting = self.quick.clock()+1
            return [entity.build_collect_phase(900202,self.quick.mall.actor,self.letter.actor,2,1000)]
        if mid!=0xcdc or not self.valid(row) or self.scene!=self.quick.c.npcs.scene:return None
        actor = decode_npc_talk_request(inner,self.quick.mall.actor)['npc']
        world = self.quick.c.npcs
        point = world.by_actor.get(actor)
        if point is None or (point['instance_id'],point['template_id']) not in ((39,10140003),(1031,10140008)):
            return None
        if world.interaction_point(actor) is None or self.lines:return []
        bits = row['bits']
        if (point['instance_id'],bits)==(39,ASK):
            self.set_step(TRANSFORM)
            return [build_npc_talk_response(actor,(),npc_type=1),build_npc_leave_talk(actor),*self.begin_movie(False)]
        if (point['instance_id'],bits)==(1031,PAGE):
            return [build_npc_talk_response(actor,(),npc_type=1),build_npc_leave_talk(actor),
                    *self.schedule(((0,(761446,)),(5,(761450,))),LETTER)]
        return []

    def begin_movie(self,stone):
        gender = self.quick.c.profile['_role_gender']
        if stone:
            prepare,play,end = STONE_CUES[gender]
            return self.schedule(((PREPARE_SECONDS,(762339,prepare)),(PLAY_SECONDS,(762353,play)),
                (RESTORE_SECONDS,(end,762091)),(5,(761999,762488)),(0,(762364,))),SECOND)
        prepare,dof,play,end = TRANSFORM_CUES[gender]
        return self.schedule(((PREPARE_SECONDS,(762425,prepare,dof)),(PLAY_SECONDS,(762216,play)),
            (RESTORE_SECONDS,(762333,end)),(7,(762246,)),(0,(762350,))),FIRST)

    def poll(self,row):
        if not self.valid(row):return self.cancel()
        world = self.quick.c.npcs
        packets = []
        if self.scene is not None and self.scene!=world.scene:
            packets.extend(self.cancel())
        bits = row['bits']
        if bits==DONE:
            return [*packets,*self.cancel()]
        sample = world._refresh_native_position()
        if self.scene is None:
            area = SOURCE['areas']['80019']
            if bits==INTRO and (not sample or sample['position'][3]!=0 or not contains_row(
                    dict(shape=area['AreaType'],x=int(area['PosX']),y=int(area['PosY']),radius=int(area['LRange'])),sample['physical_position'])):
                return packets
            self.scene = world.scene
            a = SOURCE['placements']['40335']
            rid = (3<<48)|int.from_bytes(hashlib.sha256(f'cloud-village:{self.scene}:40335'.encode()).digest()[:6],'big')
            self.letter = entity.InteractEntity(10141002,rid,40335,int(a['PosX']),int(a['PosY']),int(a['PosZ']),0,
                layer=int(a['AlignedLayer']),direction=math.radians(int(a['Direction'])),name='泛黄的信笺',
                owners=(self.quick.mall.actor,))
        packets.extend(self.panel_packets(bits))
        if self.lines:
            packets.extend(self.play())
            if self.quick.mall.store.state.story_opening['bits']==DONE:
                packets.extend(self.panel_packets(DONE))
                packets.extend((quest.build_events([(1,(QUEST,0,1,None))]),*self.cancel()))
            return packets
        if self.collecting is not None:
            if row['bits']!=LETTER or self.quick.c.movement.moving or not self.near_letter(sample):
                return [*packets,*self.cancel_collect()]
            if self.quick.clock()<self.collecting:return packets
            self.set_step(READ)
            self.collecting = None
            return [*packets,entity.build_collect_phase(900202,self.quick.mall.actor,self.letter.actor,0x400),
                entity.build_activate_notify(self.letter.actor,self.quick.mall.actor,0),
                *self.schedule(((0,(761089,)),(11,(762139,)),(6,(762142,)),(12,(762445,))),RIBBON)]
        wants_letter = bits==LETTER
        if wants_letter!=self.visible:
            packets.append(entity.build_enter(self.letter) if wants_letter else entity.build_leave(self.letter.actor))
            self.visible = wants_letter
        if bits==INTRO:
            packets.extend(self.schedule(((8,(761280,)),(0,(761285,))),ASK))
        elif bits==TRANSFORM:
            packets.extend(self.begin_movie(False))
        elif bits==FIRST+7:
            self.set_step(STONE_TALK)
            packets.extend(self.schedule(((6,(761167,762118)),(9,(761364,)),(0,(761182,))),STONE))
        elif bits==STONE_TALK:
            packets.extend(self.schedule(((6,(761167,762118)),(9,(761364,)),(0,(761182,))),STONE))
        elif bits==STONE_MOVIE:
            packets.extend(self.begin_movie(True))
        elif bits==SECOND+31 or bits==SEARCH:
            if bits!=SEARCH:self.set_step(SEARCH)
            packets.extend(self.schedule(((3,(762313,761437)),(4,(761081,)),(11,(761084,762042))),PAGE))
        elif bits==READ:
            packets.extend(self.schedule(((0,(761089,)),(11,(762139,)),(6,(762142,)),(12,(762445,))),RIBBON))
        elif bits==RIBBON:
            a = SOURCE['areas']['80028']
            if sample and sample['position'][3]==0 and contains_row(
                    dict(shape=a['AreaType'],x=int(a['PosX']),y=int(a['PosY']),radius=int(a['LRange'])),sample['physical_position']):
                self.set_step(RIBBON_SPEECH)
                packets.extend(self.schedule(((5,(761326,)),(3,(762262,)),(0,(761334,))),DONE))
        elif bits==RIBBON_SPEECH:
            packets.extend(self.schedule(((5,(761326,)),(3,(762262,)),(0,(761334,))),DONE))
        if self.quick.mall.store.state.story_opening['bits']==DONE:
            packets.extend(self.panel_packets(DONE))
            packets.extend((quest.build_events([(1,(QUEST,0,1,None))]),*self.cancel()))
        return packets
