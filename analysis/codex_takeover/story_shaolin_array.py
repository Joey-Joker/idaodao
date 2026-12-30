"""少林事件18511。灵苦授业、三阵实战、杀意技演示与回谢。"""
import copy

from identity_fishing_regions import contains_row
from native_item_effects import build_power_sync
from native_system_chat import build_system_chat
from story_dialogue import SceneDialogue
from story_places import LUOHAN


# 习武场原 AreaCfg 300002，位于第0层。
TRAINING_AREA = dict(shape='AREA_SHAPE_CIRCLE', x=101257, y=169110, radius=300)


def stage(bits):
    # 授招后的低位单独保存是否成功施展过我佛慈悲，可以先练招也可以先破阵。
    return bits if bits<14 else 14+(bits-14)//2


def demonstrated(row):
    if row.get('quest')==LUOHAN.quest and 14<=row['bits']<LUOHAN.done:
        row['bits'] |= 1


def defeated(row,index,slot):
    step=stage(row['bits'])
    expected=index+1 if index<12 else index+2
    if row['quest']!=LUOHAN.quest or not 0<=index<32 or step!=expected or slot!=26+index:
        raise ValueError('罗汉阵与当前弟子击败进度不符')
    row['bits']+=1 if index<12 else 2


class LuohanArray(SceneDialogue):
    salutes=(657490,657493,657495,657497,657499,657501,657503,657505,657507,657509,657511,657513)
    opening=((0,655652,0),(7.768,656368,25),(2,656369,0),(12.481,657451,25),
             (5,656371,0),(12.386,657454,25),(2,657484,0),(4.242,657563,25),
             (5,657567,0),(7.182,657477,25),(0,657556,0),(3,657540,0),(0,657560,0),(2,656380,0))
    lesson=((7,657383,0),(7,657235,0))
    closing=((10.798,657613,25),(2,657617,0),(3.76,657620,25),(4,657624,0),
             (8.898,657627,25),(3,657632,0),(5,657635,0))

    def __init__(self,dungeon,scene):
        super().__init__(dungeon,scene)
        from story_opening import SCHOOLS
        from story_dungeon import battle_rows
        dungeon.rows=battle_rows(SCHOOLS[6]['stages']['25196']['combat_points'])
        step=stage(self.step)
        dungeon.index=min(32,max(0,step-(1 if step<=13 else 2)))
        self.announced=None
        self.panel_snapshot = None

    def _sync_progress(self):
        bits = self.step
        step = stage(bits)
        # 前两阵共用第4槽，授招结束时从第二阵的0/12开始。
        if step <= 13:
            section = 1 if step == 0 else 2
            defeated = max(0, step - 1)
        elif step < 26:
            section = 3
            defeated = step - 14
        else:
            section = 5 if bits >= 55 else 4
            defeated = 12
        values = (int(step > 0), defeated, min(8, max(0, step - 26)), int(bits == LUOHAN.done))
        if self.panel_snapshot == (section, values):
            return []
        counts = [0] * 32
        for slot, value in zip((1, 4, 30, 7), values):
            counts[slot - 1] = value
        previous_section = self.panel_snapshot[0] if self.panel_snapshot is not None else None
        packets = self._panel_packets(section, previous_section, counts)
        self.panel_snapshot = (section, values)
        return packets

    def directions(self):
        step=stage(self.step)
        if step==0:hint='去习武场（1013，1691）见灵苦。'
        elif step<13:hint='与第一阵十二名罗汉堂弟子交手。'
        elif step==13:hint='听灵苦讲解罗汉阵与我佛慈悲。'
        elif step<26:hint='与第二阵十二名弟子交手。杀意达到500后可施展我佛慈悲。'
        elif step<34:hint='击败第三阵八名弟子。'
        elif self.step==54:hint='施展一次我佛慈悲，向灵苦展示所学。'
        elif self.step==55:hint='回到灵苦身边（1012，1692）交谈谢师。'
        else:return []
        if hint==self.announced:return []
        self.announced=hint
        return [build_system_chat('【小罗汉阵】'+hint,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        return [*self._sync_progress(), self.cue(657763), self.cue(657593), self.cue(657589), *self.directions()]

    def poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:return []
        if self.step==LUOHAN.done:
            return d.c.instances._leave(b'luohan:'+str(d.instance).encode())
        bits = self.step
        panels = self._sync_progress()
        packets = self._poll_stage(combat)
        if self.step != bits:
            panels.extend(self._sync_progress())
        return [*panels, *packets]

    def _poll_stage(self, combat):
        d = self.d
        step=stage(self.step)
        hints=self.directions()
        if 1<=step<=12 or 14<=step<=33:
            return hints+combat()
        if d.store.state.powers[0][0]<=0:return []
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            if step==13:
                # 离线教学补足第一次演示所需的500杀意，与授招进度一次落盘。
                state=copy.deepcopy(d.store.state)
                current,maximum=state.powers[4]
                pair=(max(500,current),maximum)
                state.powers[4]=pair
                state.story_opening['bits']=14
                d.store._commit(state)
                self.next_line=0
                d.effect.powers[4]=pair
                return [build_power_sync(d.store.actor,{4:pair}),self.cue(657761),
                        d.c.active[0].learn_packet,*self.directions()]
            self.advance()
            self.next_line=0
            return self.directions()
        if step==34 and d.boss is not None:
            return hints+combat()
        world=d.c.npcs
        monk=world.points['25']['actor']
        if step==0:
            sample=world._refresh_native_position()
            if (not sample or sample['position'][3] != 0
                    or not contains_row(TRAINING_AREA, sample['physical_position'])):
                return hints
            disciples=[world.points[str(slot)]['actor'] for slot in range(26,38)]
            if not {monk,*disciples}<=world.visible:return hints
            lines=self.opening
        elif step==13:
            lines=self.lesson
        elif self.step==55 and world.talking==monk and world.interaction_point(monk):
            lines=self.closing
        else:return hints
        sequence=[]
        for delay,cue,slot in lines:
            packets=[self.cue(cue,monk if slot else 0)]
            if cue==657556:
                packets.extend(self.cue(gesture,actor) for gesture,actor in zip(self.salutes,disciples))
            sequence.append((delay,packets))
        return hints+self.dialogue(sequence)

    def leave(self):
        return [self.cue(657560),self.cue(466562)]
