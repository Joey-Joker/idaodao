"""神池问影·神明册 S1-S7 典藏服装与坐骑升阶 (48A action 17 / 48B).

The original Lua FittingUnlockConfig gives every pair of base and advanced
fashion/set IDs and the 石辉之烬 cost per side. FashionSetTable szEquipsArray
lists the four wardrobe FashionTable IDs of a set. Only this module owns the
action 17 transaction; it consumes materials and unlocks the target together.
"""
from copy import deepcopy
from functools import cache
import hashlib
import json
from pathlib import Path
import re

from fashion_protocol import build_set_upgrade_result, decode_set_upgrade_request
from native_purchase_store import PurchaseError, transaction_lock
from wardrobe_achievements import refresh_packets


HERE = Path(__file__).resolve().parent
SETS = HERE / 'static/charm/fashion_sets.json'
SHIHUIZHIJIN = 3000767

# (season, side, source fashion/set ID, source isSet, target fashion/set ID,
#  target isSet, 石辉之烬 count) from FittingUnlockConfig S1..S7.
PAIRS = (
    (1, 'left', 6076, False, 6108, False, 16),
    (1, 'right', 828, True, 829, True, 16),
    (2, 'left', 6437, False, 6401, False, 13),
    (2, 'right', 614, True, 700, True, 13),
    (3, 'left', 6712, False, 6713, False, 16),
    (3, 'right', 883, True, 891, True, 16),
    (4, 'left', 6882, False, 6883, False, 13),
    (4, 'right', 1016, True, 1019, True, 13),
    (5, 'left', 6924, False, 6925, False, 13),
    (5, 'right', 1033, True, 1038, True, 13),
    (6, 'left', 8145, False, 8146, False, 16),
    (6, 'right', 1048, True, 1049, True, 16),
    (7, 'left', 8299, False, 8300, False, 25),
    (7, 'right', 1067, True, 1068, True, 15),
)


@cache
def recipes():
    rows = {row['nFashionSetID']: row for row in json.loads(SETS.read_bytes())}
    result = {}
    for season, side, source, source_set, target, target_set, count in PAIRS:
        def parts(fashion_id, is_set):
            if not is_set:
                if type(fashion_id) is not int or not 0 < fashion_id < 10000:
                    raise ValueError(f'Invalid wardrobe fashion id {fashion_id}')
                return (fashion_id,)
            row = rows.get(fashion_id)
            components = tuple(row['szEquipsArray']) if row is not None else ()
            if (len(components) != 4 or any(type(fid) is not int or not 0 < fid < 10000 for fid in components)
                    or len(set(components)) != 4):
                raise ValueError(f'Invalid original fashion set {fashion_id}')
            return components

        if source in result or type(count) is not int or count <= 0:
            raise ValueError(f'Invalid original fashion set upgrade {source}')
        result[source] = dict(
            season=season, side=side, source=source, source_is_set=source_set,
            target=target, target_is_set=target_set,
            source_parts=parts(source, source_set), target_parts=parts(target, target_set),
            material=SHIHUIZHIJIN, count=count)
    if (len(result) != 14 or len({r['target'] for r in result.values()}) != 14
            or set(result) & {r['target'] for r in result.values()}):
        raise ValueError('Incomplete original S1-S7 fashion set upgrade table')
    return result


def validate(progress):
    if type(progress) is not dict or progress.keys() - recipes().keys():
        raise ValueError('Invalid fashion set upgrade receipts')
    if any(type(key) is not str or not re.fullmatch('[0-9a-f]{64}', key) for key in progress.values()):
        raise ValueError('Invalid fashion set upgrade request key')


def refresh_for_parts(fashion, state, parts):
    packets = []
    seen = set()
    for fid in parts:
        for packet in refresh_packets(state, fashion.role['career'], collected=fid):
            if packet not in seen:
                seen.add(packet)
                packets.append(packet)
    return packets


def handle(fashion, inner):
    try:
        request = decode_set_upgrade_request(inner, fashion.items.actor)
    except ValueError as error:
        fashion.emit('fashion_set_upgrade_rejected', reason=str(error))
        return []
    source = request['fashion_set_id']
    client_data = request['client_data']
    store = fashion.mall.store
    with transaction_lock(store):
        state = store.state
        key = hashlib.sha256(inner).hexdigest()
        replayed = state.fashion_set_upgrades.get(source) == key
        try:
            store.assert_current_save()
            recipe = recipes().get(source)
            if recipe is None:
                raise PurchaseError('fashion_set_upgrade_recipe_unavailable')
            target = recipe['target']
            if replayed:
                fashion.emit('fashion_set_upgrade_replayed', fashion_id=source, target=target)
                return [*fashion.mall.snapshot_packets(),
                        build_set_upgrade_result(source, target, client_data),
                        fashion.initial(),
                        *refresh_for_parts(fashion, state, recipe['target_parts'])]
            if any(state.fashion_owned.get(fid) != 0 for fid in recipe['source_parts']):
                raise PurchaseError('fashion_set_upgrade_requires_base_fashion')
            if any(state.fashion_owned.get(fid) == 0 for fid in recipe['target_parts']):
                raise PurchaseError('fashion_set_upgrade_already_owned')
            proposed = deepcopy(state)
            store._consume_exchange_items(proposed, recipe['material'], recipe['count'])
            for fid in recipe['target_parts']:
                proposed.fashion_owned[fid] = 0
            proposed.fashion_set_upgrades[source] = key
            try:
                updates = fashion.commit_proposal(proposed)
            except OSError as error:
                if store.state is not state:
                    raise
                fashion.emit('fashion_set_upgrade_rejected', fashion_id=source, reason=str(error))
                return [build_set_upgrade_result(source, 0, client_data, error=-120008)]
        except (PurchaseError, OSError) as error:
            if isinstance(error, OSError) and store.state is not state:
                raise
            fashion.emit('fashion_set_upgrade_rejected', fashion_id=source, reason=str(error))
            return [build_set_upgrade_result(source, 0, client_data, error=-120008)]

        fashion.emit('fashion_set_upgrade_committed', fashion_id=source, target=target,
                     material=recipe['material'], count=recipe['count'])
        packets = [*updates, *fashion.mall.snapshot_packets(),
                   build_set_upgrade_result(source, target, client_data),
                   fashion.initial(),
                   *refresh_for_parts(fashion, proposed, recipe['target_parts'])]
        if fashion.post_commit:
            packets.extend(fashion.post_commit())
        return packets
