"""帮派竞拍、押款和成交邮件。"""
import copy
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import struct

from actor_activity_state import DAY
from build_create_role_probe import Reader
from family_feitian import AUCTION_ITEM as FEITIAN_ITEM, auction_count
from family_drunk_state import rank_cutoff
from family_gift_depot import rules, weekly_awards
import family_xiaoye_sales as xiaoye
from family_xiaoye_mail import latest_closed, sent_at
from native_items import NormalItem, item_wire
from skill_protocol import request_body, response
from weekly_calendar_state import week_start


QUERY_REQ, QUERY_RSP = 0x7725, 0x7726
BID_REQ, BID_RSP = 0x7729, 0x772a
PRICE_EXCEEDED = 0x772f
CLEAR_BIDS_REQ, CLEAR_BIDS_RSP = 0x7731, 0x7732
MY_BIDS_REQ, MY_BIDS_RSP = 0x7733, 0x7734
MAX_ROWS = 50
LOCAL_REJECT = -120008
FAMILY_TAB = 1
AUCTION_CATEGORY_BITS = 40
QUALITY_SHIFT = 56
SORT_PRICE, SORT_TIME = 1, 2
DRUNK_ITEM = 1083009
PAGE_NAME = '《威如天狱》残页包'
ITEM_NAMES = {DRUNK_ITEM: PAGE_NAME}
XIAOYE_ITEMS = {int(tid): config for tid, config in xiaoye.rules()['items'].items()}
ITEM_NAMES.update((tid, config['name']) for tid, config in XIAOYE_ITEMS.items())
FAMILY_POINTS = 'family_points'


def item_config(template=DRUNK_ITEM):
    if template == DRUNK_ITEM:
        return rules()['drunk_weekly_sell']['auction_item']
    return XIAOYE_ITEMS[template]


def initial():
    return {'bids': {}, 'refunded': [], 'payouts': {}, 'cleared': []}


def validate(state):
    from social_state import _hex, _id_key, _integer

    if type(state) is not dict or set(state) != initial().keys() or type(state['bids']) is not dict:
        raise ValueError('无效帮派拍卖存档')
    configs = (item_config(), *XIAOYE_ITEMS.values())
    start_price = min(config['start_price'] for config in configs)
    top_price = max(config['top_price'] for config in configs)
    for key, row in state['bids'].items():
        _hex(key, 64, 'auction.bid')
        if type(row) is not list or len(row) != 5:
            raise ValueError('无效帮派出价回执')
        record, sequence, at, price, family_points = row
        _integer(record, 1, 2**64 - 1, 'auction.record')
        _integer(sequence, 1, 2**31 - 1, 'auction.sequence')
        _integer(at, 1, 2**31 - 1, 'auction.at')
        _integer(price, start_price, top_price, 'auction.price')
        _integer(family_points, 0, price, 'auction.family_points')
    refunded = state['refunded']
    if (type(refunded) is not list or any(type(key) is not str or key not in state['bids'] for key in refunded)
            or len(set(refunded)) != len(refunded)):
        raise ValueError('无效帮派拍卖退款回执')
    records = {row[0] for row in state['bids'].values()}
    cleared = state['cleared']
    if (type(cleared) is not list or any(type(record) is not int or record not in records for record in cleared)
            or len(set(cleared)) != len(cleared)):
        raise ValueError('无效帮派拍卖历史清除记录')
    payouts = state['payouts']
    if type(payouts) is not dict:
        raise ValueError('无效帮派拍卖分红回执')
    for key, row in payouts.items():
        _id_key(key, 'auction.payout')
        if type(row) is not list or len(row) != 5:
            raise ValueError('无效帮派拍卖分红明细')
        sent, bound, family_points, points, read = row
        _integer(sent, 1, 2**31 - 1, 'auction.payout.sent')
        for amount in (bound, family_points, points):
            _integer(amount, 0, top_price, 'auction.payout.share')
        if not 0 < bound + family_points + points <= top_price or (bound and points):
            raise ValueError('帮派拍卖分红金额冲突')
        _integer(read, sent if read else 0, 2**31 - 1, 'auction.payout.read')


