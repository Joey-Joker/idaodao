"""捉鸡原始反应链取证；不把离线靠近策略当成原客户端受击入口。"""
from pathlib import Path
import hashlib
import json
import socket
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
RESOURCES = CORE / 'static/mall/fashion_resources'
sys.path[:0] = [str(CORE), str(RESOURCES)]

import fashion_zhuoji as chicken
import parse_cylinder_serialized_behaviors as behavior
import parse_skill_logical_source as logical


class ZhuojiReactionResourcesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logical_raw = logical.SOURCE.read_bytes()
        cls.selector = logical.Reader(cls.logical_raw, 396314).record(logical.schema())
        cls.scream = logical.Reader(cls.logical_raw, 397268).record(logical.schema())
        cls.behavior_raw = (RESOURCES / 'cylinder_Data_Table_SkillBehavior_SkillBehavior_Fashion.decrypted.bin').read_bytes()
        cls.buff_raw = (RESOURCES / 'cylinder_Data_Table_BuffBehavior_BuffBehaviorWaiZhuang.decrypted.bin').read_bytes()
        saved = json.loads((CORE / 'static/companions/child_combined_behavior_extended_20261125.json').read_text(encoding='utf8'))
        # 复用已保存的原反射字段与容器绑定，不启动 REA 或客户端。
        schemas = {kind: saved['schema_fields'][kind] for kind in ('pop_talk', 'disappear')}
        with patch.dict(behavior.SCHEMAS, schemas), patch.dict(behavior.ATOM_TYPES,
                m_vecPopTalkBehaviorSet='pop_talk', m_vecDisappearSet='disappear'):
            cls.presentation = behavior.Reader(cls.behavior_raw, 966922).record('skill')
            cls.disappear = behavior.Reader(cls.buff_raw, 1039511).record('buff_element')

    def test_original_records_match_saved_byte_ranges_and_hashes(self):
        self.assertEqual(hashlib.sha256(self.logical_raw).hexdigest(), logical.SOURCE_SHA)
        for row, skill, length, digest in (
                (self.selector, 20182820, 954, '6c9885da1a204e4cf846fd49088086aaa6aacd1a7059aa09450c7cd6a9e810b8'),
                (self.scream, 20182821, 651, '5b64cf4f714b8c7908d02c64f50e1fb5b27b410aa91395f913b2edf03c0863b7')):
            with self.subTest(skill=skill):
                self.assertEqual((row['fields']['m_nSkillID'], row['length'], row['sha256']),
                                 (skill, length, digest))
        for row, identity, offset, length, digest in (
                (self.presentation, 20182837, 966922, 1068, '3312ee41c88100103247f112d52e2a6dd01ed9b468e1e070702da3131c02d27e'),
                (self.disappear, 400563, 1039511, 1201, 'b164d66e2df48a8a773fd54c5b514474e3115611153a38216e7a554bfb1c1c2f')):
            with self.subTest(behavior=identity):
                self.assertEqual((row['mID'], row['_serialized_offset'],
                                  row['_serialized_bytes'], row['_serialized_sha256']),
                                 (identity, offset, length, digest))

    def test_selector_tests_player_but_casts_scream_on_event_source(self):
        fields = self.selector['fields']
        self.assertEqual((fields['m_fSelectRange'], fields['m_nSelectHeight']),
                         (chicken.RANGE, chicken.HEIGHT))
        frame, = fields['LogicFunc']['frames']
        condition, = frame['conditions']
        operation, = frame['operations']
        self.assertEqual((condition['operation_name'], [a['value'] for a in condition['arguments']]),
                         ('IsPlayer', ['EventTarget']))
        self.assertEqual((operation['operation_name'], [a['value'] for a in operation['arguments']]),
                         ('CastSkill', ['EventSource', 'EventSource', str(chicken.SCREAM), '0', '0']))

    def test_scream_only_replaces_chicken_buffs(self):
        fields = self.scream['fields']
        self.assertEqual(fields['m_nBehaviorID'], 20182837)
        self.assertEqual([name for name, value in fields.items()
                          if name.endswith('Func') and value is not None], ['LogicFunc'])
        frame, = fields['LogicFunc']['frames']
        self.assertEqual(frame['conditions'], [])
        self.assertEqual([(op['operation_name'], [a['value'] for a in op['arguments']])
                          for op in frame['operations']], [
            ('ClearBuff', ['1', 'All', 'EventSource', 'ID', str(chicken.BIRTH)]),
            ('AddBuff', ['EventSource', 'EventSource', str(chicken.SPENT), '0', '1', '0', '1', 'None']),
        ])

    def test_presentation_is_chicken_animation_sound_and_talk_without_defender_feedback(self):
        element, = self.presentation['mBehaviorElements']
        attacker, = element['mAttackerInfos']
        case, = attacker['mBehaviorCases']
        atom = case['mBehaviorAtom']
        self.assertEqual({key for key, value in atom.items()
                          if not key.startswith('_serialized') and value}, {
            'm_vecAnimationBehaviorSet', 'm_vecSoundBehaviorSet', 'm_vecPopTalkBehaviorSet',
            'm_kKeyEventBehaviorSet', 'm_kMorphemeMessageBehaviorSet',
        })
        animation, = atom['m_vecAnimationBehaviorSet']
        sound, = atom['m_vecSoundBehaviorSet']
        talk, = atom['m_vecPopTalkBehaviorSet']
        self.assertEqual((animation['mEnable'], animation['m_nBaseAnimation']), (1, 8125))
        self.assertEqual((sound['mEnable'], sound['m_kEvePath'], sound['mMainPlayerOnly']),
                         (1, 'PC/Fashion/20182837_Chicken', 0))
        self.assertEqual((talk['mEnable'], talk['m_strContent']), (1, '咕咕咕...'))
        defender, = element['mDefenderInfos']
        defender_case, = defender['mBehaviorCases']
        self.assertFalse(any(value for key, value in defender_case['mBehaviorAtom'].items()
                             if not key.startswith('_serialized')))
        self.assertEqual((element['mPuppetInfos'], element['mAffectedInfos']), ([], []))

    def test_spent_presentation_only_has_the_authored_disappear_event(self):
        case, = self.disappear['mBehaviorCases']
        for phase in ('addSection', 'removeSection'):
            self.assertFalse(any(value for key, value in case[phase].items()
                                 if not key.startswith('_serialized')))
        persist = case['persistSection']
        self.assertEqual([key for key, value in persist.items()
                          if not key.startswith('_serialized') and value], ['m_vecDisappearSet'])
        event, = persist['m_vecDisappearSet']
        self.assertEqual((event['mEnable'], event['m_nRefCount'], event['mForbidWatch']), (1, 1, 1))
        self.assertAlmostEqual(event['m_fLeftTime'], 4.0441179275512695)
        self.assertAlmostEqual(event['m_fTime'], 0.23787899315357208)

    def test_visual_broadcast_uses_chicken_caster_without_player_targets(self):
        actor = 0x1000000000001234
        packet = chicken.visual(actor, {'chicken': {'direction': 0.25}})
        self.assertEqual(struct.unpack_from('>III', packet), (len(packet), 0x15f, 0x15f))
        self.assertEqual(struct.unpack_from('>IQQB', packet, 12), (chicken.SCREAM, actor, 0, 0))


