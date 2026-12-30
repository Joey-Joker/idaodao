"""Native personalisation ownership and selection for avatar frames and business card backgrounds."""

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
GIFT_ROWS = STATIC / 'gifts/item_gift_rows.json'
HEAD_IMAGE_GIFT_ROWS = GIFT_ROWS
HEAD_IMAGE_CATALOG = STATIC / 'mall/item_catalog.json'
HEAD_IMAGE_POLICIES = STATIC / 'mall/general_item_resources_20261112/all_item_policies_39654.json'
HEAD_EFFECT = re.compile(r"^LuaActorAddPersonaliseData\((\d+),(\d+)\) LuaSendNotice\('([^']*)'\)$")
HEAD_CONDITION = re.compile(r'^if LuaActorIsPersonaliseCanAdd\((\d+),(\d+)\) then return true\s*else LuaSendNotice\("([^"]*)"\) return false end$')
PERSONALISE_CONDITION = re.compile(r'^if LuaActorIsPersonaliseCanAdd\((\d+),(\d+)\)\s+then return true\s+else LuaSendNotice\("([^"]*)"\) return false end$')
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
def personalise_rules():
    """All original avatar frame and business card background gift rules."""
    rows = json.loads(GIFT_ROWS.read_bytes())['items']
    items = json.loads(HEAD_IMAGE_CATALOG.read_bytes())['items']
    policies = json.loads(HEAD_IMAGE_POLICIES.read_bytes())
    frames, backgrounds = {}, {}
    for key, row in rows.items():
        match = HEAD_EFFECT.fullmatch(row['other_effect'])
        if match is None:
            continue
        style, seconds, notice = int(match[1]), int(match[2]), match[3]
        is_frame = '头像框' in notice
        is_background = '名片背景' in notice or '背景：' in notice
        if not (is_frame or is_background):
            continue
        item_id = int(key)
        if is_background and item_id == CHARM_BACKGROUND_ITEM:
            # 蝶化庄生 is unlocked through the charm reward state.
            continue
        condition = PERSONALISE_CONDITION.fullmatch(row['condition'])
        if ((condition is None and row['condition'])
                or (condition is not None
                    and (int(condition[1]) != style or int(condition[2]) not in (0, seconds)))
                or (row['use_num'], row['batch_max']) != (1, 1)
                or row['sex'] != [1, 2, 3]
                or any(row[name] for name in ('other_batch_effect', 'client_effect', 'preprocess', 'skill',
                        'quest', 'gift_drop_ctrl', 'reward_id', 'extra_type', 'extra_param', 'multi_select',
                        'choose_num', 'cost_item', 'cost_item_id'))
                or row['use_rewards'] or row['cost_item_counts']):
            raise ValueError('Invalid original personalisation gift rule: ' + key)
        item, policy = items.get(key), policies.get(key)
        if (item is None or policy is None
                or (item['kind'], policy['kind'], policy['binding'], item['name'], policy['name'])
                   != ('normal', 'normal', 2, row['name'], row['name'])):
            raise ValueError('Invalid original personalisation item or policy: ' + key)
        fields = dict(id=item_id, name=row['name'], min_level=row['min_level'], max_level=row['max_level'],
                      binding=2, cooldown_ms=round(row['cooldown']), script=row['other_effect'],
                      grants=[], style=style, seconds=seconds, notice=notice,
                      duplicate=condition[3] if condition else '')
        if is_frame:
            frames[item_id] = dict(fields, mode='native_avatar_frame', avatar_frame=style,
                                   avatar_frame_seconds=seconds, avatar_frame_notice=notice,
                                   avatar_frame_duplicate=fields['duplicate'])
        else:
            backgrounds[item_id] = dict(fields, mode='native_card_background', card_background=style,
                                        card_background_seconds=seconds, card_background_notice=notice,
                                        card_background_duplicate=fields['duplicate'])
    if not frames or not backgrounds:
        raise ValueError('Original personalisation gift rules are missing')
    return frames, backgrounds


