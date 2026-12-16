"""Original shared gift stock, member eligibility and durable distribution."""
from collections import Counter
import copy
from functools import cache
import hashlib
import json
from pathlib import Path
import struct

from actor_activity_state import DAY
from build_create_role_probe import Reader, cs
from skill_protocol import request_body, response
from weekly_calendar_state import week_start
import family_dkp as dkp
import family_wish as wish


LIST_REQ, LIST_RSP = 0x2688, 0x2689
DISTRIBUTE_REQ, DISTRIBUTE_RSP = 0x268a, 0x268b
CANDIDATES_REQ, CANDIDATES_RSP = 0x26b0, 0x26b1
MAX_ROWS = 150
MAX_TYPES = 20
JOIN_SECONDS = 7 * DAY
MAIL_SECONDS = 365 * DAY
LOCAL_REJECT = -120008


@cache
def rules():
    return json.loads((Path(__file__).resolve().parent / 'static/social/family_gift_depot_rules.json').read_bytes())


def initial():
    from family_auction import initial as auction_initial

    return dict(earned={}, sent={}, mailbox={}, gold_open={}, warehouse_mail={}, drunk_weeks={}, auction=auction_initial())


def validate(progress):
    from family_auction import validate as validate_auction
    from family_drunk_state import TOKEN
    from family_warehouse import INCENTIVE, INCENTIVE_SLOTS, stored_item
    from native_items import NormalItem, item_wire
    from social_state import _hex, _id_key, _integer, _text

    if type(progress) is not dict or set(progress) != initial().keys():
        raise ValueError('无效帮派礼盒存档')
    if any(type(value) is not dict for value in progress.values()):
        raise ValueError('无效帮派礼盒明细')
    validate_auction(progress['auction'])
    limits = rules()['gift_limits']
    for encounter, count in progress['earned'].items():
        if not TOKEN.fullmatch(encounter):
            raise ValueError('无效帮派礼盒产出凭据')
        _integer(count, 0, max(rules()['drunk_count_by_health_level']), 'gift_depot.earned.count')
    config = rules()
    for key, row in progress['drunk_weeks'].items():
        if not TOKEN.fullmatch(key) or int(key[:16], 16) == 0:
            raise ValueError('无效醉侠帮派周奖凭据')
        week = int(key[17:])
        if not 0 < week < 2**31 or week_start(week) != week:
            raise ValueError('无效醉侠帮派周奖周期')
        if type(row) is not dict or set(row) != {'tier', 'boxes', 'jade', 'sale'}:
            raise ValueError('无效醉侠帮派周奖明细')
        _integer(row['tier'], 1, len(config['drunk_weekly_jade']), 'gift_depot.drunk_weeks.tier')
        index = row['tier'] - 1
        _integer(row['boxes'], 0, config['drunk_count_by_health_level'][index], 'gift_depot.drunk_weeks.boxes')
        _integer(row['jade'], config['drunk_weekly_jade'][index], config['drunk_weekly_jade'][index],
                 'gift_depot.drunk_weeks.jade')
        expected_sale = [config['drunk_weekly_sell']['id'], config['drunk_weekly_sell']['counts'][index]]
        sale = row['sale']
        if type(sale) is not list or any(type(field) is not int for field in sale) or sale != expected_sale:
            raise ValueError('无效醉侠帮派周奖拍卖配置')
    for key, batch in progress['sent'].items():
        _hex(key, 64, 'gift_depot.sent')
        if type(batch) is not dict or batch.keys()-{'union'} != {'family', 'at', 'rows'}:
            raise ValueError('无效帮派礼盒分配记录')
        _id_key(batch['family'], 'gift_depot.sent.family')
        if 'union' in batch:
            _id_key(batch['union'], 'gift_depot.sent.union')
        _integer(batch['at'], 1, 2**31 - 1, 'gift_depot.sent.at')
        if type(batch['rows']) is not list or not 1 <= len(batch['rows']) <= MAX_ROWS:
            raise ValueError('无效帮派礼盒分配数')
        for entry in batch['rows']:
            if type(entry) is not list or len(entry) != 4 or str(entry[1]) not in limits:
                raise ValueError('无效帮派礼盒分配项')
            actor, tid, count, reason = entry
            _integer(actor, 1, 2**64 - 1, 'gift_depot.recipient')
            _integer(tid, 1, 2**31 - 1, 'gift_depot.template')
            _integer(count, 1, limits[str(tid)][1], 'gift_depot.count')
            _text(reason, 59, 'gift_depot.reason', empty=True)
    for key, record in progress['mailbox'].items():
        _id_key(key, 'gift_depot.mailbox')
        if type(record) is not list or len(record) != 2 or type(record[1]) is not bool:
            raise ValueError('无效帮派礼盒邮件状态')
        _integer(record[0], 1, 2**31 - 1, 'gift_depot.mailbox.read_at')
    for key, record in progress['warehouse_mail'].items():
        _id_key(key, 'gift_depot.warehouse_mail')
        if type(record) is not list or len(record) != 4 or type(record[3]) is not bool:
            raise ValueError('无效帮派激励仓库奖励邮件')
        at, raw_item, read_at, claimed = record
        _integer(at, 1, 2**31 - 1, 'gift_depot.warehouse_mail.sent')
        _integer(read_at, at if claimed or read_at else 0, 2**31 - 1, 'gift_depot.warehouse_mail.read_at')
        item = stored_item(raw_item)
        _integer(item.guid, 1, 2**64 - 1, 'gift_depot.warehouse_mail.item.guid')
        _integer(item.template_id, 1, 2**32 - 1, 'gift_depot.warehouse_mail.item.template')
        _integer(item.position, 0, INCENTIVE_SLOTS - 1, 'gift_depot.warehouse_mail.item.position')
        if item.container != INCENTIVE or isinstance(item, NormalItem) and item.count != 1:
            raise ValueError('无效帮派激励仓库邮件附件')
        try:
            item_wire(item)
        except (struct.error, TypeError) as error:
            raise ValueError('无效帮派激励仓库邮件附件字段') from error
    opened = progress['gold_open']
    if opened:
        if set(opened) != {'week', 'count'}:
            raise ValueError('无效金质帮派礼盒开启次数')
        _integer(opened['week'], 1, 2**31 - 1, 'gift_depot.gold_open.week')
        if week_start(opened['week']) != opened['week']:
            raise ValueError('无效金质帮派礼盒开启周')
        _integer(opened['count'], 1, rules()['gold_use_limit']['week'], 'gift_depot.gold_open.count')


