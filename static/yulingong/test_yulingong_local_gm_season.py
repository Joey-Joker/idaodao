"""GM v7本地赛季接线专项；不创建Coordinator，不验证宿主赛季事务。"""
import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
import gm_core as gm


def season_command(operation='settle', season_id=6):
    return dict(action='yulingong_season', operation=operation, season_id=season_id)


class SeasonCommandTests(unittest.TestCase):
    def test_v7_accepts_three_operations_and_positive_int_season_ids(self):
        self.assertEqual(gm.GM_VERSION, 8)
        for operation in ('settle', 'claim', 'inherit'):
            for season_id in (1, 6, 2**31):
                command = season_command(operation, season_id)
                self.assertIs(gm.validate_command(command, {}), command)

    def test_exact_three_fields_are_required(self):
        command = season_command()
        invalid = [None, [], 'settle']
        invalid += [{key: value for key, value in command.items() if key != missing}
                    for missing in command]
        invalid += [dict(command, **{extra: value}) for extra, value in
                    (('request_id', 'a'*32), ('highest_level', 11),
                     ('highest_zhanli', 999999), ('reward_id', 1), ('instance_id', '1'))]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                gm.validate_command(value, {})

    def test_invalid_operations_and_season_types_are_value_errors(self):
        for operation in (None, [], {}, 1, True, '', 'reset', 'win'):
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                gm.validate_command(season_command(operation), {})
        for season_id in (None, [], {}, True, False, '6', 6.0, 0, -1):
            with self.subTest(season_id=season_id), self.assertRaises(ValueError):
                gm.validate_command(season_command(season_id=season_id), {})

    def test_generic_executor_refuses_before_accessing_any_save(self):
        mall = NS(catalog=NS(policies={}))
        for operation in ('settle', 'claim', 'inherit'):
            with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, '在线羽林宫'):
                gm.execute(mall, season_command(operation), 'a'*32)


class SeasonBridgeTests(unittest.TestCase):
    def test_live_route_passes_original_command_and_request_id_to_host(self):
        bridge = object.__new__(gm.LiveGM)
        bridge.coordinator = Mock()
        expected = ({'message': '本地赛季已保存'}, [b'season-packet'])
        bridge.coordinator.yulingong.gm_season.return_value = expected
        for operation in ('settle', 'claim', 'inherit'):
            command = season_command(operation)
            self.assertIs(bridge.yulingong_action(command, 'b'*32), expected)
            bridge.coordinator.yulingong.gm_season.assert_called_with(command, 'b'*32)
        bridge.coordinator.yulingong.gm_smelter.assert_not_called()
        bridge.coordinator.yulingong_dungeon.fire_action.assert_not_called()

    def test_existing_smelter_and_fire_routes_remain_distinct(self):
        bridge = object.__new__(gm.LiveGM)
        bridge.coordinator = Mock()
        smelter = dict(action='yulingong_smelter', operation='keep', item_guid='1', bag_pos=0)
        bridge.yulingong_action(smelter, 'c'*32)
        bridge.coordinator.yulingong.gm_smelter.assert_called_once_with(smelter, 'c'*32)
        bridge.coordinator.yulingong_dungeon.fire_action.return_value = [b'fire-packet']
        _, packets = bridge.yulingong_action(
            dict(action='yulingong_fire', operation='heat', instance_id='123'), 'd'*32)
        self.assertEqual(packets, [b'fire-packet'])
        bridge.coordinator.yulingong_dungeon.fire_action.assert_called_once_with(
            'heat', request_id='d'*32, expected_instance=123)
        bridge.coordinator.yulingong.gm_season.assert_not_called()

    def test_sqlite_bus_routes_online_season_commands_and_keeps_retry_id(self):
        actor = 281475032260657
        with tempfile.TemporaryDirectory() as folder:
            bus = gm.CommandBus(Path(folder) / 'gm_commands.sqlite3')
            role = dict(actor_id=actor)
            handler = Mock(return_value=({'message': '本地赛季操作已保存'}, [b'season-packet']))
            with patch.object(gm, 'snapshot', return_value=dict(actor_id=str(actor))), \
                    patch.object(gm, 'execute', side_effect=AssertionError('cannot use generic executor')):
                for number, operation in enumerate(('settle', 'claim', 'inherit'), 1):
                    command = season_command(operation)
                    request_id = format(number, '032x')
                    bus.submit(actor, command, request_id)
                    self.assertEqual(bus.process(None, role, {}, True, yulingong_handler=handler),
                                     [b'season-packet'])
                    handler.assert_called_with(command, request_id)
                    row = bus.get(request_id)
                    self.assertEqual(row['state'], 'applied')
                    self.assertEqual(json.loads(row['result'])['delivery'], 'online')
                    calls = handler.call_count
                    bus.submit(actor, command, request_id)
                    self.assertEqual(bus.process(None, role, {}, True, yulingong_handler=handler), [])
                    self.assertEqual(handler.call_count, calls)
            self.assertEqual(len(bus.history()), 3)
            self.assertFalse(bus.pending())

    def test_sqlite_bus_rejects_offline_or_missing_host_handler(self):
        actor = 281475032260657
        mall = NS(store=NS(state=NS(gm_history={})))
        with tempfile.TemporaryDirectory() as folder:
            bus = gm.CommandBus(Path(folder) / 'gm_commands.sqlite3')
            with patch.object(gm, 'snapshot', return_value=dict(actor_id=str(actor))):
                for number, (online, available) in enumerate(((False, True), (True, False)), 1):
                    handler = Mock()
                    request_id = format(number, '032x')
                    bus.submit(actor, season_command(), request_id)
                    self.assertEqual(bus.process(mall, dict(actor_id=actor), {}, online,
                        yulingong_handler=handler if available else None), [])
                    self.assertEqual(bus.get(request_id)['state'], 'error')
                    self.assertIn('在线', json.loads(bus.get(request_id)['result'])['message'])
                    handler.assert_not_called()


