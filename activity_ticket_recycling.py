"""Expired 问鼎天峰 tickets and their bound-point recovery mail."""

from copy import deepcopy
from datetime import datetime
from hashlib import sha256

from mall_period_policy import LOCAL_TIME
from native_items import NormalItem
from original_bag_layout import MAX_TOTAL_SLOTS

TICKETS = {1002722: '云峰令', 1002723: '苍峰令', 1002724: '天峰令'}
CLOSES_AT = int(datetime(2026, 11, 4, tzinfo=LOCAL_TIME).timestamp())
BOUND_POINTS_KIND = 2
POINTS_PER_TICKET = 600


def validate(mailbox):
    if type(mailbox) is not list:
        raise ValueError('无效活动券回收邮件')
    for row in mailbox:
        if type(row) is not dict or row.keys() != {'counts', 'sent', 'read_at', 'claimed'}:
            raise ValueError('无效活动券回收记录')
        counts, sent, read = row['counts'], row['sent'], row['read_at']
        if (type(counts) is not list or len(counts) != len(TICKETS)
                or any(type(n) is not int or not 0 <= n <= MAX_TOTAL_SLOTS * 65535 for n in counts)
                or not 0 < sum(counts) <= MAX_TOTAL_SLOTS * 65535):
            raise ValueError('无效活动券回收数量')
        if (type(sent) is not int or not CLOSES_AT <= sent < 2**31 - 1
                or type(read) is not int or read and not sent <= read < 2**31
                or type(row['claimed']) is not bool or row['claimed'] and not read):
            raise ValueError('无效活动券回收邮件状态')


def stage(state, now):
    if now < CLOSES_AT:
        return None
    tickets = [item for item in state.items if type(item) is NormalItem and item.subtype == 0
               and item.template_id in TICKETS]
    if not tickets:
        return None
    counts = [sum(item.count for item in tickets if item.template_id == tid) for tid in TICKETS]
    captured = {item.guid for item in tickets}
    draft = deepcopy(state)
    draft.items = [item for item in draft.items if item.guid not in captured]
    draft.activity_ticket_mail.append(dict(counts=counts, sent=now, read_at=0, claimed=False))
    return draft


def incoming(mailbox, actor, lifetime, now):
    rows = []
    for index, record in enumerate(mailbox):
        sent = record['sent']
        expires = min(2**31 - 1, sent + lifetime)
        if now >= expires:
            continue
        key = sha256(f'tianfeng-ticket-recycle:{actor}:{index}'.encode('ascii')).digest()
        mail_id = (1 << 48) | int.from_bytes(key[:6], 'big')
        counts = record['counts']
        detail = '、'.join(f'{name}×{n}' for name, n in zip(TICKETS.values(), counts) if n)
        amount = POINTS_PER_TICKET * sum(counts)
        rows.append(dict(record, id=mail_id, sender='系统', title='问鼎天峰活动券回收',
                         text=f'本期活动已结束，已回收{detail}，请领取{amount}绑定点券。',
                         expires=expires, attachments=(), money_attachments=((BOUND_POINTS_KIND, amount),),
                         recycled_ticket_batch=index))
    return rows