def open_gold(proposed, now, limit):
    from native_purchase_store import PurchaseError

    week = week_start(now)
    opened = proposed.social['gift_depot']['gold_open']
    count = opened['count'] if opened and opened['week'] == week else 0
    if count >= limit:
        raise PurchaseError('本周金质帮派礼盒开启次数已达上限。')
    opened.update(week=week, count=count+1)


def validate_xiaoye_awards(awards):
    from family_drunk_state import TOKEN
    from family_xiaoye import prior_gift_rules
    from social_state import _integer

    if type(awards) is not dict:
        raise ValueError('无效枭野礼盒结算记录')
    if not awards:
        return
    limits = rules()['gift_limits']
    for key, boxes in awards.items():
        if not TOKEN.fullmatch(key) or int(key[:16], 16) == 0:
            raise ValueError('无效枭野礼盒结算编号')
        week = int(key[17:])
        if not 0 < week < 2**31 or week_start(week) != week:
            raise ValueError('无效枭野礼盒结算周期')
        if type(boxes) is not dict or boxes.keys() != prior_gift_rules().keys():
            raise ValueError('无效枭野礼盒结算明细')
        for tid, count in boxes.items():
            _integer(count, 0, limits[tid][0], 'xiaoye_gifts.count')


def xiaoye_awards(actors, family):
    prefix = family + '.'
    awards = {}
    for actor in actors.values():
        for key, boxes in actor['xiaoye_gifts'].items():
            if key.startswith(prefix):
                week = int(key[len(prefix):])
                if week in awards:
                    raise ValueError('枭野礼盒结算记录重复')
                awards[week] = boxes
    return awards


