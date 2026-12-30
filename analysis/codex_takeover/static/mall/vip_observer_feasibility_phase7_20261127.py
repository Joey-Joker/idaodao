"""Phase7：只查既有源码并用假socket调用真实路由；不附加进程或导入启动器。"""
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import time
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORKSPACE = ROOT.parents[1]
STEM = Path(__file__).with_suffix('')
sys.path.insert(0, str(ROOT))

from native_terrain_routes import TerrainRoutes


# 仅这些网络/terrain直接来源；不读取career_session、dump、EXE或归档。
SOURCE_RANGES = {
    'offline_prototype.py': [(96, 104), (575, 579), (591, 604), (625, 634)],
    'native_local_server.py': [(179, 195), (347, 357), (367, 394),
                             (554, 561), (589, 602), (608, 649)],
    'native_terrain_routes.py': [(7, 20), (50, 79), (81, 134), (154, 191)],
    'npc_terrain.py': [(8, 13), (131, 144), (230, 246)],
    'static/npc/terrain_bridge.js': [(4, 8), (157, 170), (297, 312)],
    'offline_network_clock.js': [(28, 40)],
    'identity_context_bridge.js': [(54, 64)],
    'raw_socket_capacity.py': [(49, 60)],
    'native_dungeon_transport_probe.py': [(1, 14)],
    'static/dungeons/dungeon_transport_probe.js': [(5, 9), (39, 63), (70, 90)],
}
SOURCES = {name: (ROOT / name).read_bytes() for name in SOURCE_RANGES}


class LoopbackFixture:
    """仅测试替身；没有真实socket和网络IO。"""
    def __init__(self, peer=53001):
        self.peer = peer

    def getpeername(self):
        return ('127.0.0.1', self.peer)

    def getsockname(self):
        return ('127.0.0.1', 54321)


