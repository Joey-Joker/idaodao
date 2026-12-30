"""GM v7终局/成长接线；真实纯投影、SQLite bus与轻量UI VM，不启动Coordinator。"""
import copy
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
import gm_core as gm
from yulingong_final import panel_snapshot as final_panel
from yulingong_growth import panel_snapshot as growth_panel


def final_command(**changes):
    return dict(dict(action='yulingong_final', operation='configure', route_id=11,
                     node_id=343, affix_ids=[220821], boss_value=25), **changes)


def growth_command(operation='unlock', talent_id=1):
    return dict(action='yulingong_growth', operation=operation, talent_id=talent_id)


class FinalGrowthCommandTests(unittest.TestCase):
    def test_v7_accepts_exact_commands_and_empty_final_selection(self):
        self.assertEqual(gm.GM_VERSION, 8)
        for command in (final_command(), final_command(affix_ids=[], boss_value=0),
                        final_command(boss_value=100), growth_command(),
                        growth_command('upgrade')):
            self.assertIs(gm.validate_command(command, {}), command)

    def test_missing_extra_and_injected_qualification_fields_are_rejected(self):
        for command in (final_command(), growth_command()):
            invalid = [{k: v for k, v in command.items() if k != missing} for missing in command]
            invalid += [dict(command, **{key: 999999}) for key in
                        ('highest_level', 'highest_zhanli', 'level', 'request_id', 'currency')]
            for value in invalid:
                with self.subTest(value=value), self.assertRaises(ValueError):
                    gm.validate_command(value, {})

    def test_final_rejects_invalid_operation_and_integer_boundaries(self):
        for key in ('route_id', 'node_id'):
            for value in (None, [], {}, True, False, '11', 11.0, 0, -1):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    gm.validate_command(final_command(**{key: value}), {})
        for value in (None, [], {}, True, '25', 25.0, -1, 101):
            with self.subTest(value=value), self.assertRaises(ValueError):
                gm.validate_command(final_command(boss_value=value), {})
        for value in (None, [], {}, True, '', 'win', 'unlock'):
            with self.subTest(operation=value), self.assertRaises(ValueError):
                gm.validate_command(final_command(operation=value), {})

    def test_final_affixes_are_a_unique_bounded_integer_list(self):
        for value in (None, (), {}, '220821', [True], ['220821'], [1.0],
                      [0], [-1], [[]], [{}], [220821, 220821], list(range(1, 42))):
            with self.subTest(value=value), self.assertRaises(ValueError):
                gm.validate_command(final_command(affix_ids=value), {})

    def test_growth_rejects_invalid_operations_and_talent_types(self):
        for operation in (None, [], {}, True, '', 'configure', 'win'):
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                gm.validate_command(growth_command(operation), {})
        for talent_id in (None, [], {}, True, False, '1', 1.0, 0, -1):
            with self.subTest(talent_id=talent_id), self.assertRaises(ValueError):
                gm.validate_command(growth_command(talent_id=talent_id), {})

    def test_generic_executor_refuses_before_accessing_any_save(self):
        mall = NS(catalog=NS(policies={}))
        for command in (final_command(), growth_command(), growth_command('upgrade')):
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '在线羽林宫'):
                gm.execute(mall, command, 'a' * 32)


