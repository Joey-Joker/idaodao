"""枭野据点按实际帮派伤害结算的原战报验证。"""
from datetime import datetime, timezone
import unittest

from actor_activity_state import DAY
import family_dkp
import family_xiaoye as xiaoye
import family_xiaoye_mail as xiaoye_mail
import family_xiaoye_sales as xiaoye_sales
import social_state
from static.mall.emulate_empty_actor import CPU, OUTPUT
from weekly_calendar_state import week_start


class XiaoYeReportTests(unittest.TestCase):
    def test_dkp_tracks_attendees_and_beijing_week_and_month(self):
        prior = int(datetime(2026, 7, 29, 12, 35, tzinfo=timezone.utc).timestamp())
        final = int(datetime(2026, 8, 5, 13, 5, tzinfo=timezone.utc).timestamp())
        sunday = int(datetime(2026, 8, 1, 16, tzinfo=timezone.utc).timestamp())
        prior_area = str(xiaoye.routes()[0][402001]['areas'][0])
        final_area = str(xiaoye.routes(xiaoye.FINAL)[0][402002]['areas'][0])
        actors = {11: social_state.initial(), 12: social_state.initial(), 13: social_state.initial()}
        guild = f'{31:016x}'
        for at, area, members in ((prior, prior_area, [11, 12]), (final, final_area, [11])):
            period = str(week_start(at))
            actors[11]['xiaoye_damage'][period] = {guild: {area: [1, 0]}}
            actors[11]['xiaoye_dkp'][period] = {area: [at, {guild: members}]}
        receipts, damage = actors[11]['xiaoye_dkp'], actors[11]['xiaoye_damage']
        xiaoye.validate_dkp(receipts, damage, 11)
        with self.assertRaisesRegex(ValueError, '缺少击败者伤害'):
            xiaoye.validate_dkp(receipts, {}, 11)
        records = xiaoye.dkp_records(actors, 31, tuple(actors), sunday)
        self.assertEqual(records, {11: [(prior, 10, 4)], 12: [(prior, 10, 4)], 13: []})
        self.assertEqual(family_dkp.totals(records[11], sunday), (4, 4, 0))
        records = xiaoye.dkp_records(actors, 31, tuple(actors), final)
        self.assertEqual(records[11], [(final, 11, 4), (prior, 10, 4)])
        self.assertEqual(family_dkp.totals(records[11], final), (8, 4, 4))
        self.assertEqual(family_dkp.totals(records[12], final), (4, 0, 0))
        family = {family_dkp.RULE_LOG: [[prior, 11, '计分调整', [[12, 4, 9], [13, 4, 7]]]]}
        changed = xiaoye.dkp_records(actors, 31, tuple(actors), final, family=family)
        self.assertEqual(changed, {11: [(final, 11, 7), (prior, 10, 4)], 12: [(prior, 10, 4)], 13: []})

    def test_moon_draw_uses_original_group_sizes_and_validates_scope_and_combat_time(self):
        week = week_start(1800000000)
        groups = xiaoye._route_data()['moon']['groups']
        candidates = xiaoye.moon_candidates(week)
        self.assertEqual(len(candidates), 4)
        self.assertEqual([len(candidates & {mid for mid, _ in group['maps']}) for group in groups], [1, 1, 2])
        self.assertEqual(candidates, xiaoye.moon_candidates(week))
        self.assertNotEqual(candidates, xiaoye.moon_candidates(week + 7 * DAY))
        now = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.PRIOR][1]
        selected = min(candidates)
        excluded = min(xiaoye.routes()[0].keys() - candidates)
        area = xiaoye.routes()[0][selected]['areas'][0]
        other = xiaoye.routes()[0][excluded]['areas'][0]
        xiaoye.validate_moon({str(week): {str(selected): [area, now]}})
        for mid, trigger, at in ((excluded, other, now), (selected, other, now), (selected, area, now - 1)):
            with self.subTest(mid=mid, trigger=trigger, at=at):
                with self.assertRaises(ValueError):
                    xiaoye.validate_moon({str(week): {str(mid): [trigger, at]}})

    def test_auction_settlement_freezes_best_prior_and_both_final_rankings(self):
        week = week_start(1800000000)
        period = str(week)
        prior_close = xiaoye_mail.sent_at(xiaoye.PRIOR, week)
        final_close = xiaoye_mail.sent_at(xiaoye.FINAL, week)
        families = {31: dict(leader=11, name='甲', alliance=5), 32: dict(leader=13, name='乙', alliance=5)}
        roles = {actor: dict(name=f'少侠{actor}', career=5, level=150) for actor in (11, 12, 13, 14)}
        actors = {actor: dict(social_state.initial(), alliance_id=5 if actor != 14 else 6) for actor in roles}
        a, b = f'{31:016x}', f'{32:016x}'
        first, second = map(str, xiaoye.routes()[0][402001]['areas'][:2])
        final, final_second = map(str, xiaoye.routes(xiaoye.FINAL)[0][402002]['areas'])
        actors[11]['xiaoye_damage'][period] = {a: {first: [10, 0], second: [40, 0], final: [20000, 0], final_second: [1, 0]}}
        actors[12]['xiaoye_damage'][period] = {a: {first: [5, 0]}}
        actors[13]['xiaoye_damage'][period] = {b: {first: [50, 0], final: [40000, 0], final_second: [50, 0]}}
        xiaoye.record_pvp_damage(actors[14], 12, (402002, week, 31, 5), 9000)

        self.assertEqual(xiaoye_sales.awards(actors, families, roles, 31, prior_close - 1), {})
        lower_level = {actor: dict(role, level=130) for actor, role in roles.items()}
        self.assertEqual(xiaoye_sales.awards(actors, families, lower_level, 31, prior_close),
                         {f'p.{a}.{period}': [[int(second), 1901206, [11, 12]]]})
        prior = xiaoye_sales.awards(actors, families, roles, 31, prior_close)
        self.assertEqual(prior, {f'p.{a}.{period}': [[int(second), 1901226, [11, 12]]]})
        actors[12]['xiaoye_sales'].update(prior)
        self.assertEqual(xiaoye_sales.awards(actors, families, roles, 31, final_close - 1), {})
        settled = xiaoye_sales.awards(actors, families, roles, 31, final_close)
        self.assertEqual(settled, {f'f.{a}.{period}': [[int(final), 1901241, [11]], [0, 1901216, [11, 12]]]})
        xiaoye_sales.validate(settled)
        actors[11]['xiaoye_sales'].update(settled)
        self.assertEqual(xiaoye_sales.awards(actors, families, roles, 31, final_close + DAY), {})

    def test_personal_rewards_use_the_best_guild_result_and_the_real_alliance_cutoff(self):
        week = week_start(1800000000)
        prior_close = xiaoye_mail.sent_at(xiaoye.PRIOR, week)
        final_close = xiaoye_mail.sent_at(xiaoye.FINAL, week)
        period = str(week)
        family_a, family_b = f'{31:016x}', f'{32:016x}'
        areas = list(map(str, xiaoye.routes()[0][402001]['areas']))
        old = prior_close - 7 * DAY
        actors = {actor: dict(social_state.initial(), alliance_id=side, alliance_joined_at=joined)
                  for actor, side, joined in ((11, 5, old), (12, 5, old), (13, 6, old),
                                               (14, 5, final_close + 1), (15, 0, 0))}
        families = {31: dict(leader=11, name='甲'), 32: dict(leader=12, name='乙')}
        roles = {actor: dict(name=f'少侠{actor}', career=5, level=level)
                 for actor, level in ((11, 141), (12, 140), (13, 130), (14, 120), (15, 120))}
        actors[11]['xiaoye_damage'][period] = {family_a: {areas[0]: [10, 0], areas[1]: [30, 0]}}
        actors[12]['xiaoye_damage'][period] = {family_b: {areas[0]: [20, 0], areas[1]: [10, 0]}}
        actors[14]['xiaoye_damage'][period] = {family_a: {areas[2]: [0, 100]}}

        def grant(actor, now):
            return xiaoye_mail.awards(actors, families, roles, actor, now, xiaoye_mail.latest_closed(xiaoye.FINAL, now))

        self.assertEqual(grant(11, prior_close - 1), {})
        self.assertEqual(grant(11, prior_close)[f'p.{week}']['packages'], [1901003, 1901101])
        self.assertEqual(grant(12, prior_close)[f'p.{week}']['packages'], [1901002, 1901101])
        self.assertEqual(grant(13, final_close), {})
        self.assertEqual(grant(14, final_close), {})

        moon_map = min(xiaoye.moon_candidates(week))
        trigger = xiaoye.routes()[0][moon_map]['areas'][0]
        actors[11]['xiaoye_moon'][period] = {str(moon_map): [trigger, prior_close - 120]}
        self.assertEqual(grant(13, final_close)[f'f.{week}']['packages'], [1901224])
        actors[11]['xiaoye_moon'].clear()
        xiaoye.record_pvp_damage(actors[12], 11, (402002, week, 31, 5), 80)
        self.assertEqual(grant(13, final_close - 1), {})
        final = grant(13, final_close)
        self.assertEqual(final, {f'f.{week}': dict(packages=[1901224], read_at=0, claimed=False)})
        xiaoye_mail.validate(final)
        self.assertEqual(grant(14, final_close + 1), {})
        self.assertEqual(grant(15, final_close + 1), {})
        actors[13]['xiaoye_rewards'].update(final)
        self.assertEqual(grant(13, final_close + 1), {})
        self.assertEqual(xiaoye_mail.incoming(final, 13, final_close + xiaoye_mail.EXPIRE_SECONDS), [])

    def test_final_rank_combines_maps_and_encodes_both_factions_and_mini_rows(self):
        week = week_start(1800000000)
        start = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][0]
        minimum = xiaoye.final_rank({}, {}, {}, start).minimum
        self.assertEqual(minimum, 28607)
        period = str(week)
        area = str(xiaoye.routes(xiaoye.FINAL)[0][402002]['areas'][0])
        second_area = str(xiaoye.routes(xiaoye.FINAL)[0][411002]['areas'][0])
        families = {31: dict(leader=11, name='甲'), 32: dict(leader=14, name='乙'), 33: dict(leader=13, name='丙')}
        roles = {actor: dict(name=f'少侠{actor}', career=5) for actor in (11, 12, 13, 14)}
        actors = {}
        for actor, alliance, guild, damage in ((11, 5, 31, minimum - 50), (12, 5, 31, 100),
                                             (13, 6, 33, minimum + 30), (14, 5, 32, minimum - 1)):
            actors[actor] = dict(alliance_id=alliance, xiaoye_pvp={}, xiaoye_damage={period: {
                f'{guild:016x}': {area: [damage, 0]}}})
        actors[11]['xiaoye_damage'][period][f'{31:016x}'].update({second_area: [50, 600], '80100112': [100000, 0]})
        actors[13]['xiaoye_damage'][str(week - 7 * DAY)] = {f'{33:016x}': {area: [minimum + 500, 0]}}

        before = xiaoye.final_rank(actors, families, roles, start - 1)
        self.assertEqual([side.total for side in before.factions], [0, minimum + 500])
        report = xiaoye.final_rank(actors, families, roles, start)
        self.assertEqual([side.total for side in report.factions], [2 * minimum + 99, minimum + 30])
        self.assertEqual([(row.guild, row.damage, row.top.actor) for row in report.factions[0].guilds],
                         [(31, minimum + 100, 11)])
        self.assertEqual([(row.actor, row.damage) for row in report.factions[0].actors], [(11, minimum)])
        self.assertEqual(report.participants, ((13, minimum + 30, 1), (11, minimum, 1),
                                               (14, minimum - 1, 0), (12, 100, 1)))

        mini, detail = xiaoye.build_final_rank(report)
        decoder = CPU(detail[4:8] + detail[12:])
        self.assertEqual(decoder.run(0x3bbf3b0), (0, len(detail) - 8))
        self.assertEqual([decoder.read(OUTPUT + offset, 8) for offset in (4, 12, 20)],
                         [minimum, 2 * minimum + 99, minimum + 30])
        self.assertEqual([decoder.read(OUTPUT + offset, 4) for offset in (0x1c, 0xa20, 0x2e14, 0x3818)], [1] * 4)
        self.assertEqual([decoder.read(OUTPUT + offset, 8) for offset in (0x20, 0xa24, 0x2e18, 0x381c)], [31, 11, 33, 13])
        decoder = CPU(mini[4:8] + mini[12:])
        self.assertEqual(decoder.run(0x3bbf3b0), (0, len(mini) - 8))
        self.assertEqual(decoder.read(OUTPUT + 4, 4), 4)
        self.assertEqual(decoder.read(OUTPUT + 0x4e28, 8), minimum)
        for index, row in enumerate(report.participants):
            base = OUTPUT + 8 + index * 20
            self.assertEqual((decoder.read(base, 8), decoder.read(base + 8, 8), decoder.read(base + 16, 4)), row)

        xiaoye.record_pvp_damage(actors[13], 11, (402002, week, 31, 5), 70)
        xiaoye.record_pvp_damage(actors[14], 11, (411002, week, 31, 5), 30)
        combined = xiaoye.final_rank(actors, families, roles, start)
        self.assertEqual(combined.factions[0].total, report.factions[0].total + 100)
        self.assertEqual(combined.factions[0].guilds[0].damage, report.factions[0].guilds[0].damage + 100)
        self.assertEqual(combined.factions[0].actors[0].damage, minimum + 100)
        self.assertEqual(combined.factions[1], report.factions[1])

    def test_final_occupation_restarts_when_lead_changes_and_cannot_finish_after_combat(self):
        week = week_start(1800000000)
        start = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][1]
        close = week + 2 * DAY + xiaoye.WINDOWS[xiaoye.FINAL][2] - 60
        area = str(xiaoye.routes(xiaoye.FINAL)[0][402002]['areas'][0])
        hold, minimum = xiaoye.final_occupy_rules()[area]
        maximum = xiaoye.damage_limits()[area][0]
        period = str(week)
        alpha, beta = f'{31:016x}', f'{32:016x}'
        families = {31: dict(id=31, leader=11, alliance=5, name='甲'), 32: dict(id=32, leader=13, alliance=6, name='乙')}
        roles = {11: dict(name='一', career=5), 13: dict(name='二', career=5)}
        actors = {actor: dict(xiaoye_damage={period: {}}, xiaoye_final_claims={period: {}}) for actor in roles}
        save = lambda actor, field: actors[actor][field][period]
        self.assertIsNone(xiaoye._advance_final_claim(actors, week, area, alpha, minimum - 1, minimum - 1, start, None))
        first = xiaoye._advance_final_claim(actors, week, area, alpha, minimum, minimum, start, None)
        save(11, 'xiaoye_damage')[alpha] = {area: [minimum, 0]}
        save(11, 'xiaoye_final_claims')[area] = first
        overtaken = xiaoye._advance_final_claim(actors, week, area, beta, minimum + 1, 2 * minimum + 1, start + 3, first)
        self.assertEqual(overtaken[1:], [32, start + 3, 0])
        save(13, 'xiaoye_damage')[beta] = {area: [minimum + 1, 0]}
        save(13, 'xiaoye_final_claims')[area] = overtaken
        project = lambda now: xiaoye.area_results(actors, families, roles, week, 5, now, battle=xiaoye.FINAL)[int(area)]
        self.assertEqual(project(start + hold + 3).claim_since, start + 3)
        self.assertIsNone(project(close).owner)
        defeated = xiaoye._advance_final_claim(actors, week, area, beta, maximum - 2 * minimum - 1, maximum, start + 4, overtaken)
        save(13, 'xiaoye_damage')[beta] = {area: [maximum - minimum, 0]}
        save(13, 'xiaoye_final_claims')[area] = defeated
        self.assertIsNone(project(start + hold + 2).owner)
        self.assertEqual(project(start + hold + 3).owner.guild, 32)
        save(13, 'xiaoye_final_claims')[area] = [maximum, 32, close - 5, close - 4]
        self.assertIsNone(project(close + hold).owner)

    def test_two_guilds_rank_by_combined_hp_damage_and_settle_at_close(self):
        week = week_start(1800000000)
        closing = week + 2 * DAY + xiaoye.PRIOR_COMBAT_END
        families = {31: dict(id=31, leader=11, name='甲'), 32: dict(id=32, leader=13, name='乙')}
        roles = {actor: dict(name=name, career=5) for actor, name in ((11, '一'), (12, '二'), (13, '三'))}
        actors = {}
        for actor, guild, hp in ((11, 31, 61), (12, 31, 40), (13, 32, 100)):
            actors[actor] = {'xiaoye_damage': {str(week): {f'{guild:016x}': {
                '80100112': [hp, 450], '80100100': [200, 0], '80100113': [0, 1]}}}}
        actors[13]['xiaoye_damage'][str(week - 7 * DAY)] = {f'{32:016x}': {'80100112': [500, 0]}}
        now = closing - 1
        report = xiaoye.area_results(actors, families, roles, week, 5, now)
        self.assertNotIn(80100100, report)
        self.assertEqual(report[80100113].damage, 0)
        ranked = report[80100112]
        self.assertIsNone(ranked.owner)
        self.assertEqual(ranked.status, 1)
        self.assertEqual([(row.guild, row.damage, row.top.actor) for row in ranked.guilds], [(31, 101, 11), (32, 100, 13)])
        self.assertEqual([row.actor for row in ranked.actors], [13, 11, 12])

        settled = xiaoye.area_results(actors, families, roles, week, 5, closing)
        self.assertEqual(settled[80100112].owner.guild, 31)
        self.assertEqual(settled[80100113].status, 0)
        self.assertEqual(xiaoye.prior_gift_counts(settled, 31), {'2002046': 14, '2500062': 28})
        self.assertEqual(xiaoye.prior_gift_counts(settled, 32), {'2002046': 6, '2500062': 13})
        self.assertEqual(xiaoye.region_at(402001, 132380 + 8000, 253691), 80100112)
        self.assertEqual(xiaoye.region_at(402001, 132380 + 8001, 253691), 0)
        snapshot = xiaoye.BattleReport(closing, week, families[32], True, settled)
        packet = xiaoye.build_damage_board(snapshot, 402001, 80100112)
        decoded = CPU(packet[4:8] + packet[12:])
        self.assertEqual(decoded.run(0x3bbf3b0), (0, len(packet) - 8))
        self.assertEqual(decoded.read(OUTPUT + 12, 4), 2)
        self.assertEqual([decoded.read(OUTPUT + offset, 8) for offset in (0x10, 0x90, 0x290, 0x318)], [31, 32, 32, 31])
        self.assertEqual(decoded.read(OUTPUT + 0x310, 8), 201)
        self.assertEqual(decoded.read(OUTPUT + 0x3a4, 4), ranked.maximum - 201)

        actors[11]['xiaoye_damage'][str(week)][f'{31:016x}']['80100112'][0] -= 1
        tied = xiaoye.area_results(actors, families, roles, week, 5, closing)
        self.assertEqual([(row.guild, row.damage) for row in tied[80100112].guilds], [(31, 100), (32, 100)])
        self.assertEqual(tied[80100112].owner.guild, 31)
