"""真实临时 Coordinator/Store/CommandBus/LiveGM 的装备事务专项。

--check 只解析源码和检查接入接口，不导入会话引擎或构造 Coordinator。
实际运行只有一个串行用例、一个临时角色；冷重连先关闭原 Coordinator。
只 seed 初始凭证和余额。业务全部经过真实 GM 队列，原子写失败和提交后
队列确认失败分别注入实际存档替换点、CommandBus.finish，不伪造业务结果。
不启动客户端，不读取真实角色存档，不改生产源码。
"""
import ast
import copy
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch


CORE = Path(__file__).resolve().parents[2]
SOURCE_FILES = (
    'static/yulingong/test_yulingong_gear_session.py',
    'static/yulingong/test_yulingong_local_playthrough.py',
    'static/yulingong/test_yulingong_session.py',
    'native_yulingong.py', 'gm_core.py', 'yulingong_gear.py',
    'yulingong_plans.py', 'yulingong_state.py', 'career_session.py',
    'native_purchase_store.py', 'native_growth_profile.py',
    'additional_attributes.py', 'yulingong_growth.py', 'yulingong_imprints.py',
    'static/yulingong/gear_catalog.json', 'static/yulingong/zhanli_catalog.json',
)


def source_fingerprints():
    return {name: hashlib.sha256((CORE / name).read_bytes()).hexdigest()
            for name in SOURCE_FILES}


def check_prepared():
    requirements = {
        'static/yulingong/test_yulingong_local_playthrough.py':
            {'setUp', 'relog', 'seed_materials', 'snapshot', 'assert_unchanged'},
        'native_yulingong.py': {'gm_gear', 'gm_plans', '_campaign_action'},
        'gm_core.py': {'validate_command', 'submit', 'process', 'finish', 'poll'},
        'yulingong_gear.py': {'initial', 'validate_gear', 'panel_snapshot', 'sources'},
        'yulingong_plans.py': {'save', 'load', 'sources', 'referenced_guids', 'rating'},
        'yulingong_state.py': {'validate_local'},
        'career_session.py': {'compose_live_profile', 'install_yulingong_profile'},
        'native_purchase_store.py': {'_replace_purchase_bytes', '_commit', 'inventory_guids'},
    }
    ast.parse(Path(__file__).read_text(encoding='utf-8'))
    for filename, required in requirements.items():
        tree = ast.parse((CORE / filename).read_text(encoding='utf-8-sig'))
        present = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
        missing = required - present
        if missing:
            raise AssertionError(f'{filename}: missing interfaces {sorted(missing)}')
    print(json.dumps(dict(status='prepared_not_run', session_executed=False,
                          inspected=list(requirements), test_cases=1,
                          coverage=['exchange', 'voucher_open', 'polish', 'quench',
                                    'decompose', 'four_yufu_fusion', 'selected_plan_live_profile',
                                    'same_id_replay', 'disk_write_failure',
                                    'committed_pending_receipt_cold_reconnect']),
                     ensure_ascii=False), flush=True)


