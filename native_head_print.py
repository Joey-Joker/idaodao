"""Permanent and timed head print ownership and original scene display packets."""

import json
import os
from hashlib import sha256
from dataclasses import replace
from pathlib import Path
import struct

from skill_protocol import request_body, response
from native_item_lifetime import epoch_seconds
from head_print_item_catalog import resources as item_resources

SET_REQUEST, SET_RESULT, SYNC = 0x7081, 0x7082, 0x708B
ITEM, STYLE = 1801462, 9170
RANK_STYLES = frozenset((3001, 3002, 3003, 3004, 3005))
RANK_BOARDS = (63, 158, 159)
PERMANENT_STYLES = {STYLE, *range(9266, 9271), *RANK_STYLES}
TIMED_ITEM, TIMED_STYLE = 2490570, 9001
TIMED_SECONDS = 60 * 86400
EVENT_TIMED_PRINTS = {
    2490631: (9015, 30 * 86400, '恭喜你获得温柔一刀头顶图案'),
    2491507: (9308, 30 * 86400, '恭喜你获得天祈·乙巳头顶图案'),
    1801670: (9204, 60 * 86400, '恭喜你获得惊鸿之美头顶图案（60天）'),
    1801669: (9205, 60 * 86400, '恭喜你获得绝艳之美头顶图案（60天）'),
    1801668: (9206, 60 * 86400, '恭喜你获得天衣之美头顶图案（60天）'),
}
TIMED_STYLE_SECONDS = {TIMED_STYLE: TIMED_SECONDS,
                       **{style: seconds for style, seconds, _ in EVENT_TIMED_PRINTS.values()}}
STYLE_SLOTS = {int(entry['style']['nID']):entry['slot'] for entry in item_resources()['items'].values()}
STYLE_SLOTS.setdefault(9381, 1)  # 天刀投资人 (2026-12-28 聚宝盆永久头顶边框, DISPLAY_POS_SECOND)
for _rs in RANK_STYLES:
    STYLE_SLOTS.setdefault(_rs, 2)  # 3001..3005 排行右侧头顶图案 (DISPLAY_POS_THIRD)
STYLE_DURATIONS = {}
for _entry in item_resources()['items'].values():
    STYLE_DURATIONS.setdefault(int(_entry['style']['nID']),set()).add(_entry['seconds'])
PERMANENT_STYLES.update(style for style,durations in STYLE_DURATIONS.items() if 0 in durations)
PERMANENT_STYLES.add(9381)
TIMED_STYLES = {style for style,durations in STYLE_DURATIONS.items() if 0 not in durations}
MAX_EXPIRY = 2**31 - 1
SLOTS = 3
NOTICE = '恭喜你获得四季歌头顶图案（永久）'
SOURCE = Path(__file__).resolve().parent / 'static/mall/four_seasons_head_print_source_20261119.json'
TIMED_SOURCE = SOURCE.with_name('liu_li_yan_head_print_source_20261119.json')
BLACKSTREET_SOURCE = SOURCE.parent.parent / 'gifts/original_blackstreet_head_print_20261202.json'
BLACKSTREET_SHA256 = '8525f61aa36ed385c1d1866c4e8a3140760900f03a3b2b0e5d5434a1c250dfe8'


