"""魂渊GM轻量专项：真实宿主方法/内存State、临时SQLite、实际panel的UI VM。"""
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
import native_yulingong_hunyuan as native
from native_purchase_store import PurchaseStore, State
import yulingong_hunyuan as rules
from yulingong_state import ensure_local, initial

NOW = 1795880000


def command(operation='query', **fields):
    return dict(action='yulingong_hunyuan', operation=operation, **fields)


def commands():
    return [command(), command('challenge', layer=1, drop_index=1),
            command('claim', layer=1), command('quit')]


class HunyuanCommandTests(unittest.TestCase):
    def test_exact_operations_layer_and_drop_index_boundaries(self):
        self.assertEqual(gm.GM_VERSION, 8)
        valid = commands() + [command('challenge', layer=layer, drop_index=drop)
                              for layer in (1, 999) for drop in range(4)]
        valid += [command('claim', layer=999)]
        for value in valid:
            with self.subTest(command=value):
                self.assertIs(gm.validate_command(value, {}), value)

    def test_missing_extra_nested_req_and_fabricated_victory_fields_fail(self):
        for value in commands():
            invalid = [{k: v for k, v in value.items() if k != missing} for missing in value]
            invalid += [dict(value, **{extra: 1}) for extra in
                        ('request_id', 'req', 'wave', 'waves', 'dead', 'result', 'won', 'reward_id')]
            for bad in invalid:
                with self.subTest(command=bad), self.assertRaises(ValueError):
                    gm.validate_command(bad, {})
        for bad in (command('query', layer=1), command('quit', drop_index=0),
                    command('claim', layer=1, drop_index=0)):
            with self.subTest(command=bad), self.assertRaises(ValueError):
                gm.validate_command(bad, {})

    def test_invalid_types_and_operations_are_business_errors(self):
        for operation in (None, [], {}, 1, True, '', 'win', 'advance_wave'):
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                gm.validate_command(command(operation), {})
        for layer in (None, [], {}, True, '1', 1.0, 0, -1, 1000):
            for operation in ('challenge', 'claim'):
                value = command(operation, layer=layer)
                if operation == 'challenge':
                    value['drop_index'] = 1
                with self.subTest(command=value), self.assertRaises(ValueError):
                    gm.validate_command(value, {})
        for drop in (None, [], {}, True, '0', 0.0, -1, 4):
            with self.subTest(drop=drop), self.assertRaises(ValueError):
                gm.validate_command(command('challenge', layer=1, drop_index=drop), {})

    def test_offline_executor_refuses_before_save_access(self):
        for value in commands():
            with self.subTest(command=value), self.assertRaisesRegex(ValueError, '在线魂渊'):
                gm.execute(NS(catalog=NS(policies={})), value, 'a'*32)


