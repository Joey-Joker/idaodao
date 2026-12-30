"""别业土地的本地竞拍账本，与银两使用同一持久事务日志。"""

from copy import deepcopy
import json

import housing_villa_catalog as catalog


WORLD_FILE = 'offline_villa_auction.json'
MAX_WORLD_BYTES = 2 * 1024 * 1024
MAX_TIME = 2**31 - 1
NO_LAND = -7812506
LAND_NOT_FOUND = -7812528
LEVEL_LOW = -7812530
LAND_LIMIT = -7812531
BID_LIMIT = -7812532
PRICE_INCREMENT = -7812534
NOT_OPEN = -7812535
SAVE_FAILED = -7812536
BAD_MONEY = -7812598
ALREADY_LEADS = -7812599
MAIL_PREFIX = 0x7e << 48


def validate(state):
    from native_purchase_store import MAX_MONEY, PurchaseError, integer

    required = {'epoch', 'lots', 'refunds'}
    if (type(state) is not dict or not required <= state.keys()
            or state.keys() - required - {'rebates', 'transfers', 'sales', 'pre_unions', 'formal_unions', 'union_mail', 'attentions', 'withdrawals', 'shared_water', 'progression'}):
        raise PurchaseError('别业竞拍存档结构无效')
    epoch = integer(state['epoch'], 1, MAX_TIME, '别业开盘时间')
    from housing_villa_union_state import validate as validate_unions
    validate_unions(state.get('pre_unions', []), epoch)
    validate_unions(state.get('formal_unions', []), epoch, formal=True)
    pre_members = {actor for group in state.get('pre_unions', []) for actor in group['members']}
    formal_members = {actor for group in state.get('formal_unions', []) for actor in group['members']}
    if pre_members & formal_members:
        raise PurchaseError('角色不能同时加入预共建和正式共建')
    from housing_villa_union_mail import validate as validate_union_mail
    validate_union_mail(state.get('union_mail', {}), epoch)
    from housing_villa_shared_water import validate as validate_shared_water
    try:
        validate_shared_water(state.get('shared_water', {}))
    except ValueError as error:
        raise PurchaseError(str(error)) from error
    if type(state['lots']) is not dict or type(state['refunds']) is not dict:
        raise PurchaseError('别业竞拍账本无效')
    duration = catalog.bid_terms()['iFreeBidTime'] * 60
    delay = catalog.bid_terms()['iBidDelayTime'] * 60 * catalog.bid_terms()['iBidDelayMaxTimes']
    directory = catalog.local_lands()
    attentions = state.get('attentions', {})
    if type(attentions) is not dict:
        raise PurchaseError('别业关注账本无效')
    for actor, lands in attentions.items():
        if (type(actor) is not str or not actor.isascii() or not actor.isdecimal()
                or str(int(actor)) != actor):
            raise PurchaseError('别业关注角色无效')
        integer(int(actor), 1, 2**64-1, '别业关注角色')
        if (type(lands) is not list or not 1 <= len(lands) <= len(directory)
                or any(type(land) is not int or land not in directory for land in lands)
                or len(set(lands)) != len(lands)):
            raise PurchaseError('别业关注土地无效')
    held = set()
    for key, entry in state['lots'].items():
        if (type(key) is not str or not key.isascii() or not key.isdecimal()
                or str(int(key)) != key or int(key) not in directory
                or type(entry) is not list or len(entry) != 5):
            raise PurchaseError('别业土地记录无效')
        actor, price, begin, end, won = entry
        integer(actor, 1, 2**64 - 1, '别业竞价人')
        integer(price, 1, MAX_MONEY, '别业竞价')
        integer(begin, epoch, MAX_TIME-duration-delay, '别业开拍时间')
        integer(end, begin+duration, begin+duration+delay, '别业截止时间')
        if type(won) is not bool or actor in held:
            raise PurchaseError('别业权属或竞拍数量无效')
        held.add(actor)
    from housing_villa_progression import validate as validate_progression
    validate_progression(state.get('progression', {}), state['lots'])
    from housing_villa_union_state import connected, district, owned_land
    for group in state.get('formal_unions', []):
        lands = [owned_land(state, actor) for actor in group['members']]
        if (None in lands or len({district(land) for land in lands}) != 1
                or not connected(lands)):
            raise PurchaseError('正式共建成员必须持有同里弄相邻土地')
    for key, entry in state['refunds'].items():
        if (type(key) is not str or not key.isascii() or not key.isdecimal() or str(int(key)) != key
                or type(entry) is not list or len(entry) not in (5, 6)
                or entry[5:] not in ([], ['transfer_sale'], ['bid_withdrawal'])):
            raise PurchaseError('别业退款记录无效')
        integer(int(key), MAIL_PREFIX+1, MAIL_PREFIX+len(state['refunds']), '别业退款编号')
        actor, amount, sent, read, claimed = entry[:5]
        integer(actor, 1, 2**64 - 1, '别业退款收件人')
        integer(amount, 1, MAX_MONEY, '别业退款金额')
        integer(sent, epoch, MAX_TIME, '别业退款时间')
        if read:
            integer(read, sent, MAX_TIME, '别业退款读取时间')
        if type(claimed) is not bool or claimed and not read:
            raise PurchaseError('别业退款状态无效')
    from housing_villa_bid_cancel import validate as validate_withdrawals
    validate_withdrawals(state.get('withdrawals', {}), epoch, state['refunds'])
    rebates = state.get('rebates', {})
    if type(rebates) is not dict:
        raise PurchaseError('别业分线返利账本无效')
    for line, rebate in rebates.items():
        if (line not in {str(grand) for grand in range(4)} or type(rebate) is not dict
                or rebate.keys() != {'closed_at', 'pool', 'recipients'}):
            raise PurchaseError('别业分线返利记录无效')
        closed_at = integer(rebate['closed_at'], epoch, MAX_TIME, '别业返利结算时间')
        pool = integer(rebate['pool'], 0, MAX_MONEY * 32, '别业分线返利总额')
        recipients = rebate['recipients']
        if type(recipients) is not list:
            raise PurchaseError('别业返利收件人无效')
        if pool and not recipients:
            raise PurchaseError('有竞拍总额的别业分线缺少返利收件人')
        expected = pool * catalog.bid_terms()['iBidRebateRatio'] // 100 // len(recipients) if recipients else 0
        rebate_owners = set()
        for recipient in recipients:
            if type(recipient) is not list or len(recipient) != 3:
                raise PurchaseError('别业返利收件记录无效')
            actor, amount, mail = recipient
            integer(actor, 1, 2**64 - 1, '别业返利收件人')
            integer(amount, 1, MAX_MONEY, '别业返利金额')
            integer(mail, MAIL_PREFIX+1, MAIL_PREFIX+len(state['refunds']), '别业返利邮件编号')
            record = state['refunds'].get(str(mail))
            if (actor in rebate_owners or amount != expected or record is None
                    or record[:3] != [actor, amount, closed_at]):
                raise PurchaseError('别业返利邮件与结算记录不一致')
            rebate_owners.add(actor)
    transfers = state.get('transfers', {})
    if type(transfers) is not dict:
        raise PurchaseError('别业转让账本无效')
    for key, record in transfers.items():
        if (type(key) is not str or not key.isascii() or not key.isdecimal()
                or str(int(key)) != key or int(key) not in directory
                or type(record) is not list or len(record) != 4):
            raise PurchaseError('别业转让记录无效')
        actor, price, target, created = record
        integer(actor, 1, 2**64 - 1, '别业转让人')
        integer(price, 1, MAX_MONEY, '别业转让价格')
        if type(target) is not str or '\0' in target:
            raise PurchaseError('别业转让目标无效')
        try:
            target_size = len(target.encode('utf-8'))
        except UnicodeEncodeError as error:
            raise PurchaseError('别业转让目标编码无效') from error
        if target_size > 31:
            raise PurchaseError('别业转让目标名称超长')
        integer(created, epoch, MAX_TIME, '别业转让时间')
        lot = state['lots'].get(key)
        if lot is None or lot[0] != actor or not lot[4]:
            raise PurchaseError('别业转让人与土地权属不一致')
    sales = state.get('sales', [])
    if type(sales) is not list:
        raise PurchaseError('别业成交记录无效')
    owners = {}
    last_time = epoch
    for sale in sales:
        if type(sale) is not list or len(sale) != 5:
            raise PurchaseError('别业成交记录无效')
        land, seller, buyer, price, at = sale
        integer(land, 1, 2**64-1, '别业成交土地')
        integer(seller, 1, 2**64-1, '别业成交卖家')
        integer(buyer, 1, 2**64-1, '别业成交买家')
        integer(price, 1, MAX_MONEY, '别业成交价格')
        integer(at, last_time, MAX_TIME, '别业成交时间')
        if (land not in directory or seller == buyer or str(land) not in state['lots']
                or land in owners and owners[land] != seller):
            raise PurchaseError('别业成交权属链无效')
        owners[land] = buyer
        last_time = at
    if any(state['lots'][str(land)][0] != actor or not state['lots'][str(land)][4]
           for land, actor in owners.items()):
        raise PurchaseError('别业成交与当前权属不一致')


