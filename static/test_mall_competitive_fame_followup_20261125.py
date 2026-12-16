"""名士票原资源契约及当前未接通消费链；全部角色存档位于系统临时目录。"""
from contextlib import redirect_stdout
from copy import deepcopy
from dataclasses import replace
from io import StringIO
from pathlib import Path
import hashlib
import json
import shutil
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static' / 'mall'))

import native_gameplay as gameplay
from dis_gfx_abc import dis
from inspect_gfx_abc import extract
from native_gifts import Gifts, runtime_catalog
from native_items import NormalItem, decode_use
from native_mall import Mall
from native_mall_catalog import MallCatalog
from static.test_native_gifts import request

ACTOR = 0x10000034FA033
TICKETS = (18031387, 18031388)
NOTICE = '名士堂计分尚未接通，道具已保留。'


class CompetitiveFameFollowupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.rules = runtime_catalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_text(encoding='utf8'))['items']
        cls.lua = (ROOT / 'static/social/alliance_Common_44582898.bin').read_text(encoding='utf8')
        with tempfile.TemporaryDirectory(prefix='fame_original_ui_') as tmp:
            path = Path(tmp) / 'AthleticServerUIPanel.bin'
            shutil.copyfile(ROOT / 'static/social/alliance_UI_55760635.bin', path)
            with redirect_stdout(StringIO()):
                extract(path)
            cls.abc = json.loads(path.with_suffix('.abc.json').read_text(encoding='utf8'))[0]['abc']

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='mall_competitive_fame_')
        self.addCleanup(self.tmp.cleanup)
        self.here = Path(self.tmp.name)
        self.patch_here = patch.object(gameplay, 'HERE', self.here)
        self.patch_here.start()
        self.addCleanup(self.patch_here.stop)
        self.events = []
        self.role = dict(actor_id=ACTOR, name='名士票核查', career=5, level=150)
        self.open('fame-session-one', seed=True)
        self.mall.persist()

    def open(self, nonce, *, seed=False):
        emit = lambda event, **data: self.events.append((event, data))
        self.items = gameplay.Items(ACTOR, emit)
        if seed:
            self.items.bag.items = {(2, 7 + n): NormalItem(tid, 0x7000000000003000 + n, 12000, 7 + n, flags=1)
                                    for n, tid in enumerate(TICKETS)}
        self.mall = Mall(self.items, nonce, emit, catalog=self.catalog, role=self.role)
        self.gifts = Gifts(self.mall, self.role, nonce, emit, catalog=self.rules)
        self.assertTrue(self.mall.store.path.is_relative_to(self.here))
        self.assertTrue(self.items.save_path.is_relative_to(self.here))

    def files(self):
        return {str(p.relative_to(self.here)): p.read_bytes() for p in self.here.rglob('*') if p.is_file()}

    def assert_pending_unchanged(self, packet):
        state = deepcopy(self.mall.store.state)
        bag = dict(self.items.bag.items)
        effect = self.items.bag.effect_handler
        powers, cooldowns = dict(effect.powers), dict(effect.ready_at)
        saved = self.files()
        # 对应 career_session 的已完成礼包重传、礼包消费和 active 背包处理层。
        self.assertIsNone(self.gifts.replay_request(packet))
        replies = self.gifts.handle_request(0x3E80, packet)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in replies], [0x1343, 0x3E81])
        self.assertIn(NOTICE.encode('utf8'), replies[0])
        use = decode_use(packet)
        source = bag[(use['container'], use['position'])]
        self.assertEqual(struct.unpack_from('>BiIi', replies[-1], 12),
                         (use['action'], -120008, source.template_id, use['callback']))
        for reply in replies:
            self.assertEqual(int.from_bytes(reply[:4], 'big'), len(reply))
        self.assertIsNone(self.items.handle_request(0x3E80, packet))
        self.assertIsNone(self.mall.handle_request(0x3E80, packet))
        self.assertEqual(self.mall.store.state, state)
        self.assertEqual(self.items.bag.items, bag)
        self.assertEqual((effect.powers, effect.ready_at), (powers, cooldowns))
        self.assertEqual(self.files(), saved)

    def test_original_rows_require_check_before_score_add(self):
        for tid in TICKETS:
            with self.subTest(ticket=tid):
                row = self.rows[str(tid)]
                self.assertEqual(row['condition'], 'return LuaDualAllianceFameScoreAddCheck(1*GetItemBatchUseCount())')
                self.assertEqual(row['other_effect'].strip(), 'LuaDualAllianceFameScoreAdd(1*GetItemBatchUseCount())')
                self.assertEqual(row['batch_max'], 9999)
                self.assertEqual(row['active_open'], 0)
                self.assertEqual(row['explain'], '使用获得1点名气，错过活动开放期无效')

    def test_original_season_mapping_is_not_a_calendar(self):
        self.assertIn('module("Logic.GamePlay.DualActivityCfg", package.seeall)', self.lua)
        for season, tid in enumerate(TICKETS, 1):
            self.assertIn('{seasonId=%d, itemId=%d}' % (season, tid), self.lua)
        self.assertIn('function GetFameRankRefreshFreqTick()', self.lua)
        self.assertIn('return 20 -- mean 2 seconds', self.lua)
        for key in ('iRank', 'iMenghui', 'strName', 'strFamilyName', 'iFame', 'arrRewards'):
            self.assertIn('key="' + key + '"', self.lua)

    def test_original_ui_queries_unlock_score_ticket_and_rank_separately(self):
        expected = {
            150: ('FamilyFameRankPage/::onRefreshBtnClicked', ('FetchFameAllianceData',)),
            153: ('FamilyFameRankPage/::SetData', ('bodyArr', 'selfArr')),
            157: ('FamilyFameRankPage/::UpdatePanel', ('GetFamilyFameRankData', 'bValidSeason')),
            169: ('FamilyFameRankPage_Empty/::UpdatePanel', ('GetFamilyFameUnlockData', 'iRemainedTime')),
            174: ('FamilyFameRankPanel/::UpdatePanel', ('IsFamilyFameUnlock', 'bUnLocked')),
            183: ('FamilyFameRewardPage/::UpdatePanel', ('GetMyFameData', 'iFame', 'iTicket')),
        }
        for mid, (owner, fields) in expected.items():
            with self.subTest(method=mid):
                self.assertEqual(self.abc['methods'][mid]['traits'], ['quicksilver.AthleticServer::' + owner])
                code = dis(self.abc, mid)
                for field in fields:
                    self.assertIn(repr(field), code)

    def test_runtime_has_producers_but_no_ticket_consumer_rule(self):
        for tid in TICKETS:
            with self.subTest(ticket=tid):
                self.assertNotIn(str(tid), self.rules['items'])
                self.assertNotIn(str(tid), self.rules['unsupported'])
                self.assertNotIn(tid, self.items.bag.consumables)
        for producer, ticket in ((18031390, 18031387), (18031391, 18031388)):
            row = self.rules['items'][str(producer)]
            self.assertEqual(row['mode'], 'native_weighted_pity')
            self.assertIn(dict(template_id=ticket, count=2, bound=True, binding=0), row['grants'])
        for producer, ticket in ((18031393, 18031387), (18031417, 18031388)):
            self.assertIn(dict(template_id=ticket, count=5, bound=True, binding=0),
                          self.rules['items'][str(producer)]['grants'])

    def test_single_and_batch_variants_do_not_consume_or_score(self):
        for slot, tid in enumerate(TICKETS, 7):
            for action, batch in ((3, 0), (3, 1), (3, 9999), (7, 1), (8, 1)):
                with self.subTest(ticket=tid, action=action, batch=batch):
                    self.assert_pending_unchanged(request(slot=slot, actor=ACTOR, action=action, batch=batch))

    def test_bound_and_unbound_tickets_remain_unchanged(self):
        for flags in (0, 1):
            self.items.bag.items = {key: replace(item, flags=flags) for key, item in self.items.bag.items.items()}
            self.mall.persist()
            for slot, tid in enumerate(TICKETS, 7):
                with self.subTest(ticket=tid, flags=flags):
                    self.assert_pending_unchanged(request(slot=slot, actor=ACTOR, batch=1))

    def test_retransmission_new_click_and_new_session_preserve_everything(self):
        for slot, tid in enumerate(TICKETS, 7):
            with self.subTest(ticket=tid):
                packet = request(tick=101, slot=slot, actor=ACTOR, batch=1)
                self.assert_pending_unchanged(packet)
                self.assert_pending_unchanged(packet)
                self.assert_pending_unchanged(request(tick=102, slot=slot, actor=ACTOR, batch=1))
                state, saved = deepcopy(self.mall.store.state), self.files()
                self.open('fame-session-two')
                self.assertEqual(self.mall.store.state, state)
                self.assertEqual(self.files(), saved)
                self.assert_pending_unchanged(packet)

    def test_unimplemented_use_never_attempts_a_commit(self):
        with patch.object(self.mall.store, '_commit', side_effect=AssertionError('unexpected fame commit')):
            for slot in (7, 8):
                self.assert_pending_unchanged(request(slot=slot, actor=ACTOR, batch=9999))


class OriginalFameNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.mall import emulate_empty_actor
        import current_listen_static
        cls.cpu_module = emulate_empty_actor
        cls.image = current_listen_static

    def test_saved_client_rtti_identifies_score_owner(self):
        image = self.image
        self.assertEqual(hashlib.sha256(image.DUMP).hexdigest(),
                         'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061')
        vtable = 0x56A5388
        locator = struct.unpack('<Q', image.rd(vtable - 8, 8))[0]
        type_rva = struct.unpack('<IIIIII', image.rd(locator, 24))[3]
        name = image.rd(image.IB + type_rva + 16, 100).split(bytes(1))[0]
        self.assertEqual(name, b'.?AVQSAthleticServerMgr@@')
        # 历史代码采样的构造函数绑定该vtable，初始化器将对象写入此全局。
        self.assertEqual(image.rd(0x2D66B7F, 7).hex(), '488d0502e89302')
        self.assertEqual(image.rd(0x1CA0B58, 7).hex(), '488905c1ffb404')
        self.assertEqual(image.rd(0x2D64C8E, 6).hex(), '8bbe2c010000')

    def test_saved_client_reads_season_inventory_and_sends_dedicated_rank_query(self):
        image = self.image
        calls = [i.op_str for i in image.MD.disasm(image.rd(0x2D64C66, 0xC2), 0x2D64C66)
                 if i.mnemonic == 'call']
        self.assertIn('0x2d68ac0', calls)
        self.assertIn('0x26776a0', calls)
        self.assertEqual(image.rd(0x2D68ADB, 6).hex(), '8b8114010000')
        self.assertEqual(image.rd(0x2D633C2, 5).hex(), 'ba6b670000')
        self.assertEqual(image.rd(0x2D633B8, 6).hex(), '41b904000000')
        self.assertEqual(image.rd(0x2D68CAE, 7).hex(), '4038b910010000')
        # bUnLocked除当前窗口外还经过下一期判断，不等同于bValidSeason。
        self.assertEqual(image.rd(0x2D64E5D, 7).hex(), '80b91001000000')
        self.assertEqual(image.rd(0x2D64E79, 7).hex(), '83bdf802000001')

    def test_saved_client_window_uses_strict_boundaries(self):
        module, image = self.cpu_module, self.image
        instruction = module.instruction

        def stop_at_window_end(address):
            if address == 0x2D67B58:
                return next(image.MD.disasm(bytes.fromhex('c3'), address, count=1))
            return instruction(address)

        # 只解释原窗口判定段；末端ret是测试停止点，不执行后续计时/请求。
        # 100/200等仅为合成边界，不能当作真实赛季日期或开放状态。
        expected = {99: None, 100: None, 101: (1, 100, 200), 199: (1, 100, 200),
                    200: None, 300: None, 301: (2, 300, 400), 399: (2, 300, 400), 400: None}
        for now, window in expected.items():
            with self.subTest(server_time=now):
                cpu = module.CPU(b'')
                owner = module.OUTPUT + 0x1000
                ids, starts, ends = (module.OUTPUT + n for n in (0x4000, 0x5000, 0x6000))
                cpu.put('rdi', owner)
                cpu.put('r9', now)
                for offset, value in ((0xC8, ids), (0xD0, ids + 8), (0xE0, starts), (0xF8, ends)):
                    cpu.write(owner + offset, value, 8)
                for pointer, values in ((ids, (1, 2)), (starts, (100, 300)), (ends, (200, 400))):
                    for index, value in enumerate(values):
                        cpu.write(pointer + index * 4, value, 4)
                cpu.write(owner + 0x110, 1, 1)
                cpu.write(owner + 0x114, 77, 8)
                cpu.write(owner + 0x11C, 666, 4)
                with patch.object(module, 'instruction', side_effect=stop_at_window_end):
                    cpu.run(0x2D67AD4)
                self.assertEqual(cpu.read(owner + 0x110, 1), int(window is not None))
                self.assertEqual(tuple(cpu.read(owner + offset, 4) for offset in (0x114, 0x118, 0x11C)),
                                 window or (0, 0, 0))


class OriginalFameWireFollowupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.mall import emulate_empty_actor
        import current_listen_static
        cls.cpu_module = emulate_empty_actor
        cls.image = current_listen_static

    def test_original_names_and_four_byte_request_encoder(self):
        module, image = self.cpu_module, self.image
        for address, text in ((92242336, b'[stFame_info_req]'),
                              (92242360, b'[stFame_info_rsp]'),
                              (91977416, b'[iReverse]')):
            self.assertEqual(image.rd(address, len(text) + 1), text + bytes(1))
        self.assertEqual(image.rd(0x1D51AB0, 5).hex(), 'ba6c670000')
        self.assertEqual(image.rd(0x1D51AA9, 7).hex(), '4c8d05506ca700')
        for value in (0, 0x12345678, 0xFFFFFFFF):
            with self.subTest(iReverse=value):
                cpu = module.CPU(b'')
                cpu.write(module.OUTPUT, 0x676B, 4)
                cpu.write(module.OUTPUT + 4, value, 4)
                cpu.write(module.STREAM, module.OUTPUT + 0x10000, 8)
                cpu.write(module.STREAM + 16, 8, 8)
                self.assertEqual(cpu.run(0x3CC1A10), (0, 8))
                self.assertEqual(cpu.bytes(module.OUTPUT + 0x10000, 8), struct.pack('>II', 0x676B, value))
        # iReverse是原字段名；本用例不为其赋予赛季、盟会或分页语义。

    def test_original_response_decodes_personal_rank_and_member_arrays(self):
        module = self.cpu_module
        empty = struct.pack('>7I', 0, 2, 1, 345, 0, 0, 0)
        cpu = module.CPU(empty)
        self.assertEqual(cpu.run(0x3CC0290), (0, len(empty)))
        self.assertEqual(cpu.read(module.OUTPUT + 0xC, 4), 345)
        wire = (struct.pack('>8I', 0, 2, 1, 345, 2, 7, 9, 1)
                + struct.pack('>IIQI', 2, 1, ACTOR, 88)
                + struct.pack('>IQI', 1, ACTOR + 1, 55))
        cpu = module.CPU(wire)
        self.assertEqual(cpu.run(0x3CC0290), (0, 68))
        fields = {0: (4, 0), 4: (4, 2), 8: (4, 1), 0xC: (4, 345),
                  0x10: (4, 2), 0x14: (4, 7), 0x18: (4, 9),
                  0x44: (4, 1), 0x48: (4, 2), 0x4C: (4, 1),
                  0x50: (8, ACTOR), 0x58: (4, 88), 0x1C8: (4, 1),
                  0x1CC: (8, ACTOR + 1), 0x1D4: (4, 55)}
        for offset, (size, value) in fields.items():
            with self.subTest(memory_offset=hex(offset)):
                self.assertEqual(cpu.read(module.OUTPUT + offset, size), value)
        self.assertNotEqual(len(wire), 0x8D4)  # 内存布局大小不是变长wire长度。

    def test_original_response_array_bounds_are_codec_bounds(self):
        module = self.cpu_module
        cases = ((struct.pack('>5I', 0, 2, 1, 345, 13), 0xFFFFFFF9),
                 (struct.pack('>6I', 0, 2, 1, 345, 0, 4), 0xFFFFFFF9),
                 (struct.pack('>7I', 0, 2, 1, 345, 0, 0, 151), 0xFFFFFFF9),
                 (struct.pack('>7I', 0, 2, 1, 345, 0, 0, 0)[:-1], 0xFFFFFFFE))
        for wire, expected in cases:
            with self.subTest(wire=wire.hex()):
                self.assertEqual(module.CPU(wire).run(0x3CC0290)[0], expected)
        # 12/3/150分别限制响应数组，不能解释为名气封顶或票据使用上限。

    def test_original_network_handler_overwrites_score_only_on_success(self):
        module, image = self.cpu_module, self.image
        instruction = module.instruction
        owner = module.OUTPUT + 0x1000

        class HandlerCPU(module.CPU):
            def bytes(self, address, size):
                if address == 0x67F0B20:
                    return owner.to_bytes(8, 'little')[:size]
                return super().bytes(address, size)

        def stop_before_ui(address):
            if address == 0x27C872B:
                return next(image.MD.disasm(bytes.fromhex('c3'), address, count=1))
            return instruction(address)

        for result in (0, 0xFFFFFFFF):
            with self.subTest(iRet=result):
                cpu = HandlerCPU(b'')
                cpu.write(module.OUTPUT, 0x676C, 4)
                for index in range(0x8D4):
                    cpu.write(module.OUTPUT + 4 + index, index % 251, 1)
                    cpu.write(owner + 0x120 + index, 0xA5, 1)
                cpu.write(module.OUTPUT + 4, result, 4)
                cpu.write(module.OUTPUT + 0x10, 345, 4)
                cpu.write(owner + 0x12C, 999, 4)
                before = cpu.bytes(owner + 0x120, 0x8D4)
                payload = cpu.bytes(module.OUTPUT + 4, 0x8D4)
                # 原复制入口继续解释；成功后在UI调用前合成ret停止。
                with patch.object(module, 'instruction', side_effect=stop_before_ui):
                    cpu.run(0x27C8700)
                self.assertEqual(cpu.bytes(owner + 0x120, 0x8D4), payload if result == 0 else before)
                self.assertEqual(cpu.read(owner + 0x12C, 4), 345 if result == 0 else 999)


