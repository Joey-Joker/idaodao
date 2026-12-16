"""Original hair palette redemption, dye binding and removal."""

from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re
from secrets import randbelow
import struct

from fashion_dye_protocol import EMPTY_DYE, decode_dye
from fashion_protocol import decode_set_wire
from native_items import response
from skill_protocol import request_body


QUERY, SYNC = 0x48F, 0x490
UNMOUNT, UNMOUNT_RESULT = 0x49D, 0x49E
DECOMPOSE, DECOMPOSE_RESULT = 0x49F, 0x4A0
MAX_DECOMPOSE = 30
DECOMPOSE_WEIGHT_SCALE = 1000  # DyeHairPaletteTable compiler defines 千分制 [0,1000].
MAX_PALETTES = 1000  # Original stFashion_palette_data_sync full-list bound.
FIRST_ITEM = 3000748
FIRST_BOARD = 1190
BOARD_COUNT = 5
SECOND_STAR_ITEMS = range(3000527, 3000551)
THIRD_STAR_ITEMS = range(3000551, 3000622)
SELECT_PALETTE_BOXES = {3000736: (4, 20), 3000757: (5, 12)}
FULL = '衣柜内绘板空间不足'
ROOT = Path(__file__).resolve().parent / 'static'
BOARD_TABLE = ROOT / 'mall/dye_resources/Data_Table_DyeTable_DyeHairBoardTable.xml'
ITEM_TABLE = ROOT / 'gifts/item_gift_rows.json'
COLOR_TABLE = BOARD_TABLE.with_name('Data_Table_DyeTable_DyeHairColorTable.xml')
COST_TABLE = BOARD_TABLE.with_name('Data_Table_DyeTable_DyeHairPaletteTable.xml')


@cache
def item_palettes():
    from select_gift_catalog import load_catalog

    original = json.loads(ITEM_TABLE.read_bytes())['items']
    by_pair = {}
    for row in re.findall(r'<mItems [^<>]*/>', BOARD_TABLE.read_text(encoding='utf-8-sig')):
        fields = dict(re.findall(r'(\w+)="([^"]*)"', row))
        bid = int(fields['m_nID'])
        pair = tuple(sorted((int(fields['color1']), int(fields['color2']))))
        by_pair.setdefault(pair, []).append(
            (bid, (int(fields['color1']), int(fields['color2'])), int(fields['iStarLevel'])))
    four_star = dict(zip(range(FIRST_ITEM,FIRST_ITEM+BOARD_COUNT),range(FIRST_BOARD,FIRST_BOARD+BOARD_COUNT),strict=True))
    expected_stars = dict.fromkeys(SECOND_STAR_ITEMS, 2) | dict.fromkeys(THIRD_STAR_ITEMS, 3)
    expected_stars.update({3000647: 4, 3000650: 5, 3000778: 5, 3000783: 5, 3000784: 5,
                           3000785: 4, 3000790: 5, 3000791: 4, 3000797: 5})
    selectors = load_catalog()['items']
    for box, (stars, count) in SELECT_PALETTE_BOXES.items():
        options = selectors[str(box)]['choices']
        if len(options) != count:
            raise ValueError(f'Unexpected original hair palette choices {box}')
        for choice in options:
            grant, = choice['grants']
            item = grant['template_id']
            if item in expected_stars or grant['count'] != 1 or not grant['bound']:
                raise ValueError(f'Unexpected original hair palette reward {item}')
            expected_stars[item] = stars
    result = {}
    for item, expected in expected_stars.items():
        row = original[str(item)]
        match = re.fullmatch(r'LuaFashionAddPalette\((\d+),(\d+)\)', row['other_effect'])
        if match is None:
            raise ValueError(f'Unexpected original hair palette item {item}')
        pair = tuple(map(int, match.groups()))
        (board, board_pair, stars), = by_pair[tuple(sorted(pair))]
        if stars != expected or (item in four_star and board != four_star[item]):
            raise ValueError(f'Unexpected original hair palette definition {item}')
        result[item] = (board, (*board_pair, stars))
    return result


@cache
def boards():
    return dict(item_palettes().values())


def apply_gift_rules(catalog):
    original = json.loads(ITEM_TABLE.read_bytes())['items']
    condition = f'if LuaGetLeftPaletteCapacity() < 1 then LuaSendNotice("{FULL}") return false else return true end'
    for item, (board, (first, second, _)) in item_palettes().items():
        key = str(item)
        row = original[key]
        script = row['other_effect']
        if (script not in (f'LuaFashionAddPalette({first},{second})', f'LuaFashionAddPalette({second},{first})')
                or row['condition'] != condition
                or row['other_batch_effect'] or row['extra_type']
                or row['sex'] != [1, 2, 3] or row['careers'] != [-1]
                or (row['batch_max'], row['use_num']) != (1, 1)):
            raise ValueError(f'Unexpected original hair palette item {item}')
        catalog['items'][key] = dict(id=item, name=row['name'], min_level=row['min_level'],
            max_level=row['max_level'], binding=2, cooldown_ms=row['cooldown'],
            mode='native_hair_palette', hair_palette=board, script=script, grants=[])
        catalog['unsupported'].pop(key, None)


