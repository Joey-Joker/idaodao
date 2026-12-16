import copy
from collections import Counter
import random
import struct
import unittest
from unittest.mock import patch

import fashion_mahjong as mahjong
import fashion_mahjong_hu as hu
import fashion_mahjong_round as rounds
import fashion_mahjong_score as score
import fashion_mahjong_watch as watch
import test_fashion_youyu_auto_session as session
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from native_items import NormalItem
from npc_protocol import build_npc_leave
from skill_protocol import response
from test_skill_books import use


class MahjongTests(unittest.TestCase):
    def test_table_seats_recheck_ground_and_share_native_membership(self):
        from fashion_mahjong_table import JOIN, JOIN_REQUEST, JOIN_RESULT, LEAVE, LEAVE_REQUEST, LEAVE_RESULT, LEFT, POSE, ROOT, roster
        from fashion_multi_interact import QUERY
        from native_role_store import save_roles
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        from test_fashion_panda_summons import request as placement

        f = session.YouyuAutoSessionTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        first = f.f.session.roles.roles[0]
        roles = [dict(first, actor_id=first['actor_id'] + i, level=130, name=f'雀牌测试{i}') for i in range(4)]
        viewer_role = dict(first, actor_id=first['actor_id'] + 4, level=130, name='雀牌观战')
        save_roles(f.f.root / 'offline_roles.json', [*roles, viewer_role])
        players = [f.fresh() for _ in roles]
        for role, player in zip(roles, players, strict=True):
            f.ready(player, role)
            player.c.fashion_summons.clock = player.c.active[0].entry_skills.clock = lambda: f.now
            f.sample(player)
            f.pump(player)
        owner, second, third, fourth = players
        actors = tuple(role['actor_id'] for role in roles)
        a, b, c, d = actors
        mall = owner.c.active[2]
        draft = copy.deepcopy(mall.store.state)
        draft.items = [NormalItem(20201035, 88, 1, 0, flags=1)]
        mall.store._commit(draft)
        mall._restore()
        learned = owner.c.handle_request(0x3e80, use(actor=a))
        self.assertTrue(any(packet[4:8] == bytes.fromhex('00000187') for packet in learned), learned)
        f.pump(owner, learned)
        self.assertIn(ROOT, owner.c.profile['_literal_book_skills'])

        def height(player, *, ok=True):
            query = next(v['payload'] for v in reversed(player.sent) if v['type'] == 'npc_height_query')
            points = [dict(point, ok=ok, wire_z=1500, physical_z=3000, z_factor=2) for point in query['points']]
            self.assertTrue(player.terrain.receive(dict(query, kind='npc_height_result', points=points)))
            return [(point['x'], point['y']) for point in points]

        self.assertFalse(owner.c.handle_request(0x172, placement(actor=a, spell=ROOT)))
        height(owner)
        f.pump(owner)
        query = next(v['payload'] for v in reversed(owner.sent) if v['type'] == 'fashion_placement_query')
        self.assertTrue(owner.terrain.receive(dict(query, kind='fashion_placement_result',
                                             known=True, cylinder_ok=True, summon_ok=None)))
        f.pump(owner)
        group = owner.c.fashion_summons.groups[ROOT]
        host = group['room'].host
        for player in players[1:]:
            self.assertIn(group['room_spawn'], f.pump(player))
            query = f.owned(player, QUERY, struct.pack('>Q', host))
            self.assertIn(group['room'].query_reply(), f.pump(player, player.c.handle_request(QUERY, query)))

        spells = tuple(JOIN)
        join_request = f.owned(owner, JOIN_REQUEST, struct.pack('>Q', host))
        denied = f.pump(owner, owner.c.handle_request(JOIN_REQUEST, join_request))
        self.assertEqual(int.from_bytes(denied[0][4:8], 'big'), JOIN_RESULT)
        self.assertLess(struct.unpack_from('>i', denied[0], 20)[0], 0)

        def start(player, spell, flow, *, queued=True):
            body = struct.pack('>IIHBffQB', spell, spell, flow, 3, 0., 0., host, 0)
            raw = f.owned(player, 0x172, body, flow=flow)
            packets = f.pump(player, player.c.handle_request(0x172, raw))
            if spell in JOIN and queued:
                job = player.c.fashion_summons.pending
                self.assertIsNotNone(job, (spell, [packet[4:8].hex() for packet in packets]))
                self.assertEqual(job['spell'], spell)
            return packets

        self.assertEqual(start(second, spells[0], 20), [])
        self.assertEqual(height(second, ok=False), [(10020, 20095)])
        self.assertTrue(any(packet[4:8] == bytes.fromhex('0000017d') for packet in f.pump(second)))
        self.assertFalse(any(group['room'].occupants()[1:5]))
        self.assertEqual(start(second, spells[0], 20), [])
        height(second)
        with patch.object(second.c.active[2].store, '_commit', side_effect=OSError('test seat save interrupted')):
            self.assertTrue(any(packet[4:8] == bytes.fromhex('0000017d') for packet in f.pump(second)))
        self.assertFalse(any(group['room'].occupants()[1:5]))
        self.assertEqual(start(owner, spells[0], 21), [])
        self.assertEqual(start(second, spells[0], 21), [])
        height(owner)
        height(second)
        out = f.pump(owner)
        self.assertIn(roster(group['room']), out)
        self.assertEqual(group['room'].occupants()[1], a)
        joined = f.pump(owner, owner.c.handle_request(JOIN_REQUEST, join_request))
        self.assertIn(roster(group['room']), joined)
        self.assertIn(struct.pack('>IIIQi', 24, JOIN_RESULT, JOIN_RESULT, host, 0), joined)
        raw = f.owned(owner, rounds.PREPARE, struct.pack('>i', 1))
        self.assertIn(rounds.reply(rounds.PREPARE, a, rounds.NOT_FULL),
                      f.pump(owner, owner.c.handle_request(rounds.PREPARE, raw)))
        self.assertTrue(any(packet[4:8] == bytes.fromhex('0000017d') for packet in f.pump(second)))
        self.assertIsNone(second.c.fashion_summons.mahjong_seat)
        f.sample(fourth, x=60000)
        self.assertIn(group['room'].close(), f.pump(fourth))
        f.sample(fourth)
        pose = owner.c.active[0].entry_skills.state['buffs'][str(a)][str(POSE)]
        self.assertIn(bytes.fromhex(pose['literal_native_add']), f.pump(fourth))

        for slot, player in enumerate(players[1:], 1):
            self.assertEqual(start(player, spells[slot], 22 + slot), [])
            self.assertEqual(height(player), [[(9925, 20000)], [(10020, 19905)], [(10115, 20000)]][slot-1])
            packets = f.pump(player)
            self.assertIn(roster(group['room']), packets)
        self.assertEqual(tuple(group['room'].occupants()[1:5]), actors)
        frame = roster(group['room'])
        self.assertIn(frame, f.pump(owner))
        cpu = CPU(frame[8:])
        self.assertEqual(cpu.run(0x3BCC0A0), (0, 132))
        for i, actor in enumerate(actors):
            self.assertEqual(cpu.read(OUTPUT + 12 + 20*i, 8), actor)
            self.assertEqual(cpu.read(OUTPUT + 20 + 20*i, 4), i)

        def send(player, mid, *fields):
            raw = f.owned(player, mid, struct.pack(f'>{len(fields)}i', *fields))
            return f.pump(player, player.c.handle_request(mid, raw))

        self.assertIn(rounds.prepare_deadline(), f.pump(second))
        self.assertEqual(group['mahjong_round'].phase, 'prepare')
        self.assertTrue(start(third, LEAVE, 60))
        self.assertNotIn('400999', third.c.active[0].entry_skills.state['buffs'][str(c)])
        self.assertEqual(group['room'].occupants()[3], 0)
        self.assertEqual(start(third, spells[2], 61), [])
        height(third)
        f.pump(third)
        self.assertEqual(group['room'].occupants()[3], c)
        self.assertIn(rounds.reply(rounds.PREPARE, a, 0, ready=True), send(owner, rounds.PREPARE, 1))
        self.assertFalse(group['mahjong_round'].hands)
        f.now += rounds.PREPARE_SECONDS
        f.pump(owner)
        self.assertFalse(group['mahjong_round'].ready)
        self.assertIsNone(group['mahjong_round'].deadline)
        for player in players:
            f.sample(player)
            f.pump(player)
        with patch.object(rounds, 'RANDOM', random.Random(106)):
            for player, actor in zip(players, actors, strict=True):
                if player is fourth:
                    with patch('fashion_mahjong_table.MAX_OUTBOX', 0), patch.object(rounds, 'RANDOM', random.Random(2345)):
                        denied = send(player, rounds.PREPARE, 1)
                    self.assertIn(rounds.reply(rounds.PREPARE, actor, rounds.BUSY), denied)
                    self.assertFalse(group['mahjong_round'].hands)
                ready = send(player, rounds.PREPARE, 1)
                self.assertIn(rounds.reply(rounds.PREPARE, actor, 0, ready=True), ready)
        starts = [f.pump(player) for player in players[:3]] + [ready]
        match = group['mahjong_round']
        self.assertEqual(match.phase, 'change')

        def body(packets, mid):
            single, = [p[12:] for p in packets if int.from_bytes(p[4:8], 'big') == mid]
            return single

        for i, actor in enumerate(actors):
            packets = starts[i]
            self.assertEqual(struct.unpack('>i', body(packets, rounds.BEGIN)), (match.banker,))
            hand_body = body(packets, rounds.DEALT)
            recipient, count = struct.unpack_from('>Qi', hand_body)
            self.assertEqual(recipient, actor)
            self.assertEqual(count, 14 if i == match.banker else 13)
            self.assertEqual(list(struct.unpack_from(f'>{count}i', hand_body, 12)), match.hands[actor])
        total = Counter(match.wall)
        prior = copy.deepcopy(match.hands)
        for hand in prior.values():
            total.update(hand)
        self.assertEqual(total, dict.fromkeys(rounds.TILES, 4))
        before = copy.deepcopy(match.choices)
        self.assertIn(rounds.reply(rounds.CHANGE, a, rounds.INVALID_CARD),
                      send(owner, rounds.CHANGE, 3, 999, 999, 999))
        self.assertEqual(group['mahjong_round'].choices, before)
        for player, actor in zip(players[:3], actors[:3], strict=True):
            suit = max(rounds.SUITS, key=lambda s: sum(card >> 4 == s for card in prior[actor]))
            cards = tuple(card for card in prior[actor] if card >> 4 == suit)[:3]
            self.assertEqual(struct.unpack('>5i', body(send(player, rounds.CHANGE, 3, *cards), rounds.CHANGE_RESULT)),
                             (0, 3, *cards))
        self.assertEqual(group['mahjong_round'].phase, 'change')
        f.now += rounds.CHANGE_SECONDS
        for player in players:
            f.sample(player)
        exchanges = [f.pump(player) for player in players]
        match = group['mahjong_round']
        self.assertEqual(match.phase, 'lack')
        for i, actor in enumerate(actors):
            self.assertEqual(struct.unpack('>7i', body(exchanges[i], rounds.CHANGED)),
                             (0, *match.choices[actor], *match.choices[actors[i - 1]]))
            self.assertEqual(Counter(match.hands[actor]),
                             Counter(prior[actor]) - Counter(match.choices[actor]) + Counter(match.choices[actors[i - 1]]))
        self.assertIn(rounds.reply(rounds.LACK, a, rounds.BAD_LACK), send(owner, rounds.LACK, 3))
        for i, player in enumerate(players[:3]):
            self.assertIn(rounds.reply(rounds.LACK, actors[i], 0), send(player, rounds.LACK, i))
        f.now += rounds.LACK_SECONDS
        for player in players:
            f.sample(player)
        turns = [f.pump(player) for player in players]
        match = group['mahjong_round']
        self.assertEqual(match.phase, 'play')
        for packets in turns:
            self.assertEqual(struct.unpack('>QiiQi', body(packets, rounds.TURN)),
                             (actors[match.banker], 1, rounds.NORMAL_TURN, 0, 0))
        self.assertEqual(match.current, a)
        viewer = f.fresh()
        f.ready(viewer, viewer_role)
        viewer.c.fashion_summons.clock = lambda: f.now
        f.sample(viewer)
        f.pump(viewer)
        viewer_id = viewer_role['actor_id']

        def watch_request(mid, target, first=viewer_id):
            raw = f.owned(viewer, mid, struct.pack('>QQ', first, target))
            return f.pump(viewer, viewer.c.handle_request(mid, raw))

        denied = watch_request(watch.WATCH, a)
        self.assertEqual(struct.unpack('>QQQiiii', body(denied, watch.SNAPSHOT)),
                         (host, viewer_id, a, 0, 0, 0, rounds.NOT_IN_ROOM))
        self.assertEqual(struct.unpack('>ii', body(send(owner, watch.ALLOW, 1), watch.ALLOWED)), (1, 0))
        forged = watch_request(watch.WATCH, a, first=b)
        self.assertEqual(struct.unpack('>QQQiiii', body(forged, watch.SNAPSHOT)),
                         (0, viewer_id, a, 0, 0, 0, rounds.NOT_IN_ROOM))
        observed = watch_request(watch.WATCH, a)
        snap = next(packet for packet in observed if int.from_bytes(packet[4:8], 'big') == watch.SNAPSHOT)
        cpu = CPU(snap[8:])
        self.assertEqual(cpu.run(0x3BCC0A0), (0, len(snap) - 8))
        self.assertEqual(struct.unpack_from('>QQQiii', snap, 12), (host, viewer_id, a, 4, 0, 53))
        for index, rid in enumerate(actors):
            pos = OUTPUT + 0x28 + 0x144 * index
            self.assertEqual(cpu.read(pos, 8), rid)
            self.assertEqual(cpu.read(pos + 48, 4), len(match.hands[rid]))
            faces = [cpu.read(pos + 56 + 4 * i, 4) for i in range(len(match.hands[rid]))]
            self.assertEqual(faces, match.hands[rid] if rid == a else [0] * len(faces))
        self.assertIn(rounds.reply(rounds.DISCARD, viewer_id, rounds.NOT_IN_ROOM), send(viewer, rounds.DISCARD, 4))

        enabled = send(owner, rounds.AUTO, 1)
        self.assertIn(rounds.reply(rounds.AUTO, a, 0), enabled)
        for packets in [enabled] + [f.pump(player) for player in players[1:]]:
            self.assertEqual(struct.unpack('>Qi', body(packets, rounds.AUTO_CHANGED)), (a, 1))
            notice = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == rounds.AUTO_CHANGED)
            self.assertEqual(CPU(notice[8:]).run(0x3BCC0A0), (0, len(notice) - 8))
        self.assertIn(rounds.reply(rounds.DISCARD, a, rounds.WRONG_PLAY_PHASE), send(owner, rounds.DISCARD, 4))
        with patch('fashion_mahjong_table.MAX_OUTBOX', 0):
            self.assertIn(rounds.reply(rounds.AUTO, a, rounds.BUSY), send(owner, rounds.AUTO, 0))
        self.assertEqual(group['mahjong_round'].automatic, {a})
        f.now += rounds.AUTO_SECONDS
        for player in players:
            f.sample(player)
        f.sample(viewer)
        cancelled = send(owner, rounds.AUTO, 0)
        self.assertEqual(struct.unpack('>i', body(cancelled, rounds.AUTO_RESULT)), (0,))
        self.assertEqual(struct.unpack('>QiiQi', body(cancelled, rounds.TURN)), (a, 1, rounds.NORMAL_TURN, 0, 0))
        for packets in [cancelled] + [f.pump(player) for player in players[1:]]:
            self.assertEqual(struct.unpack('>Qi', body(packets, rounds.AUTO_CHANGED)), (a, 0))
        match = group['mahjong_round']
        self.assertEqual((match.current, match.turn, match.discards[a], match.automatic), (a, 1, [], set()))

        self.assertIn(rounds.reply(rounds.DISCARD, b, rounds.NOT_YOUR_TURN), send(second, rounds.DISCARD, 1))
        self.assertIn(rounds.reply(rounds.DISCARD, a, rounds.INVALID_CARD), send(owner, rounds.DISCARD, 999))
        self.assertIn(rounds.reply(rounds.DISCARD, a, rounds.MUST_DISCARD_LACK), send(owner, rounds.DISCARD, 17))
        with patch('fashion_mahjong_table.MAX_OUTBOX', 0):
            self.assertIn(rounds.reply(rounds.DISCARD, a, rounds.BUSY), send(owner, rounds.DISCARD, 4))
            self.assertEqual(group['mahjong_round'].hands, match.hands)
            self.assertEqual(group['mahjong_round'].wall, match.wall)
        drawn = match.wall[-1]
        discarded = send(owner, rounds.DISCARD, 4)
        self.assertIn(rounds.reply(rounds.DISCARD, a, 0), discarded)
        draws = [discarded] + [f.pump(player) for player in players[1:]]
        for actor, packets in zip(actors, draws, strict=True):
            self.assertEqual(struct.unpack('>Qii', body(packets, rounds.DISCARDED)), (a, 1, 4))
            self.assertEqual(struct.unpack('>Qii', body(packets, rounds.DEALT)), (b, 1, drawn if actor == b else 0))
            self.assertEqual(struct.unpack('>QiiQi', body(packets, rounds.TURN)), (b, 2, rounds.NORMAL_TURN, 0, 0))
        watched = f.pump(viewer)
        self.assertEqual(struct.unpack('>Qii', body(watched, rounds.DEALT)), (b, 1, 0))
        self.assertEqual(struct.unpack('>Qii', body(watched, rounds.DISCARDED)), (a, 1, 4))

        discarded = send(second, rounds.DISCARD, 17)
        claims = [f.pump(owner), discarded, f.pump(third), f.pump(fourth)]
        for packets in claims:
            self.assertEqual(struct.unpack('>Qii', body(packets, rounds.DISCARDED)), (b, 2, 17))
        self.assertEqual(struct.unpack('>6Q11i', body(claims[0], rounds.ACTIONS)),
                         (*actors, 0, 0, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0))
        for packets in claims[1:]:
            self.assertNotIn(rounds.ACTIONS, (int.from_bytes(packet[4:8], 'big') for packet in packets))
        watched = f.pump(viewer)
        self.assertNotIn(rounds.ACTIONS, (int.from_bytes(packet[4:8], 'big') for packet in watched))
        self.assertIn(response(watch.LEFT, bytes(4)), watch_request(watch.LEAVE, viewer_id, first=host))
        self.assertIsNone(viewer.c.fashion_summons.mahjong_watch)
        watch_request(watch.WATCH, a)
        f.sample(viewer, x=60000)
        self.assertIn(response(watch.LEFT, bytes(4)), f.pump(viewer))
        f.sample(viewer)
        f.pump(viewer)
        watch_request(watch.WATCH, a)
        self.assertIn(rounds.reply(rounds.AUTO, a, 0), send(owner, rounds.AUTO, 1))
        self.assertIn(rounds.reply(rounds.AUTO, a, 0), send(owner, rounds.AUTO, 0))
        self.assertTrue(viewer.c.fashion_summons.mahjong_watch.updates)
        self.assertEqual(struct.unpack('>ii', body(send(owner, watch.ALLOW, 0), watch.ALLOWED)), (0, 0))
        for player in players[1:]:
            f.pump(player)
        closed_watch = f.pump(viewer)
        self.assertIn(response(watch.LEFT, bytes(4)), closed_watch)
        self.assertNotIn(rounds.AUTO_CHANGED, (int.from_bytes(packet[4:8], 'big') for packet in closed_watch))
        self.assertFalse(group['mahjong_watchers'])
        self.assertIn(rounds.reply(rounds.ACTION, b, rounds.NO_ACTION), send(second, rounds.ACTION, rounds.PENG, 0))
        self.assertIn(rounds.reply(rounds.ACTION, a, rounds.INVALID_ACTION), send(owner, rounds.ACTION, rounds.PENG, 6))
        claimed = send(owner, rounds.ACTION, rounds.PENG, 0)
        self.assertIn(rounds.reply(rounds.ACTION, a, 0), claimed)
        peng_turns = [claimed] + [f.pump(player) for player in players[1:]]
        for packets in peng_turns:
            self.assertEqual(struct.unpack('>QiiQi', body(packets, rounds.TURN)), (a, 3, rounds.PENG_TURN, b, 17))
            self.assertNotIn(rounds.DEALT, (int.from_bytes(packet[4:8], 'big') for packet in packets))
        self.assertIn(rounds.reply(rounds.ACTION, a, rounds.NO_ACTION), send(owner, rounds.ACTION, rounds.PENG, 0))
        match = group['mahjong_round']
        self.assertEqual(match.melds[a], [(17, 17, 17)])
        self.assertEqual(len(match.wall), 54)
        discarded = send(owner, rounds.DISCARD, 9)
        gang_claim = [discarded] + [f.pump(player) for player in players[1:]]
        self.assertEqual(struct.unpack('>6Q11i', body(gang_claim[1], rounds.ACTIONS)),
                         (*actors, 0, 0, 0, 7, 0, 0, 0, 0, 0, 0, 0, 0, 0))
        match = group['mahjong_round']
        with patch('fashion_mahjong_table.MAX_OUTBOX', 0):
            self.assertIn(rounds.reply(rounds.ACTION, b, rounds.BUSY), send(second, rounds.ACTION, rounds.OPEN_GANG, 0))
            self.assertIs(group['mahjong_round'], match)
        claimed = send(second, rounds.ACTION, rounds.OPEN_GANG, 0)
        self.assertIn(rounds.reply(rounds.ACTION, b, 0), claimed)
        ganged = [f.pump(owner), claimed, f.pump(third), f.pump(fourth)]
        for actor, packets in zip(actors, ganged, strict=True):
            self.assertEqual(struct.unpack('>QQii', body(packets, rounds.GANGED)), (b, a, rounds.OPEN_GANG, 9))
            self.assertEqual(struct.unpack('>Qii', body(packets, rounds.DEALT)),
                             (b, 1, match.wall[-1] if actor == b else 0))
            self.assertEqual(struct.unpack('>QiiQi', body(packets, rounds.TURN)), (b, 4, rounds.OPEN_GANG_TURN, a, 9))
        match = group['mahjong_round']
        self.assertEqual(match.discards[a], [4])
        self.assertEqual(match.melds[b], [(9,) * 4])
        self.assertEqual(len(match.wall), 53)
        self.assertEqual(match.scores, {a: -20, b: 40, c: -10, d: -10})
        total = Counter(match.wall)
        for actor in actors:
            total.update(match.hands[actor])
            total.update(match.discards[actor])
            for meld in match.melds[actor]:
                total.update(meld)
        self.assertEqual(total, dict.fromkeys(rounds.TILES, 4))

        for packets in (*starts, *exchanges, *turns, *draws, *claims, *peng_turns, *gang_claim, *ganged):
            for packet in packets:
                mid = int.from_bytes(packet[4:8], 'big')
                if mid in (rounds.BEGIN, rounds.DICE, rounds.DEALT, rounds.CHANGE_START, rounds.CHANGED,
                           rounds.LACK_START, rounds.LACKS, rounds.TURN, rounds.DISCARD_RESULT,
                           rounds.DISCARDED, rounds.ACTIONS, rounds.ACTION_RESULT, rounds.GANGED, rounds.POINTS):
                    self.assertEqual(CPU(packet[8:]).run(0x3BCC0A0), (0, len(packet) - 8), hex(mid))

        # 从剩余最后一个出牌回合检验四个会话的结算和再准备。
        self.assertIn(rounds.reply(rounds.AUTO, c, 0), send(third, rounds.AUTO, 1))
        for player in (owner, second, fourth):
            f.pump(player)
        match = group['mahjong_round']
        match.discards[d].extend(match.wall)
        match.wall.clear()
        with patch('fashion_mahjong_table.MAX_OUTBOX', 0):
            self.assertIn(rounds.reply(rounds.DISCARD, b, rounds.BUSY), send(second, rounds.DISCARD, 25))
            self.assertIs(group['mahjong_round'], match)
            self.assertEqual(match.scores, {a: -20, b: 40, c: -10, d: -10})
        self.assertIn(rounds.reply(rounds.AUTO, b, 0), send(second, rounds.AUTO, 1))
        for player in (owner, third, fourth):
            f.pump(player)
        match = group['mahjong_round']
        f.now += rounds.AUTO_SECONDS
        for player in players:
            f.sample(player)
        with patch('fashion_mahjong_table.MAX_OUTBOX', 0):
            self.assertNotIn(rounds.END, (int.from_bytes(packet[4:8], 'big') for packet in f.pump(second)))
            self.assertIs(group['mahjong_round'], match)
        ended = f.pump(second)
        self.assertEqual(struct.unpack('>Qii', body(ended, rounds.DISCARDED)), (b, 4, 25))
        settlement = [f.pump(owner), ended, f.pump(third), f.pump(fourth)]
        final = group['mahjong_round']
        self.assertEqual(final.phase, 'complete')
        self.assertFalse(final.automatic)
        self.assertEqual(sum(final.scores.values()), 0)
        for packets in settlement:
            automatic = [struct.unpack('>Qi', packet[12:]) for packet in packets
                         if int.from_bytes(packet[4:8], 'big') == rounds.AUTO_CHANGED]
            self.assertEqual(automatic, [(b, 0), (c, 0)])
            self.assertEqual(struct.unpack('>ii', body(packets, rounds.END)[:8]), (0, 4))
            end = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == rounds.END)
            self.assertEqual(CPU(end[8:]).run(0x3BCC0A0), (0, len(end) - 8))
            for actor, (rid, _, _, points) in zip(actors, struct.iter_unpack('>Qiii', end[20:]), strict=True):
                self.assertEqual((rid, points), (actor, final.scores[actor]))
        self.assertIn(rounds.reply(rounds.PREPARE, a, rounds.WRONG_PREPARE_PHASE), send(owner, rounds.PREPARE, 0))
        self.assertEqual(group['mahjong_round'].phase, final.phase)
        self.assertEqual(group['mahjong_round'].scores, final.scores)
        restarted = send(owner, rounds.PREPARE, 1)
        for packets in [restarted] + [f.pump(player) for player in players[1:]]:
            self.assertIn(roster(group['room']), packets)
            self.assertIn(rounds.prepare_deadline(), packets)
        next_game = group['mahjong_round']
        self.assertEqual((next_game.phase, next_game.ready, next_game.banker), ('prepare', {a}, final.banker))
        self.assertEqual((next_game.scores, next_game.transfers, next_game.hands), ({}, [], {}))
        with patch.object(rounds, 'RANDOM', random.Random(71)):
            for player, actor in zip(players[1:], actors[1:], strict=True):
                self.assertIn(rounds.reply(rounds.PREPARE, actor, 0, ready=True), send(player, rounds.PREPARE, 1))
        next_game = group['mahjong_round']
        self.assertEqual((next_game.phase, len(next_game.wall), len(next_game.hands[a])), ('change', 55, 14))
        self.assertFalse(next_game.scores)
        for player in players[:3]:
            f.pump(player)

        leave = f.owned(second, LEAVE_REQUEST, bytes(4))
        left = f.pump(second, second.c.handle_request(LEAVE_REQUEST, leave))
        self.assertIn(LEAVE_RESULT, (int.from_bytes(packet[4:8], 'big') for packet in left))
        self.assertEqual(group['room'].occupants()[2], 0)
        self.assertNotIn('mahjong_round', group)
        owner_left = f.pump(owner)
        self.assertIn(struct.pack('>IIIQi', 24, LEFT, LEFT, b, 1), owner_left)
        self.assertNotIn(str(POSE), second.c.active[0].entry_skills.state['buffs'][str(b)])
        penalty = second.c.active[0].entry_skills.state['buffs'][str(b)].get('400999')
        self.assertIsNotNone(penalty)
        penalty_added = build_buff_add(b, 400999, b, penalty['serial'], 120000)
        self.assertEqual(left.count(penalty_added), 1)
        self.assertNotIn(penalty_added, owner_left)
        self.assertEqual(penalty['until'], f.now + 120)
        duplicate = f.pump(second, second.c.handle_request(LEAVE_REQUEST, leave))
        self.assertNotIn(penalty_added, duplicate)

        f.now = penalty['until'] - .001
        f.sample(second)
        blocked = start(second, spells[1], 29, queued=False)
        self.assertTrue(any(packet[4:8] == bytes.fromhex('0000017d') for packet in blocked))
        self.assertIsNone(second.c.fashion_summons.pending)
        self.assertEqual(group['room'].occupants()[2], 0)
        f.now = penalty['until']
        f.sample(second)
        self.assertIn(build_buff_remove(b, 400999, penalty['serial']), f.pump(second))
        self.assertEqual(start(second, spells[1], 29), [])
        height(second)
        seat_packets = f.pump(second)
        self.assertEqual(group['room'].occupants()[2], b)
        self.assertIn(roster(group['room']), seat_packets)

        with patch.object(rounds, 'RANDOM', random.Random(87)):
            for player, actor in zip(players, actors, strict=True):
                f.sample(player)
                self.assertIn(rounds.reply(rounds.PREPARE, actor, 0, ready=True), send(player, rounds.PREPARE, 1))
        for seconds in (rounds.CHANGE_SECONDS, rounds.LACK_SECONDS):
            f.now += seconds
            for player in players:
                f.sample(player)
            f.pump(owner)
        # 按正常出牌入口结算最后一手，用四张不同的剩余牌跳过前面的轮次。
        terminal = group['mahjong_round']
        terminal.phase, terminal.current, terminal.drawn = 'play', a, 1
        terminal.hands = {actor: [i] for i, actor in enumerate(actors, 1)}
        terminal.lacks = dict.fromkeys(actors, 1)
        terminal.wall.clear()
        self.assertIn(rounds.END, (int.from_bytes(packet[4:8], 'big') for packet in send(owner, rounds.DISCARD, 1)))
        self.assertEqual(group['mahjong_round'].phase, 'complete')
        from fashion_mahjong_table import _publish_round
        import achievement_protocol as achievement_wire
        from native_purchase_store import PurchaseStore

        previous = rounds.Round(actors, None, phase='play')
        previous.hands = {actor: [index] for index, actor in enumerate(actors, 1)}
        previous.melds = {actor: [] for actor in actors}
        previous.lacks = dict.fromkeys(actors, 1)
        previous.discards = {actor: [] for actor in actors}
        previous.winning_cards = {actor: [] for actor in actors}
        counters_before = {
            actor: player.c.active[2].store.state.achievements.get('counters', {}).copy()
            for actor, player in zip(actors, players, strict=True)
        }
        group['mahjong_round'] = previous
        draft = copy.deepcopy(previous)
        out = {actor: [] for actor in actors}
        draft.win(out, f.now, (a,), (hu.PURE_SINGLE_WAIT,), a, 1, rounds.SELF_DRAW)
        self.assertEqual(draft.pure_wait_wins, [a])
        with owner.c.team.registry.lock:
            _publish_round(owner.c.team, owner.c.fashion_summons.mahjong_seat, draft, out)
        for actor, player in zip(actors, players, strict=True):
            store = player.c.active[2].store
            saved = PurchaseStore(store.path, actor, store.policies).state.achievements['counters']
            win_count = counters_before[actor].get('6741', 0) + int(actor == a)
            game_count = counters_before[actor].get('6740', 0) + 1
            self.assertEqual(saved.get('6741', 0), win_count)
            self.assertEqual(saved['6740'], game_count)
            sync = player.c.achievements.sync(force=True)
            self.assertIn(achievement_wire.build_requirement_value(6740, game_count), sync)
            if win_count:
                self.assertIn(achievement_wire.build_requirement_value(6741, win_count), sync)
        duplicate = copy.deepcopy(draft)
        with owner.c.team.registry.lock:
            _publish_round(owner.c.team, owner.c.fashion_summons.mahjong_seat, duplicate,
                           {actor: [] for actor in actors})
        for actor, player in zip(actors, players, strict=True):
            saved = PurchaseStore(player.c.active[2].store.path, actor,
                                  player.c.active[2].store.policies).state.achievements['counters']
            self.assertEqual(saved.get('6741', 0), counters_before[actor].get('6741', 0) + int(actor == a))
            self.assertEqual(saved['6740'], counters_before[actor].get('6740', 0) + 1)
        self.assertTrue(start(third, LEAVE, 28))
        self.assertEqual(group['room'].occupants()[3], 0)
        self.assertNotIn('400999', third.c.active[0].entry_skills.state['buffs'][str(c)])
        self.assertIn(LEAVE_RESULT, (int.from_bytes(packet[4:8], 'big') for packet in start(second, LEAVE, 30)))
        self.assertNotIn('400999', second.c.active[0].entry_skills.state['buffs'][str(b)])
        fourth_pose = fourth.c.active[0].entry_skills.state['buffs'][str(d)][str(POSE)]
        f.now = group['until']
        closed = f.pump(owner)
        self.assertIn(group['room'].close(), closed)
        self.assertIn(build_buff_remove(d, POSE, fourth_pose['serial']), closed)
        fourth_closed = f.pump(fourth)
        self.assertIn(LEAVE_RESULT, (int.from_bytes(packet[4:8], 'big') for packet in fourth_closed))
        self.assertFalse(any(p[4:8] == bytes.fromhex('00000161') and p[24:28] == struct.pack('>I', 400999)
                             for p in fourth_closed))
        self.assertFalse(any(group['room'].occupants()[1:5]))

    def test_round_honors_explicit_last_choice_and_duplicate_submissions(self):
        players = (11, 12, 13, 14)
        game = rounds.Round(players, 130)
        ready = struct.pack('>i', 1)
        with patch.object(rounds, 'RANDOM', random.Random(1234)):
            for actor in players:
                game.update(rounds.PREPARE, actor, ready, 101)
        self.assertEqual(game.phase, 'change')
        for actor in players:
            cards = game.hands[actor]
            suit = max(rounds.SUITS, key=lambda s: sum(card >> 4 == s for card in cards))
            chosen = [card for card in cards if card >> 4 == suit][:3]
            body = struct.pack('>4i', 3, *chosen)
            out = game.update(rounds.CHANGE, actor, body, 102)
            self.assertIn(rounds.reply(rounds.CHANGE, actor, rounds.CHANGE_DONE),
                          game.update(rounds.CHANGE, actor, body, 102)[actor])
        self.assertEqual(game.phase, 'lack')
        self.assertTrue(all(any(int.from_bytes(packet[4:8], 'big') == rounds.CHANGED for packet in out[actor])
                            for actor in players))
        for actor in players:
            out = game.update(rounds.LACK, actor, bytes(4), 103)
            self.assertIn(rounds.reply(rounds.LACK, actor, rounds.LACK_DONE),
                          game.update(rounds.LACK, actor, struct.pack('>i', 1), 103)[actor])
        self.assertEqual(game.lacks, dict.fromkeys(players, 0))
        self.assertEqual(game.phase, 'play')
        self.assertTrue(all(any(int.from_bytes(packet[4:8], 'big') == rounds.TURN for packet in out[actor])
                            for actor in players))

    def test_discard_and_claim_timeout_continue_in_seat_order(self):
        players = (11, 12, 13, 14)
        game = rounds.Round(players, 100, phase='lack', banker=3, wall=[17, 18, 19, 20],
                            hands={11: [17], 12: [5, 5, 6], 13: [2], 14: [5, 17]},
                            lacks={11: 1, 12: 1, 13: 1, 14: 0})
        game.advance(100)
        game.advance(120)
        self.assertEqual(game.discards[14], [5])
        self.assertEqual(game.hands[14], [17])
        self.assertEqual(game.claims, {12: {rounds.PENG}})
        self.assertEqual(game.wall, [17, 18, 19, 20])
        self.assertFalse(any(game.advance(139).values()))
        game.advance(140)
        self.assertEqual((game.current, game.turn, game.claims), (11, 2, {}))
        self.assertEqual(game.hands[11], [17, 20])
        for now, actor in zip((160, 180, 200), (12, 13, 14), strict=True):
            game.advance(now)
            self.assertEqual(game.current, actor)
        self.assertFalse(game.wall)
        game.advance(220)
        self.assertEqual(game.phase, 'complete')
        self.assertIsNone(game.deadline)

    def test_pass_draws_once_for_the_next_seat(self):
        game = rounds.Round((11, 12, 13, 14), 100, phase='lack', wall=[25],
                            hands={11: [5], 12: [6], 13: [5], 14: [5, 5]},
                            lacks={11: 1, 12: 1, 13: 0, 14: 1})
        game.advance(100)
        game.update(rounds.DISCARD, 11, struct.pack('>i', 5), 101)
        self.assertEqual(game.claims, {14: {rounds.PENG}})
        out = game.update(rounds.ACTION, 14, struct.pack('>ii', rounds.PASS, 0), 102)
        self.assertIn(rounds.reply(rounds.ACTION, 14, 0), out[14])
        self.assertEqual((game.current, game.turn), (12, 2))
        self.assertEqual(game.discards[11], [5])
        self.assertEqual(game.hands[12], [6, 25])
        self.assertFalse(game.wall)

    def start(self):
        fixture = session.YouyuAutoSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        player = fixture.fresh()
        fixture.ready(player)
        return fixture, player, self.learn(fixture, player)

    def learn(self, fixture, player):
        c = player.c
        actor = c.role['actor_id']
        mall = c.world_mobs.mall
        owned = copy.deepcopy(mall.store.state)
        owned.items = [NormalItem(2020115, 88, 1, 0, flags=1)]
        mall.store._commit(owned)
        mall._restore()
        entry = c.active[0].entry_skills
        entry.clock = c.fashion_summons.clock = c.world_mobs.clock = lambda: fixture.now
        fixture.sample(player)
        learned = c.handle_request(0x3e80, use(actor=actor))
        self.assertTrue(any(packet[4:8] == bytes.fromhex('00000187') for packet in learned))
        fixture.pump(player, learned)
        fixture.pump(player)
        return actor

    @staticmethod
    def cast(fixture, player, spell, flow, selected=0, *, x=10000):
        fixture.sample(player, x=x)
        body = struct.pack('>IIHBffQB', spell, spell, flow, 3, 0., 0., selected, 0)
        request = fixture.owned(player, 0x172, body, flow=flow)
        initial = player.c.handle_request(0x172, request)
        return fixture.pump(player, initial) + fixture.pump(player)

    def test_learn_reveal_and_collect_current_tile(self):
        f, p, actor = self.start()
        entry = p.c.active[0].entry_skills
        summons = p.c.fashion_summons
        store = p.c.active[2].store
        self.assertFalse(entry.handles(mahjong.REVEAL))
        unopened = self.cast(f, p, mahjong.REVEAL, 1)
        self.assertTrue(any(packet[4:8] == bytes.fromhex('0000017d') for packet in unopened))
        opened = self.cast(f, p, mahjong.ROOT, 2)
        pose = entry.state['buffs'][str(actor)][str(mahjong.POSE)]
        self.assertIn(build_buff_add(actor, mahjong.POSE, actor, pose['serial'], 0,
                                     statuses=((59, 1),), run_forever=True), opened)
        for action in (*mahjong.ACTIONS, 20200814):
            self.assertIn(build_skill_change(action, forget=False, source_type=1), opened)
        rng = entry.cosmetic_rng.getstate()
        with patch.object(store, '_commit', side_effect=OSError('test failed write')):
            failed = self.cast(f, p, mahjong.REVEAL, 3)
        self.assertTrue(any(packet[4:8] == bytes.fromhex('0000017d') for packet in failed))
        self.assertEqual(entry.cosmetic_rng.getstate(), rng)
        self.assertNotIn(mahjong.REVEAL, summons.groups)
        revealed = self.cast(f, p, mahjong.REVEAL, 3)
        group = summons.groups[mahjong.REVEAL]
        tile, = group['actors']
        self.assertIn(build_buff_add(tile, group['tile_birth'], tile, 1, 8000), revealed)
        self.assertNotEqual(entry.cosmetic_rng.getstate(), rng)
        wrong = self.cast(f, p, mahjong.COLLECT, 4, selected=tile + 1)
        self.assertTrue(any(packet[4:8] == bytes.fromhex('0000017d') for packet in wrong))
        self.assertIs(summons.groups[mahjong.REVEAL], group)
        collected = self.cast(f, p, mahjong.COLLECT, 4, selected=tile)
        self.assertIn(build_buff_remove(actor, mahjong.POSE, pose['serial']), collected)
        effect, = [packet for packet in collected if packet[4:8] == bytes.fromhex('00000161')]
        result = struct.unpack_from('>I', effect, 24)[0]
        self.assertIn(result, (401592, 401621, 401622, 401623, 401624))
        self.assertIn(build_buff_add(tile, result, actor, entry.serial, 2000, statuses=((59, 1),)), collected)
        self.assertEqual(group['until'], f.now + 2)
        self.assertTrue(group['collected'])
        self.assertFalse(entry.handles(mahjong.COLLECT))
        f.now += 2.1
        closed = f.pump(p)
        self.assertIn(build_buff_remove(tile, result, entry.serial), closed)
        self.assertIn(build_npc_leave(tile), closed)
        self.assertNotIn(mahjong.REVEAL, summons.groups)

        self.cast(f, p, mahjong.ROOT, 5)
        self.assertTrue(entry.handles(mahjong.REVEAL), entry.last_result)
        self.cast(f, p, mahjong.REVEAL, 6)
        expired_tile, = summons.groups[mahjong.REVEAL]['actors']
        f.now += 8.1
        self.assertIn(build_npc_leave(expired_tile), f.pump(p))
        self.assertTrue(entry.handles(mahjong.REVEAL))
        self.cast(f, p, mahjong.REVEAL, 7)
        active_tile, = summons.groups[mahjong.REVEAL]['actors']
        exited = self.cast(f, p, 20200814, 8)
        self.assertIn(build_npc_leave(active_tile), exited)
        for action in (*mahjong.ACTIONS, 20200814):
            self.assertIn(build_skill_change(action, forget=True, source_type=1), exited)
        self.assertFalse(entry.handles(mahjong.REVEAL))

    def test_nearby_character_collects_a_revealed_tile_once_and_both_see_the_effect(self):
        f, host, owner = self.start()
        role = f.f.create(0)
        guest = f.fresh()
        f.ready(guest, role)
        collector = self.learn(f, guest)
        owner_entry = host.c.active[0].entry_skills
        guest_entry = guest.c.active[0].entry_skills
        self.cast(f, host, mahjong.ROOT, 1)
        self.cast(f, guest, mahjong.ROOT, 1)
        self.cast(f, host, mahjong.REVEAL, 2)
        group = host.c.fashion_summons.groups[mahjong.REVEAL]
        tile, = group['actors']
        f.sample(guest, x=10301)
        visible = f.pump(guest)
        self.assertIn(group['tile_spawn'], visible)
        self.assertIn(build_buff_add(tile, group['tile_birth'], tile, 1, 8000), visible)
        error = bytes.fromhex('0000017d')
        self.assertTrue(any(p[4:8] == error for p in self.cast(f, guest, mahjong.COLLECT, 2, tile, x=10301)))
        self.assertTrue(guest_entry.handles(mahjong.COLLECT))
        with patch.object(guest.c.active[2].store, '_commit', side_effect=OSError('test failed cross-owner write')):
            failed = self.cast(f, guest, mahjong.COLLECT, 2, tile, x=10300)
        self.assertTrue(any(p[4:8] == error for p in failed))
        self.assertFalse(group.get('collected'))
        self.assertTrue(guest_entry.handles(mahjong.COLLECT))
        self.assertFalse(any(p[4:8] == bytes.fromhex('00000161') for p in f.pump(host)))

        collected = self.cast(f, guest, mahjong.COLLECT, 2, tile, x=10300)
        bid, source, serial, statuses = group['tile_effect']
        self.assertEqual(source, collector)
        effect = build_buff_add(tile, bid, collector, serial, 2000, statuses=statuses)
        self.assertIn(effect, collected)
        self.assertIn(effect, f.pump(host))
        self.assertFalse(guest_entry.handles(mahjong.COLLECT))
        self.assertIn(str(mahjong.POSE), owner_entry.state['buffs'][str(owner)])
        twice = self.cast(f, host, mahjong.COLLECT, 3, tile)
        self.assertTrue(any(p[4:8] == error for p in twice))
        self.assertTrue(owner_entry.handles(mahjong.COLLECT))

        f.now += 1.
        role = f.f.create(1)
        observer = f.fresh()
        f.ready(observer, role)
        f.sample(observer)
        late = f.pump(observer)
        self.assertIn(group['tile_spawn'], late)
        self.assertIn(build_buff_add(tile, bid, collector, serial, 1000, statuses=statuses), late)
        self.assertNotIn(effect, late)

        f.now += 1.1
        for player in (guest, observer, host):
            closed = f.pump(player)
            self.assertEqual(closed.count(build_npc_leave(tile)), 1)
            self.assertIn(build_buff_remove(tile, bid, serial), closed)
        self.assertNotIn(tile, f.registry.mahjong_tiles.tiles)

    def test_revealed_tile_withdraws_when_its_owner_transfers(self):
        from native_travel_catalog import route

        f, host, _ = self.start()
        role = f.f.create(0)
        guest = f.fresh()
        f.ready(guest, role)
        self.learn(f, guest)
        self.cast(f, host, mahjong.ROOT, 1)
        self.cast(f, guest, mahjong.ROOT, 1)
        self.cast(f, host, mahjong.REVEAL, 2)
        group = host.c.fashion_summons.groups[mahjong.REVEAL]
        tile, = group['actors']
        self.assertIn(group['tile_spawn'], f.pump(guest))
        host.c.transfer_scene(route(39)['location'], prepare=False)
        rejected = self.cast(f, guest, mahjong.COLLECT, 2, tile)
        self.assertIn(build_npc_leave(tile), rejected)
        self.assertTrue(any(p[4:8] == bytes.fromhex('0000017d') for p in rejected))
        self.assertTrue(guest.c.active[0].entry_skills.handles(mahjong.COLLECT))
        self.assertNotIn(tile, f.registry.mahjong_tiles.tiles)

    def test_tile_queued_for_a_nearby_character_is_dropped_if_owner_transfers(self):
        from native_travel_catalog import route

        f, host, _ = self.start()
        role = f.f.create(0)
        guest = f.fresh()
        f.ready(guest, role)
        f.sample(guest)
        f.pump(guest)
        self.cast(f, host, mahjong.ROOT, 1)
        self.cast(f, host, mahjong.REVEAL, 2)
        group = host.c.fashion_summons.groups[mahjong.REVEAL]
        tile, = group['actors']
        f.sample(guest)
        queued = list(guest.c.iter_replies())
        spawn = group['tile_spawn']
        self.assertTrue(spawn in queued, [p[4:8].hex() for p in queued])
        host.c.transfer_scene(route(39)['location'], prepare=False)
        sent = f.pump(guest, queued)
        self.assertTrue(spawn not in sent)
        self.assertFalse(any(p[4:8] == bytes.fromhex('00000161') and int.from_bytes(p[12:20], 'big') == tile for p in sent))
        self.assertNotIn(build_npc_leave(tile), f.pump(guest))

    def test_all_original_spawn_intervals_for_three_models(self):
        from literal_skill_books import material
        from types import SimpleNamespace
        row = material()['rows'][mahjong.REVEAL]
        for gender, template, buffs in ((0, 20186101, (401591, 401617, 401618, 401619, 401620)),
                                        (1, 20186102, tuple(range(401625, 401630))),
                                        (2, 20186103, tuple(range(401630, 401635)))):
            entry = SimpleNamespace(profile={'_role_gender': gender}, cosmetic_rng=random.Random(0))
            for endpoints, buff in zip(((0, 5), (6, 10), (11, 25), (26, 55), (56, 99)), buffs, strict=True):
                for value in endpoints:
                    with self.subTest(gender=gender, value=value), patch('random.Random.randint', return_value=value):
                        data, birth, _ = mahjong.prepare_reveal(entry, row)
                        self.assertEqual((data['parents'], data['lease_ms'], birth), ((template,), 8000, buff))


