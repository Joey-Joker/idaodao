"""Compensation defined by the original deletion rules for retired materials."""

from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256

from native_items import NormalItem
from original_bag_layout import MAX_TOTAL_SLOTS


BOUND_SILVER = 1
MAX_BOUND_SILVER = 500000000000  # Original bound-silver balance cap for levels 1–200.
MAX_BATCH = MAX_TOTAL_SLOTS * 50000


@dataclass(frozen=True)
class Compensation:
    name: str
    mail_template: int
    rate: int
    reward_item: int = 0
    batch_limit: int = MAX_BATCH


# ItemTable bNeedDelete and linked CommonRewardPttTable rows 1904580/1, 1904810–3.
RULES = {
    1083911: Compensation('问心之魄', 10007, 10000),
    1083912: Compensation('无念之魄', 10008, 20000, batch_limit=MAX_BOUND_SILVER // 20000),
    180901: Compensation('冶玲珑·初', 10001, 1000),
    180902: Compensation('冶玲珑·深', 10002, 5000),
    1083921: Compensation('惜心之引', 10009, 1, 1083004, 9999),
    450041001: Compensation('鉴赏之心', 10006, 1, 18020005, 50000),
}


def validate(records):
    if type(records) is not list:
        raise ValueError('退役道具补偿邮件存档无效')
    for row in records:
        if type(row) is not dict or row.keys() != {'item', 'count', 'sent', 'read_at', 'claimed'}:
            raise ValueError('退役道具补偿邮件记录无效')
        item, count, sent, read, claimed = (row[k] for k in ('item', 'count', 'sent', 'read_at', 'claimed'))
        if (type(item) is not int or item not in RULES or type(count) is not int
                or not 0 < count <= RULES[item].batch_limit or type(sent) is not int or not 0 < sent < 2**31 - 1
                or type(read) is not int or read and not sent <= read < 2**31 - 1
                or type(claimed) is not bool or claimed and not read):
            raise ValueError('退役道具补偿邮件字段无效')


def stage(state, now):
    counts = dict.fromkeys(RULES, 0)
    kept = []
    for item in state.items:
        if type(item) is NormalItem and item.subtype == 0 and item.template_id in RULES:
            counts[item.template_id] += item.count
        else:
            kept.append(item)
    if not any(counts.values()):
        return None
    draft = deepcopy(state)
    draft.items = kept
    for tid, count in counts.items():
        limit = RULES[tid].batch_limit
        draft.meridian_compensation_mail.extend(
            dict(item=tid, count=min(limit, count-start), sent=now, read_at=0, claimed=False)
            for start in range(0, count, limit))
    return draft


def incoming(records, actor):
    for index, row in enumerate(records):
        rule = RULES[row['item']]
        digest = sha256(f'meridian-item-compensation:{actor}:{index}'.encode('ascii')).digest()
        mail_id = (1 << 48) | int.from_bytes(digest[:6], 'big')
        amount = rule.rate * row['count']
        message = dict(row, id=mail_id, sender='系统', title=f'删除{rule.name}系统补偿邮件',
                       mail_template=rule.mail_template, expires=2**31 - 1, attachments=(),
                       text=f'已回收{rule.name}×{row["count"]}，请领取邮件补偿。', meridian_compensation_batch=index)
        if rule.reward_item:
            message.update(attachments=((rule.reward_item, amount),), attachment_flags={rule.reward_item: 1})
        else:
            message['money_attachments'] = ((BOUND_SILVER, amount),)
        yield message


def claim_reward(store, draft, row):
    from native_purchase_store import Offer, PurchaseError

    if row['attachments']:
        (item, count), = row['attachments']
        offer = Offer(f'compensation.retired.{item}', item, count, 'points', 0, row['attachment_flags'][item])
        store._offer(offer)
        store._deliver(draft, offer, 1)
    else:
        (_, amount), = row['money_attachments']
        balance = draft.wallets['bound_silver'] + amount
        if balance > MAX_BOUND_SILVER:
            raise PurchaseError('碎银超过余额上限，补偿仍在邮件中。')
        draft.wallets['bound_silver'] = balance
