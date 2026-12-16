"""公共地图剧情机关。银杏和杜若累计采集次数，听花小筑的五株花分别浇水。"""
import copy
import hashlib
import math
from dataclasses import replace

import entity_protocol as wire
import quest_protocol as quest
from native_world_npcs import VIEW_RADIUS
from skill_protocol import request_body


BAG_QUESTS={7504:19000002,7216:19000001,31213:10518006,31236:10518004,5626:10504004,9515:10506001,9533:10506003,9121:10506004,10826:10506011,10814:10507008,10828:10507012,12647:10501011,12649:10501010,12650:10501023,12669:10501022,12674:10501012,12703:10501020,14507:10509001,14511:10509002,14533:10509006}
BAG_QUESTS.update({18320:10511004,18328:(10511002,10511001),14545:(10509008,10509009),14546:10509010,14555:10509004,
                   14561:10509011,14568:10509014,14570:10509013,14571:10509012,
                   20480:10512015,20481:10512014,20482:10512013,20410:10512008,20420:10512009,
                   20427:(10512002,10512003),20428:10512010,20431:10512011,20472:10512006,20454:10512004})
WEAPON_DELIVERY=(5627,5426)
PICKING_QUESTS={2023,7208,7430,25226,28846,28875,28848,35055,35062,35068,35070,35080,35081,35082,32628,12732,14537,14563,20484,20429,20467,25425,25426,25428,18305,18351,16107,17984,18507,18519,18136,18137,18138,*BAG_QUESTS}
GATHER_QUESTS=PICKING_QUESTS|{32615}
WORLD_DROP_FIELDS={12703:'medicine_due',14561:'disguise_due'}
WORLD_DROP_FULL_HINT={
    12703:'请腾出背包空间以领取血衣楼守卫掉落的解药。',
    14561:'请腾出背包空间以领取神武门打手掉落的衣服。',
}


def bag_item_targets(qid,targets):
    templates = BAG_QUESTS.get(qid,())
    if isinstance(templates,int):
        templates = (templates,)
    items = {i:t['target'] for i,t in enumerate(targets)
             if t['kind']=='QRT_GET_ITEM' and t['target'] in templates}
    if len(items)!=len(templates):
        raise ValueError(f'采集任务 {qid} 的背包目标与配置不符')
    return items


def capture_drop(proposed,point,template):
    from story_opening import SHARED_STAGES

    row = proposed.story_opening
    qid = row['quest']
    field = WORLD_DROP_FIELDS[qid]
    stage = SHARED_STAGES[str(qid)]
    placement = stage['combat_points'].get(point)
    if not placement or placement[0]!=template:
        return
    held = sum(i.count for i in proposed.items if i.template_id==BAG_QUESTS[qid])
    pending = row.get(field,0)
    gained = min(stage['targets'][0]['second']-held-pending,stage['drop_sources'][str(template)])
    if gained>0:
        row[field] = pending+gained


