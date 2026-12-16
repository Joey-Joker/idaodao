"""动愈守中·破军使用实际 Entry、原请求和临时角色档案。"""
import struct
import unittest
from unittest.mock import patch

import knack_protocol
from knack_state import catalog
from native_zhenwu_shouzhong_swords import BUFF, DAFA, DECO, LEAVES, ROOT, SHOUZHONG
from static.skill_semantics import test_career_driver_parent as dungeon
from static.skill_semantics import test_player_combat_dafa as public
from static.world_mobs.test_world_mob_runtime import request


def with_id(packets, mid, offset, record):
    return [p for p in packets if len(p) >= offset+4 and struct.unpack_from('>I', p, 4)[0] == mid
            and struct.unpack_from('>I', p, offset)[0] == record]


def marker(entry):
    return (entry.state or {}).get('buffs', {}).get(str(entry.actor), {}).get(str(BUFF))


class DungeonSwordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dungeon.DriverParentTests.setUpClass()
        cls.profile = dungeon.DriverParentTests.profile

    ready = dungeon.DriverParentTests.ready

    def cast_array(self):
        f, owner, e = self.ready(DECO)
        replies = f.route(SHOUZHONG, 400)
        added, = with_id(replies, 0x161, 24, BUFF)
        self.assertEqual(struct.unpack_from('>IHB', added, 41), (30000, 10, 0))
        owner.accepted(f.skills.poll_replies())
        return f, owner, e

    def test_tenth_use_still_hits_and_restores_the_original_input(self):
        f, owner, e = self.cast_array()
        p = marker(e)
        initial_serial = p['serial']
        x, y, z, layer = f.f.terrain.point
        owner.boss['physical'] = (x+800,y,z,layer)
        owner.boss['wire'] = (x+800,y,10,layer)
        for index in range(10):
            f.clock.advance(1.1 if index and index%3==0 else .82)
            flow = 410+index
            ack = f.route(DAFA, flow)
            self.assertTrue(e.last_result['accepted'], e.last_result)
            self.assertEqual(len(with_id(ack, 0x15f, 12, ROOT)), 1)
            self.assertFalse(f.skills.zhenwu_window.marker_active)
            remaining = 9-index
            if remaining:
                update, = with_id(ack, 0x168, 28, BUFF)
                self.assertEqual(struct.unpack_from('>I', update, 24)[0], initial_serial)
                self.assertEqual(struct.unpack_from('>H', update, 36)[0], remaining)
                self.assertEqual(marker(e)['until'], p['until'])
            else:
                removed, = with_id(ack, 0x162, 28, BUFF)
                self.assertEqual(struct.unpack_from('>I', removed, 24)[0], initial_serial)
                self.assertIsNone(marker(e))
            visuals = owner.accepted(f.skills.poll_replies())
            self.assertEqual(len(with_id(visuals, 0x15f, 12, LEAVES[index%3])), 1)
        self.assertLess(owner.boss['hp'][0], 700000)
        f.clock.advance(.82)
        self.assertEqual(len(with_id(f.route(DAFA, 421), 0x15f, 12, DAFA)), 1)
        self.assertTrue(f.skills.zhenwu_window.marker_active)

    def test_unpaid_attempt_keeps_layer_and_original_flow_can_retry(self):
        f, owner, e = self.cast_array()
        f.clock.advance(.82)
        original = f.store.path.read_bytes()
        with patch.object(f.store, '_commit', side_effect=OSError('剑气写盘失败')):
            denied = f.route(DAFA, 422)
        self.assertEqual(len(with_id(denied, 0x17d, 12, DAFA)), 1)
        self.assertEqual(marker(e)['layers'], 10)
        self.assertEqual(f.store.path.read_bytes(), original)
        self.assertEqual(len(with_id(f.route(DAFA, 422), 0x168, 28, BUFF)), 1)
        self.assertEqual(marker(e)['layers'], 9)
        owner.accepted(f.skills.poll_replies())
        f.route(DAFA, 422)
        self.assertEqual(marker(e)['layers'], 9)

    def test_original_rectangle_uses_full_width_and_independent_height(self):
        for forward, lateral, up, hit in ((2000,300,1000,True), (2001,300,1000,False),
                                         (2000,301,1000,False), (100,0,-1000,True),
                                         (100,0,-1001,False), (-1,0,0,False)):
            with self.subTest(forward=forward,lateral=lateral,up=up):
                f, owner, e = self.cast_array()
                x, y, z, layer = f.f.terrain.point
                owner.boss['physical'] = (x+forward,y+lateral,z+up,layer)
                owner.boss['wire'] = (x+forward,y+lateral,10,layer)
                hp = owner.boss['hp'][0]
                f.clock.advance(.82)
                f.route(DAFA, 423)
                owner.accepted(f.skills.poll_replies())
                self.assertEqual(owner.boss['hp'][0]<hp, hit, f.events[-5:])
                self.assertEqual(marker(e)['layers'], 9)

    def test_early_charge_keeps_old_deadline_and_expiry_restores_base(self):
        f, owner, e = self.cast_array()
        start = marker(e)
        f.clock.advance(.82)
        f.route(DAFA, 424)
        owner.accepted(f.skills.poll_replies())
        f.clock.advance(.82)
        replies = f.route(SHOUZHONG, 425)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertFalse(with_id(replies, 0x161, 24, BUFF))
        self.assertEqual((marker(e)['until'],marker(e)['serial'],marker(e)['layers']),
                         (start['until'], start['serial'], 9))
        f.clock.advance(30)
        expired = owner.accepted(f.skills.poll_replies())
        self.assertEqual(len(with_id(expired, 0x162, 28, BUFF)), 1)
        self.assertIsNone(marker(e))
        self.assertEqual(len(with_id(f.route(DAFA, 426), 0x15f, 12, DAFA)), 1)