class FinalGrowthBridgeTests(unittest.TestCase):
    def test_live_dispatch_preserves_command_request_and_original_routes(self):
        bridge = object.__new__(gm.LiveGM)
        bridge.coordinator = Mock()
        for command, name in ((final_command(), 'gm_final'),
                              (growth_command(), 'gm_growth'),
                              (growth_command('upgrade'), 'gm_growth'),
                              (dict(action='yulingong_season'), 'gm_season'),
                              (dict(action='yulingong_smelter'), 'gm_smelter')):
            expected = ({'message': name}, [name.encode()])
            method = getattr(bridge.coordinator.yulingong, name)
            method.return_value = expected
            self.assertIs(bridge.yulingong_action(command, 'b' * 32), expected)
            method.assert_called_with(command, 'b' * 32)
        bridge.coordinator.yulingong_dungeon.fire_action.assert_not_called()

    def test_live_dispatch_propagates_host_save_failure(self):
        bridge = object.__new__(gm.LiveGM)
        bridge.coordinator = Mock()
        for command, name in ((final_command(), 'gm_final'), (growth_command(), 'gm_growth')):
            getattr(bridge.coordinator.yulingong, name).side_effect = OSError('host save failed')
            with self.subTest(command=command), self.assertRaisesRegex(OSError, 'host save failed'):
                bridge.yulingong_action(command, 'c' * 32)

    def test_sqlite_bus_routes_three_operations_and_completed_request_retry(self):
        actor = 123
        with tempfile.TemporaryDirectory() as folder:
            bus = gm.CommandBus(Path(folder) / 'gm_commands.sqlite3')
            handler = Mock(return_value=({'message': '本地操作已保存'}, [b'update']))
            with patch.object(gm, 'snapshot', return_value=dict(actor_id=str(actor))), \
                    patch.object(gm, 'execute', side_effect=AssertionError('generic executor')):
                for number, command in enumerate((final_command(), growth_command(),
                                                   growth_command('upgrade')), 1):
                    request_id = format(number, '032x')
                    bus.submit(actor, command, request_id)
                    self.assertEqual(bus.process(None, dict(actor_id=actor), {}, True,
                                                 yulingong_handler=handler), [b'update'])
                    handler.assert_called_with(command, request_id)
                    self.assertEqual(bus.get(request_id)['state'], 'applied')
                    calls = handler.call_count
                    bus.submit(actor, command, request_id)
                    self.assertEqual(bus.process(None, dict(actor_id=actor), {}, True,
                                                 yulingong_handler=handler), [])
                    self.assertEqual(handler.call_count, calls)
            self.assertEqual(len(bus.history()), 3)

    def test_offline_and_missing_handler_fail_without_execution(self):
        mall = NS(store=NS(state=NS(gm_history={})))
        with tempfile.TemporaryDirectory() as folder:
            bus = gm.CommandBus(Path(folder) / 'gm_commands.sqlite3')
            with patch.object(gm, 'snapshot', return_value=dict(actor_id='123')):
                for number, (command, online, available) in enumerate(
                        ((command, online, available) for command in
                         (final_command(), growth_command()) for online, available in
                         ((False, True), (True, False))), 1):
                    handler = Mock()
                    request_id = format(number, '032x')
                    bus.submit(123, command, request_id)
                    self.assertEqual(bus.process(mall, dict(actor_id=123), {}, online,
                        yulingong_handler=handler if available else None), [])
                    self.assertEqual(bus.get(request_id)['state'], 'error')
                    handler.assert_not_called()

    def test_real_host_and_sqlite_bus_commit_growth_once_after_ack_interruption(self):
        # Real Yulingong transaction, in-memory store fixture, real temporary SQLite bus.
        # No disk Store/Coordinator or browser transaction is claimed by this test.
        from static.yulingong.test_yulingong_campaign_host import CampaignHostTests
        from yulingong_growth import add_exp
        fixture = CampaignHostTests('test_growth_talent_host_receipt_is_atomic_and_idempotent')
        fixture.setUp()
        fixture.c.profile.update(primary=[0]*6, fight=[0]*169)
        add_exp(fixture.store.state, 10000)
        bridge = object.__new__(gm.LiveGM)
        bridge.coordinator = NS(yulingong=fixture.host)
        with tempfile.TemporaryDirectory() as folder:
            bus = gm.CommandBus(Path(folder) / 'gm_commands.sqlite3')
            for number, command in enumerate((growth_command(), growth_command('upgrade')), 1):
                request_id = format(number, '032x')
                bus.submit(123, command, request_id)
                before = fixture.store.state.wallets['native_money_27']
                with patch.object(gm, 'snapshot', return_value=dict(actor_id='123')):
                    # A real SQLite error escapes process, leaving the transport row pending.
                    with patch.object(bus, 'finish', side_effect=sqlite3.OperationalError('ACK interrupted')):
                        with self.assertRaisesRegex(sqlite3.OperationalError, 'ACK interrupted'):
                            bus.process(fixture.mall, fixture.c.role, fixture.c.profile, True,
                                        yulingong_handler=bridge.yulingong_action)
                    self.assertIn(request_id, fixture.store.state.gm_history)
                    saved = copy.deepcopy(fixture.store.state)
                    commits = fixture.store._commit.call_count
                    self.assertEqual(bus.get(request_id)['state'], 'pending')
                    bus = gm.CommandBus(Path(folder) / 'gm_commands.sqlite3')
                    bus.process(fixture.mall, fixture.c.role, fixture.c.profile, True,
                                yulingong_handler=bridge.yulingong_action)
                self.assertEqual(bus.get(request_id)['state'], 'applied')
                self.assertEqual(fixture.store.state, saved)
                self.assertEqual(fixture.store._commit.call_count, commits)
                expected_cost = 0 if command['operation'] == 'unlock' else 100
                self.assertEqual(saved.wallets['native_money_27'], before - expected_cost)

    def test_real_host_season_freeze_claim_inherit_and_sqlite_reconnect_retry(self):
        from static.yulingong.test_yulingong_campaign_host import CampaignHostTests
        from yulingong_catalog import master_node_ids
        from yulingong_season import panel_snapshot
        from yulingong_plans import rating
        fixture = CampaignHostTests('test_settle_freezes_actual_history_and_retry_does_not_commit')
        fixture.setUp()
        fixture.c.profile.update(primary=[10000]*6, fight=[10000]*169)
        actual_zhanli = rating(fixture.c.profile)['zhanli']
        fixture.store.state.travel['yulingong']['cleared_nodes'] = master_node_ids(1)
        fixture.host._snapshot(1)
        expected_wallets = dict(fixture.store.state.wallets)
        bridge = object.__new__(gm.LiveGM)
        bridge.coordinator = NS(yulingong=fixture.host)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'gm_commands.sqlite3'
            bus = gm.CommandBus(path)
            with patch.object(gm, 'snapshot', side_effect=lambda *args:
                    dict(actor_id='123', yulingong_season=panel_snapshot(fixture.store.state))):
                for number, operation in enumerate(('settle', 'claim', 'inherit'), 10):
                    command = dict(action='yulingong_season', operation=operation, season_id=6)
                    request_id = format(number, '032x')
                    bus.submit(123, command, request_id)
                    if operation != 'settle':
                        with patch.object(bus, 'finish', side_effect=sqlite3.OperationalError('ACK lost')):
                            with self.assertRaisesRegex(sqlite3.OperationalError, 'ACK lost'):
                                bus.process(fixture.mall, fixture.c.role, fixture.c.profile, True,
                                            yulingong_handler=bridge.yulingong_action)
                        saved = copy.deepcopy(fixture.store.state)
                        commits = fixture.store._commit.call_count
                        bus = gm.CommandBus(path)
                    bus.process(fixture.mall, fixture.c.role, fixture.c.profile, True,
                                yulingong_handler=bridge.yulingong_action)
                    self.assertEqual(bus.get(request_id)['state'], 'applied')
                    if operation != 'settle':
                        self.assertEqual(fixture.store.state, saved)
                        self.assertEqual(fixture.store._commit.call_count, commits)
                    panel = bus.read_snapshot(123)['yulingong_season']
                    self.assertTrue(panel['settled'])
                    self.assertEqual((panel['highest_level'], panel['highest_zhanli']), (1, actual_zhanli))
                    if operation != 'settle':
                        self.assertTrue(panel[operation]['claimed'])
                        self.assertFalse(panel[operation + '_enabled'])
            self.assertEqual(len(fixture.store.state.gm_history), 3)
            expected_items = {}
            for reward in (panel['claim'], panel['inherit']):
                for row in reward['currencies']:
                    expected_wallets[row['wallet']] = expected_wallets.get(row['wallet'], 0) + row['amount']
                for item in reward['items']:
                    key = item['template_id'], int(item['bound'])
                    expected_items[key] = expected_items.get(key, 0) + item['count']
            actual_items = {}
            for item in fixture.store.state.items:
                key = item.template_id, item.flags
                actual_items[key] = actual_items.get(key, 0) + item.count
            self.assertEqual(fixture.store.state.wallets, expected_wallets)
            self.assertEqual(actual_items, expected_items)
            self.assertTrue(panel['claim']['claimed'] and panel['inherit']['claimed'])

    def test_real_host_final_transaction_and_save_failure_keep_receipts_atomic(self):
        from static.yulingong.test_yulingong_campaign_host import CampaignHostTests
        from yulingong_catalog import master_node_ids
        fixture = CampaignHostTests('test_growth_talent_host_receipt_is_atomic_and_idempotent')
        fixture.setUp()
        fixture.c.profile.update(primary=[0]*6, fight=[0]*169)
        fixture.store.state.travel['yulingong']['cleared_nodes'] = master_node_ids(10)
        bridge = object.__new__(gm.LiveGM)
        bridge.coordinator = NS(yulingong=fixture.host)
        with tempfile.TemporaryDirectory() as folder:
            bus = gm.CommandBus(Path(folder) / 'gm_commands.sqlite3')
            request_id = 'f' * 32
            command = final_command()
            bus.submit(123, command, request_id)
            with patch.object(gm, 'snapshot', return_value=dict(actor_id='123')):
                self.assertTrue(bus.process(fixture.mall, fixture.c.role, fixture.c.profile, True,
                                            yulingong_handler=bridge.yulingong_action))
                record = fixture.store.state.travel['yulingong']['local']['final']['11:343']
                self.assertEqual((record['affixes'], record['boss_value']), ([220821], 25))
                saved = copy.deepcopy(fixture.store.state)
                fixture.store._commit.side_effect = OSError('disk save failed')
                for number, operation in enumerate(('final', 'growth'), 20):
                    command = final_command(boss_value=30) if operation == 'final' else growth_command()
                    if operation == 'growth':
                        from yulingong_growth import add_exp
                        add_exp(fixture.store.state, 10000)
                        saved = copy.deepcopy(fixture.store.state)
                    request_id = format(number, '032x')
                    bus.submit(123, command, request_id)
                    self.assertEqual(bus.process(fixture.mall, fixture.c.role, fixture.c.profile, True,
                                                 yulingong_handler=bridge.yulingong_action), [])
                    self.assertEqual(bus.get(request_id)['state'], 'error')
                    self.assertIn('disk save failed', bus.get(request_id)['result'])
                    self.assertEqual(fixture.store.state, saved)
                    self.assertNotIn(request_id, fixture.store.state.gm_history)


