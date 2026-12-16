"""Extract original balance table and exact consumer names from Common only."""
from pathlib import Path
from compression import zstd
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'));from sfc_unpack import scan_zstd_frames
TABLE_OFFSET=1657715014
TERMS=[b'DamageBalance',b'fDmgMultiRatio',b'CalcDamage',b'GetDamage',b'DoDamage',b'm_fLifeDamageParam']
def main():
    blob=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
    with blob.open('rb') as f:f.seek(TABLE_OFFSET);raw=f.read(12000)
    end=raw.find(b'</NewObj>')
    if end<0:raise ValueError('Original table boundary')
    raw=raw[:end+9];(HERE/'DamageBalanceTable_1657715014.xml').write_bytes(raw)
    hits=[];good=bad=0;path=ROOT/'SFC/Common.sfc'
    with path.open('rb') as f:
        for pos in scan_zstd_frames(path):
            f.seek(pos-4);size=struct.unpack('<I',f.read(4))[0]
            if not 0<size<=8*1024*1024:bad+=1;continue
            try:data=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
            except Exception:bad+=1;continue
            good+=1;terms=[t.decode() for t in TERMS if t.lower() in data.lower()]
            if not terms:continue
            file=f'original_damage_common_{pos}.lua';(HERE/file).write_bytes(data)
            hits.append({'frame_position':pos,'size':len(data),'terms':terms,'file':file,'sha256':hashlib.sha256(data).hexdigest(),'head':data[:150].decode('utf-8','replace')})
    doc={'table':{'path':str(blob),'offset':TABLE_OFFSET,'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()},'common_scope':{'valid_frames':good,'failed_frames':bad,'terms':[x.decode() for x in TERMS]},'hits':hits}
    (HERE/'damage_balance_source_audit.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(doc,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
