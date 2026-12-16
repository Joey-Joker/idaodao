"""Bounded passive string inventory from the current owned client artifact."""
from pathlib import Path
import json,re
import current_listen_static as n

root=Path(__file__).parent/'longzhu';root.mkdir(exist_ok=True)
raw=n.EXE_PATH.read_bytes();rows=[]
for match in re.finditer(rb'[\x20-\x7e]{4,300}\x00',raw):
    value=match.group()[:-1]
    if not re.search(rb'LongZhu|Longzhu|longzhu|XinYuan|Xinyuan|LONGZHU|XINYUAN',value):continue
    try:va=n.IB+n.PE.get_rva_from_offset(match.start())
    except Exception:continue
    rows.append(dict(va=hex(va),offset=match.start(),text=value.decode('ascii')))
(root/'native_strings.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
for row in rows[:220]:print(row['va'],row['text'])
print('TOTAL',len(rows))
