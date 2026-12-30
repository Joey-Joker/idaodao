"""真实连接的施放确认必须先于首段存档，两个阶段之间不用轮询。"""
import select
import unittest
from unittest.mock import patch

from native_local_server import FrameReader, LocalServer, wire
from native_taibai_mechanics import HUIFENG, YULUO, YUNTAI
from skill_cast_routines import START
from static.skill_semantics import test_player_combat_taibai_ordinary_area as players
from static.skill_semantics import test_taibai_contact_shared as shared
from static.world_mobs.test_world_mob_runtime import request
from static.world_mobs.world_mob_packets import accepted_identity


def received(owner):
    packets = []
    while select.select([owner.client], [], [], 0)[0]:
        packets.append(owner.receive())
    return packets


def transmit(owner, raw):
    def dispatch():
        reader = FrameReader()
        (frame, boundary), = owner.replay.receive_frames(reader, wire(raw))
        for packet in owner.replay.iter_received(frame, boundary):
            LocalServer._send_response(None, owner.server, packet, owner.replay, reader)

    owner.call(dispatch)
    return received(owner)


def feedback(packets, actor, flow):
    events = [accepted_identity(p) for p in packets if int.from_bytes(p[4:8], 'big') == 0x15f]
    return [(e['skill_id'], e['routine']) for e in events
            if (e['caster'], e['request_flow']) == (actor, flow)]


