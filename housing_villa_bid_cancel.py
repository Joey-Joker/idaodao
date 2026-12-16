"""预共建成员退出竞拍：按原费用档扣费，退款与撤销出价原子保存。"""
import struct

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_protocol as wire
from native_purchase_store import PurchaseError, _replace_purchase_bytes, integer, purchase_save_guard, transaction_lock

NOT_HIGHEST = -7812611
NOT_MEMBER = -7812556


def fee(price):
    terms = catalog.bid_terms()
    bands = zip(*(map(int, terms[key].split(';')) for key in
                  ('iCancelBidPriceFrom', 'iCancelBidPriceTo', 'iCancelBidFeeRate')), strict=True)
    rate = next(rate for low, high, rate in bands if low <= price and (not high or price <= high))
    return price * rate // 100


def validate(rows, epoch, refunds):
    from native_purchase_store import MAX_MONEY

    if type(rows) is not dict:
        raise PurchaseError('别业退拍账本无效')
    terms = catalog.bid_terms()
    duration = terms['iFreeBidTime']*60
    delay = terms['iBidDelayTime']*60*terms['iBidDelayMaxTimes']
    for key, row in rows.items():
        if (type(key) is not str or not key.isascii() or not key.isdecimal()
                or str(int(key)) != key or int(key) not in catalog.local_lands()
                or type(row) is not list or len(row) != 6):
            raise PurchaseError('别业退拍记录无效')
        actor, price, begin, end, at, mail = row
        integer(actor, 1, 2**64-1, '别业退拍角色')
        integer(price, 1, MAX_MONEY, '别业退拍价格')
        integer(begin, epoch, auction.MAX_TIME-duration-delay, '别业退拍轮次')
        integer(end, begin+duration, begin+duration+delay, '别业退拍截止')
        integer(at, begin, end-1, '别业退拍时间')
        integer(mail, auction.MAIL_PREFIX+1, auction.MAIL_PREFIX+len(refunds), '别业退拍邮件')
        record = refunds.get(str(mail))
        if record is None or record[:3] != [actor, price-fee(price), at] or record[5:] != ['bid_withdrawal']:
            raise PurchaseError('别业退拍与退款邮件不一致')


def handle(housing, packet):
    from housing_villa_directory import land_row
    from housing_villa_union_state import membership
    from skill_protocol import response

    store = housing.store
    try:
        land, = struct.unpack('>Q', wire.body(wire.BID_CANCEL, store.actor, packet))
    except (ValueError, struct.error):
        return []
    with transaction_lock(store), purchase_save_guard:
        error = 0
        changed = False
        try:
            state = auction.world_state(store)
            now = int(store.wall_clock())
            if land not in catalog.local_lands():
                error = auction.LAND_NOT_FOUND
            elif state is None:
                error = auction.NOT_OPEN
            else:
                current = state['lots'].get(str(land))
                old = state['withdrawals'].get(str(land))
                if current is None and old is not None and old[0] == store.actor:
                    return [wire.transfer_result(wire.BID_CANCEL_REPLY, land, 0)]
                if current is None or current[0] != store.actor:
                    error = NOT_HIGHEST
                elif current[4]:
                    error = auction.NOT_OPEN
                elif membership(state, store.actor) is None:
                    error = NOT_MEMBER
                else:
                    actor, price, begin, end, _ = current
                    mail = auction.MAIL_PREFIX+len(state['refunds'])+1
                    state['refunds'][str(mail)] = [actor, price-fee(price), now, 0, False, 'bid_withdrawal']
                    state['withdrawals'][str(land)] = [actor, price, begin, end, now, mail]
                    del state['lots'][str(land)]
                    _replace_purchase_bytes(store.path.parent / auction.WORLD_FILE, auction.encode_world(state))
                    changed = True
        except (OSError, PurchaseError) as failure:
            housing.mall.emit('villa_bid_cancel_failed', actor=store.actor, land=land, reason=str(failure))
            error = auction.SAVE_FAILED
        packets = [wire.transfer_result(wire.BID_CANCEL_REPLY, land, error)]
        if changed:
            packets.append(response(wire.BID_NOTICE, land_row(state, land, now, store.actor)))
        return packets