def mail_id(record):
    digest = sha256(f'family-auction-mail:{record}'.encode()).digest()
    return (1 << 48) | int.from_bytes(digest[:6], 'big')


@dataclass
class Lot:
    record: int
    guild: int
    opened: int
    expires: int
    price: int
    template: int = DRUNK_ITEM
    bidder: int = 0
    sequence: int = 0
    at: int = 0
    family_points: int = 0
    finalized: bool = False
    participants: tuple = ()
    king_fighters: tuple = ()
    activity: str = 'drunk'

    def open_at(self, now):
        return not self.finalized and self.opened <= now < self.expires

    def accepts(self, price, at, config):
        minimum = self.price if not self.bidder else (self.price * (100 + config['bid_percent']) + 99) // 100
        return (self.open_at(at) and at >= self.at
                and min(minimum, config['top_price']) <= price <= config['top_price'])

    def bid(self, actor, sequence, at, price, config):
        self.bidder, self.sequence, self.at, self.price = actor, sequence, at, price
        self.expires = at if price == config['top_price'] else max(self.expires, at + config['extra_seconds'])


def lot_view(actors):
    config = item_config()
    lots = {}
    for key, award in sorted(weekly_awards(actors).items()):
        guild, week = int(key[:16], 16), int(key[17:])
        opened = rank_cutoff(week)
        for index in range(award['sale'][1]):
            record = int.from_bytes(sha256(f'family-auction:{key}:{index}'.encode()).digest()[:8], 'big')
            if record in lots:
                raise ValueError('帮派拍品编号重复')
            lots[record] = Lot(record, guild, opened, opened + config['hours'] * 3600, config['start_price'])
    for social in actors.values():
        for key, award in social['feitian_sales'].items():
            for point, (health, present, king_fighters) in award['bosses'].items():
                opened = social['feitian_damage'][key][point][2]
                config = item_config(FEITIAN_ITEM)
                for index in range(auction_count(health)):
                    record = int.from_bytes(sha256(f'feitian-auction:{key}:{point}:{index}'.encode()).digest()[:8], 'big')
                    if record in lots:
                        raise ValueError('帮派拍品编号重复')
                    lots[record] = Lot(record, award['guild'], opened, opened + config['hours'] * 3600,
                                       config['start_price'], FEITIAN_ITEM, participants=tuple(present),
                                       king_fighters=tuple(king_fighters), activity='feitian')
    packages = xiaoye.rules()['packages']
    for key, groups in xiaoye.settled_sales(actors).items():
        kind, guild, period = key.split('.')
        opened = sent_at(xiaoye.BATTLE[kind], int(period))
        guild = int(guild, 16)
        for area, package, participants in groups:
            for template, count in packages[str(package)]['items']:
                config = item_config(template)
                for index in range(count):
                    digest = sha256(f'xiaoye-auction:{key}:{area}:{package}:{template}:{index}'.encode()).digest()
                    record = int.from_bytes(digest[:8], 'big')
                    if record in lots:
                        raise ValueError('枭野帮派拍品编号重复')
                    lots[record] = Lot(record, guild, opened, opened + config['hours'] * 3600,
                                       config['start_price'], template, participants=tuple(participants), activity='xiaoye')
    bids = defaultdict(list)
    for actor, social in actors.items():
        for row in social['gift_depot']['auction']['bids'].values():
            record, sequence, at, price, family_points = row
            bids[record].append((sequence, actor, at, price, family_points))
    for record, events in bids.items():
        lot = lots.get(record)
        if lot is None:
            raise ValueError('帮派竞拍缺少拍品凭据')
        config = item_config(lot.template)
        for sequence, actor, at, price, family_points in sorted(events):
            if sequence != lot.sequence + 1 or not lot.accepts(price, at, config):
                raise ValueError('帮派拍卖出价顺序或金额冲突')
            lot.bid(actor, sequence, at, price, config)
            lot.family_points = family_points
        key = f'{mail_id(record):016x}'
        lot.finalized = actors[lot.bidder]['gift_depot']['mailbox'].get(key, (0, False))[1]
    for social in actors.values():
        ledger = social['gift_depot']['auction']
        for key, (sent, bound, family_points, points, _) in ledger['payouts'].items():
            lot = lots.get(int(key, 16))
            if lot is None or not lot.bidder or lot.expires != sent:
                raise ValueError('帮派拍卖分红缺少成交依据')
            if family_points > lot.family_points or bound + points > lot.price - lot.family_points:
                raise ValueError('帮派拍卖分红超过原成交金额')
            lot.finalized = True
        for record in ledger['cleared']:
            lots[record].finalized = True
    return lots


