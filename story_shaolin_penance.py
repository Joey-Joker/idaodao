"""少林《面壁思过》，原事件18519。"""
import re
from pathlib import Path

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks


CONFESS, PREPARE, ESCORT, ARRIVE, ASCEND, LETTERS, MEDITATE, MESSAGE, DONE = range(9)
STOPS = {
    CONFESS: (160729,232376,300),
    PREPARE: (166981,235375,300),
    ESCORT: (169164,240105,400),
    ASCEND: (170610,244570,300),
    LETTERS: (174435,247578,300),
    MEDITATE: (174312,247571,300),
}
REENTRY = {
    PREPARE: STOPS[PREPARE][:2],
    ESCORT: STOPS[PREPARE][:2],
    ARRIVE: STOPS[ESCORT][:2],
    ASCEND: STOPS[ESCORT][:2],
    LETTERS: STOPS[ASCEND][:2],
    MEDITATE: STOPS[MEDITATE][:2],
    MESSAGE: STOPS[MEDITATE][:2],
}
CHECKPOINTS = ((3,PREPARE),(5,ASCEND),(7,LETTERS),(8,MEDITATE),(11,DONE))
CONFESSION = (
    (0,649236,0),(3,649240,0),(3,649242,3),(3,649245,0),(0,649249,0),
    (4,649257,2),(0,649261,0),(2,649266,0),(2,649269,2),(11,649274,3),
    (2,649278,0),(3,649281,2),(4,649285,3),(2.5,649289,2),(8,649293,3),(0,649176,0),
)
WALK = (
    (6,649317,0),(5,652882,0),(8,649320,2),(8,652920,2),(3,649324,0),
    (5.5,649327,2),(5.5,652924,2),(5,649331,0),(2.5,649334,2),
)
DOOR = ((0,658405,0),(4,653500,0),(0,653503,0),(0,658407,0),(0,653085,0))
EXIT = ((6,653358,0),(6,653361,0),(2,653364,0),(5,653367,0))
LETTER_CLOSE = (651890,652316,652667,653141)


def letter_callbacks():
    source = Path(__file__).parent/'static/dungeons/event_chain/common_logic/Common_60801530.lua'
    callbacks = tuple(map(int,re.findall(r'EventFunc_(\d+) = function',source.read_text(encoding='utf-8'))))
    first,last = callbacks.index(649357),callbacks.index(649367)
    return callbacks[first:last+1]


class Penance(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_opening import SCHOOLS

        stage = SCHOOLS[6]['stages'][str(spec.quest)]
        self.hall = SceneTracks(dungeon,stage['confess_tracks'])
        self.escort = SceneTracks(dungeon,{'2':stage['escort_track']})
        self.started = None
        self.panel = None
        if self.step >= PREPARE:
            self.place_guide(-1 if self.step >= ARRIVE else 0)

    def place_guide(self,endpoint):
        world = self.d.c.npcs
        guide = world.points['2']
        x,y,_,layer = self.escort.routes['2'][endpoint][:4]
        guide.update(x=x,y=y,layer=layer)
        world.heights.pop('2',None)
        world.height_details.pop('2',None)
        if guide['actor'] in world.visible:
            world.visible.remove(guide['actor'])
            return [build_npc_leave(guide['actor'])]
        return []

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=phase for phase in (PREPARE,ESCORT,ASCEND,LETTERS,MEDITATE))
        counts = [0]*32
        for index,phase in CHECKPOINTS:
            counts[index-1] = int(step>=phase)
        current = section,counts
        if self.panel == current:
            return []
        previous = self.panel[0] if self.panel else None
        self.panel = current
        return self._panel_packets(section,previous,counts)

    def start(self):
        step = self.step
        packets = [*self.sync_panel(),self.cue(649151),self.cue(649156)]
        if MEDITATE <= step < DONE:
            packets.append(self.cue(651819))
        return packets

    def reached(self,step):
        sample = self.d._sample()
        x,y,radius = STOPS[step]
        return sample and sample[0][3]==0 and contains_row(
            dict(shape='AREA_SHAPE_CIRCLE',x=x,y=y,radius=radius),sample[0][:3])

    def speak(self,lines):
        points = self.d.c.npcs.points
        return self.dialogue([(duration,[self.cue(cue,points[str(slot)]['actor'] if slot else 0)])
                              for duration,cue,slot in lines])

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == DONE:
            return d.c.instances._leave(f'shaolin-penance:{d.instance}'.encode())
        packets = self.sync_panel()
        story = d.c.calendar.force_quick.story
        if d.store.state.powers[0][0] <= 0:
            story.meditation = None
            return packets
        world = d.c.npcs
        if self.started is not None:
            elapsed = d.clock()-self.started
            track = self.hall if step==CONFESS else self.escort
            packets.extend(track.poll(elapsed))
        if self.lines or self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            if step != ESCORT:
                self.advance()
                self.next_line = 0
                self.started = None
                if step == CONFESS:
                    packets.extend(self.place_guide(0))
                return [*packets,*self.sync_panel()]
            self.next_line = 0
        if step == CONFESS:
            if self.reached(step) and all(world.points[slot]['actor'] in world.visible for slot in ('2','3')):
                self.started = d.clock()
                packets.extend(self.speak(CONFESSION))
        elif step == ESCORT:
            if self.started is None:
                if world.points['2']['actor'] in world.visible:
                    self.started = d.clock()
                    packets.extend(self.escort.poll(0))
                    packets.extend(self.speak(WALK))
            elif elapsed >= self.escort.times['2'][-1] and self.reached(step):
                self.advance()
                self.started = None
        elif step == ARRIVE:
            if world.points['2']['actor'] in world.visible:
                packets.extend(self.speak(((2.5,652932,2),)))
        elif step == MESSAGE:
            packets.extend(self.speak(EXIT))
        elif not self.reached(step):
            if step == MEDITATE:
                story.meditation = None
        elif step == PREPARE:
            self.advance()
        elif step == ASCEND:
            packets.extend(self.speak(DOOR))
        elif step == LETTERS:
            # 保持客户端回调顺序，信件和镜头随环境时间播放。
            lines = [(0.1,[self.cue(cue)]) for cue in letter_callbacks()]
            packets.extend(self.dialogue([*lines,(3,[self.cue(651819)])]))
        elif story.meditated(d.store.state.story_opening,{'target':0},instance=d.instance):
            story.meditation = None
            self.advance()
        return [*packets,*self.sync_panel()]

    def leave(self):
        self.d.c.calendar.force_quick.story.meditation = None
        effects = []
        if self.step == CONFESS and self.next_line:
            effects.append(649176)
        if self.step == ASCEND:
            effects.extend((653503,658407))
        if self.step == LETTERS:
            effects.extend((*LETTER_CLOSE,649367))
        return [self.cue(number) for number in (*effects,651444)]