class FinalGrowthSnapshotTests(unittest.TestCase):
    def test_real_panels_are_read_only_and_keep_route_and_talent_contracts(self):
        state = NS(travel={}, wallets={})
        before = copy.deepcopy(state.__dict__)
        final, growth = final_panel(state), growth_panel(state)
        from yulingong_catalog import resources
        catalog = resources()
        self.assertEqual([r['route_id'] for r in final['routes']],
                         sorted(int(k) for k, v in catalog['route_levels'].items() if v == 11))
        for route in final['routes']:
            self.assertEqual([n['node_id'] for n in route['nodes']],
                             list(filter(None, catalog['level_nodes'][str(route['route_id'])])))
        self.assertEqual(len(growth['categories']), 4)
        self.assertTrue(all(not t['can_unlock'] and not t['can_upgrade']
                            for c in growth['categories'] for t in c['talents']))
        final['routes'][0]['nodes'][0]['affixes'].append(999999)
        growth['categories'][0]['talents'][0]['name'] = 'mutated projection'
        self.assertEqual(state.__dict__, before)
        self.assertEqual(final_panel(state)['routes'][0]['nodes'][0]['affixes'], [])
        self.assertNotEqual(growth_panel(state)['categories'][0]['talents'][0]['name'],
                            'mutated projection')

    def test_gm_snapshot_consumes_both_actual_projections_without_mutation(self):
        state = NS(items=[], equipped=[], installed_bags=[], bag_slots=32,
                   wallets={}, ready_at={}, travel={})
        mall = NS(store=NS(state=state), catalog=NS(),
                  items=NS(bag=NS(effect_handler=NS(powers={}))))
        before = copy.deepcopy(state.__dict__)
        with patch('gm_features.item_catalog', return_value={}), \
                patch('gm_features.supplement', side_effect=lambda *args: {'presets': {}}), \
                patch('yulingong_smelter.panel_snapshot', return_value={}):
            result = gm.snapshot(mall, dict(actor_id=1, name='专项', level=1),
                                 dict(name='测试', skills=[], primary=[0]*6, fight=[0]*169), True)
            self.assertEqual(result['yulingong_final'], final_panel(state))
            self.assertEqual(result['yulingong_growth'], growth_panel(state))
            self.assertIn('yulingong_season', result)
            for module in ('yulingong_final', 'yulingong_growth'):
                with patch(module + '.panel_snapshot', side_effect=OSError('projection failure')):
                    with self.assertRaisesRegex(OSError, 'projection failure'):
                        gm.snapshot(mall, dict(actor_id=1, name='专项', level=1),
                                    dict(name='测试', skills=[], primary=[0]*6, fight=[0]*169), True)
        self.assertEqual(state.__dict__, before)


class FinalGrowthUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (CORE / 'gm_ui.js').read_bytes()
        cls.ui = cls.raw.decode('utf8').replace('\r\n', '\n')

    def function(self, name):
        match = re.search(r'^(?:async )?function ' + re.escape(name) + r'\([^\n]*',
                          self.ui, re.M)
        self.assertIsNotNone(match, name)
        if match.group().endswith('}'):
            return match.group()
        end = self.ui.index('\n}', match.end()) + 2
        return self.ui[match.start():end]

    def test_crlf_v7_local_labels_existing_season_and_capability_gates(self):
        self.assertEqual(self.raw.count(b'\n'), self.raw.count(b'\r\n'))
        for name in ('finalReady', 'growthReady'):
            for predicate in ('.online', 'actor_id===actor', 'state.game_running',
                              'state.live_gm_version>=7'):
                self.assertIn(predicate, self.function(name))
        self.assertIn('state.live_gm_version>=4', self.function('canV4'))
        self.assertIn('state.live_gm_version>=6', self.function('fireControl'))
        self.assertIn('state.live_gm_version>=6', self.function('smelterReady'))
        self.assertIn('【本地赛季6】', self.ui)
        for name in ('controls', 'draw'):
            for control in ('finalControl();', 'growthControl();', 'seasonControl();'):
                self.assertIn(control, self.function(name))
        for name in ('sendFinal', 'sendGrowth'):
            self.assertIn('submit(', self.function(name))
            self.assertNotIn('randomUUID', self.function(name))

    def test_real_projection_ui_vm_gates_edits_costs_payload_and_retry(self):
        from yulingong_growth import add_exp, unlock_talent
        state = NS(travel={}, wallets={'native_money_27': 5000})
        initial = growth_panel(state)
        add_exp(state, 10000)
        unlockable = growth_panel(state)
        unlock_talent(state, 1)
        unlocked = growth_panel(state)
        state.wallets['native_money_27'] = 0
        poor = growth_panel(state)
        fixtures = dict(final=final_panel(state), initial=initial, unlockable=unlockable,
                        unlocked=unlocked, poor=poor)
        names = ('finalReady', 'finalControl', 'sendFinal', 'growthReady', 'growthControl',
                 'sendGrowth', 'disabled', 'submit')
        snippets = '\n'.join(self.function(name) for name in names)
        program = r'''
const assert=require('node:assert/strict'),vm=require('node:vm');
const fixtures=__FIXTURES__,nodes=new Map(),posts=[],notices=[];
const buttons=['unlock','upgrade'].map(operation=>({dataset:{growthOperation:operation},disabled:true}));
let generated=0,drop=true;
class Element{
 constructor(id){this.id=id;this.dataset={};this.disabled=true;this.textContent='';this._value='';this.options=[];this.multiple=id.endsWith('-affixes');this.isSelect=/(route|node|affixes|category|talent)$/.test(id)}
 set innerHTML(value){this.html=value;this.options=Array.from(value.matchAll(/<option value="([^"]+)"([^>]*)>([\s\S]*?)<\/option>/g),m=>({value:m[1],selected:/\bselected\b/.test(m[2])}));if(!this.multiple&&this.options.length&&!this.options.some(o=>o.selected))this.options[0].selected=true}
 get innerHTML(){return this.html}
 get value(){return this.isSelect?(this.options.find(o=>o.selected)?.value||''):this._value}
 set value(value){if(this.isSelect){for(const option of this.options)option.selected=option.value===String(value)}else this._value=String(value)}
 get selectedOptions(){return this.options.filter(o=>o.selected)}
}
const sandbox={actor:'1',state:null,failedRequest:null,finalActor:'',finalNodeKey:'',finalSaved:'',growthActor:'',
 $:id=>{if(!nodes.has(id))nodes.set(id,new Element(id));return nodes.get(id)},
 document:{querySelectorAll:selector=>{assert.equal(selector,'[data-growth-operation]');return buttons}},
 esc:value=>String(value),money:value=>BigInt(value).toLocaleString('zh-CN'),toast:(...args)=>notices.push(args),
 crypto:{randomUUID:()=>{generated++;return generated.toString(16).padStart(32,'0')}},refresh:async()=>{},
 api:async(path,body)=>{assert.equal(path,'/api/command');posts.push(JSON.parse(JSON.stringify(body)));if(drop){drop=false;throw Error('synthetic ACK loss')}return {id:body.request_id}}};
const context=vm.createContext(sandbox);
vm.runInContext(__SNIPPETS__,context);
sandbox.controls=()=>vm.runInContext('finalControl();growthControl()',context);
function select(growth=fixtures.unlockable){sandbox.actor='1';sandbox.state={game_running:true,live_gm_version:7,
 selected:{actor_id:'1',online:true,yulingong_final:JSON.parse(JSON.stringify(fixtures.final)),yulingong_growth:growth},roles:[{actor_id:'1',name:'专项'}]};sandbox.controls()}
const node=id=>sandbox.$(id),run=code=>vm.runInContext(code,context);
const configure=()=>node('yulingong-final-configure');
function disabled(expected){sandbox.controls();assert.deepEqual([configure().disabled,...buttons.map(b=>b.disabled)],expected)}
(async()=>{
 select(fixtures.initial);disabled([false,true,true]);
 select();disabled([false,false,true]);
 assert.match(node('yulingong-growth-cost').textContent,/100 飞羽币/);
 assert.equal(node('yulingong-final-route').options.length,fixtures.final.routes.length);
 assert.deepEqual(node('yulingong-final-node').options.map(o=>Number(o.value)),fixtures.final.routes[0].nodes.map(n=>n.node_id));
 node('yulingong-final-affixes').options[0].selected=true;
 node('yulingong-final-boss').value='37';sandbox.controls();
 assert.equal(node('yulingong-final-boss').value,'37');assert.equal(node('yulingong-final-affixes').selectedOptions.length,1);
 for(const value of ['', '-1','101','2.5']){node('yulingong-final-boss').value=value;disabled([true,false,true])}
 node('yulingong-final-boss').value='37';disabled([false,false,true]);
 sandbox.state.live_gm_version=6;disabled([true,true,true]);
 sandbox.state.live_gm_version=7;sandbox.state.selected.online=false;disabled([true,true,true]);
 sandbox.state.selected.online=true;sandbox.state.game_running=false;disabled([true,true,true]);
 sandbox.state.game_running=true;sandbox.actor='2';disabled([true,true,true]);
 sandbox.actor='1';sandbox.controls();assert.equal(node('yulingong-final-boss').value,'0');
 node('yulingong-final-affixes').options[0].selected=true;node('yulingong-final-boss').value='37';
 await run("sendFinal($('yulingong-final-configure'))");
 assert.equal(posts.length,1);assert.equal(sandbox.failedRequest.id,posts[0].request_id);
 await run("sendFinal($('yulingong-final-configure'))");
 assert.equal(posts.length,2);assert.equal(generated,1);assert.deepEqual(posts[0],posts[1]);
 assert.deepEqual(posts[0].command,{action:'yulingong_final',operation:'configure',route_id:fixtures.final.routes[0].route_id,
 node_id:fixtures.final.routes[0].nodes[0].node_id,affix_ids:[fixtures.final.routes[0].nodes[0].candidates[0]],boss_value:37});
 const first=sandbox.state.selected.yulingong_final.routes[0].nodes[0];first.boss_value=37;first.affixes=posts[0].command.affix_ids;
 sandbox.controls();assert.match(node('yulingong-final-record').textContent,/气血 \+37%/);
 node('yulingong-final-route').value=String(fixtures.final.routes[1].route_id);sandbox.controls();
 assert.equal(node('yulingong-final-boss').value,'0');assert.equal(node('yulingong-final-affixes').selectedOptions.length,0);
 configure().dataset.busy='1';configure().disabled=true;sandbox.controls();
 assert.equal(node('yulingong-final-route').disabled,true);delete configure().dataset.busy;
 select(fixtures.unlockable);drop=true;
 await run("sendGrowth('upgrade',document.querySelectorAll('[data-growth-operation]')[1])");assert.equal(posts.length,2);
 await run("sendGrowth('unlock',document.querySelectorAll('[data-growth-operation]')[0])");
 await run("sendGrowth('unlock',document.querySelectorAll('[data-growth-operation]')[0])");
 assert.equal(posts.length,4);assert.equal(generated,2);assert.deepEqual(posts[2],posts[3]);
 assert.deepEqual(posts[2].command,{action:'yulingong_growth',operation:'unlock',talent_id:1});
 select(fixtures.unlocked);disabled([false,true,false]);
 await run("sendGrowth('upgrade',document.querySelectorAll('[data-growth-operation]')[1])");
 assert.deepEqual(posts[4].command,{action:'yulingong_growth',operation:'upgrade',talent_id:1});
 select(fixtures.poor);disabled([false,true,true]);
 node('yulingong-growth-category').value='2';sandbox.controls();
 assert.equal(Number(node('yulingong-growth-talent').value),fixtures.poor.categories[1].talents[0].talent_id);
 const passive=fixtures.poor.categories[1].talents.find(t=>t.local_passive);
 node('yulingong-growth-talent').value=String(passive.talent_id);sandbox.controls();
 assert.ok(node('yulingong-growth-description').textContent.includes(passive.description));
 sandbox.state.selected=null;disabled([true,true,true]);sandbox.state=null;disabled([true,true,true]);
 assert.equal(sandbox.failedRequest,null);
 process.stdout.write('final/growth UI VM contract, draft, gate, cost and retry checks passed\n');
})().catch(error=>{console.error(error);process.exitCode=1});
'''
        program = program.replace('__FIXTURES__', json.dumps(fixtures, ensure_ascii=False))
        program = program.replace('__SNIPPETS__', json.dumps(snippets, ensure_ascii=False))
        result = subprocess.run(['node', '-'], input=program, cwd=CORE, text=True,
                                encoding='utf8', capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('final/growth UI VM contract', result.stdout)


if __name__ == '__main__':
    unittest.main()
