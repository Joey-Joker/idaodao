"""Index ABC method names in already targeted Yulingong frame candidates only."""
from pathlib import Path
import hashlib, json, struct, sys
from compression import zstd
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORKSPACE = ROOT.parents[1]
sys.path.insert(0, str(ROOT / 'static/mall'))
from inspect_gfx_abc import abc
INDEX = json.loads((HERE / 'yulingong_frame_candidates.json').read_text(encoding='utf8'))
ARCHIVE = WORKSPACE / 'SFC/UI.sfc'

def decode(stream, pos):
    stream.seek(pos)
    dec = zstd.ZstdDecompressor(); parts=[]; supplied=0
    while not dec.eof:
        chunk=stream.read(65536) if dec.needs_input else b''
        if not chunk and dec.needs_input: raise ValueError(f'truncated at {pos}')
        supplied += len(chunk); parts.append(dec.decompress(chunk, max_length=128*1024*1024))
    return b''.join(parts), supplied-len(dec.unused_data)

def abc_blocks(blob):
    n=blob[8]>>3; pos=8+(5+4*n+7)//8+4; out=[]
    while pos+2 <= len(blob):
        tag=struct.unpack_from('<H',blob,pos)[0]; pos+=2; code=tag>>6; size=tag&63
        if size==63: size=struct.unpack_from('<I',blob,pos)[0]; pos+=4
        start=pos; pos+=size
        if code==82:
            end=blob.index(0,start+4); out.append((start, blob[end+1:pos]))
        elif code==72: out.append((start,blob[start:pos]))
        if code==0: break
    return out

rows=[]
with ARCHIVE.open('rb') as stream:
    for candidate in INDEX['candidates']:
        blob, compressed_len=decode(stream,candidate['frame_offset'])
        if hashlib.sha256(blob).hexdigest()!=candidate['decoded_sha256']:
            raise ValueError(f'decoded hash mismatch: {candidate["frame_offset"]}')
        for tag_offset, raw in abc_blocks(blob):
            data=abc(raw)
            names=[{'method':i,'name':m['name'],'traits':m['traits']} for i,m in enumerate(data['methods'])]
            exact=[x for x in names if 'imprint' in (x['name']+' '+' '.join(x['traits'])).lower() or '印记' in x['name']+' '+' '.join(x['traits'])]
            ylg=[x for x in names if 'campimprint' in (x['name']+' '+' '.join(x['traits'])).lower() or 'ylgimprint' in (x['name']+' '+' '.join(x['traits'])).lower()]
            rows.append({'frame_offset':candidate['frame_offset'],'decoded_sha256':candidate['decoded_sha256'],'abc_tag_offset':tag_offset,'method_count':len(data['methods']),'body_count':len(data['bodies']),'imprint_methods':exact,'ylg_imprint_methods':ylg})
result={'candidate_frames':len(INDEX['candidates']),'abc_blocks':len(rows),'frames_with_imprint_methods':sum(bool(x['imprint_methods']) for x in rows),'frames_with_ylg_imprint_methods':sum(bool(x['ylg_imprint_methods']) for x in rows),'blocks':rows}
(HERE/'yulingong_abc_index.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({k:v for k,v in result.items() if k!='blocks'},ensure_ascii=False))
for row in rows:
    if row['imprint_methods']: print(json.dumps({'frame_offset':row['frame_offset'],'methods':row['imprint_methods']},ensure_ascii=False))