class Phase7ExistingRouteTests(unittest.TestCase):
    def setUp(self):
        self.routes = TerrainRoutes(54321)
        self.sent = []
        self.token = 'phase7-owned-source'
        self.pid = 3210
        self.routes.register_source(self.token, self.pid, self.sent.append)
        self.bridge = self.routes.new_bridge()
        self.socket = LoopbackFixture()
        self.bridge.bind_connection(self.socket)
        self.addCleanup(self.routes.close)

    def receive(self, payload, token=None):
        return self.routes.receive(self.token if token is None else token,
                                   dict(type='send', payload=payload))

    def endpoint(self, sequence=1):
        return dict(kind='native_connection_endpoint', pid=self.pid,
                    sequence=sequence, socket='0x24', host='127.0.0.1',
                    port=53001, server_port=54321)

    def confirm(self, sequence=1):
        endpoint = self.endpoint(sequence)
        self.assertTrue(self.receive(endpoint))
        probe = self.sent[-1]
        self.assertEqual(probe['type'], 'native_connection_probe')
        self.assertTrue(self.receive(dict(endpoint, kind='native_connection_confirmed',
                                          nonce=probe['payload']['nonce'])))
        return endpoint

    def sample(self, actor):
        return dict(kind='npc_player_sample', scene='phase7-owned-scene',
                    actor=str(actor), map_id=1, position=[0, 0, 0, 0],
                    physical_position=[0.0, 0.0, 0.0], z_factor=1)

    def test_endpoint_requires_owned_nonce_confirmation(self):
        endpoint = self.endpoint()
        self.assertTrue(self.receive(endpoint))
        self.assertIsNone(self.bridge.source)
        nonce = self.sent[-1]['payload']['nonce']
        self.assertTrue(self.receive(dict(endpoint, kind='native_connection_confirmed',
                                          nonce=nonce)))
        self.assertIs(self.routes.sources[self.token].active, self.bridge)
        self.assertEqual(self.bridge.endpoint.sequence, 1)

    def test_wrong_pid_nonce_or_unregistered_token_cannot_bind(self):
        self.assertFalse(self.receive(dict(self.endpoint(), pid=self.pid + 1)))
        self.assertFalse(self.receive(self.endpoint(), token='foreign-source'))
        self.assertTrue(self.receive(self.endpoint()))
        self.assertFalse(self.receive(dict(self.endpoint(), kind='native_connection_confirmed',
                                           nonce='0' * 32)))
        self.assertIsNone(self.bridge.source)

    def test_socket_close_and_reuse_require_new_sequence(self):
        endpoint = self.confirm()
        stale_sender = self.bridge.sender
        self.assertTrue(self.receive(dict(endpoint, kind='native_connection_closed')))
        self.assertIsNone(self.bridge.source)
        with self.assertRaisesRegex(RuntimeError, 'no longer owns'):
            stale_sender(dict(type='phase7-noop'))
        self.bridge.close_connection(self.socket)
        self.bridge = self.routes.new_bridge()
        self.socket = LoopbackFixture()
        self.bridge.bind_connection(self.socket)
        self.assertFalse(self.receive(endpoint))
        self.confirm(sequence=2)
        self.assertFalse(self.receive(dict(endpoint, kind='native_connection_closed')))
        self.assertEqual(self.bridge.endpoint.sequence, 2)

    def test_source_retirement_revokes_route_and_old_messages(self):
        endpoint = self.confirm()
        self.assertTrue(self.routes.unregister_source(self.token))
        self.assertIsNone(self.bridge.source)
        self.assertFalse(self.receive(endpoint))
        with self.assertRaisesRegex(ValueError, 'already used'):
            self.routes.register_source(self.token, self.pid, self.sent.append)

    def test_full_64bit_actor_is_not_low32_or_float_identity(self):
        self.confirm()
        actor = (1 << 60) + 0x12345678
        self.bridge.activate('phase7-owned-scene', str(actor), 1)
        self.assertTrue(self.receive(self.sample(actor)))
        self.assertFalse(self.receive(self.sample(actor + (1 << 32))))
        self.assertFalse(self.receive(dict(self.sample(actor), actor=float(actor))))
        self.assertEqual(self.bridge.latest_player[1]['actor'], str(actor))

    def test_existing_route_does_not_accept_claimed_vip_or_clock_completion(self):
        endpoint = self.confirm()
        for kind in ('native_vip_sync_consumed', 'native_primary_clock_consumed'):
            self.assertFalse(self.receive(dict(endpoint, kind=kind, actor='123',
                                               ready=True, native_vip_0=True)))
        self.assertIsNone(self.bridge.latest_player)

    def test_actor_context_change_rejects_previous_sample(self):
        self.confirm()
        actor = (1 << 60) + 7
        self.bridge.activate('phase7-owned-scene', str(actor), 1)
        old = self.sample(actor)
        self.assertTrue(self.receive(old))
        self.bridge.activate('phase7-owned-scene', str(actor + 1), 1)
        self.assertIsNone(self.bridge.latest_player)
        self.assertFalse(self.receive(old))

    def test_existing_probe_and_clock_contracts_do_not_supply_vip_ready(self):
        clock = SOURCES['offline_network_clock.js'].decode('utf8')
        self.assertIn('holder.add(0x100).writeS64(config.offset_seconds)', clock)
        self.assertIn('holder.add(0xf8).readS64()', clock)
        self.assertNotIn('holder.add(0xf8).write', clock)
        probe = SOURCES['static/dungeons/dungeon_transport_probe.js'].decode('utf8')
        specs = probe[probe.index('const SPECS=['):probe.index('];')]
        self.assertEqual(re.findall(r'opcode:(0x[0-9a-f]+)', specs), ['0x3fd', '0x1343'])
        transport = SOURCES['native_local_server.py'].decode('utf8')
        self.assertIn('connection.sendall(payload)', transport)
        self.assertIn('session.response_sent(connection,response)', transport)
        # 这些选定网络/terrain来源没有VIP/校时成功消费点的hook；不宣称全仓不存在。
        for name in ('native_local_server.py', 'static/dungeons/dungeon_transport_probe.js',
                     'raw_socket_capacity.py', 'static/npc/terrain_bridge.js'):
            text = SOURCES[name].decode('utf8').lower()
            for site in ('0x1d178fd', '0x38e32e4', '0x38e3350'):
                self.assertNotIn(site, text, (name, site))