def snapshot(actors, family, now):
    week = week_start(now)
    stock, weekly = Counter(), Counter()
    drunk_tid = rules()['drunk_template']
    earned = {}
    for actor in actors.values():
        depot = actor['gift_depot']
        owned = actor['owned_family']
        if owned is not None and f"{owned['id']:016x}" == family:
            stock[wish.GIFT_TEMPLATE] += owned.get(wish.GIFT_TOTAL, 0)
        for encounter, count in depot['earned'].items():
            if encounter.startswith(family + '.'):
                if encounter in earned:
                    raise ValueError('帮派醉侠礼盒产出记录重复')
                earned[encounter] = count
        for batch in depot['sent'].values():
            for recipient, tid, count, _ in batch['rows']:
                if batch['family'] == family and 'union' not in batch:
                    stock[tid] -= count
                if week <= batch['at'] < week + JOIN_SECONDS:
                    weekly[recipient, tid] += count
    stock[drunk_tid] += sum(earned.values()) + sum(row['boxes'] for key, row in weekly_awards(actors).items()
                                                 if key.startswith(family + '.'))
    for award in xiaoye_awards(actors, family).values():
        stock.update({int(tid): count for tid, count in award.items()})
    if any(not 0 <= amount <= rules()['gift_limits'][str(tid)][0] for tid, amount in stock.items()):
        raise ValueError('帮派礼盒库存与分配记录不一致')
    return dict(sorted((tid, count) for tid, count in stock.items() if count)), weekly


def weekly_awards(actors):
    result = {}
    for actor in actors.values():
        for key, row in actor['gift_depot']['drunk_weeks'].items():
            if key in result:
                raise ValueError('醉侠帮派周奖回执重复')
            result[key] = row
    return result


def drunk_week_award(actors, family, week, capacity):
    from family_health import tier

    key = f"{family['id']:016x}"
    config = rules()
    level = tier(family['health'])['level']
    index = level - 1
    legacy = sum(amount for actor in actors.values() for encounter, amount in actor['gift_depot']['earned'].items()
                 if encounter.startswith(key + '.') and week_start(int(encounter[17:])) == week)
    boxes = min(max(0, config['drunk_count_by_health_level'][index] - legacy), capacity)
    auction = config['drunk_weekly_sell']
    return dict(tier=level, boxes=boxes, jade=config['drunk_weekly_jade'][index],
                sale=[auction['id'], auction['counts'][index]])


def incoming(actors, recipient, mailbox, now):
    for actor in actors.values():
        for key, batch in actor['gift_depot']['sent'].items():
            at = batch['at']
            if now >= at + MAIL_SECONDS:
                continue
            for index, (to, tid, count, reason) in enumerate(batch['rows']):
                if to != recipient:
                    continue
                number = int.from_bytes(hashlib.sha256(f'family-gift:{key}:{index}'.encode()).digest()[:6], 'big')
                mail_id = (1 << 48) | number
                read_at, claimed = mailbox.get(f'{mail_id:016x}', (0, False))
                sender = '帮派联盟' if 'union' in batch else '帮派'
                yield dict(id=mail_id, sender=sender, title=f'{sender}礼盒奖励', text=reason or f'请领取附件中的{sender}奖励。',
                           expires=min(2**31 - 1, at + MAIL_SECONDS), sent=at, read_at=read_at, claimed=claimed,
                           attachments=((tid, count),), depot=True)


def warehouse_incoming(mailbox, now):
    from family_warehouse import stored_item

    for key, (at, item, read_at, claimed) in mailbox.items():
        if now < at + MAIL_SECONDS:
            yield dict(id=int(key, 16), sender='帮派', title='帮派激励仓库奖励',
                       text='请领取帮派委任抽得的物品。', expires=min(2**31 - 1, at + MAIL_SECONDS), sent=at,
                       read_at=read_at, claimed=claimed, warehouse_reward=True, exact_attachments=(stored_item(item),))


