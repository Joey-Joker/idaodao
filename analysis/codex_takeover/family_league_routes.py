"""天火岛指挥官路线技能和夺取前的阵营指令。"""
import json

from cooldown_protocol import CooldownRow, build_cooldown_instance
from family_league import EVENT, ROUND_WINDOWS, pvp_identity
from family_league_schedule import _write
from fashion_skill_protocol import build_skill_change
from intro_protocol import build_generic_event
from skill_protocol import build_cast_visual_probe
from skill_support import build_cast_failure


UPPER, MIDDLE, LOWER = 903150, 903151, 903152
COMMANDS = (UPPER, MIDDLE, LOWER)
COOLDOWN_MS = 30000
NOTICES = {UPPER: (737382, 737391), MIDDLE: (737403, 737412), LOWER: (737424, 737433)}

# ResSeqPathPointTable 164838487/256542290, sorted by PathIndex.
FLANKS = {
    ('505', UPPER): ((84417, 84543, 27162), (80629, 87966, 27429), (80699, 96407, 28615),
                     (81370, 106525, 29519), (83471, 116926, 30262), (92483, 123391, 30170),
                     (99720, 124031, 29383), (108090, 123901, 28759), (116756, 123734, 27347)),
    ('505', LOWER): ((84417, 84543, 27162), (88679, 80939, 27171), (98152, 80937, 27769),
                     (108951, 81111, 27272), (118269, 82378, 27197), (123959, 90973, 27173),
                     (124413, 99930, 27805), (124358, 110109, 27662), (123789, 116663, 27169)),
    ('506', UPPER): ((120365, 120264, 27178), (116628, 123541, 27370), (107879, 123680, 28787),
                     (99536, 123604, 29434), (92450, 123493, 30169), (83438, 117028, 30269),
                     (80861, 106700, 29553), (80501, 96623, 28656), (80479, 87791, 27385)),
    ('506', LOWER): ((120365, 120264, 27178), (123555, 116655, 27170), (123642, 110048, 27564),
                     (123676, 99373, 27723), (123814, 91160, 27175), (118294, 82310, 27202),
                     (108907, 81148, 27277), (97904, 80231, 27770), (88513, 80612, 27170)),
}


def load(path, week, round_no):
    try:
        choices = json.loads(path.read_bytes())
    except FileNotFoundError:
        return {}
    _, _, start, end, _ = ROUND_WINDOWS[round_no - 1]
    active = {str(skill) for skill in COMMANDS}
    if type(choices) is not dict or not choices.keys() <= {'1', '2'}:
        raise ValueError('无效的破城之影阵营指令存档。')
    for row in choices.values():
        if (type(row) is not dict or row.keys() != {'skill', 'casts'} or type(row['skill']) is not int
                or row['skill'] not in COMMANDS or type(row['casts']) is not dict
                or not {str(row['skill'])} <= row['casts'].keys() <= active
                or any(type(t) is not int or not (week+start)*1000 <= t < (week+end)*1000
                       for t in row['casts'].values())):
            raise ValueError('无效的破城之影路线或施法时间。')
    return choices


class LaneCommands:
    def __init__(self, world, context):
        self.world = world
        self.path = world.c.social.root / f"offline_league_routes_{context['id']}.json"
        self.week = context['created']
        self.round_no = context['league_match'].get('round', 1)
        self.choices = {}
        self.locked = False
        self.learned = False
        self.seen = None
        self.requests = set()

    def refresh(self, captured):
        if not self.locked:
            self.choices = load(self.path, self.week, self.round_no)
            self.locked = bool(captured)

    def lane(self, side):
        row = self.choices.get(str(side))
        return row['skill'] if row else MIDDLE

    def _commander(self, match):
        if match is None:
            return False
        social = self.world.c.social
        family = social.family_for(social.actor)
        return family is not None and family['id'] == match.guild and social.actor in family['commanders']

    def project(self, match, now_ms):
        enabled = not self.locked and self._commander(match)
        packets = []
        if enabled != self.learned:
            self.learned = enabled
            packets.extend(build_skill_change(skill, forget=not enabled, source_type=1) for skill in COMMANDS)
            row = self.choices.get(str(self.world.league_side))
            if enabled and row:
                timers = [CooldownRow(1, int(skill), timestamp+COOLDOWN_MS-now_ms, COOLDOWN_MS)
                          for skill, timestamp in row['casts'].items() if now_ms < timestamp+COOLDOWN_MS]
                if timers:
                    packets.append(build_cooldown_instance(timers))
        if match is not None:
            row = self.choices.get(str(match.side))
            if row:
                skill = row['skill']
                token = skill, row['casts'][str(skill)]
                if token != self.seen:
                    self.seen = token
                    packets.append(build_generic_event(1, EVENT, NOTICES[skill][match.side-1]))
        return packets

    def request(self, req):
        from family_league_siege import NEUTRAL

        world = self.world
        skill, flow = req['spell_id'], req['request_flow']
        if (skill, flow) in self.requests:
            return []
        failure = [build_cast_failure(skill, flow)]
        with world.c.social.lock:
            match = pvp_identity(world, verify_result=True)
            if not self._commander(match) or not world.store.state.powers[0][0]:
                return failure
            _, damage, _ = world.c.social.league_battle(match.instance)
            self.refresh(damage.get(NEUTRAL, (0, 0, 0))[2])
            if self.locked:
                return failure
            now_ms = int(world.store.wall_clock()*1000)
            side = str(match.side)
            casts = self.choices.get(side, {}).get('casts', {})
            if now_ms < casts.get(str(skill), 0) + COOLDOWN_MS:
                return failure
            update = {**self.choices, side: dict(skill=skill, casts={**casts, str(skill): now_ms})}
            try:
                _write(self.path, update)
            except OSError as error:
                world.emit('family_league_route_save_failed', instance=match.instance, reason=str(error))
                return failure
            self.choices = update
            self.requests.add((skill, flow))
            return [build_cast_visual_probe(skill, world.mall.actor, flow, routine=0x101),
                    build_cooldown_instance([CooldownRow(1, skill, COOLDOWN_MS, COOLDOWN_MS)]),
                    *self.project(match, now_ms)]
