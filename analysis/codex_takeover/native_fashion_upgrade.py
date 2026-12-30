"""Original Liuhong mount upgrades and double-saddle exchanges."""
from copy import deepcopy
from functools import cache
import hashlib
import json
from pathlib import Path
import re
from secrets import randbelow
import struct

from fashion_protocol import UPGRADE_INFO, build_upgrade_result, decode_set_wire, decode_upgrade_request
from native_purchase_store import PurchaseError, transaction_lock
from wardrobe_achievements import refresh_packets


SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_renew_mount_upgrade_original_20261119.json'
SADDLE_SOURCE = SOURCE.with_name('double_saddle_upgrade_original_20261120.json')
SADDLE_MATERIAL = 20160003
SADDLE_MIN_LEVEL = 30
ROLL_SCALE = 1000000
MOUNT_SLOT = 13


@cache
def recipes():
    doc = json.loads(SOURCE.read_bytes())
    if doc['schema'] != 'original-fashion-renew-and-mount-upgrade-v1':
        raise ValueError('Unexpected original wardrobe upgrade table')
    result = {}
    for row in doc['mount_upgrades']:
        material, = row['nCostItemIDArray']
        source, target, maximum = (row[k] for k in ('nFashionID', 'nUpgradeFashionID', 'nUpgradeTimesMax'))
        quality = row['eFashionQuality']
        probabilities = tuple(round(p * ROLL_SCALE) for p in row['fUpgradeProbArray'])
        if (quality not in (0, 1) or source in result or source+1 != target
                or material != (1083952, 1083953)[quality] or maximum != (10, 20)[quality]
                or row['nCostItemNumArray'] != [1] or row['bHideAfterUpgrade'] or not row['bUseProb']
                or len(probabilities) != maximum or any(not 0 < p < ROLL_SCALE for p in probabilities)):
            raise ValueError(f'Unexpected original mount upgrade row {source}')
        result[source] = dict(material=material, target=target, probabilities=probabilities, maximum=maximum)
    if len(result) != 8:
        raise ValueError('Incomplete Liuhong mount upgrade table')
    return result


@cache
def saddle_recipes():
    data = json.loads(SADDLE_SOURCE.read_bytes())
    if data['schema'] != 'original-double-saddle-upgrade-v1' or data['material'] != SADDLE_MATERIAL:
        raise ValueError('Unexpected original double-saddle table')
    result = {}
    for row in data['saddles']:
        source, target = row['nFashionID'], row['nUpgradeFashionID']
        if (source in result or source == target or row['nCostItemIDArray'] != [SADDLE_MATERIAL]
                or row['nCostItemNumArray'] != [1] or not row['bHideAfterUpgrade']
                or row['bUseProb'] or row['nUpgradeTimesMax'] or row['fUpgradeProbArray']):
            raise ValueError(f'Unexpected original double-saddle exchange {source}')
        result[source] = dict(material=SADDLE_MATERIAL, target=target, maximum=0, probabilities=())
    if len(result) != 31 or set(result) & recipes().keys():
        raise ValueError('Incomplete or overlapping double-saddle exchange table')
    return result


@cache
def shenchi_mount_recipes():
    from native_fashion_shenchi_upgrade import recipes as shenchi_recipes
    result = {}
    for source, row in shenchi_recipes().items():
        if not row['source_is_set']:
            result[source] = dict(material=row['material'], count=row['count'],
                                  target=row['target'], maximum=0, probabilities=())
    return result


def validate(progress):
    if type(progress) is not dict:
        raise ValueError('Invalid mount upgrade history')
    if progress:
        rules = recipes() | saddle_recipes() | shenchi_mount_recipes()
        for source, attempts in progress.items():
            if (source not in rules or type(attempts) is not list or not attempts
                    or len(attempts) > rules[source]['maximum']+1):
                raise ValueError('Invalid mount upgrade attempts')
            keys = set()
            for index, entry in enumerate(attempts, 1):
                if (type(entry) is not list or len(entry) != 2 or type(entry[0]) is not str
                        or not re.fullmatch('[0-9a-f]{64}', entry[0]) or entry[0] in keys or type(entry[1]) is not bool
                        or (entry[1] and index != len(attempts))
                        or (index > rules[source]['maximum'] and not entry[1])):
                    raise ValueError('Invalid mount upgrade outcome')
                keys.add(entry[0])


