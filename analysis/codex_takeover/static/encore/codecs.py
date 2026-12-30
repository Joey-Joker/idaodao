from pathlib import Path
import sys
sys.path.insert(0,'analysis/codex_takeover/static');import current_listen_static as m
for va,size in ((0x39436f0,0x1d0),(0x3ae4ad0,0xd0),(0x3ae4ba0,0xf0),(0x3ae5190,0x5b0),(0x391dcd0,0x200)):
 m.dis(va,size)
