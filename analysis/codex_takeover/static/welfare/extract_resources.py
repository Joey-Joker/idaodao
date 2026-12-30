"""提取福利特权的原始表、脚本和界面，保留来源位置。"""
from pathlib import Path
from compression import zstd
import hashlib,json,mmap,re,struct,sys,zlib

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames

TERMS=(b'CheckIn',b'Checkin',b'SignIn',b'MonthlyCard',b'Welfare',b'welfare',b'VipPanel',b'VIPPanel',b'MembershipCfgTable',b'FestivalGiftTable',b'LatestInquiries',b'MobileBind',b'NewTianyaMember')

def main():
    sources=[]
    for name in (()if '--tables' in sys.argv else('SFC/Common.sfc','SFC/UI.sfc','data_org_dyn.sfc','data_dyn.sfc','Cache/otherbin.sfc')):
        path=ROOT/name;result=dict(source=name,decoded=0,bad=0,hits=[])
        with path.open('rb') as stream:
            for frame in scan_zstd_frames(path):
                stream.seek(frame-4);size=struct.unpack('<I',stream.read(4))[0]
                if not 0<size<=8*1024*1024:result['bad']+=1;continue
                try:raw=zstd.ZstdDecompressor().decompress(stream.read(size),max_length=64*1024*1024)
                except zstd.ZstdError:result['bad']+=1;continue
                result['decoded']+=1
                if raw[:3]in(b'CWS',b'CFX'):raw=b'FWS'+raw[3:8]+zlib.decompress(raw[8:])
                terms=[t.decode() for t in TERMS if t in raw]
                if not terms:continue
                filename=f'{path.stem}_{frame}.bin';(HERE/filename).write_bytes(raw)
                result['hits'].append(dict(file=filename,frame=frame,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),terms=terms,head=raw[:100].decode('utf8','replace')))
        sources.append(result);print(name,len(result['hits']),flush=True)
    path=ROOT/'analysis/server_build/out/tablebin_decomp.bin';tables=[]
    with path.open('rb')as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ)as data:
        for match in re.finditer(rb'<NewObj ObjName="([^"]+)"',data):
            if not any(t in match[1]for t in TERMS):continue
            start=match.start();end=data.find(b'</NewObj>',match.end())+9;raw=data[start:end]
            filename=f'{match[1].decode()}_{start}.xml';(HERE/filename).write_bytes(raw)
            tables.append(dict(file=filename,offset=start,size=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    (HERE/('table_index.json'if '--tables'in sys.argv else'source_index.json')).write_text(json.dumps(dict(sources=sources,tables=tables),ensure_ascii=False,indent=2),encoding='utf8')
    print('tables',len(tables))

if __name__=='__main__':main()
