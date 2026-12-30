"""真实角色帮派查询与创建/申请/退出；身份和扣费由统一社交存档提交。"""
import hashlib
import struct
import time

import family_dkp
import family_tech
import family_tour
import family_free_war as free_war
import family_free_war_aid as free_war_aid
import family_manor
import family_manor_battle as manor_battle
import family_manor_bids as manor_bids
import family_manor_imprints as manor_imprints
import family_manor_buildings as manor_build
import family_manor_guards as manor_guards
import family_manor_production as manor_production
import family_manor_quests as manor_quest
import family_union
import family_union_war
import family_free_war_report as free_war_report
import family_friendship as friendship
import family_league as league
import family_league_schedule
import family_protocol as protocol
import family_rebate as rebate
import family_resource_donation as resources
import family_xiaoye as xiaoye
from actor_detail_protocol import social_fields
from family_auction import FamilyAuction
from family_gift_depot import FamilyGifts
from family_warehouse import FamilyWarehouse
from native_purchase_store import FamilySavePending, PurchaseError
from native_social import SocialError
from native_system_chat import build_system_chat
from skill_protocol import response
from weekly_calendar_state import week_start


HOME_MAP, HOME_PLANE = 250014, 74304
FAMILY_VISITOR_BUFF = 66704
HOME_TRANSPORTS = (
    (10104669, 477, 68055, 157833, 222, {1010466900: None, 1010466901: 250018}),
    (10104757, 573, 135657, 146639, 270, {1010475700: 250014}),
)
HOME_ROUTES = {fn: (template, point, dest) for template, point, _, _, _, routes in HOME_TRANSPORTS
               for fn, dest in routes.items()}


def _kick_packets(records):
    return [protocol.build_kick_notice(record['family_id'], record['family_name'], record['operator'],
                                       record['operator_name'], actor) for actor, record in records]


def active_home(coordinator):
    if not coordinator.scene_ready:
        return None
    context = coordinator.instances.context
    if (context is None or 'drunk_visit' in context or context['plane_id'] != HOME_PLANE or context['map_id'] != HOME_MAP
            or context['phase'] != 'active' or coordinator.instances.mall.store.state.travel['pending'] is not None):
        return None
    current = coordinator.social.membership(coordinator.role['actor_id'])['family_id']
    return current if current == context['id'] else None


def formal_home_member(coordinator):
    family = active_home(coordinator)
    if family is not None:
        entry = coordinator.active[0].entry_skills
        if entry is None or entry.state is None or not entry._buff(
                entry.state, coordinator.role['actor_id'], FAMILY_VISITOR_BUFF, entry.clock()):
            return family
    return None


