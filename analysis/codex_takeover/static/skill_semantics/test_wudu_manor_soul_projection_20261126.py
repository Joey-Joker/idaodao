"""领地真实入场种蛊与当前资格投影；仅由主线程串行运行。"""
import copy
import struct
import unittest

from actor_activity_state import DAY
import family_manor as manor
import family_manor_battle as battle
import family_manor_bids as bids
from native_player_combat_wudu import MARKS, KEY as VULNERABILITY
from static.skill_semantics.test_wudu_structured_battlefield_lifetime_20261126 import _SoulFixture
from weekly_calendar_state import week_start


class WuduManorSoulProjectionTests(_SoulFixture, unittest.TestCase):
    def setUp(self):
        self.day = week_start(1800000000) + 2 * DAY
        self.wall = [self.day - 8 * DAY]
        self.open_connections((5, 0))
        self.a, self.b = self.x.a, self.x.b
        self.site = 7
        self.kind = bids.SITE_TYPES[manor.sites()[self.site]['kind']]
        route = battle.routes()[self.site]
        self.instance = battle.instance_id(self.day, self.site)

        def prepare(owner):
            guild = self.x.create_league_guild(owner)
            draft = copy.deepcopy(owner.store.state)
            draft.social['owned_family']['money'] = 10_000_000
            owner.store._commit(draft)
            return guild

        self.guilds = tuple(owner.call(lambda owner=owner: prepare(owner))
                            for owner in (self.a, self.b))
        # 沿原领地会话夹具只准备已有领地归属；竞标结果及参战身份均由原请求生成。
        self.world_path = self.x.f.root / manor.DISTRIBUTION_FILE
        self.world_path.write_bytes(manor.encode_world(
            manor.blank_world(self.wall[0], {self.site: self.guilds[1]})))
        self.wall[0] = bids.window(self.day, self.kind)[0]
        for owner in (self.a, self.b):
            results, _ = owner.call(lambda owner=owner: owner.c.social.edit_family_elites(
                [owner.e.actor], grant=True, request_key='b' * 64))
            self.assertEqual(results, [[owner.e.actor, 0]])
        price = bids.minimum(self.kind, None) // bids.PRICE_UNIT
        replies = self.a.request(bids.BID_REQ,
                                 struct.pack('>BBqi', self.kind, self.site, price, 0), flow=25500)
        self.assertEqual(replies[0], bids.bid_reply(site=self.site, kind=self.kind))
        self.wall[0] = self.day + DAY + bids.FIGHT_START

        for side, owner in enumerate((self.a, self.b), 1):
            replies = owner.request(battle.ENTER_REQ,
                                    struct.pack('>iB', self.site, self.kind), flow=25501)
            self.assertEqual(replies[0], battle.enter_reply(self.site, self.kind),
                             [row for event, row in owner.events if event == 'family_manor_entry_failed'])
            pending = owner.call(lambda: copy.deepcopy(owner.c.instances.context))
            self.assertEqual((pending['id'], pending['map_id'], pending['phase']),
                             (self.instance, route['map'], 'loading'))
            self.assertEqual(pending['location'], battle.destination(self.site, side))
            owner.request(0xd47, struct.pack('>III', route['map'], 0, 0))
            self.assertEqual(owner.call(lambda: owner.c.instance_id), self.instance)
            played = owner.call(lambda: copy.deepcopy(
                owner.store.state.social['manor_combat'][str(self.instance)]))
            self.assertEqual(played, dict(day=self.day, site=self.site, pair=list(self.guilds),
                                          side=side, deaths=0))
            owner.x, owner.y = 152000 + side * 100, 140000
            owner.call(owner.sample)

        self.x.flush(3)
        self.configure_soul()
        self.assertNotEqual(self.a.thread.ident, self.b.thread.ident)
        self.assertFalse(self.x.service.relations.duels)
        self.sides = tuple(owner.call(lambda owner=owner: battle.pvp_identity(owner.c.world_mobs))
                           for owner in (self.a, self.b))
        self.assertEqual(self.sides, tuple(battle.CombatSide(self.day, self.site, self.guilds, side)
                                          for side in (1, 2)))
        self.source_binding = self.a.call(lambda: self.a.c.player_combat.tx.binding)
        self.target_binding = self.b.call(lambda: self.b.c.player_combat.tx.binding)
        self.assertEqual(self.source_binding.scope[3], self.instance)
        self.assertEqual(self.target_binding.scope[3], self.instance)
        current = self.current_identity()
        self.assertIsNotNone(current)
        self.assertEqual(current[0], self.sides)
        self.assertAlmostEqual(self.projected_factor(), 1.)

    def assert_unexpired_mark_is_installed(self):
        self.assertLess(self.x.now, self.mark['until'])
        mark, vulnerability = self.b.call(lambda: copy.deepcopy((
            self.b.e.state['status'][MARKS][str(self.a.e.actor)],
            self.b.e.state['status'][VULNERABILITY][str(self.a.e.actor)])))
        self.assertEqual(mark, self.mark)
        self.assertEqual(vulnerability, dict(self.mark, factor=1.05))
        self.assertEqual(mark['source_binding_scope'], self.source_binding.scope)
        self.assert_live_bindings()

    def test_live_manor_plant_projects_five_percent_until_source_elite_revocation(self):
        job = self.plant(25502)
        self.assertGreater(job.ack.value['plan']['damage'], 0)
        self.assertEqual(job.ack.value['plan']['receiver_policy'], 'manor challenge')
        self.assert_unexpired_mark_is_installed()
        self.revoke_source_pose()
        self.assertEqual(self.current_identity()[0], self.sides)
        self.assertAlmostEqual(self.projected_factor(), 1.05)
        results, _ = self.a.call(lambda: self.a.c.social.edit_family_elites(
            [self.a.e.actor], grant=False, request_key='c' * 64))
        self.assertEqual(results, [[self.a.e.actor, 0]])
        self.assert_unexpired_mark_is_installed()
        self.assertIsNone(self.current_identity())
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.assertNotIn(self.source_binding.lease_token, self.x.peers.views)
        self.assertNotIn(self.source_binding.lease_token, self.x.casts.snapshots)

    def test_manor_activity_end_removes_unexpired_bonus_without_polling_owners(self):
        self.plant(25503)
        self.revoke_source_pose()
        self.assert_unexpired_mark_is_installed()
        self.assertAlmostEqual(self.projected_factor(), 1.05)
        paths = (self.a.store.path, self.b.store.path, self.world_path)
        saved = tuple(path.read_bytes() for path in paths)
        self.wall[0] = self.day + DAY + bids.FIGHT_END
        self.assertFalse(self.sides[0].open_at(self.wall[0]))
        self.assertIsNone(self.current_identity())
        self.assertAlmostEqual(self.projected_factor(), 1.)
        self.assert_unexpired_mark_is_installed()
        self.assertEqual(tuple(path.read_bytes() for path in paths), saved)
        self.assertNotIn(self.source_binding.lease_token, self.x.peers.views)
        self.assertNotIn(self.source_binding.lease_token, self.x.casts.snapshots)


if __name__ == '__main__':
    unittest.main()