class TaibaiStreamReplyTests(unittest.TestCase):
    def test_tianfeng_issued_row_stays_checked_and_source_keeps_all_five(self):
        from native_career_phase_sources import catalog
        from native_player_combat_skills import LEAVES
        from native_taibai_mechanics import TIANFENG
        from static.skill_semantics.test_player_combat_taibai_tianfeng import TianfengPlayerTests
        pair = TianfengPlayerTests()
        self.addCleanup(pair.doCleanups)
        x = pair.prepare()
        for index, skill in enumerate(LEAVES[TIANFENG]):
            flow = 7450 + index
            raw = request(TIANFENG, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
            reply = transmit(x.a, raw)
            self.assertEqual(feedback(reply, x.a.e.actor, flow), [(TIANFENG, START)])
            hit, = [j for j in x.service.transfers.jobs.values()
                    if j.request.key.startswith(f'player:{TIANFENG}:{flow}:')]
            self.assertEqual(hit.status, 'pending')
            source = hit.request.payload['source']['caster']
            nodes = source['skill_catalog']['nodes']
            original = x.a.call(lambda: catalog(x.a.e, x.a.e.stage_row(TIANFENG, skill))[0])
            self.assertTrue(all(str(sid) in original['nodes'] for sid in LEAVES[TIANFENG]))
            self.assertIn(TIANFENG, source['learned_skills'])
            self.assertEqual(nodes, {str(skill): original['nodes'][str(skill)]})
            if index == 0:
                before = x.b.store.path.read_bytes()
                with patch.dict(nodes[str(skill)]['fields'], m_nLifeDamageValue=-1):
                    with self.assertRaisesRegex(ValueError, '玩家事务请求凭据已改变'):
                        x.service.transfers._check(hit)
                self.assertEqual(x.b.store.path.read_bytes(), before)
            x.advance(.9)
            x.flush(6)
            self.assertTrue(hit.target_committed and hit.ack.accepted and hit.ack.value['hit'])
            self.assertEqual(hit.ack.value['plan']['skill_id'], skill)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))

    def test_yuntai_three_area_inputs_send_their_own_original_rows(self):
        from native_career_phase_sources import catalog
        from native_player_combat_skills import LEAVES
        from native_taibai_current_source import shifted_area_row
        from static.skill_semantics.test_player_combat_taibai_yuntai import YuntaiPlayerTests
        pair = YuntaiPlayerTests()
        self.addCleanup(pair.doCleanups)
        pair.setUp()
        x = pair.x
        x.duel()
        for flow, skill in enumerate(LEAVES[YUNTAI], 7460):
            pair.cast(flow)
            hit, = pair.jobs(flow)
            self.assertTrue(hit.target_committed and hit.ack.accepted and hit.ack.value['hit'])
            row = x.a.call(lambda: shifted_area_row(x.a.e.stage_row(YUNTAI, skill)))
            expected = x.a.call(lambda: catalog(x.a.e, row)[0]['nodes'][str(skill)])
            nodes = hit.request.payload['source']['caster']['skill_catalog']['nodes']
            self.assertEqual(nodes, {str(skill): expected})
        self.assertEqual(x.a.state()['cooldowns'][HUIFENG], pair.deadline - 4)

    def test_fenglei_drinking_transfers_distinct_primary_and_area_rows(self):
        from native_taibai_mechanics import FENGLEI
        from native_player_combat_fenglei_area import POLICY
        from static.skill_semantics.test_player_combat_taibai_fenglei import FengleiPojunPlayerTests
        pair = FengleiPojunPlayerTests()
        self.addCleanup(pair.doCleanups)
        x = pair.ready()
        pair.dispatch(x, 7470)
        x.advance(.9)
        x.flush(8)
        main, = pair.jobs()
        extra, = pair.jobs(area=True)
        rows = []
        for job in (main, extra):
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
            nodes = job.request.payload['source']['caster']['skill_catalog']['nodes']
            self.assertEqual(set(nodes), {str(FENGLEI)})
            rows.append(nodes[str(FENGLEI)])
        self.assertNotEqual(rows[0]['source'], POLICY)
        self.assertEqual(rows[1]['source'], POLICY)
        self.assertEqual(rows[0]['fields'], rows[1]['fields'])
        self.assertEqual(rows[0]['selection']['distanceMax'], 500)
        self.assertEqual(rows[1]['selection']['distanceMax'], 1000)
        pair.rewards()

    def test_direct_target_checks_and_paid_tianfeng_do_not_decode_growth(self):
        from native_taibai_mechanics import FENGLEI, POXUE, TIANFENG
        from skill_protocol import decode_cast_request
        from static.skill_semantics.test_player_combat_taibai_tianfeng import TianfengPlayerTests
        pair = TianfengPlayerTests()
        self.addCleanup(pair.doCleanups)
        duel = pair.prepare()
        source, target = duel.a, duel.b
        for flow, spell in enumerate((FENGLEI, POXUE, TIANFENG), 7143):
            target.call(target.c.fashion_youyu.publish_current)
            raw = request(spell, flow, target.e.actor, actor=source.e.actor, direction=0.)
            check = source.call(lambda: source.c.player_combat.preflight(decode_cast_request(raw)))
            self.assertEqual(check.root, spell)
            self.assertNotIn('_decoded_profile', vars(check.target_snapshot))

        target.call(target.c.fashion_youyu.publish_current)
        snapshot = duel.casts.snapshots[target.c.team.lease.token]
        raw = request(TIANFENG, 7146, target.e.actor, actor=source.e.actor, direction=0.)
        reply = transmit(source, raw)
        self.assertEqual(feedback(reply, source.e.actor, 7146), [(TIANFENG, START)])
        self.assertNotIn('_decoded_profile', vars(snapshot))
        duel.flush(6)
        hit, = [job for job in duel.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{TIANFENG}:7146:')]
        self.assertTrue(hit.target_committed and hit.ack.accepted and hit.ack.value['hit'])

    def test_yuntai_start_and_first_phase_keep_full_profiles_encoded(self):
        from fashion_youyu_effects import Snapshot
        from static.skill_semantics.test_player_combat_taibai_yuntai import YuntaiPlayerTests
        pair = YuntaiPlayerTests()
        self.addCleanup(pair.doCleanups)
        pair.setUp()
        duel = pair.x
        duel.duel()
        source, target = duel.a, duel.b
        flow = 7142
        raw = request(YUNTAI, flow, target.e.actor, actor=source.e.actor, direction=0.)
        reads = []
        profile = Snapshot.profile.fget

        def record(snapshot):
            reads.append(snapshot.lease.actor)
            return profile(snapshot)

        with patch.object(Snapshot, 'profile', property(record)):
            reply = transmit(source, raw)
        self.assertEqual(feedback(reply, source.e.actor, flow).count((YUNTAI, START)), 1)
        self.assertEqual(reads, [])
        duel.flush(6)
        hit, = pair.jobs(flow)
        self.assertTrue(hit.target_committed and hit.ack.accepted and hit.ack.value['hit'])
        self.assertEqual(hit.ack.value['plan']['skill_id'], 16105101)
        self.assertEqual(source.state()['cooldowns'][HUIFENG], pair.deadline - 1)

    def test_duel_start_reaches_socket_before_first_hit_store(self):
        pair = players.TaibaiOrdinaryAreaTests()
        self.addCleanup(pair.doCleanups)
        duel = pair.prepare()
        source, target = duel.a, duel.b
        flow = 7140
        raw = request(YULUO, flow, target.e.actor, actor=source.e.actor, direction=0.)
        before = target.state()
        commit = source.store._commit
        on_wire = []

        def saving(draft):
            on_wire.append(received(source))
            return commit(draft)

        with patch.object(source.store, '_commit', side_effect=saving):
            rest = transmit(source, raw)
        payment, phase = on_wire
        self.assertFalse(feedback(payment, source.e.actor, flow))
        self.assertEqual(feedback(phase, source.e.actor, flow), [(YULUO, START)])
        self.assertNotIn((YULUO, START), feedback(rest, source.e.actor, flow))
        batch = source.call(lambda: source.c.player_combat.zhenwu_area.batch.selection.phase)
        self.assertEqual((batch['flow'], batch['skill']), (flow, 16113101))
        self.assertEqual(target.state()['file'], before['file'])
        duel.flush(6)
        hit, = pair.jobs(YULUO, flow)
        self.assertTrue(hit.target_committed and hit.ack.value['hit'])
        self.assertLess(target.state()['hp'][0], before['hp'][0])

    def test_shared_payment_failure_has_no_start_then_retry_reserves_before_poll(self):
        pair = shared.SharedTaibaiContactTests()
        self.addCleanup(pair.doCleanups)
        pair.setUp()
        target = pair.ready_floor()
        source = pair.b
        flow = 7141
        raw = request(YUNTAI, flow, target, actor=source.e.actor, direction=3.141592653589793)
        before = pair.a.dungeon_state()
        with patch.object(source.store, '_commit', side_effect=OSError('云台付款失败')):
            failed = transmit(source, raw)
        self.assertFalse(feedback(failed, source.e.actor, flow))
        self.assertFalse(source.call(lambda: source.e.last_result['accepted']))
        self.assertIsNone(source.call(lambda: source.c.shared_npc.combat.pending))
        reply = pair.record(source, transmit(source, raw))
        self.assertEqual(feedback(reply, source.e.actor, flow), [(YUNTAI, START)])
        phase = source.call(lambda: source.c.shared_npc.combat.pending['phase'])
        self.assertEqual((phase['flow'], phase['skill']), (flow, 16105101))
        self.assertEqual(pair.a.dungeon_state()['file'], before['file'])
        pair.flush(5)
        receipts = pair.a.dungeon_state()['context']['casts']
        self.assertEqual(len([r for r in receipts if r.startswith(f'shared:phase:{YUNTAI}:{flow}:')]), 1)
