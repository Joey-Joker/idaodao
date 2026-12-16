"""《东越异象》的原水龙卷位面、对白与三种体型演出。"""
from uuid import uuid4

from native_system_chat import build_system_chat
from native_travel_catalog import tables, transfer_location
from story_dialogue import WaveDialogue
from story_tianlei_dream import within


MAP = 13976
DOCK, CAPE, DONE = range(3)
MOVIES = ((796267,796281,796295),(796271,796285,796299),(796275,796289,796303))


def from_dream(instances, departure=()):
    from story_opening import SHARED_STAGES
    from story_places import WATER_DRAGON

    if not instances.gameplay:
        return []
    target = transfer_location(tables()[1][WATER_DRAGON.entrance])
    guide = SHARED_STAGES[str(WATER_DRAGON.quest)]['guide']
    token,context = instances._reservation(WATER_DRAGON.plane,target,uuid4().bytes)
    context['origin'] = dict(map_id=WATER_DRAGON.world,x=guide['x'],y=guide['y'],z=guide['z'],
                             layer=guide['layer'],direction=target['direction'])
    acknowledgements = [*departure,*instances._leave_designer()]
    return instances.travel.change_instance(target,context,token,acknowledgements,
                                            replace_instance=instances.context is not None)


class DongyueWaterDragon(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.movie = None
        for slot,steps in {'4':(DOCK,), '5':(DOCK,), '6':(CAPE,)}.items():
            dungeon.c.npcs.points[slot]['story_steps'] = steps

    def hint(self):
        area = self.stage['areas']['300004' if self.step==DOCK else '300006']
        action = '前往临海处查探' if self.step==DOCK else '到崖边查看水龙卷'
        text = f"【东越异象】{action}（{round(area['x']/100)}，{round(area['y']/100)}）。"
        return [build_system_chat(text,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        if self.step==DONE:
            return []
        packets = [*self._panel_packets(None,None,[0]*32),self.cue(692225),self.cue(793985),self.cue(794026)]
        if self.step==DOCK:
            packets.append(self.cue(797598))
        return [*packets,*self.hint()]

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'dongyue-water-dragon:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            deadline = self.next_line
            packets = self.play_due()
            if packets is not None:
                return packets
            self.next_line = deadline
            self.advance()
            self.next_line = 0
            self.movie = None
            return self.hint() if self.step==CAPE else []
        area = self.stage['areas']['300004' if step==DOCK else '300006']
        sample = d._sample()
        if not sample or not within(area,sample[0]):
            return []
        if step==DOCK:
            return self.begin_lines(((10,796144,0),),{})
        body = int(d.c.role['model'][:8],16)
        prepare,play,finish = MOVIES[body]
        self.movie = finish
        return self.begin_lines(((0,796262,0),(1,prepare,0),(0,693298,0),
                                 (self.stage['movie_seconds'],play,0),(0,finish,0),
                                 (0,796310,0),(0,797614,0),(0,797619,0)),{})

    def leave(self):
        movie = [self.cue(self.movie),self.cue(797614),self.cue(797619)] if self.movie else []
        return [*movie,self.cue(699289)]
