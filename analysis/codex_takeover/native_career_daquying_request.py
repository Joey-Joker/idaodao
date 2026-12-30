"""Route original follow-up IDs through their paid roots."""
from contextvars import ContextVar
from hashlib import sha256

from native_zhenwu_fusion import POJUN, POJUN_SECOND_SKILL, QISHA, QISHA_SECOND_SKILL, SECOND
from native_player_combat_skills import SHANGSHAN
from native_taibai_mechanics import WUHEN, WUHEN_SECOND
from skill_protocol import decode_cast_request
from skill_support import build_cast_failure


SHOUZHONG = 18109501
SHOUZHONG_SECOND = 18109901
SHANGSHAN_PURSUIT = 18110201
ROOT_BY_SECOND = {QISHA_SECOND_SKILL: QISHA, POJUN_SECOND_SKILL: POJUN,
                  SHOUZHONG_SECOND: SHOUZHONG, SHANGSHAN_PURSUIT: SHANGSHAN, WUHEN_SECOND: WUHEN}
# Fixed categories from the original second rows. The Entry may retain only the root.
SECOND_CATEGORIES = {QISHA_SECOND_SKILL:(2,0,0,0), POJUN_SECOND_SKILL:(2,0,0,0),
                     SHOUZHONG_SECOND:(9,0,0,11), SHANGSHAN_PURSUIT:(2,0,0,0), WUHEN_SECOND:(0,52,0,0)}
EVENT_PREFIX = {SHOUZHONG: 'shouzhong', SHANGSHAN: 'shangshan', WUHEN: 'wuhen'}
_request = ContextVar('daquying_second_request', default=None)


def _window(entry, scope, root):
    if root == WUHEN:
        from native_taibai_current_source import wuhen_recast_window
        return wuhen_recast_window(entry,scope)
    if root == SHANGSHAN:
        from native_career_counter_owner import pursuit_source
        from native_zhenwu_visual_resources import SHANGSHAN_TAG_BUFF
        lease = pursuit_source(entry._career_cast_owner, entry, scope)
        tag = entry.state['buffs'].get(str(entry.actor), {}).get(str(SHANGSHAN_TAG_BUFF))
        if (lease and tag and tag['until'] > entry.clock()
            and (tag['source'],tag.get('career_effect_scope'),tag.get('shangshan_event'))
                == (entry.actor,scope,lease['original_incoming_event'])):
            return dict(cast_key=lease['original_incoming_event'])
        return None
    statuses = entry.state['career_semantics']['0']['statuses']
    if root != SHOUZHONG:
        row = statuses.get(SECOND)
        return row if row and row['root'] == root else None
    row = statuses.get('shouzhong_array')
    if not row or row['source'] != root:
        return None
    from native_zhenwu_visual_resources import SHOUZHONG_CHARGE_BUFF
    aura = entry.state['buffs'].get(str(entry.actor), {}).get(str(SHOUZHONG_CHARGE_BUFF))
    if (not aura or aura['until'] <= entry.clock()
        or (aura['source'], aura['group'], aura.get('career_effect_scope'), aura.get('shouzhong_cast'))
            != (entry.actor, SHOUZHONG_CHARGE_BUFF, scope, row['cast_key'])):
        return None
    source, generation, flow = map(int, row['cast_key'].split(':'))
    cast = entry._career_cast_owner.casts.get((source, flow))
    if (source != root or not cast or cast['charged'] is not True or cast['entry_controller'] != id(entry)
        or cast['entry_generation'] != generation):
        return None
    bound = cast['entry_scope']
    if (bound['actor'], bound['map_id'], bound['scene'], bound['instance']) == scope:
        return row
    return None


