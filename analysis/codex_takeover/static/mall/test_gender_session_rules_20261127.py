"""照性资格：真实临时 social/队伍 owner 与 TerrainBridge 接受样本。"""
from copy import deepcopy
from contextlib import nullcontext
from pathlib import Path
import socket
import struct
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from gender_session_rules import SUPPORTED_CAREERS, unavailable_reason
from career_profiles import load_profiles
from native_fashion_spatial_cast import SpatialCast
from native_fashion_summons import FashionSummons
from native_gameplay import Skills
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseStore
from native_raid_team import RaidTeam, Registry
from native_role_store import save_roles
from native_social import NativeSocial
from native_solo_team import SoloTeam
from native_starlight_summons import StarlightSummons
from npc_terrain import TerrainBridge
from role_appearance_store import store_path


class GenderSessionRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = load_profiles(130)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.now = 5000.
        self.events = []
        self.roles = [dict(actor_id=0x1000000000001+i, name='资格角色'+str(i),
                           model=bytes(264).hex(), career=1, level=150,
                           map_id=10011, map_x=0, map_y=0, create_time=1) for i in range(2)]
        save_roles(self.root/'offline_roles.json', self.roles)
        policies = {2002063: ItemPolicy('normal', 99, allowed_flags=(0, 1))}
        self.malls = []
        self.socials = []
        for i, role in enumerate(self.roles):
            store = PurchaseStore(store_path(self.root, role['actor_id']), role['actor_id'], policies,
                                  initial_items=[NormalItem(2002063, 1000+i, 2, 0, flags=1)],
                                  initial_wallets={'bound_silver':100000, 'silver':200000},
                                  wall_clock=lambda:1800000000., mono_clock=lambda:self.now)
            store._commit(deepcopy(store.state))
            mall = NS(store=store, actor=role['actor_id'], nonce='gender-rules-session')
            self.malls.append(mall)
            self.socials.append(NativeSocial(mall, role, self.emit))
        self.c = NS(role=None, scene_ready=True, base_profile={'id':1}, profile={'id':1},
                    npcs=NS(scene='gender-rules-scene', map_id=10011),
                    travel=NS(location={'map_id':10011}), instance_id=0, shadow=None,
                    active=[NS(entry_skills=None), NS(), self.malls[1]],
                    team=None, social=None, session_nonce='gender-rules-session',
                    dungeon=None, yulingong_dungeon=None, world_mobs=None, player_combat=None,
                    connection=None, fashion_youyu=None)
        self.terrain = TerrainBridge(clock=lambda:self.now)
        self.terrain.bind(lambda message:None)
        self.c.fashion_summons = FashionSummons(self.c, self.terrain, self.emit, clock=lambda:self.now)
        self.c.starlight_summons = StarlightSummons(self.c, self.terrain, self.emit, clock=lambda:self.now)
        self.c.fashion_spatial = SpatialCast(self.c, self.terrain, self.emit, clock=lambda:self.now)
        self.select(1)

    def emit(self, event, **fields):
        self.events.append((event, fields))

    def member(self):
        role = self.c.role
        return dict(actor=role['actor_id'], name=role['name'], map_id=10011, instance=0,
                    x=0, y=0, hp=1000, max_hp=1000, mp=100, max_mp=100,
                    dingli=10, max_dingli=10, career=role['career'], level=role['level'],
                    gender=0, gongli=100, zhanli=100)

    def select(self, index):
        self.c.role = self.roles[index]
        self.c.social = self.socials[index]
        self.c.active[2] = self.malls[index]
        profile = deepcopy(self.profiles[self.c.role['career']])
        self.c.profile = self.c.base_profile = profile
        skills = Skills(ROOT/'player_speed_candidate.dat', self.emit, profile=profile,
                        actor=self.c.role['actor_id'], clock=lambda:self.now)
        skills.skillbar.root = self.root
        skills.skillbar.path = self.root/(str(self.c.role['actor_id'])+'.skillbar.json')
        self.c.active[0] = skills
        self.c.team = SoloTeam(self.c.role, self.c.session_nonce, self.member, self.emit, clock=lambda:self.now)
        self.terrain.activate(self.c.npcs.scene, self.c.role['actor_id'], self.c.travel.location['map_id'])
        self.accept()

    def payload(self):
        return dict(kind='npc_player_sample', scene=self.c.npcs.scene,
                    actor=str(self.c.role['actor_id']), map_id=self.c.travel.location['map_id'],
                    position=[0,0,500,0], physical_position=[0.,0.,1000.], z_factor=2,
                    native_status=dict(
                        water=dict(known=True, value=False, status_enum=24, nodes=0, bytes=0, reason='accepted fixture'),
                        battle=dict(known=True, value=False, actor_state=0, bytes=4, reason='accepted fixture'),
                        disguise=dict(known=True, value=False, encoded_byte=0xdb, bytes=1, reason='accepted fixture')))

    def accept(self, payload=None):
        value = self.payload() if payload is None else payload
        self.assertTrue(self.terrain.receive(value))
        return value

    def check(self, terrain=True):
        registry_lock = self.c.team.registry.lock if type(self.c.team) is RaidTeam else nullcontext()
        with registry_lock, self.socials[1].lock:
            return unavailable_reason(self.c, self.terrain if terrain else None)

    def bind_youyu(self):
        from fashion_youyu_cast import Casts
        from fashion_youyu_peers import Peers
        connection, peer = socket.socketpair()
        self.addCleanup(connection.close)
        self.addCleanup(peer.close)
        self.c.connection = connection
        self.c.team_member = self.member
        registry = Registry(clock=lambda:self.now, wall_clock=lambda:1800000000.)
        self.c.team = RaidTeam(registry, self.c, self.emit)
        mall = self.c.active[2]
        self.c.world_mobs = NS(c=self.c, mall=mall, store=mall.store,
                               active=lambda:True, state={'mobs':{}})
        owner = Casts(Peers(registry)).bind_session(self.c)
        self.assertIsNotNone(owner)
        self.assertIs(self.c.fashion_youyu, owner)
        self.assertEqual(self.c.team.own_membership()[0], 0)
        return owner

    def test_five_careers_pass_with_real_owners_and_accepted_sample_without_writes(self):
        self.assertEqual(SUPPORTED_CAREERS, {1,2,3,5,10})
        paths = [self.root/'offline_roles.json', *(mall.store.path for mall in self.malls)]
        before = [p.read_bytes() for p in paths]
        for career in sorted(SUPPORTED_CAREERS):
            with self.subTest(career=career):
                self.c.role['career'] = career
                self.select(1)
                self.assertIsNone(self.check())
        self.assertEqual([p.read_bytes() for p in paths], before)

    def test_excluded_careers_never_gain_access_from_a_false_native_sample(self):
        for career in (0,4,6,7,8,9,11,12,13):
            with self.subTest(career=career):
                self.c.role['career'] = career
                self.c.profile = self.c.base_profile = {'id':career}
                self.assertIn('门派', self.check())

    def test_role_scene_and_main_profile_must_be_ready_and_consistent(self):
        role = self.c.role
        self.c.role = None
        self.assertIn('选择角色', self.check())
        self.c.role = role
        self.c.scene_ready = False
        self.assertIn('场景', self.check())
        self.c.scene_ready = True
        for attr in ('base_profile', 'profile'):
            for value in (None, {'id':2}):
                with self.subTest(attr=attr, value=value):
                    setattr(self.c, attr, value)
                    self.assertIn('主激活门派', self.check())
                    setattr(self.c, attr, {'id':1})
        self.c.npcs.map_id += 1
        self.assertIn('行程', self.check())

    def test_bound_or_unknown_entity_owner_is_rejected_without_retiring_it(self):
        for attr in ('shadow','puppet_bridge','puppet_owner','_career_puppet_owner',
                     'career_image_owner','sister_owner','_career_changsheng_shadow_owner'):
            with self.subTest(owner=attr):
                owner = object()
                setattr(self.c, attr, owner)
                self.assertIn('职业实体', self.check())
                self.assertIs(getattr(self.c, attr), owner)
                setattr(self.c, attr, None)
        self.assertIsNone(self.check())

    def test_solo_team_one_member_is_still_a_team_and_nonce_is_checked(self):
        mid = 0x23bd
        raw = struct.pack('>IIIIQI',29,mid,0,0,self.c.role['actor_id'],mid)+b'\x01'
        self.c.team.handle_request(mid, raw)
        self.assertNotEqual(self.c.team.team_id, 0)
        self.assertIn('退出队伍', self.check())
        self.c.team.detach()
        self.assertIsNone(self.check())
        self.c.session_nonce = 'replaced-session'
        self.assertIn('队伍自身成员', self.check())

    def test_raid_membership_uses_real_socket_lease_and_one_person_room(self):
        connection, peer = socket.socketpair()
        self.addCleanup(connection.close)
        self.addCleanup(peer.close)
        self.c.connection = connection
        self.c.team_member = self.member
        registry = Registry(clock=lambda:self.now, wall_clock=lambda:1800000000.)
        self.c.team = team = RaidTeam(registry, self.c, self.emit)
        self.assertEqual(team.own_membership()[0], 0)
        self.assertIsNone(self.check())
        registry.create(team.lease)
        self.assertIn('退出队伍', self.check())
        self.c.session_nonce = 'replaced-session'
        self.assertIn('队伍自身成员', self.check())

    def test_missing_team_or_social_is_unknown_not_unrestricted(self):
        team = self.c.team
        self.c.team = None
        self.assertIn('队伍状态', self.check())
        self.c.team = team
        self.c.social = None
        self.assertIn('帮派身份', self.check())

    def test_actual_family_appointment_reads_own_member_duty_and_rechecks_changes(self):
        leader, member = self.socials
        for service in self.socials:
            service.join_alliance(service.actor, 5)
        family = leader.create_family(leader.actor, dict(name='资格帮派',word='测',logo=1,npc=0),request_key='a'*64)['family']
        member.join_family(member.actor, family['id'], '资格测试')
        leader.join_list(leader.actor, applicant_ids=[member.actor], agree=True, request_key='b'*64)
        member.receive_reviews()
        leader.set_family_duty([member.actor], 13, request_key='c'*64)
        actual = member.family_for(member.actor)
        self.assertEqual(next(m['duty'] for m in actual['members'] if m['id']==member.actor), 13)
        self.assertIn('卸任帮派佳人', self.check())
        self.select(0)
        self.assertIsNone(self.check())
        self.select(1)
        from family_protocol import DUTY_MEMBER
        leader.set_family_duty([member.actor], DUTY_MEMBER, request_key='d'*64)
        self.assertIsNone(self.check())

    def test_real_skill_and_entry_jobs_must_be_idle_without_cancelling_them(self):
        skills = self.c.active[0]
        job = object()
        skills.pending.append(job)
        self.assertIn('技能任务', self.check())
        self.assertEqual(skills.pending, [job])
        skills.pending.clear()
        self.assertIsNone(self.check())
        skills.entry_skills.pending = {}
        self.assertIn('技能任务', self.check())
        self.assertEqual(skills.entry_skills.pending, {})
        skills.entry_skills.pending = None
        self.assertIsNone(self.check())
        skills.entry_skills = None
        self.assertIsNone(self.check())

    def test_real_gaibang_paid_stage_must_finish(self):
        self.roles[1]['career'] = 3
        self.select(1)
        owner = self.c.active[0].gaibang_xp
        self.assertIsNotNone(owner)
        self.assertIsNone(self.check())
        owner.active = {}
        self.assertIn('技能任务', self.check())
        self.assertEqual(owner.active, {})
        owner.active = None
        self.assertIsNone(self.check())

    def test_real_fashion_and_child_jobs_or_entities_must_be_idle(self):
        fashion = self.c.fashion_summons
        child = fashion.child_delivery
        busy_fields = [(fashion, 'groups', {1:object()}),
                       (fashion, 'jinlan_fallbacks', {1:object()}),
                       (child, 'pending', [b'pending-delivery'])]
        busy_fields += [(fashion, name, object()) for name in (
            'pending', 'mahjong_seat', 'mahjong_watch', 'dance_offer', 'guest_performance',
            'feather_guest', 'star_member', 'swing_exit', 'sheyue_flight',
            'sheyue_guest_launch', 'bamboo_motion', 'child_companion')]
        busy_fields += [(child, name, object()) for name in ('target','sent','registered')]
        for owner, name, busy in busy_fields:
            with self.subTest(owner=type(owner).__name__, field=name):
                before = getattr(owner, name)
                setattr(owner, name, busy)
                self.assertIn('尚未闲置', self.check())
                self.assertIs(getattr(owner, name), busy)
                setattr(owner, name, before)
                self.assertIsNone(self.check())

    def test_real_starlight_and_spatial_jobs_must_be_idle(self):
        for owner, field, busy, reason in (
                (self.c.starlight_summons, 'groups', {1:object()}, '流星初许'),
                (self.c.starlight_summons, 'pending', {}, '流星初许'),
                (self.c.fashion_spatial, 'pending', {}, '时装位置任务')):
            with self.subTest(owner=type(owner).__name__, field=field):
                before = getattr(owner, field)
                setattr(owner, field, busy)
                self.assertIn(reason, self.check())
                self.assertIs(getattr(owner, field), busy)
                setattr(owner, field, before)
                self.assertIsNone(self.check())

    def test_history_binding_and_owners_without_gender_evidence_do_not_block(self):
        fashion = self.c.fashion_summons
        fashion.cooldowns[1] = self.now+1000
        fashion.seen[1] = 'old-request'
        fashion.performance_gcd = self.now+1000
        fashion.shared_group_records[1] = 'past-group'
        fashion.shangwan_cooldowns = ('past-scope', {1:self.now+1000})
        connection, peer = socket.socketpair()
        self.addCleanup(connection.close)
        self.addCleanup(peer.close)
        self.c.connection = connection
        fashion.child_delivery.bind()
        binding = fashion.child_delivery.binding
        self.assertIsNotNone(binding)
        fashion.child_delivery.next_follow = self.now+1000
        for name in ('partner_summons','shenbing_ground','shenbing_dabei','wenxin_trees',
                     'white_egret_summons'):
            setattr(self.c, name, NS(entity=object(), pending=object()))
        self.c.timed_appearance = NS(published={1:(self.now+1000, 1)})
        self.assertIsNone(self.check())
        self.assertIs(fashion.child_delivery.binding, binding)
        self.assertEqual(fashion.child_delivery.next_follow, self.now+1000)
        self.assertEqual(fashion.seen, {1:'old-request'})

    def test_bound_youyu_without_team_is_allowed_only_when_idle(self):
        owner = self.bind_youyu()
        self.assertTrue(owner.can_dispatch)
        self.assertIsNone(self.check())
        for name in ('root','current','delayed_child','child_placement','shuangfei_recovery',
                     'held_cast','held_retry_target','target_placement','_deferred_hand',
                     '_deferred_cancel_peer','follow_state','_cleanup','_deferred_cast'):
            with self.subTest(field=name):
                busy = object()
                setattr(owner, name, busy)
                self.assertIn('有鱼', self.check())
                self.assertIs(getattr(owner, name), busy)
                setattr(owner, name, None)
                self.assertIsNone(self.check())

    def test_youyu_active_and_reserved_transactions_are_rejected_without_clearing(self):
        owner = self.bind_youyu()
        tx = owner.tx
        job = object()
        tx.active = job
        self.assertIn('有鱼', self.check())
        self.assertIs(tx.active, job)
        tx.active = None
        self.assertIsNone(self.check())
        tx.manager.reserved[tx.lease.token] = job
        self.assertIn('有鱼', self.check())
        self.assertIs(tx.manager.reserved[tx.lease.token], job)
        tx.manager.reserved.clear()
        self.assertIsNone(self.check())

    def test_youyu_active_publication_blocks_but_retired_publication_does_not(self):
        from fashion_youyu_delivery import Publication
        owner = self.bind_youyu()
        publication = Publication('gender-publication', owner.tx.lease, {}, {}, None, None, {})
        owner.publication = publication
        self.assertIn('有鱼', self.check())
        self.assertTrue(publication.active)
        publication.active = False
        owner.manager.delivery.publications[publication.token] = publication
        self.assertIsNone(self.check())
        self.assertIs(owner.publication, publication)
        self.assertIn(publication.token, owner.manager.delivery.publications)

    def test_youyu_current_group_and_own_retirement_block_without_cleanup_queries(self):
        from fashion_youyu_groups import Group, Member, Retirement
        owner = self.bind_youyu()
        groups = owner.tx.manager.groups
        lease = owner.tx.lease
        member = Member(lease, id(owner.entry), (lease.actor,10011,self.c.npcs.scene,0), 'profile', (), None)
        group = Group('gender-group', 1, (member,), None)
        with patch.object(groups, 'cleanup', side_effect=AssertionError('资格读取不得cleanup')):
            groups.members[lease.token] = group.token
            groups.active[group.token] = group
            self.assertIn('有鱼', self.check())
            self.assertIs(groups.current(lease), group)
            groups.members.clear()
            groups.active.clear()
            self.assertIsNone(self.check())
            retirement = Retirement(group, 'leave', lease, {lease.token})
            groups.retirements[group.token] = retirement
            self.assertIn('有鱼', self.check())
            self.assertEqual(retirement.remaining, {lease.token})
            retirement.remaining = {'other-lease'}
            self.assertIsNone(self.check())
            self.assertEqual(retirement.remaining, {'other-lease'})
            self.assertIs(groups.retirements[group.token], retirement)

    def test_battle_and_disguise_must_both_be_known_and_false(self):
        payload = self.payload()
        del payload['native_status']
        self.accept(payload)
        self.assertIn('原生战斗状态', self.check())
        payload['native_status'] = None
        self.accept(payload)
        self.assertIn('原生战斗状态', self.check())
        for missing in ('battle', 'disguise'):
            with self.subTest(missing=missing):
                payload = self.payload()
                del payload['native_status'][missing]
                self.accept(payload)
                self.assertIn('尚未确认', self.check())
        for name, field in (('battle','actor_state'), ('disguise','encoded_byte')):
            with self.subTest(unknown=name):
                payload = self.payload()
                payload['native_status'][name].update(known=False, value=None, **{field:None})
                self.accept(payload)
                self.assertIn('尚未确认', self.check())
        payload = self.payload()
        payload['native_status']['battle'].update(value=True, actor_state=2)
        self.accept(payload)
        self.assertIn('战斗状态', self.check())
        payload = self.payload()
        payload['native_status']['disguise'].update(value=True, encoded_byte=0xda)
        self.accept(payload)
        self.assertIn('易容状态', self.check())
        self.accept()
        self.assertIsNone(self.check())

    def test_sample_freshness_and_scene_actor_map_binding_are_enforced_by_bridge(self):
        self.now += 1.
        self.assertIsNone(self.check())
        self.now += .001
        self.assertIn('新鲜原生状态', self.check())
        for changes in ({'scene':'old-scene'}, {'actor':str(self.c.role['actor_id']+1)}, {'map_id':10012}):
            payload = self.payload()
            payload.update(changes)
            self.assertFalse(self.terrain.receive(payload))
            self.assertIn('新鲜原生状态', self.check())
        self.assertIn('新鲜原生状态', self.check(terrain=False))
        self.accept()
        self.assertIsNone(self.check())

    def test_owned_public_combat_true_overrides_false_native_and_expires_without_mutation(self):
        from career_profiles import load_profiles
        from native_entry_skills import EntrySkills
        from native_career_public_combat import impact
        profile = dict(load_profiles(130)[1], _description_semantics_enabled=True)
        entry = EntrySkills(self.c.role['actor_id'], profile, clock=lambda:self.now)
        self.c.active[0].entry_skills = entry
        scope = (self.c.role['actor_id'],10011,self.c.npcs.scene,0)
        state = entry.fresh_state(scope)
        context = dict(scope=scope, now=self.now, private=False, target_generation=1,
                       root=10101001,flow=1,generation=1,ordinal=1,target=0x2000000001)
        impact(state, context, {'damage':1})
        self.malls[1].store._commit(deepcopy(self.malls[1].store.state))
        entry.scope, entry.state = scope, state
        before = deepcopy(entry.state)
        self.assertIn('战斗状态', self.check())
        self.assertEqual(entry.state, before)
        self.now += 10.
        self.accept()
        self.assertIsNone(self.check())
        self.assertEqual(entry.state, before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