class PlayerSwordTests(unittest.TestCase):
    def prepare(self):
        case = public.DafaTests()
        case.prepare()
        self.addCleanup(case.doCleanups)
        self.x = case.x
        a = self.x.a
        pages = [(row['name'], 1) for row in catalog().default_plans(0)]+[('剑气审计',0)]
        a.request(0x1971, struct.pack('>i',len(pages))+b''.join(
            knack_protocol._name(name)+bytes([stock]) for name,stock in pages), 2336)
        a.request(0x1967, bytes([len(pages)-1]), 2337)
        a.request(0x196d, struct.pack('>Bi',5,45004), 2338)
        self.assertEqual(a.e.profile['_knack_deco_groups'], [DECO])
        return case

    def cast_request(self, spell, flow, target=0):
        a = self.x.a
        return a.dispatch(request(spell, flow, target, actor=a.e.actor, direction=0.))

    def test_wire_request_in_a_real_duel_and_no_hidden_leaf_access(self):
        case = self.prepare()
        x = self.x
        x.duel()
        self.assertEqual(len(with_id(self.cast_request(ROOT, 434),0x17d,12,ROOT)),1)
        self.cast_request(SHOUZHONG, 435)
        x.advance(.82)
        self.assertFalse(x.a.call(lambda:x.a.e.handles(LEAVES[0])))
        self.cast_request(LEAVES[0], 436, x.b.e.actor)
        self.assertEqual(x.a.call(lambda:marker(x.a.e)['layers']), 10)
        for index,leaf in enumerate(LEAVES, 1):
            responses = self.cast_request(ROOT, 440+index, x.b.e.actor)
            self.assertEqual(len(with_id(responses,0x15f,12,ROOT)),1)
            x.advance(.82)
            x.flush(3)
            jobs = list(x.service.transfers.jobs.values())
            self.assertEqual(len(jobs),index)
            self.assertEqual(jobs[-1].ack.value['plan']['skill_id'],leaf)
            self.assertTrue(jobs[-1].ack.accepted and jobs[-1].target_committed)
            self.assertEqual(x.a.state()['powers'][9][0],index*10)
            base, current = case.defense()
            self.assertGreater(base, 0)
            self.assertEqual(current, base)
        self.assertEqual(x.a.call(lambda:marker(x.a.e)['layers']),7)
        self.assertLess(x.b.state()['hp'][0],800000)

    def test_battlefield_counts_only_confirmed_enemy_contacts(self):
        case = self.prepare()
        enemy, ally = extra = case.xiaoye_enemies()
        x = self.x
        self.cast_request(SHOUZHONG, 450)
        x.advance(.82,extra=extra)
        self.cast_request(ROOT, 451)
        x.flush(12,extra=extra)
        jobs = [job for job in x.service.transfers.jobs.values() if job.request.payload.get('pojun_apply')]
        self.assertEqual({job.request.target.actor for job in jobs},{x.b.e.actor,enemy.e.actor}, x.a.events[-12:])
        for job in jobs:
            self.assertTrue(job.ack.accepted and job.target_committed,job.ack)
            self.assertEqual(job.request.payload['source']['facts']['target_player_count'],2)
            self.assertEqual(job.request.payload['source']['career']['damage_factor'],1.1)
            self.assertEqual(job.ack.value['plan']['skill_id'], LEAVES[0])
        self.assertEqual(ally.state()['hp'],(800000,1000000))
        self.assertEqual(x.a.state()['powers'][9][0],10)

    def test_public_war_sword_can_hit_a_mob_and_player_at_the_same_time(self):
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests

        self.prepare()
        x = self.x
        x.declare_public_war()
        npc = WujiAreaTests.spawn(self, ((10200,3000),), hp=1000000)['1']
        x.flush(2)
        self.cast_request(SHOUZHONG, 455)
        x.advance(.82)
        before = x.b.state()['hp'][0]
        self.cast_request(ROOT, 456, npc)
        x.flush(10)
        hits = [value for name,value in x.a.events if name=='world_mob_hit' and value['actor']==npc]
        self.assertEqual(len(hits),1,x.a.events[-10:])
        self.assertEqual(hits[0]['resolved'],LEAVES[0])
        job, = [job for job in x.service.transfers.jobs.values() if job.request.payload.get('pojun_apply')]
        self.assertTrue(job.ack.accepted and job.target_committed,job.ack)
        self.assertEqual(job.request.payload['source']['facts']['target_player_count'],1)
        self.assertEqual(job.request.payload['source']['career']['damage_factor'],1.0)
        self.assertEqual(before-x.b.state()['hp'][0],job.ack.value['plan']['damage'])
        self.assertEqual(x.a.state()['powers'][9][0],10)