class HunyuanBridgeTests(unittest.TestCase):
    def test_live_routes_use_actual_api_signatures_and_preserve_packets(self):
        bridge = object.__new__(gm.LiveGM)
        host = Mock()
        bridge.coordinator = NS(hunyuan=host)
        host.query.return_value = {'highest_layer': 1}
        result, packets = bridge.yulingong_action(command(), 'a'*32)
        self.assertEqual(result['panel'], host.query.return_value)
        self.assertTrue(result['local_rules'])
        self.assertEqual(packets, [])
        host.query.assert_called_once_with()
        for value in commands()[1:]:
            method = getattr(host, value['operation'])
            expected = ({'message': '宿主结果'}, [b'original-packet'])
            method.return_value = expected
            self.assertIs(bridge.yulingong_action(value, 'b'*32), expected)
            args = (1, 1) if value['operation'] == 'challenge' else (1,) if value['operation'] == 'claim' else ()
            method.assert_called_once_with(*args, request_id='b'*32)
            method.side_effect = OSError('host save failed')
            with self.assertRaisesRegex(OSError, 'host save failed'):
                bridge.yulingong_action(value, 'c'*32)

    def test_persisted_invalid_action_cannot_fall_through_to_quit(self):
        bridge = object.__new__(gm.LiveGM)
        host = Mock()
        bridge.coordinator = NS(hunyuan=host)
        for value in (command('win'), command('quit', layer=1)):
            with self.subTest(command=value), self.assertRaises(ValueError):
                bridge.yulingong_action(value, 'a'*32)
        host.assert_not_called()
        self.assertFalse(host.mock_calls)

    def test_real_bus_routes_all_operations_once_and_uses_live_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            bus = gm.CommandBus(Path(folder)/'commands.sqlite3')
            handler = Mock(return_value=({'message': '宿主结果'}, [b'packet']))
            publish = Mock(return_value=dict(actor_id='123', yulingong_hunyuan={'quit_enabled': True}))
            with patch.object(gm, 'snapshot', side_effect=AssertionError('must use live host panel')):
                for number, value in enumerate(commands(), 1):
                    request = format(number, '032x')
                    bus.submit(123, value, request)
                    self.assertEqual(bus.process(None, {'actor_id': 123}, {}, True,
                        yulingong_handler=handler, snapshot_handler=publish), [b'packet'])
                    handler.assert_called_with(value, request)
                    self.assertEqual(bus.get(request)['state'], 'applied')
                    calls = handler.call_count
                    bus.submit(123, value, request)
                    self.assertEqual(bus.process(None, {'actor_id': 123}, {}, True,
                        yulingong_handler=handler, snapshot_handler=publish), [])
                    self.assertEqual(handler.call_count, calls)
                self.assertTrue(bus.read_snapshot(123)['yulingong_hunyuan']['quit_enabled'])

    def test_bus_refuses_offline_and_missing_host_without_generic_execution(self):
        mall = NS(store=NS(state=NS(gm_history={})))
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(gm, 'snapshot', return_value={'actor_id': '123'}), \
                patch.object(gm, 'execute', side_effect=AssertionError('generic executor')):
            bus = gm.CommandBus(Path(folder)/'commands.sqlite3')
            for number, (online, available) in enumerate(((False, True), (True, False)), 1):
                handler = Mock()
                request = format(number, '032x')
                bus.submit(123, command(), request)
                bus.process(mall, {'actor_id': 123}, {}, online,
                            yulingong_handler=handler if available else None)
                handler.assert_not_called()
                self.assertEqual(bus.get(request)['state'], 'error')

    def test_periodic_and_after_command_publish_share_live_snapshot(self):
        bridge = object.__new__(gm.LiveGM)
        bridge.mall, bridge.role, bridge.profile = object(), {'actor_id': 123}, {}
        bridge.coordinator = NS(hunyuan=Mock(), calendar=None, team=None)
        panel = {'quit_enabled': True}
        bridge.coordinator.hunyuan.query.return_value = panel
        with patch.object(gm, 'snapshot', return_value={'actor_id': '123'}):
            self.assertIs(bridge.snapshot()['yulingong_hunyuan'], panel)
        bridge.next_poll = bridge.last_publish = 0
        bridge.level_handler = None
        bridge.emit = Mock()
        bridge.bus = Mock()
        bridge.bus.pending.return_value = []
        with patch.object(bridge, 'snapshot', return_value={'actor_id': '123', 'yulingong_hunyuan': panel}) as snap:
            bridge.poll()
            snap.assert_called_once_with()
            self.assertIs(bridge.bus.publish.call_args.args[0]['yulingong_hunyuan'], panel)
            bridge.next_poll = 0
            bridge.bus.pending.return_value = [{'command': json.dumps(command())}]
            bridge.bus.process.return_value = []
            bridge.poll()
            self.assertEqual(bridge.bus.process.call_args.kwargs['snapshot_handler'], bridge.snapshot)