def apply_avatar_frame_rules(catalog):
    frames, _ = personalise_rules()
    for key, rule in frames.items():
        catalog['items'][str(key)] = dict(rule, grants=list(rule['grants']))
        catalog['unsupported'].pop(str(key), None)


def apply_card_background_rules(catalog):
    _, backgrounds = personalise_rules()
    for key, rule in backgrounds.items():
        catalog['items'][str(key)] = dict(rule, grants=list(rule['grants']))
        catalog['unsupported'].pop(str(key), None)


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


@cache
def frame_ids():
    frames, _ = personalise_rules()
    return frozenset(rule['avatar_frame'] for rule in frames.values()) | {FRAME}


@cache
def background_ids():
    _, backgrounds = personalise_rules()
    return frozenset(rule['card_background'] for rule in backgrounds.values()) | {BACKGROUND, CHARM_BACKGROUND}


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
    apply_avatar_frame_rules(catalog)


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
    apply_card_background_rules(catalog)


def normalize_progress(value, known, default_shown=0, *, legacy_style=None):
    """Migrate legacy single-ownership saves into the shared owned/timed/shown structure."""
    if value is None or value == {}:
        return {}
    if type(value) is int:
        if legacy_style is None or value not in (0, legacy_style):
            raise ValueError('Invalid saved personalisation id')
        return dict(owned=[legacy_style], shown=value)
    if type(value) is not dict:
        raise ValueError('Invalid saved personalisation progress')
    if 'expires_at' in value:
        owned = list(value.get('owned', []))
        timed = {}
        if value['expires_at'] > 0:
            timed[str(BACKGROUND)] = value['expires_at']
        return dict(owned=sorted(owned), shown=value.get('shown', default_shown), **({'timed': timed} if timed else {}))
    return value


def normalize_avatar_frame(value):
    return normalize_progress(value, frame_ids(), 0, legacy_style=FRAME)


def normalize_background(value):
    return normalize_progress(value, background_ids(), DEFAULT_BACKGROUND, legacy_style=BACKGROUND)


def validate_progress(progress, known, default_shown):
    if (type(progress) is not dict
            or set(progress) not in ({'owned', 'shown'}, {'owned', 'shown', 'timed'})
            or type(progress['owned']) is not list
            or any(type(style) is not int or style not in known for style in progress['owned'])
            or len(progress['owned']) != len(set(progress['owned']))
            or type(progress.get('timed', {})) is not dict
            or any(type(key) is not str or not key.isascii() or not key.isdecimal()
                   or str(int(key)) != key or int(key) not in known for key in progress.get('timed', {}))
            or any(type(deadline) is not int or not 0 < deadline <= BACKGROUND_MAX_EXPIRY
                   for deadline in progress.get('timed', {}).values())
            or set(progress['owned']) & {int(key) for key in progress.get('timed', {})}
            or not (progress['owned'] or progress.get('timed'))
            or type(progress['shown']) is not int
            or progress['shown'] not in {default_shown, *progress['owned'],
                                         *[int(key) for key in progress.get('timed', {})]}):
        raise ValueError('Invalid saved personalisation progress')


def validate_avatar_frame(progress):
    validate_progress(progress, frame_ids(), 0)


def validate_background(progress):
    if type(progress) is dict and 'expires_at' in progress:
        progress = normalize_background(progress)
    validate_progress(progress, background_ids(), DEFAULT_BACKGROUND)


def effective_progress(progress, now, known, default_shown=0):
    owned = sorted(progress.get('owned', [])) if progress else []
    timed = {int(key): deadline for key, deadline in
             sorted((progress or {}).get('timed', {}).items(), key=lambda item: int(item[0]))
             if deadline > now}
    available = {default_shown, *owned, *timed} & (set(known) | {default_shown})
    shown = (progress or {}).get('shown', default_shown)
    return owned, timed, shown if shown in available else default_shown


def encode_records(owned, timed, shown):
    entries = [(style, 0) for style in owned] + list(timed.items())
    if not entries:
        return bytes(8)
    return struct.pack('>2i', len(entries), shown) + b''.join(struct.pack('>2i', *entry) for entry in entries)


