"""第五阶段真实照性会话专项；通过结果由独立运行报告记录。

原生状态是明确的外部边界夹具，使用真实TerrainBridge.receive接收；不是实机采样结果。
只隔离临时存档根及注入真实文件提交故障，不替换资格检查、商城quote或D47 handler。
SupportedGenderSessionFixture可供矩阵复用；每个来源须携带实际scope和accepted sample。
"""
from copy import deepcopy
import hashlib
from pathlib import Path
import struct
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from build_create_role_probe import Reader, cs
from build_scene_probe import decode_scene
from cooldown_protocol import decode_cooldown
import family_protocol
import native_inventory_store
import native_mall_catalog
from career_session import create_career_handlers
from native_purchase_store import Offer
from native_role_face import (CHANGE_GENDER, CHANGE_GENDER_RESULT, GENDER_CHANGE_GENDERS,
                              REJECTED, gender_target_available)
from native_role_protocol import decode_create_request
from native_role_store import load_roles, save_roles
from npc_terrain import TerrainBridge
from static import test_career_session_integration as role_fixtures
from static import test_native_mall as mall_fixtures
from static.test_native_gifts import request as gift_use_request

PILL = 2490231
PRODUCTS = {2796: ('points', 0, 0), 2797: ('bound_points', 1, 1)}
FIXTURE_CONTRACT = {
    'schema': 'gender-supported-session-fixture-v1',
    'stage': 'parent_route_connected_execution_authorized',
    'execution_results': 'special_consumers_report.json; never inferred from this contract',
    'expected_supported_careers': [1, 2, 3, 5, 10],
    'positive_careers_in_this_suite': [1, 2, 3, 5, 10],
    'native_status_source': 'explicit_external_boundary_fixture_not_live_capture',
    'transport': 'TerrainBridge.receive -> player_sample(current scene/actor/map, fresh=True)',
    'callback': 'Mall.gender_change_check = Coordinator.gender_change_issue; None means eligible',
    'quote_keyword': 'gender_change_available',
    'session_unavailable_constant': 'native_mall_catalog.GENDER_CHANGE_SESSION_UNAVAILABLE',
    'unverified': ['live_native_memory_sampling', 'old_bound_native_entity_refresh',
                  'ship_asset_acquisition'],
}