def decode(mid, inner, actor):
    body = request_body(mid, inner)
    if struct.unpack_from('>Q', inner, 16)[0] != actor:
        raise ValueError('帮派礼盒请求角色不符')
    if mid == LIST_REQ:
        if len(body) != 4:
            raise ValueError('无效帮派礼盒查询')
        return []
    reader = Reader(body)
    size = reader.number('I')
    if mid == CANDIDATES_REQ:
        if not 0 <= size <= MAX_TYPES:
            raise ValueError('无效帮派礼盒候选类型数')
        result = [reader.number('I') for _ in range(size)]
    else:
        if not 1 <= size <= MAX_ROWS:
            raise ValueError('无效帮派礼盒分配数')
        result = []
        for _ in range(size):
            member, tid, quantity = reader.number('Q'), reader.number('I'), reader.number('i')
            size = reader.number('I')
            if not 1 <= size <= 60:
                raise ValueError('无效帮派礼盒分配原因长度')
            raw = reader.take(size)
            if not raw.endswith(b'\0') or b'\0' in raw[:-1]:
                raise ValueError('无效帮派礼盒分配原因')
            result.append([member, tid, quantity, raw[:-1].decode('utf-8')])
    reader.end()
    return result


def gift_list(stock):
    return response(LIST_RSP, struct.pack('>i', len(stock)) + b''.join(struct.pack('>ii', tid, count) for tid, count in stock.items()))


def participated_events(progress, guild, pve, now):
    from family_haihe import EVENT as HAIHE
    from family_manor_battle import EVENT as MANOR, FIGHT_START as MANOR_START
    from family_manor_raid import EVENT as RAID, FIGHT_START as RAID_START

    week = week_start(now)
    events = set()
    if any(kind == dkp.WINE and at >= week for at, kind, *_ in pve):
        events.add(17092)  # 帮派聚饮
    prefix = f'{guild:016x}.'
    drunk = progress['drunk_challenge']
    if any(key.startswith(prefix) and damage and
           (any(week <= stamp <= now for _, stamp, _, _ in drunk['rank_windows'][key])
            if key in drunk['rank_windows'] else week <= int(key[17:]) <= now)
           for key, (damage, _) in drunk['damage'].items()):
        events.add(17093)  # 帮派醉侠
    if any(row['family'] == guild and week <= row['opened'] <= now for row in progress['haihe_rewards'].values()):
        events.add(HAIHE)
    for row in progress['manor_combat'].values():
        if row['pair'][row['side'] - 1] != guild:
            continue
        raid = row.get('raid', False)
        starts = row['day'] + (RAID_START if raid else DAY + MANOR_START)
        if week <= starts <= now:
            events.add(RAID if raid else MANOR)
    return sorted(events)


def candidates(members, entries, weekly, *, error=0):
    body = bytearray(struct.pack('>ii', error, len(members)))
    limits = rules()['gift_limits']
    for member in members:
        actor = member['id']
        (pve, pve_week, pve_month), (pvp, pvp_week, pvp_month) = member['dkp']
        body.extend(struct.pack('>QiBqqi', actor, member['level'], member['duty'], pve, pvp, len(entries)))
        for tid in entries:
            body.extend(struct.pack('>iii', tid, weekly[actor, tid], limits[str(tid)][1]))
        events = member['events']
        body.extend(struct.pack(f'>i{len(events)}i4q', len(events), *events, pve_week, pve_month, pvp_week, pvp_month))
    return response(CANDIDATES_RSP, body)


def distributed(rows, error=0):
    return response(DISTRIBUTE_RSP, struct.pack('>i', len(rows)) + b''.join(
        struct.pack('>QIi', actor, tid, quantity) + cs(reason.encode('utf-8')) + struct.pack('>i', error)
        for actor, tid, quantity, reason in rows))