class HunyuanMemoryHostTests(unittest.TestCase):
    def setUp(self):
        state = State([], {0: (100, 100)}, {}, {}, {})
        state.travel['yulingong'] = initial(NOW)
        ensure_local(state.travel)['hunyuan'] = rules.initial()
        self.store = NS(state=state, wall_clock=lambda: NOW,
                        assert_current_save=Mock(), inventory_guids=PurchaseStore.inventory_guids)
        self.store._commit = Mock(side_effect=lambda draft: setattr(self.store, 'state', copy.deepcopy(draft)))
        self.mall = NS(store=self.store, _restore=Mock(), snapshot_packets=lambda: [b'inventory'],
                       money=lambda: bytes(20+38*8))
        self.c = NS(active=(None, None, self.mall), scene_ready=True,
                    role=dict(actor_id=123, level=130), session_nonce='memory-host',
                    travel=NS(current_location=lambda: {}, change_instance=Mock()))
        self.host = object.__new__(native.Hunyuan)
        self.host.c = self.c
        self.c.hunyuan = self.host
        self.bridge = object.__new__(gm.LiveGM)
        self.bridge.coordinator = self.c

    def pending(self):
        value = self.store.state.travel['yulingong']['local']['hunyuan']
        value['highest_layer'] = 1
        value['pending_rewards']['1'] = dict(drop_index=1, started_at=NOW-2, won_at=NOW-1)

    def test_actual_query_panel_gates_scene_level_injury_and_current_instance(self):
        self.assertTrue(self.host.query()['challenge_enabled'])
        before = copy.deepcopy(self.store.state)
        commits = self.store._commit.call_count
        self.host.query()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store._commit.call_count, commits)
        self.c.scene_ready = False
        self.assertFalse(self.host.query()['challenge_enabled'])
        self.c.scene_ready = True
        self.c.role['level'] = 119
        self.assertFalse(self.host.query()['challenge_enabled'])
        self.c.role['level'] = 130
        self.store.state.powers[0] = (0, 100)
        self.assertFalse(self.host.query()['challenge_enabled'])
        self.store.state.travel['instance'] = dict(id=42, map_id=20501, plane_id=20501,
            phase='complete', dead=[], hunyuan=dict(layer=1, drop_index=1, result='loss'))
        panel = self.host.query()
        self.assertTrue(panel['quit_enabled'])
        self.assertEqual(panel['battle']['result'], 'loss')
        self.assertFalse(panel['challenge_enabled'])

    def test_actual_claim_receipt_survives_sqlite_ack_reopen_without_second_delivery(self):
        self.pending()
        value, request = command('claim', layer=1), 'a'*32
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(gm, 'snapshot', return_value={'actor_id': '123'}):
            path = Path(folder)/'commands.sqlite3'
            bus = gm.CommandBus(path)
            bus.submit(123, value, request)

            def failed_ack(*args):
                with bus.connect() as db:
                    db.execute('SELECT * FROM acceptance_missing_ack_table')

            with patch.object(bus, 'finish', side_effect=failed_ack):
                with self.assertRaises(sqlite3.OperationalError):
                    bus.process(self.mall, self.c.role, {}, True, yulingong_handler=self.bridge.yulingong_action)
            saved = copy.deepcopy(self.store.state)
            commits = self.store._commit.call_count
            self.assertIn(request, saved.gm_history)
            self.assertEqual(saved.travel['yulingong']['local']['hunyuan']['claimed_layers'], [1])
            self.assertTrue(saved.items)
            self.assertTrue(saved.wallets)
            self.assertEqual(bus.get(request)['state'], 'pending')
            bus = gm.CommandBus(path)
            self.assertTrue(bus.process(self.mall, self.c.role, {}, True,
                yulingong_handler=self.bridge.yulingong_action))
            self.assertEqual(bus.get(request)['state'], 'applied')
            self.assertEqual(self.store.state, saved)
            self.assertEqual(self.store._commit.call_count, commits)
            bus.submit(123, value, 'b'*32)
            bus.process(self.mall, self.c.role, {}, True, yulingong_handler=self.bridge.yulingong_action)
            self.assertEqual(bus.get('b'*32)['state'], 'error')
            self.assertEqual(self.store.state, saved)
        with self.assertRaises(ValueError):
            self.bridge.yulingong_action(command('quit'), request)

    def test_actual_save_failure_propagates_and_bus_reports_no_receipt_or_reward(self):
        self.pending()
        before = copy.deepcopy(self.store.state)
        self.store._commit.side_effect = OSError('save boundary')
        with self.assertRaisesRegex(OSError, 'save boundary'):
            self.bridge.yulingong_action(command('claim', layer=1), 'a'*32)
        self.assertEqual(self.store.state, before)
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(gm, 'snapshot', return_value={'actor_id': '123'}):
            bus = gm.CommandBus(Path(folder)/'commands.sqlite3')
            bus.submit(123, command('claim', layer=1), 'b'*32)
            self.assertEqual(bus.process(self.mall, self.c.role, {}, True,
                yulingong_handler=self.bridge.yulingong_action), [])
            self.assertEqual(bus.get('b'*32)['state'], 'error')
            self.assertIn('save boundary', json.loads(bus.get('b'*32)['result'])['message'])
        self.assertEqual(self.store.state, before)

    def test_host_rejects_non_panel_infinite_mode_without_travel_or_fake_codec(self):
        self.store.state.travel['yulingong']['local']['hunyuan']['highest_layer'] = 100
        panel = self.host.query()
        self.assertEqual(panel['next_layer_info']['layer'], 101)
        self.assertEqual([mode['drop_index'] for mode in panel['drop_options']], [0, 1])
        before = copy.deepcopy(self.store.state)
        with self.assertRaisesRegex(ValueError, '没有多倍'):
            self.bridge.yulingong_action(command('challenge', layer=101, drop_index=3), 'a'*32)
        self.assertEqual(self.store.state, before)
        self.c.travel.change_instance.assert_not_called()
        self.assertFalse(native.REQUESTS)
        self.assertIsNone(self.host.handle_request(0x43CD, b''))


class HunyuanUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (CORE/'gm_ui.js').read_bytes()
        cls.ui = cls.raw.decode('utf8').replace('\r\n', '\n')

    def function(self, name):
        match = re.search(r'^(?:async )?function '+re.escape(name)+r'\([^\n]*', self.ui, re.M)
        self.assertIsNotNone(match, name)
        return match.group() if match.group().endswith('}') else self.ui[
            match.start():self.ui.index('\n}', match.end())+2]

    def test_crlf_v4_v6_v7_gates_events_and_shared_retry_are_preserved(self):
        self.assertEqual(self.raw.count(b'\n'), self.raw.count(b'\r\n'))
        self.assertIn('【本地10波规则】', self.ui)
        self.assertIn('state.live_gm_version>=4', self.function('canV4'))
        self.assertIn('state.live_gm_version>=6', self.function('smelterReady'))
        for term in ('.online', 'actor_id===actor', 'state.game_running', 'state.live_gm_version>=7'):
            self.assertIn(term, self.function('hunyuanReady'))
        for name in ('draw', 'controls'):
            self.assertIn('hunyuanControl();', self.function(name))
        self.assertIn('submit(command,button)', self.function('sendHunyuan'))
        self.assertNotIn('randomUUID', self.function('sendHunyuan'))
        self.assertIn('sendHunyuan(button.dataset.hunyuanOperation,button)', self.ui)

    def test_actual_panels_ui_vm_commands_costs_training_pending_exit_gates_and_retry(self):
        fixture = HunyuanMemoryHostTests('runTest')
        fixture.setUp()
        fixtures = {'initial': fixture.host.query()}
        fixture.store.wall_clock = lambda: rules.catalog()['season']['starts_at'] + 1
        fixtures['locked'] = fixture.host.query()
        fixture.store.wall_clock = lambda: NOW
        fixture.pending()
        fixtures['pending'] = fixture.host.query()
        value = fixture.store.state.travel['yulingong']['local']['hunyuan']
        value['highest_layer'] = 100
        fixtures['infinite'] = fixture.host.query()
        value['highest_layer'] = 998
        fixtures['last'] = fixture.host.query()
        fixture.store.state.travel['instance'] = dict(id=42, map_id=20501, plane_id=20501,
            phase='complete', dead=[], hunyuan=dict(layer=1, drop_index=1, result='loss'))
        fixtures['ended'] = fixture.host.query()
        snippets = '\n'.join(self.function(name) for name in
            ('hunyuanReady', 'hunyuanControl', 'sendHunyuan', 'disabled', 'submit', 'commandLabel'))
        program = r'''
const assert=require('node:assert/strict'),vm=require('node:vm');
const fixtures=__FIXTURES__,nodes=new Map(),posts=[],notices=[];
const buttons=['query','challenge','claim','quit'].map(operation=>({dataset:{hunyuanOperation:operation},disabled:true}));
let generated=0,dropAck=false;
class Element{
 constructor(){this.dataset={};this.disabled=true;this.textContent='';this.options=[]}
 set innerHTML(value){this.options=Array.from(value.matchAll(/<option value="([^"]*)"([^>]*)>([\s\S]*?)<\/option>/g),m=>({value:m[1],disabled:/\bdisabled\b/.test(m[2]),selected:false}));if(this.options.length)this.options[0].selected=true}
 get value(){return this.options.find(option=>option.selected)?.value||''}
 set value(value){for(const option of this.options)option.selected=option.value===String(value)}
}
const sandbox={actor:'1',state:null,failedRequest:null,hunyuanSelection:'',walletNames:{},
 $:id=>{if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id)},
 document:{querySelectorAll:selector=>{assert.equal(selector,'[data-hunyuan-operation]');return buttons}},
 toast:(...args)=>notices.push(args),crypto:{randomUUID:()=>{generated++;return generated.toString(16).padStart(32,'0')}},
 refresh:async()=>{},api:async(path,body)=>{assert.equal(path,'/api/command');posts.push(JSON.parse(JSON.stringify(body)));if(dropAck){dropAck=false;throw Error('synthetic ACK loss')}return {id:body.request_id}}};
const context=vm.createContext(sandbox);vm.runInContext(__SNIPPETS__,context);
const run=code=>vm.runInContext(code,context),node=id=>sandbox.$('yulingong-hunyuan-'+id),button=op=>buttons.find(b=>b.dataset.hunyuanOperation===op);
sandbox.controls=()=>run('hunyuanControl()');
function select(panel=fixtures.initial){sandbox.actor='1';sandbox.state={game_running:true,live_gm_version:7,roles:[{actor_id:'1',name:'专项'}],selected:{actor_id:'1',online:true,yulingong_hunyuan:JSON.parse(JSON.stringify(panel))}};sandbox.controls()}
async function send(operation){await run("sendHunyuan('"+operation+"',document.querySelectorAll('[data-hunyuan-operation]').find(b=>b.dataset.hunyuanOperation==='"+operation+"'))")}
(async()=>{
 select();assert.equal(button('query').disabled,false);assert.equal(button('challenge').disabled,false);assert.equal(button('claim').disabled,true);assert.equal(button('quit').disabled,true);
 assert.equal(node('layer').value,'1');assert.equal(node('drop').value,'1');assert.match(node('cost').textContent,/本次体力 15/);
 dropAck=true;await send('challenge');await send('challenge');assert.equal(posts.length,2);assert.equal(generated,1);assert.deepEqual(posts[0],posts[1]);
 assert.deepEqual(posts[0].command,{action:'yulingong_hunyuan',operation:'challenge',layer:1,drop_index:1});
 node('drop').value='0';sandbox.controls();assert.match(node('cost').textContent,/免费训练/);assert.match(node('cost').textContent,/本次体力 0/);await send('challenge');assert.equal(posts.at(-1).command.drop_index,0);
 select(fixtures.locked);node('drop').value='2';sandbox.controls();assert.equal(button('challenge').disabled,true);const lockedCount=posts.length;await send('challenge');assert.equal(posts.length,lockedCount);assert.equal(node('drop').options.find(option=>option.value==='2').disabled,true);
 await send('query');assert.deepEqual(posts.at(-1).command,{action:'yulingong_hunyuan',operation:'query'});
 const beforeInvalid=posts.length;await send('claim');await send('quit');assert.equal(posts.length,beforeInvalid);
 select(fixtures.pending);assert.equal(button('claim').disabled,false);await send('claim');assert.deepEqual(posts.at(-1).command,{action:'yulingong_hunyuan',operation:'claim',layer:1});
 select(fixtures.infinite);assert.equal(node('layer').value,'101');assert.deepEqual(node('drop').options.map(option=>option.value),['0','1']);assert.match(node('cost').textContent,/本层无原表奖励/);
 select(fixtures.last);await send('challenge');assert.equal(posts.at(-1).command.layer,999);assert.equal(posts.at(-1).command.drop_index,1);
 select(fixtures.ended);assert.equal(button('challenge').disabled,true);assert.equal(button('quit').disabled,false);assert.match(node('battle').textContent,/已结束.*失败/);await send('quit');assert.deepEqual(posts.at(-1).command,{action:'yulingong_hunyuan',operation:'quit'});
 for(const change of [()=>sandbox.state.live_gm_version=6,()=>sandbox.state.selected.online=false,()=>sandbox.state.game_running=false,()=>sandbox.actor='2']){select();change();sandbox.controls();assert.ok(buttons.every(button=>button.disabled));const count=posts.length;await send('query');assert.equal(posts.length,count)}
 select();sandbox.state.selected.yulingong_hunyuan=null;sandbox.controls();assert.equal(button('query').disabled,false);assert.equal(button('challenge').disabled,true);await send('query');
 select();button('query').dataset.busy='1';button('query').disabled=true;sandbox.controls();assert.ok(buttons.every(button=>button.disabled));delete button('query').dataset.busy;
 sandbox.state=null;sandbox.controls();assert.ok(buttons.every(button=>button.disabled));assert.equal(node('summary').textContent,'');
 assert.equal(sandbox.failedRequest,null);process.stdout.write('hunyuan actual-panel UI VM passed\n');
})().catch(error=>{console.error(error);process.exitCode=1});
'''
        program = program.replace('__FIXTURES__', json.dumps(fixtures, ensure_ascii=False))
        program = program.replace('__SNIPPETS__', json.dumps(snippets, ensure_ascii=False))
        result = subprocess.run(['node', '-'], input=program, cwd=CORE, text=True,
                                encoding='utf8', capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn('actual-panel UI VM passed', result.stdout)


if __name__ == '__main__':
    unittest.main()
