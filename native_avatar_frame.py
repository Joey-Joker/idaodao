"""Native personalisation ownership and selection for supported items."""

import json
import re
from dataclasses import replace
from functools import cache
from pathlib import Path
import struct

from native_head_print import effective as effective_head_prints
from native_item_lifetime import epoch_seconds
from skill_protocol import request_body, response

SOURCE = Path(__file__).resolve().parent / 'static/mall/nanfeng_zhanlang_avatar_frame_original_source_20261119.json'
STATIC = Path(__file__).resolve().parent / 'static'
HEAD_IMAGE_GIFT_ROWS = STATIC / 'gifts/item_gift_rows.json'
HEAD_IMAGE_CATALOG = STATIC / 'mall/item_catalog.json'
HEAD_IMAGE_POLICIES = STATIC / 'mall/general_item_resources_20261112/all_item_policies_39654.json'
HEAD_EFFECT = re.compile(r"^LuaActorAddPersonaliseData\((\d+),(\d+)\) LuaSendNotice\('([^']*)'\)$")
HEAD_CONDITION = re.compile(r'^if LuaActorIsPersonaliseCanAdd\((\d+),(\d+)\) then return true\s*else LuaSendNotice\("([^"]*)"\) return false end$')
ITEM, FRAME = 45100159, 64
SYNC, SET_REQUEST, SET_RESULT = 0x70a9, 0x70ac, 0x70ad
HEAD_IMAGE_SET_REQUEST, HEAD_IMAGE_SET_RESULT = 0x70aa, 0x70ab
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


@cache
def head_image_rules():
    rows = json.loads(HEAD_IMAGE_GIFT_ROWS.read_bytes())['items']
    items = json.loads(HEAD_IMAGE_CATALOG.read_bytes())['items']
    policies = json.loads(HEAD_IMAGE_POLICIES.read_bytes())
    rules = {}
    for key, row in rows.items():
        match = HEAD_EFFECT.fullmatch(row['other_effect'])
        if match is None:
            continue
        image_id, seconds, notice = int(match[1]), int(match[2]), match[3]
        if '头像框' in notice or '头像' not in notice:
            continue
        condition = HEAD_CONDITION.fullmatch(row['condition'])
        item = items.get(key)
        policy = policies.get(key)
        if (condition is None or (int(condition[1]), int(condition[2])) != (image_id, seconds)
                or not ('头像' in condition[3] and '头像框' not in condition[3])
                or (row['use_num'], row['batch_max']) != (1, 1)
                or row['sex'] != [1, 2, 3] or row['careers'] != [-1]
                or row['other_batch_effect'] or row['client_effect']
                or any(row[name] for name in ('preprocess', 'skill', 'quest', 'gift_drop_ctrl',
                         'reward_id', 'extra_type', 'extra_param', 'multi_select', 'choose_num',
                         'cost_item', 'cost_item_id'))
                or row['use_rewards'] or row['cost_item_counts']
                or item is None or policy is None
                or (item['kind'], policy['kind'], item['name'], policy['name'], policy['binding'])
                   != ('normal', 'normal', row['name'], row['name'], 2)):
            raise ValueError('Invalid original head image gift rule: ' + key)
        rules[int(key)] = dict(id=int(key), name=row['name'], min_level=row['min_level'],
            max_level=row['max_level'], binding=2, cooldown_ms=round(row['cooldown']),
            script=row['other_effect'], mode='native_head_image', head_image=image_id,
            head_image_seconds=seconds, head_image_notice=notice,
            head_image_duplicate=condition[3], grants=[])
    if not rules:
        raise ValueError('Original head image gift rules are missing')
    return rules


def apply_head_image_gift_rules(catalog):
    for item_id, rule in head_image_rules().items():
        catalog['items'][str(item_id)] = dict(rule, grants=list(rule['grants']))
        catalog['unsupported'].pop(str(item_id), None)


def head_image_ids():
    return frozenset(rule['head_image'] for rule in head_image_rules().values())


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