def source_records():
    records = []
    for name, ranges in SOURCE_RANGES.items():
        raw = SOURCES[name]
        lines = raw.decode('utf8').splitlines()
        records.append(dict(path=str((ROOT / name).relative_to(WORKSPACE)).replace('\\', '/'),
                            size=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                            excerpts=[dict(start_line=start, end_line=end,
                                           text='\n'.join(lines[start - 1:end]))
                                      for start, end in ranges]))
    return records


def main():
    output = io.StringIO()
    started = time.perf_counter()
    result = unittest.TextTestRunner(stream=output, verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(Phase7ExistingRouteTests))
    stable = all((ROOT / name).read_bytes() == raw for name, raw in SOURCES.items())
    passed = result.wasSuccessful() and stable
    log = output.getvalue() + f'\nselected_source_bytes_stable={stable}\n'
    STEM.with_suffix('.log').write_text(log, encoding='utf8')
    report = dict(
        schema='vip-observer-feasibility-phase7-v1', date='2026-11-27',
        scope='Existing Frida/network/terrain sources only; no binary, UI-chain, career_session, live process, native call, network IO or shared-source mutation.',
        decision=dict(existing_process_transport_reusable=True,
                      existing_socket_lifecycle_reusable=True,
                      existing_full_rid_context_reusable=True,
                      native_primary_to_socket_generation_proved=False,
                      existing_vip_and_clock_success_events_found=False,
                      end_to_end_observer_implementable_from_checked_sources=False,
                      production_qualification='unknown; native_vip_0_required'),
        findings=[
            dict(id='owned_process_source', evidence=['offline_prototype.py:96-104', 'offline_prototype.py:575-579', 'offline_prototype.py:591-604', 'offline_prototype.py:625-634'],
                 fact='Launcher records image and creation time, attaches its exact created PID, supplies source token from the Python callback closure, registers script.post and unregisters on Frida detach. Token is not supplied by purchase/game payload.'),
            dict(id='real_socket_lifecycle', evidence=['native_local_server.py:589-602', 'native_local_server.py:608-649', 'native_terrain_routes.py:50-134'],
                 fact='Existing Winsock hook emits endpoint sequence/socket/local port/PID, successful closesocket invalidation and nonce probe confirmation rechecking local and peer endpoints. TerrainRoutes binds confirmation to the accepted loopback connection. Connect endpoint event alone is not success; confirmation is required.'),
            dict(id='server_connection_and_send_scope', evidence=['native_local_server.py:179-195', 'native_local_server.py:347-357', 'native_local_server.py:367-394'],
                 fact='Server creates fresh per-accepted-socket handlers and connection serial, binds the actual socket and offers response_sent after its sending route. That is server-side dispatch/write evidence, not native client decode/VIP-copy/time-calibration completion.'),
            dict(id='full_rid_context', evidence=['npc_terrain.py:131-144', 'npc_terrain.py:230-246', 'static/npc/terrain_bridge.js:4-8', 'static/npc/terrain_bridge.js:297-312'],
                 fact='Actor context uses a decimal full-u64 string; live terrain sampler reads MainPlayer+0x508 with readU64 and compares exact actor strings. Scene/actor context validation can be reused but is not a VIP or network-primary readiness source.'),
            dict(id='no_primary_socket_mapping_in_events', evidence=['native_local_server.py:589-602', 'native_terrain_routes.py:7-20', 'raw_socket_capacity.py:49-60', 'static/dungeons/dungeon_transport_probe.js:39-63'],
                 fact='Endpoint contract contains Winsock handle/sequence/port, not original network primary-this or driver binding. Startup RawSocket event is onEnter and reports an allocation object for at most two constructions; diagnostic probe separately snapshots main/secondary wrappers and driver38. Neither exports a proved primary-wrapper -> current Winsock endpoint generation relation.'),
            dict(id='no_success_consumer_carrier', evidence=['native_dungeon_transport_probe.py:1-14', 'static/dungeons/dungeon_transport_probe.js:5-9', 'static/dungeons/dungeon_transport_probe.js:70-90', 'npc_terrain.py:8-13', 'native_terrain_routes.py:132-134'],
                 fact='Optional diagnostic probe only observes0x3fd/0x1343 and logs entry/leave without VIP/clock consumption authority. Terrain result-kind allowlist does not accept VIP/clock completion. Selected network/terrain sources do not hook fixed VIP36/primary-calibration success sites.'),
            dict(id='clock_helpers_not_ready', evidence=['offline_network_clock.js:28-40', 'identity_context_bridge.js:54-64'],
                 fact='offline_network_clock writes tick offset owner+0x100 from host config and verifies +0xf8 unchanged. Identity clock snapshot reads/repeats owner+0xf8 but has no same-generation calibration witness. Neither can supply VIP clock-ready.'),
        ],
        minimal_reuse=dict(
            generation_key=['owned script source token', 'source.pid', 'Endpoint.sequence', 'Endpoint.socket', 'Endpoint.port', 'accepted connection object'],
            actor='Reuse server-authenticated context.actor full decimal u64 plus actual MainPlayer/registry full-RID guards. Scene/history_nonce are not socket generations.',
            revoke='Reuse close_connection, successful native_connection_closed and unregister_source; additionally bind new observer events to the active endpoint tuple on every event.',
            parent_changes_if_closed=['Connect new passive event kinds through existing script message callback and TerrainRoutes, validating the actual source/active endpoint and full RID.', 'Only original successfully consumed VIP36 and primary calibration observations may set their separate per-generation ready bits. No ready field from a caller is a source.']),
        stop=dict(
            exact_missing='Current original primary wrapper/driver must be tied to the confirmed Winsock socket generation, and actual successful VIP36 plus primary-clock consumption must be emitted under that same identity. Neither relation/event is provided by checked existing infrastructure.',
            next_bounded_step='Recover the direct original primary-wrapper/driver-to-Winsock binding, then add passive consume-completion hooks using the already fixed sites. This was not opened in phase7; no new dump scan or runtime attach.',
            runtime='Parent reported no game process in prior turn; this worker did not re-query or launch one.',
            absence_scope='Only the 10 listed current source files; no whole-project claim, replay-body inventory or indirect numeric-route exclusion.',
            native_calls=0, live_process_reads=0, game_processes_started=0,
            shared_production_edits=0, agent_close_requested=False),
        sources=source_records(),
        verification=dict(result='passed' if passed else 'failed', exit_code=0 if passed else 1,
                          test_count=result.testsRun, elapsed_seconds=round(time.perf_counter()-started, 6),
                          selected_source_bytes_stable=stable,
                          mode='Eight tests call actual TerrainRoutes with synthetic Frida messages and fake sockets; static source assertions only. No actual Frida/client consumer was run.',
                          script=str(Path(__file__).resolve()), log=str(STEM.with_suffix('.log').resolve())))
    STEM.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    markdown = '''# VIP phase7：现存观察通道可复用范围

结论：已有真实socket生命周期和进程来源路由可复用，完整RID上下文也可复用；所查基础设施没有提供VIP36或主连接校时成功消费事件，也没有将原主连接对象关联到该Winsock socket代次。本轮不能据此落完整资格observer；继续保留unknown / native_vip_0_required。

## 已存在、可以直接复用

1. offline_prototype.py:575-579记录创建进程的映像、创建时间、PID；625-634附加该PID，并用Python闭包token接收实际Frida消息，detached时撤销来源。可复用当前进程/脚本来源边界，不需要由购买包提供身份。
2. native_local_server.py:589-602与608-649发送endpoint、成功关闭及nonce确认事件。endpoint含PID、socket、sequence、端口；确认时重新读实际local/peer地址。connect事件本身不代表连接成功，必须经过现有probe确认。
3. native_terrain_routes.py:50-134把来源token/PID、Endpoint(sequence,socket,port)与服务端接受的连接绑定；154-191在socket关闭、source撤销时先撤销路由再清理桥。主键应复用这些值与真实connection对象；scene/history_nonce不能冒充网络代次。
4. npc_terrain.py:131-144、230-246和terrain_bridge.js:297-312保留完整u64 RID字符串匹配，客户端读取当前MainPlayer RID。可继续复用角色归属检查。

## 已存在但不能用作VIP同步来源

- native_local_server.py:347-357的sendall/response_sent是本地服务器发送路径；179-195转交的是handler通知。它们不证明原客户端完成解析、VIP复制或校时；回放也不能因此变成当前资格源。
- raw_socket_capacity.py:55-59只在原入口onEnter报告有限构造对象，不是成功入站消费；不能从两次构造顺序猜主/副连接或socket关系。
- 可选dungeon_transport_probe.js:5-9、70-90只观察0x3fd/0x1343的enter/leave，并独立采样主/副wrapper。没有VIP36、1F55/1F5F消费事件。该probe还受显式flag启用和事件/时间预算限制，不是持续资格通道。
- offline_network_clock.js:28-40写的是owner+0x100的tick偏移，并核对owner+0xf8未改变；它不证明VIP的+0xf8已在本代次完成校时。identity_context_bridge.js:54-64只是稳定读取+0xf8，没有校时完成观测。
- npc_terrain.py:8-13的消息kind白名单没有VIP/校时消费事件；TerrainRoutes:132-134最终交该白名单。新增ready=True或新kind不能给现存服务制造来源。

## 精确停止点与最小后续接线

现有Endpoint只暴露Winsock socket/sequence/port；原primary wrapper与driver的诊断快照在另一条通道，没有已证明的原primary-this/driver → 当前确认socket代次映射。即便在固定VIP复制点看到完整RID，也不能仅凭“当前有一条active连接”断言该消费来自这条主连接：原分发器可注册主/副连接。

需要补的直接合同是该映射，以及真实成功消费点在此归属下产生的事件。补齐后可沿用已有script callback → TerrainRoutes，在每条新事件核对source token/PID、完整Endpoint tuple、实际connection、完整RID；只由成功消费观测设置VIP与主校时两个代次内ready，close/detach/换角即撤销。observer可只读取回调寄存器和内存，不调用原生函数；但Frida可安装回调本身并不证明缺失映射。

本轮没有扩展原驱动/句柄逆向、附加进程、启动实例、实现假ready接口或修改共享生产。没有重新运行上一阶段32窗口/15项验证，也没有读取career_session；其哈希漂移由父处理。只列明10份已查源码，未断言全工程或全部间接回放路径不存在事件。

## 本轮实际验证

调用真实TerrainRoutes，底层使用假socket和合成Frida消息，验证nonce确认前不绑定、错PID/token/nonce拒绝、关闭后撤销旧sender、socket重用必须新sequence、退休token拒绝旧消息、完整64位RID/高位碰撞与浮点身份拒绝、换角撤销旧样本，以及现有路由拒绝声称VIP/校时完成的新消息。另定点断言clock/probe合同。

实际结果：TEST_RESULT。它们验证现有Python路由及选定源码合同，未运行真实Frida回调或客户端消费，不计为VIP资格已接通。对应JSON保存来源SHA-256、行号与摘录，log保存本次输出。现有agent保持打开协作。
'''.replace('TEST_RESULT', f'{result.testsRun}项测试，退出{0 if passed else 1}；选定源码在检查期间字节稳定={stable}')
    STEM.with_suffix('.md').write_text(markdown, encoding='utf8')
    print(log)
    print(json.dumps(dict(result=report['verification'], report=str(STEM.with_suffix('.json').resolve())), ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
