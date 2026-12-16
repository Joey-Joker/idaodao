"""Bounded Longzhu action registration references in saved native text."""
import json,re,struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as n

rows=json.loads((Path(__file__).parent/'native_strings.json').read_text(encoding='utf-8'))
names={int(r['va'],16):r['text'] for r in rows if not r['text'].startswith('.?AV')}
pattern=re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
for region in n.MAP['regions']:
    code=n.DUMP[region['off']:region['off']+region['size']]
    for match in pattern.finditer(code):
        at=match.start()
        if at+7>len(code):continue
        va=region['va']+at;target=va+7+struct.unpack_from('<i',code,at+3)[0]
        if target in names:
            print(f'XREF {va:#x} -> {target:#x} {names[target]}')
            if names[target] in ('OnLongZhuConfirm','OnSwitchLongZhuEffect','GetLongzhuSkillsData','ShowLongzhuEffect'):
                n.dis(va-0x20,0x70)
