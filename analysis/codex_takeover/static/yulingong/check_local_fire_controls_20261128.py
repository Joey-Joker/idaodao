"""隔离HTTP队列和真实GM页面验收；不访问角色存档或游戏进程。"""
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
import copy
import subprocess
import tempfile
import threading
import sys

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from gm_core import CommandBus, GM_VERSION
from gm_server import handler_class
from yulingong_fire import initial

NODE = 'C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
with tempfile.TemporaryDirectory() as temporary:
    bus = CommandBus(Path(temporary) / 'commands.sqlite3')
    role = dict(actor_id='9000001', name='离火本地控件验收', career='五毒', level=150)
    selected = dict(role, online=True, items=[], equipment=[], bag_slots=32,
                    special_bag_slots=300, installed_bag_slots=8, installed_bags=[],
                    wallets={}, powers={}, skills=[], cooldowns={}, presets={},
                    power_labels={}, preset_labels={}, progression=[])
    def state(_actor=None):
        current = copy.deepcopy(selected)
        fire = initial(43001, 1000)
        if bus.history():
            fire.update(phase='forging', temp=860, iron=2, started_at=1000)
        current['yulingong_fire'] = dict(fire, instance_id='9007199254740993', instance_phase='active', remaining=300)
        return dict(roles=[role], selected=current, game_running=True, gm_version=GM_VERSION,
                    live_gm_version=GM_VERSION, active_actor=role['actor_id'], history=bus.history(),
                    currencies={}, wallet_limits={}, effect_filters={}, worker_error=None)
    app = SimpleNamespace(token='isolated-fire-controls', bus=bus, catalog=SimpleNamespace(policies={}),
                          stopping=threading.Event(), state=state,
                          role=lambda actor: dict(role, actor_id=int(role['actor_id'])) if str(actor)==role['actor_id'] else None,
                          find_items=lambda *_args: dict(items=[], total=0))
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler_class(app))
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        result = subprocess.run([NODE, str(Path(__file__).with_suffix('.cjs')),
                                 f'http://127.0.0.1:{server.server_port}/'],
                                capture_output=True, text=True, timeout=90)
        print(result.stdout)
        print(result.stderr)
        if result.returncode:
            raise SystemExit(result.returncode)
        commands = bus.history()
        assert len(commands) == 4
        assert {row['command']['operation'] for row in commands} == {'start','heat','cool','forge'}
        assert all(row['state']=='pending' for row in commands)
        print('Four operations stayed in an isolated temporary queue; no player save access.')
    finally:
        server.shutdown()
        server.server_close()
        worker.join()