def incoming(actors, actor, now):
    from family_gift_depot import MAIL_SECONDS

    depot = actors[actor]['gift_depot']
    payouts = depot['auction']['payouts']
    bids = depot['auction']['bids']
    if not payouts and not bids:
        return
    lots = lot_view(actors)
    for key, (sent, bound, family_points, points, read) in payouts.items():
        if now >= sent + MAIL_SECONDS:
            continue
        digest = sha256(f'family-auction-payout:{key}'.encode()).digest()
        identifier = (1 << 48) | int.from_bytes(digest[:6], 'big')
        amounts = '、'.join(f'{amount} {name}' for amount, name in
                           ((bound, '绑定点券'), (family_points, '帮派点券'), (points, '点券')) if amount)
        lot = lots[int(key, 16)]
        activity = {'drunk': '醉侠挑战', 'feitian': '非天之境', 'xiaoye': '枭野之战'}[lot.activity]
        yield dict(id=identifier, sender='帮派拍卖行', title=f'{activity}拍卖分红',
                   text=f'你获得{ITEM_NAMES[lot.template]}的拍卖分红，{amounts}已发到账户。',
                   expires=min(2**31 - 1, sent + MAIL_SECONDS), sent=sent, read_at=read,
                   claimed=True, attachments=(), auction_payout=key)
    if not bids:
        return
    for lot in lots.values():
        if lot.bidder != actor or not lot.expires <= now < lot.expires + MAIL_SECONDS:
            continue
        identifier = mail_id(lot.record)
        read_at, claimed = depot['mailbox'].get(f'{identifier:016x}', (0, False))
        template = lot.template
        yield dict(id=identifier, sender='帮派拍卖行', title='帮派拍卖成交',
                   text=f'你以 {lot.price} 点券拍得{ITEM_NAMES[template]}，请领取附件。',
                   expires=min(2**31 - 1, lot.expires + MAIL_SECONDS), sent=lot.expires,
                   read_at=read_at, claimed=claimed, attachments=((template, 1),),
                   attachment_flags={template: 0}, depot=True, auction=True)


def participation(social):
    progress = social['drunk_challenge']
    return {(int(key[:16], 16), week_start(start)) for key, rounds in progress['rank_windows'].items()
            if key not in progress['visits'] for start, _, _, eligible in rounds if eligible}


