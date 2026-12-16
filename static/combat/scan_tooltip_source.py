"""Only Common.sfc and data_org_dyn.sfc: exact tooltip symbols, read-only."""
from pathlib import Path
import hashlib,json,struct,sys
from compression import zstd
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
TERMS=[b'GetSkillValue',b'QSConfig.SkillTips',b'm_fLifeDamageFactor',b'm_nLifeDamageValue',
       b'm_fLifeDamageParam',b'GongLiDamageFactor',b'CalcSkillDamage',b'GetSkillDamage',b'GetSkillDmg',b'ShowDamage']

def main():
    rows=[];counts=[]
    for rel in ('SFC/Common.sfc','data_org_dyn.sfc'):
        path=ROOT/rel;good=bad=0
        with path.open('rb') as f:
            for pos in scan_zstd_frames(path):
                f.seek(pos-4);size=struct.unpack('<I',f.read(4))[0]
                if not 0<size<=8*1024*1024:bad+=1;continue
                try:data=zstd.ZstdDecompressor().decompress(f.read(size),max_length=128*1024*1024)
                except Exception:bad+=1;continue
                good+=1;hits=[x.decode() for x in TERMS if x in data]
                if not hits:continue
                filename=f'tooltip_source_{path.stem}_{pos}.bin';(HERE/filename).write_bytes(data)
                rows.append({'archive':rel,'frame_position':pos,'bytes':len(data),'file':filename,'sha256':hashlib.sha256(data).hexdigest(),'hits':hits,'head':repr(data[:80])})
        counts.append({'archive':rel,'good':good,'bad':bad})
    doc={'terms':[x.decode() for x in TERMS],'counts':counts,'rows':rows}
    (HERE/'tooltip_source_scan.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(doc,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
