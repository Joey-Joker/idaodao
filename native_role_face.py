"""Player appearance requests through the original scene editor."""

from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import os
from pathlib import Path
import struct

from build_create_role_probe import Reader
from native_appearance_unlock import collect, snapshot as appearance_snapshot, validate_skin_change
from native_items import response
from native_item_cooldowns import ITEM_CD, build_item_cooldown
from native_purchase_store import MAX_RECEIPTS, Offer, PurchaseError, RoleEditPending, commit_role_edit, purchase_save_guard, transaction_lock
from native_role_store import encode_roles, load_roles
from native_system_chat import build_system_chat
import native_face_plan

RESET = 0x11db
RESULT = 0x11dc
PILL = 150300
REJECTED = -120008
CHANGE_GENDER = 0x6dc5
CHANGE_GENDER_RESULT = 0x6dc6
# Cost items from ChangeGenderCfgTable.
GENDER_CHANGE_PILLS = frozenset((2490231, 2490232))
# 当前ChangeGenderCfgTable，解压块SHA256 8954a981...2921dbf。
GENDER_CHANGE_GENDERS = {career: (0, 1, 2) for career in (0, 1, 2, 3, 4, 5, 8, 9, 12, 13)}
GENDER_CHANGE_GENDERS.update({7: (1, 2), 10: (0, 1)})
GENDER_CHANGE_PENDING = 'gender_change_runtime_unavailable'
GENDER_CHANGE_PURCHASE_NOTICE = '体型变更功能尚未接通，照性丹暂不能购买。本次未扣款。'
GENDER_CHANGE_USE_NOTICE = '体型变更功能尚未接通。本次未消耗照性丹。'


def gender_target_available(role):
    """仅检查原表是否支持不同于当前体型的目标，不表示可购买。"""
    if role is None or 'career' not in role:
        return False
    gender = struct.unpack_from('>i', bytes.fromhex(role['model']))[0]
    return any(target != gender for target in GENDER_CHANGE_GENDERS.get(role['career'], ()))


def decode_request(inner, actor):
    if len(inner) < 28 or struct.unpack_from('>II', inner) != (len(inner), RESET):
        raise ValueError('invalid face reset envelope')
    if struct.unpack_from('>QI', inner, 16) != (actor, RESET):
        raise ValueError('invalid face reset owner or selector')
    reader = Reader(inner[28:])
    model, _ = reader.model()
    item, count = reader.number('i'), reader.number('i')
    if not 0 <= count <= 10:
        raise ValueError('invalid appearance unlock count')
    unlocks = tuple(reader.number('i') for _ in range(count))
    slot = reader.number('i')
    name = native_face_plan.read_plan_name(reader)
    return model, item, unlocks, slot, name


def result(error, model, slot):
    return response(RESULT, struct.pack('>i', error) + model + struct.pack('>i', slot))


def decode_gender_request(inner, actor):
    if len(inner) < 28 or struct.unpack_from('>II', inner) != (len(inner), CHANGE_GENDER):
        raise ValueError('invalid gender change envelope')
    if struct.unpack_from('>QI', inner, 16) != (actor, CHANGE_GENDER):
        raise ValueError('invalid gender change owner or selector')
    reader = Reader(inner[28:])
    model, _ = reader.model()
    item, count = reader.number('i'), reader.number('i')
    if not 0 <= count <= 10:
        raise ValueError('invalid appearance unlock count')
    unlocks = tuple(reader.number('i') for _ in range(count))
    reader.end()
    return model, item, unlocks


def gender_result(error, actor, old_gender, model):
    return response(CHANGE_GENDER_RESULT, struct.pack('>Qii', actor, old_gender, error) + model)


def reject_gender_change(inner, role, mall):
    actor = role['actor_id']
    if len(inner) < 28 or struct.unpack_from('>II', inner) != (len(inner), CHANGE_GENDER):
        return []
    if struct.unpack_from('>QI', inner, 16) != (actor, CHANGE_GENDER):
        return []
    reader = Reader(inner[28:])
    try:
        reader.model()
        reader.number('i')  # Cost item
        count = reader.number('i')
        if not 0 <= count <= 10:
            return []
        reader.take(4 * count)
        reader.end()
    except ValueError:
        return []
    model = bytes.fromhex(role['model'])
    gender, = struct.unpack_from('>i', model)
    result = response(CHANGE_GENDER_RESULT, struct.pack('>Qii', actor, gender, REJECTED) + model)
    return [result, build_system_chat(GENDER_CHANGE_USE_NOTICE, server_time=int(mall.store.wall_clock()))]