def apply_gift_rule(catalog):
    for path, schema, item, style, seconds, kind, notice in (
        (SOURCE, 'mall-four-seasons-head-print-source-v1', ITEM, STYLE, 0, 'ITEM_FOREVER', NOTICE),
        (TIMED_SOURCE, 'mall-liu-li-yan-head-print-source-v1', TIMED_ITEM, TIMED_STYLE, TIMED_SECONDS,
         'ITEM_TIME_LIMIT', '恭喜你获得吟风·琉璃焰头顶图案'),
    ):
        source = json.loads(path.read_bytes())
        row, definition = source['item'], source['style']
        if (source['schema'] != schema
                or (row['id'], row['use_num'], row['batch_max'], source['item_binding']) != (item, 1, 1, 2)
                or row['other_effect'] != f"LuaActorAddHeadPrint({style},{seconds}) LuaSendNotice('{notice}')"
                or row['condition'] or row['sex'] != [1, 2, 3] or row['careers'] != [-1]
                or (definition['nID'], definition['enSrcType'], definition['enDisplayPos']) != (
                    str(style), 'E_HEAD_PRINT_SRC_TYPE_'+kind, 'E_HEAD_PRINT_DISPLAY_POS_FIRST')):
            raise ValueError('Invalid original head print rule')
        catalog['items'][str(item)] = dict(id=item, name=row['name'], min_level=row['min_level'],
            max_level=row['max_level'], binding=source['item_binding'], cooldown_ms=round(row['cooldown']),
            script=row['other_effect'], mode='native_head_print', head_print=style, head_print_notice=notice, grants=[])
        catalog['unsupported'].pop(str(item), None)

    root = Path(__file__).resolve().parent / 'static'
    rows = json.loads((root / 'gifts/item_gift_rows.json').read_bytes())['items']
    policies = json.loads((root / 'mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    items = json.loads((root / 'mall/item_catalog.json').read_bytes())['items']
    raw = BLACKSTREET_SOURCE.read_bytes()
    if sha256(raw).hexdigest() != BLACKSTREET_SHA256:
        raise ValueError('Original blackstreet head print resource changed')
    original = json.loads(raw)
    if rows['2490631'] != original['item'] or policies['2490631'] != original['policy']:
        raise ValueError('Original blackstreet head print item or policy changed')
    for item, (style, seconds, notice) in EVENT_TIMED_PRINTS.items():
        row = rows[str(item)]
        policy = policies[str(item)]
        item_row = items[str(item)]
        script = f"LuaActorAddHeadPrint({style},{seconds}) LuaSendNotice('{notice}')"
        if (row['other_effect'] != script or row['use_num'] != 1 or row['batch_max'] != 1
                or row['condition'] or row['other_batch_effect'] or row['client_effect']
                or row['preprocess'] or row['skill'] or row['quest'] or row['sex'] != [1, 2, 3]
                or row['careers'] != [-1] or row['gift_drop_ctrl'] or row['reward_id']
                or row['extra_type'] or row['extra_param']
                or row['use_rewards'] or row['multi_select'] or row['choose_num']
                or row['cost_item'] or row['cost_item_id'] or row['cost_item_counts']
                or item_row['kind'] != 'normal' or policy['kind'] != 'normal'
                or policy['binding'] != 2 or item_row['name'] != row['name']):
            raise ValueError('Invalid original event head print gift rule')
        catalog['items'][str(item)] = dict(id=item, name=row['name'], min_level=row['min_level'],
            max_level=row['max_level'], binding=policy['binding'], cooldown_ms=round(row['cooldown']),
            script=script, mode='native_head_print', head_print=style, head_print_notice=notice, grants=[])
        catalog['unsupported'].pop(str(item), None)

    from head_print_item_catalog import apply_rules
    apply_rules(catalog,rows,policies,items)
    act_path = Path(__file__).resolve().parent / 'static/activities_1228.json'
    if act_path.is_file():
        act_doc = json.loads(act_path.read_bytes())
        for key, hp in act_doc.get('head_prints', {}).items():
            style = int(hp['head_print'])
            STYLE_SLOTS.setdefault(style, int(hp.get('slot', 1)))
            if int(hp.get('seconds', 0)) == 0:
                PERMANENT_STYLES.add(style)
            catalog['items'][str(key)] = dict(
                id=int(hp['id']), name=hp['name'], min_level=1, max_level=255,
                binding=1, cooldown_ms=0,
                script=f"LuaActorAddHeadPrint({style},{int(hp.get('seconds', 0))}) LuaSendNotice('{hp['notice']}')",
                mode='native_head_print', head_print=style,
                head_print_seconds=int(hp.get('seconds', 0)),
                head_print_notice=hp['notice'], grants=[],
            )
            catalog['unsupported'].pop(str(key), None)


def validate(progress):
    if type(progress) is not dict or set(progress) not in ({'owned','shown'}, {'owned','shown','timed'}):
        raise ValueError('Invalid saved head print fields')
    owned, shown, timed = progress['owned'], progress['shown'], progress.get('timed', {})
    if (type(owned) is not list or any(type(n) is not int or n not in PERMANENT_STYLES for n in owned)
            or len(owned) != len(set(owned))
            or type(timed) is not dict or set(timed) - {str(style) for style in TIMED_STYLES}
            or any(type(deadline) is not int or not 0 < deadline <= MAX_EXPIRY for deadline in timed.values())
            or not (owned or timed) or type(shown) is not list or len(shown) != SLOTS
            or any(type(n) is not int for n in owned + shown)
            or any(style and (style not in {*owned,*map(int,timed)} or STYLE_SLOTS[style]!=slot)
                   for slot,style in enumerate(shown))):
        raise ValueError('Invalid saved head print ownership or display')


def unlock(state, style, now, *, seconds=None):
    from native_purchase_store import PurchaseError

    owned, timed, shown = effective(state.head_print, now)
    if seconds is None:
        seconds = 0 if style in PERMANENT_STYLES else TIMED_STYLE_SECONDS[style]
    if seconds == 0 and style in PERMANENT_STYLES and style not in owned:
        owned = sorted([*owned, style])
    elif style in TIMED_STYLES and seconds in STYLE_DURATIONS[style]:
        deadline = max(epoch_seconds(now), timed.get(str(style), 0)) + seconds
        if deadline > MAX_EXPIRY:
            raise PurchaseError('头顶图案到期时间超出原协议范围。')
        timed = dict(timed)
        timed[str(style)] = deadline
    else:
        raise PurchaseError('头顶图案已解锁或与道具不匹配。')
    state.head_print = dict(owned=owned, shown=shown)
    if timed:
        state.head_print['timed'] = timed


def timed_deadline(state):
    return state.head_print.get('timed', {}).get(str(TIMED_STYLE), 0)


def effective(progress, now):
    owned = progress.get('owned', [])
    timed = {style:deadline for style,deadline in progress.get('timed', {}).items() if deadline > now}
    available = {0,*owned,*map(int,timed)}
    shown = [style if style in available and (not style or STYLE_SLOTS[style]==slot) else 0
             for slot,style in enumerate(progress.get('shown', [0]*SLOTS))]
    return owned, timed, shown


def show_body(shown):
    return struct.pack('>iiii', SLOTS, *shown)


def actor_update(actor, shown):
    """0xDA3 属性 50 (0x32 -> 0xb54291)：同步角色 3D 头顶名牌的左/边框/右头顶图案。"""
    return response(0xDA3, struct.pack('>QBBB', actor, 1, 0, 50) + show_body(shown))


def initial(state, now):
    if not state.head_print:
        return []
    owned,timed,shown = effective(state.head_print, now)
    permanent_body = struct.pack(f'>i{len(owned)}i', len(owned), *owned)
    timed_body = struct.pack('>i', len(timed)) + b''.join(struct.pack('>ii', int(style), deadline)
                                                        for style,deadline in timed.items())
    return [response(SYNC, permanent_body + timed_body + show_body(shown))]


def set_display(store, inner):
    from native_purchase_store import PurchaseError, transaction_lock

    body = request_body(SET_REQUEST, inner)
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    if len(body) != 8:
        raise ValueError('Invalid head print display request body')
    slot, style = struct.unpack('>ii', body)
    live = os.environ.get('TD_FAST_MOVEMENT') == '1'
    with transaction_lock(store):
        state = store.state
        progress = state.head_print
        owned,timed,shown = effective(progress, store.wall_clock())
        error = -120008
        rank_allowed = live and style in RANK_STYLES and slot == STYLE_SLOTS[style]
        if (style == 0 and 0 <= slot < SLOTS) or (
                style in STYLE_SLOTS and slot == STYLE_SLOTS[style] and (style in owned or str(style) in timed or rank_allowed)):
            try:
                store.assert_current_save()
                updated = list(shown)
                updated[slot] = style
                new_owned = list(owned)
                if rank_allowed and style not in new_owned:
                    new_owned = sorted([*new_owned, style])
                if progress or new_owned:
                    new_progress = dict(progress or {'owned': [], 'shown': [0] * SLOTS}, owned=new_owned, shown=updated)
                    if timed and 'timed' not in new_progress:
                        new_progress['timed'] = dict(timed)
                    if new_progress != progress:
                        store._commit(replace(state, head_print=new_progress))
                shown = updated
                error = 0
            except (PurchaseError, OSError):
                return [response(SET_RESULT, struct.pack('>i', error) + show_body(shown))]
        packets = [response(SET_RESULT, struct.pack('>i', error) + show_body(shown))]
        if error == 0 and live:
            packets.append(actor_update(store.actor, shown))
        return packets
