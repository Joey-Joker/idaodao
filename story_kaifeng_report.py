"""开封《回禀将军》，原天波府事件16409。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


COUNCIL, AMBUSH, EXIT, DONE = range(4)
COUNCIL_LINES = (
    (2,113,0),(2.7,117,479),(6,121,0),(1,778,0),(4.2,136,495),(9.8,142,479),
    (7,150,0),(5,158,495),(4,164,0),(5.6,170,479),(6.8,176,495),
    (8,182,0),(8.1,188,495),(11.2,194,479),(8,200,0),(9,206,479),
    (8,212,0),(9,218,495),(8.5,224,479),(1,229,0),(1.3,251,495),(9.4,245,494),
)
AMBUSH_LINES = ((7,257,479),(1,263,495),(6,272,0),(2,771,0),(8,292,0),(8,298,495),(8,304,0),(.5,773,0))


class KaifengReport(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        points = dungeon.c.npcs.points
        points['494']['story_before_progress'] = EXIT
        for slot in range(501,524):
            points[str(slot)]['story_min_progress'] = AMBUSH
        if self.step==EXIT:
            for slot,path in ((494,90018),(495,90023),(501,90019),(506,90022),(507,90020)):
                x,y,z,layer,*_ = self.stage['tracks'][str(path)][-1]
                points[str(slot)].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def start(self):
        counts = [int(self.step==DONE),*([0]*31)]
        return self.sync_wave_panel(1 if self.step<AMBUSH else 2,counts)

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'kaifeng-report:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self.start()
        if self.step==COUNCIL:
            world = d.c.npcs
            general = world.points['479']['actor']
            if world.talking!=general or not world.interaction_point(general):
                return []
            return self.begin_lines(COUNCIL_LINES,{})
        if self.step==AMBUSH:
            return self.begin_lines(AMBUSH_LINES,{257:{494:90018,495:90023},771:{501:90019,506:90022,507:90020}})
        sample = d._sample()
        area = self.stage['exit']
        if sample and sample[0][3]==area['layer'] and contains_row(area,sample[0][:3]):
            self.advance()
            return self.start()
        return []

    def leave(self):
        return [self.cue(93)]