class RoleFace:
    def __init__(self, path, emit):
        self.path = Path(path)
        self.emit = emit
        self.delivery = None
        self.gender_delivery = None
        self.completed = set()

    def _publish(self, role, updated, mall, slot):
        changed = role['model'] != updated['model']
        role.update(model=updated['model'], face_request=updated['face_request'])
        self.completed.add(updated['face_request'])
        self.delivery = None
        mall._restore()
        if changed:
            self.emit('local_role_face_reset', actor=mall.actor, slot=slot)
        model = bytes.fromhex(role['model'])
        packets = [result(0, model, slot), *mall.snapshot_packets()]
        if mall.store.state.appearance_unlocks:
            packets.append(appearance_snapshot(mall.store.state, model))
        if slot != -1:
            packets.append(native_face_plan.sync_packet(role, self.path))
        return packets

    def poll(self, role, mall):
        if self.gender_delivery is not None:
            updated, old_gender, item = self.gender_delivery
            if updated['actor_id'] != role['actor_id']:
                self.gender_delivery = None
                return []
            with transaction_lock(mall.store), purchase_save_guard:
                try:
                    roles = load_roles(self.path) or ()
                except RoleEditPending:
                    return []
                current = next((row for row in roles if row['actor_id'] == role['actor_id']), None)
                if current is None or current.get('face_request') != updated['face_request']:
                    self.gender_delivery = None
                    return []
                return self._publish_gender(role, current, mall, old_gender, item)
        if self.delivery is None:
            return []
        updated, slot = self.delivery
        if updated['actor_id'] != role['actor_id']:
            self.delivery = None
            return []
        try:
            load_roles(self.path)
        except RoleEditPending:
            return []
        return self._publish(role, updated, mall, slot)

    def _publish_gender(self, role, updated, mall, old_gender, item):
        model = bytes.fromhex(updated['model'])
        duration = ITEM_CD[item]['individual_ms']
        remaining = max(0, min(duration, round((mall.store.state.ready_at.get(item, 0)-mall.store.mono_clock())*1000)))
        cooldown = build_item_cooldown(item, remaining)
        changed = role['model'] != updated['model']
        role.update(model=updated['model'], face_request=updated['face_request'])
        self.gender_delivery = None
        self.delivery = None
        mall._restore()
        packets = [gender_result(0, mall.actor, old_gender, model), *mall.snapshot_packets(), *cooldown]
        if mall.store.state.appearance_unlocks:
            packets.append(appearance_snapshot(mall.store.state, model))
        if changed:
            self.emit('local_role_gender_change', actor=mall.actor, old_gender=old_gender,
                      gender=struct.unpack_from('>i', model)[0])
        return packets

    def handle_gender(self, inner, role, mall, *, unavailable_reason=None):
        """会话以真实状态校验组队/战斗/易容/佳人及主激活门派，并负责发布后的投影刷新。"""
        actor = role['actor_id']
        try:
            model, item, unlocks = decode_gender_request(inner, actor)
        except ValueError:
            return []
        store = mall.store
        old_model = bytes.fromhex(role['model'])
        old_gender = struct.unpack_from('>i', old_model)[0]
        token = sha256(mall.nonce.encode() + b':' + inner).hexdigest()
        receipt_key = 'gender.' + token
        with transaction_lock(store), purchase_save_guard:
            try:
                roles = load_roles(self.path) or ()
                current = next((row for row in roles if row['actor_id'] == actor), None)
                if current is None:
                    raise PurchaseError('角色已不存在。')
                old_model = bytes.fromhex(current['model'])
                old_gender = struct.unpack_from('>i', old_model)[0]
                store.assert_current_save()
                previous = store.state.receipts.get(receipt_key)
                if previous is not None:
                    if current.get('face_request') != token:
                        return []
                    line, = store._receipt_lines(previous)
                    old_gender = int(line['product_id'].removeprefix('gender.'))
                    item, updated = line['template_id'], current
                else:
                    if current['career'] != role['career'] or current['model'] != role['model']:
                        raise PurchaseError('角色资料已变更，请重新登录后再变更体型。')
                    if item not in GENDER_CHANGE_PILLS:
                        raise PurchaseError('请选择照性丹。')
                    if unavailable_reason is not None:
                        raise PurchaseError(unavailable_reason)
                    gender = struct.unpack_from('>i', model)[0]
                    if gender not in GENDER_CHANGE_GENDERS.get(current['career'], ()):
                        raise PurchaseError('当前门派不支持所选体型。')
                    if gender == old_gender:
                        raise PurchaseError('请选择不同于当前角色的体型。')
                    now = store.mono_clock()
                    if now < store.state.ready_at.get(item, 0):
                        raise PurchaseError('照性丹尚在冷却中。')
                    if len(store.state.receipts) >= MAX_RECEIPTS:
                        raise PurchaseError('道具使用回执已满，照性丹未消耗。')
                    proposed = deepcopy(store.state)
                    store._consume_exchange_items(proposed, item, 1)
                    collect(store, proposed, unlocks)
                    validate_skin_change(proposed, old_model, model)
                    # 复用既有回执行保存原体型，不给角色档增加字段。
                    marker = Offer(f'gender.{old_gender}', item, 1, 'points', 0, store.policies[item].allowed_flags[0])
                    proposed.receipts[receipt_key] = {'lines': [dict(asdict(marker), quantity=1)]}
                    cd_sec = 5.0 if os.environ.get('TD_FAST_MOVEMENT') == '1' else ITEM_CD[item]['individual_ms']/1000
                    proposed.ready_at[item] = now + cd_sec
                    build_item_cooldown(item)  # 提交前确认公共CD编码可用。
                    updated = dict(current, model=model.hex(), face_request=token)
                    encoded = encode_roles([updated if row['actor_id'] == actor else row for row in roles])
                    try:
                        commit_role_edit(store, proposed, encoded)
                    except RoleEditPending:
                        self.gender_delivery = updated, old_gender, item
                        raise
            except RoleEditPending as error:
                return [build_system_chat(str(error), server_time=int(store.wall_clock()))]
            except (OSError, ValueError) as error:
                message = '体型变更暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [gender_result(REJECTED, actor, old_gender, old_model),
                        build_system_chat(message, server_time=int(store.wall_clock()))]
            return self._publish_gender(role, updated, mall, old_gender, item)

    def handle(self, inner, role, mall):
        actor = role['actor_id']
        try:
            model, item, unlocks, slot, name = decode_request(inner, actor)
        except ValueError:
            return []
        store = mall.store
        old_model = bytes.fromhex(role['model'])
        token = sha256(mall.nonce.encode() + b':' + inner).hexdigest()
        with transaction_lock(store), purchase_save_guard:
            try:
                roles = load_roles(self.path) or ()
                current = next((row for row in roles if row['actor_id'] == actor), None)
                if current is None:
                    raise PurchaseError('角色已不存在。')
                old_model = bytes.fromhex(current['model'])
                if current.get('face_request') == token:
                    return self._publish(role, current, mall, slot)
                if token in self.completed:
                    return []
                live_mode = os.environ.get('TD_FAST_MOVEMENT') == '1'
                old_gender = struct.unpack_from('>i', old_model)[0]
                new_gender = struct.unpack_from('>i', model)[0]
                cross_body_plan = False
                use_free_face = False
                if live_mode:
                    import native_body_type_switch
                    if new_gender != old_gender:
                        if slot != -1 and native_body_type_switch.is_unlocked(self.path, current, new_gender):
                            cross_body_plan = True
                        else:
                            raise PurchaseError('请先解锁对应体型，并选择脸型方案槽位保存。')
                    if native_body_type_switch.free_face_count(self.path, current, new_gender) > 0 and item in (0, PILL):
                        use_free_face = True
                if not use_free_face and item != PILL:
                    raise PurchaseError('请选择洗颜丸，并保留角色的原体型。')
                if not cross_body_plan and model[:4] != old_model[:4]:
                    raise PurchaseError('请选择洗颜丸，并保留角色的原体型。')
                if slot != -1:
                    plans = native_face_plan.load(self.path, actor)
                    if slot not in plans['unlocked']:
                        if live_mode and 1 <= slot <= native_face_plan.MAX_SLOTS:
                            plans = dict(plans, unlocked=sorted(set(plans['unlocked']) | {slot}))
                        else:
                            raise PurchaseError('所选脸型槽位尚未开放。')
                proposed = deepcopy(store.state)
                if not use_free_face:
                    try:
                        store._consume_exchange_items(proposed, PILL, 1)
                    except PurchaseError as error:
                        raise PurchaseError('背包中没有洗颜丸。') from error
                try:
                    collect(store, proposed, unlocks)
                except PurchaseError as error:
                    if str(error) == 'Insufficient exchange items':
                        raise PurchaseError('解锁材料不足。') from error
                    raise
                if not cross_body_plan:
                    validate_skin_change(proposed, old_model, model)
                saved_model = old_model if cross_body_plan else model
                updated = dict(current, model=saved_model.hex(), face_request=token)
                encoded = encode_roles([updated if row['actor_id'] == actor else row for row in roles])
                plan_previous = None
                if slot != -1:
                    plan_previous = native_face_plan.raw(self.path, actor)
                    native_face_plan.write(self.path, actor,
                                           native_face_plan.with_plan(plans, slot, name, model))
                try:
                    commit_role_edit(store, proposed, encoded)
                except RoleEditPending:
                    self.delivery = updated, slot
                    raise
                except BaseException:
                    if slot != -1:
                        native_face_plan.restore(self.path, actor, plan_previous)
                    raise
                if use_free_face:
                    import native_body_type_switch
                    native_body_type_switch.consume_free_face(self.path, updated, new_gender)
                out_packets = self._publish(role, updated, mall, slot)
                if use_free_face or cross_body_plan:
                    import native_body_type_switch
                    out_packets.append(native_body_type_switch.sync_packet(role, self.path))
                return out_packets
            except RoleEditPending as error:
                return [build_system_chat(str(error), server_time=int(store.wall_clock()))]
            except (OSError, ValueError) as error:
                message = '捏脸暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [result(REJECTED, old_model, slot), build_system_chat(message, server_time=int(store.wall_clock()))]
