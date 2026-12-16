"""雨落破军通过公共帮战三名及四名玩家验证人数结算与失败重试。"""
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_guixuan as guild_fixture
from static.skill_semantics import test_player_combat_taibai_area as rain


class RainManyPlayersTests(rain.RainFixture):
    knack = (36304, 16113300)

    def players(self, count):
        x = self.x
        self.wall, guilds = x.declare_public_war()
        self.roles = [x.a.role, x.b.role]
        extra = tuple(guild_fixture.GuixuanPublicWarTests.member(
            self, x.b.e.actor+i, x.b, guilds[1], 140+20*i) for i in range(1, count))
        for owner in extra:
            self.health(owner)
        x.flush(4, extra=extra)
        return (x.b, *extra), extra

    def second(self, extra):
        self.cast(4580)
        self.x.advance(.8, extra=extra)
        self.x.flush(8, extra=extra)
        self.assertTrue(self.active_armor())
        self.x.advance(.9, extra=extra)
        self.x.flush(2, extra=extra)
        return self.cast(4581)

    def test_three_and_four_player_second_hit_uses_each_confirmed_contact_once(self):
        for count in (3, 4):
            with self.subTest(count=count):
                if count == 4:
                    self.setUp()
                x = self.x
                enemies, extra = self.players(count)
                raw = self.second(extra)
                before = {owner.e.actor: owner.state()['hp'][0] for owner in enemies}
                x.advance(.9, extra=extra)
                for _ in range(6):
                    x.flush(4, extra=extra)
                    applies = [j for j in self.jobs(4581) if not j.request.key.endswith(':contact')]
                    if len(applies) == count and all(j.status == 'settled' for j in applies):
                        break
                jobs = self.jobs(4581)
                contacts = [j for j in jobs if j.request.key.endswith(':contact')]
                applies = [j for j in jobs if not j.request.key.endswith(':contact')]
                self.assertEqual(len(contacts), count)
                self.assertEqual(len(applies), count)
                self.assertTrue(all(j.contact_verified and j.ack.accepted and j.ack.value['hit'] for j in contacts))
                self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit'] for j in applies))
                owners = {o.e.actor: o for o in enemies}
                for job in applies:
                    self.assertAlmostEqual(job.ack.value['source_modifiers']['damage_factor'], 1.5*(1+.1*(count-1)))
                    actor = job.request.target.actor
                    self.assertEqual(owners[actor].state()['hp'][0], before[actor]-job.ack.value['plan']['damage'])
                powers = [o.state()['powers'] for o in (x.a, *enemies)]
                x.a.dispatch(raw)
                x.flush(4, extra=extra)
                self.assertEqual([o.state()['powers'] for o in (x.a, *enemies)], powers)

    def test_third_player_save_retry_preserves_completed_hits_and_three_player_factor(self):
        x = self.x
        enemies, extra = self.players(3)
        third = enemies[-1]
        self.second(extra)
        before = third.state()['hp'], third.store.path.read_bytes()
        with patch.object(third.store, '_commit', side_effect=OSError('雨落第三受方写盘暂缓')):
            x.advance(.9, extra=extra)
            x.flush(12, extra=extra)
            applies = [j for j in self.jobs(4581) if not j.request.key.endswith(':contact')]
            self.assertEqual(len(applies), 3)
            committed = [j for j in applies if j.target_committed]
            self.assertEqual(len(committed), 2)
            self.assertEqual((third.state()['hp'], third.store.path.read_bytes()), before)
            for job in committed:
                self.assertAlmostEqual(job.ack.value['source_modifiers']['damage_factor'], 1.8)
        completed_hp = [owner.state()['hp'] for owner in enemies[:-1]]
        x.advance(.3, extra=extra)
        x.flush(8, extra=extra)
        self.assertTrue(all(j.target_committed and j.ack.accepted for j in applies))
        self.assertEqual([owner.state()['hp'] for owner in enemies[:-1]], completed_hp)
        last = next(j for j in applies if j.request.target.actor == third.e.actor)
        self.assertAlmostEqual(last.ack.value['source_modifiers']['damage_factor'], 1.8)
        self.assertEqual(third.state()['hp'][0], before[0][0]-last.ack.value['plan']['damage'])


if __name__ == '__main__':
    unittest.main()