def handle(fashion, inner):
    try:
        action, source, callback = decode_upgrade_request(inner, fashion.items.actor)
    except ValueError as error:
        fashion.emit('mount_upgrade_rejected', reason=str(error))
        return []
    store = fashion.mall.store
    recipe = recipes().get(source) or saddle_recipes().get(source) or shenchi_mount_recipes().get(source)
    with transaction_lock(store):
        state = store.state
        attempts = state.fashion_upgrades.get(source, [])
        maximum = recipe['maximum'] if recipe else 0
        progress = min(len(attempts), maximum)
        replying = False
        try:
            store.assert_current_save()
            if recipe is None:
                raise PurchaseError('mount_upgrade_recipe_unavailable')
            if action == UPGRADE_INFO:
                replying = True
                return [build_upgrade_result(action, source, progress, maximum, callback)]
            key = hashlib.sha256(inner).hexdigest()
            target = recipe['target']
            for previous, succeeded in attempts:
                if previous == key:
                    replying = True
                    return [*fashion.mall.snapshot_packets(),
                            build_upgrade_result(action, source, target if succeeded else 0, 0, callback)]
            if state.fashion_owned.get(source) != 0:
                raise PurchaseError('mount_upgrade_requires_permanent_source')
            if state.fashion_owned.get(target) == 0 or attempts and attempts[-1][1]:
                raise PurchaseError('mount_upgrade_already_completed')
            if recipe['material'] == SADDLE_MATERIAL:
                if fashion.role['level'] < SADDLE_MIN_LEVEL:
                    raise PurchaseError('double_saddle_requires_level_30')
                if state.fashion_active:
                    selected = bytes.fromhex(state.fashion_sets[state.fashion_active])
                    if source in decode_set_wire(selected)['fashion_ids']:
                        raise PurchaseError('double_saddle_requires_unequipped_source')

            proposed = deepcopy(state)
            store._consume_exchange_items(proposed, recipe['material'], recipe.get('count', 1))
            # A full original luck meter guarantees the following attempt.
            succeeded = progress == maximum or randbelow(ROLL_SCALE) < recipe['probabilities'][progress]
            proposed.fashion_upgrades[source] = [*attempts, [key, succeeded]]
            if succeeded:
                proposed.fashion_owned[target] = 0
                if state.fashion_active:
                    wire = bytearray.fromhex(state.fashion_sets[state.fashion_active])
                    outfit = decode_set_wire(wire)
                    if outfit['fashion_ids'][MOUNT_SLOT] == source:
                        struct.pack_into('>i', wire, MOUNT_SLOT*4, target)
                        dye_offset = 145+len(outfit['name'])+MOUNT_SLOT*4
                        struct.pack_into('>i', wire, dye_offset, 0)
                        struct.pack_into('>i', wire, dye_offset+140, 0)
                        proposed.fashion_sets[state.fashion_active] = wire.hex()
            updates = fashion.commit_proposal(proposed)
        except (PurchaseError, OSError) as error:
            if isinstance(error, OSError) and (replying or store.state is not state):
                raise
            fashion.emit('mount_upgrade_rejected', fashion_id=source, reason=str(error))
            value, second = (progress, maximum) if action == UPGRADE_INFO else (0, 0)
            return [build_upgrade_result(action, source, value, second, callback, error=-120008)]

        fashion.emit('mount_upgrade_committed', fashion_id=source, target=target if succeeded else 0,
                     material=recipe['material'], attempt=len(attempts)+1)
        updates.extend(fashion.mall.snapshot_packets())
        updates.append(build_upgrade_result(action, source, target if succeeded else 0, 0, callback))
        if succeeded:
            updates.append(fashion.initial())
            updates.extend(refresh_packets(proposed, fashion.role['career'], collected=target))
            if fashion.post_commit:
                updates.extend(fashion.post_commit())
        return updates