class GearSessionTests(unittest.TestCase):
    def setUp(self):
        # 会话与资源导入延后；--check 和测试发现均不会构造重型会话。
        sys.path[:0] = [str(CORE), str(CORE / 'static')]
        from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture
        import gm_core
        import yulingong_gear
        import yulingong_plans
        from additional_attributes import definitions
        from native_items import EquipmentItem

        self.gear = yulingong_gear
        self.plans = yulingong_plans
        self.gm_core = gm_core
        self.EquipmentItem = EquipmentItem
        self.attr_indices = {suffix: int(definitions()['E_RES_ATTR_' + suffix]['Id']) - 1
                             for suffix in ('WAIGONG_ATK_MIN', 'WAIGONG_ATK_MAX')}
        self.fixture = LocalCoordinatorFixture()
        self.addCleanup(self.fixture.doCleanups)
        self.started = time.monotonic()
        self.fixture.setUp()
        self.serial = 0
        self.root = self.fixture.game.fixture.f.root.resolve()
        self.assertTrue(self.store.path.resolve().is_relative_to(self.root))
        self.assertTrue(self.c.gm.bus.path.resolve().is_relative_to(self.root))
        self.assertIs(self.c.gm.coordinator, self.c)
        print(f'Temporary gear session root: {self.root}', flush=True)

    @property
    def c(self):
        return self.fixture.c

    @property
    def store(self):
        return self.fixture.store

    def command_id(self):
        self.serial += 1
        return f'{self.serial:032x}'

    def poll(self):
        self.c.gm.next_poll = 0
        return self.c.gm.poll()

    def submit(self, command, request_id):
        self.gm_core.validate_command(command, self.c.active[2].catalog.policies)
        self.c.gm.bus.submit(self.fixture.actor, command, request_id)
        return self.poll()

    def execute(self, action, operation, *, replay=False, request_id=None, **fields):
        command = dict(action=action, operation=operation, **fields)
        request_id = self.command_id() if request_id is None else request_id
        packets = self.submit(command, request_id)
        row = self.c.gm.bus.get(request_id)
        self.assertEqual(row['state'], 'applied', row)
        result = json.loads(row['result'])
        self.assertEqual(self.store.state.gm_history[request_id]['command'], command)
        self.fixture.assert_local_notice(packets)
        saved = self.fixture.assert_saved()
        self.assertEqual(saved['gm_history'][request_id], self.store.state.gm_history[request_id])
        self.assert_profile_installed()
        if replay:
            before = self.fixture.snapshot()
            profile = copy.deepcopy(self.c.profile)
            receipt = copy.deepcopy(self.store.state.gm_history[request_id])
            self.submit(command, request_id)
            self.assertEqual(self.c.gm.bus.get(request_id)['state'], 'applied')
            self.fixture.assert_unchanged(before)
            self.assertEqual(self.c.profile, profile)
            self.assertEqual(self.store.state.gm_history[request_id], receipt)
        self.checkpoint(operation, request_id=request_id)
        return result['outcome']

    def gear_command(self, operation, **fields):
        return self.execute('yulingong_gear', operation, **fields)

    def plan_command(self, operation, plan_slot, **fields):
        return self.execute('yulingong_plans', operation, plan_slot=plan_slot, **fields)

    def item(self, guid):
        matches = [i for i in self.store.state.items if str(i.guid) == guid]
        self.assertEqual(len(matches), 1, guid)
        return matches[0]

    def target(self, guid):
        item = self.item(guid)
        self.assertEqual(item.container, 2)
        self.assertLess(item.position, self.store.state.bag_slots)
        return dict(item_guid=str(item.guid), bag_pos=item.position)

    def material(self, tid):
        return self.gear.panel_snapshot(self.store.state)['materials'][str(tid)]['count']

    def local(self):
        return self.store.state.travel['yulingong']['local']

    def stats(self):
        return copy.deepcopy({key: self.c.profile[key] for key in ('primary', 'fight', 'powers')})

    def business(self):
        state = self.store.state
        # Store 落盘会按格位排序；按真实 GUID 对齐，仍比较全部物品字段。
        return copy.deepcopy(dict(items=sorted(state.items, key=lambda item: item.guid),
                                  equipped=sorted(state.equipped, key=lambda item: item.guid),
                                  wallets=state.wallets, next_guid=state.next_guid,
                                  receipts=state.receipts, gm_history=state.gm_history,
                                  gear=self.local()['gear'], plans=self.local()['plans'],
                                  forge=self.local()['forge']))

    def assert_profile_installed(self):
        self.assertEqual(self.c.active[1].profile['fight'], self.c.profile['fight'])
        self.assertEqual(self.c.gm.profile['fight'], self.c.profile['fight'])
        self.assertEqual(self.c.profile['_yulingong_local']['instance'],
                         self.store.state.travel['instance']['id'])

    def assert_selected_sources(self, card_guids, yufu_guids, empty_stats):
        self.assert_profile_installed()
        loadout = self.c.profile['_yulingong_local']['loadout']
        self.assertEqual(loadout['card_guids'], card_guids)
        self.assertEqual(loadout['yufu_guids'], yufu_guids)
        expected = self.gear.sources(self.store.state, card_guids, yufu_guids)
        # 本专项初始 forge 为空，精确检查 gear sources 只出现一份。
        self.assertEqual(loadout['sources'], expected['sources'])
        live = self.c.profile['_yulingong_local']['sources']
        for row in expected['sources']:
            self.assertEqual(sum(r['source_key'] == row['source_key'] for r in live), 1)
        primary = [empty_stats['primary'][i] + sum(r['primary'][i] for r in expected['sources'])
                   for i in range(6)]
        self.assertEqual(self.c.profile['primary'], primary)

    def checkpoint(self, stage, **extra):
        print(json.dumps(dict(stage=stage, elapsed_seconds=round(time.monotonic()-self.started, 2),
                              wallet=self.store.state.wallets[self.gear.CURRENCY],
                              roll=self.local().get('gear', self.gear.initial())['roll'],
                              save_sha256=hashlib.sha256(self.store.path.read_bytes()).hexdigest(),
                              **extra), ensure_ascii=False), flush=True)

    @contextmanager
    def stage(self, *, stage):
        print(json.dumps(dict(stage_begin=stage,
                              elapsed_seconds=round(time.monotonic()-self.started, 2)),
                         ensure_ascii=False), flush=True)
        yield

    def test_real_transactions_profile_failures_receipts_and_cold_reconnect(self):
        with self.stage(stage='initial_inputs_only'):
            self.fixture.seed_materials({19551: 1, 19601: 4}, balance=50000)
            self.assertEqual(self.local().get('gear', self.gear.initial()), self.gear.initial())
            cat = self.gear.catalog()
            self.assertFalse(any(type(i) is self.EquipmentItem and
                                 str(i.template_id) in (cat['cards'] | cat['yufu'])
                                 for i in self.store.state.items))
            self.assertEqual((self.material(19000), self.material(19699)), (0, 0))
            self.fixture.game.enter(self.c)
            self.assertTrue(self.c.scene_ready)
            initial_coins = self.store.state.wallets[self.gear.CURRENCY]
            self.plan_command('save', 1, slots={}, name='空装基线')
            self.plan_command('load', 1, replay=True)
            empty_stats = self.stats()
            self.assertEqual(self.c.profile['_yulingong_local']['loadout']['active_guids'], [])

        with self.stage(stage='real_exchange_and_voucher_open'):
            self.gear_command('exchange', kind='19000', count=50, replay=True)
            self.gear_command('exchange', kind='19699', count=10, replay=True)
            active = self.gear_command('exchange', kind='active', count=1, replay=True)
            active_guid = active['item_guid']
            self.assertIs(type(self.item(active_guid)), self.EquipmentItem)
            self.assertEqual(self.store.state.wallets[self.gear.CURRENCY], initial_coins-1600)
            voucher = next(i for i in self.store.state.items if i.template_id == 19551)
            opened = self.gear_command('open', **self.target(str(voucher.guid)), replay=True)
            card_guid = opened['item_guid']
            card_item = self.item(card_guid)
            self.assertIs(type(card_item), self.EquipmentItem)
            self.assertGreater(card_item.guid, 2**53)
            self.assertEqual(cat['cards'][str(card_item.template_id)]['quality'], 1)
            yufu_voucher = next(i for i in self.store.state.items if i.template_id == 19601)
            inputs = []
            for index in range(4):
                result = self.gear_command('open', **self.target(str(yufu_voucher.guid)),
                                           replay=index == 0)
                inputs.append(result['item_guid'])
            self.assertFalse(any(i.template_id in (19551, 19601) for i in self.store.state.items))
            self.assertEqual(self.stats(), empty_stats, '未装配物品不应增加真实 profile')

        with self.stage(stage='selected_yufu_changes_actual_profile'):
            self.plan_command('save', 2, slots={'active:1': active_guid}, name='主动本地被动')
            self.plan_command('load', 2, replay=True)
            expected_fight = empty_stats['fight'][:]
            for index in self.attr_indices.values():
                expected_fight[index] += 100
            self.assertEqual(self.c.profile['fight'], expected_fight)
            self.assert_selected_sources([], [active_guid], empty_stats)
            active_stats = self.stats()
            self.plan_command('load', 1)
            self.assertEqual(self.stats(), empty_stats)
            self.plan_command('load', 2)
            self.assertEqual(self.stats(), active_stats, '切换不能累积被动')

        with self.stage(stage='selected_card_polish_and_quench'):
            slot = cat['cards'][str(card_item.template_id)]['slot']
            self.plan_command('save', 3, slots={f'card:{slot}': card_guid,
                                               'active:1': active_guid}, name='战牌与羽符')
            self.plan_command('load', 3)
            self.assert_selected_sources([card_guid], [active_guid], empty_stats)
            before = self.stats()
            result = self.gear_command('polish', **self.target(card_guid),
                                       material_count=50, replay=True)
            self.assertEqual((result['record']['level'], result['record']['exp']), (6, 0))
            self.assertEqual(result['record']['spent_materials'], {'19000': 50})
            self.assertEqual(self.material(19000), 0)
            self.assertNotEqual(self.stats(), before)
            self.assert_selected_sources([card_guid], [active_guid], empty_stats)
            before = self.stats()
            result = self.gear_command('quench', **self.target(card_guid), replay=True)
            self.assertTrue(result['success'])  # 源表白牌第一阶为100%，不重试抽结果。
            self.assertEqual(result['record']['quench'], 1)
            self.assertEqual(result['record']['spent_materials'], {'19000': 50, '19699': 10})
            self.assertEqual(self.material(19699), 0)
            self.assertNotEqual(self.stats(), before)
            self.assert_selected_sources([card_guid], [active_guid], empty_stats)

        with self.stage(stage='protected_card_and_atomic_decomposition'):
            command = dict(action='yulingong_gear', operation='decompose', **self.target(card_guid))
            request_id = self.command_id()
            before = self.fixture.snapshot()
            profile = copy.deepcopy(self.c.profile)
            self.submit(command, request_id)
            self.assertEqual(self.c.gm.bus.get(request_id)['state'], 'error')
            self.assertNotIn(request_id, self.store.state.gm_history)
            self.fixture.assert_unchanged(before)
            self.assertEqual(self.c.profile, profile)
            self.plan_command('save', 3, slots={'active:1': active_guid}, name='释放战牌引用')
            self.assertEqual(self.stats(), active_stats)
            forge = copy.deepcopy(self.local()['forge'])
            result = self.gear_command('decompose', **self.target(card_guid), replay=True)
            self.assertEqual(result['refunded'], {'19000': 51, '19699': 10})
            self.assertFalse(any(str(i.guid) == card_guid for i in self.store.state.items))
            self.assertNotIn(card_guid, self.local()['gear']['items'])
            self.assertEqual((self.material(19000), self.material(19699)), (51, 10))
            self.assertEqual(self.local()['forge'], forge)
            self.assertEqual(self.stats(), active_stats)

        with self.stage(stage='real_four_yufu_fusion'):
            coins = self.store.state.wallets[self.gear.CURRENCY]
            roll = self.local()['gear']['roll']
            result = self.gear_command('fuse', items=[self.target(guid) for guid in inputs], replay=True)
            self.assertEqual(len(result['outputs']), 1)
            self.assertEqual(set(result['removed_guids']), set(inputs))
            output = self.item(result['outputs'][0]['item_guid'])
            self.assertIs(type(output), self.EquipmentItem)
            self.assertIn(str(output.template_id), cat['yufu'])
            self.assertIn(cat['yufu'][str(output.template_id)]['quality'], (1, 2))
            self.assertEqual(self.local()['gear']['roll'], roll+1)
            self.assertEqual(self.store.state.wallets[self.gear.CURRENCY], coins)
            self.assertEqual(self.stats(), active_stats)

        with self.stage(stage='actual_store_write_failure_then_new_request'):
            command = dict(action='yulingong_gear', operation='exchange', kind='19000', count=2)
            failed_id = self.command_id()
            before = self.fixture.snapshot()
            profile = copy.deepcopy(self.c.profile)
            label = 'isolated gear atomic save failure'

            def fail_save(path, _data):
                self.assertEqual(Path(path).resolve(), self.store.path.resolve())
                raise OSError(label)

            with patch('native_purchase_store._replace_purchase_bytes', side_effect=fail_save) as failure:
                self.submit(command, failed_id)
            self.assertEqual(failure.call_count, 1)
            row = self.c.gm.bus.get(failed_id)
            self.assertEqual(row['state'], 'error', row)
            self.assertIn(label, json.loads(row['result'])['message'])
            self.assertNotIn(failed_id, self.store.state.gm_history)
            self.fixture.assert_unchanged(before)
            self.assertEqual(self.c.profile, profile)
            self.gear_command('exchange', kind='19000', count=2, replay=True)
            self.assertEqual(self.material(19000), 53)
            self.assertEqual(self.store.state.wallets[self.gear.CURRENCY], coins-40)

        with self.stage(stage='committed_receipt_survives_cold_reconnect'):
            command = dict(action='yulingong_gear', operation='exchange', kind='19699', count=1)
            request_id = self.command_id()
            before_coins = self.store.state.wallets[self.gear.CURRENCY]
            before_materials = self.material(19699)
            label = 'isolated gear queue ACK unavailable after save'

            def drop_finish(rid, _state, _result):
                self.assertEqual(rid, request_id)
                raise OSError(label)

            with patch.object(self.c.gm.bus, 'finish', side_effect=drop_finish) as dropped:
                self.submit(command, request_id)
            self.assertEqual(dropped.call_count, 2)
            self.assertEqual(self.c.gm.bus.get(request_id)['state'], 'pending')
            self.assertEqual(self.store.state.wallets[self.gear.CURRENCY], before_coins-10)
            self.assertEqual(self.material(19699), before_materials+1)
            self.assertEqual(self.store.state.gm_history[request_id]['command'], command)
            committed = self.business()
            stats = self.stats()
            old_coordinator, old_store, old_bus = self.c, self.store, self.c.gm.bus
            save_path = self.store.path.resolve()
            self.checkpoint('committed_pending_before_cold', request_id=request_id)
            scene = self.fixture.relog()
            self.assertIsNot(self.c, old_coordinator)
            self.assertIsNot(self.store, old_store)
            self.assertIsNot(self.c.gm.bus, old_bus)
            self.assertEqual(self.store.path.resolve(), save_path)
            self.fixture.game.load(self.c, scene['map_id'])
            self.submit(command, request_id)
            self.assertEqual(self.c.gm.bus.get(request_id)['state'], 'applied')
            self.assertEqual(self.business(), committed, '冷重连消费已提交回执，不得再次扣费或抽签')
            self.assertEqual(self.stats(), stats)
            self.assert_selected_sources([], [active_guid], empty_stats)
            self.fixture.assert_saved()
            self.assertEqual(self.local()['gear']['roll'], 8)
            self.assertEqual((self.material(19000), self.material(19699)), (53, 11))
            errors = [kwargs['error'] for args, kwargs in self.fixture.game.fixture.events
                      if args and args[0] == 'gm_bridge_error']
            self.assertEqual(errors, [label])
            self.checkpoint('passed', receipts=len(self.store.state.gm_history),
                            cold_reconnect=True, temporary_only=True,
                            materials={'19000': self.material(19000),
                                       '19699': self.material(19699)},
                            active_yufu_guid=active_guid,
                            outer_attack_delta={key: self.c.profile['fight'][index]
                                                - empty_stats['fight'][index]
                                                for key, index in self.attr_indices.items()})


if __name__ == '__main__':
    if sys.argv[1:] == ['--check']:
        check_prepared()
    else:
        before = source_fingerprints()
        print(json.dumps(dict(source_sha256_before=before), ensure_ascii=False), flush=True)
        program = unittest.main(verbosity=2, exit=False)
        after = source_fingerprints()
        changes = {name: dict(before=before[name], after=after[name])
                   for name in SOURCE_FILES if before[name] != after[name]}
        print(json.dumps(dict(source_sha256_after=after, source_changes=changes,
                              tests_run=program.result.testsRun,
                              failures=len(program.result.failures),
                              errors=len(program.result.errors),
                              success=program.result.wasSuccessful()),
                         ensure_ascii=False), flush=True)
        raise SystemExit(0 if program.result.wasSuccessful() else 1)
