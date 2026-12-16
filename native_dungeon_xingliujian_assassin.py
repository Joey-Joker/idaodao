"""星流剑9%杀手限时。处决和首领回至29%共用角色存档提交。"""
import copy

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_failure import commit, prepare
from native_dungeon_packets import build_npc_stop, build_unit_powers
from native_dungeon_units import position, request_target
from native_dungeon_xingliujian_shadow import (COUNTDOWN, EAGLE, KEY, RAIN_COUNT, THRESHOLDS, TRACKING,
                                              actor_id, template)
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import decode_cast_request
from skill_support import build_cast_failure


ASSASSIN, STRIKE = 20262003, 20262059
GATE, RECOVER, DEADLINE_MS = 9, 29, 10000


def validate_assassin(state):
    if 'assassin_retry' in state:
        if (state['assassin_retry'] is not True or 'assassin' in state or state.get('rain') != RAIN_COUNT
                or state.get('shadow') != dict(tier=len(THRESHOLDS) - 1, round=None)):
            raise ValueError('杀手处决后的首领阶段不符')
    if 'assassin' in state:
        a = state['assassin']
        if (state.get('shadow') != dict(tier=len(THRESHOLDS), round=None)
                or type(a) is not dict or set(a) != {'due', 'tracked'}
                or type(a['due']) is not int or a['due'] < DEADLINE_MS or type(a['tracked']) is not bool
                or 'meteor' in state):
            raise ValueError('杀手期限或追踪鹰状态不符')


def stage_assassin(context, hp, now):
    state = context.get(KEY)
    if (state is not None and state.get('shadow') == dict(tier=len(THRESHOLDS), round=None)
            and 'assassin' not in state and 0 < hp[0] <= hp[1] * GATE // 100):
        state.pop('meteor', None)
        state['assassin'] = dict(due=now + DEADLINE_MS, tracked=False)


class XingAssassin:
    def __init__(self, owner):
        self.owner, self.r, self.boss = owner, owner.r, owner.boss
        self.player = self.r.mall.actor
        self.actor = actor_id(self.r.instance, len(THRESHOLDS), ASSASSIN)
        self.offered = self.shown = self.tracked = False

    @property
    def live(self):
        return self.owner.saved.get('assassin')

    def floor(self, hp):
        if self.live is None:
            return min(hp[0], hp[1] * GATE // 100)
        return hp[0] if self.owner.wall_ms() >= self.live['due'] else 0

    def reveal(self):
        self.shown = True
        attrs = template(ASSASSIN)
        wire = self.boss['spawn_wire']
        npc = NpcSpawn(self.actor, ASSASSIN, *wire[:3], layer=wire[3], name=attrs['szName'],
                       level=int(attrs['nLevel']), hp=(int(attrs['nMAX_HP']),) * 2,
                       camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
        return [build_npc_spawn(npc), *(build_buff_add(self.actor, k, self.actor, k, 0, run_forever=True)
                                       for k in (2170, 59010))]

    def request(self, inner, flow):
        fail = [build_cast_failure(EAGLE, flow)]
        left = self.live['due'] - self.owner.wall_ms()
        if (int.from_bytes(inner[16:24], 'big') != self.player or not self.owner.active()
                or not self.offered or left <= 0):
            return fail
        if self.live['tracked']:
            return []
        try:
            req = decode_cast_request(inner)
        except ValueError:
            return fail
        entry = self.r.c.active[0].entry_skills
        if (req['target_type'] not in (0, 1, 3, 5, 6)
                or request_target(dict(req, selected_target_id=0)) not in (0, self.player)
                or entry is not None and entry.controlled(self.player) or self.r._sample() is None):
            return fail
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance'][KEY]['assassin']['tracked'] = True
        packets = self.r._commit(draft)
        return packets + [self.owner.shadow.cast(EAGLE, self.player, flow=flow)] + self.track(left)

    def track(self, left):
        self.tracked = True
        return self.reveal() + [build_buff_add(self.player, TRACKING, self.player, TRACKING, left),
                                *self.r._notice('鹰蔷决已探出场中杀手，限时内击败星流剑！')]

    def poll(self, now):
        left = self.live['due'] - now
        if left <= 0:
            return self.timeout()
        if self.offered:
            return []
        self.offered = True
        b = self.boss
        self.r._cancel_walk_query()
        b['physical'], b['wire'] = position(b, self.r.clock())
        b['step'] = None
        packets = self.r._interrupt_boss_stage(b, self.r.clock()) + self.owner.meteor.clear()
        packets += [build_npc_stop(b['actor'], b['wire'], b['owned_facing_radians']),
                    build_buff_add(self.player, COUNTDOWN, b['actor'], COUNTDOWN, left),
                    build_skill_change(EAGLE, forget=False, source_type=1)]
        if self.live['tracked']:
            return packets + self.track(left)
        return packets + self.r._notice(f'杀手将在{(left + 999) // 1000}秒后出手，放鹰探查，尽快击败星流剑！')

    def timeout(self):
        receipt = f"xing-assassin:{self.r.instance}:{self.live['due']}"
        maximum = self.boss['hp'][1]
        hp = maximum * RECOVER // 100, maximum

        def recover(draft):
            ctx = draft.travel['instance']
            ctx['hp'][str(self.boss['actor'])] = list(hp)
            ctx[KEY] = dict(lessons=2, weak_until=0, rain=RAIN_COUNT, assassin_retry=True,
                            shadow=dict(tier=len(THRESHOLDS) - 1, round=None))

        proposal = prepare(self.r, self.owner, receipt, '杀手出手，星流剑气血恢复至29%', stage=recover)
        packets = commit(proposal)
        self.boss['hp'] = hp
        attack = [] if self.shown else self.reveal()
        attack += [self.owner.shadow.cast(STRIKE, self.actor), build_unit_powers(self.boss['actor'], hp=hp)]
        return attack + packets + self.owner.cleanup()

    def clear(self):
        packets = []
        if self.offered:
            packets += [build_skill_change(EAGLE, forget=True, source_type=1),
                        build_buff_remove(self.player, COUNTDOWN, COUNTDOWN)]
        if self.shown:
            packets.append(build_npc_leave(self.actor))
            if self.tracked:
                packets.append(build_buff_remove(self.player, TRACKING, TRACKING))
        self.offered = self.shown = self.tracked = False
        return packets
