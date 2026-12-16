"""临时CareerSession验证签到、别业成长、升级恢复及重登；不启动游戏。"""

from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OBSERVED = {}


class VillaProgressionSessionTests(unittest.TestCase):
    def test_signin_growth_dispatch_reload_and_character_experience_recovery(self):
        from static import test_career_session_integration as fixtures
        from static.mall.test_housing_villa_auction import native
        from actor_experience_state import credit
        from gm_online_level import xp_thresholds
        from native_role_store import load_roles, save_roles
        import housing_villa_auction as auction
        import housing_villa_catalog as catalog
        import housing_villa_progression as growth
        import welfare_protocol as wire
        import welfare_state

        fixture = fixtures.CareerSessionTests()
        fixture.setUp()
        try:
            role = dict(fixture.session.roles.roles[0], career=5, level=150)
            save_roles(fixture.root/'offline_roles.json', [role])
            session = fixture.fresh()
            fixture.login(session)
            fixture.select(session, role)
            session.scene_ready = True
            mall = session.active[2]
            store = mall.store
            now = [int(datetime(2026, 12, 3, 12, tzinfo=welfare_state.ZONE).timestamp())]
            store.wall_clock = session.welfare.clock = lambda: now[0]
            for service in (session.calendar.daily, session.calendar.weekly, session.calendar.force_quick,
                            session.calendar.force, session.calendar.activity):
                service.clock = lambda: now[0]
            draft = deepcopy(store.state)
            draft.wallets['silver'] = 10_000_000
            store._commit(draft)
            land = next(iter(catalog.local_lands()))
            auction.world_state(store, open_today=True)
            now[0] += catalog.bid_terms()['iShowTime']*60
            self.assertEqual(auction.bid(mall, land, 500_000, level=150), 0)
            now[0] = auction.world_state(store)['lots'][str(land)][3]
            self.assertIn(land, auction.owned(store))
            session.welfare.initial()

            def frame():
                return struct.pack('>IIIIQIi', 32, wire.SIGNIN, 0, 1, mall.actor, wire.SIGNIN, 0)

            replies = session.handle_request(wire.SIGNIN, frame())
            signin, = [p for p in replies if fixtures.op(p) == wire.SIGNIN_RSP]
            self.assertEqual(struct.unpack_from('>i', signin, 12), (0,))
            self.assertEqual(growth.view(auction.world_state(store), land), (2, 400))
            self.assertTrue(store.state.items)
            self.assertIn('7105', store.state.weekly_calendar['statistics'])
            for packet in replies:
                mid = fixtures.op(packet)
                if mid in (0x72CF, 0x72C0):
                    self.assertEqual(native(mid, packet[12:]), (0, len(packet)-12))
            saved = store.path.read_bytes(), (fixture.root/auction.WORLD_FILE).read_bytes()
            session.handle_request(wire.SIGNIN, frame())
            self.assertEqual(saved, (store.path.read_bytes(), (fixture.root/auction.WORLD_FILE).read_bytes()))
            OBSERVED['original_signin'] = dict(level=2, supplies=400, unlocked=len(store.state.furniture),
                actual_original_catalog=True, native_packets_consumed=True, replay_unchanged=True)

            # 原表签到阅历为0；仅在测试副本注入200，以覆盖共用的角色升级提交分支。
            now[0] += 86400
            draft = deepcopy(store.state)
            draft.actor_experience = dict(level=150, current=xp_thresholds()[(5, 150)]-100,
                                          extra=23, extra_ratio=7)
            store._commit(draft)
            table = deepcopy(session.welfare.catalog)
            for row in table['rewards'].values():
                row['iExp'] = 200
            session.welfare.catalog = table
            with patch('actor_experience_rewards.save_roles', side_effect=OSError('isolated character-level file interruption')):
                interrupted = session.handle_request(wire.SIGNIN, frame())
            self.assertFalse(any(fixtures.op(p) == wire.SIGNIN_RSP for p in interrupted))
            self.assertEqual(growth.view(auction.world_state(store), land), (3, 200))
            self.assertTrue(session.experience.pending)
            self.assertEqual(load_roles(fixture.root/'offline_roles.json')[0]['level'], 150)
            self.assertEqual(store.state.actor_experience['level'], 151)
            restored = session.experience.poll()
            self.assertFalse(session.experience.pending)
            self.assertEqual(load_roles(fixture.root/'offline_roles.json')[0]['level'], 151)
            self.assertEqual(session.role['level'], 151)
            self.assertEqual(store.state.actor_experience, dict(level=151, current=100, extra=23, extra_ratio=7))
            self.assertTrue(any(fixtures.op(p) == 0x551 for p in restored))
            self.assertTrue(any(fixtures.op(p) == wire.SIGNIN_RSP for p in restored))
            saved = store.path.read_bytes(), (fixture.root/auction.WORLD_FILE).read_bytes()
            session.handle_request(wire.SIGNIN, frame())
            self.assertEqual(saved, (store.path.read_bytes(), (fixture.root/auction.WORLD_FILE).read_bytes()))
            OBSERVED['experience_branch'] = dict(test_catalog_exp_per_reward=200,
                original_catalog_exp_unchanged=True, role_level=151, xp_remaining=100,
                villa_level=3, villa_supplies=200, durable_award_once=True,
                character_file_and_online_projection_recovered=True)

            reloaded = fixture.fresh()
            fixture.login(reloaded)
            fixture.select(reloaded, reloaded.roles.roles[0])
            new_store = reloaded.active[2].store
            new_store.wall_clock = reloaded.welfare.clock = lambda: now[0]
            self.assertEqual(new_store.state.furniture, store.state.furniture)
            self.assertEqual(new_store.state.welfare, store.state.welfare)
            self.assertEqual(new_store.state.actor_experience, store.state.actor_experience)
            after_select = new_store.path.read_bytes(), (fixture.root/auction.WORLD_FILE).read_bytes()
            reloaded.handle_request(wire.SIGNIN, frame())
            self.assertEqual(after_select, (new_store.path.read_bytes(), (fixture.root/auction.WORLD_FILE).read_bytes()))
            OBSERVED['reload'] = dict(keeps_growth=True, keeps_warehouse=True,
                keeps_welfare_and_experience=True, repeated_login_does_not_award=True)
        finally:
            fixture.tearDown()
        OBSERVED['temporary_directory_removed'] = not fixture.root.exists()


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(VillaProgressionSessionTests))
    if result.wasSuccessful():
        print('VILLA_PROGRESSION_EVIDENCE=' + json.dumps(OBSERVED, ensure_ascii=False))
    raise SystemExit(not result.wasSuccessful())
