"""Native personalisation ownership and selection for supported items."""

import json
from dataclasses import replace
from pathlib import Path
import struct

from native_head_print import effective as effective_head_prints
from native_item_lifetime import epoch_seconds
from skill_protocol import request_body, response

SOURCE = Path(__file__).resolve().parent / 'static/mall/nanfeng_zhanlang_avatar_frame_original_source_20261119.json'
ITEM, FRAME = 45100159, 64
SYNC, SET_REQUEST, SET_RESULT = 0x70a9, 0x70ac, 0x70ad
BACKGROUND_ITEM, BACKGROUND = 45100210, 105
CHARM_BACKGROUND_ITEM, CHARM_BACKGROUND = 45100106, 7
DEFAULT_BACKGROUND = 1
BACKGROUND_SET_REQUEST, BACKGROUND_SET_RESULT = 0x70b0, 0x70b1
BACKGROUND_SECONDS = 30 * 86400
BACKGROUND_MAX_EXPIRY = 2**31 - 1
BACKGROUND_DUPLICATE = '已解锁背景：春山之鹅（30天），无法重复使用。'
BACKGROUND_NOTICE = '恭喜你获得春山之鹅（30天）名片背景'
REJECTED = -120008
DUPLICATE = '已解锁头像框装饰：南风绽浪，无法重复使用。'
NOTICE = '恭喜你获得南风绽浪头像框装饰'


def apply_gift_rule(catalog):
    source = json.loads(SOURCE.read_bytes())
    row, frame = source['item'], source['personalise_table']['row']
    if (source['schema'] != 'original-nanfeng-zhanlang-personalisation-source-v1'
            or (row['id'], row['use_num'], row['batch_max']) != (ITEM, 1, 1)
            or row['sex'] != [1, 2, 3] or row['careers'] != [-1]
            or row['condition'] != f'if LuaActorIsPersonaliseCanAdd({FRAME},0) then return true '
                                   f'else LuaSendNotice("{DUPLICATE}") return false end'
            or row['other_effect'] != f"LuaActorAddPersonaliseData({FRAME},0) LuaSendNotice('{NOTICE}')"
            or (frame['nId'], frame['nType'], frame['nMappingRules'], frame['nConditionType']) != (FRAME, 2, 0, 1)):
        raise ValueError('Invalid original avatar frame definition')
    catalog['items'][str(ITEM)] = dict(id=ITEM, name=row['name'], min_level=row['min_level'],
        max_level=row['max_level'], binding=2, cooldown_ms=round(row['cooldown']),
        script=row['other_effect'], mode='native_avatar_frame', avatar_frame=FRAME, grants=[])
    catalog['unsupported'].pop(str(ITEM), None)


def apply_background_gift_rule(catalog):
    source = json.loads(SOURCE.with_name('chunshan_goose_background_original_source_20261120.json').read_bytes())
    row, background = source['item'], source['background']['row']
    default = source['background']['default']
    if (source['schema'] != 'original-chunshan-goose-background-source-v1'
            or (row['id'], row['use_num'], row['batch_max'], source['binding']) != (BACKGROUND_ITEM, 1, 1, 2)
            or row['sex'] != [1, 2, 3] or row['careers'] != [-1]
            or row['condition'] != f'if LuaActorIsPersonaliseCanAdd({BACKGROUND},{BACKGROUND_SECONDS}) then return true '
                                   f'else LuaSendNotice("{BACKGROUND_DUPLICATE}") return false end'
            or row['other_effect'] != f"LuaActorAddPersonaliseData({BACKGROUND},{BACKGROUND_SECONDS}) LuaSendNotice('{BACKGROUND_NOTICE}')"
            or (background['nId'], background['nType'], background['nConditionType']) != (
                str(BACKGROUND), 'E_RES_PES_BACKGROUND', 'E_PES_CONDITION_TYPE_ITEM')
            or (default['nId'], default['nType'], default['nState']) != (
                str(DEFAULT_BACKGROUND), 'E_RES_PES_BACKGROUND', 'E_PES_STATE_UNLOCK')):
        raise ValueError('Invalid original business card background definition')
    catalog['items'][str(BACKGROUND_ITEM)] = dict(id=BACKGROUND_ITEM, name=row['name'], min_level=row['min_level'],
        max_level=row['max_level'], binding=source['binding'], cooldown_ms=round(row['cooldown']),
        script=row['other_effect'], mode='native_card_background', card_background=BACKGROUND, grants=[])
    catalog['unsupported'].pop(str(BACKGROUND_ITEM), None)