class CompetitiveFameTopResponseFollowupTests(unittest.TestCase):
    def test_top_level_pending_feedback_preserves_batch_binding_retransmission_and_cold_relogin(self):
        from static.test_career_session_integration import CareerSessionTests, CANDIDATE
        from native_local_server import ReplaySession
        fixture = CareerSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        session = fixture.session
        self.addCleanup(session.close)
        role = dict(session.roles.roles[0])
        fixture.select(session, role)
        mall = session.active[2]
        sources = [NormalItem(tid, 0x7000000000003000 + n * 2 + bound, 12000,
                              7 + n * 2 + bound, flags=bound)
                   for n, tid in enumerate(TICKETS) for bound in (0, 1)]
        mall.items.bag.items = {(i.container, i.position): i for i in sources}
        mall.persist()
        self.assertTrue(mall.store.path.is_relative_to(fixture.root))
        self.assertTrue(Path(fixture.root).is_relative_to(Path(tempfile.gettempdir())))
        stamp = mall.store.wall_clock()
        requests = []
        for source in sources:
            for index, (action, batch) in enumerate(((3, 0), (3, 1), (3, 9999), (7, 9999), (8, 1))):
                raw = request(slot=source.position, actor=role['actor_id'], action=action, batch=batch,
                              tick=101 + index * 2)
                raw = raw[:-4] + struct.pack('>i', 73 if source.flags else -73)
                clicked = raw[:12] + struct.pack('>I', 102 + index * 2) + raw[16:]
                requests.append((source, raw, clicked))
        results = {}
        for phase in ('first_session', 'cold_relogin'):
            if phase == 'cold_relogin':
                session.close()
                session = fixture.fresh()
                self.addCleanup(session.close)
                fixture.login(session)
                loaded_role, = session.roles.roles
                fixture.select(session, loaded_role)
                mall = session.active[2]
                self.assertEqual(session.role['actor_id'], role['actor_id'])
            self.assertEqual({i for i in mall.store.state.items if i.template_id in TICKETS}, set(sources))
            replay = ReplaySession(CANDIDATE, handlers=[session])
            with patch.object(mall.store, 'wall_clock', return_value=stamp):
                session.advance_ranking()  # 先完成请求入口共有的周期榜初始化，再比较使用副作用。
                before = deepcopy(mall.store.state)
                bag, selected_role = dict(mall.items.bag.items), deepcopy(session.role)
                saved = {str(p.relative_to(fixture.root)): p.read_bytes()
                         for p in fixture.root.rglob('*') if p.is_file()}
                with patch.object(mall.store, '_commit', side_effect=AssertionError('unexpected fame commit')) as commit:
                    for source, raw, clicked in requests:
                        for packet in (raw, raw, clicked):
                            with self.subTest(phase=phase, ticket=source.template_id, bound=source.flags,
                                              action=packet[28], batch=decode_use(packet)['batch']):
                                replies = replay.respond(packet)
                                self.assertEqual([int.from_bytes(p[4:8], 'big') for p in replies], [0x1343, 0x3E81])
                                self.assertIn(NOTICE.encode('utf8'), replies[0])
                                self.assertEqual(struct.unpack_from('>BiIi', replies[-1], 12),
                                                 (packet[28], -120008, source.template_id, decode_use(packet)['callback']))
                                for reply in replies:
                                    self.assertEqual(int.from_bytes(reply[:4], 'big'), len(reply))
                                if phase == 'first_session':
                                    results[packet] = replies
                                else:
                                    self.assertEqual(replies, results[packet])
                                self.assertEqual(mall.store.state, before)
                                self.assertEqual(mall.items.bag.items, bag)
                                self.assertEqual(session.role, selected_role)
                    self.assertEqual(commit.call_count, 0)
                self.assertEqual({str(p.relative_to(fixture.root)): p.read_bytes()
                                  for p in fixture.root.rglob('*') if p.is_file()}, saved)


if __name__ == '__main__':
    unittest.main(verbosity=2)