class SupportedGenderSessionFixture:
    """可复用的真实登录/D47/商城临时会话；构造本身不购买或使用照性丹。"""

    def __init__(self, check, *, career=1):
        self.check = check
        self.case = role_fixtures.CareerSessionTests()
        self.case.setUp()
        check.addCleanup(self.case.tearDown)
        self.root = self.case.root
        self.roles_path = self.root / 'offline_roles.json'
        self.events = self.case.events
        self.bridge_time = [time.monotonic()]
        self.bridge_messages = []
        model = decode_create_request(role_fixtures.captured(0x2f8, 1))['model']
        reader = Reader(model)
        check.assertEqual(reader.model()[0], model)
        reader.end()
        # 用完整捕获model走原创建handler；不沿用旧helper裁剪可选数组的model。
        body = struct.pack('>I', self.case.uid) + cs('照性整链'.encode()) + model
        body += struct.pack('>ii', 0, career) + bytes(8)
        before = len(self.case.session.roles.roles)
        self.case.session.handle_request(0x2f8, role_fixtures.request(0x2f8, body))
        check.assertEqual(len(self.case.session.roles.roles), before + 1)
        role = dict(self.case.session.roles.roles[-1], level=160)
        check.assertEqual((role['career'], role['model']), (career, model.hex()))
        self.case.session.close()
        save_roles(self.roles_path, [role])
        self.actor = role['actor_id']
        self.initial = model
        self.old_gender, = struct.unpack_from('>i', model)
        target = next(value for value in GENDER_CHANGE_GENDERS[career] if value != self.old_gender)
        self.target = struct.pack('>i', target) + model[4:]
        self.session, self.terrain = self.open_session(role)
        check.assertTrue(gender_target_available(self.session.role))
        check.assertTrue(self.store.path.is_relative_to(self.root))
        check.assertEqual(self.count(), 0)

    @property
    def mall(self):
        return self.session.active[2]

    @property
    def store(self):
        return self.mall.store

    def wire(self, mid, body, *, tick=1, actor=None):
        actor = self.actor if actor is None else actor
        return struct.pack('>IIIIQI', 28 + len(body), mid, 0, tick, actor, mid) + body

    def open_session(self, role):
        terrain = TerrainBridge(clock=lambda: self.bridge_time[0])
        terrain.bind(self.bridge_messages.append)
        session = create_career_handlers(
            role_fixtures.CANDIDATE, lambda *a, **kw: self.events.append((a, kw)),
            terrain=terrain, partner_record_projection=role_fixtures.partner_record_projection)[0]
        self.check.addCleanup(session.close)
        self.case.login(session)
        self.selection_packets = self.case.select(session, role)
        self.check.assertFalse(session.scene_ready)
        mid = session.travel.location['map_id']
        self.ready_packets = session.handle_request(
            0xd47, self.wire(0xd47, struct.pack('>III', mid, 0, 0), actor=role['actor_id']))
        self.check.assertTrue(session.scene_ready)
        self.check.assertEqual(terrain.context,
                               dict(scene=session.npcs.scene, actor=str(role['actor_id']), map_id=mid))
        # 此阶段仅覆盖未绑定旧原生实体的角色；不会给既有owner强行换配置。
        for name in ('connection', 'puppet_runtime', 'puppet_bridge', 'puppet_owner',
                     '_career_puppet_owner', 'sister_owner', 'sister_runtime'):
            self.check.assertIsNone(getattr(session, name), name)
        self.check.assertEqual((session.base_profile['id'], session.profile['id']),
                               (role['career'], role['career']))
        return session, terrain

    def scope(self):
        return self.session.npcs.scene, self.actor, self.session.travel.location['map_id']

    def native_status(self):
        # bytes是受接收合同约束的边界夹具值，并非声称本次读取了原生内存。
        return dict(
            water=dict(known=True, value=False, status_enum=24, nodes=0, bytes=0,
                       reason='explicit dry transport fixture'),
            battle=dict(known=True, value=False, actor_state=0, bytes=298,
                        reason='explicit nonbattle transport fixture'),
            disguise=dict(known=True, value=False, encoded_byte=0xdb, bytes=1000,
                          reason='explicit original disguise predicate fixture'))

    def sample(self, status):
        scene, actor, map_id = self.scope()
        location = self.session.travel.location
        x, y, z, layer = (location[key] for key in ('x', 'y', 'z', 'layer'))
        return dict(kind='npc_player_sample', scene=scene, actor=str(actor), map_id=map_id,
                    position=[x, y, z, layer], physical_position=[x, y, 2*z], z_factor=2,
                    native_status=deepcopy(status))

    def accept(self, status):
        payload = self.sample(status)
        self.check.assertTrue(self.terrain.receive(payload))
        self.check.assertEqual(self.terrain.player_sample(*self.scope()), payload)
        return payload

    def eligible(self):
        self.accept(self.native_status())
        callback = self.mall.gender_change_check
        self.check.assertIs(callback.__self__, self.session)
        self.check.assertEqual(callback.__name__, 'gender_change_issue')
        self.check.assertIsNone(callback())

    def source(self):
        record = self.terrain.player_sample_record(*self.scope())
        return dict(
            fixture=str(Path(__file__).resolve()),
            fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            capture=str(role_fixtures.CANDIDATE),
            capture_sha256=hashlib.sha256(role_fixtures.CANDIDATE.read_bytes()).hexdigest(),
            original_full_model_sha256=hashlib.sha256(self.initial).hexdigest(),
            actor=self.actor, career=self.session.role['career'], scope=list(self.scope()),
            external_boundary_fixture=True, accepted_sample=record,
            scene_ready=self.session.scene_ready, old_native_entities_bound=False)

    def clear_sample(self):
        self.check.assertTrue(self.terrain.activate(*self.scope()))
        self.check.assertIsNone(self.terrain.player_sample(*self.scope()))

    def count(self):
        return sum(item.count for item in self.store.state.items if item.template_id == PILL)

    def saved(self):
        return (self.roles_path.read_bytes(), self.store.path.read_bytes(), deepcopy(self.store.state),
                deepcopy(self.session.role), dict(self.mall.items.bag.items))

    def row(self, product, quantity=1):
        currency, currency_id, flags = PRODUCTS[product]
        row = self.mall.catalog.products[product]
        self.check.assertEqual(row['items'], [dict(template_id=PILL, count=1)])
        self.check.assertEqual((row['currency_id'], row['bound'], row['effective_base_price']),
                               (currency_id, flags, 22800))
        return product, quantity, quantity*22800, currency_id

    def purchase_error(self, replies):
        reply, = [p for p in replies if role_fixtures.op(p) == 0x3a6c]
        return struct.unpack_from('>i', reply, 12)[0]

    def purchase_event(self):
        return next(fields for args, fields in reversed(self.events) if args == ('mall_purchase',))

    def buy(self, product, *, quantity=1, tick=10):
        self.eligible()
        before = dict(self.store.state.wallets)
        count = self.count()
        flags_before = {flag: sum(item.count for item in self.store.state.items
                                 if item.template_id == PILL and item.flags == flag) for flag in (0, 1)}
        packet = mall_fixtures.request([self.row(product, quantity)], tick=tick, actor=self.actor)
        replies = self.session.handle_request(0x3a6b, packet)
        self.check.assertEqual(self.purchase_error(replies), 0)
        self.check.assertTrue(self.purchase_event()['new_commit'])
        currency, _, flags = PRODUCTS[product]
        before[currency] -= 22800*quantity
        self.check.assertEqual(self.store.state.wallets, before)
        self.check.assertEqual(self.count(), count + quantity)
        flags_before[flags] += quantity
        self.check.assertEqual({flag: sum(item.count for item in self.store.state.items
                                if item.template_id == PILL and item.flags == flag) for flag in (0, 1)},
                               flags_before)
        return packet

    def gender_request(self, *, tick=20, model=None):
        model = self.target if model is None else model
        return self.wire(CHANGE_GENDER, model + struct.pack('>ii', PILL, 0), tick=tick)

    def gender_result(self, replies):
        reply, = [p for p in replies if role_fixtures.op(p) == CHANGE_GENDER_RESULT]
        self.check.assertEqual(int.from_bytes(reply[:4], 'big'), len(reply))
        actor, old, error = struct.unpack_from('>Qii', reply, 12)
        self.check.assertEqual(actor, self.actor)
        return old, error, reply[28:]

    def deadline_epoch(self):
        return self.store.wall_clock() + self.store.state.ready_at[PILL] - self.store.mono_clock()

    def assert_cooldown(self, replies):
        rows = [row for p in replies if role_fixtures.op(p) in (0x4268, 0x4269)
                for row in decode_cooldown(p)[1] if row.type == 2 and row.id == PILL]
        self.check.assertTrue(rows)
        for row in rows:
            self.check.assertEqual(row.total, 1800000)
            self.check.assertGreater(row.left, 0)
            self.check.assertLessEqual(row.left, row.total)

    def assert_projected(self, replies=None):
        gender, = struct.unpack_from('>i', self.target)
        self.check.assertEqual(self.session.role['model'], self.target.hex())
        role, = [row for row in load_roles(self.roles_path) if row['actor_id'] == self.actor]
        self.check.assertEqual(role['model'], self.target.hex())
        self.check.assertEqual(next(row for row in self.session.roles.roles
                                    if row['actor_id'] == self.actor)['model'], self.target.hex())
        self.check.assertIs(self.mall.role, self.session.role)
        holders = [self.session.base_profile, self.session.profile, self.session.active[0].profile,
                   self.session.active[1].profile, self.session.active[0].entry_skills.profile]
        for profile in holders:
            self.check.assertEqual((profile['id'], profile['_role_gender']),
                                   (self.session.role['career'], gender))
        self.check.assertEqual(self.session.team_member()['gender'], gender)
        self.check.assertEqual(self.mall.items.bag.effect_handler.ready_at[PILL],
                               self.store.state.ready_at[PILL])
        if replies is not None:
            self.check.assertEqual(self.gender_result(replies), (self.old_gender, 0, self.target))
            for packet in self.mall.snapshot_packets():
                self.check.assertTrue(packet in replies,
                                      f'missing native bag snapshot opcode={role_fixtures.op(packet):#x}')
            self.check.assertTrue(any(role_fixtures.op(p) == 0x515 for p in replies))
            self.assert_cooldown(replies)

    def cold_login(self):
        previous = self.mall.nonce
        self.session.close()
        role, = [row for row in load_roles(self.roles_path) if row['actor_id'] == self.actor]
        self.session, self.terrain = self.open_session(role)
        self.check.assertNotEqual(self.mall.nonce, previous)
        self.check.assertIsNone(self.terrain.player_sample(*self.scope()))
        # 冷重登不会继承旧样本；明确收到新样本前仍不合格。
        self.check.assertIsNotNone(self.mall.gender_change_check())

    def assert_unavailable(self, *, tick):
        why = self.mall.gender_change_check()
        self.check.assertIsInstance(why, str)
        self.check.assertTrue(why)
        for product in PRODUCTS:
            rows = ([self.row(product)], [self.row(product), (256, 1, 6800, 0)],
                    [(256, 1, 6800, 0), self.row(product)])
            for offset, cart in enumerate(rows):
                before = self.saved()
                raw = mall_fixtures.request(cart, tick=tick + product*10 + offset, actor=self.actor)
                replies = self.session.handle_request(0x3a6b, raw)
                self.check.assertNotEqual(self.purchase_error(replies), 0)
                self.check.assertEqual(self.purchase_event()['reason'],
                                       native_mall_catalog.GENDER_CHANGE_SESSION_UNAVAILABLE)
                self.check.assertFalse(self.purchase_event()['new_commit'])
                self.check.assertTrue(any(why.encode() in p for p in replies))
                self.check.assertEqual(self.saved(), before)
        before = self.saved()
        replies = self.session.handle_request(CHANGE_GENDER, self.gender_request(tick=tick))
        self.check.assertEqual(self.gender_result(replies), (self.old_gender, REJECTED, self.initial))
        self.check.assertTrue(any(why.encode() in p for p in replies))
        self.check.assertEqual(self.saved(), before)
        self.check.assertFalse(list(self.root.glob('*.pending.json')))


class GenderChangeSupportedSessionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = SupportedGenderSessionFixture(self)

    def positive_chain(self, product):
        f = self.fixture
        purchase = f.buy(product, quantity=2)
        before = f.saved()
        self.assertEqual(f.purchase_error(f.session.handle_request(0x3a6b, purchase)), 0)
        self.assertFalse(f.purchase_event()['new_commit'])
        self.assertEqual(f.saved(), before)
        live_role = f.session.role
        wallets = dict(f.store.state.wallets)
        request = f.gender_request()
        replies = f.session.handle_request(CHANGE_GENDER, request)
        f.assert_projected(replies)
        self.assertIs(f.session.role, live_role)
        self.assertEqual(f.count(), 1)
        self.assertEqual(f.store.state.wallets, wallets)
        deadline = f.store.state.ready_at[PILL]
        expiry = f.deadline_epoch()
        before = f.saved()
        event_count = sum(args == ('local_role_gender_change',) for args, _ in f.events)
        for _ in range(2):
            replay = f.session.handle_request(CHANGE_GENDER, request)
            self.assertEqual(f.gender_result(replay), (f.old_gender, 0, f.target))
            f.assert_cooldown(replay)
            self.assertEqual(f.store.state.ready_at[PILL], deadline)
            self.assertEqual(f.saved(), before)
        self.assertEqual(sum(args == ('local_role_gender_change',) for args, _ in f.events), event_count)
        # 有剩余真购丹且目标合法，但新使用必须被已有CD拒绝。
        fresh = f.gender_request(tick=21, model=f.initial)
        self.assertEqual(f.gender_result(f.session.handle_request(CHANGE_GENDER, fresh))[1], REJECTED)
        self.assertEqual(f.saved(), before)
        f.cold_login()
        scene, = [p for p in f.selection_packets if role_fixtures.op(p) == 0x3fd]
        self.assertEqual(decode_scene(scene)['career'], f.session.role['career'])
        self.assertIn(f.target, scene)
        f.assert_projected()
        self.assertEqual(f.count(), 1)
        self.assertEqual(f.store.state.wallets, wallets)
        self.assertAlmostEqual(f.deadline_epoch(), expiry, delta=.05)
        f.assert_cooldown([*f.selection_packets, *f.ready_packets])
        f.eligible()
        before = f.saved()
        # RoleFace回执含会话nonce；冷重登同包不得再次扣丹或延长CD。
        for raw in (request, fresh):
            self.assertEqual(f.gender_result(f.session.handle_request(CHANGE_GENDER, raw))[1], REJECTED)
            self.assertEqual(f.saved(), before)
            self.assertAlmostEqual(f.deadline_epoch(), expiry, delta=.05)

    def test_2796_points_unbound_purchase_use_projection_cold_login_cd_and_replay(self):
        self.positive_chain(2796)

    def test_2797_bound_points_bound_purchase_use_projection_cold_login_cd_and_replay(self):
        self.positive_chain(2797)

    def test_other_supported_careers_real_purchase_use_cold_login_and_replay(self):
        for career, product in ((2, 2796), (3, 2797), (5, 2796), (10, 2797)):
            with self.subTest(career=career, product=product):
                self.fixture = SupportedGenderSessionFixture(self, career=career)
                self.positive_chain(product)

    def test_native_transport_rejects_wrong_scene_actor_map_and_encoded_predicate(self):
        f = self.fixture
        f.clear_sample()
        good = f.sample(f.native_status())
        bad_status = f.native_status()
        bad_status['disguise']['value'] = True  # db只能表示明确未易容。
        for payload in (dict(good, scene=good['scene'] + '.old'),
                        dict(good, actor=str(f.actor + 1)),
                        dict(good, map_id=good['map_id'] + 1),
                        dict(good, native_status=bad_status)):
            with self.subTest(payload=payload):
                self.assertFalse(f.terrain.receive(payload))
                self.assertIsNone(f.terrain.player_sample(*f.scope()))
        f.eligible()
        self.assertEqual(f.source()['accepted_sample']['sample'], good)

    def test_missing_stale_battle_disguise_states_deny_buy_use_and_mixed_cart_atomically(self):
        f = self.fixture
        f.buy(2796)  # 拒绝用例实际持有从商城购得的丹，排除缺道具造成的伪通过。
        normal = f.session.handle_request(0x3a6b,
                    mall_fixtures.request([(256, 1, 6800, 0)], tick=40, actor=f.actor))
        self.assertEqual(f.purchase_error(normal), 0)
        cases = []
        for key in ('battle', 'disguise'):
            missing = f.native_status()
            del missing[key]
            cases.append((key + '_missing', missing))
        unknown_battle = f.native_status()
        unknown_battle['battle'] = dict(known=False, value=None, actor_state=None,
                                       bytes=0, reason='explicit unavailable battle fixture')
        cases.append(('battle_unknown', unknown_battle))
        battle = f.native_status()
        battle['battle'].update(value=True, actor_state=2)
        cases.append(('battle_true', battle))
        unknown_disguise = f.native_status()
        unknown_disguise['disguise'] = dict(known=False, value=None, encoded_byte=None,
                                          bytes=0, reason='explicit unavailable disguise fixture')
        cases.append(('disguise_unknown', unknown_disguise))
        for encoded in (0, 0xda, 0xdc):
            disguised = f.native_status()
            disguised['disguise'].update(value=True, encoded_byte=encoded)
            cases.append((f'disguise_true_{encoded}', disguised))
        for index, (name, status) in enumerate(cases):
            with self.subTest(state=name):
                f.accept(status)
                f.assert_unavailable(tick=100 + index)
        f.clear_sample()
        f.assert_unavailable(tick=120)
        f.accept(f.native_status())
        f.bridge_time[0] += 1.001
        self.assertIsNone(f.terrain.player_sample(*f.scope()))
        self.assertIsNotNone(f.terrain.player_sample(*f.scope(), fresh=False))
        f.assert_unavailable(tick=121)
        f.eligible()

    def test_real_created_team_denies_without_using_an_in_team_flag(self):
        f = self.fixture
        f.buy(2796)
        self.assertEqual(f.session.team.team_id, 0)
        replies = f.session.handle_request(0x23bd, f.wire(0x23bd, b'\1', tick=130))
        self.assertTrue(any(role_fixtures.op(p) == 0x23be for p in replies))
        self.assertNotEqual(f.session.team.team_id, 0)
        # 原规则非零team_id即组队，也包含真实建成的仅本人队伍。
        f.assert_unavailable(tick=131)
        group = f.session.team.team_id
        f.session.handle_request(0x2329, f.wire(0x2329, struct.pack('>Q', group), tick=132))
        self.assertEqual(f.session.team.team_id, 0)
        f.eligible()

    def test_actual_jiaren_appointment_ledger_denies_and_revocation_restores_eligibility(self):
        f = self.fixture
        f.buy(2797)
        self.assertIsNone(f.session.social.family_for(f.actor))
        leader_role = dict(f.session.role, actor_id=f.actor + 1, name='照性帮主')
        save_roles(f.roles_path, [dict(f.session.role), leader_role])
        leader, _ = f.open_session(leader_role)
        leader_store = leader.active[2].store
        # 明确临时前置资产：仅用于建立真实帮派/任命，不宣称建帮令取得链已验证。
        draft = deepcopy(leader_store.state)
        leader_store._deliver(draft, Offer('fixture.preowned-family-charter', 2002063, 1,
                                          'points', 0, 1), 1)
        draft.wallets['bound_silver'] = 150000
        leader_store._commit(draft)
        leader.active[2]._restore()
        for session in (f.session, leader):
            session.social.join_alliance(session.role['actor_id'], 5)
        guild = leader.social.create_family(
            leader_role['actor_id'], dict(name='照性前置帮派', word='照', logo=1, npc=0),
            request_key='a'*64)['family']['id']
        f.session.social.join_family(f.actor, guild, '')
        leader.social.join_list(leader_role['actor_id'], applicant_ids=[f.actor], agree=True,
                                request_key='b'*64)
        f.session.social.receive_reviews()
        for duty, tick in ((13, 140), (family_protocol.DUTY_MEMBER, 142)):
            body = struct.pack('>BiQ', duty, 1, f.actor)
            replies = leader.handle_request(family_protocol.SET_DUTY_REQ,
                       f.wire(family_protocol.SET_DUTY_REQ, body, actor=leader_role['actor_id'], tick=tick))
            self.assertIn(family_protocol.build_set_duty_result(), replies)
            family = f.session.social.family_for(f.actor)
            member, = [row for row in family['members'] if row['id'] == f.actor]
            self.assertEqual(member['duty'], duty)
            if duty == 13:
                self.assertEqual(leader_store.state.social['family_duties'][f'{f.actor:016x}'][0], duty)
                f.assert_unavailable(tick=141)
            else:
                self.assertNotIn(f'{f.actor:016x}', leader_store.state.social['family_duties'])
        f.eligible()

    def test_original_target_in_unsupported_career_does_not_grant_permission(self):
        f = SupportedGenderSessionFixture(self, career=0)
        f.accept(f.native_status())
        self.assertTrue(gender_target_available(f.session.role))
        f.assert_unavailable(tick=150)

    def test_inconsistent_live_main_career_projection_is_rejected_without_writes(self):
        f = self.fixture
        f.buy(2796)
        # 明确的损坏投影负例，不把它描述成原服已实现的辅修切换。
        with patch.dict(f.session.profile, id=2):
            self.assertEqual(f.session.role['career'], 1)
            f.assert_unavailable(tick=160)
        f.eligible()

    def test_failure_before_journal_keeps_paid_pill_then_real_request_can_retry(self):
        f = self.fixture
        f.buy(2796)
        raw = f.gender_request(tick=170)
        before = f.saved()
        replace = native_inventory_store.atomic_replace

        def fail_journal(source, target):
            if Path(target).name.endswith('.pending.json'):
                raise OSError('explicit pre-journal failure fixture')
            return replace(source, target)

        with patch.object(native_inventory_store, 'atomic_replace', side_effect=fail_journal):
            self.assertEqual(f.gender_result(f.session.handle_request(CHANGE_GENDER, raw))[1], REJECTED)
        self.assertEqual(f.saved(), before)
        self.assertEqual(f.count(), 1)
        self.assertFalse(list(f.root.glob('*.pending.json')))
        f.eligible()
        f.assert_projected(f.session.handle_request(CHANGE_GENDER, raw))
        self.assertEqual(f.count(), 0)

    def interrupted_inventory(self, product):
        f = self.fixture
        f.buy(product)
        raw = f.gender_request(tick=180)
        replace = native_inventory_store.atomic_replace

        def fail_inventory(source, target):
            if Path(target) == f.store.path:
                raise OSError('explicit post-journal inventory failure fixture')
            return replace(source, target)

        with patch.object(native_inventory_store, 'atomic_replace', side_effect=fail_inventory):
            replies = f.session.handle_request(CHANGE_GENDER, raw)
            self.assertFalse(any(role_fixtures.op(p) == CHANGE_GENDER_RESULT for p in replies))
            self.assertEqual(f.session.role['model'], f.initial.hex())
            self.assertEqual(f.session.profile['_role_gender'], f.old_gender)
            self.assertTrue(list(f.root.glob('*.pending.json')))
        return raw

    def test_real_session_poll_recovers_commit_and_publishes_all_profiles_once(self):
        f = self.fixture
        raw = self.interrupted_inventory(2796)
        deadline = f.store.state.ready_at[PILL]
        f.assert_projected(f.session.poll_replies())
        self.assertEqual(f.count(), 0)
        self.assertEqual(f.store.state.ready_at[PILL], deadline)
        self.assertFalse(list(f.root.glob('*.pending.json')))
        before = f.saved()
        events = sum(args == ('local_role_gender_change',) for args, _ in f.events)
        self.assertEqual(f.gender_result(f.session.handle_request(CHANGE_GENDER, raw))[1], 0)
        self.assertEqual(f.saved(), before)
        self.assertEqual(sum(args == ('local_role_gender_change',) for args, _ in f.events), events)

    def test_pending_journal_defers_buy_use_and_polls_then_publishes_before_fifo_once(self):
        f = self.fixture
        f.buy(2796)
        # 明确的既有礼包前置资产，仅验证延期使用；不声明该礼包获取链。
        draft = deepcopy(f.store.state)
        f.store._deliver(draft, Offer('fixture.preowned-fixed-box', 1410008, 1, 'points', 0, 1), 1)
        f.store._commit(draft)
        f.mall._restore()
        box, = [item for item in f.store.state.items if item.template_id == 1410008]
        buy = mall_fixtures.request([(256, 1, 6800, 0)], tick=191, actor=f.actor)
        use = gift_use_request(tick=192, slot=box.position, actor=f.actor)
        raw = f.gender_request(tick=190)
        wallets = dict(f.store.state.wallets)
        replace = native_inventory_store.atomic_replace

        def fail_inventory(source, target):
            if Path(target) == f.store.path:
                raise OSError('explicit sustained gender inventory failure fixture')
            return replace(source, target)

        with patch.object(native_inventory_store, 'atomic_replace', side_effect=fail_inventory):
            replies = f.session.handle_request(CHANGE_GENDER, raw)
            self.assertFalse(any(role_fixtures.op(p) == CHANGE_GENDER_RESULT for p in replies))
            self.assertIsNotNone(f.session.roles.face.gender_delivery)
            saved = f.saved()
            events = len(f.events)
            with patch.object(f.session, 'advance_ranking', wraps=f.session.advance_ranking) as ranking, \
                 patch.object(f.session.fashion_summons, 'poll', wraps=f.session.fashion_summons.poll) as ordinary_poll:
                self.assertEqual(f.session.handle_request(0x3a6b, buy), [])
                self.assertEqual(f.session.handle_request(0x3e80, use), [])
                for _ in range(2):
                    self.assertEqual(f.session.poll_replies(), [])
                ranking.assert_not_called()
                ordinary_poll.assert_not_called()
            self.assertEqual(len(f.session._gender_requests), 2)
            self.assertEqual(f.saved(), saved)
            self.assertEqual(len(f.events), events)
            self.assertEqual(f.session.role['model'], f.initial.hex())
            self.assertEqual(f.session.profile['_role_gender'], f.old_gender)
        expiry = f.deadline_epoch()
        replies = f.session.poll_replies()
        f.assert_projected(replies)
        self.assertIsNone(f.session.roles.face.gender_delivery)
        self.assertFalse(f.session._gender_requests)
        opcodes = [role_fixtures.op(p) for p in replies]
        self.assertLess(opcodes.index(CHANGE_GENDER_RESULT), opcodes.index(0x515))
        self.assertLess(opcodes.index(0x515), opcodes.index(0x3a6c))
        self.assertLess(opcodes.index(0x3a6c), opcodes.index(0x3e81))
        self.assertEqual(opcodes.count(0x3a6c), 1)
        self.assertEqual(opcodes.count(0x3e81), 1)
        self.assertEqual(f.purchase_error(replies), 0)
        result, = [p for p in replies if role_fixtures.op(p) == 0x3e81]
        self.assertEqual(struct.unpack_from('>i', result, 13)[0], 0)
        wallets['points'] -= 6800
        self.assertEqual(f.store.state.wallets, wallets)
        self.assertEqual(f.count(), 0)
        for template, count in ((1410008, 0), (180932, 1), (30106010, 1)):
            self.assertEqual(sum(item.count for item in f.store.state.items if item.template_id == template), count)
        saved = f.saved()
        for mid, packet in ((0x3a6b, buy), (0x3e80, use), (CHANGE_GENDER, raw)):
            f.session.handle_request(mid, packet)
            self.assertEqual(f.saved(), saved)
        f.session.poll_replies()
        self.assertEqual(f.saved(), saved)
        f.cold_login()
        f.assert_projected()
        self.assertEqual(f.store.state.wallets, wallets)
        self.assertEqual(f.count(), 0)
        self.assertAlmostEqual(f.deadline_epoch(), expiry, delta=.05)
        f.eligible()
        saved = f.saved()
        self.assertEqual(f.gender_result(f.session.handle_request(CHANGE_GENDER, raw))[1], REJECTED)
        self.assertEqual(f.saved(), saved)

    def test_cold_login_recovers_journal_without_second_charge_consumption_or_cd_extension(self):
        f = self.fixture
        raw = self.interrupted_inventory(2797)
        wallets = dict(f.store.state.wallets)
        expiry = f.deadline_epoch()
        f.cold_login()
        f.assert_projected()
        self.assertEqual(f.count(), 0)
        self.assertEqual(f.store.state.wallets, wallets)
        self.assertAlmostEqual(f.deadline_epoch(), expiry, delta=.05)
        self.assertFalse(list(f.root.glob('*.pending.json')))
        f.eligible()
        before = f.saved()
        self.assertEqual(f.gender_result(f.session.handle_request(CHANGE_GENDER, raw))[1], REJECTED)
        self.assertEqual(f.saved(), before)
        self.assertAlmostEqual(f.deadline_epoch(), expiry, delta=.05)


if __name__ == '__main__':
    unittest.main(verbosity=2)