def encode_world(state):
    from native_purchase_store import PurchaseError

    validate(state)
    raw = json.dumps(state, separators=(',', ':')).encode('utf-8')
    if len(raw) > MAX_WORLD_BYTES:
        raise PurchaseError('别业竞拍存档超出容量')
    return raw


def _read(root):
    from native_inventory_store import no_duplicate_keys
    from native_purchase_store import PurchaseError, _recover_family_save

    _recover_family_save(root)
    try:
        with (root / WORLD_FILE).open('rb') as stream:
            raw = stream.read(MAX_WORLD_BYTES+1)
    except FileNotFoundError:
        return None
    if len(raw) > MAX_WORLD_BYTES:
        raise PurchaseError('别业竞拍存档超出容量')
    state = json.loads(raw, object_pairs_hook=no_duplicate_keys)
    validate(state)
    return state


def world_state(store, *, open_today=False):
    from native_purchase_store import _replace_purchase_bytes, purchase_save_guard, transaction_lock

    with transaction_lock(store), purchase_save_guard:
        now = int(store.wall_clock())
        path = store.path.parent / WORLD_FILE
        state = _read(store.path.parent)
        if state is None:
            if not open_today:
                return None
            state = dict(epoch=now, lots={}, refunds={}, rebates={}, transfers={}, sales=[], pre_unions=[],
                         formal_unions=[], union_mail={}, attentions={}, withdrawals={})
            _replace_purchase_bytes(path, encode_world(state))
            return state
        migrated = ('rebates' not in state or 'transfers' not in state or 'sales' not in state
                    or 'pre_unions' not in state or 'formal_unions' not in state or 'union_mail' not in state
                    or 'attentions' not in state or 'withdrawals' not in state)
        state.setdefault('rebates', {})
        state.setdefault('transfers', {})
        state.setdefault('sales', [])
        state.setdefault('pre_unions', [])
        state.setdefault('formal_unions', [])
        state.setdefault('union_mail', {})
        state.setdefault('attentions', {})
        state.setdefault('withdrawals', {})
        expired = [key for key, entry in state['transfers'].items()
                   if entry[3] + catalog.transfer_terms()['iTransferMaxDays'] * 86400 <= now]
        for key in expired:
            del state['transfers'][key]
        due = [entry for entry in state['lots'].values() if not entry[4] and entry[3] <= now]
        if due:
            for entry in due:
                entry[4] = True
        changed = migrated or bool(due) or bool(expired)
        show = catalog.bid_terms()['iShowTime'] * 60
        duration = catalog.bid_terms()['iFreeBidTime'] * 60
        first_begin = state['epoch'] + show
        first_close = first_begin + duration
        directory = catalog.local_lands()
        for grand in range(4):
            line = str(grand)
            if line in state['rebates']:
                continue
            first_lots = [(int(key), entry) for key, entry in state['lots'].items()
                          if directory[int(key)][0] == grand and entry[2] == first_begin]
            cancelled_ends = [row[3] for key, row in state['withdrawals'].items()
                              if directory[int(key)][0] == grand and row[2] == first_begin]
            closed_at = max([first_close, *(entry[3] for _, entry in first_lots), *cancelled_ends])
            if now < closed_at:
                continue
            pool = sum(entry[1] for _, entry in first_lots)
            owners = sorted({entry[0] for _, entry in first_lots if entry[4]})
            recipients = []
            if owners:
                amount = pool * catalog.bid_terms()['iBidRebateRatio'] // 100 // len(owners)
                for actor in owners:
                    mail = MAIL_PREFIX + len(state['refunds']) + 1
                    state['refunds'][str(mail)] = [actor, amount, closed_at, 0, False]
                    recipients.append([actor, amount, mail])
            state['rebates'][line] = dict(closed_at=closed_at, pool=pool, recipients=recipients)
            changed = True
        closed_rounds = set()
        for group in state['pre_unions']:
            district = group.get('district')
            if district is None:
                continue
            district = tuple(district)
            begin = group.get('begin')
            if begin is None:
                begin = min((entry[2] for entry in state['lots'].values()
                             if entry[0] in group['members']), default=first_begin)
            district_lands = [rid for rid, (_, _, tid) in directory.items()
                              if directory[rid][:2] == district[:2]
                              and int(catalog.lands()[tid]['iDistrictID']) == district[2]]
            ends = [state['lots'][str(rid)][3] for rid in district_lands
                    if str(rid) in state['lots'] and state['lots'][str(rid)][2] == begin]
            ends.extend(row[3] for key, row in state['withdrawals'].items()
                        if int(key) in district_lands and row[2] == begin)
            if now >= max([begin + duration, *ends]):
                closed_rounds.add((district, begin))
        from housing_villa_union_state import settle_closed_districts
        changed |= settle_closed_districts(state, closed_rounds)
        if changed:
            _replace_purchase_bytes(path, encode_world(state))
        return state