def unlock(state):
    from native_purchase_store import PurchaseError

    if state.avatar_frame is not None:
        raise PurchaseError(DUPLICATE)
    state.avatar_frame = 0


def validate_background(progress):
    if (type(progress) is not dict or set(progress) not in ({'expires_at', 'shown'}, {'expires_at', 'shown', 'owned'})
            or type(progress['expires_at']) is not int or not 0 <= progress['expires_at'] <= BACKGROUND_MAX_EXPIRY
            or type(progress.get('owned', [])) is not list
            or any(type(style) is not int for style in progress.get('owned', []))
            or progress.get('owned', []) not in ([], [CHARM_BACKGROUND])
            or not (progress['expires_at'] or progress.get('owned'))
            or type(progress['shown']) is not int or progress['shown'] not in (DEFAULT_BACKGROUND, BACKGROUND, *progress.get('owned', []))):
        raise ValueError('Invalid saved business card background')


def unlock_background(state, now):
    from native_purchase_store import PurchaseError

    if state.card_background and state.card_background['expires_at'] > now:
        raise PurchaseError(BACKGROUND_DUPLICATE)
    deadline = epoch_seconds(now) + BACKGROUND_SECONDS
    if deadline > BACKGROUND_MAX_EXPIRY:
        raise PurchaseError('名片背景到期时间超出原协议范围。')
    state.card_background = dict(state.card_background, expires_at=deadline, shown=DEFAULT_BACKGROUND)


def initial(state, now):
    if state.avatar_frame is None and not state.card_background:
        return []
    permanent, timed, _ = effective_head_prints(state.head_print, now)
    head_prints = (*permanent, *map(int, timed))
    # Head image, head frame, pendant, background, prints, theme, chat.
    frame = struct.pack('>4i', 1, state.avatar_frame, FRAME, 0) if state.avatar_frame is not None else bytes(8)
    background = state.card_background
    style = bytes(8)
    if background:
        owned = [(rid, 0) for rid in background.get('owned', [])]
        if background['expires_at'] > now:
            owned.append((BACKGROUND, background['expires_at']))
        shown = background['shown'] if background['shown'] in {rid for rid, _ in owned} else DEFAULT_BACKGROUND
        style = struct.pack('>2i', len(owned), shown) + b''.join(struct.pack('>2i', *row) for row in owned)
    body = bytes(8) + frame + bytes(8) + style
    body += struct.pack(f'>I{len(head_prints)}I', len(head_prints), *head_prints) + bytes(36)
    return [response(SYNC, body)]


def set_display(store, inner):
    from native_purchase_store import PurchaseError, transaction_lock

    body = request_body(SET_REQUEST, inner)
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    if len(body) != 4:
        raise ValueError('Invalid avatar frame selection body')
    choice, = struct.unpack('>i', body)
    with transaction_lock(store):
        state = store.state
        current = state.avatar_frame
        if choice not in (0, FRAME) or choice == FRAME and current is None:
            return [response(SET_RESULT, struct.pack('>ii', REJECTED, current or 0))]
        try:
            store.assert_current_save()
            if current is not None and choice != current:
                store._commit(replace(state, avatar_frame=choice))
        except (PurchaseError, OSError):
            return [response(SET_RESULT, struct.pack('>ii', REJECTED, current or 0))]
        return [response(SET_RESULT, struct.pack('>ii', 0, choice))]


def set_background(store, inner):
    from native_purchase_store import PurchaseError, transaction_lock

    body = request_body(BACKGROUND_SET_REQUEST, inner)
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    if len(body) != 4:
        raise ValueError('Invalid business card background selection body')
    choice, = struct.unpack('>i', body)
    with transaction_lock(store):
        state = store.state
        progress = state.card_background
        active = bool(progress and progress['expires_at'] > store.wall_clock())
        current = progress['shown'] if progress and (active or progress['shown'] in progress.get('owned', [])) else DEFAULT_BACKGROUND
        if choice != DEFAULT_BACKGROUND and choice not in progress.get('owned', []) and (not active or choice != BACKGROUND):
            return [response(BACKGROUND_SET_RESULT, struct.pack('>ii', REJECTED, current))]
        try:
            store.assert_current_save()
            if progress and choice != progress['shown']:
                store._commit(replace(state, card_background=dict(progress, shown=choice)))
        except (PurchaseError, OSError):
            return [response(BACKGROUND_SET_RESULT, struct.pack('>ii', REJECTED, current))]
        return [response(BACKGROUND_SET_RESULT, struct.pack('>ii', 0, choice))]
