"""Startup-only original public-exit hook configuration; no target execution."""
from pathlib import Path
import json,re
HERE=Path(__file__).resolve().parent

def build_hook(root=HERE):
    root=Path(root)
    from native_dungeon_runtime import expanded_enabled
    expanded=expanded_enabled(root)
    source=(root/'static/dungeons/repair_instance_exit_ui.js').read_text(encoding='utf-8')
    if expanded:
        from native_all_instance_events import bindings
        match=re.search(r'const expandedEventLogics=(\{[^;]+\});',source)
        if not match or {int(k):v for k,v in json.loads(match[1]).items()}!=bindings():
            raise ValueError('Compiled original expanded exit bindings differ from exact catalog')
    return 'globalThis.__offlineExpandedInstanceExit='+('true' if expanded else 'false')+';\n'+source
