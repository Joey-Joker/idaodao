"""天涯明月刀本地离线控制台（武侠风桌面启动器后端）。

仅监听 127.0.0.1，集中管理本地离线游戏、GM 工具、话本导航、难度/CD 快捷开关、
一键存档备份与目录跳转。所有子进程均独立分离启动，关闭控制台不影响游戏运行。
"""
import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
GAME_ROOT = HERE.parent.parent
STATE_FILE = HERE / 'launcher_server.state.json'
UI_HTML = HERE / 'launcher_ui.html'
BG_IMAGE = HERE / 'static' / 'launcher' / 'wuxia_bg.jpg'
BACKUPS_DIR = HERE / 'gm_backups'
SESSIONS_DIR = HERE / 'offline_sessions'
LAST_LOG = HERE / 'last_session.log'

CAREER_NAMES = {
    0: '真武', 1: '太白', 2: '神威', 3: '丐帮', 4: '唐门', 5: '五毒',
    6: '神刀', 7: '天香', 8: '移花', 9: '少林', 10: '从龙', 11: '雪衣',
    12: '长生', 13: '万象',
}

DIFF_LABELS = {
    'solo': '单人标准',
    'story': '剧情轻松',
    'original': '原版团本',
}


def _ps_json(script):
    try:
        out = subprocess.check_output(
            ['powershell', '-NoProfile', '-Command', script],
            stderr=subprocess.DEVNULL,
            timeout=5,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        ).decode('utf-8', errors='replace').strip()
        return json.loads(out) if out else []
    except Exception:
        return []


def _running_processes():
    script = (
        "$p = Get-CimInstance Win32_Process | Where-Object { "
        "$_.Name -like 'WuXia*' -or ($_.Name -like 'python*' -and ("
        "$_.CommandLine -like '*offline_prototype*' -or $_.CommandLine -like '*gm_server*')) "
        "} | Select-Object ProcessId, Name, CommandLine; "
        "if ($p) { @($p) | ConvertTo-Json -Compress } else { '[]' }"
    )
    rows = _ps_json(script)
    if isinstance(rows, dict):
        rows = [rows]
    return rows if isinstance(rows, list) else []


def _latest_portal_url():
    if not SESSIONS_DIR.is_dir():
        return None
    logs = sorted(SESSIONS_DIR.glob('*.server.jsonl'), key=lambda p: p.stat().st_mtime, reverse=True)
    for log_path in logs[:2]:
        try:
            with log_path.open('r', encoding='utf-8', errors='replace') as f:
                for line in f:
                    if 'offline_dungeon_portal_started' in line:
                        d = json.loads(line)
                        url = d.get('url')
                        if url:
                            return url
        except Exception:
            continue
    return None


def _launch_stage_text():
    if not LAST_LOG.exists():
        return ''
    try:
        lines = LAST_LOG.read_text(encoding='utf-8', errors='replace').splitlines()
        for line in reversed(lines[-12:]):
            s = line.strip()
            if s:
                return s
    except Exception:
        pass
    return ''


def _pick_active_role(roles):
    if not roles:
        return None
    def _mtime(r):
        p = HERE / f"role_inventory_{r.get('actor_id')}.mall.json"
        return p.stat().st_mtime if p.exists() else 0.0
    return max(roles, key=_mtime)


def _active_role_summary():
    try:
        from native_role_store import load_roles
        roles = load_roles(HERE / 'offline_roles.json')
    except Exception:
        roles = []
    role = _pick_active_role(roles)
    if not role:
        return None
    actor_id = role.get('actor_id')
    save_path = HERE / f'role_inventory_{actor_id}.mall.json'
    diff = 'original'
    cd_ov = {'peacock': None, 'dabei': None, 'zhenpai': None}
    save_mb = 0.0
    in_dungeon = False
    dungeon_map = 0
    if save_path.exists():
        try:
            save_mb = round(save_path.stat().st_size / (1024 * 1024), 2)
            raw = json.loads(save_path.read_text(encoding='utf-8'))
            tr = raw.get('travel') or {}
            diff = tr.get('dungeon_difficulty', 'original')
            ov = tr.get('skill_cd_overrides') or {}
            cd_ov = {
                'peacock': ov.get('peacock'),
                'dabei': ov.get('dabei'),
                'zhenpai': ov.get('zhenpai'),
            }
            inst = tr.get('instance')
            if isinstance(inst, dict) and inst.get('map_id'):
                in_dungeon = True
                dungeon_map = int(inst.get('map_id', 0))
        except Exception:
            pass
    return {
        'actor_id': str(actor_id),
        'name': role.get('name', '侠士'),
        'level': role.get('level', 0),
        'career_id': role.get('career', 0),
        'career_name': CAREER_NAMES.get(role.get('career', 0), '江湖客'),
        'save_mb': save_mb,
        'difficulty': diff,
        'difficulty_label': DIFF_LABELS.get(diff, diff),
        'skill_cd_overrides': cd_ov,
        'in_dungeon': in_dungeon,
        'dungeon_map': dungeon_map,
    }