class ZhuojiQueuedReactionTests(unittest.TestCase):
    def setUp(self):
        from native_raid_team import Registry

        self.now = 100.
        self.registry = Registry(clock=lambda: self.now)
        self.chickens = self.registry.zhuoji
        self.owner = self.online((1 << 48) | 70001)
        self.guest = self.online(self.owner.actor + 1)
        self.connection = self.registry.peers[self.guest.token].connection
        self.scope = (self.guest.actor, 10004, 'guest-scene', 0)
        self.actor = (2 << 48) | 70003
        self.group = dict(actors=(self.actor,), scope=(self.owner.actor, 10004, 'owner-scene', 0),
                          until=160., birth_removals=(chicken.remove(self.actor, chicken.BIRTH),),
                          chicken=dict(point=(1200, 2000, 100), layer=0, direction=0.,
                                       spawn=b'queued-chicken-spawn', scream_at=None))
        self.chickens.register(self.owner, self.group)

    def online(self, actor):
        left, right = socket.socketpair()
        self.addCleanup(right.close)
        self.addCleanup(left.close)
        member = dict(actor=actor, name='队列测试', map_id=10004, instance=0, x=1000, y=2000,
                      hp=100, max_hp=100, mp=100, max_mp=100, dingli=10, max_dingli=10,
                      career=5, level=130, gender=0, gongli=100, zhanli=100)
        scene = 'owner-scene' if not self.registry.peers else 'guest-scene'
        return self.registry.register(actor, 'queue-test-' + str(actor), left, member, scene=scene, ready=True)

    def poll(self, x=1000):
        return self.chickens.poll(self.guest, self.scope,
                                  dict(position=(x, 2000, 100, 0), physical_position=(x, 2000, 100)))

    def deliver(self, packets):
        with patch('native_local_server.wire', side_effect=bytes) as wire:
            for packet in packets:
                if type(packet) is chicken.ChickenPacket:
                    self.chickens.send(self.guest, self.connection, packet)
                else:
                    self.connection.sendall(wire(packet))
        return [call.args[0] for call in wire.call_args_list]

    def test_spawn_queued_before_reaction_is_not_sent_after_disappear(self):
        queued = self.poll()
        self.assertEqual(queued, [self.group['chicken']['spawn'], chicken.add(self.actor, chicken.BIRTH)])
        chicken.trigger(self.group, dict(position=(1200, 2000, 100, 0),
                                        physical_position=(1200, 2000, 100)), self.now)
        self.now += chicken.DISAPPEAR_AT
        self.assertEqual(self.deliver(queued), [])
        self.assertFalse(queued[0].view.spawned)

    def test_poll_drops_unspawned_view_after_disappear(self):
        self.poll()
        chicken.trigger(self.group, dict(position=(1200, 2000, 100, 0),
                                        physical_position=(1200, 2000, 100)), self.now)
        self.now += chicken.DISAPPEAR_AT
        self.assertEqual(self.poll(), [])
        self.assertNotIn(self.actor, self.chickens.views.get(self.guest.token, {}))

    def test_cleanup_queued_before_reentry_does_not_remove_current_view(self):
        self.deliver(self.poll())
        queued = self.poll(x=7000)
        self.assertEqual(queued, [chicken.remove(self.actor, chicken.BIRTH),
                                  chicken.build_npc_leave(self.actor)])
        current = self.poll()
        self.assertEqual(self.deliver(current), current)
        self.assertEqual(self.deliver(queued), [])

    def test_cleanup_is_not_replayed_after_viewer_changes_scope(self):
        self.deliver(self.poll())
        queued = self.poll(x=7000)
        member = self.registry.peers[self.guest.token].member
        self.registry.publish(self.guest, member, scene='replacement-scene', ready=True)
        self.assertEqual(self.deliver(queued), [])

    def test_pending_reentry_does_not_discard_cleanup_for_the_delivered_old_spawn(self):
        self.deliver(self.poll())
        cleanup = self.poll(x=7000)
        pending = self.poll()
        self.assertFalse(pending[0].view.spawned)
        self.assertEqual(self.deliver(cleanup), cleanup)
        self.assertEqual(self.deliver(pending), pending)
        self.assertEqual(self.deliver(cleanup), [])

    def test_transport_failure_preserves_spawn_buff_visual_and_cleanup_receipts(self):
        batches = [self.poll()]
        for phase in range(3):
            if phase == 1:
                batches.append(self.poll(x=1100))
            elif phase == 2:
                batches.append(self.poll(x=7000))
            for packet in batches[-1]:
                with self.subTest(kind=packet.kind):
                    view = packet.view
                    before = view.spawned, view.buff, view.played
                    with patch('native_local_server.wire', side_effect=bytes), \
                            patch.object(socket.socket, 'sendall', side_effect=OSError('send failed')):
                        with self.assertRaisesRegex(OSError, 'send failed'):
                            self.chickens.send(self.guest, self.connection, packet)
                    self.assertEqual((view.spawned, view.buff, view.played), before)
                    self.assertEqual(self.deliver([packet]), [packet])
            self.assertEqual(self.deliver(batches[-1]), [])

    def test_retracted_cleanup_uses_existing_coordinator_route_and_only_sends_once(self):
        from types import SimpleNamespace
        from career_session import create_career_handlers
        from native_raid_team import RaidTeam

        peer = self.registry.peers[self.guest.token]
        coordinator = create_career_handlers(CORE / 'player_speed_candidate.dat',
                                            lambda *args, **kwargs: None)[0]
        coordinator.connection = self.connection
        coordinator.session_nonce = peer.nonce
        coordinator.role = dict(actor_id=self.guest.actor)
        coordinator.scene_ready = True
        coordinator.npcs = SimpleNamespace(map_id=self.scope[1], scene=self.scope[2])
        coordinator.active = [None, None, None]
        coordinator.team_member = lambda: peer.member
        coordinator.team = RaidTeam(self.registry, coordinator, lambda *args, **kwargs: None)
        self.assertIs(coordinator.team.lease, self.guest)
        self.deliver(self.poll())
        self.chickens.retract(self.owner, self.group)
        queued = self.poll()
        self.assertEqual([packet.kind for packet in queued], ['clear', 'leave'])
        with patch('native_local_server.wire', side_effect=bytes) as wire:
            for packet in queued * 2:
                self.assertTrue(coordinator.send_owned_response(self.connection, packet))
            self.assertEqual([call.args[0] for call in wire.call_args_list], queued)
        self.assertEqual((queued[0].view.buff, queued[0].view.spawned), (0, False))


if __name__ == '__main__':
    unittest.main()
