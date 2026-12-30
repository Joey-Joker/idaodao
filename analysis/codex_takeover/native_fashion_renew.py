"""Original appearance and action renewals paid with one-time voucher exchanges."""
from copy import deepcopy
from functools import cache
import hashlib
import json
from pathlib import Path
import re

from fashion_protocol import build_renew_result, decode_renew_request
from native_purchase_store import Offer, PurchaseError, transaction_lock
from wardrobe_achievements import refresh_packets


SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_renew_mount_upgrade_original_20261119.json'
VOUCHER = 180934
STAR_RENEW = 101402
STAR_BOOK = 2020078
MOON_BOOK = 2020079


@cache
def recipes():
    doc = json.loads(SOURCE.read_bytes())
    if doc['schema'] != 'original-fashion-renew-and-mount-upgrade-v1':
        raise ValueError('Unexpected original wardrobe renewal table')
    conditions = {row['nId']: row for row in doc['renew_conditions']}
    result = {}
    for row in doc['renew_rows']:
        if row['nCostItemId'] != VOUCHER or not row['nRenewFashionId']:
            continue
        condition_id, = row['nConditionIdArray']
        condition = conditions[condition_id]
        if (any(row[k] for k in ('nRewardItemId', 'nRewardItemNum', 'nSkillId', 'unlockCondString', 'unlockCondPreCheckString'))
                or (condition['eCondType'], condition['eCondRelation'], condition['nConditionParam2'], condition['nConditionParam3'])
                   != (1, 0, 0, 0)
                or row['nCostItemNum'] <= 0 or row['nId'] in result):
            raise ValueError(f'Unrecovered original wardrobe renewal {row["nId"]}')
        result[row['nId']] = (condition['nConditionParam1'], row['nRenewFashionId'], row['nCostItemNum'])
    if len(result) != 31:
        raise ValueError('Incomplete wardrobe-only renewal rows')
    return result


@cache
def star_cost():
    from fashion_multi_interact import MOON_SPHERE, STAR_SPHERE, star_source
    from literal_skill_books import material

    doc = json.loads(SOURCE.read_bytes())
    row, = (r for r in doc['renew_rows'] if r['nId'] == STAR_RENEW)
    condition_id, = row['nConditionIdArray']
    condition, = (r for r in doc['renew_conditions'] if r['nId'] == condition_id)
    requirement = star_source()['requirements']['26979']
    books = material()['books']
    if ((row['nCostItemId'], row['nCostItemNum'], row['nRenewFashionId'],
         row['nRewardItemId'], row['nRewardItemNum'], row['nSkillId']) != (VOUCHER, 3, 0, STAR_BOOK, 1, STAR_SPHERE)
        or row['unlockCondString'] != 'return qs.IsAchvReqAtomicComplete(26979)' or row['unlockCondPreCheckString']
        or (condition['eCondType'], condition['eCondRelation'], condition['nConditionParam1'],
            condition['nConditionParam2'], condition['nConditionParam3']) != (6, 0, MOON_SPHERE, 0, 0)
        or (requirement['eAchvReqType'], requirement['iAchvReqParam1']) != (425, STAR_SPHERE)
        or books[MOON_BOOK]['learns'][0] != MOON_SPHERE or books[STAR_BOOK]['learns'][0] != STAR_SPHERE):
        raise ValueError('Invalid original star action renewal')
    return row['nCostItemNum']


def validate(receipts):
    if type(receipts) is not dict or (receipts and receipts.keys() - (recipes().keys() | {STAR_RENEW})):
        raise ValueError('Invalid wardrobe renewal receipts')
    if any(type(key) is not str or not re.fullmatch('[0-9a-f]{64}', key) for key in receipts.values()):
        raise ValueError('Invalid wardrobe renewal request key')


def handle(fashion, inner):
    try:
        target, renew_id, callback = decode_renew_request(inner, fashion.items.actor)
    except ValueError as error:
        fashion.emit('fashion_renew_rejected', reason=str(error))
        return []
    store = fashion.mall.store
    is_star = renew_id == STAR_RENEW
    recipe = (MOON_BOOK, 0, star_cost()) if is_star else recipes().get(renew_id)
    with transaction_lock(store):
        state = store.state
        key = hashlib.sha256(inner).hexdigest()
        replayed = state.fashion_renews.get(renew_id) == key
        try:
            store.assert_current_save()
            if recipe is None or target != recipe[1]:
                raise PurchaseError('fashion_renew_recipe_mismatch')
            source, _, cost = recipe
            if not replayed:
                if is_star:
                    learned = state.skill_books.get('literal', {}).get('items', ())
                    if (renew_id in state.fashion_renews or STAR_BOOK in learned
                            or any(item.template_id == STAR_BOOK for item in state.items)):
                        raise PurchaseError('fashion_renew_already_owned')
                    if source not in learned:
                        raise PurchaseError('fashion_renew_requires_learned_moon_action')
                else:
                    if renew_id in state.fashion_renews or state.fashion_owned.get(target) == 0:
                        raise PurchaseError('fashion_renew_already_owned')
                    if state.fashion_owned.get(source) != 0:
                        raise PurchaseError('fashion_renew_requires_collected_source')
                proposed = deepcopy(state)
                store._consume_exchange_items(proposed, VOUCHER, cost)
                if is_star:
                    store._deliver(proposed, Offer('fashion.renew.101402', STAR_BOOK, 1, 'points', 0, 1), 1)
                else:
                    proposed.fashion_owned[target] = 0
                proposed.fashion_renews[renew_id] = key
                updates = fashion.commit_proposal(proposed)
        except (PurchaseError, OSError) as error:
            if (isinstance(error, OSError) and not replayed
                    and store.state.fashion_renews.get(renew_id) == key):
                raise
            fashion.emit('fashion_renew_rejected', renew_id=renew_id, reason=str(error))
            return [build_renew_result(target, callback, error=-120008)]
        if replayed:
            return [*fashion.mall.snapshot_packets(), fashion.initial(), build_renew_result(target, callback)]
        fashion.emit('fashion_renew_committed', fashion_id=target, renew_id=renew_id, count=cost)
        return [*updates, *fashion.mall.snapshot_packets(), build_renew_result(target, callback), fashion.initial(),
                *(refresh_packets(proposed, fashion.role['career'], collected=target) if target else []),
                *(fashion.post_commit() if fashion.post_commit else [])]
