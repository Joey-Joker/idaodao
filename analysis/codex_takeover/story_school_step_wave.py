"""原顺序step波次：dead为唯一击杀集合，复用原位布局与通用逐单位AI。"""
from bisect import bisect_left

from native_dungeon_runtime import actor_id
from npc_protocol import build_npc_leave
from story_dialogue import SceneWave
from story_jiuhua_wave import JiuhuaWave, spread_colocated


SCHOOL_BATCH_SCENES = frozenset(((10051,501300),(10300,501301),(10301,501304),
    (10304,501305),(10500,502300),(10501,502301),(10502,502302),
    (10503,502303),(10504,502304),(12300,515300),(12304,515304)))


def configured_wave(dungeon):
    if (dungeon.context['map_id'],dungeon.context['plane_id']) not in SCHOOL_BATCH_SCENES:
        return None
    event = dungeon.school_event
    return event.wave if event is not None and getattr(type(event),'batch_spans',()) else None


class SchoolStepWave(JiuhuaWave):
    def __init__(self, dungeon, spans, cues, *, combat_steps=None, fallback_index=None):
        self.d = dungeon
        self.wave = SceneWave(dungeon, 0.)
        self.spans = spans
        self.combat_steps = combat_steps
        self.fallback_index = fallback_index
        self.cues = cues
        self.groups = []
        spread_colocated(dungeon.rows)
        self.select_live()
        dungeon.jiuhua_wave = self

    def active(self, step):
        return next((span for span in self.spans if span[0] <= step < span[0]+span[2]-span[1]), None)

    def prefix(self, span):
        """新空实例沿用旧step前缀；已出生后须由真实HP后缀验证同一偏移。"""
        d = self.d
        begin, start, stop = span
        rows = d.rows[start:stop]
        actors = [actor_id(d.instance,row['boss_id']) for row in rows]
        dead = set(d.context['dead'])
        killed = len(set(actors) & dead)
        progress = d.store.state.story_opening['bits']-begin
        if progress == killed:
            return 0
        if not d.context['hp'] and not dead:
            return progress
        present = {a for a in actors if str(a) in d.context['hp']}
        offset = len(actors)-len(present)
        if (present == set(actors[offset:]) and progress == offset+killed
                and not set(actors[:offset]) & dead):
            return offset
        raise ValueError('职业波次step既非真实dead计数，也非原入口前缀的HP后缀')

    def single_corpse(self):
        boss = self.d.boss
        return (boss is not None and boss['hp'][0]<=0
                and (self.combat_steps is not None or self.fallback_index is not None)
                and not any(row['boss_id']==boss['row']['boss_id']
                            for _,start,stop in self.spans for row in self.d.rows[start:stop]))

    def select_live(self):
        d = self.d
        if self.single_corpse():
            return
        step = d.store.state.story_opening['bits']
        span = self.active(step)
        if span is None:
            if self.fallback_index is not None:
                index = self.fallback_index(step)
                if index is not None and index<len(d.rows):
                    d.index = index
                    actor = actor_id(d.instance,d.rows[index]['boss_id'])
                    node = d.boss if d.boss is not None and d.boss['actor']==actor else d.dungeon_units.get(actor)
                    d.boss = node if node is not None and node['hp'][0]>0 else None
                elif d.boss is not None and d.boss['hp'][0]>0:
                    d.boss = None
            elif self.combat_steps is None:
                d.index = next((start for begin,start,stop in self.spans if begin>step),len(d.rows))
                d.boss = None
            else:
                d.index = bisect_left(self.combat_steps,step)
                if step in self.combat_steps:
                    actor = actor_id(d.instance,d.rows[d.index]['boss_id'])
                    node = d.boss if d.boss is not None and d.boss['actor']==actor else d.dungeon_units.get(actor)
                    d.boss = node if node is not None and node['hp'][0]>0 else None
                elif d.boss is not None and d.boss['hp'][0]>0:
                    d.boss = None
            return
        _, start, stop = span
        offset = self.prefix(span)
        dead = set(d.context['dead'])
        live = [(i,row) for i,row in enumerate(d.rows[start+offset:stop],start+offset)
                if actor_id(d.instance,row['boss_id']) not in dead]
        d.index = live[0][0] if live else stop
        d.boss = next((d.dungeon_units[a] for _,row in live
                       if (a:=actor_id(d.instance,row['boss_id'])) in d.dungeon_units
                       and d.dungeon_units[a]['hp'][0]>0),None)

    def completed_rows(self, start, stop):
        d = self.d
        step = d.store.state.story_opening['bits']
        dead = set(d.context['dead'])
        current = self.active(step)
        offset = self.prefix(current) if current is not None else 0
        completed = []
        for index in range(start,stop):
            row = d.rows[index]
            span = next((s for s in self.spans if s[1]<=index<s[2]),None)
            if actor_id(d.instance,row['boss_id']) in dead:
                completed.append(row)
            elif span is not None:
                begin,lo,hi = span
                if step>=begin+hi-lo or span==current and index<lo+offset:
                    completed.append(row)
            elif self.combat_steps is not None and step>self.combat_steps[index]:
                completed.append(row)
        return completed

    def cleanup(self):
        d = self.d
        if self.active(d.store.state.story_opening['bits']) is not None:
            self.select_live()
            return []
        packets = []
        for actor, node in d.dungeon_units.items():
            if actor not in d.context['dead']:
                continue
            if node['pending_height'] is not None:
                d.terrain.cancel_height(node['pending_height']['id'])
                node['pending_height'] = None
            until = node.setdefault('story_dead_until', d.clock()+3)
            if node['visible'] and d.clock() >= until:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.select_live()
        return packets

    def poll(self, physical, wire, entry, now):
        span = self.active(self.d.store.state.story_opening['bits'])
        if span is None:
            return self.cleanup()
        _, start, stop = span
        self.groups = [self.d.rows[start+self.prefix(span):stop]]
        return super().poll(physical, wire, entry, now)

    def _spawn(self, rows, wire_z, now):
        d = self.d
        _, start, stop = self.active(d.store.state.story_opening['bits'])
        fresh = all(str(actor_id(d.instance, row['boss_id'])) not in d.context['hp']
                    for row in d.rows[start:stop])
        fresh_rows = [row for row in rows if str(actor_id(d.instance,row['boss_id'])) not in d.context['hp']]
        packets = super()._spawn(rows, wire_z, now)
        if packets and self.combat_steps is not None:
            for row in fresh_rows:
                packets.extend(d.school_spawn_cues(row))
        if packets and fresh and self.prefix(self.active(d.store.state.story_opening['bits']))==0 and start in self.cues:
            packets.append(d.school_event.cue(self.cues[start], actor_id(d.instance,d.rows[start]['boss_id'])))
        return packets

    def prepare_death(self, proposed, node):
        d = self.d
        span = self.active(d.store.state.story_opening['bits'])
        if span is None or proposed.story_opening.get('quest') != d.school_event.spec.quest:
            raise ValueError('职业波次死亡不在原战斗step')
        step, start, stop = span
        offset = self.prefix(span)
        actors = {actor_id(d.instance,row['boss_id']) for row in d.rows[start:stop]}
        allowed = {actor_id(d.instance,row['boss_id']) for row in d.rows[start+offset:stop]}
        dead = set(proposed.travel['instance']['dead'])
        killed = len(actors & dead)
        if node['actor'] not in allowed or proposed.story_opening['bits'] != step+offset+killed-1:
            raise ValueError('职业波次原step与dead计数不一致')
        proposed.story_opening['bits'] = step+offset+killed
