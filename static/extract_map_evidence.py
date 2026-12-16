"""Bounded extraction of named objects from the already decompressed table stream."""
from pathlib import Path
import mmap
import json

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
OUT = Path(__file__).parent
TERMS = [b'ObjName="Data.Table.MapConfig"', b'<MapClientResTable>',
         b'<CreateSelectCharacterConfig', b'<MapTable>', b'<Respawn>', b'<RoleRuntimeCfgTable>']
report = []
with SOURCE.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
    for term in TERMS:
        pos = 0
        for n in range(5):
            hit = mm.find(term, pos)
            if hit < 0:
                break
            start = mm.rfind(b'<NewObj', max(0, hit-2048), hit+1)
            end = mm.find(b'</NewObj>', hit, min(len(mm), hit+4_000_000))
            pos = hit + len(term)
            if start < 0 or end < 0:
                report.append({'term':term.decode(),'offset':hit,'error':'bounded container not found'})
                continue
            data = mm[start:end+9]
            name = term.decode().strip('<>').replace('ObjName="Data.Table.', '').replace('"', '')
            dest = OUT / f'map_evidence_{name}_{n}.xml'
            dest.write_bytes(data)
            report.append({'term':term.decode(),'offset':start,'bytes':len(data),'file':str(dest)})
(OUT/'map_evidence_index.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