def validate(owned, next_guid):
    if (type(owned) is not dict or len(owned) > MAX_PALETTES
            or any(type(rid) is not int or not 0 < rid < next_guid
                   or type(board) is not int or board not in boards() for rid, board in owned.items())):
        raise ValueError('Invalid saved hair palettes')


def unlock(store, proposed, board):
    from native_purchase_store import PurchaseError

    if len(proposed.fashion_palettes) >= MAX_PALETTES:
        raise PurchaseError(FULL)
    rid = store.allocate_guid(proposed, store.inventory_guids(proposed))
    proposed.fashion_palettes[rid] = board
    return rid


@cache
def dye_colors():
    required = {color for first, second, _ in boards().values() for color in (first, second)}
    result = {}
    for row in re.findall(r'<mItems [^<>]*iColorId=[^<>]*>', COLOR_TABLE.read_text(encoding='utf-8-sig')):
        fields = dict(re.findall(r'(\w+)="([^"]*)"', row))
        color = int(fields['iColorId'])
        if color in required:
            result[color] = (int(fields['iHue']), tuple(map(int, fields['iSat'].split(';'))),
                             tuple(map(int, fields['iLum'].split(';'))))
    if set(result) != required:
        raise ValueError('Original hair color definitions are incomplete')
    return result


@cache
def costs():
    result = {}
    for row in re.findall(r'<mItems [^<>]*iStarLevel=[^<>]*/>', COST_TABLE.read_text(encoding='utf-8-sig')):
        fields = dict(re.findall(r'(\w+)="([^"]*)"', row))
        star = int(fields['iStarLevel'])
        result[star] = {action: (int(fields[f'i{action}CostItemId']), int(fields[f'i{action}CostItemCnt']))
                        for action in ('Mount','Unmount')}
        result[star]['Decompose'] = (int(fields['iDecomposeStableItemId']), int(fields['iDecomposeStableItemCnt']))
        weight = int(fields['iDecomposeRandomWeight'])
        if not 0 <= weight <= DECOMPOSE_WEIGHT_SCALE:
            raise ValueError(f'Invalid original decomposition probability for star {star}')
        if weight:
            result[star]['DecomposeRandom'] = (
                weight, int(fields['iDecomposeRandomItemId']), int(fields['iDecomposeRandomItemCnt']))
    return result


def _palette_id(encoded):
    if encoded and encoded.startswith('04'):
        return struct.unpack_from('>Q', bytes.fromhex(encoded), 1)[0]
    return 0


def mounted_palettes(state):
    mounted = {}
    for fid, record in state.fashion_dyes.items():
        for encoded in (record['current'], *record['saved']):
            rid = _palette_id(encoded)
            if rid in state.fashion_palettes:
                if rid in mounted and mounted[rid] != fid:
                    raise ValueError('A hair palette is mounted to different fashions')
                mounted[rid] = fid
    return mounted


def mount_cost(fashion, state, request, gender, dye_resources):
    fid, = request['fashion_ids']
    definition = fashion.definitions[fid]
    source = dye_resources['basic'].get((fid,gender))
    if not request['save'] or 17 not in (definition['allowed_set_slots'] or ()) or not source or not source['hair']:
        raise ValueError('hair_palette_unavailable_for_fashion')
    rid, swap, _, _, _, h1, s1, l1, h2, s2, l2, bling = struct.unpack('>Q10B21s',request['dye']['hair'])
    board = state.fashion_palettes.get(rid)
    if board is None or rid in mounted_palettes(state):
        raise ValueError('hair_palette_not_available')
    if swap not in (0,1) or any(bling):
        raise ValueError('hair_palette_flags_or_bling')
    first, second, stars = boards()[board]
    for color, (hue, sat, lum) in zip(sorted((first,second)), ((h1,s1,l1),(h2,s2,l2)), strict=True):
        allowed_hue, (sat_min,sat_max), (lum_min,lum_max) = dye_colors()[color]
        if hue != allowed_hue or not sat_min <= sat <= sat_max or not lum_min <= lum <= lum_max:
            raise ValueError('hair_palette_color_range')
    return costs()[stars]['Mount']


def _record(rid, board, fashion=0):
    first, second, stars = boards()[board]
    return struct.pack('>QiiBiB', rid, first, second, stars, fashion, 0)


def snapshot(state):
    owned = state.fashion_palettes
    mounted = mounted_palettes(state)
    records = b''.join(_record(rid, board, mounted.get(rid,0)) for rid, board in sorted(owned.items()))
    return response(SYNC, struct.pack('>Bi', 1, len(owned)) + records)


def added(rid, board):
    return response(SYNC, bytes([2]) + _record(rid, board))


