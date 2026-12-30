"""Configurable client installation path for the offline launcher and runtime.

Allows placing the offline console / server package anywhere on disk while
pointing to an existing 天涯明月刀 installation root (or directly to its
XVersion\\WuXia_Client_dx12.exe). Persists in launcher_config.json inside
analysis\\codex_takeover\\; when unset, falls back to the legacy layout
(HERE.parents[1]).
"""
import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parents[1]
CONFIG_PATH = HERE / 'launcher_config.json'

EXPECTED_EXE_SHA = 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
WEGAME_20261223_EXE_SHA = 'ae1ffae2f4baab14b6da011cfde4327e0d909f9c930290f68ef26e3344ea8214'
WEGAME_20261228_EXE_SHA = 'e53b766b7ba13db13caa1b6a8d12a67fffcdd57aaed798074bbbca34d5d15740'
WEGAME_20261229_EXE_SHA = '2ef090346a0a61c90a404449c56caa39aef59fabd4a4f27e3df7dfa3ca32355f'
SUPPORTED_EXE_BUILDS = {
    EXPECTED_EXE_SHA: '2026-10-26 归档版',
    WEGAME_20261223_EXE_SHA: 'WeGame 2026-12-23 版',
    WEGAME_20261228_EXE_SHA: 'WeGame 2026-12-28 版',
    WEGAME_20261229_EXE_SHA: 'WeGame 2026-12-29 版',
}

_SHA_CACHE = {}


def _file_sha256(path: Path) -> str:
    st = path.stat()
    key = (str(path.resolve()), st.st_size, st.st_mtime_ns)
    cached = _SHA_CACHE.get(key)
    if cached is not None:
        return cached
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest().lower()
    if len(_SHA_CACHE) > 16:
        _SHA_CACHE.clear()
    _SHA_CACHE[key] = digest
    return digest


def _read_config() -> dict:
    if not CONFIG_PATH.is_file():
        return {}
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_config(data: dict) -> None:
    tmp = CONFIG_PATH.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, CONFIG_PATH)


def normalize_game_root(raw_path) -> Path:
    """Accept a game root directory, its XVersion subdir, or WuXia_Client_dx12.exe."""
    if raw_path is None:
        raise ValueError('路径不能为空')
    text = str(raw_path).strip().strip('"').strip("'")
    if not text:
        raise ValueError('路径不能为空')
    p = Path(text).expanduser()
    try:
        p = p.resolve()
    except OSError:
        p = Path(os.path.abspath(str(p)))
    low_name = p.name.lower()
    if low_name == 'wuxia_client_dx12.exe':
        if p.parent.name.lower() == 'xversion':
            return p.parent.parent
        return p.parent
    if low_name.endswith('.exe'):
        if p.parent.name.lower() == 'xversion':
            return p.parent.parent
        return p.parent
    if low_name == 'xversion' and (p / 'WuXia_Client_dx12.exe').is_file():
        return p.parent
    return p


def configured_game_root():
    raw = _read_config().get('game_root')
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        return normalize_game_root(raw)
    except ValueError:
        return None


def resolve_game_root(override=None) -> Path:
    if override is not None and str(override).strip():
        return normalize_game_root(override)
    env_val = os.environ.get('TIANYA_GAME_ROOT', '').strip()
    if env_val:
        return normalize_game_root(env_val)
    cfg = configured_game_root()
    if cfg is not None:
        return cfg
    return DEFAULT_ROOT.resolve()


def resolve_client_exe(override=None) -> Path:
    return resolve_game_root(override) / 'XVersion' / 'WuXia_Client_dx12.exe'


def inspect_game_root(override=None) -> dict:
    cfg = configured_game_root()
    root = resolve_game_root(override)
    exe = root / 'XVersion' / 'WuXia_Client_dx12.exe'
    exists = exe.is_file()
    sha_hex = ''
    supported = False
    build_label = '未找到客户端'
    if exists:
        try:
            sha_hex = _file_sha256(exe)
            if sha_hex in SUPPORTED_EXE_BUILDS:
                supported = True
                build_label = SUPPORTED_EXE_BUILDS[sha_hex]
            else:
                build_label = f'版本未适配 ({sha_hex[:10]}…)'
        except OSError:
            build_label = '客户端文件不可读'
    return {
        'game_root': str(root),
        'exe_path': str(exe),
        'default_root': str(DEFAULT_ROOT.resolve()),
        'is_custom': bool(cfg is not None and override is None),
        'exists': exists,
        'supported': supported,
        'build_label': build_label,
        'sha256': sha_hex,
        'sha256_short': sha_hex[:12] if sha_hex else '',
    }


def save_game_root(raw_path) -> dict:
    """Validate and persist a custom game root (or clear to default if empty)."""
    if raw_path is None or not str(raw_path).strip():
        cfg = _read_config()
        cfg.pop('game_root', None)
        if cfg:
            _write_config(cfg)
        elif CONFIG_PATH.exists():
            CONFIG_PATH.unlink(missing_ok=True)
        return inspect_game_root()

    root = normalize_game_root(raw_path)
    exe = root / 'XVersion' / 'WuXia_Client_dx12.exe'
    if not exe.is_file():
        raise ValueError(
            f'未在该目录下找到 XVersion\\WuXia_Client_dx12.exe：{root}\n'
            f'请选择天刀客户端根目录，或直接选中 XVersion\\WuXia_Client_dx12.exe'
        )
    sha_hex = _file_sha256(exe)
    if sha_hex not in SUPPORTED_EXE_BUILDS:
        raise ValueError(
            f'所选客户端版本暂未适配（SHA256={sha_hex[:12]}…）。'
            f'当前已适配：2026-10-26 归档版 / WeGame 2026-12-23 版 / WeGame 2026-12-28 版'
        )
    cfg = _read_config()
    cfg['game_root'] = str(root)
    _write_config(cfg)
    return inspect_game_root()
