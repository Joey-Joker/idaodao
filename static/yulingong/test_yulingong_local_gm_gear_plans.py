"""GM v7装备/方案：真实纯投影、内存宿主、临时SQLite与UI VM；不启动Coordinator。"""
import copy
from dataclasses import replace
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
from native_items import EquipmentItem, NormalItem
from native_purchase_store import State
import yulingong_gear as gear
import yulingong_plans as plans

BIG = 9007199254740993


def gear_command(operation='exchange', **req):
    return dict(action='yulingong_gear', operation=operation, **req)


def plan_command(operation='save', plan_slot=1, **req):
    return dict(action='yulingong_plans', operation=operation, plan_slot=plan_slot, **req)


def commands():
    target = dict(item_guid=str(BIG), bag_pos=0)
    return [*(gear_command('exchange', kind=kind, count=1) for kind in
              ('card', 'active', 'exclusive', 'common', '19000', '19699')),
            *(gear_command(op, **target) for op in ('open', 'initialize', 'quench', 'decompose')),
            gear_command('polish', **target, material_count=1),
            gear_command('fuse', items=[dict(item_guid=str(BIG+i), bag_pos=i) for i in range(4)]),
            plan_command(slots=None, name=None), plan_command(slots={}, name='空装'),
            plan_command(slots={'card:1': str(BIG)}, name='常用'),
            plan_command('rename', name='改名'),
            *(plan_command(op) for op in ('load', 'delete', 'share'))]


def panel_state():
    value = State([], {}, {}, {}, {})
    value.wallets['native_money_27'] = 10000
    value.next_guid = BIG + 100
    value.items = [EquipmentItem(4030111, BIG, 0, 0),
                   NormalItem(19000, BIG+1, 1000, 1),
                   NormalItem(19699, BIG+2, 1000, 2)]
    tid = next(int(k) for k, row in gear.catalog()['yufu'].items()
               if row['quality'] == 1 and row['kind'] == 'active' and row['weight'] > 0)
    value.items += [EquipmentItem(tid, BIG+i, i, 0) for i in range(3, 7)]
    voucher = next(int(k) for k in gear.catalog()['vouchers'])
    value.items.append(NormalItem(voucher, BIG+7, 1, 7))
    return value


def profile():
    return dict(name='专项', skills=[], primary=[100]*6, fight=[100]*169)


