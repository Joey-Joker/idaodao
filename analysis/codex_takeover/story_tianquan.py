"""天泉山庄主线的原任务目标、战斗与对白。"""
from math import cos, radians, sin, tau

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from static.dungeons.designer_event_protocol import full_data
from story_dialogue import SceneWave
from story_hangzhou import HangzhouEncounter
from story_places import TIANQUAN_MANOR

GUARDS = 2
AFTER_GUARDS = GUARDS + (1 << 40) - 1
XIE = AFTER_GUARDS + 1
YARD = XIE + 1
YARD_INTRO = YARD + 1
YIN = YARD_INTRO + 1
REVEAL = YIN + 1
TANG = REVEAL + 1
ENDING = TANG + 1


class TianquanManor(HangzhouEncounter):
    spec = TIANQUAN_MANOR
    combat_steps = (XIE,YIN)
    panels = ()
    stop = 255396
    areas = {
        0:dict(shape='AREA_SHAPE_RECTANGLE',x=185072,y=140197,half_x=2336.934570,half_y=2336.934570),
        YARD:dict(shape='AREA_SHAPE_RECTANGLE',x=186064,y=117870,half_x=2689.250244,half_y=2689.250244),
        TANG:dict(shape='AREA_SHAPE_CIRCLE',x=184996,y=114894,radius=200),
    }
    speeches = {
        1:((2,229834,0),(0,96817,0),(0,94701,0),(6,9030,614),
           (0,219411,0),(1,219415,626),(1,219421,0),(2,219427,0),
           (4.15,9034,626),(2.5,161943,626),(0.5,219433,0)),
        AFTER_GUARDS:((4,158555,626),),
        YARD_INTRO:((0,254979,0),(1,254983,697),(1,254989,0),(2,254995,0),
                    (2,256697,697),(4,256713,0),(2,256705,697),
                    (0,255001,635),(4,255007,0),(2,256719,635),(2,256727,635),
                    (4.894,176365,635),(4.458,176399,0),(2,176429,0),(0.5,255017,0)),
        REVEAL:((0,258595,0),(1.8,258573,1951),(4,258611,1951),(4,256074,0),
                (0,236198,0),(1.8,232325,697),(0,236202,0),(0,236842,0),
                (4,230459,697),(5,230464,0),(7,230469,697),(4,230475,1951),
                (2,256105,697),(7,256117,1951),(3,256129,697),(6,256141,1951),
                (5,256153,697),(1.8,256984,697),(4,256165,0),(4.5,151822,1951),
                (4,256173,0),(4,256181,697),(3,258303,1039),(1.8,258577,1039),
                (2,256207,0),(8,256215,697),(6,259789,1039),(5,256485,697),
                (2,256509,1039),(7,256521,697),(1,256533,1039),
                (1.8,259262,1948),(2,257049,1039),(1.8,258313,1039),(0.5,256954,0)),
        ENDING:((2,257896,1039),(8,257936,0),(4,257906,1039),(1,258974,0),
                (3,257912,1039),(2,258982,0),(2,257918,1039),(3,258990,0),
                (10,257924,1039),(4,258998,0),(4,257930,1039),(2,257946,0),
                (6,259006,1039),(2,259016,0),(5,257061,0)),
    }

    def __init__(self,dungeon):
        super().__init__(dungeon)
        from story_dungeon import battle_rows

        guards = []
        for group,template,x,y,count,radius,layer in self.stage['guard_groups']:
            for member in range(count):
                angle = member*tau/count
                guards.append((group*10+member,template,round(x+radius*cos(angle)/2),
                               round(y+radius*sin(angle)/2),layer))
        self.guards = battle_rows(guards)
        self.marks = {row['boss_id']:1<<i for i,row in enumerate(self.guards)}
        if len(self.marks) != 40:
            raise ValueError('天泉山庄护院刀手需对应原任务的四十个实例')
        self.wave = SceneWave(dungeon,radians(268))
        self.wave_ready = False
        self.progress = None

    def panel(self):
        step = self.step
        counts = [0]*32
        for slot,threshold in ((21,1),(6,YARD),(7,YARD_INTRO),(25,REVEAL),(13,ENDING)):
            counts[slot-1] = int(step>=threshold)
        counts[28] = (max(GUARDS,min(step,AFTER_GUARDS))-GUARDS).bit_count()
        if step<1:
            page = 58583
        elif step<GUARDS or AFTER_GUARDS<=step<YARD:
            page = 255406
        elif step<AFTER_GUARDS:
            page = 255408
        elif step<TANG:
            page = 75779
        else:
            page = 215163
        previous = self.progress
        if previous == (page,counts):
            return []
        self.progress = page,counts
        packets = [full_data(self.spec.event,self.d.context['created'],event_ints=counts)]
        if previous is None or previous[0]!=page:
            packets.append(self.cue(page))
        return packets

    def start(self):
        return self.panel()

    def defeat_guard(self,row,slot):
        step = row['bits']
        if row['quest']!=self.spec.quest or not GUARDS<=step<AFTER_GUARDS:
            raise ValueError('天泉山庄刀手击败记录与当前任务不符')
        cleared = step-GUARDS
        mark = self.marks[slot]
        if cleared & mark:
            raise ValueError('护院刀手已击败')
        row['bits'] = GUARDS+(cleared | mark)

    def poll_guards(self,combat):
        d = self.d
        # 刀手共用伤害事务。清完前不让首领控制器出场。
        d.index = len(d.rows)
        packets = combat()
        if d.store.state.powers[0][0]<=0:
            return packets
        if not self.wave_ready:
            sample = d._sample()
            if sample:
                cleared = self.step-GUARDS
                living = [row for row in self.guards if not cleared & self.marks[row['boss_id']]]
                born = self.wave.spawn(living,sample[1][2])
                if born:
                    self.wave_ready = True
                    packets.extend(born)
        for actor,node in d.dungeon_units.items():
            if node['visible'] and node['hp'][0]<=0:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        return packets

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step==self.spec.done:
            return d.c.instances._leave(f'tianquan-manor:{d.instance}'.encode())
        packets = self.panel()
        if GUARDS<=step<AFTER_GUARDS:
            return [*packets,*self.poll_guards(combat)]
        if self.wave_ready:
            packets.extend(build_npc_leave(actor) for actor,node in d.dungeon_units.items() if node['visible'])
            d.dungeon_units.clear()
            d.index = 0
            self.wave_ready = False
        if step in self.combat_steps or d.store.state.powers[0][0]<=0:
            return [*packets,*combat()]
        if step in self.areas:
            sample = d._sample()
            if sample and sample[0][3]==0 and contains_row(self.areas[step],sample[0][:3]):
                self.advance()
                packets.extend(self.panel())
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.panel()]
        world = d.c.npcs
        cues = self.speeches[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values()) <= world.visible:
            return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors[slot] if slot else 0)])
                                         for duration,cue,slot in cues])]
