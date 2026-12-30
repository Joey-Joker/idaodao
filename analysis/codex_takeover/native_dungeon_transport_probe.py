"""Optional bounded read-only transport observation in the EXISTING startup JS.

No launch, attachment, game input, callable native ABI or default activation.
The explicit dungeon_transport_probe.flag must exist beside the local server.
"""
from pathlib import Path
HERE=Path(__file__).resolve().parent
FLAG='dungeon_transport_probe.flag'
SCRIPT=HERE/'static/dungeons/dungeon_transport_probe.js'

def build_hook(root=HERE):
    return SCRIPT.read_text(encoding='utf-8') if (Path(root)/FLAG).is_file() else ''