def _git_info():
    try:
        out = subprocess.check_output(
            ['git', 'log', '-1', '--format=%h %cd', '--date=format:%m-%d %H:%M'],
            cwd=str(HERE),
            stderr=subprocess.DEVNULL,
            timeout=3,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        ).decode('utf-8', errors='replace').strip()
        return out
    except Exception:
        return ''


def _gm_state_url():
    for candidate in (HERE / 'gm_server.json', HERE / 'gm_server_state.json'):
        if candidate.exists():
            try:
                data = json.loads(candidate.read_text(encoding='utf-8'))
                if data.get('url'):
                    return data['url']
            except Exception:
                pass
    return None


def _collect_status():
    procs = _running_processes()
    game_pids = [p['ProcessId'] for p in procs if str(p.get('Name', '')).lower().startswith('wuxia')]
    server_pids = [p['ProcessId'] for p in procs if 'offline_prototype' in str(p.get('CommandLine', '')).lower()]
    gm_pids = [p['ProcessId'] for p in procs if 'gm_server.py' in str(p.get('CommandLine', '')).lower()]
    return {
        'game_running': bool(game_pids),
        'game_pids': game_pids,
        'server_running': bool(server_pids),
        'server_pids': server_pids,
        'gm_running': bool(gm_pids),
        'gm_pids': gm_pids,
        'gm_url': _gm_state_url(),
        'portal_url': _latest_portal_url() if server_pids else None,
        'launch_stage': _launch_stage_text(),
        'role': _active_role_summary(),
        'git': _git_info(),
        'has_bg': BG_IMAGE.exists(),
        'ts': time.time(),
    }


def _spawn_detached_cmd(cmd_path):
    """Launch a .cmd completely detached via Windows Explorer/cmd so it survives launcher exit."""
    subprocess.Popen(
        ['cmd.exe', '/c', 'start', '', str(cmd_path)],
        cwd=str(cmd_path.parent),
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        close_fds=True,
    )


def _submit_gm_command(command):
    from gm_core import CommandBus, validate_command
    from native_role_store import load_roles
    roles = load_roles(HERE / 'offline_roles.json')
    active_role = _pick_active_role(roles)
    if not active_role:
        raise ValueError('未找到本地角色存档')
    actor_id = active_role['actor_id']
    validate_command(command, {})
    bus = CommandBus(HERE / 'gm_commands.sqlite3')
    req_id = bus.submit(actor_id, command)
    # If offline, also apply directly if no server is running so changes take effect immediately
    procs = _running_processes()
    server_online = any('offline_prototype' in str(p.get('CommandLine', '')).lower() for p in procs)
    if not server_online:
        from native_mall_catalog import MallCatalog
        from native_purchase_store import PurchaseStore
        from gm_core import execute as gm_execute

        class _OfflineMall:
            def __init__(self, store, actor, catalog):
                self.store = store
                self.actor = actor
                self.catalog = catalog
                self.items = type('I', (), {'profile': None, 'bag': type('B', (), {'effect_handler': type('E', (), {'powers': {}, 'ready_at': {}, 'sync': lambda s: b''})()})()})()

        cat = MallCatalog()
        store = PurchaseStore(HERE / f'role_inventory_{actor_id}.mall.json', actor_id, cat.policies)
        mall = _OfflineMall(store, actor_id, cat)
        res, _ = gm_execute(mall, command, req_id, role=active_role)
        bus.finish(req_id, 'applied', dict(res, delivery='offline'))
        return res.get('message', '已离线保存，下次进游戏生效')
    # Wait up to 2.5s for live server to consume command
    deadline = time.time() + 2.5
    while time.time() < deadline:
        row = bus.status(req_id)
        if row and row['state'] in ('applied', 'error'):
            data = json.loads(row['result'] or '{}')
            if row['state'] == 'error':
                raise ValueError(data.get('message', '执行失败'))
            return data.get('message', '已实时生效')
        time.sleep(0.15)
    return '指令已发送至在线服务端，即将生效'