class GearPlansCommandTests(unittest.TestCase):
    def test_all_exact_operations_and_uint64_max_are_valid(self):
        self.assertEqual(gm.GM_VERSION, 8)
        for command in commands() + [gear_command('open', item_guid=str(2**64-1), bag_pos=65535),
                                    gear_command('exchange', kind='19000', count=9999)]:
            with self.subTest(command=command):
                self.assertIs(gm.validate_command(command, {}), command)

    def test_missing_extra_nested_req_and_host_talent_fields_are_rejected(self):
        for command in commands():
            invalid = [{k: v for k, v in command.items() if k != missing} for missing in command]
            invalid += [dict(command, **{key: 1}) for key in
                        ('golden_upgrade', 'extra_output_pct', 'occupied_guids',
                         'protected_guids', 'req', 'request_id', 'currency')]
            for value in invalid:
                with self.subTest(value=value), self.assertRaises(ValueError):
                    gm.validate_command(value, {})

    def test_operation_and_exchange_boundaries_are_business_errors(self):
        for action in ('yulingong_gear', 'yulingong_plans'):
            base = gear_command('open', item_guid='1', bag_pos=0) if action.endswith('gear') else plan_command('load')
            for operation in (None, [], {}, True, 1, '', 'win'):
                with self.subTest(action=action, operation=operation), self.assertRaises(ValueError):
                    gm.validate_command(dict(base, operation=operation), {})
        for kind in (None, [], {}, 19000, True, 'unknown'):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                gm.validate_command(gear_command('exchange', kind=kind, count=1), {})
        for kind in ('card', 'active', 'exclusive', 'common', '19000', '19699'):
            for count in (None, True, False, '1', 1.0, 0, -1, 10000, 2 if kind == 'card' else 10000):
                with self.subTest(kind=kind, count=count), self.assertRaises(ValueError):
                    gm.validate_command(gear_command('exchange', kind=kind, count=count), {})

    def test_exact_guid_strings_positions_and_material_counts(self):
        for guid in (None, [], {}, True, BIG, '0', '01', '-1', '+1', '１', '1.0', str(2**64), '1'*100):
            for command in (gear_command('open', item_guid=guid, bag_pos=0),
                            plan_command(slots={'card:1': guid}, name=None)):
                with self.subTest(command=command), self.assertRaises(ValueError):
                    gm.validate_command(command, {})
        for key, values in (('bag_pos', (None, True, '1', 1.0, -1, 65536)),
                            ('material_count', (None, True, '1', 1.0, 0, 10000))):
            for value in values:
                command = gear_command('polish', item_guid='1', bag_pos=0, material_count=1)
                command[key] = value
                with self.subTest(command=command), self.assertRaises(ValueError):
                    gm.validate_command(command, {})

    def test_fusion_requires_four_distinct_exact_location_objects(self):
        valid = [dict(item_guid=str(BIG+i), bag_pos=i) for i in range(4)]
        for items in (None, {}, (), valid[:3], valid+[valid[0]], [valid[0]]*4,
                      [dict(valid[0], extra=1), *valid[1:]], [None, *valid[1:]],
                      [dict(item_guid='1'), *valid[1:]],
                      [dict(item_guid=BIG, bag_pos=0), *valid[1:]]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                gm.validate_command(gear_command('fuse', items=items), {})

    def test_plan_slot_name_and_explicit_slot_identity(self):
        for slot in (None, [], {}, True, '1', 1.0, 0, 4):
            with self.subTest(slot=slot), self.assertRaises(ValueError):
                gm.validate_command(plan_command('load', slot), {})
        for name in ('', ' x', 'x ', 'a\nb', '\t', 'x'*33, None, [], True):
            with self.subTest(name=name), self.assertRaises(ValueError):
                gm.validate_command(plan_command('rename', name=name), {})
        for slots in ([], 'automatic', {'card:0': '1'}, {'card:7': '1'},
                      {'active:2': '1'}, {'card:1': '1', 'card:2': '1'}):
            with self.subTest(slots=slots), self.assertRaises(ValueError):
                gm.validate_command(plan_command(slots=slots, name=None), {})

    def test_generic_executor_refuses_before_save_access(self):
        for command in commands():
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, '在线羽林宫'):
                gm.execute(NS(catalog=NS(policies={})), command, 'a'*32)


