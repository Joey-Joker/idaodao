"""真实有鱼 owner 捕获完整职业资料：数值、别名、隔离及失效契约。"""
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
import copy
import pickle
import sys
import unittest
from unittest.mock import call, patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning')]

import test_fashion_youyu_peers as fixture
import fashion_youyu_effects as effects
from career_profiles import load_profiles
from fashion_youyu_effects import capture, permissions, validate_owner, _check, _view_buffs
from fashion_youyu_peers import Peers, View
from native_entry_skills import EntrySkills
from native_growth_profile import compose_profile
from native_items import EquipmentItem
from native_raid_team import Registry
from shenbing_state import default_progress


def mutable_ids(value):
    found = set()

    def visit(item):
        if type(item) in (dict, list, set):
            if id(item) in found:
                return
            found.add(id(item))
        if type(item) is dict:
            for child in item.values():
                visit(child)
        elif type(item) in (list, tuple, set, frozenset):
            for child in item:
                visit(child)

    visit(value)
    return found


def numeric_values(value, path=()):
    if type(value) is dict:
        for key, child in value.items():
            yield from numeric_values(child, path + (key,))
    elif type(value) in (list, tuple):
        for index, child in enumerate(value):
            yield from numeric_values(child, path + (index,))
    elif type(value) in (bool, int, float, Decimal):
        yield path, type(value), value.as_tuple() if type(value) is Decimal else value


class YouyuSnapshotProfileCopyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = {}
        cls.fixed_equipment_sources = {}
        for career, base in load_profiles(155).items():
            shenbing = default_progress()
            shenbing['rows'][1] = dict(level=1, zhuhun=0,
                zhiliao={101: dict(level=1, timestamp=0)})
            shenbing['rows'][13] = dict(level=28, zhiliao={}, zhuhun=1)
            worn = [EquipmentItem(row['template_id'], 100 + index,
                row['position'], row['durability'], 1)
                for index, row in enumerate(base['equipment'])]
            cls.fixed_equipment_sources[career] = {f'equipment:{item.guid}:fixed' for item in worn}
            state = SimpleNamespace(cultivation={'jingmai': {'nodes': [
                {'channel': 1, 'position': 0, 'level': 1},
                {'channel': 1, 'position': 5, 'level': 1},
            ]}}, shenbing=shenbing, equipped=worn)
            cls.profiles[career] = compose_profile(base, state)

    def setUp(self):
        self.now = 100.
        self.registry = Registry(clock=lambda: self.now)
        self.service = Peers(self.registry)
        self.owner = fixture.Owner(self.service, fixture.A)
        self.addCleanup(self.owner.close)

    def install(self, profile):
        owner = self.owner

        def bind():
            owner.e = EntrySkills(owner.actor, profile, clock=lambda: self.now)
            current = owner.current
            state = owner.e.fresh_state(current.scope)
            powers = {index: (value, value) for index, value in enumerate(profile['powers'])}
            role = dict(actor_id=owner.actor, name='资料副本验证', career=profile['id'],
                level=profile['level'], model=bytes(264))
            current = View.create(role, scope=current.scope, generation=id(owner.e),
                physical=current.physical, position=current.position, direction=current.direction,
                speed_info=current.speed_info, powers=powers, equipment=current.equipment,
                learned=permissions(owner.e, state), buffs=_view_buffs(state, owner.actor))
            member = fixture.member(owner.actor)
            member.update(career=profile['id'], level=profile['level'],
                hp=powers[0][0], max_hp=powers[0][1], mp=powers[1][0], max_mp=powers[1][1],
                dingli=powers[3][0], max_dingli=powers[3][1])
            self.registry.publish(owner.lease, member, scene=current.scope[2], ready=True)
            self.service.publish(owner.lease, current)
            owner.current = current

        owner.call(bind)

    def context(self):
        view = self.owner.current
        return dict(scope=view.scope, position=view.physical, wire_position=view.position,
            powers=dict(view.powers), target=0, battle=False, native_status={},
            original_native_facing_radians=view.direction)

    def snapshot(self):
        return self.owner.call(lambda: capture(self.service, self.owner.lease,
            self.owner.e, self.context()))

    def check(self, snapshot):
        self.owner.call(lambda: _check(snapshot))

    def test_all_fourteen_real_growth_profiles_preserve_complete_values(self):
        self.assertEqual(set(self.profiles), set(range(14)))
        for career, original in self.profiles.items():
            with self.subTest(career=career):
                profile = copy.deepcopy(original)
                self.install(profile)
                snapshot = self.snapshot()
                self.assertEqual(snapshot.profile, original)
                self.assertEqual(list(numeric_values(snapshot.profile)), list(numeric_values(original)))
                self.assertEqual(snapshot.profile['_shenbing_active']['root'], 202663011)
                self.assertIn(202663011, snapshot.profile['skills'])
                self.assertIn(202663011, snapshot.profile['_shenbing_skills'])
                rating = snapshot.profile['_rating_basis']['modes']['gongli']['primary'][0]
                self.assertIs(type(rating), Decimal)
                equipment_sources = {row['source_key'] for row in snapshot.profile['_growth_sources']
                    if str(row['source_key']).startswith('equipment:')}
                self.assertEqual(equipment_sources, self.fixed_equipment_sources[career])
                self.assertTrue(mutable_ids(profile).isdisjoint(mutable_ids(snapshot.profile)))
                self.check(snapshot)

    def test_aliases_are_preserved_inside_a_snapshot_without_live_container_sharing(self):
        profile = copy.deepcopy(self.profiles[0])
        profile['_snapshot_aliases'] = [profile['resources']['rows'], profile['fight'],
            profile['_rating_basis']['modes']['gongli']]
        self.install(profile)
        snapshot = self.snapshot()
        aliases = snapshot.profile['_snapshot_aliases']
        self.assertIs(aliases[0], snapshot.profile['resources']['rows'])
        self.assertIs(aliases[1], snapshot.profile['fight'])
        self.assertIs(aliases[2], snapshot.profile['_rating_basis']['modes']['gongli'])
        self.assertTrue(mutable_ids(profile).isdisjoint(mutable_ids(snapshot.profile)))
        before = profile['fight'][7]
        aliases[1][7] += 1
        self.assertEqual(snapshot.profile['fight'][7], before + 1)
        self.assertEqual(profile['fight'][7], before)

    def test_two_captures_never_share_mutable_profile_containers(self):
        profile = copy.deepcopy(self.profiles[0])
        self.install(profile)
        first = self.snapshot()
        second = self.snapshot()
        self.assertEqual(first.profile, second.profile)
        self.assertEqual(first.profile_sha, second.profile_sha)
        self.assertTrue(mutable_ids(first.profile).isdisjoint(mutable_ids(second.profile)))
        first.profile['resources']['rows'][0]['costMP'] += 1
        first.profile['_rating_basis']['modes']['gongli']['primary'][0] += Decimal('0.000000000000000001')
        self.assertEqual(second.profile, profile)
        self.check(second)
        with self.assertRaisesRegex(ValueError, 'Sealed Youyu owner snapshot required'):
            self.check(first)

    def test_publication_stays_encoded_until_profile_is_read(self):
        profile = copy.deepcopy(self.profiles[1])
        self.install(profile)
        encoded = pickle.dumps(profile, protocol=5)
        with patch.object(effects.pickle, 'loads', wraps=pickle.loads) as loads:
            snapshot = self.snapshot()
            self.check(snapshot)
            self.assertEqual(loads.call_args_list.count(call(encoded)), 0)
            decoded = snapshot.profile
            self.assertEqual(decoded, profile)
            self.assertIs(snapshot.profile, decoded)
            self.assertEqual(loads.call_args_list.count(call(encoded)), 1)

    def test_combat_selection_uses_signed_school_skills_not_temporary_permissions(self):
        profile = copy.deepcopy(self.profiles[1])
        profile['_description_semantics_enabled'] = True
        profile['skills'] = [skill for skill in profile['skills'] if skill != 16105001]
        self.install(profile)
        snapshot = self.snapshot()
        selection = snapshot.context['player_skill_profile']
        self.assertIn(16105001, snapshot.effective)
        self.assertEqual(selection, dict(id=1, _description_semantics_enabled=True,
                                         skills=tuple(profile['skills'])))
        self.owner.call(lambda: self.owner.e.profile['skills'].append(16105001))
        self.assertNotIn(16105001, selection['skills'])
        self.check(snapshot)
        self.assertIn(16105001, self.snapshot().context['player_skill_profile']['skills'])
        for key, changed in (('id', 0), ('_description_semantics_enabled', False),
                             ('skills', selection['skills'] + (16105001,))):
            with self.subTest(key=key), patch.dict(selection, {key: changed}):
                with self.assertRaisesRegex(ValueError, 'Sealed Youyu owner snapshot required'):
                    self.check(snapshot)

    def test_new_capture_observes_in_place_and_replaced_entry_profiles(self):
        profile = copy.deepcopy(self.profiles[0])
        self.install(profile)
        first = self.snapshot()

        def mutate():
            profile['resources']['rows'][0]['costMP'] += 1
            profile['fight'][7] += 7
            profile['_rating_basis']['modes']['gongli']['primary'][0] += Decimal('0.125')

        self.owner.call(mutate)
        second = self.snapshot()
        self.assertIs(self.owner.e.profile, profile)
        self.assertEqual(second.profile, profile)
        self.assertEqual(first.profile, self.profiles[0])
        self.assertNotEqual(first.profile_sha, second.profile_sha)
        with self.assertRaisesRegex(ValueError, 'owner changed'):
            self.owner.call(lambda: validate_owner(first, self.owner.e, self.context()))
        self.assertTrue(self.owner.call(lambda: validate_owner(second, self.owner.e, self.context())))

        replacement = copy.deepcopy(profile)
        replacement['fight'][7] += 9
        self.owner.call(lambda: self.owner.e.update_profile(replacement))
        third = self.snapshot()
        self.assertIs(self.owner.e.profile, replacement)
        self.assertEqual(third.profile, replacement)
        self.assertEqual(second.profile, profile)
        self.assertNotEqual(second.profile_sha, third.profile_sha)
        with self.assertRaisesRegex(ValueError, 'owner changed'):
            self.owner.call(lambda: validate_owner(second, self.owner.e, self.context()))
        self.assertTrue(self.owner.call(lambda: validate_owner(third, self.owner.e, self.context())))

    def test_tampering_a_snapshot_profile_is_rejected_without_poisoning_later_captures(self):
        profile = copy.deepcopy(self.profiles[0])
        self.install(profile)
        snapshot = self.snapshot()
        snapshot.profile['_rating_basis']['modes']['gongli']['fight'][7] += Decimal('0.001')
        with self.assertRaisesRegex(ValueError, 'Sealed Youyu owner snapshot required'):
            self.check(snapshot)
        fresh = self.snapshot()
        self.assertEqual(fresh.profile, self.profiles[0])
        self.check(fresh)
        changed = {**fresh.profile, '_role_gender': 99}
        forged = replace(fresh, _profile_bytes=pickle.dumps(changed, protocol=5))
        with self.assertRaisesRegex(ValueError, 'Sealed Youyu owner snapshot required'):
            self.check(forged)

    def test_repeated_checks_reuse_only_the_same_signed_snapshot_contents(self):
        self.now = 101.
        self.install(copy.deepcopy(self.profiles[1]))
        with patch.object(effects, '_hash', wraps=effects._hash) as digest:
            snapshot = self.snapshot()
            self.check(snapshot)
            self.check(snapshot)
            self.assertEqual(digest.call_count, 1)

            hp, maximum = snapshot.context['powers'][0]
            snapshot.context['powers'][0] = (hp - 1, maximum)
            with self.assertRaisesRegex(ValueError, 'Sealed Youyu owner snapshot required'):
                self.check(snapshot)
            self.assertEqual(digest.call_count, 2)
            snapshot.context['powers'][0] = (hp, maximum)
            self.check(snapshot)
            self.assertEqual(digest.call_count, 2)


if __name__ == '__main__':
    unittest.main()
