"""渡厄快活林·影留形。留影随移动技能提交，离开后原路折返消影。"""
from native_buff_protocol import build_buff_add
from native_career_target_registry import inside_radius, point as physical_point
from native_dungeon_xingliujian_shadow import KEY, actor_id, template
from native_first_jump import CHAIN, STAGES
from native_purchase_store import copy_store_draft
from native_roll_completion import ROLLS
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn


TRACE, RADIUS = 20262022, 200
# 资料只写积影限制走位。离线三影封翻滚和第三跳，保留步行、前两跳和破定。
SLOTS = ('1', '2', '3')
LIMIT = '影留形已积三影，暂时无法翻滚或三段跳，回到任一残影2米内消影。'


def validate_traces(rows):
    if type(rows) is not dict or not rows or rows.keys() - set(SLOTS):
        raise ValueError('影留形数量或编号不符')
    for row in rows.values():
        if (type(row) is not dict or set(row) != {'origin', 'wire_z', 'away'}
                or type(row['away']) is not bool or type(row['wire_z']) is not int
                or not 0 <= row['wire_z'] < 2**24):
            raise ValueError('影留形残影存档不符')
        x, y, _, _ = physical_point(row['origin'])
        if not (0 <= x < 2**24 and 0 <= y < 2**24):
            raise ValueError('影留形位置不符')


class XingTraces:
    def __init__(self, owner):
        self.owner, self.r = owner, owner.r
        self.shown = {}

    @property
    def live(self):
        return self.owner.saved.get('traces', {})

    def reject_cast(self, skill):
        if (skill in ROLLS or skill == STAGES[-1]) and len(self.live) == len(SLOTS):
            return LIMIT

    def stage(self, draft, skill, motion, context, before, after):
        if not self.owner.boss['aggro'] or not self.owner.active():
            return
        point = context['position']
        if skill in STAGES and motion.get('first_jump_native45') and not motion.get('document_motion_blocked'):
            # 起跳点只跟随同一条已授权的连续跳。第三跳时角色可能已在空中。
            if skill == STAGES[0]:
                after['status'][CHAIN]['xing_origin'] = (point, context['wire_position'][2])
                return
            origin = before['status'][CHAIN].get('xing_origin')
            if origin is None:
                return
            if skill == STAGES[1]:
                after['status'][CHAIN]['xing_origin'] = origin
                return
            start, wire_z = origin
        elif skill in ROLLS and motion['issued_motion']:
            start, wire_z = point, context['wire_position'][2]
        else:
            return
        state = draft.travel['instance'].setdefault(KEY, dict(lessons=0, weak_until=0))
        rows = state.setdefault('traces', {})
        slot = next(k for k in SLOTS if k not in rows)
        rows[slot] = dict(origin=list(start), wire_z=wire_z, away=not inside_radius(start, point, RADIUS))

    def poll(self, point):
        rows = self.live
        if not rows and not self.shown:
            return []
        packets = []
        if point is not None:
            left, returned = [], []
            for slot, row in rows.items():
                near = inside_radius(row['origin'], point, RADIUS)
                if near and row['away']:
                    returned.append(slot)
                elif not near and not row['away']:
                    left.append(slot)
            if left or returned:
                draft = copy_store_draft(self.r.store.state)
                state = draft.travel['instance'][KEY]
                for slot in left:
                    state['traces'][slot]['away'] = True
                for slot in returned:
                    state['traces'].pop(slot)
                if not state['traces']:
                    state.pop('traces')
                packets.extend(self.r._commit(draft))
                rows = self.live
                if returned:
                    packets.extend(self.r._notice(f'影留形已消影，场上还剩{len(rows)}道残影。'))
        for slot in self.shown.keys() - rows.keys():
            packets.append(build_npc_leave(self.shown.pop(slot)))
        added = rows.keys() - self.shown.keys()
        for slot in sorted(added):
            row = rows[slot]
            x, y, _, layer = row['origin']
            actor = actor_id(self.r.instance, int(slot), TRACE)
            attrs = template(TRACE)
            npc = NpcSpawn(actor, TRACE, round(x), round(y), row['wire_z'], layer=layer, name=attrs['szName'],
                           level=int(attrs['nLevel']), hp=(int(attrs['nMAX_HP']),) * 2,
                           camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
            packets.append(build_npc_spawn(npc))
            packets.extend(build_buff_add(actor, b, actor, b, 0, run_forever=True)
                           for b in (59058, 1016, 2122, 59076))
            self.shown[slot] = actor
        if added:
            message = LIMIT if len(rows) == len(SLOTS) else f'影留形留下{len(rows)}道残影，回到原地2米内消影。'
            packets.extend(self.r._notice(message))
        return packets

    def clear(self):
        packets = [build_npc_leave(actor) for actor in self.shown.values()]
        self.shown.clear()
        return packets