class GearPlansBridgeTests(unittest.TestCase):
    def test_live_dispatch_preserves_exact_command_request_and_host_errors(self):
        bridge = object.__new__(gm.LiveGM)
        bridge.coordinator = Mock()
        for command, method in ((commands()[0], 'gm_gear'), (plan_command('load'), 'gm_plans')):
            host = getattr(bridge.coordinator.yulingong, method)
            expected = ({'message': method}, [b'packet'])
            host.return_value = expected
            self.assertIs(bridge.yulingong_action(command, 'b'*32), expected)
            host.assert_called_once_with(command, 'b'*32)
            host.side_effect = OSError('save boundary')
            with self.assertRaisesRegex(OSError, 'save boundary'):
                bridge.yulingong_action(command, 'c'*32)
        bridge.coordinator.yulingong_dungeon.fire_action.assert_not_called()

    def test_bus_routes_every_operation_and_completed_retry_is_inert(self):
        with tempfile.TemporaryDirectory() as folder:
            bus = gm.CommandBus(Path(folder)/'commands.sqlite3')
            handler = Mock(return_value=({'message': '本地事务已保存'}, [b'update']))
            with patch.object(gm, 'snapshot', return_value=dict(actor_id='123')), \
                    patch.object(gm, 'execute', side_effect=AssertionError('generic executor')):
                for i, command in enumerate(commands(), 1):
                    request = format(i, '032x')
                    bus.submit(123, command, request)
                    self.assertEqual(bus.process(None, dict(actor_id=123), {}, True,
                                                 yulingong_handler=handler), [b'update'])
                    handler.assert_called_with(command, request)
                    self.assertEqual(bus.get(request)['state'], 'applied')
                    count = handler.call_count
                    bus.submit(123, command, request)
                    self.assertEqual(bus.process(None, dict(actor_id=123), {}, True,
                                                 yulingong_handler=handler), [])
                    self.assertEqual(handler.call_count, count)

    def test_offline_or_missing_handler_rejects_without_host_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            bus = gm.CommandBus(Path(folder)/'commands.sqlite3')
            mall = NS(store=NS(state=NS(gm_history={})))
            with patch.object(gm, 'snapshot', return_value=dict(actor_id='123')):
                for i, (command, online, available) in enumerate(
                        ((c, o, a) for c in (commands()[0], plan_command('load'))
                         for o, a in ((False, True), (True, False))), 1):
                    handler = Mock()
                    request = format(i, '032x')
                    bus.submit(123, command, request)
                    self.assertEqual(bus.process(mall, dict(actor_id=123), {}, online,
                        yulingong_handler=handler if available else None), [])
                    self.assertEqual(bus.get(request)['state'], 'error')
                    handler.assert_not_called()

    def fixture(self):
        from static.yulingong.test_yulingong_campaign_host import CampaignHostTests
        fixture = CampaignHostTests('test_gear_exchange_plan_selection_and_protected_decompose')
        fixture.setUp()
        fixture.c.profile.update(profile())
        fixture.c.profile['_ratings'] = dict(zhanli=plans.rating(fixture.c.profile)['zhanli'])
        bridge = object.__new__(gm.LiveGM)
        bridge.coordinator = NS(yulingong=fixture.host)
        return fixture, bridge

    def test_real_memory_host_exchange_save_load_protection_and_sqlite_ack_reconnect(self):
        fixture, bridge = self.fixture()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'commands.sqlite3'
            bus = gm.CommandBus(path)
            sequence = [gear_command('exchange', kind='card', count=1),
                        plan_command(slots=None, name='常用'), plan_command('load')]
            with patch.object(gm, 'snapshot', return_value=dict(actor_id='123')):
                for i, command in enumerate(sequence, 20):
                    request = format(i, '032x')
                    gm.validate_command(command, {})
                    bus.submit(123, command, request)
                    before = fixture.store.state.wallets['native_money_27']
                    with patch.object(bus, 'finish', side_effect=sqlite3.OperationalError('ACK interrupted')):
                        with self.assertRaisesRegex(sqlite3.OperationalError, 'ACK interrupted'):
                            bus.process(fixture.mall, fixture.c.role, fixture.c.profile, True,
                                        yulingong_handler=bridge.yulingong_action)
                    saved = copy.deepcopy(fixture.store.state)
                    commits = fixture.store._commit.call_count
                    self.assertIn(request, saved.gm_history)
                    self.assertEqual(bus.get(request)['state'], 'pending')
                    self.assertEqual(saved.wallets['native_money_27'], before-(500 if i == 20 else 0))
                    bus = gm.CommandBus(path)
                    bus.process(fixture.mall, fixture.c.role, fixture.c.profile, True,
                                yulingong_handler=bridge.yulingong_action)
                    self.assertEqual(bus.get(request)['state'], 'applied')
                    self.assertEqual(fixture.store.state, saved)
                    self.assertEqual(fixture.store._commit.call_count, commits)
                item = fixture.store.state.items[0]
                protected = gear.panel_snapshot(fixture.store.state,
                    protected_guids=plans.referenced_guids(fixture.store.state.travel))
                self.assertFalse(protected['items'][0]['actions']['decompose']['enabled'])
                before = copy.deepcopy(fixture.store.state)
                request = 'e'*32
                bus.submit(123, gear_command('decompose', item_guid=str(item.guid), bag_pos=item.position), request)
                bus.process(fixture.mall, fixture.c.role, fixture.c.profile, True,
                            yulingong_handler=bridge.yulingong_action)
                self.assertEqual(bus.get(request)['state'], 'error')
                self.assertEqual(fixture.store.state, before)

    def test_real_host_save_failure_leaves_currency_inventory_and_receipt_unchanged(self):
        fixture, bridge = self.fixture()
        for i, command in enumerate((gear_command('exchange', kind='card', count=1),
                                      plan_command(slots={}, name='空装')), 30):
            before = copy.deepcopy(fixture.store.state)
            with patch.object(fixture.store, '_commit', side_effect=OSError('disk full')):
                with self.assertRaisesRegex(OSError, 'disk full'):
                    bridge.yulingong_action(command, format(i, '032x'))
            self.assertEqual(fixture.store.state, before)

    def test_current_observed_and_frozen_season_use_the_actual_rating_formula(self):
        fixture, bridge = self.fixture()
        fixture.c.profile['_ratings']['zhanli'] = 999999999
        expected = plans.rating(fixture.c.profile)['zhanli']
        bridge.yulingong_action(gear_command('exchange', kind='card', count=1), 'a'*32)
        bridge.yulingong_action(dict(action='yulingong_season', operation='settle', season_id=6), 'b'*32)
        frozen = fixture.store.state.travel['yulingong']['local']['season']['settled']
        self.assertEqual(frozen['highest_zhanli'], expected)
        fixture.c.profile['fight'] = [200]*169
        current = plans.rating(fixture.c.profile)['zhanli']
        self.assertGreater(current, expected)
        bridge.yulingong_action(plan_command(slots={}, name='空装'), 'c'*32)
        season = fixture.store.state.travel['yulingong']['local']['season']
        self.assertEqual(season['observed']['highest_zhanli'], current)
        self.assertEqual(season['settled']['highest_zhanli'], expected)
        self.assertEqual(plans.panel_snapshot(fixture.store.state, fixture.c.profile)['rating']['zhanli'], current)


