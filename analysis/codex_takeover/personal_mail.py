"""Portable local mail with durable, single-owner attachment escrow."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import re

import family_drunk_mail_protocol as wire
from native_items import NormalItem, item_wire
from native_role_store import load_roles
from pet_lifetime import require_alive
from role_appearance_store import store_path


KEY = 'personal_mail'
MAIL_SKILL = 10021
MAIL_PREFIX = 0x7b << 48
NO_EXPIRY = 2**31 - 1
TRANSFER_SAVE_VERSION = 190
CHARGE_SAVE_VERSION = 191


def initial():
    return {'inbox': {}, 'sent': {}}


def load(progress, version):
    if KEY not in progress:
        return initial()
    if version < TRANSFER_SAVE_VERSION:
        raise ValueError('个人邮件要求角色存档版本190')
    mail = progress[KEY]
    if version < CHARGE_SAVE_VERSION and type(mail) is dict and type(mail.get('inbox')) is dict:
        inbox = {}
        for key, msg in mail['inbox'].items():
            if type(msg) is not dict or 'charge' in msg or msg.get('kind') == 3:
                raise ValueError('旧版个人邮件记录无效')
            inbox[key] = dict(msg, charge=0)
        return dict(mail, inbox=inbox)
    return mail


def validate(progress, actor):
    from native_purchase_store import MAX_MONEY
    from social_state import _integer, _text

    if type(progress) is not dict or progress.keys() != initial().keys():
        raise ValueError('个人邮件存档结构无效')
    inbox, sent = progress['inbox'], progress['sent']
    if type(inbox) is not dict or len(inbox) > wire.MAX_MAIL or type(sent) is not dict or len(sent) > 4096:
        raise ValueError('个人邮件存档超过容量')
    for token, mail_id in sent.items():
        if re.fullmatch('[0-9a-f]{64}', token) is None:
            raise ValueError('个人邮件回执无效')
        _integer(mail_id, MAIL_PREFIX, MAIL_PREFIX+(1<<48)-1, KEY)
    for key, msg in inbox.items():
        if (re.fullmatch('007b[0-9a-f]{12}', key) is None or type(msg) is not dict
                or msg.keys() != {'sender_id', 'sender', 'title', 'text', 'sent', 'read_at',
                                 'kind', 'attachments', 'charge'}):
            raise ValueError('个人邮件记录无效')
        _integer(msg['sender_id'], 1, 2**64-1, KEY)
        if msg['sender_id'] == actor:
            raise ValueError('个人邮件收件人与发件人相同')
        for name, size in (('sender', 31), ('title', 63), ('text', 1023)):
            _text(msg[name], size, KEY)
        _integer(msg['sent'], 1, NO_EXPIRY, KEY)
        _integer(msg['read_at'], msg['sent'] if msg['read_at'] else 0, NO_EXPIRY, KEY)
        _integer(msg['kind'], 1, 3, KEY)
        charge = msg['charge']
        _integer(charge, 0, MAX_MONEY, KEY)
        items = msg['attachments']
        if (type(items) is not list or len(items) > wire.ATTACHMENTS or msg['kind'] == 1 and items
                or msg['kind'] != 1 and not any(items) and not msg['read_at']
                or any(item is not None and type(item) is not dict for item in items)
                or bool(charge) != (msg['kind'] == 3 and any(items))
                or charge and not all(items)):
            raise ValueError('个人邮件附件记录无效')


def attachment_guids(state):
    return {item['guid'] for msg in state.social[KEY]['inbox'].values()
            for item in msg['attachments'] if item is not None}


def validate_items(store, state, used):
    from native_purchase_store import PurchaseError, integer

    for msg in state.social[KEY]['inbox'].values():
        for item in store._items([item for item in msg['attachments'] if item is not None]):
            policy = store.policies.get(item.template_id)
            kind = 'normal' if type(item) is NormalItem else 'equipment'
            if (policy is None or policy.kind != kind or item.container != 2 or item.flags != 0
                    or item.guid in used or item.guid in state.fashion_palettes):
                raise PurchaseError('个人邮件附件实例无效')
            integer(item.guid, 1, 2**64-1, '个人邮件附件编号')
            if kind == 'normal':
                integer(item.count, 1, policy.stack_limit, '个人邮件附件数量')
            else:
                integer(item.durability, 0, policy.durability, '个人邮件装备耐久')
            item_wire(item)
            used.add(item.guid)


def rows(store):
    for key, msg in store.state.social[KEY]['inbox'].items():
        records = msg['attachments']
        loaded = iter(store._items([item for item in records if item is not None]))
        items = [None if item is None else next(loaded) for item in records]
        yield dict(msg, id=int(key, 16), expires=NO_EXPIRY, claimed=not any(items),
                   exact_attachments=items, personal=True)


def require_service(mailbox, now):
    from native_purchase_store import PurchaseError

    identity = mailbox.c.identity
    if identity is not None:
        pets = identity.pets
        try:
            pets._scope()
        except ValueError as error:
            raise PurchaseError(str(error)) from error
        for pet in pets.state['owned'].values():
            if not pet['status_mask'] & 1 or not any(
                    skill['skill_id'] == MAIL_SKILL for skill in pet['common_skills']):
                continue
            try:
                require_alive(pet, now)
            except ValueError:
                continue
            return
    raise PurchaseError('请启用宠物的随身邮件技能。')


def send(mailbox, command, inner, now):
    from family_warehouse import reward_guid
    from native_purchase_store import (
        FamilySavePending, MAX_MONEY, PurchaseError, PurchaseStore, commit_family_saves, purchase_save_guard,
        row, transaction_lock,
    )

    store, mall, role = mailbox.store, mailbox.mall, mailbox.role
    charge_kind, charge = command['charge']
    kind = 3 if charge else 2 if command['attachments'] else 1
    if ((command['entry'], command['entry_param'], command['mail_id'], command['subtype']) != (2, 0, 0, 0)
            or command['money'] or command['mail_type'] != kind):
        raise PurchaseError('无效随身邮件类型或附件。')
    if charge_kind != 0 or charge > MAX_MONEY or charge and not command['attachments']:
        raise PurchaseError('货到付款金额或附件无效。')
    with mailbox.c.social.lock, transaction_lock(store), purchase_save_guard:
        require_service(mailbox, now)
        store.assert_current_save()
        token = hashlib.sha256(mall.nonce.encode() + inner).hexdigest()
        sent = store.state.social[KEY]['sent']
        if token in sent:
            return [wire.write_result(sent[token]), *mall.snapshot_packets(), mall.money()]
        roles = load_roles(store.path.parent/'offline_roles.json') or ()
        peer_role = next((entry for entry in roles
                          if entry['name'] == command['receiver']), None)
        if (peer_role is None or peer_role['actor_id'] == mall.actor
                or command['receiver_id'] not in (0, peer_role['actor_id'])):
            raise PurchaseError('收件角色不存在或不能向自己发信。')
        if not command['title'].strip() or not command['text'].strip():
            raise PurchaseError('邮件标题和正文不能为空。')
        peer_id = peer_role['actor_id']
        peer_path = store_path(store.path.parent, peer_id)
        if not peer_path.is_file():
            raise PurchaseError('收件角色还没有可用的角色存档。')
        peer = PurchaseStore(peer_path, peer_id, store.policies,
                             wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        inbox = peer.state.social[KEY]['inbox']
        if len(inbox) >= wire.MAX_MAIL or len(sent) >= 4096:
            raise PurchaseError('收件箱或发件记录已满。')
        positions = dict(command['attachments'])
        if len(positions) != len(command['attachments']):
            raise PurchaseError('邮件附件位置重复。')
        draft = deepcopy(store.state)
        peer_draft = deepcopy(peer.state)
        current = {item.position: item for item in draft.items}
        used = peer.inventory_guids(peer_draft)
        attachments = []
        for slot, guid in positions.items():
            item = current.get(slot)
            if (item is None or guid not in (0, item.guid) or item.flags != 0
                    or item.expire_time or item.expire_duration
                    or type(item) is NormalItem and item.pet_pro is not None):
                raise PurchaseError('附件已移动、绑定或带有时效。')
            draft.items.remove(item)
            item = replace(item, guid=reward_guid(used)) if item.guid in used else item
            used.add(item.guid)
            attachments.append(row(item))
        fee = 100 * (1 + len(attachments))
        if draft.wallets.get('silver', 0) < fee:
            raise PurchaseError('银两不足以支付邮费。')
        draft.wallets['silver'] -= fee
        mail_id = MAIL_PREFIX | int(token[:12], 16)
        key = f'{mail_id:016x}'
        if key in inbox:
            raise PurchaseError('邮件编号已存在。')
        message = dict(sender_id=mall.actor, sender=role['name'], title=command['title'],
                       text=command['text'], sent=now, read_at=0, kind=kind,
                       attachments=attachments, charge=charge)
        draft.social[KEY]['sent'][token] = mail_id
        peer_draft.social[KEY]['inbox'][key] = message
        if f'{peer_id:016x}' in draft.social['personal_friends']:
            from achievement_events import record
            record(draft,137)
        packets = mall.snapshot_packets(draft)
        try:
            commit_family_saves(store.path.parent, [(store, draft), (peer, peer_draft)])
        except FamilySavePending:
            # The existing journal is durable and both in-memory copies already reflect it.
            mailbox.emit('personal_mail_save_recovery_pending', actor=mall.actor, mail=mail_id)
        mall._restore()
        return [wire.write_result(mail_id), *packets, mall.money()]


def update(mailbox, incoming, now, mode, slot):
    from family_warehouse import place_reward
    from native_purchase_store import (
        FamilySavePending, MAX_MONEY, PurchaseError, PurchaseStore, commit_family_saves, purchase_save_guard,
        transaction_lock,
    )

    store, mall = mailbox.store, mailbox.mall
    with mailbox.c.social.lock, transaction_lock(store), purchase_save_guard:
        store.assert_current_save()
        draft = deepcopy(store.state)
        mail_id = incoming['id']
        message = draft.social[KEY]['inbox'].get(f'{mail_id:016x}')
        if message is None:
            raise PurchaseError('邮件不存在或已删除。')
        attachments = message['attachments']
        charge = message['charge'] if mode is not None else 0
        if mode == wire.CLAIM_MONEY:
            raise PurchaseError('这封邮件没有可单独领取的钱款。')
        if charge and mode != wire.CLAIM_ITEMS:
            raise PurchaseError('请确认货到付款后领取全部附件。')
        items = []
        if mode is not None:
            selected = attachments if slot is None else attachments[slot:slot+1]
            items = [item for item in selected if item is not None]
        message['read_at'] = message['read_at'] or max(now, message['sent'])
        if items:
            require_service(mailbox, now)
            if charge and draft.wallets.get('silver', 0) < charge:
                raise PurchaseError('银两不足以支付货到付款。')
            for item in store._items(items):
                if not place_reward(draft, item, store.policies):
                    raise PurchaseError('Bag is full')
            if slot is not None:
                attachments[slot] = None
            if slot is None or not any(attachments):
                attachments.clear()
        if charge:
            sender_id = message['sender_id']
            sender_path = store_path(store.path.parent, sender_id)
            if not sender_path.is_file():
                raise PurchaseError('发件角色存档不可用，附件仍在邮件中。')
            sender = PurchaseStore(sender_path, sender_id, store.policies,
                                   wall_clock=store.wall_clock, mono_clock=store.mono_clock)
            sender_draft = deepcopy(sender.state)
            balance = sender_draft.wallets.get('silver', 0) + charge
            if balance > MAX_MONEY:
                raise PurchaseError('发件人银两超过余额上限，附件仍在邮件中。')
            sender_draft.wallets['silver'] = balance
            draft.wallets['silver'] -= charge
            message['charge'] = 0
        packets = mall.snapshot_packets(draft) if items else []
        if draft != store.state:
            changes = [(store, draft)]
            if charge:
                changes.append((sender, sender_draft))
            try:
                commit_family_saves(store.path.parent, changes)
            except FamilySavePending:
                mailbox.emit('personal_mail_save_recovery_pending', actor=mall.actor, mail=mail_id)
            mall._restore()
        if charge:
            packets.append(mall.money())
        if mode is None:
            row = dict(incoming, read_at=message['read_at'])
            return [wire.read_mail(mall.actor, mailbox.role['name'], row)]
        if items:
            mailbox.emit('personal_mail_attachment_claimed', actor=mall.actor, mail=mail_id)
        return [*packets, wire.claim_result(mail_id)]


def delete(mailbox, ids):
    from native_purchase_store import (
        FamilySavePending, PurchaseError, commit_family_saves, purchase_save_guard, transaction_lock,
    )

    if any(mail_id >> 48 != MAIL_PREFIX >> 48 for mail_id in ids):
        raise PurchaseError('当前只能删除个人邮件。')
    store = mailbox.store
    with mailbox.c.social.lock, transaction_lock(store), purchase_save_guard:
        store.assert_current_save()
        draft = deepcopy(store.state)
        inbox = draft.social[KEY]['inbox']
        keys = {f'{mail_id:016x}' for mail_id in ids}
        for key in keys & inbox.keys():
            message = inbox[key]
            if any(message['attachments']) or message['charge']:
                raise PurchaseError('请先领取邮件中的附件。')
            del inbox[key]
        if draft != store.state:
            try:
                commit_family_saves(store.path.parent, [(store, draft)])
            except FamilySavePending:
                mailbox.emit('personal_mail_save_recovery_pending', actor=mailbox.mall.actor, mails=ids)
            mailbox.unread_gifts.difference_update(ids)
    return [wire.delete_result()]
