"""隔离临时队列与真实GM页面；候选只做mock展示，不执行冶炼或访问存档。"""
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
import copy
import json
import subprocess
import sys
import tempfile
import threading

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from gm_core import CommandBus, GM_VERSION
from gm_server import handler_class

NODE = 'C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
GUID = '9007199254740993'
PANEL = dict(
    forge_level=4, forge_score=1890, currency=10000,
    costs={'1': 100, '2': 300, '3': 200, '4': 200, '5': 100},
    items=[dict(guid=GUID, bag_pos=3, name='测试战牌',
                template_id=99000001,  # 仅UI测试编号，不查模板或发放道具。
                attributes={'21011': 2, '21211': 3},
                options=[dict(AttrID=21011, AttrName='本地属性', AttrValue=2,
                              AttrValueMin=1, AttrValueMax=7)])],
    pending=None,
)


def main():
    artifacts = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else
                 Path(tempfile.mkdtemp(prefix='yulingong-smelter-controls-20261128-')))
    artifacts.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='yulingong-smelter-queue-') as temporary:
        bus = CommandBus(Path(temporary) / 'commands.sqlite3')
        role = dict(actor_id='9000001', name='冶炼本地控件验收', career='五毒', level=150)
        selected = dict(role, online=True, items=[], equipment=[], bag_slots=32,
                        special_bag_slots=300, installed_bag_slots=8, installed_bags=[],
                        wallets={}, powers={}, skills=[], cooldowns={}, presets={},
                        power_labels={}, preset_labels={}, progression=[])

        def state(_actor=None):
            current = copy.deepcopy(selected)
            panel = copy.deepcopy(PANEL)
            history = bus.history()
            # 仅把队列投影为临时待选展示；不扣币、不保存属性、不完成命令。
            for row in reversed(history):
                command = row['command']
                if command['operation'] == 'smelt':
                    mode = command['forge_type']
                    panel['pending'] = dict(
                        guid=command['item_guid'], bag_type=2, bag_pos=command['bag_pos'],
                        forge_type=mode, target_attr=0 if mode == 3 else 21011,
                        value=0 if mode == 3 else {1: 5, 5: 6, 2: 4, 4: 7}[mode],
                        attributes={'21011': 1, '21211': 4} if mode == 3 else {},
                    )
                else:
                    panel['pending'] = None
            current['yulingong_smelter'] = panel
            return dict(roles=[role], selected=current, game_running=True,
                        gm_version=GM_VERSION, live_gm_version=GM_VERSION,
                        active_actor=role['actor_id'], history=history, currencies={},
                        wallet_limits={}, effect_filters={}, worker_error=None)

        app = SimpleNamespace(
            token='isolated-smelter-controls', bus=bus,
            catalog=SimpleNamespace(policies={}), stopping=threading.Event(), state=state,
            role=lambda actor: dict(role, actor_id=int(role['actor_id']))
            if str(actor) == role['actor_id'] else None,
            find_items=lambda *_args: dict(items=[], total=0),
        )
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler_class(app))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            try:
                result = subprocess.run(
                    [NODE, str(Path(__file__).with_suffix('.cjs')),
                     f'http://127.0.0.1:{server.server_port}/', str(artifacts)],
                    capture_output=True, text=True, encoding='utf-8', timeout=90,
                )
            except subprocess.TimeoutExpired as error:
                print(f'Browser subprocess timed out after {error.timeout}s; artifacts: {artifacts}',
                      file=sys.stderr, flush=True)
                for label, captured in (('stdout', error.stdout), ('stderr', error.stderr)):
                    if isinstance(captured, bytes):
                        captured = captured.decode('utf-8', errors='replace')
                    print(f'Captured {label}:\n{captured or "<empty>"}',
                          file=sys.stderr, flush=True)
                print('Queue at timeout: ' + json.dumps([
                    dict(id=row['id'], command=row['command'], state=row['state'])
                    for row in reversed(bus.history())
                ], ensure_ascii=False), file=sys.stderr, flush=True)
                raise
            if result.stderr:
                print(result.stderr, file=sys.stderr, end='')
            if result.returncode:
                print(result.stdout, end='')
                raise SystemExit(result.returncode)
            report = json.loads(result.stdout)
            commands = list(reversed(bus.history()))
            assert len(commands) == len(report['submissions']) == 8
            for row, submitted in zip(commands, report['submissions']):
                assert row['state'] == 'pending'
                assert row['actor'] == submitted['actor_id'] == role['actor_id']
                assert row['id'] == submitted['request_id']
                assert row['command'] == submitted['command']
            assert state()['selected']['yulingong_smelter'] == PANEL
            assert len({row['id'] for row in commands}) == 8
            assert all(Path(path).is_file() and Path(path).stat().st_size > 0
                       for path in report['screenshots'])
            report['queue_check'] = '8 commands remain pending in temporary SQLite; final mock panel equals fixture'
            report['scope'] = 'isolated queue and UI projection only; no debit, attribute commit or player save access'
            print(json.dumps(report, ensure_ascii=False, indent=2))
        finally:
            server.shutdown()
            server.server_close()
            worker.join()


if __name__ == '__main__':
    main()
