import copy
import unittest
from dataclasses import dataclass
from types import SimpleNamespace
from unittest.mock import patch

import native_player_combat_targets as targets
import native_player_combat_weiming as weiming
from native_player_combat_skills import LEAVES, WEIMING


@dataclass(frozen=True)
class FakeJob:
    authority: object
    target: object
    before_store: object
    store_base: object
    before_powers: dict
    before_state: dict
    state: dict
    signature: str = 'job-signature'


class RelationFixture:
    def __init__(self, *, new_target_state=None, new_source_state=None, selected_target=None, expired_relation=False):
        self.now = 100.0
        self.source = SimpleNamespace(actor=10001, token='source-lease')
        self.target = SimpleNamespace(actor=10002, token='target-lease')
        self.registry = SimpleNamespace()
        self.old_target_state = {
            'career': {'root': WEIMING},
            'buffs': {str(self.target.actor): {
                '1001': dict(id=1001, source=self.source.actor, serial=7, until=99.0),
                '1057': dict(id=1057, source=self.target.actor, serial=8, until=120.0),
            }},
        }
        self.old_source_state = {'career': {'root': WEIMING}, 'powers': {0: (100, 100)}}
        self.new_target_state = copy.deepcopy(new_target_state if new_target_state is not None
                                              else self._without_1001(self.old_target_state))
        self.new_source_state = copy.deepcopy(new_source_state if new_source_state is not None
                                              else self.old_source_state)
        self.service = self._service(expired_relation)
        self.old_target_snapshot = self._snapshot(self.old_target_state, 'target', self.target)
        self.new_target_snapshot = self._variant(self.old_target_snapshot, self.new_target_state)
        self.old_source_snapshot = self._snapshot(self.old_source_state, 'source', self.source)
        self.new_source_snapshot = self._variant(self.old_source_snapshot, self.new_source_state)
        self.old_relation = self._relation('old-relation', self.old_source_snapshot, self.old_target_snapshot)
        self.new_relation = self._relation('new-relation', self.new_source_snapshot, self.new_target_snapshot)
        self.service.grants[self.old_relation.token] = self.old_relation
        self.combat = SimpleNamespace(lease=self.source, relations={self.target.actor: self.old_relation})
        self.publish_count = 0
        fashion = SimpleNamespace(publish_current=self._publish_current)
        self.combat.c = SimpleNamespace(fashion_youyu=fashion)
        coordinator = SimpleNamespace(player_combat=self.combat, fashion_youyu=fashion)
        store_state = SimpleNamespace(powers={0: (100, 100)})
        self.motion_owner = SimpleNamespace(c=coordinator, store=SimpleNamespace(state=store_state))
        self.replace_calls = []
        self.motion = SimpleNamespace(owner=self.motion_owner, _replace_job=self._replace_job,
                                      _actual_powers=lambda: dict(store_state.powers))
        self.old_target = targets.PlayerTarget(
            self.registry, self.old_relation, self.old_target_snapshot, self.target.actor,
            self.old_target_snapshot.entry_id, self._before(self.old_target_snapshot),
            tuple(self.old_target_snapshot.context['position']),
            tuple(self.old_target_snapshot.context['wire_position']),
        )
        self.selected_target = selected_target or targets.PlayerTarget(
            self.registry, self.new_relation, self.new_target_snapshot, self.target.actor,
            self.new_target_snapshot.entry_id, self._before(self.new_target_snapshot),
            tuple(self.new_target_snapshot.context['position']),
            tuple(self.new_target_snapshot.context['wire_position']),
        )
        authority = SimpleNamespace(
            root=WEIMING, skill=LEAVES[WEIMING][0], wire_skill=weiming.WIRE_STAGES[0],
            phase={'player_motion_relation': self.old_relation.token, 'skill': LEAVES[WEIMING][0],
                   'wire_skill': weiming.WIRE_STAGES[0]},
        )
        self.job = FakeJob(authority, self.old_target, store_state, store_state,
                           dict(store_state.powers), self.old_source_state, self.old_source_state)

    @staticmethod
    def _without_1001(state):
        return RelationFixture._without_actor_1001(state, 10002)

    @staticmethod
    def _without_actor_1001(state, actor):
        state = copy.deepcopy(state)
        rows = state.get('buffs', {}).get(str(actor), {})
        rows.pop('1001', None)
        if not rows:
            state.get('buffs', {}).pop(str(actor), None)
        if not state.get('buffs'):
            state.pop('buffs', None)
        return state

    def _snapshot(self, state, label, lease):
        position = (10, 20, 30, 0)
        context = {
            'scope': (lease.actor, 100, 1, 0),
            'position': position,
            'wire_position': position,
            'powers': {0: (100, 100)},
        }
        return SimpleNamespace(
            service=self.service if hasattr(self, 'service') else None,
            lease=lease, entry_id=label, generation=6, cancellation=0, serial=1,
            profile={'id': 0}, profile_sha='profile-sha', effective=(1,),
            entry_scope=('entry-scope',), before=copy.deepcopy(state), state=copy.deepcopy(state),
            context=context, view_key=('view', label), observed_at=self.now - 0.1, signature='snapshot-signature',
        )

    def _variant(self, snapshot, state):
        value = copy.copy(snapshot)
        value.service = self.service
        value.before = copy.deepcopy(state)
        value.state = copy.deepcopy(state)
        value.context = copy.deepcopy(snapshot.context)
        value.context['native_position_sequence'] = 1
        value.signature = 'variant-signature'
        return value

    @staticmethod
    def _before(snapshot):
        powers = snapshot.context['powers']
        return dict(actor=snapshot.lease.actor, hp=tuple(powers[0]), dingli=(10, 10),
                    enemy=True, visible=True, alive=True, service=False, is_elite=False,
                    is_boss=False, target_is_boss=False, map_id=100, scene=1,
                    player_snapshot=snapshot.signature)

    def _relation(self, token, source_snapshot, target_snapshot):
        return SimpleNamespace(
            token=token, service=self.service, source=self.source, target=self.target,
            source_snapshot=source_snapshot, target_snapshot=target_snapshot,
            duel='duel', battlefield=None, flow=435,
        )

    def _service(self, expired_relation):
        service = SimpleNamespace()
        service.registry = SimpleNamespace(clock=lambda: self.now)
        service.grants = {}
        service.validate_calls = 0
        service.authorize_calls = 0

        def validate(relation, lease, check_snapshots=False):
            service.validate_calls += 1
            if expired_relation:
                raise ValueError('original relation expired')

        def authorize(lease, actor, *, root, flow):
            service.authorize_calls += 1
            service.grants[self.new_relation.token] = self.new_relation
            return self.new_relation

        service.validate = validate
        service.authorize = authorize
        return service

    def _publish_current(self):
        self.publish_count += 1
        return True

    def _replace_job(self, old, new):
        self.replace_calls.append((old, new))
        return new

    def patches(self, check):
        return (
            patch('native_career_motion_owner._authority'),
            patch('native_career_motion_owner._job_hash', return_value=self.job.signature),
            patch('fashion_youyu_effects._check', side_effect=check),
            patch.object(targets, 'selected', return_value=self.selected_target),
        )