class GearPlansSnapshotTests(unittest.TestCase):
    def snapshot(self, state, actual):
        policies = {item.template_id: NS(kind='equipment' if type(item) is EquipmentItem else 'normal')
                    for item in state.items}
        mall = NS(store=NS(state=state), catalog=NS(policies=policies),
                  items=NS(bag=NS(effect_handler=NS(powers={}))))
        with patch('gm_features.item_catalog', return_value={}), \
                patch('gm_features.supplement', side_effect=lambda *args: {'presets': {}}), \
                patch('yulingong_smelter.panel_snapshot', return_value={}):
            return gm.snapshot(mall, dict(actor_id=123, name='专项', level=1), actual, True)

    def test_actual_projections_protection_current_rating_and_read_only(self):
        state, actual = panel_state(), profile()
        plans.save(state, 1, {'card:1': str(BIG)}, '常用')
        before = copy.deepcopy(state)
        with patch.object(gear, 'panel_snapshot', wraps=gear.panel_snapshot) as gear_panel, \
                patch.object(plans, 'panel_snapshot', wraps=plans.panel_snapshot) as plan_panel:
            result = self.snapshot(state, actual)
            gear_panel.assert_called_once_with(state, protected_guids=(BIG,))
            plan_panel.assert_called_once_with(state, actual)
        self.assertEqual(result['yulingong_plans']['rating'], plans.rating(actual))
        card = next(row for row in result['yulingong_gear']['items'] if row['item_guid'] == str(BIG))
        self.assertTrue(card['protected'])
        self.assertFalse(card['actions']['decompose']['enabled'])
        self.assertEqual(state, before)
        self.assertIsInstance(card['item_guid'], str)

    def test_projection_io_failure_and_missing_actual_attributes_are_not_hidden(self):
        for module in (gear, plans):
            with patch.object(module, 'panel_snapshot', side_effect=OSError('projection failure')):
                with self.assertRaisesRegex(OSError, 'projection failure'):
                    self.snapshot(panel_state(), profile())
        with self.assertRaises(KeyError):
            self.snapshot(panel_state(), dict(name='错误夹具', skills=[]))


class GearPlansUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (CORE/'gm_ui.js').read_bytes()
        cls.ui = cls.raw.decode('utf8').replace('\r\n', '\n')

    def function(self, name):
        match = re.search(r'^(?:async )?function '+re.escape(name)+r'\([^\n]*', self.ui, re.M)
        self.assertIsNotNone(match, name)
        return match.group() if match.group().endswith('}') else self.ui[
            match.start():self.ui.index('\n}', match.end())+2]

    def test_crlf_v7_gates_events_labels_and_retry_are_preserved(self):
        self.assertEqual(self.raw.count(b'\n'), self.raw.count(b'\r\n'))
        for name in ('gearReady', 'plansReady'):
            for term in ('.online', 'actor_id===actor', 'state.game_running', 'state.live_gm_version>=7'):
                self.assertIn(term, self.function(name))
        self.assertIn('state.live_gm_version>=4', self.function('canV4'))
        self.assertIn('state.live_gm_version>=6', self.function('smelterReady'))
        for name in ('draw', 'controls'):
            for call in ('gearControl();', 'plansControl();', 'historyControl();', 'seasonControl();'):
                self.assertIn(call, self.function(name))
        for name in ('sendGear', 'sendPlans'):
            self.assertIn('submit(', self.function(name))
            self.assertNotIn('randomUUID', self.function(name))
            self.assertNotIn('Number(item.item_guid)', self.function(name))
        self.assertIn('免费保存方案', self.ui)
        self.assertIn('失败也扣材料', self.function('gearControl'))
        self.assertIn('真实合成本地战力', self.function('plansControl'))
        self.assertIn('role.yulingong_plans.rating.zhanli', self.function('seasonControl'))

    def test_real_panels_ui_vm_costs_guid_drafts_gates_operations_and_same_id_retry(self):
        state = panel_state()
        actual = profile()
        fixtures = dict(gear=gear.panel_snapshot(state), plans=plans.panel_snapshot(state, actual))
        plans.save(state, 1, {'card:1': str(BIG)}, '常用')
        plans.share(state, 1)
        fixtures['saved'] = plans.panel_snapshot(state, actual)
        fixtures['protected'] = gear.panel_snapshot(state, protected_guids=plans.referenced_guids(state.travel))
        state.items[0] = replace(state.items[0], position=9)
        fixtures['moved'] = plans.panel_snapshot(state, actual)
        state.wallets['native_money_27'] = 0
        fixtures['poor'] = gear.panel_snapshot(state)
        state = panel_state()
        count = fixtures['gear']['items'][0]['actions']['polish']['materials_to_max']
        gear.apply(state, 'polish', dict(item_guid=str(BIG), bag_pos=0, material_count=count),
                   occupied_guids={item.guid for item in state.items})
        fixtures['maxgear'] = gear.panel_snapshot(state)
        names = ('gearReady', 'gearControl', 'sendGear', 'plansReady', 'planSlotLabel',
                 'plansControl', 'sendPlans', 'disabled', 'submit', 'commandLabel')
        snippets = '\n'.join(self.function(name) for name in names)
        program = r'''
const assert=require('node:assert/strict'),vm=require('node:vm');
const fixtures=__FIXTURES__,nodes=new Map(),posts=[],notices=[];
const gears=['exchange','open','polish','quench','decompose','fuse'].map(operation=>({dataset:{gearOperation:operation},disabled:true}));
const plans=['save','load','rename','delete','share'].map(operation=>({dataset:{plansOperation:operation},disabled:true}));
let planSelects=[],generated=0,drop=false;
class Element{
 constructor(id){this.id=id;this.dataset={};this.disabled=true;this.textContent='';this.html='';this._value='';this.options=[];this.multiple=id.endsWith('-fuse');this.isSelect=/(kind|item|fuse|number|mode)$/.test(id)||id.startsWith('slot:')}
 set innerHTML(value){
  this.html=value;this.options=Array.from(value.matchAll(/<option value="([^"]*)"([^>]*)>([\s\S]*?)<\/option>/g),m=>({value:m[1],selected:/\bselected\b/.test(m[2]),disabled:/\bdisabled\b/.test(m[2])}));
  if(!this.multiple&&this.options.length&&!this.options.some(o=>o.selected))this.options[0].selected=true;
  if(this.id==='yulingong-plan-slots')planSelects=Array.from(value.matchAll(/<select class="full" data-plan-slot="([^"]+)">([\s\S]*?)<\/select>/g),m=>{const e=new Element('slot:'+m[1]);e.dataset.planSlot=m[1];e.innerHTML=m[2];return e});
 }
 get innerHTML(){return this.html}
 get value(){return this.isSelect?(this.options.find(o=>o.selected)?.value||''):this._value}
 set value(value){if(this.isSelect){for(const option of this.options)option.selected=option.value===String(value)}else this._value=String(value)}
 get selectedOptions(){return this.options.filter(o=>o.selected)}
}
const sandbox={actor:'1',state:null,failedRequest:null,gearActor:'',gearKind:'',gearItemKey:'',plansLoaded:'',walletNames:{},
 $:id=>{if(!nodes.has(id))nodes.set(id,new Element(id));return nodes.get(id)},
 document:{querySelectorAll:selector=>{if(selector==='[data-gear-operation]')return gears;if(selector==='[data-plans-operation]')return plans;if(selector==='[data-plan-slot]')return planSelects;throw Error(selector)}},
 esc:value=>String(value),money:value=>BigInt(value).toLocaleString('zh-CN'),toast:(...args)=>notices.push(args),
 crypto:{randomUUID:()=>{generated++;return generated.toString(16).padStart(32,'0')}},refresh:async()=>{},
 api:async(path,body)=>{assert.equal(path,'/api/command');posts.push(JSON.parse(JSON.stringify(body)));if(drop){drop=false;throw Error('synthetic ACK loss')}return {id:body.request_id}}};
const context=vm.createContext(sandbox);vm.runInContext(__SNIPPETS__,context);
const run=code=>vm.runInContext(code,context),node=id=>sandbox.$(id),g=op=>gears.find(b=>b.dataset.gearOperation===op),p=op=>plans.find(b=>b.dataset.plansOperation===op);
node('yulingong-plan-number').innerHTML='<option value="1">1</option><option value="2">2</option><option value="3">3</option>';
node('yulingong-plan-mode').innerHTML='<option value="automatic">auto</option><option value="custom">custom</option>';
const clone=value=>JSON.parse(JSON.stringify(value));
sandbox.controls=()=>run('gearControl();plansControl()');
function select(gear=fixtures.gear,plans=fixtures.plans){sandbox.actor='1';sandbox.state={game_running:true,live_gm_version:7,roles:[{actor_id:'1',name:'专项'}],selected:{actor_id:'1',online:true,yulingong_gear:clone(gear),yulingong_plans:clone(plans)}};sandbox.controls()}
const item=()=>node('yulingong-gear-item'),kind=()=>node('yulingong-gear-kind'),count=()=>node('yulingong-gear-count'),units=()=>node('yulingong-gear-material'),mode=()=>node('yulingong-plan-mode'),name=()=>node('yulingong-plan-name'),slot=id=>planSelects.find(e=>e.dataset.planSlot===id);
async function sendGear(operation){await run("sendGear('"+operation+"',document.querySelectorAll('[data-gear-operation]').find(b=>b.dataset.gearOperation==='"+operation+"'))")}
async function sendPlan(operation){await run("sendPlans('"+operation+"',document.querySelectorAll('[data-plans-operation]').find(b=>b.dataset.plansOperation==='"+operation+"'))")}
(async()=>{
 select();assert.equal(g('exchange').disabled,false);assert.equal(g('polish').disabled,false);assert.equal(g('quench').disabled,true);assert.equal(g('fuse').disabled,true);
 assert.equal(p('save').disabled,false);assert.equal(p('load').disabled,true);assert.equal(planSelects.length,13);
 kind().value='card';sandbox.controls();assert.match(node('yulingong-gear-price').textContent,/500 飞羽币/);assert.match(node('yulingong-plans-summary').textContent,/真实合成本地战力/);
 kind().value='19000';sandbox.controls();count().value='3';sandbox.controls();assert.match(node('yulingong-gear-price').textContent,/合计 60 飞羽币/);
 drop=true;await sendGear('exchange');await sendGear('exchange');assert.equal(posts.length,2);assert.equal(generated,1);assert.deepEqual(posts[0],posts[1]);
 assert.deepEqual(posts[0].command,{action:'yulingong_gear',operation:'exchange',kind:'19000',count:3});
 item().value='9007199254740993';sandbox.controls();units().value='2';sandbox.controls();await sendGear('polish');
 assert.deepEqual(posts.at(-1).command,{action:'yulingong_gear',operation:'polish',item_guid:'9007199254740993',bag_pos:0,material_count:2});
 const beforeInvalid=posts.length;units().value='0';sandbox.controls();await sendGear('polish');assert.equal(posts.length,beforeInvalid);
 units().value='2';sandbox.controls();assert.equal(units().value,'2');
 const voucher=fixtures.gear.items.find(item=>item.kind==='vouchers');item().value=voucher.item_guid;sandbox.controls();assert.equal(g('open').disabled,false);assert.match(node('yulingong-gear-cost').textContent,/飞羽币 0/);await sendGear('open');assert.equal(posts.at(-1).command.item_guid,voucher.item_guid);
 item().value='9007199254740993';sandbox.controls();await sendGear('decompose');assert.equal(posts.at(-1).command.operation,'decompose');
 const fuse=node('yulingong-gear-fuse');for(const option of fuse.options)option.selected=true;sandbox.controls();assert.equal(g('fuse').disabled,false);
 await sendGear('fuse');const fusion=posts.at(-1).command;assert.equal(fusion.operation,'fuse');assert.equal(fusion.items.length,4);
 for(const item of fusion.items){assert.equal(typeof item.item_guid,'string');assert.ok(BigInt(item.item_guid)>BigInt(Number.MAX_SAFE_INTEGER))}
 select(fixtures.maxgear);item().value='9007199254740993';sandbox.controls();assert.equal(g('polish').disabled,true);assert.equal(g('quench').disabled,false);
 assert.match(node('yulingong-gear-cost').textContent,/成功率/);await sendGear('quench');assert.equal(posts.at(-1).command.operation,'quench');
 select(fixtures.protected,fixtures.saved);item().value='9007199254740993';sandbox.controls();assert.equal(g('decompose').disabled,true);assert.match(node('yulingong-gear-detail').textContent,/保护/);
 select(fixtures.poor);assert.equal(g('exchange').disabled,true);assert.match(node('yulingong-gear-price').textContent,/飞羽币不足/);
 select();for(const change of [()=>sandbox.state.live_gm_version=6,()=>sandbox.state.selected.online=false,()=>sandbox.state.game_running=false,()=>sandbox.actor='2']){select();change();sandbox.controls();assert.ok([...gears,...plans].every(b=>b.disabled))}
 select();name().value='我的方案';mode().value='custom';sandbox.controls();slot('card:1').value='9007199254740993';sandbox.controls();
 assert.equal(name().value,'我的方案');assert.equal(slot('card:1').value,'9007199254740993');
 const active=fixtures.plans.available_items.find(item=>item.slots.includes('active:1'));slot('active:1').value=active.item_guid;sandbox.controls();
 drop=true;const start=posts.length,ids=generated;await sendPlan('save');await sendPlan('save');assert.equal(posts.length,start+2);assert.equal(generated,ids+1);assert.deepEqual(posts[start],posts[start+1]);
 assert.deepEqual(posts.at(-1).command,{action:'yulingong_plans',operation:'save',plan_slot:1,slots:{'card:1':'9007199254740993','active:1':active.item_guid},name:'我的方案'});
 mode().value='automatic';name().value='';sandbox.controls();await sendPlan('save');assert.equal(posts.at(-1).command.slots,null);assert.equal(posts.at(-1).command.name,null);
 mode().value='custom';for(const select of planSelects)select.value='';sandbox.controls();await sendPlan('save');assert.deepEqual(posts.at(-1).command.slots,{});
 select(fixtures.gear,fixtures.saved);assert.equal(p('load').disabled,false);assert.match(node('yulingong-plans-share').textContent,/只读分享/);
 name().value='改名后';sandbox.controls();await sendPlan('rename');assert.deepEqual(posts.at(-1).command,{action:'yulingong_plans',operation:'rename',plan_slot:1,name:'改名后'});
 for(const operation of ['load','share','delete']){await sendPlan(operation);assert.deepEqual(posts.at(-1).command,{action:'yulingong_plans',operation,plan_slot:1})}
 select(fixtures.gear,fixtures.moved);assert.equal(p('load').disabled,true);assert.match(node('yulingong-plans-detail').textContent,/定位已变化/);
 select(fixtures.gear,fixtures.saved);const blocked=sandbox.state.selected.yulingong_plans.available_items.find(item=>item.item_guid==='9007199254740993');blocked.selectable=false;blocked.reason='冶炼待选';sandbox.controls();assert.equal(p('save').disabled,true);assert.match(node('yulingong-plans-status').textContent,/待选/);
 select();node('yulingong-plan-number').value='2';sandbox.controls();name().value='草稿2';sandbox.controls();assert.equal(node('yulingong-plan-number').value,'2');assert.equal(name().value,'草稿2');
 sandbox.actor='2';sandbox.controls();assert.equal(name().value,'');assert.equal(node('yulingong-gear-summary').textContent,'');assert.equal(node('yulingong-plans-share').textContent,'');
 sandbox.state=null;sandbox.controls();assert.ok([...gears,...plans].every(b=>b.disabled));
 assert.equal(sandbox.failedRequest,null);process.stdout.write('gear/plans actual-panel UI VM costs, GUIDs, drafts, gates and retry passed\n');
})().catch(error=>{console.error(error);process.exitCode=1});
'''
        program = program.replace('__FIXTURES__', json.dumps(fixtures, ensure_ascii=False))
        program = program.replace('__SNIPPETS__', json.dumps(snippets, ensure_ascii=False))
        result = subprocess.run(['node', '-'], input=program, cwd=CORE, text=True,
                                encoding='utf8', capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn('actual-panel UI VM', result.stdout)


if __name__ == '__main__':
    unittest.main()