def unmount(fashion, inner):
    from native_purchase_store import transaction_lock

    store = fashion.mall.store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    body = request_body(UNMOUNT,inner)
    if len(body)!=8:raise ValueError('Invalid hair palette unmount request')
    rid, = struct.unpack('>Q',body)
    key = sha256(inner).hexdigest()
    success = response(UNMOUNT_RESULT, struct.pack('>iQ',0,rid))
    with transaction_lock(store):
        previous_state = store.state
        replay = False
        try:
            store.assert_current_save()
            state = store.state
            replay = any(key in rec.get('history',{}) for rec in state.fashion_dyes.values())
            if replay:
                fashion.mall._restore()
                return [*fashion.mall.snapshot_packets(),fashion.initial(),snapshot(state),success]
            fid = mounted_palettes(state).get(rid)
            if fid is None:
                raise ValueError('hair_palette_not_mounted')
            records = deepcopy(state.fashion_dyes)
            record = records[fid]
            history = record.setdefault('history',{})
            if len(history) >= 4096:
                raise ValueError('fashion_dye_history_full')
            history[key] = 0
            removed = {i for i,encoded in enumerate(record['saved'],1) if _palette_id(encoded)==rid}
            for i in removed:
                record['saved'][i-1] = None
            if _palette_id(record['current']) == rid:
                record['current'] = EMPTY_DYE.hex()
                record['flag'] = 0
            sets = dict(state.fashion_sets)
            for index,encoded in sets.items():
                wire = bytearray.fromhex(encoded)
                outfit = decode_set_wire(wire)
                dye_start = 145 + len(outfit['name'])
                for slot,(hair,chosen) in enumerate(zip(outfit['fashion_ids'],outfit['dye'],strict=True)):
                    if hair == fid and chosen in removed:
                        struct.pack_into('>i',wire,dye_start+4*slot,0)
                sets[index] = wire.hex()
            proposed = deepcopy(state)
            board = proposed.fashion_palettes[rid]
            store._consume_exchange_items(proposed,*costs()[boards()[board][2]]['Unmount'])
            cleanup = fashion.commit(bag=proposed.items,sets=sets,dyes=records)
        except (ValueError,OSError) as error:
            if replay or store.state is not previous_state:raise
            fashion.emit('hair_palette_unmount_rejected',rid=rid,reason=str(error))
            return [response(UNMOUNT_RESULT,struct.pack('>iQ',-120008,rid))]
        return [*cleanup,*fashion.mall.snapshot_packets(),fashion.initial(),snapshot(store.state),success,
                *(fashion.post_commit() if fashion.post_commit else [])]


def _decompose_result(error, ids=(), rewards=None):
    rewards = rewards or {}
    body = struct.pack(f'>ii{len(ids)}Qi',error,len(ids),*ids,len(rewards))
    body += struct.pack(f'>{len(rewards)}i',*rewards)
    body += struct.pack(f'>{len(rewards)}i',*rewards.values())
    return response(DECOMPOSE_RESULT,body)


def decompose(fashion, inner):
    from native_purchase_store import MAX_RECEIPTS, Offer, transaction_lock

    store = fashion.mall.store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return []
    body = request_body(DECOMPOSE,inner)
    count = struct.unpack_from('>i',body)[0] if len(body)>=4 else 0
    if not 1<=count<=MAX_DECOMPOSE or len(body)!=4+8*count:
        raise ValueError('Invalid hair palette decompose request')
    ids = struct.unpack_from(f'>{count}Q',body,4)
    key = 'palette.decompose.' + sha256(inner).hexdigest()
    rewards = Counter()
    with transaction_lock(store):
        try:
            store.assert_current_save()
            state = store.state
            if key in state.receipts:
                for line in store._receipt_lines(state.receipts[key]):
                    rewards[line['template_id']] += line['pack_count']
            else:
                if len(set(ids)) != count or len(state.receipts)>=MAX_RECEIPTS:
                    raise ValueError('Invalid hair palette decompose selection')
                mounted = mounted_palettes(state)
                if any(rid not in state.fashion_palettes or rid in mounted for rid in ids):
                    raise ValueError('hair_palette_not_available')
                proposed = deepcopy(state)
                for rid in ids:
                    board = proposed.fashion_palettes.pop(rid)
                    rule = costs()[boards()[board][2]]
                    item,amount = rule['Decompose']
                    rewards[item] += amount
                    if 'DecomposeRandom' in rule:
                        weight, bonus, quantity = rule['DecomposeRandom']
                        if randbelow(DECOMPOSE_WEIGHT_SCALE) < weight:
                            rewards[bonus] += quantity
                offers = [Offer('palette.decompose.reward',item,amount,'points',0,1)
                          for item,amount in rewards.items()]
                for offer in offers:
                    store._deliver(proposed,offer,1)
                proposed.receipts[key] = {'lines':[dict(asdict(offer),quantity=1) for offer in offers]}
                store._commit(proposed)
        except (ValueError,OSError) as error:
            fashion.emit('hair_palette_decompose_rejected',reason=str(error))
            return [_decompose_result(-120008)]
        fashion.mall._restore()
        return [*fashion.mall.snapshot_packets(),_decompose_result(0,ids,rewards),snapshot(store.state)]