class SeasonSnapshotTests(unittest.TestCase):
    def test_real_projection_accepts_a_role_without_local_records(self):
        from yulingong_season import panel_snapshot
        state = NS(travel={})
        panel = panel_snapshot(state)
        self.assertIsNone(panel['highest_level'])
        self.assertIsNone(panel['highest_zhanli'])
        for operation in ('settle', 'claim', 'inherit'):
            self.assertFalse(panel[operation + '_enabled'])
        self.assertEqual(state.travel, {})

    def test_snapshot_delegates_to_pure_projection_without_changing_state(self):
        state = NS(items=[], equipped=[], installed_bags=[], bag_slots=32,
                   wallets={}, ready_at={}, travel={})
        before = copy.deepcopy(state.__dict__)
        mall = NS(store=NS(state=state), catalog=NS(),
                  items=NS(bag=NS(effect_handler=NS(powers={0: (10, 20)}))))
        role = dict(actor_id=1, name='桥接专项', level=1)
        profile = dict(name='测试职业', skills=[], primary=[0]*6, fight=[0]*169)
        season = ModuleType('yulingong_season')
        panel = dict(season_id=6, settle_enabled=True, claim_enabled=False, inherit_enabled=False)
        season.panel_snapshot = Mock(return_value=panel)
        with patch.dict(sys.modules, {'yulingong_season': season}), \
                patch('gm_features.item_catalog', return_value={}), \
                patch('gm_features.supplement', side_effect=lambda *args: {'presets': {}}), \
                patch('yulingong_smelter.panel_snapshot', return_value={'forge_level': 1}):
            result = gm.snapshot(mall, role, profile, True)
            self.assertIs(result['yulingong_season'], panel)
            self.assertEqual(result['yulingong_smelter'], {'forge_level': 1})
            self.assertIsNone(result['yulingong_fire'])
            self.assertEqual(result['gm_version'], 8)
            season.panel_snapshot.assert_called_once_with(state)
            season.panel_snapshot.side_effect = OSError('projection boundary')
            with self.assertRaisesRegex(OSError, 'projection boundary'):
                gm.snapshot(mall, role, profile, True)
        self.assertEqual(state.__dict__, before)


class SeasonUIStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (CORE / 'gm_ui.js').read_bytes()
        cls.ui = cls.raw.decode('utf-8').replace('\r\n', '\n')

    def function(self, name):
        match = re.search(r'^(?:async )?function '+re.escape(name)+r'\([^\n]*', self.ui, re.M)
        self.assertIsNotNone(match, name)
        return match.group() if match.group().endswith('}') else self.ui[
            match.start():self.ui.index('\n}', match.end())+2]

    def test_crlf_and_existing_v4_v6_gates_are_preserved(self):
        self.assertGreater(self.raw.count(b'\r\n'), 0)
        self.assertEqual(self.raw.count(b'\n'), self.raw.count(b'\r\n'))
        self.assertIn('state.live_gm_version>=4', self.function('canV4'))
        self.assertIn('state.live_gm_version>=6', self.function('fireControl'))
        self.assertIn('state.live_gm_version>=6', self.function('smelterReady'))

    def test_local_season_label_statuses_and_three_operations_are_present(self):
        for label in ('【本地赛季6】', '最高普通难度', '最高战力', '资格冻结', '奖励', '已领'):
            self.assertIn(label, self.ui)
        operations = re.findall(r'data-season-operation=["\'](settle|claim|inherit)["\']', self.ui)
        self.assertCountEqual(operations, ('settle', 'claim', 'inherit'))
        self.assertIn('seasonControl();', self.function('controls'))
        self.assertIn('seasonControl();', self.function('draw'))

    def test_season_requires_online_v7_and_uses_existing_submit_retry_id(self):
        ready = self.function('seasonReady')
        for predicate in ('.online', 'actor_id===actor', 'state.game_running',
                          'state.live_gm_version>=7', 'yulingong_season'):
            self.assertIn(predicate, ready)
        send = self.function('sendSeason')
        self.assertIn('seasonReady()', send)
        self.assertIn("action:'yulingong_season'", send)
        self.assertIn('season_id:', send)
        self.assertIn('operation', send)
        self.assertIn('enabled', send)
        self.assertIn('submit(', send)
        self.assertNotIn('randomUUID', send)
        self.assertIn('failedRequest?.key===key?failedRequest.id:', self.function('submit'))

    def test_ui_gate_matrix_rewards_and_retry_id_in_node_without_browser(self):
        from yulingong_season import initial, panel_snapshot
        season = initial()
        season['observed'] = dict(highest_level=11, highest_zhanli=1000000)
        state = NS(travel={'yulingong': {'local': {'season': season}}})
        observed = panel_snapshot(state)
        season['settled'] = dict(at=1795870000, highest_level=11, highest_zhanli=1000000,
            reward_id=observed['claim']['reward_id'], inherit_reward_id=observed['inherit']['reward_id'])
        frozen = panel_snapshot(state)
        season['claims']['claim'] = dict(at=1795870001, reward_id=frozen['claim']['reward_id'])
        claimed = panel_snapshot(state)
        fixtures = dict(unseen=panel_snapshot(NS(travel={})), observed=observed,
                        frozen=frozen, claimed=claimed)
        snippets = '\n'.join(self.function(name) for name in
                             ('seasonReady', 'seasonReward', 'seasonControl', 'sendSeason', 'submit'))
        snippets += '\n' + re.search(r'^function disabled[^\n]+', self.ui, re.M).group()
        program = r'''
const assert=require('node:assert/strict'),vm=require('node:vm');
const fixtures=__FIXTURES__;
const buttons=['settle','claim','inherit'].map(operation=>({dataset:{seasonOperation:operation},disabled:true}));
const nodes=new Map(),posts=[],notices=[];let generated=0;
const sandbox={buttons,actor:'1',state:null,failedRequest:null,
 money:value=>BigInt(value).toLocaleString('zh-CN'),walletNames:{bound_silver:'碎银'},
 document:{querySelectorAll:selector=>{assert.equal(selector,'[data-season-operation]');return buttons}},
 $:id=>{if(!nodes.has(id))nodes.set(id,{textContent:''});return nodes.get(id)},
 toast:(...args)=>notices.push(args),
 crypto:{randomUUID:()=>{generated++;return '12345678-1234-1234-1234-123456789abc'}},
 refresh:async()=>{},
 api:async(path,data)=>{assert.equal(path,'/api/command');posts.push(JSON.parse(JSON.stringify(data)));if(posts.length===1)throw Error('synthetic ACK loss');return {id:data.request_id}}};
const context=vm.createContext(sandbox);
vm.runInContext(__SNIPPETS__,context);
sandbox.controls=()=>vm.runInContext('seasonControl()',context);
function select(panel){sandbox.actor='1';sandbox.state={game_running:true,live_gm_version:7,
 selected:{actor_id:'1',online:true,yulingong_season:panel},roles:[{actor_id:'1',name:'专项'}]}}
function check(expected){sandbox.controls();assert.deepEqual(buttons.map(button=>button.disabled),expected)}
(async()=>{
 select(fixtures.unseen);check([true,true,true]);
 assert.match(nodes.get('yulingong-season-qualification').textContent,/尚无宿主记录/);
 select(fixtures.observed);check([false,true,true]);
 sandbox.state.live_gm_version=6;check([true,true,true]);
 sandbox.state.live_gm_version=7;sandbox.state.selected.online=false;check([true,true,true]);
 sandbox.state.selected.online=true;sandbox.state.game_running=false;check([true,true,true]);
 sandbox.state.game_running=true;sandbox.actor='2';check([true,true,true]);
 select(fixtures.frozen);check([true,false,false]);
 for(const item of fixtures.frozen.claim.items){
  assert.ok(nodes.get('yulingong-season-claim').textContent.includes(item.name+' × '+item.count));
  assert.ok(nodes.get('yulingong-season-claim').textContent.includes(item.bound?'绑定':'未绑定'));
 }
 buttons[1].dataset.busy='1';buttons[1].disabled=true;check([true,true,true]);
 delete buttons[1].dataset.busy;check([true,false,false]);
 select(fixtures.claimed);check([true,true,false]);
 assert.match(nodes.get('yulingong-season-claim').textContent,/已领取/);
 sandbox.state.selected=null;check([true,true,true]);
 sandbox.state=null;check([true,true,true]);
 select(fixtures.observed);
 await vm.runInContext("sendSeason('claim',buttons[1])",context);assert.equal(posts.length,0);
 await vm.runInContext("sendSeason('settle',buttons[0])",context);
 assert.equal(posts.length,1);assert.equal(sandbox.failedRequest.id,posts[0].request_id);
 assert.equal(buttons[0].dataset.busy,undefined);
 await vm.runInContext("sendSeason('settle',buttons[0])",context);
 assert.equal(posts.length,2);assert.equal(generated,1);
 assert.equal(posts[0].request_id,posts[1].request_id);assert.equal(sandbox.failedRequest,null);
 assert.deepEqual(posts[0].command,{action:'yulingong_season',operation:'settle',season_id:6});
 assert.deepEqual(posts[1],posts[0]);
 sandbox.state.live_gm_version=6;
 await vm.runInContext("sendSeason('settle',buttons[0])",context);assert.equal(posts.length,2);
 process.stdout.write('season UI VM gate/reward/retry checks passed\n');
})().catch(error=>{console.error(error);process.exitCode=1});
'''
        program = program.replace('__FIXTURES__', json.dumps(fixtures, ensure_ascii=False))
        program = program.replace('__SNIPPETS__', json.dumps(snippets, ensure_ascii=False))
        result = subprocess.run(['node', '-'], input=program, cwd=CORE,
                                text=True, encoding='utf-8', capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('season UI VM gate/reward/retry checks passed', result.stdout)


if __name__ == '__main__':
    unittest.main()