class FamilyGifts:
    def __init__(self, social, context):
        self.social, self.context = social, context
        self.wish_shop = None

    def handle_request(self, mid, inner):
        if (mid == 0x37de and len(inner) >= 41 and inner[28] in (1, 2)
                and struct.unpack_from('>QI', inner, 29) == (0, wish.SAPLING_SHOP)):
            return self._wish_shop(inner)
        if mid not in (LIST_REQ, CANDIDATES_REQ, DISTRIBUTE_REQ):
            return None
        from family_protocol import TREASURY_DUTIES
        from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
        from native_social import SocialError
        from native_system_chat import build_system_chat

        try:
            data = decode(mid, inner, self.social.actor)
        except ValueError:
            return []
        store = self.social.mall.store
        now = int(store.wall_clock())
        try:
            with self.social.lock, transaction_lock(store), purchase_save_guard:
                store.assert_current_save()
                self.social.settle_drunk_guild()
                self.social.settle_xiaoye_guild()
                actors, family, member = self.context()
                if self.social.settle_wish_tree(family, now):
                    actors, family, member = self.context()
                guild = f"{family['id']:016x}"
                stock, weekly = snapshot(actors, guild, now)
                if mid == LIST_REQ:
                    return [gift_list(stock)]
                eligible = {m['id']: m for m in family['members'] if now - m['joined_at'] >= JOIN_SECONDS}
                if mid == CANDIDATES_REQ:
                    entries = tuple(dict.fromkeys(tid for tid in data if tid in stock))
                    records = dkp.records_for(actors, family, eligible, now)
                    members = [dict(member, dkp=tuple(dkp.totals(rows, now) for rows in records[actor]),
                                    events=participated_events(actors[actor], family['id'], records[actor][0], now))
                               for actor, member in eligible.items()]
                    return [candidates(members, entries, weekly)]
                if member['duty'] not in TREASURY_DUTIES:
                    raise SocialError('当前帮派职位没有礼盒分配权限。')
                key = hashlib.sha256(self.social.mall.nonce.encode() + b':gift:' + inner).hexdigest()
                if key in store.state.social['gift_depot']['sent']:
                    return [distributed(data), gift_list(stock)]
                self._distribute(store, guild, key, data, stock, weekly, eligible, now)
                return [distributed(data), gift_list({tid: count for tid, count in stock.items() if count})]
        except (OSError, PurchaseError, SocialError) as error:
            packet = (distributed(data, LOCAL_REJECT) if mid == DISTRIBUTE_REQ else
                      candidates([], (), {}, error=LOCAL_REJECT) if mid == CANDIDATES_REQ else gift_list({}))
            notice = '帮派礼盒存档暂时无法写入。' if isinstance(error, OSError) else str(error)
            return [packet, build_system_chat(notice, server_time=now)]

    def _wish_shop(self, inner):
        from family_protocol import TREASURY_DUTIES, build_family_info
        from market_protocol import decode_global_open_request
        from native_purchase_store import (Offer, PurchaseError, PurchaseStore, commit_family_saves,
                                           purchase_save_guard, transaction_lock)
        from native_social import SocialError, _path
        from native_system_chat import build_system_chat
        from npc_protocol import (NpcShopStock, build_npc_shop_buy_response, build_npc_shop_open_response,
                                  decode_npc_shop_buy_request)

        actor = self.social.actor
        store = self.social.mall.store
        opening = inner[28] == 1
        try:
            if opening:
                shop = decode_global_open_request(inner, actor)
            else:
                args = decode_npc_shop_buy_request(inner, actor, allow_global=True)
                shop, shelf, count = (args[key] for key in ('shop_id', 'shelf_id', 'count'))
        except ValueError:
            return []
        now = int(store.wall_clock())
        week = week_start(now)
        try:
            with self.social.lock, transaction_lock(store), purchase_save_guard:
                store.assert_current_save()
                actors, family, member = self.context()
                guild = family['id']
                if not family['warehouse_capacity']:
                    raise SocialError('建成仓库后才能使用激励仓库兑换。')
                leader = family['leader']
                stocked = family['created_at'] >= week or actors[leader]['family_economy']['day'] >= week
                if not stocked and member['duty'] in TREASURY_DUTIES:
                    self.social.maintain_family(ensure_daily=True)
                    actors, family, member = self.context()
                    stocked = actors[leader]['family_economy']['day'] >= week
                stock = int(stocked and family.get(wish.SAPLING_WEEK) != week)
                if opening:
                    self.wish_shop = guild
                    price = (wish.SAPLING_JADE, 0, 0)
                    row = NpcShopStock(wish.SAPLING_SHELF, limited=1, stock_mode=1, current_stock=stock,
                                       next_refresh=week+7*DAY, price=price, original_price=price)
                    return [build_npc_shop_open_response(0, shop, [row], error=0, allow_global=True)]
                if member['duty'] not in TREASURY_DUTIES:
                    raise SocialError('当前帮派职位没有激励仓库兑换权限。')
                if self.wish_shop != guild or shelf != wish.SAPLING_SHELF or count != 1:
                    raise SocialError('请在本帮礼盒兑换页一次兑换一株许愿树苗。')
                token = hashlib.sha256(self.social.mall.nonce.encode() + b':wish-shop:' + inner).hexdigest()
                previous = store.state.social['operations'].get(token)
                if previous is None:
                    if not stock or family['jade'] < wish.SAPLING_JADE:
                        raise SocialError('许愿树苗库存不足或帮派玉石不足。')
                    proposal = copy.deepcopy(store.state)
                    operations = proposal.social['operations']
                    if len(operations) >= 4096:
                        raise SocialError('帮派操作记录已满。')
                    store._deliver(proposal, Offer('family-wish.sapling', wish.SEED, 1, 'points', 0, 1), 1)
                    holder = store if actor == leader else PurchaseStore(
                        _path(self.social.root, leader), leader, store.policies,
                        wall_clock=store.wall_clock, mono_clock=store.mono_clock)
                    owner_state = proposal if holder is store else copy.deepcopy(holder.state)
                    self.social._spend_family_resources(owner_state.social, family, 0, wish.SAPLING_JADE)
                    owner_state.social['owned_family'][wish.SAPLING_WEEK] = week
                    operations[token] = dict(action=wish.BUY_ACTION, family_id=guild, at=now)
                    if holder is store:
                        store._commit(proposal)
                    else:
                        saved = store.persisted_sha256
                        try:
                            commit_family_saves(self.social.root, [(holder, owner_state), (store, proposal)])
                        except OSError:
                            if store.persisted_sha256 == saved:
                                raise
                    self.social.mall._restore()
                    stock = 0
                elif previous['action'] != wish.BUY_ACTION or previous['family_id'] != guild:
                    raise SocialError('该兑换请求属于其他帮派。')
                return [build_npc_shop_buy_response(0, shop, shelf, count, stock=stock, error=0, allow_global=True),
                        *self.social.mall.snapshot_packets(), build_family_info(family, now=now)]
        except (OSError, PurchaseError, SocialError) as error:
            if opening:
                self.wish_shop = None
                packet = build_npc_shop_open_response(0, shop, error=LOCAL_REJECT, allow_global=True)
            else:
                packet = build_npc_shop_buy_response(0, shop, shelf, count, stock=0, error=LOCAL_REJECT, allow_global=True)
            notice = '许愿树苗兑换存档暂时无法写入。' if isinstance(error, OSError) else str(error)
            return [packet, build_system_chat(notice, server_time=now)]

    def _distribute(self, store, guild, key, rows, stock, weekly, eligible, now):
        from native_social import SocialError

        limits = rules()['gift_limits']
        for actor, tid, count, _ in rows:
            if actor not in eligible:
                raise SocialError('礼盒仅可分配给已入帮满七天的成员。')
            if tid not in stock or not 1 <= count <= stock[tid]:
                raise SocialError('礼盒数量不足或分配数量无效。')
            if weekly[actor, tid] + count > limits[str(tid)][1]:
                raise SocialError('成员的礼盒获取数量将超过本周上限。')
            store._offer(self.offer(tid, count))
            stock[tid] -= count
            weekly[actor, tid] += count
        draft = copy.deepcopy(store.state)
        draft.social['gift_depot']['sent'][key] = dict(family=guild, at=now, rows=rows)
        store._commit(draft)

    @staticmethod
    def offer(tid, count, *, flags=1):
        from native_purchase_store import Offer

        return Offer(f'family.gift.{tid}', tid, count, 'points', 0, flags)