def view(state, land, now):
    """返回内部阶段及时间；原客户端状态枚举在协议接入时单独映射。"""
    if land not in catalog.local_lands():
        raise ValueError('别业土地不存在')
    if state is None:
        return 'closed', 0, 0, None
    transfer = state['transfers'].get(str(land))
    if transfer is not None:
        phase = 'private_transfer' if transfer[2] else 'public_transfer'
        return phase, transfer[3], transfer[3]+catalog.transfer_terms()['iTransferMaxDays']*86400, transfer
    entry = state['lots'].get(str(land))
    if entry is not None:
        return ('owned' if entry[4] else 'bid'), entry[2], entry[3], entry
    cancelled = state.get('withdrawals', {}).get(str(land))
    if cancelled is not None and now < cancelled[3]:
        return 'bid', cancelled[2], cancelled[3], None
    terms = catalog.bid_terms()
    show = terms['iShowTime'] * 60
    duration = terms['iFreeBidTime'] * 60
    # 本地首次投放从玩家打开竞拍目录开始；空地下一轮沿用原公示/竞拍时长。
    cycle = show + duration
    start = state['epoch'] + max(0, (now-state['epoch']) // cycle) * cycle + show
    return ('show' if now < start else 'bid'), start, start+duration, None


def starting_price(state, land, begin):
    cancelled = state.get('withdrawals', {}).get(str(land)) if state else None
    return (cancelled[1] * catalog.bid_terms()['iCancelBidResellRate'] // 100
            if cancelled is not None and cancelled[2] == begin else catalog.bid_terms()['iBidPrice'])


def bid(mall, land, price, *, level):
    from native_purchase_store import (FamilySavePending, MAX_MONEY, PurchaseError, commit_family_saves,
                                       purchase_save_guard, transaction_lock)

    store = mall.store
    with transaction_lock(store), purchase_save_guard:
        try:
            state = world_state(store)
            now = int(store.wall_clock())
            if land not in catalog.local_lands():
                return LAND_NOT_FOUND
            if state is None:
                return NOT_OPEN
            phase, begin, end, previous = view(state, land, now)
            if previous is not None and previous[:2] == [store.actor, price]:
                return 0
            terms = catalog.bid_terms()
            if level < terms['iBidActorMinLevel']:
                return LEVEL_LOW
            if phase != 'bid':
                return NOT_OPEN
            if previous is not None and previous[0] == store.actor:
                return ALREADY_LEADS
            owned = [entry for entry in state['lots'].values() if entry[0] == store.actor]
            if sum(entry[4] for entry in owned) >= terms['iActorMaxVillaNum']:
                return LAND_LIMIT
            if sum(not entry[4] for entry in owned) >= terms['iBidMaxVillaNum']:
                return BID_LIMIT
            from housing_villa_union_state import bid_error, district as union_district, membership
            group = membership(state, store.actor)
            if group is not None:
                error = bid_error(state, group['members'], land)
                if error:
                    return error
                if group.get('district') is None:
                    group['district'] = list(union_district(land))
                if group.get('begin') is None:
                    group['begin'] = begin
            current = previous[1] if previous else starting_price(state, land, begin)
            increment = next(amount for low, high, amount in catalog.increments()
                             if low <= current and (not high or current <= high))
            if type(price) is not int or not 1 <= price <= MAX_MONEY:
                return BAD_MONEY
            if price < current + increment:
                return PRICE_INCREMENT
            if store.state.wallets.get('silver', 0) < price:
                return BAD_MONEY
            extension = terms['iBidDelayTime'] * 60
            if end-extension <= now:
                end = min(end+extension, begin+terms['iFreeBidTime']*60+extension*terms['iBidDelayMaxTimes'])
            draft = deepcopy(store.state)
            draft.wallets['silver'] -= price
            if previous is not None:
                mail = MAIL_PREFIX + len(state['refunds']) + 1
                state['refunds'][str(mail)] = [previous[0], previous[1], now, 0, False]
            state['lots'][str(land)] = [store.actor, price, begin, end, False]
            commit_family_saves(store.path.parent, [(store, draft)], villa_state=state)
        except FamilySavePending:
            mall.emit('villa_bid_journal_pending', actor=store.actor, land=land)
        except (OSError, PurchaseError) as error:
            mall.emit('villa_bid_rejected', actor=store.actor, land=land, reason=str(error))
            return SAVE_FAILED
        return 0


def owned(store):
    state = world_state(store)
    return {int(key): entry for key, entry in (state['lots'].items() if state else ())
            if entry[0] == store.actor and entry[4]}


def owned_info(store):
    from housing_villa_protocol import owned_reply, owned_row
    from housing_villa_progression import view as progression

    rows = []
    directory = catalog.local_lands()
    world = world_state(store)
    for key, entry in (world['lots'].items() if world else ()):
        if entry[0] != store.actor or not entry[4]:
            continue
        rid = int(key)
        level, supplies = progression(world, rid)
        grand, sub, land = directory[rid]
        rows.append(owned_row(rid=rid, owner=store.actor, level=level,
                             fengshui=catalog.levels()[level]['iLevelFengshuiValue'], supplies=supplies,
                             grand=grand, sub=sub, server=0, land=land, name='', description='', owned_at=entry[3]))
    return owned_reply(store.actor, rows, error=0 if rows else NO_LAND)


def refund_rows(store):
    state = world_state(store)
    if state is None:
        return
    rebate_mails = {recipient[2] for rebate in state['rebates'].values()
                    for recipient in rebate['recipients']}
    for key, record in state['refunds'].items():
        actor, amount, sent, read, claimed = record[:5]
        kind = record[5] if len(record) == 6 else ''
        if actor == store.actor:
            is_rebate = int(key) in rebate_mails
            yield dict(id=int(key), sent=sent, read_at=read, claimed=claimed, expires=MAX_TIME,
                       sender='工部承议郎',
                       title='别业竞拍返利' if is_rebate else '别业转让款' if kind == 'transfer_sale' else '别业竞拍退款',
                       text=('您所在分线的别业竞拍返利已发放，请领取银两。' if is_rebate
                             else '别业转让成交款已发放，请领取银两。' if kind == 'transfer_sale'
                             else '您已退出别业竞拍，手续费已扣除，请领取退还的银两。' if kind == 'bid_withdrawal'
                             else '您的别业出价已被超越，请领取退还的银两。'), attachments=(),
                       money_attachments=((0, amount),), villa_land_refund=True, villa_rebate=is_rebate,
                       villa_transfer_payout=kind == 'transfer_sale')


def update_refund(mailbox, row, now, *, claim):
    import family_drunk_mail_protocol as wire
    from native_purchase_store import (FamilySavePending, MAX_MONEY, PurchaseError, _replace_purchase_bytes,
                                       commit_family_saves, purchase_save_guard, transaction_lock)

    store = mailbox.store
    with transaction_lock(store), purchase_save_guard:
        state = world_state(store)
        record = state['refunds'][str(row['id'])]
        actor, amount, sent, read, claimed = record[:5]
        if actor != store.actor:
            raise PurchaseError('别业退款邮件不属于当前角色')
        granted = claim and not claimed
        record[3] = read or max(now, sent)
        if granted:
            draft = deepcopy(store.state)
            balance = draft.wallets.get('silver', 0) + amount
            if balance > MAX_MONEY:
                raise PurchaseError('银两余额已满，别业退款仍在邮件中。')
            draft.wallets['silver'] = balance
            record[4] = True
            try:
                commit_family_saves(store.path.parent, [(store, draft)], villa_state=state)
            except FamilySavePending:
                mailbox.emit('villa_refund_journal_pending', actor=store.actor, mail=row['id'])
        elif not read:
            _replace_purchase_bytes(store.path.parent / WORLD_FILE, encode_world(state))
    if claim:
        return [*([mailbox.mall.money()] if granted else []), wire.claim_result(row['id'])]
    return [wire.read_mail(store.actor, mailbox.role['name'], dict(row, read_at=record[3], claimed=record[4]))]