class MahjongPlayTests(unittest.TestCase):
    players = (11, 12, 13, 14)

    def begin(self, hands, wall):
        game = rounds.Round(self.players, 100, phase='lack', hands=hands, wall=wall,
                            lacks=dict.fromkeys(self.players, 1))
        return game, game.advance(100)

    def action(self, game, actor, action, card=0, now=102):
        return game.update(rounds.ACTION, actor, struct.pack('>ii', action, card), now)

    def discard(self, game, actor, card, now):
        out = game.update(rounds.DISCARD, actor, struct.pack('>i', card), now)
        self.assertIn(rounds.reply(rounds.DISCARD, actor, 0), out[actor])
        return out

    def body(self, packets, mid, fmt):
        from static.mall.emulate_empty_actor import CPU
        packet, = [packet for packet in packets if int.from_bytes(packet[4:8], 'big') == mid]
        self.assertEqual(CPU(packet[8:]).run(0x3BCC0A0), (0, len(packet) - 8))
        return struct.unpack(fmt, packet[12:])

    def assert_gang(self, out, actor, source, action, card, turn, drawn):
        self.assertIn(rounds.reply(rounds.ACTION, actor, 0), out[actor])
        concealed = action == rounds.CONCEALED_GANG
        for player, packets in out.items():
            self.assertEqual(self.body(packets, rounds.GANGED, '>QQii'),
                             (actor, source, action, 0 if concealed and player != actor else card))
            self.assertEqual(self.body(packets, rounds.DEALT, '>Qii'), (actor, 1, drawn if player == actor else 0))
            self.assertEqual(self.body(packets, rounds.TURN, '>QiiQi'),
                             (actor, turn, rounds.GANG_TURNS[action], source, 0 if concealed else card))
            mids = [mid for packet in packets if (mid := int.from_bytes(packet[4:8], 'big')) != rounds.POINTS]
            self.assertEqual(mids[-3:], [rounds.GANGED, rounds.DEALT, rounds.TURN])

    def test_open_gang_uses_discard_and_replacement_draw(self):
        game, _ = self.begin({11: [5, 6], 12: [2], 13: [5, 5, 5, 3], 14: [4]}, [23, 24])
        out = self.discard(game, 11, 5, 101)
        self.assertEqual(self.body(out[13], rounds.ACTIONS, '>6Q11i'),
                         (*self.players, 0, 0, 0, 0, 7, 0, 0, 0, 0, 0, 0, 0, 0))
        denied = self.action(game, 12, rounds.OPEN_GANG)
        self.assertIn(rounds.reply(rounds.ACTION, 12, rounds.NO_ACTION), denied[12])
        denied = self.action(game, 13, rounds.OPEN_GANG, 5)
        self.assertIn(rounds.reply(rounds.ACTION, 13, rounds.INVALID_ACTION), denied[13])
        self.assertEqual(game.discards[11], [5])
        self.assert_gang(self.action(game, 13, rounds.OPEN_GANG), 13, 11, rounds.OPEN_GANG, 5, 2, 24)
        self.assertEqual(game.discards[11], [])
        self.assertEqual(game.melds[13], [(5,) * 4])
        self.assertEqual(game.hands[13], [3, 24])
        self.assertEqual(game.scores, {11: -20, 12: -10, 13: 40, 14: -10})
        repeat = self.action(game, 13, rounds.OPEN_GANG)
        self.assertIn(rounds.reply(rounds.ACTION, 13, rounds.NO_ACTION), repeat[13])
        self.assertEqual(game.wall, [23])

    def test_concealed_gang_hides_tile_and_respects_lack(self):
        game, out = self.begin({11: [1] * 4 + [17] * 4 + [3], 12: [2], 13: [4], 14: [5]}, [7, 8])
        self.assertEqual(self.body(out[11], rounds.ACTIONS, '>6Q11i'),
                         (*self.players, 0, 0, 33, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1))
        self.assertFalse(any(packet[4:8] == struct.pack('>I', rounds.ACTIONS)
                             for actor in (12, 13, 14) for packet in out[actor]))
        denied = self.action(game, 11, rounds.CONCEALED_GANG, 17)
        self.assertIn(rounds.reply(rounds.ACTION, 11, rounds.INVALID_ACTION), denied[11])
        denied = self.action(game, 11, rounds.ADD_GANG, 1)
        self.assertIn(rounds.reply(rounds.ACTION, 11, rounds.INVALID_ACTION), denied[11])
        self.assert_gang(self.action(game, 11, rounds.CONCEALED_GANG, 1), 11, 11, rounds.CONCEALED_GANG, 1, 2, 8)
        self.assertEqual(game.melds[11], [(1,) * 4])
        self.assertEqual(game.hands[11], [17] * 4 + [3, 8])
        self.assertEqual(game.scores, {11: 60, 12: -20, 13: -20, 14: -20})
        self.assertEqual(game.wall, [7])

    def test_add_gang_upgrades_the_existing_peng_after_draw(self):
        game, _ = self.begin({11: [5, 2], 12: [5, 5, 6, 7], 13: [3], 14: [4]}, [23, 5, 19, 18, 17])
        self.discard(game, 11, 5, 101)
        self.assertIn(rounds.reply(rounds.ACTION, 12, 0), self.action(game, 12, rounds.PENG)[12])
        for actor, card in ((12, 6), (13, 17), (14, 18), (11, 19)):
            out = self.discard(game, actor, card, 104)
        self.assertEqual(self.body(out[12], rounds.ACTIONS, '>6Q11i'),
                         (*self.players, 0, 0, 0, 17, 0, 0, 0, 0, 5, 0, 0, 0, 1))
        self.assertEqual(game.melds[12], [(5,) * 3])
        self.assert_gang(self.action(game, 12, rounds.ADD_GANG, 5, now=105), 12, 12, rounds.ADD_GANG, 5, 7, 23)
        self.assertEqual(game.melds[12], [(5,) * 4])
        self.assertEqual(game.hands[12], [7, 23])
        self.assertEqual(game.scores, {11: -10, 12: 30, 13: -10, 14: -10})
        self.assertFalse(game.wall)

    def test_passing_or_timing_out_gang_keeps_the_turn(self):
        for expired in (False, True):
            with self.subTest(expired=expired):
                game, _ = self.begin({11: [1] * 4 + [8], 12: [2], 13: [3], 14: [4]}, [7, 9])
                if expired:
                    out = game.advance(100 + rounds.CLAIM_SECONDS)
                else:
                    out = self.action(game, 11, rounds.PASS)
                    self.assertIn(rounds.reply(rounds.ACTION, 11, 0), out[11])
                self.assertEqual(self.body(out[11], rounds.TURN, '>QiiQi'), (11, 1, rounds.NORMAL_TURN, 0, 0))
                self.assertFalse(any(out[actor] for actor in (12, 13, 14)))
                self.assertEqual(game.wall, [7, 9])
                self.assertEqual(game.hands[11], [1] * 4 + [8])
                self.discard(game, 11, 8, 121)
                self.assertEqual((game.current, game.turn), (12, 2))

    def test_empty_wall_disallows_gang_before_taking_tiles(self):
        game, _ = self.begin({11: [5, 6], 12: [5, 5, 5], 13: [3], 14: [4]}, [])
        out = self.discard(game, 11, 5, 101)
        self.assertEqual(self.body(out[12], rounds.ACTIONS, '>6Q11i'),
                         (*self.players, 0, 0, 0, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0))
        denied = self.action(game, 12, rounds.OPEN_GANG)
        self.assertIn(rounds.reply(rounds.ACTION, 12, rounds.INVALID_ACTION), denied[12])
        self.assertEqual(game.hands[12], [5, 5, 5])
        self.assertEqual(game.discards[11], [5])

    def assert_win(self, out, winners, source, card, kind):
        fmt = '>i' + 'Qiii' * len(winners) + 'iQi'
        for packets in out.values():
            fields = tuple(value for actor, pattern in winners for value in (actor, score.CARD_TYPES[pattern], kind, 0))
            self.assertEqual(self.body(packets, rounds.WON, fmt), (len(winners), *fields, 0, source, card))

    def test_self_win_keeps_waits_and_can_win_again(self):
        frozen = [1, 2, 3, 4, 5, 6, 7, 8, 9, 33, 34, 35, 37]
        game, out = self.begin({11: [*frozen, 37], 12: [2], 13: [3], 14: [4]}, [17, 37, 18, 19, 20])
        self.assertEqual(self.body(out[11], rounds.ACTIONS, '>6Q11i'),
                         (*self.players, 0, 0, 9, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0))
        out = self.action(game, 11, rounds.HU)
        self.assert_win(out, ((11, hu.PING_HU),), 11, 37, rounds.HEAVENLY_DRAW)
        self.assertEqual(game.hands[11], frozen)
        self.assertEqual(game.win_tiles, [37])
        for actor, card in ((12, 20), (13, 19), (14, 18)):
            self.discard(game, actor, card, 104)
        self.assertEqual((game.current, game.phase), (11, 'auto_play'))
        out = game.advance(104)
        self.assert_win(out, ((11, hu.PING_HU),), 11, 37, rounds.SELF_DRAW)
        self.assertEqual(game.win_tiles, [37, 37])
        self.assertEqual(game.hands[11], frozen)
        self.assertEqual((game.current, game.won), (12, {11}))
        self.assertEqual(game.scores, {11: 1980, 12: -660, 13: -660, 14: -660})
        out = self.discard(game, 12, 17, 105)
        end = self.body(out[11], rounds.END, '>ii' + 'Qiii' * 4)
        self.assertEqual(end[:6], (0, 4, 11, rounds.HEAVENLY_DRAW, 2, game.scores[11]))

    def test_discard_two_winners_take_precedence_over_peng(self):
        waiting_c = [3, 4, 7, 8, 9, 33, 34, 35, 36, 37, 38, 41, 41]
        waiting_d = [1, 2, 3, 6, 7, 33, 33, 36, 37, 38, 39, 40, 41]
        game, _ = self.begin({11: [5, 8], 12: [5, 5, 6], 13: waiting_c, 14: waiting_d}, [17, 18])
        self.discard(game, 11, 5, 101)
        self.assertEqual(game.claims, {12: {rounds.PENG}, 13: {rounds.HU}, 14: {rounds.HU}})
        out = self.action(game, 12, rounds.PENG)
        self.assertEqual(out[12], [rounds.reply(rounds.ACTION, 12, 0)])
        out = self.action(game, 14, rounds.HU)
        self.assertEqual(out[14], [rounds.reply(rounds.ACTION, 14, 0)])
        repeat = self.action(game, 14, rounds.HU)
        self.assertEqual(repeat[14], [rounds.reply(rounds.ACTION, 14, rounds.NO_ACTION)])
        out = self.action(game, 13, rounds.HU)
        self.assert_win(out, ((13, hu.PING_HU), (14, hu.PING_HU)), 11, 5, rounds.FROM_DISCARD)
        self.assertEqual(game.discards[11], [])
        self.assertEqual(game.win_tiles, [5])
        self.assertEqual(game.won, {13, 14})
        self.assertFalse(game.melds[12])
        self.assertEqual(game.hands[12], [5, 5, 6, 18])
        self.assertEqual(game.scores, {11: -20, 13: 10, 14: 10})

    def test_rob_add_gang_keeps_the_original_peng(self):
        for rob in (False, True):
            with self.subTest(rob=rob):
                waiting = [3, 4, 7, 8, 9, 33, 34, 35, 36, 37, 38, 41, 41]
                game, _ = self.begin({11: [5, 2], 12: [5, 5, 6, 7], 13: waiting, 14: [8]}, [23, 5, 19, 18, 17])
                self.discard(game, 11, 5, 101)
                self.action(game, 13, rounds.PASS)
                self.action(game, 12, rounds.PENG)
                for actor, card in ((12, 6), (13, 17), (14, 18), (11, 19)):
                    self.discard(game, actor, card, 104)
                out = self.action(game, 12, rounds.ADD_GANG, 5, now=105)
                self.assertEqual(game.claims, {13: {rounds.HU}})
                self.assertEqual(out[12], [rounds.reply(rounds.ACTION, 12, 0)])
                self.assertEqual(game.melds[12], [(5,) * 3])
                self.assertEqual(game.wall, [23])
                if rob:
                    out = self.action(game, 13, rounds.HU, now=106)
                    self.assert_win(out, ((13, hu.PING_HU),), 12, 5, rounds.ROB_GANG)
                    self.assertEqual(game.melds[12], [(5,) * 3])
                    self.assertEqual(game.hands[12], [7])
                    self.assertEqual(game.win_tiles, [5])
                    self.assertEqual((game.current, game.phase), (13, 'auto_play'))
                    self.assertEqual(game.scores, {12: -10, 13: 10})
                else:
                    out = game.advance(105 + rounds.CLAIM_SECONDS)
                    self.assertEqual(self.body(out[12], rounds.GANGED, '>QQii'), (12, 12, rounds.ADD_GANG, 5))
                    self.assertEqual(game.melds[12], [(5,) * 4])
                    self.assertEqual(game.hands[12], [7, 23])
                self.assertFalse(game.wall)

    def test_winner_can_gang_without_changing_waits(self):
        locked = [1, 1, 1, 4, 5, 6, 33, 34, 35, 36, 37, 38, 41]
        game, _ = self.begin({11: [17], 12: locked.copy(), 13: [3], 14: [8]}, [8, 1])
        game.won.add(12)
        self.discard(game, 11, 17, 102)
        self.assertEqual((game.current, game.phase), (12, 'auto_play'))
        out = game.advance(102)
        self.assertEqual(self.body(out[12], rounds.GANGED, '>QQii'), (12, 12, rounds.CONCEALED_GANG, 1))
        self.assertEqual(self.body(out[13], rounds.GANGED, '>QQii'), (12, 12, rounds.CONCEALED_GANG, 0))
        game.advance(102)
        self.assertEqual(game.discards[12], [8])
        self.assertEqual(hu.waits(game.hands[12], game.melds[12], 1, rounds.TILES), {41})

    def test_win_shapes_consider_exposed_melds_and_lack(self):
        examples = (
            ([1, 2, 3, 4, 5, 6, 7, 8, 9, 33, 34, 35, 37, 37], [], hu.PING_HU),
            ([1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7], [], hu.PURE_PAIRS),
            ([1, 1, 1, 1, 2, 2, 3, 3, 4, 4, 33, 33, 34, 34], [], hu.DRAGON_PAIRS),
            ([1, 1, 1, 4, 4, 4, 5, 5], [(6,) * 3, (7,) * 4], hu.PURE_TRIPLETS),
            ([41, 41], [(33,) * 4, (34,) * 4, (35,) * 4, (36,) * 4], hu.PURE_FOUR_GANGS),
        )
        for hand, melds, pattern in examples:
            with self.subTest(pattern=pattern):
                self.assertEqual(hu.shape(hand, melds, 1), pattern)
                self.assertIsNone(hu.shape(hand, melds, hand[0] >> 4))

    def test_last_discard_settles_checks_and_refunds_once(self):
        waiting = [3, 4, 7, 8, 9, 33, 34, 35, 36, 37, 38, 41, 41]
        game, out = self.begin({11: [6, 6], 12: [17], 13: waiting, 14: [8]}, [])
        game.score_gang(out, 11, 11, rounds.CONCEALED_GANG)
        self.assertEqual(game.scores, {11: 60, 12: -20, 13: -20, 14: -20})
        out = self.discard(game, 11, 6, 101)
        self.assertEqual((game.phase, game.deadline), ('complete', None))
        self.assertEqual(game.scores, {11: 40, 12: -150, 13: 70, 14: 40})
        from static.mall.emulate_empty_actor import CPU
        for packets in out.values():
            end = self.body(packets, rounds.END, '>ii' + 'Qiii' * 4)
            self.assertEqual(end, (0, 4, 11, 0, 0, 40, 12, 0, 0, -150, 13, 0, 1, 70, 14, 0, 0, 40))
            flows = Counter()
            kinds = Counter()
            for packet in packets:
                if int.from_bytes(packet[4:8], 'big') != rounds.POINTS:
                    continue
                self.assertEqual(CPU(packet[8:]).run(0x3BCC0A0), (0, len(packet) - 8))
                target, _, reason, points = struct.unpack('>QQii', packet[12:])
                flows[target] += points
                kinds[reason] += 1
            self.assertEqual(flows, {11: -20, 12: -130, 13: 90, 14: 60})
            self.assertEqual(kinds, {score.LACK: 6, score.NOT_WAITING: 4, score.REFUND: 6})
        self.assertFalse(any(game.advance(200).values()))
        self.assertEqual(sum(game.scores.values()), 0)

    def test_scoring_uses_the_original_fans_and_counts_roots_once(self):
        self.assertEqual((score.CARD_TYPES[hu.PURE], score.CARD_TYPES[hu.SINGLE_WAIT],
                          score.CARD_TYPES[hu.FOUR_GANGS]), (8, 4, 7))
        dragon = [1, 1, 1, 1, 2, 2, 3, 3, 4, 4, 33, 33, 34]
        self.assertEqual(score.win_points(hu.DRAGON_PAIRS, rounds.FROM_DISCARD, dragon, [], 34), 80)
        four_gangs = [(card,) * 4 for card in (33, 34, 35, 36)]
        self.assertEqual(score.win_points(hu.PURE_FOUR_GANGS, rounds.GANG_DRAW, [41], four_gangs, 41), 10240)

    def test_auto_discard_uses_lack_and_leaves_other_turns_manual(self):
        game, _ = self.begin({11: [17, 7], 12: [9], 13: [2], 14: [3]}, [8, 6])
        original_deadline = game.deadline
        out = game.update(rounds.AUTO, 11, struct.pack('>i', 1), 101)
        self.assertEqual(self.body(out[11], rounds.AUTO_RESULT, '>i'), (0,))
        for packets in out.values():
            self.assertEqual(self.body(packets, rounds.AUTO_CHANGED, '>Qi'), (11, 1))
        self.assertEqual((game.wake_at, game.deadline), (102, original_deadline))
        repeat = game.update(rounds.AUTO, 11, struct.pack('>i', 1), 101)
        self.assertEqual(repeat[11], [rounds.reply(rounds.AUTO, 11, 0)])
        self.assertFalse(any(game.advance(101.5).values()))
        out = game.advance(102)
        self.assertEqual(self.body(out[11], rounds.DISCARDED, '>Qii'), (11, 1, 17))
        self.assertEqual((game.current, game.turn, game.wake_at), (12, 2, 122))
        self.assertEqual(game.hands[11], [7])

    def test_auto_choice_can_be_cancelled_or_resolve_without_manual_input(self):
        for cancelled in (False, True):
            with self.subTest(cancelled=cancelled):
                waiting = [3, 4, 7, 8, 9, 33, 34, 35, 36, 37, 38, 41, 41]
                game, _ = self.begin({11: [5, 7], 12: [9], 13: waiting, 14: [3]}, [6])
                game.update(rounds.AUTO, 13, struct.pack('>i', 1), 100)
                out = self.discard(game, 11, 5, 101)
                self.assertFalse(any(packet[4:8] == struct.pack('>I', rounds.ACTIONS) for packet in out[13]))
                self.assertEqual(game.wake_at, 102)
                if cancelled:
                    out = game.update(rounds.AUTO, 13, bytes(4), 102)
                    self.assertEqual(self.body(out[13], rounds.AUTO_CHANGED, '>Qi'), (13, 0))
                    self.assertEqual(self.body(out[13], rounds.ACTIONS, '>6Q11i')[8], 9)
                    self.assertEqual(game.wake_at, 121)
                    self.assertFalse(game.won)
                    out = self.action(game, 13, rounds.HU, now=103)
                else:
                    out = game.advance(102)
                self.assert_win(out, ((13, hu.PING_HU),), 11, 5, rounds.FROM_DISCARD)
                self.assertEqual((game.won, game.claims), ({13}, {}))

    def test_auto_exchange_and_lack_only_submit_for_enabled_seat(self):
        game = rounds.Round(self.players, None)
        game.update(rounds.AUTO, 11, struct.pack('>i', 1), 100)
        self.assertFalse(game.ready)
        with patch.object(rounds, 'RANDOM', random.Random(106)):
            for actor in self.players:
                game.update(rounds.PREPARE, actor, struct.pack('>i', 1), 101)
        self.assertEqual((game.phase, game.wake_at, game.deadline), ('change', 102, 131))
        game.advance(102)
        self.assertEqual(set(game.choices), {11})
        self.assertEqual(len(game.choices[11]), 3)
        self.assertEqual(len({card >> 4 for card in game.choices[11]}), 1)
        self.assertEqual(game.wake_at, 131)
        game.advance(131)
        self.assertEqual((game.phase, game.wake_at, game.deadline), ('lack', 132, 151))
        game.advance(132)
        self.assertEqual(set(game.lacks), {11})
        self.assertEqual(game.wake_at, 151)

    def test_watch_snapshot_hides_other_concealed_gangs_and_keeps_public_history(self):
        from static.mall.emulate_empty_actor import CPU, OUTPUT

        game, _ = self.begin({11: [1, 1, 1, 1, 2], 12: [3], 13: [4], 14: [5]}, [6, 7])
        self.action(game, 11, rounds.CONCEALED_GANG, 1)
        game.discards[11].append(9)
        game.winning_cards[11].append(8)
        packet = watch.snapshot(22, 55, 12, game)
        cpu = CPU(packet[8:])
        self.assertEqual(cpu.run(0x3BCC0A0), (0, len(packet) - 8))
        self.assertEqual(cpu.read(OUTPUT + 0x40, 4), 1)
        self.assertEqual(cpu.read(OUTPUT + 0xa8, 4), 0)
        self.assertEqual(cpu.read(OUTPUT + 0xb8, 4), 8)
        self.assertEqual(cpu.read(OUTPUT + 0x108, 4), 9)
        own = watch.snapshot(22, 55, 11, game)
        cpu = CPU(own[8:])
        self.assertEqual(cpu.run(0x3BCC0A0), (0, len(own) - 8))
        self.assertEqual(cpu.read(OUTPUT + 0xa8, 4), 1)