class FamilyService:
    def __init__(self, actor, emit, social, *, enter_home=None, enter_activity=None, team_provider=None, clock=time.time,
                 manor_imprint_prepare=None, manor_imprint_install=None, resource_npc=None, current_map=None):
        self.actor, self.emit, self.social, self.clock = actor, emit, social, clock
        self.enter_home = enter_home
        self.enter_activity = enter_activity
        self.team_provider = team_provider
        self.resource_npc = resource_npc
        self.current_map = current_map
        self.warehouse = FamilyWarehouse(social)
        self.gifts = FamilyGifts(social, self.warehouse._context)
        self.auction = FamilyAuction(social)
        from native_auction import AuctionHouse
        self.commodity_auction = AuctionHouse(social,self.auction)
        self.field_work = None
        self.manor_work = None
        self.manor_imprint_offer = None
        self.manor_imprint_prepare = manor_imprint_prepare
        self.manor_imprint_install = manor_imprint_install
        self.next_review_poll = 0
        self.salary_flag = False
        self.activity_snapshot = (False, 0, 0)
        self.feitian_open = False
        self.feitian_finish = None
        self.elite_snapshot = None
        self.commander_snapshot = None
        self.duty_snapshot = None
        self.social_revision = self.expel_revision = social.mall.store.social_revision
        self.seen_invites = set()
        self.seen_friend_inquiries = set()
        self.seen_aid_inquiries = set()
        self.friend_snapshot = bytes(3)
        self.free_war_snapshot = bytes(8)
        self.free_war_auto_snapshot = None
        self.seen_union_war_offers = set()
        self.union_snapshot = family_union.build_info(None)[12:]
        self.union_dkp_admins = ()
        self.union_guild_balance = None
        self.union_id = 0
        self.social_view = None
        self.seen_union_invites = set()
        self.seen_union_membership = set()
        self.xiaoye_focus_snapshot = ()
        self.league_week_step = None

    def _elite_sync(self, family, *, requested=False):
        current = None if family is None else (family['id'], tuple(family.get('elites', ())))
        before, self.elite_snapshot = self.elite_snapshot, current
        if current is None:
            return [protocol.build_elites((), error=protocol.LOCAL_REJECT)] if requested else []
        guild, roster = current
        packets = [protocol.build_elites(roster)] if requested or before is not None and before != current else []
        if before is not None and before[0] == guild and (self.actor in before[1]) != (self.actor in roster):
            leader = next(member for member in family['members'] if member['id'] == family['leader'])
            packets.append(protocol.build_elite_notice(guild, leader['name'], self.actor in roster))
        return packets

    def _commander_sync(self, family, *, requested=False):
        current = None if family is None else (family['id'], family.get('commanders', ()))
        before, self.commander_snapshot = self.commander_snapshot, current
        if current is None:
            return [protocol.build_chancellors((), error=protocol.LOCAL_REJECT)] if requested else []
        guild, roster = current
        changed = before != current and (before is not None or bool(roster))
        packets = [protocol.build_chancellors(roster)] if requested or changed else []
        if before is not None and before[0] == guild and (self.actor in before[1]) != (self.actor in roster):
            leader = next(member for member in family['members'] if member['id'] == family['leader'])
            packets.append(protocol.build_chancellor_notice(guild, leader['name'], self.actor in roster))
        return packets

    def _family_simple(self, family):
        return protocol.build_family_simple(family, now=int(self.social.mall.store.wall_clock()))

    def _family_info(self, family):
        return protocol.build_family_info(family, now=int(self.social.mall.store.wall_clock()))

    def _duty_sync(self, family, *, refresh=False, expelled=()):
        revision = self.social.mall.store.social_revision
        externally_updated = revision != self.social_revision
        self.social_revision = revision
        current = None
        if family is not None:
            leader = next(member for member in family['members'] if member['id'] == family['leader'])
            penalty = manor_bids.penalty_at(family.get('manor_penalty'), int(self.social.mall.store.wall_clock()))
            current = (family['id'], leader['id'], leader['name'], {row['id']: row['duty'] for row in family['members']},
                       family['name'], family['logo'], family['word'], penalty)
        before, self.duty_snapshot = self.duty_snapshot, current
        if current is None:
            return []
        refresh = refresh or (before is None and externally_updated)
        kicked, changed = _kick_packets(expelled), []
        packets = []
        if before is not None and before[0] == current[0]:
            prior, duties = before[3], current[3]
            changed = [actor for actor in duties if actor in prior and prior[actor] != duties[actor]]
            refresh = refresh or before[1] != current[1] or before[4:7] != current[4:7]
            if not refresh and before[7] != current[7]:
                packets.append(self._family_simple(family))
            packets.extend(protocol.build_duty_change(actor, before[2], prior[actor], duties[actor]) for actor in changed)
            packets.extend(protocol.build_member_join_notice(member) for member in family['members']
                           if member['id'] not in prior)
            unseen = prior.keys() - duties.keys() - {actor for actor, _ in expelled}
            if unseen:
                kicked.extend(_kick_packets(self.social.expulsion_notices(sorted(unseen), family=current[0])))
        packets.extend(kicked)
        if refresh:
            packets.append(self._family_info(family))
        if refresh or kicked:
            packets.append(protocol.build_family_members(family))
        if refresh or self.actor in changed:
            packets.extend(self._badge_sync(refresh=True))
        return packets

    def _badge_sync(self, profile=None, *, initial=False, refresh=False):
        if profile is None:
            profile = self.social.badge_profile()
        current = social_fields(profile)
        before, self.social_view = self.social_view, current
        packets = []
        if refresh or not initial and before is not None and before != current:
            packets.append(current.update(self.actor))
        if (initial and profile['family_id']
                or current.badge_display != (before.badge_display if before else protocol.DISPLAY_UNION)):
            packets.append(protocol.build_badge_display_notice(current.badge_display))
        return packets

    def field_runtimes(self):
        return tuple(work for work in (self.field_work, self.manor_work) if work is not None)

    def _expulsion_sync(self):
        from actor_detail_protocol import build_social_state
        from native_social import role_fields

        store = self.social.mall.store
        revision = store.social_revision
        if revision == self.expel_revision:
            return []
        try:
            records = () if self.social.membership(self.actor)['family_id'] else self.social.expulsion_notices((self.actor,))
            packets = _kick_packets(records)
            if records:
                packets.append(build_social_state(self.actor, role_fields(self.social.root, self.social.role,
                                                                          now=store.wall_clock())))
                runtimes = self.field_runtimes()
                for work in runtimes:
                    packets.extend(work.close_scene())
                if runtimes:
                    packets.append(runtimes[0].snapshot())
        except OSError as error:
            self.emit('family_expulsion_sync_failed', actor=self.actor, reason=str(error))
            return []
        self.expel_revision = revision
        return packets

    def _invite_sync(self):
        try:
            incoming, results = self.social.invitation_updates()
        except (SocialError, OSError) as error:
            self.emit('family_invite_sync_failed', actor=self.actor, reason=str(error))
            return []
        packets = [protocol.build_invite_notice(inviter, name, family, title)
                   for token, inviter, name, family, title in incoming if token not in self.seen_invites]
        self.seen_invites = {row[0] for row in incoming}
        packets.extend(protocol.build_invite_result(row['actor'], row['name'], row['accepted']) for row in results)
        return packets

    def _free_war_sync(self, *, requested=False):
        try:
            view, family, offers = self.social.family_free_war_view(include_aiding=True, include_union=True)
            packet = free_war.build_info(*view, notify=not requested)
        except OSError as error:
            self.emit('family_free_war_sync_failed', actor=self.actor, reason=str(error))
            return []
        before, self.free_war_snapshot = self.free_war_snapshot, packet[12:]
        if requested:
            return [packet]
        packets = [packet] if before != self.free_war_snapshot else []
        current = (family['id'], family['union_id'], family['auto_war']) if family is not None else None
        old, self.free_war_auto_snapshot = self.free_war_auto_snapshot, current
        if current is not None and current != old and (old is not None or current[1] or not current[2]):
            packets.append(self._family_simple(family))
        packets.extend(family_union_war.build_inquiry(*offer) for offer in offers
                       if offer[0] not in self.seen_union_war_offers)
        self.seen_union_war_offers = {offer[0] for offer in offers}
        return packets

    def _friend_sync(self, *, requested=False):
        try:
            friends, inquiries, results, aiding, aided, aid_inquiries = self.social.friendship_view(
                notifications=not requested, include_aid=True)
        except OSError as error:
            self.emit('family_friendship_sync_failed', actor=self.actor, reason=str(error))
            return []
        packet = friendship.build_info(friends, aiding, aided, notify=not requested)
        before, self.friend_snapshot = self.friend_snapshot, packet[12:]
        packets = [packet] if requested or before != self.friend_snapshot else []
        if not requested:
            packets.extend(friendship.build_inquiry(sender, name)
                           for token, sender, name in inquiries if token not in self.seen_friend_inquiries)
            self.seen_friend_inquiries = {row[0] for row in inquiries}
            packets.extend(free_war_aid.build_inquiry(sender, name, charged)
                           for token, sender, name, charged in aid_inquiries if token not in self.seen_aid_inquiries)
            self.seen_aid_inquiries = {row[0] for row in aid_inquiries}
            for accepted in results:
                packets.append(friendship.build_reply(friendship.ANSWER_REQ, 0 if accepted else protocol.LOCAL_REJECT))
                if not accepted:
                    packets.append(build_system_chat('对方拒绝了友好帮派申请。', server_time=int(self.clock())))
        return packets

    def _union_sync(self, *, requested=False):
        try:
            _, own, invites, outcome, member_invites, notices = self.social.family_union_view(
                notifications=not requested)
        except (OSError, ValueError) as error:
            self.emit('family_union_sync_failed', actor=self.actor, reason=str(error))
            return []
        packet = family_union.build_info(own)
        if requested:
            return [packet]
        before, self.union_snapshot = self.union_snapshot, packet[12:]
        union_id = own['id'] if own is not None else 0
        packets = []
        if outcome is not None:
            session, success = outcome
            packets.append(family_union.build_result(family_union.CREATE_REQ, 0 if success else protocol.LOCAL_REJECT))
            if not success:
                packets.append(build_system_chat('帮派联盟创建未获全员确认。', server_time=int(self.clock())))
            elif union_id == session:
                packets.append(family_union.build_info(own, created=True))
        if before != self.union_snapshot and not (outcome is not None and outcome == [union_id, True]):
            packets.append(packet)
        previous = self.union_guild_balance
        guild = (next(row for row in own['members'] if any(member['id'] == self.actor for member in row['members']))
                 if own is not None else None)
        self.union_guild_balance = (guild['id'], guild['money'], guild['jade']) if guild is not None else None
        if previous is not None and guild is not None and previous[0] == guild['id'] and previous != self.union_guild_balance:
            packets.append(self._family_simple(guild))
        if union_id and union_id != self.union_id:
            packets.append(self.social.mall.money())
        self.union_id = union_id
        packets.extend(family_union.build_invite(session, view) for session, view in invites
                       if session not in self.seen_union_invites)
        self.seen_union_invites = {session for session, _ in invites}
        packets.extend(inquiry for token, inquiry in member_invites if token not in self.seen_union_membership)
        self.seen_union_membership = {token for token, _ in member_invites}
        admins = own['dkp_admins'] if own is not None else ()
        for notice in notices:
            if notice[0] in (family_union.ELITE_NFY, family_union.DKP_ADMIN_NFY):
                kind, granted, operator = notice
                if kind == family_union.ELITE_NFY or granted == (self.actor in admins):
                    packets.append(family_union.build_member_role_notice(kind, self.actor, operator, granted))
            else:
                packets.append(family_union.build_member_result(*notice))
        if admins != self.union_dkp_admins:
            packets.append(family_union.build_dkp_admins(admins))
            self.union_dkp_admins = admins
        return packets

    def _handle_union(self, mid, request, inner):
        if mid == family_union.QUERY_REQ:
            return self._union_sync(requested=True)
        if mid == family_union.EVENT_REQ:
            return [self.social.family_union_events(**request)]
        if mid in (family_union.LIST_REQ, family_union.SEARCH_REQ):
            rows, *_ = self.social.family_union_view()
            if mid == family_union.LIST_REQ:
                return [family_union.build_list(rows, **request)]
            match = next((row for row in rows if row['name'] == request['name']), None)
            return [family_union.build_search(match, 0 if match is not None else protocol.LOCAL_REJECT)]
        if mid in family_union.GOVERNANCE_QUERIES:
            return [self.social.family_union_roster(mid, request)]
        token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
        try:
            if mid in family_union.CREATION or mid == family_union.TRANSFER_REQ:
                from native_raid_team import RaidTeam

                team = self.team_provider() if self.team_provider is not None else None
                if mid == family_union.TRANSFER_REQ:
                    online = {peer['actor'] for peer in team.registry.online()} if isinstance(team, RaidTeam) else ()
                    self.social.manage_family_union_governance(mid, request, token, online=online)
                else:
                    room = team.registry.room_snapshot(team.team_id) if isinstance(team, RaidTeam) else None
                    self.social.manage_family_union_creation(mid, request, token, room)
            elif mid in family_union.GOVERNANCE:
                self.social.manage_family_union_governance(mid, request, token)
            elif mid in family_union.ECONOMY or mid in family_union.DISTRIBUTIONS or mid in family_union.CHECKS:
                self.social.manage_family_union_economy(mid, request, token)
            else:
                self.social.manage_family_union_membership(mid, request, token)
        except (OSError, ValueError) as error:
            notice = ('帮派联盟操作暂时无法保存。' if isinstance(error, OSError)
                      and not isinstance(error, FamilySavePending) else str(error))
            word = request['word'] if mid in (family_union.SET_BADGE_REQ, family_union.CHECK_BADGE_REQ) else ''
            return [family_union.build_result(mid, protocol.LOCAL_REJECT, word=word),
                    build_system_chat(notice, server_time=int(self.clock()))]
        if mid in (family_union.RENAME_REQ, family_union.CHECK_NAME_REQ):
            replies = [family_union.build_result(mid, name=request['name'])]
        elif mid in (family_union.SET_BADGE_REQ, family_union.CHECK_BADGE_REQ):
            replies = [family_union.build_result(mid, word=request['word'])]
        elif mid in family_union.DISTRIBUTIONS:
            replies = [family_union.build_result(mid, distributed=tuple(guild for guild, amount in request['shares'].items()
                                                                       if amount))]
        else:
            replies = [] if mid == family_union.CREATE_REQ else [family_union.build_result(mid)]
        if mid in family_union.CHECKS:
            return replies
        if mid == family_union.PAYUP_REQ and (family := self.social.family_for(self.actor)) is not None:
            self.union_guild_balance = (family['id'], family['money'], family['jade'])
            replies.append(self._family_simple(family))
        return [*replies, *self._union_sync()]

    def _activity_sync(self, *, requested=None):
        try:
            haihe, feitian, family, finished = self.social.activity_statuses()
        except OSError as error:
            self.emit('family_activity_status_failed', actor=self.actor, reason=str(error))
            return []
        packets = []
        if requested == protocol.ACTIVITY_REQ or haihe != self.activity_snapshot:
            packets.append(protocol.build_activity_state(*haihe))
        if requested == protocol.XIULUOCHENG_REQ:
            packets.append(protocol.build_feitian_state(feitian))
        elif feitian != self.feitian_open:
            packets.append(protocol.build_feitian_state(feitian, notify=True))
        current_finish = (family['id'], finished) if family is not None else (0, 0)
        if finished and self.feitian_finish is not None and current_finish != self.feitian_finish:
            packets.append(protocol.build_feitian_clear())
            if feitian:
                packets.append(build_system_chat('非天之境已通关，活动将在通关一小时后结束。', server_time=int(self.clock())))
        self.feitian_finish = current_finish
        self.activity_snapshot, self.feitian_open = haihe, feitian
        focus = family['xiaoye_focus'] if family else ()
        if focus != self.xiaoye_focus_snapshot:
            self.xiaoye_focus_snapshot = focus
            packets.append(xiaoye.build_focus_notice(focus))
        return [*packets, *self._elite_sync(family), *self._commander_sync(family), *self._duty_sync(family)]

    def _settle_haihe(self):
        from family_drunk_mail_protocol import new_mail

        try:
            settled = self.social.settle_haihe()
        except (OSError, SocialError) as error:
            self.emit('family_haihe_reward_retry', actor=self.actor, reason=str(error))
            return []
        if not settled:
            return []
        family = self.social.membership(self.actor)['family_id']
        packets = [protocol.build_self_contribution(total, notify=True)
                   for total, key in settled if int(key, 16) == family]
        return [*packets, new_mail()]

    def _settle_manor_raid(self, now):
        try:
            results = self.social.settle_manor_raid_rewards(now)
        except (OSError, ValueError) as error:
            self.emit('family_manor_raid_reward_retry', actor=self.actor, reason=str(error))
            return []
        packets = []
        for honor, contribution, currency_changed in results:
            if contribution is not None:
                packets.append(protocol.build_self_contribution(contribution, notify=True))
            if currency_changed:
                packets.append(self.social.mall.money())
            if honor < 50:
                packets.append(build_system_chat('您的地盘掠夺荣誉分数低于50分。', server_time=now))
        return packets

    def initial(self):
        joined, rejected = self._receive_reviews()
        family = self._maintain() or joined or self.social.family_for(self.actor)
        self.salary_flag = self.social.salary_claimed()
        packets = [self._family_info(family)] if family else []
        packets.extend(self._duty_sync(family))
        if family and 'construction' in family:
            packets.append(protocol.build_construction(family['id'], family['construction']))
        if family and 'tech' in family:
            packets.append(family_tech.info(family['id'], family))
        return [*packets, *self._review_notice(joined, rejected), *self._invite_sync(), *self._free_war_sync(),
                *self._friend_sync(), *self._union_sync(), *self._badge_sync(initial=True),
                *self.auction.poll_replies()]

    def _receive_reviews(self):
        try:
            return self.social.receive_reviews()
        except (SocialError, OSError) as error:
            self.emit('family_review_sync_failed', actor=self.actor, reason=str(error))
            return None, 0

    def _maintain(self):
        try:
            return self.social.maintain_family()
        except (SocialError, OSError) as error:
            self.emit('family_maintenance_failed', actor=self.actor, reason=str(error))
            return None

    def _review_notice(self, family, rejected):
        if family is not None:
            return [build_system_chat(f"你已加入帮派：{family['name']}。", server_time=int(self.clock()))]
        if rejected:
            return [build_system_chat(f'{rejected} 条入帮申请未获通过。', server_time=int(self.clock()))]
        return []

    def poll_replies(self):
        now = self.clock()
        if now < self.next_review_poll:
            return []
        self.next_review_poll = now + 1
        family, rejected = self._receive_reviews()
        maintained = self._maintain()
        league_now = int(self.social.mall.store.wall_clock())
        league_season = league.season_at(league_now)
        playoff_updates = []
        if league_season is not None and league_season.regular_week(league_now):
            week = week_start(league_now)
            elapsed = league_now - week
            step = sum(elapsed >= mark for mark in (league.DRAW_OFFSET, league.FIRST_END, league.SECOND_END))
            if step and self.league_week_step != (week, step):
                try:
                    draw_week, groups, _ = self.social.league_draw()
                    self.social.league_rounds(draw_week, groups)
                    if league_now >= league_season.playoff_starts:
                        playoff_updates.append(self.social.league_playoff_panel()[1])
                except (ValueError, OSError) as error:
                    self.emit('family_league_draw_failed', actor=self.actor, reason=str(error))
                else:
                    self.league_week_step = (week, step)
        salary_flag = self.social.salary_claimed()
        reset_salary = self.salary_flag and not salary_flag
        self.salary_flag = salary_flag
        activity = [*self._expulsion_sync(), *self._invite_sync(), *self._free_war_sync(), *self._friend_sync(),
                    *self._union_sync(), *playoff_updates, *self._activity_sync(), *self._badge_sync(),
                    *self._settle_haihe(), *self._settle_manor_raid(league_now),
                    *self.auction.poll_replies(),*self.commodity_auction.poll_replies()]
        if family is not None:
            from actor_detail_protocol import build_social_state
            from native_social import role_fields
            return [self._family_info(family),
                    build_social_state(self.actor, role_fields(self.social.root, self.social.role)),
                    *self._review_notice(family, rejected), *activity]
        packets = [*self._review_notice(family, rejected), *activity]
        if maintained is not None:
            packets.insert(0, self._family_simple(maintained))
            if 'construction' in maintained:
                packets.insert(1, protocol.build_construction(maintained['id'], maintained['construction']))
            if 'tech' in maintained:
                packets.insert(1, family_tech.info(maintained['id'], maintained))
        if reset_salary:
            from actor_detail_protocol import build_social_state
            from native_social import role_fields
            store = self.social.mall.store
            packets.append(build_social_state(self.actor, role_fields(self.social.root, self.social.role, now=store.wall_clock())))
        return packets

    def handle_request(self, mid, inner):
        if mid == resources.REQUEST:
            try:
                kind, npc, position = resources.decode(inner, self.actor)
            except ValueError:
                return []
            mall = self.social.mall
            try:
                if npc and (self.resource_npc is None or not self.resource_npc(npc)):
                    raise SocialError('请在帮派资源管理员附近上交。')
                key = hashlib.sha256((mall.nonce + ':resource:').encode() + inner).hexdigest()
                packets, family, total = self.social.submit_resources(kind, position, key)
            except (OSError, PurchaseError, SocialError) as error:
                self.emit('family_resources_rejected', actor=self.actor, kind=kind, reason=str(error))
                notice = '帮派资源上交存档写入失败。' if isinstance(error, OSError) else str(error)
                return [resources.result(self.actor, kind, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(mall.store.wall_clock()))]
            return [*packets, mall.money(), self._family_info(family), protocol.build_family_members(family),
                    protocol.build_self_contribution(total, notify=True), resources.result(self.actor, kind)]
        if mid in (rebate.CLAIM, rebate.QUERY):
            try:
                tier = rebate.decode(mid, inner, self.actor)
            except ValueError:
                return []
            if mid == rebate.QUERY:
                return [rebate.query_packet(*self.social.rebate_status())]
            try:
                packets = self.social.claim_rebate(tier)
            except (OSError, PurchaseError, SocialError) as error:
                self.emit('family_rebate_claim_failed', actor=self.actor, tier=tier, reason=str(error))
                notice = '帮主返利暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [rebate.claim_packet(tier, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.social.mall.store.wall_clock()))]
            return [*packets, rebate.claim_packet(tier)]
        if mid in manor_imprints.REQUESTS:
            try:
                kind, *arguments = manor_imprints.decode_request(mid, inner, self.actor)
            except ValueError:
                return []
            if kind != manor_imprints.DIPAN:
                return None
            try:
                return manor_imprints.handle(self, mid, arguments, inner)
            except (OSError, PurchaseError, SocialError) as error:
                self.emit('family_manor_imprint_failed', actor=self.actor, mid=mid, reason=str(error))
                code = protocol.LOCAL_REJECT
                if mid == manor_imprints.QUERY:
                    now = int(self.social.mall.store.wall_clock())
                    packet = manor_imprints.sync(manor_imprints.week_view(None, now), 0, error=code)
                elif mid == manor_imprints.GET_REQ:
                    packet = manor_imprints.offers((), error=code)
                else:
                    packet = manor_imprints.result(mid, error=code)
                notice = '领地印记暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [packet, build_system_chat(notice, server_time=int(self.social.mall.store.wall_clock()))]
        if mid == xiaoye.FOCUS_REQ:
            try:
                battle, *slots = xiaoye.decode_request(mid, inner, self.actor)
            except ValueError:
                return []
            try:
                focus = self.social.set_xiaoye_focus(battle, slots)
            except (OSError, PurchaseError, SocialError) as error:
                self.xiaoye_focus_snapshot = ()  # 原7F92错误处理会清空客户端标记。
                notice = '枭野据点标记暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [xiaoye.build_focus_result(battle, error=protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.social.mall.store.wall_clock()))]
            self.xiaoye_focus_snapshot = focus
            return [xiaoye.build_focus_result(battle, focus)]
        if mid in (xiaoye.QUERY_REQ, xiaoye.JOIN_REQ, xiaoye.FULL_AREA_REQ, xiaoye.FINAL_RANK_REQ):
            try:
                battle, = xiaoye.decode_request(mid, inner, self.actor)
            except ValueError:
                return []
            if mid == xiaoye.QUERY_REQ:
                report = self.social.xiaoye_report(battle)
                self.xiaoye_focus_snapshot = report.family['xiaoye_focus'] if report.family else ()
                return [xiaoye.build_query(battle, report)]
            if mid == xiaoye.FULL_AREA_REQ:
                return [xiaoye.build_full_areas(self.social.xiaoye_report(battle))]
            if mid == xiaoye.FINAL_RANK_REQ:
                return xiaoye.build_final_rank(self.social.xiaoye_final_rank())
            try:
                self.social.open_xiaoye_prior()
            except (OSError, PurchaseError, SocialError) as error:
                notice = '枭野争锋开启记录暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [xiaoye.build_join_result(battle, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.social.mall.store.wall_clock()))]
            return [xiaoye.build_join_result(battle)]
        if mid not in protocol.REQUEST_IDS:
            packets = self.warehouse.handle_request(mid, inner)
            if packets is not None:
                return packets
            packets = self.gifts.handle_request(mid, inner)
            if packets is not None:
                return packets
            packets = self.commodity_auction.handle_request(mid, inner)
            if packets is not None:
                return packets
            packets = self.auction.handle_request(mid, inner)
            if packets is not None:
                return packets
            runtimes = self.field_runtimes()
            for work in runtimes:
                pending = work.pending
                packets = work.handle_request(mid, inner)
                if packets is not None:
                    if pending is None and work.pending is not None:
                        return [*(packet for other in runtimes if other is not work
                                  for packet in other.cancel_collection()), *packets]
                    return packets
            return None
        try:
            request = protocol.decode_request(mid, inner, self.actor)
            for field in ('name', 'word', 'reason'):
                if field in request:
                    request[field] = request[field].decode('utf-8')
            if mid == protocol.LIST_REQ and not 1 <= request['count'] <= 15:
                raise ValueError('每页帮派数量须为1至15')
            if mid in (protocol.LEAVE_REQ, protocol.JOIN_LIST_REQ, protocol.UPGRADE_REQ, protocol.DAY_DONATE_REQ,
                       protocol.SALARY_REQ, protocol.HEALTH_REQ) and request['reserved'] != 0:
                raise ValueError('帮派请求标记错误')
        except ValueError as error:
            self.emit('family_request_rejected', actor=self.actor, mid=mid, reason=str(error))
            if mid == family_tour.LIST_REQ:
                return [family_tour.directory((), error=protocol.LOCAL_REJECT)]
            if mid == family_tour.BLACK_LIST_REQ:
                return [family_tour.black_list(error=protocol.LOCAL_REJECT)]
            if mid in family_tour.ACTIONS:
                return [family_tour.result(mid, error=protocol.LOCAL_REJECT)]
            if mid == family_tech.INFO_REQ:
                return [family_tech.info(error=protocol.LOCAL_REJECT)]
            if mid in family_tech.ACTIONS:
                return [family_tech.result(mid, error=protocol.LOCAL_REJECT)]
            if mid == protocol.RENAME_REQ and int.from_bytes(inner[16:24], 'big') == self.actor:
                return [protocol.build_rename_result(error=protocol.LOCAL_REJECT)]
            if mid == family_union.EVENT_REQ:
                return [family_union.build_events(family_union.EVENT_GENERAL, error=protocol.LOCAL_REJECT)]
            if mid in manor_build.ACTIONS:
                return [manor_build.result(mid, {}, error=protocol.LOCAL_REJECT)]
            if mid == manor_battle.REPAIR_REQ:
                return [manor_battle.repair_reply(protocol.LOCAL_REJECT)]
            if mid == family_manor.RENAME_REQ:
                return [family_manor.rename_reply(protocol.LOCAL_REJECT),
                        build_system_chat(str(error), server_time=int(self.clock()))]
            if mid == manor_guards.HIRE_REQ:
                return [manor_guards.hire_reply(error=protocol.LOCAL_REJECT)]
            if mid == manor_bids.BID_REQ:
                return [manor_bids.bid_reply(error=protocol.LOCAL_REJECT)]
            if mid == manor_bids.TOP_REQ:
                return [manor_bids.top_reply(error=protocol.LOCAL_REJECT)]
            if mid in manor_production.ACTIONS:
                return [manor_production.result(mid, protocol.LOCAL_REJECT)]
            if mid == manor_production.GIVE_REQ:
                return [manor_production.given(error=protocol.LOCAL_REJECT)]
            if mid == manor_production.STOCK_REQ:
                return [manor_production.stock()]
            if mid in manor_quest.ACTIONS:
                return [manor_quest.result(mid, error=protocol.LOCAL_REJECT)]
            if mid in family_manor.OWNERSHIP_QUERIES:
                return [family_manor.reply(mid, error=protocol.LOCAL_REJECT)]
            if mid in family_union.MUTATIONS or mid in family_union.CHECKS:
                return [family_union.build_result(mid, protocol.LOCAL_REJECT),
                        build_system_chat(str(error), server_time=int(self.clock()))]
            if mid == protocol.SET_LOGO_REQ:
                return [protocol.build_set_logo_result(protocol.LOCAL_REJECT),
                        build_system_chat(str(error), server_time=int(self.clock()))]
            if mid == protocol.BADGE_DISPLAY_REQ:
                choice = self.social_view.badge_display if self.social_view else protocol.DISPLAY_UNION
                return [protocol.build_badge_display(choice, error=protocol.LOCAL_REJECT),
                        build_system_chat(str(error), server_time=int(self.clock()))]
            return []
        if mid == protocol.USED_NAMES_REQ:
            return [protocol.build_used_names(self.social.family_used_names(request['families']))]
        if mid == protocol.EVENT_LIST_REQ:
            return [self.social.family_rename_events(**request)]
        if mid in manor_bids.REQUESTS:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                packets = self.social.manage_manor_bids(mid, request, token)
            except (OSError, ValueError) as error:
                self.emit('family_manor_bid_failed', actor=self.actor, mid=mid, reason=str(error))
                notice = '领地竞标暂时无法保存。' if isinstance(error, OSError) else str(error)
                fields = dict(site=request['site'], kind=request['kind'], error=protocol.LOCAL_REJECT)
                packet = (manor_bids.bid_reply(**fields) if mid == manor_bids.BID_REQ
                          else manor_bids.top_reply(**fields, defend=request['defend']))
                return [packet, build_system_chat(notice, server_time=int(self.clock()))]
            if mid == manor_bids.BID_REQ:
                try:
                    packets.append(self.social.family_manor_info(family_manor.INFO_REQ, site=request['site']))
                except (OSError, ValueError) as error:
                    self.emit('family_manor_refresh_failed', actor=self.actor, mid=mid, reason=str(error))
            return packets
        if mid == manor_battle.REPAIR_REQ:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                site, count = self.social.repair_manor(token)
            except (ValueError, OSError) as error:
                self.emit('family_manor_repair_failed', actor=self.actor, reason=str(error))
                notice = '总舵维修暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [manor_battle.repair_reply(protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            packets = [manor_battle.repair_reply(count=count)]
            try:
                packets.append(self.social.family_manor_info(family_manor.INFO_REQ, site=site))
                family = self.social.family_for(self.actor)
                if family is not None:
                    packets.append(self._family_simple(family))
            except (ValueError, OSError) as error:
                self.emit('family_manor_refresh_failed', actor=self.actor, mid=mid, reason=str(error))
            return packets
        if mid == manor_guards.HIRE_REQ:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            site = request['site']
            try:
                location = self.current_map() if self.current_map is not None else None
                self.social.hire_manor_guards(**request, map_id=location, token=token)
            except (ValueError, OSError) as error:
                self.emit('family_manor_hire_failed', actor=self.actor, reason=str(error))
                notice = str(error) if isinstance(error, ValueError) else '守卫雇佣存档暂时无法完成。'
                return [manor_guards.hire_reply(site, error=protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            packets = [manor_guards.hire_reply(site, request['orders']), self.social.mall.money()]
            try:
                packets.append(self.social.family_manor_info(family_manor.INFO_REQ, site=site))
                family = self.social.family_for(self.actor)
                if family is not None:
                    packets.append(self._family_simple(family))
            except (ValueError, OSError) as error:
                self.emit('family_manor_refresh_failed', actor=self.actor, mid=mid, reason=str(error))
            return packets
        if mid in manor_production.REQUESTS and mid != manor_production.STATUS_REQ:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                packets = self.social.manage_manor_production(mid, request, token)
            except (OSError, ValueError) as error:
                self.emit('family_manor_production_failed', actor=self.actor, mid=mid, reason=str(error))
                notice = '建筑生产或联盟礼盒暂时无法保存。' if isinstance(error, OSError) else str(error)
                if mid in manor_production.ACTIONS:
                    packet = manor_production.result(mid, protocol.LOCAL_REJECT)
                elif mid == manor_production.GIVE_REQ:
                    packet = manor_production.given(**request, error=protocol.LOCAL_REJECT)
                else:
                    packet = manor_production.stock()
                return [packet, build_system_chat(notice, server_time=int(self.clock()))]
            if mid in manor_production.ACTIONS:
                packets.extend(self._union_sync(requested=True))
            return packets
        if mid == manor_quest.INFO_REQ or mid in manor_quest.ACTIONS:
            work = self.manor_work if mid in manor_quest.ACTIONS else None
            previous = work.field() if work else None
            try:
                packets = self.social.manage_manor_quest(mid, **request)
            except (OSError, ValueError) as error:
                self.emit('family_manor_quest_failed', actor=self.actor, mid=mid, reason=str(error))
                detail = '暂时无法保存或读取地盘委任。' if isinstance(error, OSError) else str(error)
                packet = (manor_quest.result(mid, **request, error=protocol.LOCAL_REJECT)
                          if mid != manor_quest.INFO_REQ else manor_quest.info(manor_quest.initial(), int(self.clock())))
                return [packet, build_system_chat(detail, server_time=int(self.clock()))]
            if work and work.field() != previous:
                packets.extend(work.close_scene())
                packets.append(work.snapshot())
            return packets
        if mid in manor_build.ACTIONS:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                site, kind, level = self.social.manage_manor_building(mid, request, token)
            except (ValueError, OSError) as error:
                self.emit('family_manor_action_failed', actor=self.actor, mid=mid, reason=str(error))
                notice = '领地操作暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [manor_build.result(mid, request, error=protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            result = manor_build.result(mid, request, kind=kind, level=level)
            try:
                overview = self.social.family_manor_info(family_manor.INFO_REQ, site=site)
                buildings = self.social.family_manor_info(family_manor.BUILDINGS_REQ, site=site)
                family = self.social.family_for(self.actor)
            except (ValueError, OSError) as error:
                self.emit('family_manor_refresh_failed', actor=self.actor, mid=mid, reason=str(error))
                return [result]
            return [result, overview, buildings, *([self._family_simple(family)] if family is not None else [])]
        if mid == family_manor.RENAME_REQ:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                self.social.rename_manor(request['name'], token)
            except (OSError, ValueError) as error:
                self.emit('family_manor_rename_failed', actor=self.actor, reason=str(error))
                notice = ('领地改名暂时无法保存。' if isinstance(error, OSError)
                          and not isinstance(error, FamilySavePending) else str(error))
                return [family_manor.rename_reply(protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            return [family_manor.rename_reply()]
        if mid in family_manor.OWNERSHIP_QUERIES:
            try:
                return [self.social.family_manor_info(mid, **request)]
            except (OSError, ValueError) as error:
                self.emit('family_manor_query_failed', actor=self.actor, mid=mid, reason=str(error))
                return [family_manor.reply(mid, error=protocol.LOCAL_REJECT),
                        build_system_chat('暂时无法读取或保存帮派领地资料。', server_time=int(self.clock()))]
        if mid == protocol.RENAME_REQ:
            mall = self.social.mall
            token = hashlib.sha256((mall.nonce + ':').encode() + inner).hexdigest()
            try:
                family, history = self.social.rename_family(request['name'], token)
            except (OSError, ValueError) as error:
                notice = '帮派改名暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [protocol.build_rename_result(error=protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            mall._restore()
            return [protocol.build_rename_result(family['name'], history), *self._duty_sync(family), *mall.snapshot_packets()]
        if mid in free_war_report.REQUESTS:
            return [self.social.family_free_war_report(mid, request)]
        if mid in family_union_war.REQUESTS:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                result = self.social.manage_family_union_war(mid, request, token)
            except (OSError, ValueError) as error:
                notice = ('帮派联盟协战暂时无法保存。' if isinstance(error, OSError)
                          and not isinstance(error, FamilySavePending) else str(error))
                reply = (family_union_war.build_auto(False, protocol.LOCAL_REJECT) if mid == family_union_war.AUTO_REQ
                         else family_union_war.build_answer(protocol.LOCAL_REJECT))
                return [reply, build_system_chat(notice, server_time=int(self.clock()))]
            if mid == family_union_war.AUTO_REQ:
                return [family_union_war.build_auto(result)]
            packets = [family_union_war.build_answer(), *self._free_war_sync()]
            if result is not None:
                packets.append(self._family_simple(result))
            return packets
        if mid in family_union.REQUESTS:
            return self._handle_union(mid, request, inner)
        if mid in (league.QUERY_REQ, league.INFO_REQ):
            try:
                applied, full, playoff, tendency = self.social.league_status()
                if mid == league.QUERY_REQ:
                    return [league.build_query(applied, full, playoff)]
                week, groups, own = self.social.league_draw()
                qualified, sync = self.social.league_playoff_panel() if playoff else (False, None)
                results = self.social.league_rounds(week, groups)
                rounds = results[groups.index(own)] if own is not None else ()
                table = family_league_schedule.standings(groups, results)
                moves = (family_league_schedule.shifts(groups, table, table)
                         if rounds and all(match[3] is not None for match in rounds[-1]) else {})
            except (ValueError, OSError) as error:
                self.emit('family_league_draw_failed', actor=self.actor, reason=str(error))
                reply = (league.build_query(False, False, False, error=protocol.LOCAL_REJECT)
                         if mid == league.QUERY_REQ else league.build_info(False, error=protocol.LOCAL_REJECT))
                return [reply,
                        build_system_chat('天地风云联赛对阵暂时无法读取，请稍后重试。', server_time=int(self.clock()))]
            return [league.build_result(league.TEND_REQ, 0, tendency),
                    league.build_info(playoff, week, groups, own, rounds=rounds, table=table, moves=moves, qualified=qualified),
                    *([sync] if sync is not None else [])]
        if mid in (league.APPLY_REQ, league.TEND_REQ):
            option = request['option']
            try:
                if (mid == league.APPLY_REQ and option
                        or mid == league.TEND_REQ and option not in league.TENDENCIES):
                    raise SocialError('无效天地风云联赛选项。')
                tendency = self.social.enter_league_registration(tendency=option if mid == league.TEND_REQ else None)
            except (ValueError, OSError) as error:
                notice = '天地风云联赛报名记录保存失败。' if isinstance(error, OSError) else str(error)
                return [league.build_result(mid, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            result = league.build_result(mid, 0, tendency)
            if mid == league.APPLY_REQ:
                applied, full, playoff, _ = self.social.league_status()
                return [result, league.build_query(applied, full, playoff)]
            return [result]
        if mid in (protocol.DKP_RULE_SET_REQ, protocol.UNION_DKP_RULE_SET_REQ):
            union = mid == protocol.UNION_DKP_RULE_SET_REQ
            key = hashlib.sha256((self.social.mall.nonce + ':dkp-rules:').encode() + inner).hexdigest()
            error_code = 0
            notices = []
            try:
                self.social.set_dkp_rules(**request, request_key=key, union=union)
            except (OSError, SocialError, PurchaseError) as error:
                error_code = protocol.LOCAL_REJECT
                notice = 'DKP规则存档写入失败。' if isinstance(error, OSError) else str(error)
                notices = [build_system_chat(notice, server_time=int(self.clock()))]
            result = protocol.UNION_DKP_RULE_SET_RSP if union else protocol.DKP_RULE_SET_RSP
            return [response(result, struct.pack('>Qi', self.actor, error_code)), *notices]
        if mid in protocol.DKP_RULE_REQUESTS:
            union = mid in protocol.UNION_DKP_RULE_REQUESTS
            family, used = self.social.dkp_rule_state(**request, union=union)
            if mid == protocol.DKP_RULE_COUNT_REQ:
                return [response(protocol.DKP_RULE_COUNT_RSP, struct.pack('>i', used))]
            return [protocol.build_dkp_rules(family, union=union) if mid in (protocol.DKP_RULES_REQ, protocol.UNION_DKP_RULES_REQ)
                    else protocol.build_dkp_rule_log(family, union=union)]
        if mid in protocol.DKP_CHANGES:
            key = hashlib.sha256((self.social.mall.nonce + ':dkp:').encode() + inner).hexdigest()
            by_team = mid == protocol.DKP_TEAM_REQ
            try:
                if by_team:
                    from native_raid_team import RaidTeam, TeamRejected
                    from native_solo_team import SoloTeam

                    team_id = request.pop('team')
                    team = self.team_provider() if self.team_provider is not None else None
                    if isinstance(team, RaidTeam):
                        try:
                            room = team.registry.room_snapshot(team_id)
                        except TeamRejected as error:
                            raise SocialError(str(error)) from error
                        request['members'] = () if room is None else room['members']
                    else:
                        request['members'] = (self.actor,) if isinstance(team, SoloTeam) and team.team_id == team_id else ()
                self.social.adjust_dkp(**request, request_key=key, by_team=by_team)
            except (OSError, SocialError, PurchaseError) as error:
                notice = '帮派DKP存档写入失败。' if isinstance(error, OSError) else str(error)
                return [protocol.build_dkp_adjust_result(mid, self.actor, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            return [protocol.build_dkp_adjust_result(mid, self.actor)]
        if mid in protocol.DKP_REQUESTS:
            now, guild, members = self.social.dkp(actor=request.get('actor'), guild=request.get('guild'))
            if mid == protocol.DKP_MEMBERS_REQ:
                play = request['play']
                totals = {actor: family_dkp.score_periods(records[play], now)
                          for actor, records in members.items()}
                return [protocol.build_dkp_members(play, guild, totals)]
            actor = request['actor']
            records = members.get(actor, ((), ()))
            if mid == protocol.DKP_CURRENT_REQ:
                return [protocol.build_dkp_current(actor, *(family_dkp.totals(entries, now)[0] for entries in records))]
            totals = tuple(family_dkp.score_periods(entries, now) for entries in records)
            return [protocol.build_dkp_record(actor, guild if actor in members else 0, records, totals)]
        if mid == family_tour.LIST_REQ:
            try:
                return [family_tour.directory(self.social.family_tour_directory(request['alliance']))]
            except (OSError, ValueError) as error:
                self.emit('family_tour_query_failed', actor=self.actor, reason=str(error))
                return [family_tour.directory((), error=protocol.LOCAL_REJECT)]
        if mid == family_tour.BLACK_LIST_REQ:
            try:
                return [family_tour.black_list(*self.social.family_tour_black_list())]
            except (OSError, ValueError) as error:
                self.emit('family_tour_query_failed', actor=self.actor, reason=str(error))
                return [family_tour.black_list(error=protocol.LOCAL_REJECT)]
        if mid in family_tour.ACTIONS:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                guild, host = self.social.manage_family_tour(mid, token, **request)
            except (OSError, ValueError) as error:
                self.emit('family_tour_failed', actor=self.actor, mid=mid, reason=str(error))
                notice = ('帮派游学暂时无法保存。' if isinstance(error, OSError)
                          and not isinstance(error, FamilySavePending) else str(error))
                return [family_tour.result(mid, error=protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            reply = family_tour.result(mid, price=request.get('price', 0), kind=request.get('kind', 0), host=host)
            return [reply, self._family_simple(guild)]
        if mid == family_tech.INFO_REQ:
            try:
                family = self.social.family_tech_info(request['guild'])
            except (OSError, ValueError) as error:
                self.emit('family_tech_query_failed', actor=self.actor, reason=str(error))
                return [family_tech.info(error=protocol.LOCAL_REJECT)]
            return [family_tech.info(family['id'], family) if family is not None
                    else family_tech.info(error=protocol.LOCAL_REJECT)]
        if mid in family_tech.ACTIONS:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                family = self.social.manage_family_tech(mid, **request, token=token)
            except (OSError, ValueError) as error:
                self.emit('family_tech_failed', actor=self.actor, mid=mid, reason=str(error))
                notice = ('帮派科技研究暂时无法保存。' if isinstance(error, OSError)
                          and not isinstance(error, FamilySavePending) else str(error))
                return [family_tech.result(mid, **request, error=protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            if mid == family_tech.AUTO_REQ:
                request['flag'] = int(not family.get('tech_auto', False))
            return [family_tech.result(mid, **request), family_tech.info(family['id'], family),
                    self._family_simple(family)]
        notice = None
        if mid in (protocol.BUILD_INFO_REQ, protocol.QUEST_INFO_REQ):
            family, projects, order = self.social.commission_view()
            if mid == protocol.QUEST_INFO_REQ:
                return [protocol.build_commission_list(order)]
            if not family or request['family'] not in (family, 2**64 - 1):
                return [protocol.build_construction(request['family'], {}, protocol.LOCAL_REJECT)]
            return [protocol.build_construction(family, projects)]
        if mid in protocol.COMMISSION_ACTIONS:
            action = protocol.COMMISSION_ACTIONS[mid]
            mall = self.social.mall
            previous = self.field_work.field() if self.field_work else None
            key = hashlib.sha256((mall.nonce + ':').encode() + inner).hexdigest()
            try:
                awards, prizes = self.social.commission_action(action, request, key)
            except (SocialError, OSError, PurchaseError) as error:
                notice = '帮派内廷存档写入失败。' if isinstance(error, OSError) else str(error)
                return [protocol.build_commission_result(mid, request, error=protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            family, projects, order = self.social.commission_view()
            level = projects[str(request['kind'])][0] if mid == protocol.BUILD_STOP_REQ else 0
            packets = [protocol.build_commission_result(mid, request, awards=awards, level=level),
                       protocol.build_construction(family, projects), protocol.build_commission_list(order)]
            if self.field_work and self.field_work.field() != previous:
                packets.extend(self.field_work.close_scene())
                packets.append(self.field_work.snapshot())
            if mid == protocol.QUEST_COMMIT_REQ:
                from jingmai_protocol import build_xiuwei_sync

                mall._restore()
                packets.extend(mall.snapshot_packets())
                packets.append(build_xiuwei_sync(mall.store.state.wallets['xiuwei']))
                packets.extend(prizes)
            return packets
        if mid == protocol.HEALTH_REQ:
            return [protocol.build_health_data(*self.social.health_data())]
        if mid == protocol.SALARY_REQ:
            level = self.social.role['level']
            try:
                bags, total, charm, xiuwei = self.social.claim_salary()
            except (SocialError, OSError, PurchaseError) as error:
                if isinstance(error, OSError):
                    notice = '帮派俸禄存档写入失败。'
                elif str(error) == 'Bag is full':
                    notice = '背包空间不足，帮派俸禄可在腾出空间后领取。'
                else:
                    notice = str(error)
                return [protocol.build_salary_result(level, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            from achievement_protocol import build_charm_sync
            from jingmai_protocol import build_xiuwei_sync
            from wardrobe_achievements import role_charm
            mall = self.social.mall
            mall._restore()
            self.salary_flag = True
            packets = [protocol.build_salary_result(level), *bags, mall.money(),
                       protocol.build_self_contribution(total, notify=True), build_charm_sync(charm, role_charm(mall.store.state))]
            if xiuwei is not None:
                packets.append(build_xiuwei_sync(xiuwei))
            return packets
        if mid == protocol.UPGRADE_REQ:
            key = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                family = self.social.upgrade_family(key)
            except (SocialError, OSError) as error:
                notice = '帮派升级存档写入失败。' if isinstance(error, OSError) else str(error)
                return [protocol.build_upgrade_result(protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            return [protocol.build_upgrade_result(), self._family_simple(family)]
        if mid == protocol.DAY_DONATE_REQ:
            return [protocol.build_day_donate(self.social.donation_today())]
        if mid == protocol.DONATE_REQ:
            key = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                amount, earned, today, total = self.social.donate(request['amount'], key)
            except (SocialError, OSError) as error:
                notice = '帮派捐献存档写入失败。' if isinstance(error, OSError) else str(error)
                return [protocol.build_donate_result(error=protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            return [protocol.build_donate_result(amount, earned), protocol.build_day_donate(today),
                    protocol.build_self_contribution(total, notify=True), self.social.mall.money()]
        if mid == protocol.ENTER_HOME_REQ:
            try:
                with self.social.lock:
                    family_id = self.social.membership(self.actor)['family_id']
                    if not family_id:
                        raise SocialError('请先加入帮派，再进入驻地。')
                    return self.enter_home(inner, family_id)
            except (ValueError, OSError) as error:
                self.emit('family_home_rejected', actor=self.actor, reason=str(error))
                return [protocol.build_enter_home_result(protocol.LOCAL_REJECT),
                        build_system_chat('驻地传送存档失败。' if isinstance(error, OSError) else str(error),
                                          server_time=int(self.clock()))]
        if mid in (protocol.ACTIVITY_REQ, protocol.XIULUOCHENG_REQ):
            return self._activity_sync(requested=mid)
        if mid == protocol.ELITES_REQ:
            family = self.social.family_for(self.actor)
            if family is None or family['id'] != request['family']:
                return [protocol.build_elites((), error=protocol.LOCAL_REJECT)]
            return self._elite_sync(family, requested=True)
        if mid == protocol.SET_DUTY_REQ:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                family = self.social.set_family_duty(request['members'], request['duty'], token)
            except (OSError, ValueError) as error:
                notice = '帮派职务暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [protocol.build_set_duty_result(protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            updates = self._duty_sync(family)
            return [protocol.build_set_duty_result(), *updates, protocol.build_family_members(family)]
        if mid == protocol.SET_LOGO_REQ:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                family = self.social.change_family_badge(**request, request_key=token)
            except (OSError, ValueError) as error:
                notice = ('帮派徽字暂时无法保存。' if isinstance(error, OSError)
                          and not isinstance(error, FamilySavePending) else str(error))
                return [protocol.build_set_logo_result(protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            return [protocol.build_set_logo_result(), *self._duty_sync(family, refresh=True)]
        if mid == protocol.BADGE_DISPLAY_REQ:
            try:
                profile = self.social.set_badge_display(request['choice'])
            except (OSError, ValueError) as error:
                notice = '个人徽章展示暂时无法保存。' if isinstance(error, OSError) else str(error)
                choice = self.social_view.badge_display if self.social_view else protocol.DISPLAY_UNION
                return [protocol.build_badge_display(choice, error=protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            return [protocol.build_badge_display(profile['badge_display']), *self._badge_sync(profile, refresh=True)]
        if mid == protocol.TRANSFER_LEADER_REQ:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                family = self.social.transfer_family_leadership(request['target'], token)
            except (OSError, ValueError) as error:
                notice = ('帮主移交暂时无法保存。' if isinstance(error, OSError)
                          and not isinstance(error, FamilySavePending) else str(error))
                return [protocol.build_transfer_leader_result(protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            return [protocol.build_transfer_leader_result(), *self._duty_sync(family, refresh=True)]
        if mid == free_war.INFO_REQ:
            return self._free_war_sync(requested=True)
        if mid == friendship.INFO_REQ:
            return self._friend_sync(requested=True)
        if mid in friendship.MUTATIONS:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                self.social.manage_friendship(mid, request, token)
            except (OSError, ValueError) as error:
                notice = ('友好帮派存档暂时无法更新。' if isinstance(error, OSError)
                          and not isinstance(error, FamilySavePending) else str(error))
                return [friendship.build_reply(mid, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            return [friendship.build_reply(mid), *self._friend_sync()]
        if mid in free_war_aid.MUTATIONS:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                self.social.manage_free_war_aid(mid, request, token)
            except (OSError, ValueError) as error:
                notice = ('帮派援助存档暂时无法更新。' if isinstance(error, OSError)
                          and not isinstance(error, FamilySavePending) else str(error))
                packets = [free_war_aid.build_result(protocol.LOCAL_REJECT)] if mid == free_war_aid.REQUEST else []
                return [*packets, build_system_chat(notice, server_time=int(self.clock()))]
            if mid == free_war_aid.REQUEST:
                return [free_war_aid.build_result()]
            packets = [*self._free_war_sync(), *self._friend_sync()]
            if request['agree']:
                family = self.social.family_for(self.actor)
                if family is not None:
                    packets.append(self._family_simple(family))
            return packets
        if mid in free_war.ACTIONS:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                family = self.social.manage_family_free_war(**request, request_key=token,
                                                            finish=mid == free_war.FINISH_REQ)
            except (OSError, ValueError) as error:
                notice = ('帮派宣战存档暂时无法更新。' if isinstance(error, OSError)
                          and not isinstance(error, FamilySavePending) else str(error))
                return [free_war.build_result(mid, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            packets = [free_war.build_result(mid), *self._free_war_sync()]
            if family is not None:
                packets.append(self._family_simple(family))
            return packets
        if mid in protocol.INVITE_RESPONSES:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            family = None
            try:
                if mid == protocol.INVITE_REQ:
                    self.social.invite_to_family(request['target'], token)
                else:
                    family = self.social.answer_family_invitation(**request, request_key=token)
            except (OSError, ValueError) as error:
                notice = ('帮派邀请暂时无法保存。' if isinstance(error, OSError)
                          and not isinstance(error, FamilySavePending) else str(error))
                return [protocol.build_invite_reply(mid, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            packets = [protocol.build_invite_reply(mid)]
            if family is not None:
                packets.extend(self._duty_sync(family, refresh=True))
            return packets
        if mid in protocol.KICK_RESPONSES:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                family, expelled = self.social.expel_family_members(request['members'], token)
            except (OSError, ValueError) as error:
                notice = ('逐出成员暂时无法保存。' if isinstance(error, OSError)
                          and not isinstance(error, FamilySavePending) else str(error))
                return [protocol.build_kick_result(mid, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            return [protocol.build_kick_result(mid), *self._duty_sync(family, expelled=expelled)]
        if mid == protocol.CHANCELLOR_REQ:
            family = self.social.family_for(self.actor)
            if family is None or family['id'] != request['family']:
                return [protocol.build_chancellors((), error=protocol.LOCAL_REJECT)]
            return self._commander_sync(family, requested=True)
        if mid == protocol.SET_CHANCELLORS_REQ:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                family = self.social.set_family_commanders(request['members'], token)
            except (OSError, ValueError) as error:
                notice = '帮派指挥官名单暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [protocol.build_set_chancellors_result(protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            return [protocol.build_set_chancellors_result(), *self._commander_sync(family, requested=True)]
        if mid in protocol.ELITE_ACTIONS:
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                results, family = self.social.edit_family_elites(request['members'], grant=mid != protocol.DEL_ELITES_REQ,
                                                                 request_key=token)
            except (OSError, ValueError) as error:
                notice = '帮派精英名单暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [protocol.build_elite_result(mid, error=protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            packets = [protocol.build_elite_result(mid, results)]
            if any(status for _, status in results):
                packets.append(build_system_chat('只能将入帮满七天的本帮成员设为精英，名单最多80人。',
                                                 server_time=int(self.clock())))
            if any(status == 0 for _, status in results):
                packets.extend(self._elite_sync(family, requested=True))
            return packets
        if mid == protocol.XIULUOCHENG_SET_REQ:
            requested = request['opened']
            token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
            try:
                self.feitian_open, changed = self.social.set_feitian_open(requested, token)
            except (OSError, SocialError) as error:
                notice = '非天之境状态暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [protocol.build_feitian_result(requested, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
            packets = [protocol.build_feitian_result(self.feitian_open)]
            if changed:
                packets.append(protocol.build_feitian_state(self.feitian_open, notify=True))
            return packets
        if mid in (protocol.ACTIVITY_START_REQ, protocol.ACTIVITY_ENTER_REQ):
            activity = request['activity']
            starting = mid == protocol.ACTIVITY_START_REQ
            reply = protocol.ACTIVITY_START_RSP if starting else protocol.ACTIVITY_ENTER_RSP
            try:
                if activity != protocol.HAIHE_ACTIVITY:
                    raise SocialError('该帮派活动当前不可用。')
                if starting:
                    token = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
                    self.activity_snapshot = self.social.start_haihe(token)
                    return [protocol.build_activity_result(reply, activity),
                            protocol.build_activity_state(*self.activity_snapshot)]
                with self.social.lock:
                    return self.enter_activity(inner, *self.social.join_haihe())
            except (ValueError, OSError) as error:
                self.emit('family_haihe_request_rejected', actor=self.actor, mid=mid, reason=str(error))
                notice = '活动存档写入失败，请稍后重试。' if isinstance(error, OSError) else str(error)
                return [protocol.build_activity_result(reply, activity, protocol.LOCAL_REJECT),
                        build_system_chat(notice, server_time=int(self.clock()))]
        if mid in protocol.FOLLOWUP_REQUEST_IDS:
            family = self.social.family_for(self.actor)
            packet = protocol.build_family_followup(mid, family, self.actor)
        elif mid == protocol.LIST_REQ:
            families = self.social.families()
            alliance = {3: 1, 4: 1, 5: 2, 6: 2, 7: 3, 8: 3, 9: 4, 10: 4,
                        16: 5, 17: 5, 18: 6, 19: 6}.get(request['kind'])
            if alliance is not None:
                families = [family for family in families if family['alliance'] == alliance]
            packet = protocol.build_family_list(families, max(1, request['page']), request['kind'], page_size=request['count'])
            if not families:
                notice = '当前本地世界暂无符合条件的帮派。'
        elif mid == protocol.FUZZY_REQ:
            families = [family for family in self.social.families() if request['name'] in family['name']][:50]
            packet = protocol.build_family_fuzzy(families, request['kind'])
            if not families:
                notice = '当前本地世界没有符合条件的帮派。'
        elif mid == protocol.SEARCH_REQ:
            family = next((family for family in self.social.families()
                           if (family['id'] == request['family'] if request['family'] else family['name'] == request['name'])), None)
            packet = protocol.build_family_search(family, request['kind']) if family else protocol.build_missing_search(request['kind'])
            if family is None:
                notice = '当前本地世界没有找到该帮派。'
        elif mid in (protocol.JOIN_LIST_REQ, protocol.REVIEW_REQ):
            try:
                if mid == protocol.JOIN_LIST_REQ:
                    packet = protocol.build_join_list(self.social.join_list(self.actor))
                else:
                    request_key = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
                    self.social.join_list(self.actor, applicant_ids=request['applicants'], agree=request['agree'], request_key=request_key)
                    packet = protocol.build_review_result()
            except (SocialError, OSError) as error:
                packet = (protocol.build_join_list([], protocol.LOCAL_REJECT) if mid == protocol.JOIN_LIST_REQ
                          else protocol.build_review_result(protocol.LOCAL_REJECT))
                notice = str(error) if isinstance(error, SocialError) else '帮派申请处理时存档读写失败。'
                self.emit('family_review_rejected', actor=self.actor, mid=mid, reason=str(error))
        elif mid in (protocol.SIMPLE_REQ, protocol.MEMBER_REQ):
            family = self.social.family_for(self.actor)
            if family is None:
                packet = protocol.build_no_family(mid)
                notice = '你当前尚未加入帮派。'
            else:
                builder = self._family_simple if mid == protocol.SIMPLE_REQ else protocol.build_family_members
                packet = builder(family)
        else:
            try:
                if mid == protocol.CREATE_REQ:
                    request_key = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
                    result = self.social.create_family(self.actor, request, request_key=request_key)
                    family = result['family']
                    self.social.mall._restore()
                    packets = [self._family_info(family)] if family else []
                    if not result['duplicate']:
                        packets.append(protocol.build_create_success(family))
                    packets.extend([*self.social.mall.snapshot_packets(), self.social.mall.money()])
                    notice = '该请求已处理，当前帮派状态已同步。' if result['duplicate'] else '帮派已创建。'
                elif mid == protocol.LEAVE_REQ:
                    request_key = hashlib.sha256((self.social.mall.nonce + ':').encode() + inner).hexdigest()
                    result = self.social.leave_family(self.actor, request_key=request_key)
                    family = result['family']
                    if result['duplicate']:
                        packets = [self._family_info(family)] if family else []
                    else:
                        packets = [protocol.build_leave_result(family)]
                    notice = '该请求已处理，当前帮派状态已同步。' if result['duplicate'] else '你已退出帮派。'
                else:
                    self.social.join_family(self.actor, request['family'], request['reason'])
                    packets = [response(protocol.JOIN_RSP, bytes(4))]
                    notice = '入帮申请已保存，等待帮主审核。'
            except (SocialError, OSError) as error:
                self.emit('family_operation_rejected', actor=self.actor, mid=mid, reason=str(error))
                if mid == protocol.CREATE_REQ:
                    packet = protocol.build_create_rejected(request['name'].encode('utf-8'))
                elif mid == protocol.LEAVE_REQ:
                    packet = protocol.build_leave_result(None, protocol.LOCAL_REJECT)
                else:
                    packet = protocol.build_join_rejected()
                packets = [packet]
                notice = str(error) if isinstance(error, SocialError) else '帮派存档写入失败，本次操作未完成。'
            self.emit('family_request_answered', actor=self.actor, mid=mid, policy='local-persistent-family-v1')
            return [*packets, build_system_chat(notice, server_time=int(self.clock()))]
        self.emit('family_request_answered', actor=self.actor, mid=mid, policy='local-persistent-family-v1')
        return [packet, *([build_system_chat(notice, server_time=int(self.clock()))] if notice else [])]
