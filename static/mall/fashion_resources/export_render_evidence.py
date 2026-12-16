"""Export bounded native evidence only; never load or execute the client."""
from pathlib import Path
import contextlib,sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
import current_listen_static as m

with (HERE/'native_render_mapping.txt').open('w',encoding='utf8') as output:
 with contextlib.redirect_stdout(output):
  m.dis(0x22afa20,0x12c)
  m.dis(0x25758b0,0x350)
  m.dis(0x2577f01,0x180)