def unlock(state, style=None, seconds=0, now=None, duplicate=None, *, category='frame'):
    from native_purchase_store import PurchaseError

    if style is None:
        style, seconds, duplicate = FRAME, 0, DUPLICATE
    if now is None:
        now = 0
    if category == 'frame':
        known = frame_ids()
        progress = normalize_avatar_frame(state.avatar_frame)
        default_shown = 0
    else:
        known = background_ids()
        progress = normalize_background(state.card_background)
        default_shown = DEFAULT_BACKGROUND
    if type(style) is not int or style not in known or type(seconds) is not int or seconds < 0:
        raise PurchaseError('个性化装饰与原始配置不匹配。')
    owned, timed, shown = effective_progress(progress, now, known, default_shown)
    timed = {str(key): deadline for key, deadline in timed.items()}
    if style in owned or timed.get(str(style), 0) > now:
        raise PurchaseError(duplicate or '已解锁该装饰，无法重复使用。')
    if seconds == 0:
        timed.pop(str(style), None)
        owned = sorted([*owned, style])
    else:
        deadline = epoch_seconds(now) + seconds
        if deadline > BACKGROUND_MAX_EXPIRY:
            raise PurchaseError('装饰到期时间超出原协议范围。')
        timed[str(style)] = deadline
    updated = dict(owned=owned, shown=default_shown if category == 'background' else shown)
    if timed:
        updated['timed'] = timed
    if category == 'frame':
        state.avatar_frame = updated
    else:
        state.card_background = updated


def unlock_background(state, now, style=None, seconds=None, duplicate=None):
    if style is None:
        style, seconds, duplicate = BACKGROUND, BACKGROUND_SECONDS, BACKGROUND_DUPLICATE
    unlock(state, style, 0 if seconds is None else seconds, now, duplicate, category='background')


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
    if not state.avatar_frame and not state.card_background and not state.head_images:
        return []
    permanent, timed, _ = effective_head_prints(state.head_print, now)
    # The ownership decoder fixtures only cover small head_print_ids counts;
    # full head print ownership is delivered by the dedicated 0x708B sync.
    # Keep this segment at the historical working size so the 0x70A9 ownership
    # sync is never rejected along with the avatar/head/frame/background lists.
    head_prints = (*permanent, *map(int, timed))[:5]
    owned, images, shown = effective_head_images(state.head_images, now)
    head = struct.pack('>2i', len(owned) + len(images), shown)
    head += b''.join(struct.pack('>2i', image, 0) for image in owned)
    head += b''.join(struct.pack('>2i', image, deadline) for image, deadline in images.items())
    frame_owned, frame_timed, frame_shown = effective_progress(state.avatar_frame, now, frame_ids(), 0)
    frame = encode_records(frame_owned, frame_timed, frame_shown)
    background = state.card_background
    style = bytes(8)
    if background:
        bg_owned, bg_timed, bg_shown = effective_progress(background, now, background_ids(), DEFAULT_BACKGROUND)
        style = encode_records(bg_owned, bg_timed, bg_shown)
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
        known = frame_ids()
        owned, timed, current = effective_progress(state.avatar_frame, store.wall_clock(), known, 0)
        if choice != 0 and choice not in owned and choice not in timed:
            return [response(SET_RESULT, struct.pack('>ii', REJECTED, current))]
        try:
            store.assert_current_save()
            progress = normalize_avatar_frame(state.avatar_frame)
            if progress and choice != progress.get('shown', 0):
                store._commit(replace(state, avatar_frame=dict(progress, shown=choice)))
        except (PurchaseError, OSError):
            return [response(SET_RESULT, struct.pack('>ii', REJECTED, current))]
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
        known = background_ids()
        owned, timed, current = effective_progress(state.card_background, store.wall_clock(), known, DEFAULT_BACKGROUND)
        if choice not in owned and choice not in timed:
            return [response(BACKGROUND_SET_RESULT, struct.pack('>ii', REJECTED, current))]
        try:
            store.assert_current_save()
            progress = normalize_background(state.card_background)
            if progress and choice != progress.get('shown', DEFAULT_BACKGROUND):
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
