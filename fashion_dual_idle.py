"""双人待机栏及并蒂的原动作链。"""
import copy
import math
import struct

from skill_protocol import request_body, response

ZHUOXIN, YONGHUAI, XINTIAN = 332000150, 332000151, 332000152
ROUTERS = {ZHUOXIN: 332000050, YONGHUAI: 332000132, XINTIAN: 332000140}
BRANCHES = {ROUTERS[ZHUOXIN]: frozenset(range(332000051, 332000060)),
            ROUTERS[YONGHUAI]: frozenset(range(332000133, 332000136)),
            ROUTERS[XINTIAN]: frozenset(range(332000141, 332000147))}
# IdleActionSIdleMapClientTable.mSIdleLogicSkill
SKILLS = frozenset(ROUTERS)
CHILDREN = frozenset(ROUTERS.values()).union(*BRANCHES.values())
CYLINDERS = {ROUTERS[ZHUOXIN]: ('240', '200', '0.2', '0'),
             ROUTERS[XINTIAN]: ('150', '500', '0.2', '0')}
GCD_GROUP = 83
COOLDOWN_MS, GCD_MS = 300000, 120000
SET, RESULT, SYNC = 0x6e30, 0x6e31, 0x6e32
QUERY, QUERY_RESULT = 0x6e2e, 0x6e2f
MAX_SLOTS = 3


def validate(slots):
    if (type(slots) is not list or len(slots) > MAX_SLOTS
            or any(type(skill) is not int or skill not in SKILLS | {0} for skill in slots)):
        raise ValueError('双人待机动作栏数据无效')


def sync(store, actor):
    slots = store.state.skill_books.get('dual_idle', [])
    return response(SYNC, struct.pack('>QI', actor, len(slots)) + struct.pack(f'>{len(slots)}I', *slots))


def query(store, actor, packet):
    if len(packet) < 28 or int.from_bytes(packet[16:24], 'big') != actor:
        return []
    try:
        if len(request_body(QUERY, packet)) != 4:
            raise ValueError('双人待机动作栏查询长度无效')
    except ValueError:
        return [response(QUERY_RESULT, struct.pack('>iI', -1, 0))]
    slots = store.state.skill_books.get('dual_idle', [])
    return [response(QUERY_RESULT, struct.pack(f'>iI{len(slots)}I', 0, len(slots), *slots))]


def set_slots(store, actor, packet):
    from literal_skill_books import unlocked
    from native_purchase_store import transaction_lock

    if len(packet) < 28 or int.from_bytes(packet[16:24], 'big') != actor:
        return []
    result = 0
    try:
        body = request_body(SET, packet)
        if len(body) < 4:
            raise ValueError('双人待机动作栏缺少数量')
        count, = struct.unpack_from('>I', body)
        if count > MAX_SLOTS or len(body) != 4 + count * 4:
            raise ValueError('双人待机动作栏数量无效')
        slots = list(struct.unpack_from(f'>{count}I', body, 4))
        validate(slots)
        with transaction_lock(store):
            store.assert_current_save()
            if set(slots) - {0} - set(unlocked(store.state.skill_books)):
                raise ValueError('双人待机动作尚未学会')
            if slots != store.state.skill_books.get('dual_idle', []):
                draft = copy.deepcopy(store.state)
                draft.skill_books['dual_idle'] = slots
                store._commit(draft)
    except (ValueError, OSError):
        result = -1
    return [response(RESULT, struct.pack('>i', result)), sync(store, actor)]


def sync_cooldowns(summons, actor, learned):
    from cooldown_protocol import CooldownRow, build_cooldown_instance
    from native_skill_cooldowns import binding, build_skill_cooldown

    now = summons.clock()
    packets = []
    for skill in sorted(SKILLS.intersection(learned)):
        remaining = math.ceil((summons.cooldowns.get((actor, skill), 0) - now) * 1000)
        if remaining > 0:
            packets.append(build_skill_cooldown(binding(skill), remaining_ms=min(remaining, COOLDOWN_MS)))
    remaining = math.ceil((summons.cooldowns.get((actor, GCD_GROUP), 0) - now) * 1000)
    if remaining > 0:
        packets.append(build_cooldown_instance([CooldownRow(0, GCD_GROUP, min(remaining, GCD_MS), GCD_MS)]))
    return packets


def row(skill):
    from literal_skill_books import material

    # Original SkillLogical_TongXin, including the native category vectors.
    definitions = material()['rows']
    if skill in (YONGHUAI, ROUTERS[YONGHUAI]):
        categories = [175, 252, 273]
    elif skill in BRANCHES[ROUTERS[YONGHUAI]]:
        categories = [175]
    elif skill in BRANCHES[ROUTERS[ZHUOXIN]]:
        categories = [175, 59]
    else:
        categories = [175, 59, 252]
    return dict(definitions[skill], additional_categories=categories, literal_book_source=True)


def route(entry, root, state, context, *, position):
    from fashion_youyu_effects import _check_cast, _check_range
    from native_entry_skills import args

    def selected(action, allowed):
        casts = [args(operation)
                 for callback in ('PreCastFunc', 'LogicFunc')
                 for frame in action['functions'][callback]['frames']
                 if entry.condition(frame['conditions'], state, context)
                 for operation in frame['operations'] if operation['operation_name'] == 'CastSkill']
        if not casts:
            return None
        if (len(casts) != 1 or casts[0][:2] != ['EventSource', 'EventTarget']
                or casts[0][3:] != ['0', '0'] or int(casts[0][2]) not in allowed):
            raise ValueError('并蒂原表演分支无效')
        return int(casts[0][2])

    root_skill = root['id']
    _check_range(entry, root, context)
    _check_cast(entry, root, state, context, position=position)
    dispatcher = selected(root, {ROUTERS[root_skill]})
    if dispatcher is None:
        raise ValueError('当前没有可参与并蒂动作的角色')
    lead = row(dispatcher)
    _check_range(entry, lead, context)
    override = _check_cast(entry, lead, state, context, position=position)
    child = selected(lead, BRANCHES[dispatcher])
    if child is None:
        if dispatcher != ROUTERS[YONGHUAI] or override not in (332000136, 332000137, 332000138):
            raise ValueError('并蒂原体型分支无效')
        return (root, lead), override
    if override is not None:
        raise ValueError('并蒂原表现不能同时派发两种体型分支')
    final = row(child)
    _check_range(entry, final, context)
    _check_cast(entry, final, state, context, position=position)
    return (root, lead, final), None
