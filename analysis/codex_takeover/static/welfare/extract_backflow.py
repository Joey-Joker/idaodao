from pathlib import Path
from compression import zstd
import sys,struct,json,hashlib,zlib,re
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
def main():
    path=ROOT/(sys.argv[1]if len(sys.argv)>1 else'SFC/Common.sfc');term=(sys.argv[2]if len(sys.argv)>2 else'BackFlowCfg').encode();found=[]
    with path.open('rb')as f:
        for pos in scan_zstd_frames(path):
            f.seek(pos-4);size=struct.unpack('<I',f.read(4))[0]
            if not 0<size<8*1024*1024:continue
            try:raw=zstd.ZstdDecompressor().decompress(f.read(size),max_length=64*1024*1024)
            except zstd.ZstdError:continue
            if raw[:3]in(b'CWS',b'CFX'):raw=b'FWS'+raw[3:8]+zlib.decompress(raw[8:])
            if term not in raw:continue
            name=f'{path.stem}_{pos}.bin';(HERE/name).write_bytes(raw)
            found.append(dict(file=name,source=str(path),offset=pos,sha256=hashlib.sha256(raw).hexdigest()))
    name=re.sub(r'[^\w.-]','_',term.decode())
    (HERE/(name+'_source.json')).write_text(json.dumps(found,indent=2),encoding='utf8');print(found)
if __name__=='__main__':main()
