"""Bounded read-only client skill diagnostics in the existing offline launch."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
FLAG = 'dungeon_skill_probe.flag'


def build_hook(root=HERE):
    return (HERE / 'native_dungeon_skill_probe.js').read_text(encoding='utf-8') if (Path(root) / FLAG).is_file() else ''