def dispatch(coordinator, mid, raw, normal):
    if mid != 0x172 or len(raw) < 36:
        return normal(mid, raw)
    clicked = int.from_bytes(raw[32:36], 'big')
    if clicked == 11118501:
        from native_conglong_description_source import dispatch_xuan_stab
        return dispatch_xuan_stab(coordinator, mid, raw, normal)
    root = ROOT_BY_SECOND.get(clicked)
    if root is None:
        from native_zhenwu_shouzhong_swords import dispatch as dispatch_shouzhong_swords
        return dispatch_shouzhong_swords(coordinator, mid, raw, normal)

    request = decode_cast_request(raw)
    flow = request['request_flow']
    entry = coordinator.active[0].entry_skills if coordinator.active else None
    if (entry is None or coordinator.profile is not entry.profile or entry.profile['id'] != (1 if root==WUHEN else 0)
        or int.from_bytes(raw[16:24], 'big') != entry.actor
        or (root in (QISHA, POJUN) and entry.profile.get('_fusion', {}).get('target') != root)
        or not coordinator.scene_ready):
        return [build_cast_failure(clicked, flow)]
    # A public battlefield has an instance ID for PvP, while its combat owner uses a public Entry scope.
    scope = entry.scope
    if scope is None or scope[:3] != (entry.actor, coordinator.npcs.map_id, coordinator.npcs.scene):
        return [build_cast_failure(clicked, flow)]
    if (root, flow) in entry.seen:
        return []
    from native_career_sequence import allows_recast
    if not allows_recast(entry, scope, root):
        return [build_cast_failure(clicked, flow)]

    window = _window(entry, scope, root)
    if window is None:
        return [build_cast_failure(clicked, flow)]
    token = _request.set((entry, scope, root, flow, clicked, window['cast_key']))
    try:
        # Preserve the native sequence, target union, actor, facing and flow.
        packets = normal(mid, raw[:32] + root.to_bytes(4, 'big') + raw[36:])
    finally:
        _request.reset(token)
    event = EVENT_PREFIX.get(root, 'daquying') + '_second_request_routed'
    entry.emit(event, spell=clicked, root=root, flow=flow,
        source_cast=window['cast_key'], request_sha256=sha256(raw).hexdigest())
    if packets is None:
        return None
    return [packet[:12] + clicked.to_bytes(4, 'big') + packet[16:]
            if len(packet) == 22 and int.from_bytes(packet[4:8], 'big') == 0x17d
            and int.from_bytes(packet[12:16], 'big') == root and int.from_bytes(packet[16:18], 'big') == flow
            else packet for packet in packets]


def routed_second(entry,scope,spell,flow):
    bound=_request.get()
    if bound is not None and bound[:4]==(entry,scope,spell,flow):
        return bound[4]
    return None


def outgoing_second(entry,scope,spell,flow):
    clicked=routed_second(entry,scope,spell,flow)
    if clicked is not None:return clicked
    # The retained root-button alias must have the same owned charging window.
    if spell==SHOUZHONG:
        from native_career_sequence import allows_recast
        if allows_recast(entry,scope,spell) and _window(entry,scope,spell) is not None:
            return SHOUZHONG_SECOND
    return None


def fixed_categories(entry,scope,spell,flow):
    clicked=routed_second(entry,scope,spell,flow)
    if clicked is not None:
        return SECOND_CATEGORIES[clicked]
    from native_shenbing_advanced import entry_categories
    return entry_categories(entry.row(spell),fixed=True)


def outgoing_skill_attributes(entry,scope,row,flow):
    from native_first_jump import FIRST
    from native_roll_completion import ROLLS
    from native_shenbing_advanced import entry_categories

    spell=row['id']
    second=outgoing_second(entry,scope,spell,flow)
    if second is not None:
        fixed=SECOND_CATEGORIES[second]
        return second,fixed,fixed
    fixed=entry_categories(row,fixed=True)
    categories=entry_categories(row)
    from native_player_combat_heguang import HEGUANG,ORIGINAL_ROOT,routed
    if spell==HEGUANG and routed(entry,scope,flow):return ORIGINAL_ROOT,(2,0,0,0),(2,31,49)
    from native_player_combat_weiming import WEIMING,ORIGINAL_ROOT as ORIGINAL_WEIMING,routed as weiming_routed
    if spell==WEIMING and weiming_routed(entry,scope,flow):return ORIGINAL_WEIMING,fixed,categories
    # The original QG rows carry Category 39 in the omitted category vector.
    if (spell==FIRST or spell in ROLLS) and 39 not in categories:
        categories+=39,
    return row['group_at8'],fixed,categories


def ack_skill(entry, prepared):
    bound = _request.get()
    if bound is None:
        return None
    controller, scope, root, flow, clicked, cast_key = bound
    if controller is not entry or (prepared.plan['spell'], prepared.plan['flow']) != (root, flow):
        return None
    error = EVENT_PREFIX.get(root, 'daquying') + '_original_second_window_changed'
    if not prepared.recast or prepared.scope != scope:
        raise ValueError(error)
    window = _window(entry, scope, root)
    if window is None or window['cast_key'] != cast_key:
        raise ValueError(error)
    return clicked
