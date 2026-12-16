"""真实三连接验证享榻床体、人物姿态与双舞者的公共投递。"""
from pathlib import Path
import math
import struct
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from static.learning import test_fashion_youyu_auto_session as sessions
import test_fashion_panda_summons as placement
import fashion_couch as couch
from fashion_youyu_peers import VISIBLE_RADIUS
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave


def operation(packet):
    return int.from_bytes(packet[4:8], 'big')


def npc_identity(packet):
    body = packet[12:]
    name_delta = struct.unpack_from('>I', body, 0x36)[0] - 7
    return (struct.unpack_from('>Q', body, 0x2e)[0],
            struct.unpack_from('>i', body, 0x41 + name_delta)[0])


class CouchPublicVisibilityTests(unittest.TestCase):
    setUp = sessions.YouyuAutoSessionTests.setUp
    fresh = sessions.YouyuAutoSessionTests.fresh
    owned = sessions.YouyuAutoSessionTests.owned
    ready = sessions.YouyuAutoSessionTests.ready
    sample = sessions.YouyuAutoSessionTests.sample
    pump = sessions.YouyuAutoSessionTests.pump
    duet_pair = sessions.YouyuAutoSessionTests.duet_pair

    def couch_connections(self):
        a, b, owner, _ = self.duet_pair(couch.ROOT, couch.ROOT, models=(0, 1), invite=False)
        third = self.f.create(1)
        c = self.fresh()
        self.ready(c, third)
        for player in (a, b, c):
            player.c.active[0].entry_skills.clock = lambda: self.now
            player.c.fashion_summons.clock = lambda: self.now
        self.sample(c, x=20000)
        self.pump(c)
        self.sample(a)
        self.sample(b, x=10010)
        self.pump(a)
        self.pump(b)
        self.pump(a, a.c.handle_request(0x172, placement.request(actor=owner, spell=couch.ROOT)))
        manager = a.c.fashion_summons
        self.answer_height(a, manager.pending['ticket'])
        self.pump(a)
        query = next(job['payload'] for job in reversed(a.sent)
                     if job['type'] == 'fashion_placement_query')
        self.sample(a)
        self.assertTrue(a.terrain.receive(dict(query, kind='fashion_placement_result', known=True,
                                               cylinder_ok=True, summon_ok=True, sample_sequence=a.sequence)))
        own = self.pump(a)
        group = manager.groups[couch.ROOT]
        bed, = group['actors']
        spawn, = [packet for packet in own if operation(packet) == 0x58d]
        self.assertEqual(npc_identity(spawn), (bed, 20161042))
        self.assertEqual(math.ceil((group['until'] - self.now) * 1000), 300000)
        self.assert_bed_birth(own, spawn, bed, group)
        self.assertNotIn(spawn, self.pump(a))
        self.assertNotIn(spawn, self.pump(c))
        return a, b, c, owner, bed, group, spawn

    def answer_height(self, player, ticket):
        height = next(job['payload'] for job in reversed(player.sent)
                      if job['type'] == 'npc_height_query' and job['payload']['request_id'] == ticket)
        points = [dict(point, ok=True, wire_z=1500, physical_z=3000, z_factor=2)
                  for point in height['points']]
        self.assertTrue(player.terrain.receive(dict(height, kind='npc_height_result', points=points)))

    def request_action(self, player, spell, *, selected=0, flow=2):
        raw = placement.selected_cast(spell, flow=flow, selected=selected)
        return raw[:16] + struct.pack('>Q', player.c.role['actor_id']) + raw[24:]

    def assert_bed_birth(self, packets, spawn, bed, group):
        remaining = math.ceil((group['until'] - self.now) * 1000)
        birth = build_buff_add(bed, 400261, bed, 1, remaining)
        self.assertEqual((packets.count(spawn), packets.count(birth)), (1, 1),
                         '公共卧榻spawn与400261须各送一次，出生source必须是床RID且使用当前余时')
        self.assertLess(packets.index(spawn), packets.index(birth))

    def sit(self, player, bed):
        request = self.request_action(player, couch.SIT[0], selected=bed)
        pending = player.c.handle_request(0x172, request)
        visual, = [bytes(packet) for packet in pending if operation(packet) == 0x15f]
        owner = player.c.role['actor_id']
        buffs = player.c.active[0].entry_skills.state['buffs'][str(owner)]
        poses = [build_buff_add(owner, bid, owner, buffs[str(bid)]['serial'], 0,
                                statuses=statuses, run_forever=True)
                 for bid, statuses in ((couch.SHOW, ((54, 1),)),
                                       (couch.POSE, ((12, 1), (54, 1))))]
        for pose in poses:
            self.assertIn(pose, [bytes(packet) for packet in pending])
        return request, pending, visual, poses

    def test_bed_birth_sit_dancers_late_remaining_stand_and_show_cleanup(self):
        a, b, c, owner, bed, group, spawn = self.couch_connections()
        self.assert_bed_birth(self.pump(b), spawn, bed, group)
        self.assertNotIn(spawn, self.pump(b))
        request, pending, sit_visual, poses = self.sit(a, bed)
        before = self.pump(b)
        self.assertNotIn(sit_visual, before, '只构造本人响应不能播放旁观上榻动作')
        visual_index = next(i for i, packet in enumerate(pending) if bytes(packet) == sit_visual)
        self.pump(a, pending[:visual_index])
        before += self.pump(b)
        self.assertNotIn(sit_visual, before, '本人状态已发但本人动作未写socket时不能公开动作')
        self.assertEqual(self.pump(a, pending[visual_index:visual_index + 1]), [sit_visual])
        observed = [*before, *self.pump(b)]
        self.assertEqual(observed.count(sit_visual), 1)
        for pose in poses:
            self.assertEqual(observed.count(pose), 1)
        self.pump(a, pending[visual_index + 1:])
        self.assertEqual(a.c.handle_request(0x172, request), [])
        self.assertNotIn(sit_visual, self.pump(b))

        self.now += 10
        self.sample(a)
        self.sample(b, x=10010)
        self.pump(a)
        self.pump(b)
        dance_request = self.request_action(a, couch.DANCE, flow=3)
        self.assertEqual(a.c.handle_request(0x172, dance_request), [])
        self.answer_height(a, a.c.fashion_summons.pending['ticket'])
        dance_pending = a.c.fashion_youyu.dispatch(a.c.fashion_summons.poll)
        dance_visual, = [bytes(packet) for packet in dance_pending if operation(packet) == 0x15f]
        public_show = self.pump(b)
        self.assertNotIn(dance_visual, public_show)
        own_show = self.pump(a, dance_pending)
        actors, show_until = group['couch']['show']
        self.assertEqual(show_until, self.now + 43)
        male, female = actors
        dancers = [packet for packet in own_show if operation(packet) == 0x58d]
        self.assertEqual([npc_identity(packet) for packet in dancers],
                         [(male, 20161043), (female, 20161044)])
        female_birth = build_buff_add(female, couch.DANCER_BUFF, female, 1, 0, run_forever=True)
        self.assertIn(female_birth, own_show)
        public_show += self.pump(b)
        self.assertEqual(public_show.count(dance_visual), 1)
        delivery = self.registry.couch_dancers
        dancer_views = delivery.views.get(b.c.team.lease.token, {})
        diagnostics = dict(groups=list(delivery.groups),
                           live={actor: delivery.live(actor) is not None for actor in actors},
                           views={actor: vars(view) for actor, view in dancer_views.items()})
        for packet in (*dancers, female_birth):
            identity = npc_identity(packet) if operation(packet) == 0x58d else (
                int.from_bytes(packet[12:20], 'big'), int.from_bytes(packet[24:28], 'big'))
            self.assertEqual(public_show.count(packet), 1,
                             f'双舞者公共包缺失或重复: mid={operation(packet):x}, identity={identity}, {diagnostics}')
        self.assertLess(public_show.index(dancers[1]), public_show.index(female_birth))
        self.assertFalse(any(operation(packet) == 0x161 and int.from_bytes(packet[12:20], 'big') == male
                             for packet in (*own_show, *public_show)), '原舞男没有出生Buff')
        self.assertEqual(a.c.handle_request(0x172, dance_request), [])
        self.assertNotIn(dance_visual, self.pump(b))

        self.now += .25
        self.sample(a)
        self.sample(b, x=10010)
        self.sample(c, x=10030)
        self.pump(a)
        # 人物姿态以床birth实际发送回执为前提，在下一轮角色同步中恢复。
        late = [*self.pump(c), *self.pump(c)]
        self.assert_bed_birth(late, spawn, bed, group)
        for packet in (*dancers, female_birth, *poses):
            self.assertEqual(late.count(packet), 1)
        self.assertNotIn(sit_visual, late)
        self.assertNotIn(dance_visual, late, '晚到只恢复当前实体和姿态，不补旧享乐动作')

        stand_pending = a.c.handle_request(0x172, self.request_action(a, couch.STAND, flow=4))
        stand_visual, = [bytes(packet) for packet in stand_pending if operation(packet) == 0x15f]
        before_stand = [(player, self.pump(player)) for player in (b, c)]
        for _, packets in before_stand:
            self.assertNotIn(stand_visual, packets)
        self.pump(a, stand_pending)
        exit_mark = a.c.active[0].entry_skills.state['buffs'][str(owner)]['400266']
        exit_add = build_buff_add(owner, 400266, owner, exit_mark['serial'], 13500,
                                  statuses=((12, 1), (54, 1)))
        for player, packets in before_stand:
            stood = [*packets, *self.pump(player)]
            self.assertEqual(stood.count(stand_visual), 1)
            self.assertEqual(stood.count(exit_add), 1)
            for pose in poses:
                remove = build_buff_remove(owner, int.from_bytes(pose[24:28], 'big'),
                                            int.from_bytes(pose[36:40], 'big'))
                self.assertEqual(stood.count(remove), 1)
            for actor in (bed, male, female):
                self.assertNotIn(build_npc_leave(actor), stood, '主动下榻保留原床与当前舞者')
        self.assertEqual(group['actors'], (bed,))
        self.assertEqual(group['couch']['show'], (actors, show_until))

        self.now = show_until - .01
        for player, x in ((a, 10000), (b, 10010), (c, 10030)):
            self.sample(player, x=x)
            packets = self.pump(player)
            for actor in actors:
                self.assertNotIn(build_npc_leave(actor), packets)
        self.now = show_until
        for player, x in ((a, 10000), (b, 10010), (c, 10030)):
            self.sample(player, x=x)
        female_remove = build_buff_remove(female, couch.DANCER_BUFF, 1)
        for player in (a, b, c):
            expired = [*self.pump(player), *self.pump(player)]
            for packet in (female_remove, build_npc_leave(female), build_npc_leave(male)):
                self.assertEqual(expired.count(packet), 1)
            self.assertLess(expired.index(female_remove), expired.index(build_npc_leave(female)))
            self.assertLess(expired.index(build_npc_leave(female)), expired.index(build_npc_leave(male)))
            self.assertNotIn(build_npc_leave(bed), expired)
            again = self.pump(player)
            self.assertNotIn(female_remove, again)
            self.assertNotIn(build_npc_leave(male), again)
            self.assertNotIn(build_npc_leave(female), again)
        self.assertIs(a.c.fashion_summons.groups[couch.ROOT], group)
        self.assertNotIn('show', group['couch'])

    def test_full_bed_expiry_waits_for_delivered_pose_removals_before_bed_leave(self):
        a, b, c, owner, bed, group, spawn = self.couch_connections()
        self.assert_bed_birth(self.pump(b), spawn, bed, group)
        _, pending, visual, poses = self.sit(a, bed)
        self.pump(a, pending)
        seated = [*self.pump(b), *self.pump(b)]
        for pose in poses:
            self.assertEqual(seated.count(pose), 1)
        self.sample(c, x=10030)
        late = [*self.pump(c), *self.pump(c)]
        self.assert_bed_birth(late, spawn, bed, group)
        for pose in poses:
            self.assertEqual(late.count(pose), 1)
        self.assertNotIn(visual, late)

        self.now = group['until']
        for player, x in ((a, 10000), (b, 10010), (c, 10030)):
            self.sample(player, x=x)
        own_expired = self.pump(a)
        birth_remove = build_buff_remove(bed, 400261, 1)
        leave = build_npc_leave(bed)
        pose_removes = [build_buff_remove(owner, int.from_bytes(pose[24:28], 'big'),
                                          int.from_bytes(pose[36:40], 'big')) for pose in poses]
        for packet in pose_removes:
            self.assertLess(own_expired.index(packet), own_expired.index(leave))
        queued = [packet for packet in b.c.fashion_summons.poll()
                  if bytes(packet) in (birth_remove, leave)]
        self.assertEqual({bytes(packet) for packet in queued}, {birth_remove, leave})
        self.assertEqual(self.pump(b, queued), [], '姿态移除尚未写入旁观socket时不能先撤床')
        for player in (b, c):
            expired = [*self.pump(player), *self.pump(player)]
            for packet in (*pose_removes, birth_remove, leave):
                self.assertEqual(expired.count(packet), 1)
            for packet in pose_removes:
                self.assertLess(expired.index(packet), expired.index(birth_remove))
            self.assertLess(expired.index(birth_remove), expired.index(leave))
            self.assertNotIn(visual, expired)
            self.assertTrue(set((*pose_removes, birth_remove, leave)).isdisjoint(self.pump(player)))
        self.assertNotIn(couch.ROOT, a.c.fashion_summons.groups)
        self.assertNotIn(bed, self.registry.couch_views.groups)
        self.assertEqual(self.pump(b, queued), [])

    def test_queued_sit_retires_outside_bed_view_and_reentry_has_only_current_pose(self):
        a, b, c, owner, bed, group, spawn = self.couch_connections()
        self.assert_bed_birth(self.pump(b), spawn, bed, group)
        self.sample(c, x=10030)
        self.assert_bed_birth(self.pump(c), spawn, bed, group)
        request, pending, visual, poses = self.sit(a, bed)
        self.assertNotIn(visual, self.pump(b))
        self.assertNotIn(visual, self.pump(c))
        self.pump(a, pending)
        queued = [packet for packet in b.c.fashion_summons.poll() if bytes(packet) == visual]
        self.assertEqual([bytes(packet) for packet in queued], [visual])
        self.sample(b, x=20000)
        self.assertTrue(b.c.fashion_youyu.publish_current())
        viewer = self.peers._view(b.c.team.lease)
        self.assertGreater(math.dist(viewer.physical[:3], group['couch']['position']), VISIBLE_RADIUS)
        self.assertEqual(self.pump(b, queued), [], '出床视野使已排队的上榻动作失效')
        departed = [*self.pump(b), *self.pump(b)]
        birth_remove = build_buff_remove(bed, 400261, 1)
        leave = build_npc_leave(bed)
        self.assertEqual(departed.count(birth_remove), 1)
        self.assertEqual(departed.count(leave), 1)
        self.assertLess(departed.index(birth_remove), departed.index(leave))
        self.assertNotIn(visual, departed)
        current = [*self.pump(c), *self.pump(c)]
        self.assertEqual(current.count(visual), 1, '另一名持续可见观众仍正常收到本次动作')
        for pose in poses:
            self.assertEqual(current.count(pose), 1)

        self.now += .25
        self.sample(a)
        self.sample(c, x=10030)
        self.sample(b, x=10010)
        self.pump(a)
        returned = [*self.pump(b), *self.pump(b)]
        self.assert_bed_birth(returned, spawn, bed, group)
        for pose in poses:
            self.assertEqual(returned.count(pose), 1)
        self.assertNotIn(visual, returned, '重新进入恢复持姿，不补旧动作')
        self.assertEqual(self.pump(b, queued), [], '重入后的新view不能恢复旧view排队动作')
        self.assertEqual(a.c.handle_request(0x172, request), [])
        self.assertNotIn(visual, self.pump(b))
        self.assertNotIn(visual, self.pump(c))


if __name__ == '__main__':
    unittest.main()