def _perform_action(action, payload):
    if action == 'start_game':
        status = _collect_status()
        if status['game_running'] or status['server_running']:
            return {'message': '本地离线游戏已在运行中，请勿重复启动'}
        # Auto-recover any leftover crashed session before launching
        try:
            subprocess.run(
                [sys.executable, '-B', str(HERE / 'offline_prototype.py'), '--recover'],
                cwd=str(HERE),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=8,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except Exception:
            pass
        _spawn_detached_cmd(GAME_ROOT / '启动本地离线.cmd')
        return {'message': '正在启动本地离线服务与游戏客户端，请稍候约 20–30 秒…'}

    if action == 'stop_game':
        stop_cmd = GAME_ROOT / '停止本地离线.cmd'
        if stop_cmd.exists():
            subprocess.Popen(
                ['cmd.exe', '/c', str(stop_cmd)],
                cwd=str(GAME_ROOT),
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        # Also cleanly terminate any lingering game/prototype processes
        procs = _running_processes()
        killed = 0
        for p in procs:
            name = str(p.get('Name', '')).lower()
            cl = str(p.get('CommandLine', '')).lower()
            if name.startswith('wuxia') or 'offline_prototype' in cl:
                try:
                    subprocess.run(['taskkill', '/PID', str(p['ProcessId']), '/F'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    killed += 1
                except Exception:
                    pass
        return {'message': f'已发送安全停止指令（清理 {killed} 个相关进程）'}

    if action == 'open_gm':
        _spawn_detached_cmd(GAME_ROOT / '启动GM工具.cmd')
        return {'message': '正在打开 GM 工具面板…'}

    if action == 'restart_gm':
        procs = _running_processes()
        for p in procs:
            if 'gm_server.py' in str(p.get('CommandLine', '')).lower():
                try:
                    subprocess.run(['taskkill', '/PID', str(p['ProcessId']), '/F'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception:
                    pass
        time.sleep(0.4)
        _spawn_detached_cmd(GAME_ROOT / '启动GM工具.cmd')
        return {'message': '已重启最新版 GM 工具服务并打开页面'}

    if action == 'open_portal':
        url = _latest_portal_url()
        procs = _running_processes()
        if url and any('offline_prototype' in str(p.get('CommandLine', '')).lower() for p in procs):
            webbrowser.open(url)
            return {'message': '已打开当前在线话本导航页'}
        _spawn_detached_cmd(GAME_ROOT / '打开离线话本导航.cmd')
        return {'message': '正在打开离线话本导航…'}

    if action == 'start_roaming':
        _spawn_detached_cmd(GAME_ROOT / '启动本地漫游旧版.cmd')
        return {'message': '正在启动本地漫游旧版…'}

    if action == 'quick_difficulty':
        diff = payload.get('difficulty')
        if diff not in ('solo', 'story', 'original'):
            raise ValueError('无效的副本难度档位')
        msg = _submit_gm_command({'action': 'dungeon_control', 'operation': 'set_difficulty', 'difficulty': diff})
        return {'message': msg}

    if action == 'quick_cd':
        raw = payload.get('seconds')
        sec = None if raw in (None, '', 'normal') else int(raw)
        target = payload.get('target', 'all')
        msg = _submit_gm_command({'action': 'set_skill_cd', 'target': target, 'seconds': sec})
        return {'message': msg}

    if action == 'backup_save':
        BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime('%Y%m%d_%H%M%S')
        copied = []
        for src in HERE.glob('role_inventory_*.mall.json'):
            dst = BACKUPS_DIR / f'{src.stem}.{stamp}.bak.json'
            shutil.copy2(src, dst)
            copied.append(dst.name)
        if not copied:
            raise ValueError('未找到可备份的角色存档文件')
        return {'message': f'已备份 {len(copied)} 份角色存档至 gm_backups（{copied[0]}）'}

    if action == 'open_folder':
        which = payload.get('which', 'root')
        mapping = {
            'root': GAME_ROOT,
            'saves': HERE,
            'backups': BACKUPS_DIR,
            'logs': SESSIONS_DIR,
        }
        target_dir = mapping.get(which, GAME_ROOT)
        target_dir.mkdir(parents=True, exist_ok=True)
        os.startfile(str(target_dir))
        return {'message': f'已打开目录：{target_dir.name}'}

    raise ValueError(f'未知操作：{action}')


def _open_desktop_window(url):
    """Prefer Edge/Chrome --app mode for a native frameless wuxia launcher window."""
    candidates = [
        Path(os.environ.get('ProgramFiles(x86)', '')) / 'Microsoft' / 'Edge' / 'Application' / 'msedge.exe',
        Path(os.environ.get('ProgramFiles', '')) / 'Microsoft' / 'Edge' / 'Application' / 'msedge.exe',
        Path(os.environ.get('ProgramFiles', '')) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
        Path(os.environ.get('LocalAppData', '')) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
    ]
    for exe in candidates:
        if exe.is_file():
            try:
                subprocess.Popen(
                    [str(exe), f'--app={url}', '--window-size=1240,780'],
                    creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                    close_fds=True,
                )
                return True
            except Exception:
                pass
    webbrowser.open(url)
    return False


def _try_reuse_existing(open_window):
    if not STATE_FILE.exists():
        return False
    try:
        info = json.loads(STATE_FILE.read_text(encoding='utf-8'))
        url = info.get('url')
        if not url:
            return False
        req = urllib.request.Request(url.split('?')[0].rstrip('/') + '/api/ping')
        with urllib.request.urlopen(req, timeout=1.0) as resp:
            if resp.status == 200:
                if open_window:
                    _open_desktop_window(url)
                return True
    except Exception:
        pass
    return False


def _pick_port():
    for port in (18765, 18766, 0):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(('127.0.0.1', port))
                return s.getsockname()[1]
        except OSError:
            continue
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--open', action='store_true')
    args = parser.parse_args()

    if _try_reuse_existing(args.open):
        return

    token = secrets.token_hex(16)
    port = _pick_port()
    shutdown_flag = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            pass

        def _send(self, code, content_type, body):
            if isinstance(body, str):
                body = body.encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def _check_token(self):
            return self.headers.get('X-Launcher-Token') == token

        def do_GET(self):
            parsed = urlsplit(self.path)
            if parsed.path == '/api/ping':
                self._send(200, 'application/json; charset=utf-8', '{"ok":true}')
                return
            if parsed.path == '/' or parsed.path == '/index.html':
                html = UI_HTML.read_text(encoding='utf-8').replace('__LAUNCHER_TOKEN__', token)
                self._send(200, 'text/html; charset=utf-8', html)
                return
            if parsed.path in ('/bg.png', '/bg.jpg'):
                if BG_IMAGE.exists():
                    self._send(200, 'image/jpeg', BG_IMAGE.read_bytes())
                else:
                    self._send(404, 'text/plain; charset=utf-8', 'no bg')
                return
            if parsed.path == '/api/status':
                if not self._check_token():
                    self._send(403, 'application/json; charset=utf-8', '{"error":"forbidden"}')
                    return
                self._send(200, 'application/json; charset=utf-8', json.dumps(_collect_status(), ensure_ascii=False))
                return
            self._send(404, 'text/plain; charset=utf-8', 'not found')

        def do_POST(self):
            parsed = urlsplit(self.path)
            if not self._check_token():
                self._send(403, 'application/json; charset=utf-8', '{"error":"forbidden"}')
                return
            length = int(self.headers.get('Content-Length', '0') or '0')
            raw = self.rfile.read(min(length, 65536)) if length else b'{}'
            try:
                body = json.loads(raw.decode('utf-8')) if raw else {}
            except Exception:
                body = {}
            if parsed.path == '/api/shutdown':
                self._send(200, 'application/json; charset=utf-8', '{"ok":true,"message":"控制台已关闭"}')
                shutdown_flag.set()
                threading.Thread(target=httpd.shutdown, daemon=True).start()
                return
            if parsed.path == '/api/action':
                try:
                    res = _perform_action(body.get('action', ''), body)
                    self._send(200, 'application/json; charset=utf-8', json.dumps(dict(ok=True, **res), ensure_ascii=False))
                except Exception as err:
                    self._send(400, 'application/json; charset=utf-8', json.dumps({'ok': False, 'error': str(err)}, ensure_ascii=False))
                return
            self._send(404, 'application/json; charset=utf-8', '{"error":"not found"}')

    httpd = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    actual_port = httpd.server_address[1]
    url = f'http://127.0.0.1:{actual_port}/'
    STATE_FILE.write_text(json.dumps({'pid': os.getpid(), 'port': actual_port, 'url': url}), encoding='utf-8')
    if args.open:
        _open_desktop_window(url)
    try:
        httpd.serve_forever(poll_interval=0.5)
    finally:
        httpd.server_close()
        try:
            STATE_FILE.unlink(missing_ok=True)
        except Exception:
            pass


if __name__ == '__main__':
    main()