class StoryGathering:
    def __init__(self,quick,qid,stage,*,branch=None):
        from story_opening import SCHOOL_RADICES

        self.quick=quick
        self.quest=qid
        self.event_quest=stage.get('event_quest',qid)
        self.branch=branch
        self.targets=stage['targets']
        self.restock=qid in WEAPON_DELIVERY
        self.radices=(tuple(t['second']+1 for t in self.targets) if branch
                      else SCHOOL_RADICES[5626 if self.restock else qid])
        self.items=bag_item_targets(5626 if self.restock else qid,self.targets)
        self.consumed_by = next((i for i,t in enumerate(self.targets) if t.get('consume_on_use')),None)
        self.restocked={}
        self.shortage=False
        self.skill=stage.get('collect_skill',900202)
        self.duration_ms=stage.get('duration_ms',1000)
        self.collect_distance=stage.get('collect_distance',200)
        self.distinct_points=stage.get('distinct_points',False)
        self.refresh_seconds=stage.get('refresh_seconds',8)
        self.objectives={}
        self.weights=[]
        self.scene=quick.c.npcs.scene
        self.points={}
        self.replacements={}
        self.visible=set()
        self.collecting=None
        weight=1
        for index,target in enumerate(self.targets):
            self.weights.append(weight)
            weight*=self.radices[index]
            for slot,x,y,z,*direction in target.get('points',()):
                identity=f'story:{self.scene}:{quick.mall.actor}:{slot}'
                digest=hashlib.sha256(identity.encode()).digest()
                rid=(3<<48)|int.from_bytes(digest[:6],'big')
                self.objectives[rid]=index
                self.points[rid]=wire.InteractEntity(target.get('entity',target['target']),rid,slot,x,y,z,0,name=target['name'],
                    direction=math.radians(direction[0] if direction else stage.get('direction',270)),owners=(quick.mall.actor,))
                if 'replacement' in target:
                    visual = (3<<48)|int.from_bytes(hashlib.sha256(f'{identity}:replacement'.encode()).digest()[:6],'big')
                    self.replacements[rid] = replace(self.points[rid],actor=visual,**target['replacement'])

    def count(self,bits,index):
        if self.restock:
            return sum(i.count for i in self.quick.mall.store.state.items if i.template_id==self.items[index])
        return bits//self.weights[index]%self.radices[index]

    def collect_skill(self,rid):
        return self.targets[self.objectives[rid]].get('collect_skill',self.skill)

    def progress(self,state):
        return state.story_opening[self.branch] if self.branch else state.story_opening

    def ready(self,row,index):
        if self.branch:
            return True
        from story_opening import objective_ready
        return objective_ready(self.quest,row['bits'],self.targets[index])

    def near(self,obj,sample):
        return sample and sample['position'][3]==obj.layer and math.dist(sample['physical_position'],(obj.x,obj.y,obj.z))<=self.collect_distance

    def cancel(self):
        if self.collecting is None:return []
        rid,_=self.collecting
        self.collecting=None
        return [wire.build_collect_phase(self.collect_skill(rid),self.quick.mall.actor,rid,0x200)]

    def deliver_drop(self,field):
        from native_purchase_store import Offer,PurchaseError,transaction_lock
        from native_system_chat import build_system_chat

        mall,store = self.quick.mall,self.quick.mall.store
        with transaction_lock(store):
            state = store.state
            row = state.story_opening
            due = row.get(field,0)
            if row.get('quest')!=self.quest or not due:
                return []
            store.assert_current_save()
            proposed = copy.deepcopy(state)
            offer = Offer(f'story.{self.quest}',self.items[0],1,'points',0,1)
            store._offer(offer)
            try:
                store._deliver(proposed,offer,due)
            except PurchaseError as error:
                if str(error)!='Bag is full':
                    raise
                if self.shortage:
                    return []
                self.shortage = True
                return [build_system_chat(WORLD_DROP_FULL_HINT[self.quest],server_time=int(self.quick.clock()))]
            proposed.story_opening.pop(field)
            store._commit(proposed)
            self.shortage = False
            mall._restore()
            return mall.snapshot_packets()

    def handle(self,mid,inner):
        quick=self.quick
        if mid==0x17c and self.collecting:
            if int.from_bytes(inner[16:24],'big')!=quick.mall.actor or request_body(mid,inner)!=b'\0':
                raise ValueError('剧情采集取消请求无效')
            return self.cancel()
        if mid!=wire.ACTIVATE_REQ:return None
        selected=wire.decode_activate(inner,quick.mall.actor)
        rid=next((actor for actor in selected if actor in self.points),None)
        if rid is None:return None
        index=self.objectives[rid]
        state=quick.mall.store.state
        world=quick.c.npcs
        row=self.progress(state)
        if (selected!=(rid,) or rid not in self.visible or world.scene!=self.scene or not quick.c.scene_ready
                or state.travel['pending'] or state.travel['instance'] or state.powers[0][0]<=0
                or quick.c.movement.moving or row.get('quest')!=self.quest
                or not self.ready(row,index)
                or self.count(row['bits'],index)>=self.targets[index]['second']
                or self.distinct_points and str(self.points[rid].instance) in row.get('picked',{})
                or not self.near(self.points[rid],world._refresh_native_position())):
            return [wire.build_activate_notify(rid,quick.mall.actor,-1)]
        if self.collecting:return []
        self.collecting=(rid,quick.clock()+self.duration_ms/1000)
        return [wire.build_collect_phase(self.collect_skill(rid),quick.mall.actor,rid,2,self.duration_ms)]

    def poll(self):
        quick=self.quick
        state=quick.mall.store.state
        row=self.progress(state)
        sample=quick.c.npcs._refresh_native_position()
        now=quick.clock()
        packets=[]
        drop = WORLD_DROP_FIELDS.get(self.quest)
        if drop and row.get(drop):
            packets.extend(self.deliver_drop(drop))
            state = quick.mall.store.state
            row = state.story_opening
        if self.restock:
            short=self.count(row['bits'],0)<self.targets[0]['second']
            if short and not self.shortage:
                from native_system_chat import build_system_chat
                packets.append(build_system_chat('【众志成城】请到财神阁货堆（2108，2064）补齐三份兵器。',server_time=int(now)))
            self.shortage=short
        elif self.items and (self.consumed_by is None or not self.count(row['bits'],self.consumed_by)):
            changes = []
            for index,template in self.items.items():
                held=sum(i.count for i in state.items if i.template_id==template)
                count=min(held,self.targets[index]['second']) if self.ready(row,index) else 0
                previous=self.count(row['bits'],index)
                if count!=previous:
                    changes.append((index,count,previous))
            if changes:
                updated=copy.deepcopy(state)
                row=self.progress(updated)
                row['bits']+=sum((count-previous)*self.weights[index] for index,count,previous in changes)
                quick.mall.store._commit(updated)
                state=quick.mall.store.state
                packets.append(quest.build_events([(1,(self.quest,index,count,None)) for index,count,_ in changes]))
        if self.collecting:
            rid,deadline=self.collecting
            obj=self.points[rid]
            index=self.objectives[rid]
            if (state.powers[0][0]<=0 or quick.c.movement.moving or not self.near(obj,sample)
                    or not self.ready(row,index) or self.count(row['bits'],index)>=self.targets[index]['second']):
                packets.extend(self.cancel())
            elif now>=deadline:
                updated=copy.deepcopy(state)
                row=self.progress(updated)
                template = self.items.get(index)
                if template:
                    from native_purchase_store import Offer,PurchaseError
                    from native_system_chat import build_system_chat
                    offer=Offer(f'story.gather.{self.quest}',template,1,'points',0,1)
                    try:
                        quick.mall.store._offer(offer)
                        quick.mall.store._deliver(updated,offer,1)
                    except PurchaseError as error:
                        return [*packets,*self.cancel(),build_system_chat(str(error),server_time=int(now))]
                if not self.restock:row['bits']+=self.weights[index]
                if self.quest in PICKING_QUESTS:
                    row.setdefault('picked',{})[str(obj.instance)]=math.ceil((now+self.refresh_seconds)*1000)
                quick.mall.store._commit(updated)
                if self.restock:self.restocked[str(obj.instance)]=math.ceil((now+self.refresh_seconds)*1000)
                if template:
                    quick.mall._restore()
                    packets.extend(quick.mall.snapshot_packets())
                self.collecting=None
                packets.extend((wire.build_collect_phase(self.collect_skill(rid),quick.mall.actor,rid,0x400),
                                wire.build_activate_notify(rid,quick.mall.actor,0)))
                if not self.restock:
                    packets.append(quest.build_events([(1,(self.event_quest,index,self.count(row['bits'],index),None))]))
        if sample is None:return packets
        x,y,_=sample['physical_position']
        hidden=self.restocked if self.restock else row.get('picked',{})
        limited=self.restock or self.branch is not None or self.quest in PICKING_QUESTS
        available={i for i,t in enumerate(self.targets) if self.ready(row,i)
                   and (not limited or self.count(row['bits'],i)<t['second'])}
        wanted={rid:obj for rid,obj in self.points.items() if self.objectives[rid] in available and sample['position'][3]==obj.layer
                and (rid not in self.replacements or str(obj.instance) not in hidden)
                and (self.distinct_points or hidden.get(str(obj.instance),0)<=now*1000)
                and (obj.x-x)**2+(obj.y-y)**2<=VIEW_RADIUS**2}
        wanted.update((obj.actor,obj) for obj in self.replacements.values() if str(obj.instance) in hidden
                      and sample['position'][3]==obj.layer and (obj.x-x)**2+(obj.y-y)**2<=VIEW_RADIUS**2)
        packets.extend(wire.build_leave(rid) for rid in sorted(self.visible-wanted.keys()))
        packets.extend(wire.build_enter(wanted[rid]) for rid in sorted(wanted.keys()-self.visible))
        self.visible=set(wanted)
        return packets
