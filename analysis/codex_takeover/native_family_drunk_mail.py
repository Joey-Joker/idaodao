"""Local system mailbox for guild and weekly draw rewards."""
import copy
from contextlib import nullcontext
import hashlib

import activity_ticket_recycling as ticket_recycling
import family_farm as farm
import family_drunk_mail_protocol as wire
from family_haihe import reward_mail as haihe_reward_mail
import family_league as league
import family_league_rewards as league_mail
from family_drunk_state import WEEK_MAIL, rank_cutoff, rank_reward
from family_gift_depot import FamilyGifts, warehouse_incoming
from family_warehouse import place_reward
from intro_protocol import build_generic_event
import family_xiaoye_mail as xiaoye_mail
import meridian_item_compensation as meridian_compensation
import housing_construction
import housing_land_auction
import housing_villa_auction
import housing_villa_union_mail
import native_auction
import personal_mail
import achievement_mail
from native_purchase_store import MAX_MONEY, Offer, PurchaseError, transaction_lock
from native_system_chat import build_system_chat
from weekly_calendar_state import week_start


EXPIRE_SECONDS = 365 * 86400
LOCAL_REJECT = -1
GIFT_POLL_SECONDS = 3


class FamilyDrunkMail:
    def __init__(self, coordinator, mall, role, emit, *, lingshi=None):
        self.c, self.mall, self.role, self.emit = coordinator, mall, role, emit
        self.store = mall.store
        self.lingshi = lingshi
        self.next_gift_poll = 0
        self.unread_gifts = set()
        self.checked_rank_weeks = set()
        self.league_notice_instance = None

    def poll_gift_mail(self):
        tick = self.store.mono_clock()
        if tick < self.next_gift_poll:
            return []
        self.next_gift_poll = tick + GIFT_POLL_SECONDS
        packets = []
        try:
            now = int(self.store.wall_clock())
            if self._recover_retired_items(now):
                packets.extend(self.mall.snapshot_packets())
                packets.append(wire.new_mail())
            incoming = self.c.social.gift_inbox(now)
            ranked = self._deliver_inbox(now)
            if self.store.state.social['alliance_id']:
                self.c.social.settle_xiaoye_mail(now)
            if self.store.state.social['league_hits']:
                self.c.social.settle_league_mail(now)
            social = self.store.state.social
            incoming.extend(xiaoye_mail.incoming(social['xiaoye_rewards'], self.mall.actor, now))
            incoming.extend(league_mail.incoming(social['league_rewards'], social['league_hits'], self.mall.actor, now))
            incoming.extend(ticket_recycling.incoming(self.store.state.activity_ticket_mail, self.mall.actor, EXPIRE_SECONDS, now))
            incoming.extend(meridian_compensation.incoming(self.store.state.meridian_compensation_mail, self.mall.actor))
            incoming.extend(farm.incoming_mail(social[farm.MAIL], now))
            incoming.extend(personal_mail.rows(self.store))
            incoming.extend(achievement_mail.rows(self.store))
            from native_story_quick import mail_rows as story_quick_mail_rows
            incoming.extend(story_quick_mail_rows(self.store))
            from native_quick_events import mail_rows as quick_event_mail_rows
            incoming.extend(quick_event_mail_rows(self.store))
            incoming.extend(housing_construction.mail_rows(self.store))
            incoming.extend(housing_land_auction.refund_rows(self.store))
            incoming.extend(housing_villa_auction.refund_rows(self.store))
            incoming.extend(housing_villa_union_mail.rows(self.store))
            incoming.extend(native_auction.mail_rows(self.store))
        except (OSError, PurchaseError) as error:
            self.emit('family_gift_mail_poll_failed', actor=self.mall.actor, reason=str(error))
            return packets
        unread = {row['id'] for row in incoming if not row['read_at']
                  and ('auction_payout' in row or 'crop_mail' in row or row.get('family_rename')
                       or row.get('personal') or row.get('villa_union_notice') or row.get('commodity_auction') or not row['claimed'])}
        new = unread - self.unread_gifts
        self.unread_gifts = unread
        if (new or ranked) and not packets:
            packets.append(wire.new_mail())
        context = self.store.state.travel['instance']
        if (context and 'league_match' in context and self.c.instances.designer_instance == context['id']
                and context['id'] != self.league_notice_instance
                and str(context['id']) in social['league_rewards']):
            packets.append(build_generic_event(1, league.EVENT, league_mail.MAIL_DELIVERED_NOTICE))
            self.league_notice_instance = context['id']
        return packets

    def _recover_retired_items(self, now):
        with transaction_lock(self.store):
            state = self.store.state
            ticket_draft = ticket_recycling.stage(state, now)
            draft = meridian_compensation.stage(ticket_draft or state, now) or ticket_draft
            if draft is None:
                return False
            self.store.assert_current_save()
            self.store._commit(draft)
            self.mall._restore()
        return True

    def _deliver_inbox(self, now):
        progress = self.store.state.social['drunk_challenge']
        inbox = progress['rank_mail']
        delivered = {int(key[2:]) if WEEK_MAIL.fullmatch(key) else week_start(int(key[17:])) for key in inbox}
        pending = {week_start(start) for rows in progress['rank_windows'].values()
                   for start, _, _, eligible in rows if eligible}
        pending = {week for week in pending - delivered - self.checked_rank_weeks
                   if rank_cutoff(week) <= now < rank_cutoff(week) + EXPIRE_SECONDS}
        if not pending:
            return False
        with self.c.social.lock, transaction_lock(self.store):
            self.store.assert_current_save()
            results = self.c.social.drunk_weekly_ranks(pending)
            if results:
                draft = copy.deepcopy(self.store.state)
                inbox = draft.social['drunk_challenge']['rank_mail']
                for week, rank in results.items():
                    inbox[f'w.{week}'] = dict(rank=rank, sent=rank_cutoff(week), read_at=0, claimed=False)
                self.store._commit(draft)
        self.checked_rank_weeks.update(pending)
        return bool(results)

    def _mail(self, key, record):
        digest = hashlib.sha256(f'family-drunk-mail:{self.mall.actor}:{key}'.encode()).digest()
        mail_id = (1 << 48) | int.from_bytes(digest[:6], 'big')
        mail_template, template = rank_reward(record['rank'])
        scope = '本周的' if WEEK_MAIL.fullmatch(key) else '本帮'
        return dict(record, id=mail_id, sender='帮派', title='太白醉侠排名奖励',
                    text=f"你在{scope}太白醉侠挑战中获得第 {record['rank']} 名，请领取附件中的醉侠礼包。",
                    expires=min(2**31 - 1, record['sent'] + EXPIRE_SECONDS), template=template,
                    mail_template=mail_template, key=key)

    def _rows(self, now):
        inbox = self.store.state.social['drunk_challenge']['rank_mail']
        rows=[self._mail(key, row) for key, row in inbox.items() if now < row['sent'] + EXPIRE_SECONDS]
        books=self.store.state.story_opening.get('meridian_mail')
        if books:
            from story_meridians import book_mail
            expires=min(2**31-1,books['sent']+EXPIRE_SECONDS)
            if now<expires:rows.append(book_mail(self.mall.actor,books,expires))
        if self.lingshi is not None:rows.extend(self.lingshi.weekly_mail_rows(now,EXPIRE_SECONDS))
        rows.extend(self.c.social.gift_inbox(now))
        rows.extend(warehouse_incoming(self.store.state.social['gift_depot']['warehouse_mail'], now))
        rows.extend(haihe_reward_mail(self.store.state.social['haihe_rewards'], now, EXPIRE_SECONDS))
        rows.extend(xiaoye_mail.incoming(self.store.state.social['xiaoye_rewards'], self.mall.actor, now))
        social = self.store.state.social
        rows.extend(league_mail.incoming(social['league_rewards'], social['league_hits'], self.mall.actor, now))
        rows.extend(ticket_recycling.incoming(self.store.state.activity_ticket_mail, self.mall.actor, EXPIRE_SECONDS, now))
        rows.extend(meridian_compensation.incoming(self.store.state.meridian_compensation_mail, self.mall.actor))
        rows.extend(farm.incoming_mail(social[farm.MAIL], now))
        rows.extend(personal_mail.rows(self.store))
        rows.extend(achievement_mail.rows(self.store))
        from native_story_quick import mail_rows as story_quick_mail_rows
        rows.extend(story_quick_mail_rows(self.store))
        from native_quick_events import mail_rows as quick_event_mail_rows
        rows.extend(quick_event_mail_rows(self.store))
        rows.extend(housing_construction.mail_rows(self.store))
        rows.extend(housing_land_auction.refund_rows(self.store))
        rows.extend(housing_villa_auction.refund_rows(self.store))
        rows.extend(housing_villa_union_mail.rows(self.store))
        rows.extend(native_auction.mail_rows(self.store))
        return rows

    def _update(self, row, now, *, claim, slot=None):
        social_lock = self.c.social.lock if row.get('auction') else nullcontext()
        wallet_reward = next((event for event in ('xiaoye', 'league') if f'{event}_reward' in row), None)
        ticket_reward = 'recycled_ticket_batch' in row
        meridian_reward = 'meridian_compensation_batch' in row
        with social_lock, transaction_lock(self.store):
            self.store.assert_current_save()
            if row.get('auction') and row not in self.c.social.gift_inbox(now):
                raise PurchaseError('帮派拍卖成交状态已更新，请刷新邮件。')
            draft = copy.deepcopy(self.store.state)
            if row.get('story_books'):
                from story_meridians import deliver_book
                entry=draft.story_opening['meridian_mail']
                granted=claim and not entry['claimed']
                if granted:
                    for tid in entry['items']:deliver_book(self.store,draft,tid)
                    entry['claimed']=True
                entry['read_at']=entry['read_at'] or max(now,entry['sent'])
                record=dict(read_at=entry['read_at'],claimed=entry['claimed'])
            elif 'achievement' in row:
                record,granted=achievement_mail.update(self.store,draft,row,now,claim,slot)
            elif 'story_quick_mail' in row:
                from native_story_quick import update_mail as update_story_quick_mail
                record,granted=update_story_quick_mail(self.store,draft,row,now,claim,slot)
            elif 'quick_event_mail' in row:
                from native_quick_events import update_mail as update_quick_event_mail
                record,granted=update_quick_event_mail(self.store,draft,row,now,claim,slot)
            elif ticket_reward:
                record = draft.activity_ticket_mail[row['recycled_ticket_batch']]
                granted = claim and not record['claimed']
                if granted:
                    (_, amount), = row['money_attachments']
                    balance = draft.wallets['bound_points'] + amount
                    if balance > MAX_MONEY:
                        raise PurchaseError('绑定点券超过余额上限，回收款仍在邮件中。')
                    draft.wallets['bound_points'] = balance
                    record['claimed'] = True
                record['read_at'] = record['read_at'] or max(now, row['sent'])
            elif meridian_reward:
                record = draft.meridian_compensation_mail[row['meridian_compensation_batch']]
                granted = claim and not record['claimed']
                if granted:
                    meridian_compensation.claim_reward(self.store, draft, row)
                    record['claimed'] = True
                record['read_at'] = record['read_at'] or max(now, row['sent'])
            elif 'house_deed_mail' in row:
                record = draft.legacy_house['mail'][row['house_deed_mail']]
                granted = claim and not record['claimed']
                if granted:
                    housing_construction.claim(self.store, draft, record)
                record['read_at'] = record['read_at'] or max(now, row['sent'])
            elif 'crop_mail' in row:
                entry = draft.social[farm.MAIL].get(row['crop_mail'])
                if entry is None:
                    raise PurchaseError('种植邮件不存在或已过期。')
                requested = 3 if slot is None else 1 << slot
                selected = entry['pending'] & requested if claim else 0
                granted = bool(selected)
                if granted:
                    reward, items = farm.harvest_reward(*entry['harvest'], stolen=entry.get('stolen', False))
                    for i, (tid, count) in enumerate(items):
                        if selected & 1 << i:
                            self.store._deliver(draft, Offer(f'family-farm.{reward}', tid, count, 'points', 0), 1)
                    entry['pending'] ^= selected
                entry['read_at'] = entry['read_at'] or max(now, entry['sent'])
                record = dict(read_at=entry['read_at'], claimed=not entry['pending'])
            elif 'ssr_week' in row:
                record,granted=self.lingshi.update_week_mail(draft,row,now,claim)
            elif 'auction_payout' in row:
                entry = draft.social['gift_depot']['auction']['payouts'][row['auction_payout']]
                entry[4] = entry[4] or max(now, entry[0])
                record, granted = dict(read_at=entry[4], claimed=True), False
            elif 'haihe_reward' in row:
                entry = draft.social['haihe_rewards'][row['haihe_reward']]
                granted = claim and not entry['claimed']
                if granted:
                    tid, count = entry['gift']
                    offer = Offer(f'family.haihe.{tid}', tid, count, 'points', 0, 1)
                    self.store._offer(offer)
                    self.store._deliver(draft, offer, 1)
                    entry['claimed'] = True
                entry['read'] = entry['read'] or max(now, entry['settled'])
                record = dict(read_at=entry['read'], claimed=entry['claimed'])
            elif wallet_reward:
                record = draft.social[f'{wallet_reward}_rewards'][row[f'{wallet_reward}_reward']]
                granted = claim and not record['claimed']
                if granted:
                    silver = draft.wallets.get('bound_silver', 0) + row['bound_silver']
                    if silver > MAX_MONEY:
                        raise PurchaseError('碎银超过余额上限，奖励仍在邮件中。')
                    for tid, count in row['attachments']:
                        offer = Offer(f'family.{wallet_reward}.{tid}', tid, count, 'points', 0, row['attachment_flags'][tid])
                        self.store._offer(offer)
                        self.store._deliver(draft, offer, 1)
                    draft.wallets['bound_silver'] = silver
                    record['claimed'] = True
                record['read_at'] = record['read_at'] or max(now, row['sent'])
            elif row.get('warehouse_reward'):
                mailbox = draft.social['gift_depot']['warehouse_mail']
                entry = mailbox[f"{row['id']:016x}"]
                granted = claim and not entry[3]
                if granted:
                    item = row['exact_attachments'][0]
                    if item.expire_time and item.expire_time <= now:
                        raise PurchaseError('奖励物品已过期。')
                    if not place_reward(draft, item, self.store.policies):
                        raise PurchaseError('Bag is full')
                entry[2] = entry[2] or max(now, entry[0])
                entry[3] = entry[3] or granted
                record = dict(read_at=entry[2], claimed=entry[3])
            elif row.get('family_rename'):
                mailbox = draft.social['gift_depot']['mailbox']
                key = f"{row['id']:016x}"
                read_at, _ = mailbox.get(key, (0, True))
                record, granted = dict(read_at=read_at or max(now, row['sent']), claimed=True), False
                mailbox[key] = [record['read_at'], True]
            elif row.get('depot'):
                mailbox = draft.social['gift_depot']['mailbox']
                key = f"{row['id']:016x}"
                read_at, claimed = mailbox.get(key, (0, False))
                granted = claim and not claimed
                if granted:
                    tid, count = row['attachments'][0]
                    offer = FamilyGifts.offer(tid, count, flags=row.get('attachment_flags', {}).get(tid, 1))
                    self.store._offer(offer)
                    self.store._deliver(draft, offer, 1)
                read_at = read_at or max(now, row['sent'])
                record = dict(read_at=read_at, claimed=claimed or granted)
                mailbox[key] = [record['read_at'], record['claimed']]
            else:
                record = draft.social['drunk_challenge']['rank_mail'][row['key']]
                granted=claim and not record['claimed']
                if granted:
                    offer = Offer(f"family.drunk.rank.{row['template']}", row['template'], 1, 'points', 0, 1)
                    self.store._offer(offer)
                    self.store._deliver(draft, offer, 1)
                    record['claimed'] = True
                if not record['read_at']:
                    record['read_at'] = max(now, record['sent'])
            packets=self.mall.snapshot_packets(draft) if granted else []
            changed = draft != self.store.state
            if changed:
                self.store._commit(draft)
            if changed or claim:
                try:
                    self.mall._restore()
                    if granted and (ticket_reward or meridian_reward and not row['attachments']
                                    or wallet_reward == 'xiaoye' or wallet_reward == 'league' and row['bound_silver']):
                        packets.append(self.mall.money())
                except (ValueError, OSError) as error:
                    self.emit('family_mail_sync_failed', actor=self.mall.actor, mail=row['id'], reason=str(error))
        if claim:
            if granted and ticket_reward:
                self.emit('activity_ticket_recycling_claimed', actor=self.mall.actor, mail=row['id'],
                          bound_points=row['money_attachments'][0][1])
            elif granted and meridian_reward:
                self.emit('retired_item_compensation_claimed', actor=self.mall.actor, mail=row['id'],
                          item=row['item'], count=row['count'])
            elif granted and 'house_deed_mail' in row:
                self.emit('legacy_house_deed_claimed', actor=self.mall.actor, mail=row['id'],
                          house=row['house'], grade=row['grade'])
            elif granted and 'crop_mail' in row:
                self.emit('family_crop_mail_claimed', actor=self.mall.actor, mail=row['id'])
            elif granted and 'ssr_week' in row:
                self.emit(row['event_key']+'_week_mail_claimed',actor=self.mall.actor,week=row['ssr_week'][1],
                          mail_template=row['mail_template'],attachments=row['attachments'])
            elif granted and row.get('story_books'):
                self.emit('story_meridian_mail_claimed',actor=self.mall.actor,attachments=row['attachments'])
            elif granted and row.get('auction'):
                self.emit('family_auction_item_claimed', actor=self.mall.actor, mail=row['id'], attachments=row['attachments'])
            elif granted and row.get('depot'):
                self.emit('family_gift_mail_claimed', actor=self.mall.actor, mail=row['id'], attachments=row['attachments'])
            elif granted and row.get('warehouse_reward'):
                self.emit('family_warehouse_reward_claimed', actor=self.mall.actor, mail=row['id'],
                          template=row['exact_attachments'][0].template_id)
            elif granted and 'haihe_reward' in row:
                self.emit('family_haihe_reward_claimed', actor=self.mall.actor, mail=row['id'], attachments=row['attachments'])
            elif granted and wallet_reward:
                self.emit(f'family_{wallet_reward}_reward_claimed', actor=self.mall.actor, period=row[f'{wallet_reward}_reward'],
                          attachments=row['attachments'], bound_silver=row['bound_silver'])
            elif granted and 'achievement' in row:
                self.emit('achievement_mail_claimed',actor=self.mall.actor,achievement=row['achievement'])
            elif granted and 'story_quick_mail' in row:
                self.emit('story_quick_mail_claimed', actor=self.mall.actor, mail=row['id'], source=row['source'])
            elif granted and 'quick_event_mail' in row:
                self.emit('quick_event_mail_claimed',actor=self.mall.actor,mail=row['id'],source=row['source'])
            elif granted:
                self.emit('family_drunk_rank_mail_claimed', actor=self.mall.actor, rank=row['rank'],
                          template=row['template'], mail_template=row['mail_template'], encounter=row['key'])
            return [*packets, wire.claim_result(row['id'])]
        return [wire.read_mail(self.mall.actor, self.role['name'], dict(row,**record))]

    def handle_request(self, mid, packet):
        if mid == wire.DELETE_REQ:
            try:
                ids = wire.decode_delete_request(packet, self.mall.actor)
            except ValueError:
                return []
            try:
                auction_ids = tuple(i for i in ids if i >> 48 == native_auction.MAIL_PREFIX >> 48)
                achv_ids = tuple(i for i in ids if i >> 48 == achievement_mail.MAIL_PREFIX >> 48)
                other_ids = tuple(i for i in ids if i not in auction_ids and i not in achv_ids)
                replies = []
                if auction_ids:
                    replies = native_auction.delete_mail(self, auction_ids)
                if achv_ids:
                    replies = achievement_mail.delete(self, achv_ids)
                if other_ids:
                    replies = personal_mail.delete(self, other_ids)
                return replies or [wire.delete_result()]
            except (OSError, PurchaseError) as error:
                now = int(self.store.wall_clock())
                message = '邮件存档暂时无法写入，请稍后重试。' if isinstance(error, OSError) else str(error)
                return [wire.delete_result(LOCAL_REJECT), build_system_chat(message, server_time=now)]
        if mid == wire.WRITE_REQ:
            try:
                command = wire.decode_write_request(packet, self.mall.actor)
            except ValueError:
                return []
            now = int(self.store.wall_clock())
            try:
                return personal_mail.send(self, command, packet, now)
            except (ValueError, OSError) as error:
                message = '邮件存档暂时无法写入，请稍后重试。' if isinstance(error, OSError) else str(error)
                return [wire.write_result(0, LOCAL_REJECT), build_system_chat(message, server_time=now)]
        if mid == wire.BATCH_CLAIM_REQ:
            try:
                entries = wire.decode_batch_claim_request(packet, self.mall.actor)
            except ValueError:
                return []
            now = int(self.store.wall_clock())
            replies = []
            stopped_message = None
            for mail_id, mode in entries:
                row = next((r for r in self._rows(now) if r['id'] == mail_id), None)
                if row is None or row.get('claimed'):
                    continue
                try:
                    if row.get('personal'):
                        replies.extend(personal_mail.update(self, row, now, mode, None))
                    elif row.get('commodity_auction'):
                        replies.extend(native_auction.update_mail(self, row, now, mode, None))
                    elif row.get('legacy_land_refund'):
                        replies.extend(housing_land_auction.update_refund(self, row, now, claim=True))
                    elif row.get('villa_land_refund'):
                        replies.extend(housing_villa_auction.update_refund(self, row, now, claim=True))
                    elif not row.get('villa_union_notice'):
                        replies.extend(self._update(row, now, claim=True, slot=None))
                except (OSError, PurchaseError) as error:
                    stopped_message = '背包空间不足，部分附件仍在邮件中。' if str(error) == 'Bag is full' else str(error)
                    break
            rows = sorted(self._rows(now), key=lambda row: (row['claimed'], -row['sent'], row['id']))
            replies.append(wire.mail_list(rows[:wire.MAX_MAIL]))
            if stopped_message:
                replies.append(build_system_chat(stopped_message, server_time=now))
            return replies
        if mid not in (wire.LIST_REQ, wire.READ_REQ, wire.CLAIM_REQ):
            return None
        try:
            decoded = wire.decode_request(mid, packet, self.mall.actor)
        except ValueError:
            return []
        claim = mid == wire.CLAIM_REQ
        mail_id, mode, slot = decoded if claim else (decoded, None, None)
        now = int(self.store.wall_clock())
        packets = []
        try:
            if mid == wire.LIST_REQ:
                if self._recover_retired_items(now):
                    packets.extend(self.mall.snapshot_packets())
                self._deliver_inbox(now)
                if self.store.state.social['alliance_id']:
                    self.c.social.settle_xiaoye_mail(now)
                if self.store.state.social['league_hits']:
                    self.c.social.settle_league_mail(now)
                rows = sorted(self._rows(now), key=lambda row: (row['claimed'], -row['sent'], row['id']))
                listed = rows[:wire.MAX_MAIL]
                self.unread_gifts.update(row['id'] for row in listed if not row['read_at']
                                         and (row.get('depot') or row.get('family_rename') or 'auction_payout' in row
                                              or 'xiaoye_reward' in row or 'league_reward' in row
                                              or 'recycled_ticket_batch' in row or 'meridian_compensation_batch' in row
                                              or 'crop_mail' in row or 'achievement' in row
                                              or 'house_deed_mail' in row
                                              or row.get('legacy_land_refund')
                                              or row.get('villa_land_refund')
                                              or row.get('villa_union_notice')
                                              or row.get('commodity_auction')
                                              or row.get('personal')))
                return [*packets, wire.mail_list(listed)]
            row = next((r for r in self._rows(now) if r['id'] == mail_id), None)
            if row is None:
                raise PurchaseError('邮件不存在或已过期。')
            if row.get('personal'):
                return personal_mail.update(self, row, now, mode, slot)
            if row.get('commodity_auction'):
                return native_auction.update_mail(self, row, now, mode, slot)
            if row.get('villa_union_notice'):
                if claim:
                    raise PurchaseError('该邮件为预共建关系通知，没有附件。')
                return housing_villa_union_mail.read(self, row, now)
            if row.get('legacy_land_refund'):
                if mode == wire.CLAIM_ITEM:
                    raise PurchaseError('请领取邮件中的银两。')
                return housing_land_auction.update_refund(self, row, now, claim=claim)
            if row.get('villa_land_refund'):
                if mode == wire.CLAIM_ITEM:
                    raise PurchaseError('请领取邮件中的银两。')
                return housing_villa_auction.update_refund(self, row, now, claim=claim)
            slots = (None, 0, 1) if 'crop_mail' in row else (None, 0)
            if 'achievement' in row or 'story_quick_mail' in row or 'quick_event_mail' in row:slots=(None,*range(len(row['items'])))
            if slot not in slots or mode == wire.CLAIM_MONEY and 'money_attachments' not in row:
                raise PurchaseError('无效邮件附件位置。')
            if mode == wire.CLAIM_ITEM and 'meridian_compensation_batch' in row and not row['attachments']:
                raise PurchaseError('该补偿是碎银附件，请领取邮件货币。')
            return self._update(row, now, claim=claim, slot=slot)
        except (OSError, PurchaseError) as error:
            if mid == wire.LIST_REQ:
                reply = wire.mail_list([], error=LOCAL_REJECT)
            elif mid == wire.READ_REQ:
                reply = wire.read_mail(self.mall.actor, self.role['name'], None, error=LOCAL_REJECT)
            else:
                reply = wire.claim_result(mail_id, LOCAL_REJECT)
            if isinstance(error, OSError):
                message = '邮件存档暂时无法写入，请稍后重试。'
            elif str(error) == 'Bag is full':
                message = '背包空间不足，附件仍在邮件中。'
            else:
                message = str(error)
            return [*packets, reply, build_system_chat(message, server_time=now)]