def validate_head_images(progress):
    if type(progress) is not dict or not progress:
        raise ValueError('Invalid saved head images')
    keys = set(progress)
    timed = progress.get('timed', {})
    if keys not in ({'owned', 'shown'}, {'owned', 'shown', 'timed'}) or type(timed) is not dict:
        raise ValueError('Invalid saved head images')
    owned, shown = progress['owned'], progress['shown']
    known = head_image_ids()
    if (type(owned) is not list or any(type(image) is not int or image not in known for image in owned)
            or len(owned) != len(set(owned))
            or any(type(key) is not str or not key.isascii() or not key.isdecimal()
                   or str(int(key)) != key or int(key) not in known for key in timed)
            or any(type(deadline) is not int or not 0 < deadline <= BACKGROUND_MAX_EXPIRY
                   for deadline in timed.values())
            or set(owned) & {int(key) for key in timed}
            or not (owned or timed)
            or type(shown) is not int
            or shown not in {0, *owned, *[int(key) for key in timed]}):
        raise ValueError('Invalid saved head images')


def effective_head_images(progress, now):
    owned = sorted(progress.get('owned', []))
    timed = {int(key): deadline for key, deadline in
             sorted(progress.get('timed', {}).items(), key=lambda item: int(item[0]))
             if deadline > now}
    available = {0, *owned, *timed}
    shown = progress.get('shown', 0)
    return owned, timed, shown if shown in available else 0


def unlock_head_image(state, image_id, seconds, now, duplicate):
    from native_purchase_store import PurchaseError

    if type(image_id) is not int or image_id not in head_image_ids() or type(seconds) is not int or seconds < 0:
        raise PurchaseError('头像道具与原始配置不匹配。')
    progress = state.head_images or {}
    owned = list(progress.get('owned', []))
    timed = dict(progress.get('timed', {}))
    shown = progress.get('shown', 0)
    if image_id in owned or timed.get(str(image_id), 0) > now:
        raise PurchaseError(duplicate)
    if seconds == 0:
        timed.pop(str(image_id), None)
        owned = sorted([*owned, image_id])
        updated = dict(owned=owned, shown=shown)
        if timed:
            updated['timed'] = timed
    else:
        deadline = epoch_seconds(now) + seconds
        if deadline > BACKGROUND_MAX_EXPIRY:
            raise PurchaseError('头像到期时间超出原协议范围。')
        timed[str(image_id)] = deadline
        updated = dict(owned=sorted(owned), shown=shown, timed=timed)
    state.head_images = updated


def initial(state, now):
    if state.avatar_frame is None and not state.card_background and not state.head_images:
        return []
    permanent, timed, _ = effective_head_prints(state.head_print, now)
    head_prints = (*permanent, *map(int, timed))
    owned, images, shown = effective_head_images(state.head_images, now)
    head = struct.pack('>2i', len(owned) + len(images), shown)
    head += b''.join(struct.pack('>2i', image, 0) for image in owned)
    head += b''.join(struct.pack('>2i', image, deadline) for image, deadline in images.items())
    # Head image, head frame, pendant, background, prints, theme, chat.
    frame = struct.pack('>4i', 1, state.avatar_frame, FRAME, 0) if state.avatar_frame is not None else bytes(8)
    background = state.card_background
    style = bytes(8)
    if background:
        background_owned = [(rid, 0) for rid in background.get('owned', [])]
        if background['expires_at'] > now:
            background_owned.append((BACKGROUND, background['expires_at']))
        background_shown = background['shown'] if background['shown'] in {rid for rid, _ in background_owned} else DEFAULT_BACKGROUND
        style = struct.pack('>2i', len(background_owned), background_shown) + b''.join(struct.pack('>2i', *row) for row in background_owned)
    body = head + frame + bytes(8) + style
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


def set_head_image(store, inner):
    from native_purchase_store import PurchaseError, transaction_lock

    body = request_body(HEAD_IMAGE_SET_REQUEST, inner)
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    if len(body) != 4:
        raise ValueError('Invalid head image selection body')
    choice, = struct.unpack('>i', body)
    with transaction_lock(store):
        state = store.state
        progress = state.head_images
        owned, timed, current = effective_head_images(progress, store.wall_clock()) if progress else ([], {}, 0)
        if choice != 0 and choice not in owned and choice not in timed:
            return [response(HEAD_IMAGE_SET_RESULT, struct.pack('>ii', REJECTED, current))]
        try:
            store.assert_current_save()
            if progress and choice != progress.get('shown', 0):
                store._commit(replace(state, head_images=dict(progress, shown=choice)))
        except (PurchaseError, OSError):
            return [response(HEAD_IMAGE_SET_RESULT, struct.pack('>ii', REJECTED, current))]
        return [response(HEAD_IMAGE_SET_RESULT, struct.pack('>ii', 0, choice))]