def feitian_share(lot, actor, amount):
    if actor in lot.king_fighters:
        pool = amount * 80 // 100
        return min(pool // len(lot.king_fighters), pool * 2 // 100)
    if lot.king_fighters:
        return min((amount * 20 // 100) // (len(lot.participants) - len(lot.king_fighters)), amount // 100)
    return min(amount // len(lot.participants), amount * 2 // 100)


def pay_dividends(draft, actors, actor, lots, weeks, now):
    from native_purchase_store import MAX_MONEY, PurchaseError

    payouts = draft.social['gift_depot']['auction']['payouts']
    due = [lot for lot in lots.values() if lot.bidder and lot.expires <= now and f'{lot.record:016x}' not in payouts
           and ((lot.guild, week_start(lot.opened)) in weeks if lot.activity == 'drunk' else actor in lot.participants)]
    if not due:
        return False
    members = defaultdict(int)
    if weeks:
        for social in actors.values():
            for week in participation(social) & weeks:
                members[week] += 1
    ratio = rules()['drunk_weekly_sell']['share_limit_basis_points']
    paid = False
    for lot in due:
        paid_points = lot.price - lot.family_points
        if lot.activity == 'feitian':
            family_share = feitian_share(lot, actor, lot.family_points)
            other_share = feitian_share(lot, actor, paid_points)
        elif lot.activity == 'xiaoye':
            index = lot.participants.index(actor)
            count = len(lot.participants)
            percent = xiaoye.rules()['share_percent']
            family_share, extra = divmod(lot.family_points, count)
            family_share = min(family_share + (index < extra), lot.family_points * percent // 100)
            other_share, extra = divmod(paid_points, count)
            other_share = min(other_share + (index < extra), paid_points * percent // 100)
        else:
            count = members[lot.guild, week_start(lot.opened)]
            family_share = min(lot.family_points // count, lot.family_points * ratio // 10000)
            other_share = min(paid_points // count, paid_points * ratio // 10000)
        if not family_share and not other_share:
            continue
        bound, points = (0, other_share) if lot.bidder == actor else (other_share, 0)
        for currency, amount in (('bound_points', bound), (FAMILY_POINTS, family_share), ('points', points)):
            if amount:
                balance = draft.wallets.get(currency, 0) + amount
                if balance > (0xffffffff if currency == 'points' else MAX_MONEY):
                    raise PurchaseError('拍卖分红超过点券余额上限。')
                draft.wallets[currency] = balance
        payouts[f'{lot.record:016x}'] = [lot.expires, bound, family_share, points, 0]
        paid = True
    return paid


def decode_query(inner):
    reader = Reader(request_body(QUERY_REQ, inner))
    if reader.number('B') != 0:
        return None
    size = reader.number('I')
    if not 1 <= size <= 48:
        raise ValueError('无效帮派拍卖搜索词长度')
    name = reader.take(size)
    if name[-1:] != b'\0' or b'\0' in name[:-1]:
        raise ValueError('无效帮派拍卖搜索词')
    mask, extended, minimum, maximum, gender, _, affixes = struct.unpack('>QQiiBIB', reader.take(30))
    if affixes > 3:
        raise ValueError('无效帮派拍卖词缀数量')
    reader.take(affixes * 4)
    if reader.number('B') != 1:
        return None
    _, family, _ = struct.unpack('>QQQ', reader.take(24))
    order, ascending, start, count, custom = struct.unpack('>BBiii', reader.take(14))
    if reader.number('B') == 0:
        reader.number('Q')
    reader.end()
    if custom != FAMILY_TAB or start < 0 or not 1 <= count <= MAX_ROWS:
        raise ValueError('无效帮派拍卖分页')
    primary = mask & ((1 << AUCTION_CATEGORY_BITS) - 1)
    categories = (extended << AUCTION_CATEGORY_BITS) | primary
    quality = mask >> QUALITY_SHIFT
    search = name[:-1].decode('utf-8')
    matches = set()
    for template, label in ITEM_NAMES.items():
        item = item_config(template)
        level = item['level_min']
        if (search in label and minimum <= level and (maximum <= 0 or maximum >= level)
                and (not categories or categories & (1 << item['auction_category']))
                and (not quality or quality & (1 << item['quality']))
                and (not gender or gender & item['gender_mask']) and not affixes):
            matches.add(template)
    return family, start, count, matches, order, bool(ascending)


def query_packet(start, count, lots, *, error=0):
    rows = bytearray()
    page = lots[start:start + count]
    for lot in page:
        rows.extend(struct.pack('>QQ', lot.record, lot.guild))
        rows.extend(item_wire(NormalItem(lot.template, lot.record, 1, 0)))
        rows.extend(struct.pack('>iiQI', 1, lot.price, lot.bidder, lot.expires))
    return response(QUERY_RSP, struct.pack('>iiii', error, len(lots), start, len(page))
                    + rows + struct.pack('>i', FAMILY_TAB))


def decode_bid(inner):
    reader = Reader(request_body(BID_REQ, inner))
    record, price, entry = struct.unpack('>QiB', reader.take(13))
    if entry == 0:
        reader.number('Q')
    business = reader.number('B')
    reader.end()
    return (record, price) if business == FAMILY_TAB else None


def decode_my_bids(inner):
    reader = Reader(request_body(MY_BIDS_REQ, inner))
    reserve = reader.number('i')
    if reader.number('B') == 0:
        reader.number('Q')
    reader.end()
    return () if reserve == 0 else None


def decode_clear(inner):
    reader = Reader(request_body(CLEAR_BIDS_REQ, inner))
    count = reader.number('i')
    if not 0 <= count <= MAX_ROWS:
        raise ValueError('无效的历史竞价记录数量')
    records = tuple(dict.fromkeys(reader.number('Q') for _ in range(count)))
    reader.end()
    return records


def bid_record(lot, bid, now):
    _, _, at, price, _ = bid
    status = 1 if lot.open_at(now) else 2
    return struct.pack('>QiQIiiQiii', lot.record, status, lot.guild, lot.template, 1,
                       lot.price, lot.bidder, lot.expires, price, at)


def bid_packet(lot=None, bid=None, *, error=0):
    row = bytes(52) if lot is None else bid_record(lot, bid, bid[2])
    return response(BID_RSP, struct.pack('>i', error) + row)


def refund_bids(draft, lots):
    from native_purchase_store import MAX_MONEY, PurchaseError

    ledger = draft.social['gift_depot']['auction']
    seen = set(ledger['refunded'])
    refunded = []
    for key, (record, sequence, _, price, family_points) in ledger['bids'].items():
        lot = lots[record]
        if key in seen or lot.sequence <= sequence:
            continue
        for currency, amount in ((FAMILY_POINTS, family_points), ('points', price - family_points)):
            if amount:
                total = draft.wallets.get(currency, 0) + amount
                if total > (MAX_MONEY if currency == FAMILY_POINTS else 0xffffffff):
                    raise PurchaseError('竞拍退款超过点券余额上限。')
                draft.wallets[currency] = total
        ledger['refunded'].append(key)
        refunded.append((lot, price))
    return refunded


class FamilyAuction:
    def __init__(self, social):
        self.social = social
        self.finished_bids = set()
        self.next_payout_poll = 0
        self.xiaoye_settled = None

    def _actors(self, *, settlement=None):
        from native_social import _world

        store = self.social.mall.store
        social = store.state.social
        guild = social['family_id']
        if settlement is not None and guild:
            marker = (guild, *(latest_closed(battle, settlement) for battle in xiaoye.BATTLE.values()))
            if marker != self.xiaoye_settled:
                actors, families, roles = _world(self.social.root, current_role=self.social.role,
                                                 current_social=social, include_roles=True)
                pending = xiaoye.awards(actors, families, {row['actor_id']: row for row in roles}, guild, settlement)
                if pending:
                    draft = copy.deepcopy(store.state)
                    draft.social['xiaoye_sales'].update(pending)
                    store._commit(draft)
                    actors[self.social.actor] = draft.social
                self.xiaoye_settled = marker
                return actors
        actors, _ = _world(self.social.root, current_role=self.social.role, current_social=social)
        return actors

    def _eligible_guild(self, now):
        from native_social import SocialError

        social = self.social.mall.store.state.social
        if not social['family_id'] or now - social['joined_at'] <= DAY:
            raise SocialError('帮派正式成员入帮超过一天后方可参与帮派拍卖。')
        return social['family_id']

    def handle_request(self, mid, inner):
        if mid not in (QUERY_REQ, BID_REQ, MY_BIDS_REQ, CLEAR_BIDS_REQ):
            return None
        from native_purchase_store import PurchaseError, transaction_lock
        from native_social import SocialError

        try:
            decoder = {QUERY_REQ: decode_query, BID_REQ: decode_bid, MY_BIDS_REQ: decode_my_bids,
                       CLEAR_BIDS_REQ: decode_clear}[mid]
            request = decoder(inner)
            if request is None:
                return None
            if struct.unpack_from('>Q', inner, 16)[0] != self.social.actor:
                return []
        except ValueError:
            return []
        if mid == BID_REQ:
            return self._bid(inner, *request)
        if mid == MY_BIDS_REQ:
            return self._my_bids()
        if mid == CLEAR_BIDS_REQ:
            return self._clear_bids(request)
        guild, start, count, matches, order, ascending = request
        store = self.social.mall.store
        try:
            with self.social.lock, transaction_lock(store):
                store.assert_current_save()
                now = int(store.wall_clock())
                if guild != self._eligible_guild(now):
                    raise SocialError('只能查看本帮的拍卖记录。')
                self.social.settle_drunk_guild()
                lots = [lot for lot in lot_view(self._actors(settlement=now)).values()
                        if lot.guild == guild and lot.template in matches and lot.open_at(now)] if matches else []
        except (OSError, PurchaseError, SocialError) as error:
            self.social.emit('family_auction_query_failed', actor=self.social.actor, reason=str(error))
            return [query_packet(start, count, [], error=LOCAL_REJECT)]
        if order == SORT_PRICE:
            lots.sort(key=lambda lot: lot.price, reverse=not ascending)
        elif order == SORT_TIME:
            lots.sort(key=lambda lot: lot.expires, reverse=not ascending)
        return [query_packet(start, count, lots)]

    def _bid(self, inner, record, price):
        from native_purchase_store import PurchaseError, transaction_lock
        from native_social import SocialError
        from native_system_chat import build_system_chat

        mall = self.social.mall
        store = mall.store
        key = sha256(mall.nonce.encode() + b':bid:' + inner).hexdigest()
        try:
            with self.social.lock, transaction_lock(store):
                store.assert_current_save()
                now = int(store.wall_clock())
                guild = self._eligible_guild(now)
                lots = lot_view(self._actors())
                lot = lots.get(record)
                if lot is None or lot.guild != guild:
                    raise SocialError('只能竞拍本帮的拍品。')
                previous = store.state.social['gift_depot']['auction']['bids'].get(key)
                if previous is not None:
                    return [mall.money(), mall.account(), bid_packet(lot, previous)]
                config = item_config(lot.template)
                if not lot.accepts(price, now, config):
                    raise SocialError('拍品已结束或出价不符合当前价格。')
                draft = copy.deepcopy(store.state)
                lot.bid(self.social.actor, lot.sequence + 1, now, price, config)
                refund_bids(draft, lots)
                family_points = min(price, draft.wallets.get(FAMILY_POINTS, 0))
                points = price - family_points
                if points > draft.wallets.get('points', 0):
                    raise SocialError('帮派点券和点券余额不足。')
                draft.wallets[FAMILY_POINTS] = draft.wallets.get(FAMILY_POINTS, 0) - family_points
                if points:
                    draft.wallets['points'] -= points
                bid = [record, lot.sequence, now, price, family_points]
                draft.social['gift_depot']['auction']['bids'][key] = bid
                lot.family_points = family_points
                if lot.activity != 'drunk' and price == config['top_price']:
                    pay_dividends(draft, {}, self.social.actor, {record: lot}, set(), now)
                store._commit(draft)
        except (OSError, PurchaseError, SocialError) as error:
            message = '帮派竞拍暂时无法保存。' if isinstance(error, OSError) else str(error)
            return [bid_packet(error=LOCAL_REJECT), build_system_chat(message, server_time=int(store.wall_clock()))]
        self.social.emit('family_auction_bid_saved', actor=self.social.actor, record=record, price=price)
        return [mall.money(), mall.account(), bid_packet(lot, bid)]

    def _my_bids(self):
        from native_purchase_store import PurchaseError, transaction_lock

        store = self.social.mall.store
        try:
            with self.social.lock, transaction_lock(store):
                store.assert_current_save()
                ledger = store.state.social['gift_depot']['auction']
                hidden = set(ledger['cleared'])
                bids = (bid for bid in ledger['bids'].values() if bid[0] not in hidden)
                latest = {}
                for bid in sorted(bids, key=lambda row: row[1]):
                    latest[bid[0]] = bid
                selected = sorted(latest.values(), key=lambda row: (row[2], row[1], row[0]), reverse=True)[:MAX_ROWS]
                lots = lot_view(self._actors()) if selected else {}
                now = int(store.wall_clock())
                rows = b''.join(bid_record(lots[bid[0]], bid, now) for bid in selected)
        except (OSError, PurchaseError) as error:
            self.social.emit('family_auction_my_bids_failed', actor=self.social.actor, reason=str(error))
            return [response(MY_BIDS_RSP, struct.pack('>iii', LOCAL_REJECT, 0, 0))]
        return [response(MY_BIDS_RSP, struct.pack('>ii', 0, len(selected)) + rows + bytes(4))]

    def _clear_bids(self, records):
        from native_purchase_store import PurchaseError, transaction_lock

        store = self.social.mall.store
        try:
            with self.social.lock, transaction_lock(store):
                store.assert_current_save()
                ledger = store.state.social['gift_depot']['auction']
                mine = {bid[0] for bid in ledger['bids'].values()}
                if any(record not in mine for record in records):
                    raise PurchaseError('只能清除自己的历史竞价。')
                new = [record for record in records if record not in ledger['cleared']]
                if new:
                    lots = lot_view(self._actors())
                    now = int(store.wall_clock())
                    if any(lots[record].expires > now and not lots[record].finalized for record in new):
                        raise PurchaseError('进行中的竞价不能清除。')
                    draft = copy.deepcopy(store.state)
                    draft.social['gift_depot']['auction']['cleared'].extend(new)
                    store._commit(draft)
        except (OSError, PurchaseError) as error:
            self.social.emit('family_auction_clear_failed', actor=self.social.actor, reason=str(error))
            return [response(CLEAR_BIDS_RSP, struct.pack('>ii', LOCAL_REJECT, 0))]
        return [response(CLEAR_BIDS_RSP, struct.pack('>ii', 0, len(records))
                         + b''.join(struct.pack('>Q', record) for record in records))]

    def poll_replies(self):
        from native_purchase_store import PurchaseError, transaction_lock

        mall = self.social.mall
        store = mall.store
        social = store.state.social
        ledger = social['gift_depot']['auction']
        now = int(store.wall_clock())
        tick = store.mono_clock()
        scan = tick >= self.next_payout_poll
        weeks = {pair for pair in participation(social) if rank_cutoff(pair[1]) <= now} if scan else set()
        scan = scan and bool(weeks or social['family_id'] or any(row['action'] == 'leave' for row in social['operations'].values()))
        outstanding = ledger['bids'].keys() - self.finished_bids - set(ledger['refunded'])
        if not outstanding and not scan:
            return []
        try:
            with self.social.lock, transaction_lock(store):
                store.assert_current_save()
                actors = self._actors(settlement=now) if scan else self._actors()
                ledger = store.state.social['gift_depot']['auction']
                lots = lot_view(actors)
                draft = copy.deepcopy(store.state)
                refunded = refund_bids(draft, lots)
                paid = pay_dividends(draft, actors, self.social.actor, lots, weeks, now)
                if refunded or paid:
                    store._commit(draft)
                self.finished_bids.update(key for key, row in ledger['bids'].items() if lots[row[0]].finalized)
                if scan:
                    self.next_payout_poll = tick + 3
        except (OSError, PurchaseError) as error:
            self.social.emit('family_auction_settlement_pending', actor=self.social.actor, reason=str(error))
            return []
        if not refunded and not paid:
            return []
        return [mall.money(), mall.account(), *(response(PRICE_EXCEEDED, struct.pack('>QIiii',
                lot.record, lot.template, price, lot.price, lot.expires)) for lot, price in refunded)]
