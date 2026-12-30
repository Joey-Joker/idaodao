"""成就物品奖励进入既有系统邮箱，领取与背包在同次事务提交。"""
from hashlib import sha256

from achievement_catalog import catalog
from native_purchase_store import Offer, PurchaseError, transaction_lock
from native_items import NormalItem, EquipmentItem

MAIL_PREFIX = 0x7D << 48


def rows(store):
    from title_item_catalog import resources
    from native_item_lifetime import initial_fields
    mail_lifetimes=resources()['mail_begin_lifetimes']
    state,actor=store.state,store.actor
    for key, record in state.achievements.get('mail', {}).items():
        digest = sha256(f'achievement:{actor}:{key}'.encode()).digest()
        mail_id=(0x7D << 48) | int.from_bytes(digest[:6], 'big')
        attachments=[]
        for i,(tid,count,flags) in enumerate(record['items']):
            policy=store.policies[tid]
            expiry,duration=initial_fields(tid,record['sent'])if str(tid)in mail_lifetimes else(0,0)
            attachments.append(None if record['taken'] & (1 << i) else
                               NormalItem(tid,mail_id+i,count,i,flags=flags,expire_time=expiry,expire_duration=duration) if policy.kind=='normal' else
                               EquipmentItem(tid,mail_id+i,i,policy.durability,flags=flags))
        yield dict(record, id=mail_id,
                   sender='成就奖励', title=catalog()['definitions'][key]['strAchvName'],
                   text='恭喜达成成就，请领取奖励。', expires=2**31 - 1,
                   attachments=tuple((tid, count) for tid, count, flags in record['items']),
                   attachment_flags={tid: flags for tid, count, flags in record['items']}, achievement=key,
                   exact_attachments=tuple(attachments))


def update(store, draft, row, now, claim, slot):
    from title_item_catalog import resources
    mail_lifetimes=resources()['mail_begin_lifetimes']
    record = draft.achievements['mail'][row['achievement']]
    selected=((1 << len(record['items']))-1 if slot is None else 1 << slot) & ~record['taken'] if claim else 0
    granted = bool(selected)
    if granted:
        for i,(tid, count, flags) in enumerate(record['items']):
            if not selected & (1 << i):
                continue
            offer = Offer('achievement.mail.' + row['achievement'], tid, count, 'points', 0, flags)
            store._offer(offer)
            store._deliver(draft, offer, 1,mail_sent=record['sent']if str(tid)in mail_lifetimes else None)
        record['taken'] |= selected
        record['claimed'] = record['taken'] == (1 << len(record['items']))-1
    record['read_at'] = record['read_at'] or max(now, record['sent'])
    return record, granted


def delete(mailbox, ids):
    import copy
    import family_drunk_mail_protocol as wire

    store = mailbox.store
    with transaction_lock(store):
        store.assert_current_save()
        id_to_key = {row['id']: row['achievement'] for row in rows(store)}
        draft = copy.deepcopy(store.state)
        inbox = draft.achievements.get('mail', {})
        for mail_id in ids:
            key = id_to_key.get(mail_id)
            if key is None or key not in inbox:
                continue
            if not inbox[key].get('claimed'):
                raise PurchaseError('请先领取邮件中的附件。')
            del inbox[key]
        if draft != store.state:
            store._commit(draft)
            mailbox.unread_gifts.difference_update(ids)
    return [wire.delete_result()]
