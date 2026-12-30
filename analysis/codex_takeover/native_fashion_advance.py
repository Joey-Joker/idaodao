"""Native wardrobe growth and atomic milestone rewards."""
from copy import deepcopy
import hashlib

from fashion_advance_catalog import resources
from fashion_protocol import ADVANCE_INFO, build_advance_result, decode_advance_request
from native_purchase_store import Offer, PurchaseError, transaction_lock
from wardrobe_achievements import refresh_packets


def handle(fashion, inner):
    try:
        action, fashion_id, callback = decode_advance_request(inner, fashion.items.actor)
    except ValueError as error:
        fashion.emit('fashion_advance_rejected', reason=str(error))
        return []

    store = fashion.mall.store
    recipe = resources()[0].get(fashion_id)
    with transaction_lock(store):
        state = store.state
        uses = state.fashion_advance.get(fashion_id, [])
        progress = len(uses)
        try:
            store.assert_current_save()
            if recipe is None:
                raise PurchaseError('fashion_growth_recipe_unavailable')
            if action == ADVANCE_INFO:
                return [build_advance_result(action, fashion_id, progress, callback)]
            key = hashlib.sha256(inner).hexdigest()
            if key in uses:
                packets = fashion.mall.snapshot_packets()
                if progress == recipe['maximum']:
                    packets.append(fashion.initial())
                return [*packets, build_advance_result(action, fashion_id, progress, callback)]
            if progress == recipe['maximum']:
                raise PurchaseError('fashion_growth_complete')
            definition = fashion.definitions[fashion_id]
            level = fashion.role['level']
            if level < definition['min_level'] or definition['max_level'] and level > definition['max_level']:
                raise PurchaseError('fashion_growth_level_mismatch')
            careers = definition['martial_art_demand']
            if -1 not in careers and fashion.role['career'] not in careers:
                raise PurchaseError('fashion_growth_career_mismatch')
            genders = definition['sex_demand']
            if set(genders) != {1, 2, 3}:
                gender = int.from_bytes(bytes.fromhex(fashion.role['model'])[:4], 'big') + 1
                if gender not in genders:
                    raise PurchaseError('fashion_growth_gender_mismatch')

            proposed = deepcopy(state)
            store._consume_exchange_items(proposed, recipe['material'], 1)
            next_progress = progress + 1
            proposed.fashion_advance[fashion_id] = [*uses, key]
            reward = recipe['gifts'].get(next_progress)
            if reward is not None:
                offer = Offer(f'fashion.advance.{fashion_id}.{next_progress}', reward, 1, 'points', 0, 1)
                store._offer(offer)
                store._deliver(proposed, offer, 1)
            complete = next_progress == recipe['maximum']
            if complete:
                proposed.fashion_owned[fashion_id] = 0
            try:
                updates = fashion.commit_proposal(proposed)
            except OSError as error:
                if store.state is not state:
                    raise
                fashion.emit('fashion_advance_rejected', fashion_id=fashion_id, reason=str(error))
                return [build_advance_result(action, fashion_id, progress, callback, error=-120008)]
        except PurchaseError as error:
            fashion.emit('fashion_advance_rejected', fashion_id=fashion_id, reason=str(error))
            return [build_advance_result(action, fashion_id, progress, callback, error=-120008)]

        fashion.emit('fashion_advance_committed', fashion_id=fashion_id, progress=next_progress,
                     material=recipe['material'], reward=reward, completed=complete)
        updates.extend(fashion.mall.snapshot_packets())
        if complete:
            updates.append(fashion.initial())
            updates.extend(refresh_packets(proposed, fashion.role['career'], collected=fashion_id))
            if fashion.post_commit:
                updates.extend(fashion.post_commit())
        updates.append(build_advance_result(action, fashion_id, next_progress, callback, gained=1))
        return updates