class WeimingMotionRefreshTests(unittest.TestCase):
    def run_refresh(self, fixture):
        old_target = fixture.old_target_snapshot
        old_source = fixture.old_source_snapshot

        def check(snapshot):
            age = fixture.now - snapshot.observed_at
            if not 0 <= age <= 1.0:
                raise ValueError('Youyu owner snapshot freshness exceeded')
            if snapshot is old_target:
                raise ValueError('Youyu owner snapshot retired')

        with fixture.patches(check)[0], fixture.patches(check)[1], fixture.patches(check)[2], fixture.patches(check)[3]:
            return weiming.refresh_motion(fixture.motion, fixture.job)

    def assert_rejected_without_residue(self, fixture, message):
        old_mapping = fixture.combat.relations.get(fixture.target.actor)
        with self.assertRaisesRegex(ValueError, message):
            self.run_refresh(fixture)
        self.assertEqual(fixture.publish_count, 1)
        self.assertEqual(fixture.service.authorize_calls, 1)
        self.assertNotIn(fixture.new_relation.token, fixture.service.grants)
        self.assertIs(fixture.service.grants.get(fixture.old_relation.token), fixture.old_relation)
        self.assertIs(fixture.combat.relations.get(fixture.target.actor), old_mapping)
        self.assertEqual(fixture.replace_calls, [])

    def test_expired_target_1001_only_allows_rebind(self):
        fixture = RelationFixture()
        old_target = fixture.old_target_snapshot
        new_target = fixture.new_target_snapshot
        self.assertEqual(RelationFixture._without_actor_1001(old_target.before, fixture.target.actor),
                         RelationFixture._without_actor_1001(new_target.before, fixture.target.actor))
        self.assertEqual(RelationFixture._without_actor_1001(old_target.state, fixture.target.actor),
                         RelationFixture._without_actor_1001(new_target.state, fixture.target.actor))
        self.assertIn('1001', old_target.before['buffs'][str(fixture.target.actor)])
        self.assertNotIn('1001', new_target.before['buffs'][str(fixture.target.actor)])
        self.assertIn('1001', old_target.state['buffs'][str(fixture.target.actor)])
        self.assertNotIn('1001', new_target.state['buffs'][str(fixture.target.actor)])
        for old_snapshot, new_snapshot in ((fixture.old_source_snapshot, fixture.new_source_snapshot),
                                           (old_target, new_target)):
            self.assertNotIn('native_position_sequence', old_snapshot.context)
            self.assertIn('native_position_sequence', new_snapshot.context)
            new_context = dict(new_snapshot.context)
            new_context.pop('native_position_sequence')
            self.assertEqual(old_snapshot.context, new_context)
        self.assertEqual(fixture.job.authority.skill, LEAVES[WEIMING][0])
        self.assertEqual(fixture.job.authority.wire_skill, weiming.WIRE_STAGES[0])
        self.assertNotEqual(fixture.job.authority.skill, fixture.job.authority.wire_skill)
        result = self.run_refresh(fixture)

        self.assertIsNot(result, fixture.job)
        self.assertIs(result.target, fixture.selected_target)
        self.assertEqual(fixture.publish_count, 1)
        self.assertEqual(fixture.service.validate_calls, 1)
        self.assertEqual(fixture.service.authorize_calls, 1)
        self.assertEqual(fixture.job.authority.phase['player_motion_relation'], fixture.new_relation.token)
        self.assertIs(fixture.combat.relations[fixture.target.actor], fixture.new_relation)
        self.assertNotIn(fixture.old_relation.token, fixture.service.grants)
        self.assertIs(fixture.service.grants[fixture.new_relation.token], fixture.new_relation)
        self.assertEqual(len(fixture.replace_calls), 1)

    def test_production_normalized_leaf_maps_to_wire_stage(self):
        from native_career_motion_owner import _phase_wire_skill

        phase = SimpleNamespace()
        phase.sequence = SimpleNamespace(plan={'stages': [{
            'skill': LEAVES[WEIMING][0], 'wire_skill': weiming.WIRE_STAGES[0],
        }]})
        phase.ordinal = 1
        self.assertEqual(LEAVES[WEIMING][0], 18103101)
        self.assertEqual(weiming.WIRE_STAGES[0], 18104101)
        self.assertNotEqual(phase.sequence.plan['stages'][0]['skill'],
                            phase.sequence.plan['stages'][0]['wire_skill'])
        self.assertEqual(_phase_wire_skill({'career_sequence': phase, 'skill': LEAVES[WEIMING][0]}),
                         weiming.WIRE_STAGES[0])

    def test_source_or_target_snapshot_over_one_second_is_rejected(self):
        for endpoint in ('source', 'target'):
            with self.subTest(endpoint=endpoint):
                fixture = RelationFixture()
                snapshot = (fixture.old_source_snapshot if endpoint == 'source'
                            else fixture.old_target_snapshot)
                snapshot.observed_at = fixture.now - 1.01
                with self.assertRaisesRegex(ValueError, 'freshness exceeded'):
                    self.run_refresh(fixture)
                self.assertEqual(fixture.publish_count, 0)
                self.assertIs(fixture.combat.relations[fixture.target.actor], fixture.old_relation)
                self.assertIs(fixture.service.grants[fixture.old_relation.token], fixture.old_relation)

    def test_refreshed_or_replaced_target_1001_is_rejected(self):
        for change in ('until', 'serial'):
            with self.subTest(change=change):
                state = copy.deepcopy(RelationFixture().old_target_state)
                row = state['buffs']['10002']['1001']
                row[change] = 101.0 if change == 'until' else 99
                fixture = RelationFixture(new_target_state=state)
                self.assert_rejected_without_residue(fixture, '微明等待地形期间真人关系或状态改变')

    def test_source_or_target_other_state_change_is_rejected(self):
        cases = {
            'source': dict(new_source_state={'career': {'root': WEIMING, 'changed': True}, 'powers': {0: (100, 100)}}),
            'target': dict(new_target_state={
                'career': {'root': WEIMING},
                'buffs': {'10002': {'1001': dict(id=1001, source=10001, serial=7, until=99.0),
                                    '1057': dict(id=1057, source=10002, serial=8, until=120.0),
                                    '161140': dict(id=161140, source=10002, serial=1, until=120.0)}},
            }),
        }
        for label, kwargs in cases.items():
            with self.subTest(label=label):
                fixture = RelationFixture(**kwargs)
                self.assert_rejected_without_residue(fixture, '微明等待地形期间真人关系或状态改变')

    def test_expired_relation_is_rejected_before_refresh(self):
        fixture = RelationFixture(expired_relation=True)
        with self.assertRaisesRegex(ValueError, 'original relation expired'):
            self.run_refresh(fixture)
        self.assertEqual(fixture.publish_count, 0)
        self.assertEqual(fixture.service.authorize_calls, 0)
        self.assertIs(fixture.service.grants[fixture.old_relation.token], fixture.old_relation)
        self.assertEqual(fixture.replace_calls, [])

    def test_rebind_failure_restores_old_mapping_and_authorization(self):
        fixture = RelationFixture()
        moved = copy.deepcopy(fixture.selected_target)
        moved = targets.PlayerTarget(
            moved.registry, moved.relation, moved.snapshot, moved.actor, moved.generation, moved.before,
            (11, 20, 30, 0), moved.wire,
        )
        fixture.selected_target = moved
        self.assert_rejected_without_residue(fixture, '微明等待地形期间目标资源或落点改变')


if __name__ == '__main__':
    unittest.main()
