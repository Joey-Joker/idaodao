"""只检索 UI.sfc 固定镇派属性消费者；只保留命中帧。"""
from pathlib import Path
from compression import zstd
import hashlib,json,struct,sys
ROOT=Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames

def main():
    path=ROOT/'SFC/UI.sfc';dest=Path(__file__).with_name('passive_ui');dest.mkdir(exist_ok=True)
    terms=(b'UpdateCritMultiLimitData',b'crit_mult_limit',b'zhuo_hun_atk',b'zhuo_hun_def',b'zhuo_hun_level')
    matches=[];scanned=0;bad=[]
    with path.open('rb')as stream:
        for ordinal,pos in enumerate(scan_zstd_frames(path)):
            stream.seek(pos-4);size=struct.unpack('<I',stream.read(4))[0]
            if not 0<size<=8*1024*1024:bad.append(dict(ordinal=ordinal,offset=pos,reason='size'));continue
            try:raw=zstd.ZstdDecompressor().decompress(stream.read(size),max_length=128*1024*1024)
            except zstd.ZstdError as error:bad.append(dict(ordinal=ordinal,offset=pos,reason=str(error)));continue
            scanned+=1;hits=[t.decode()for t in terms if t in raw]
            if hits:
                name=f'frame_{ordinal:05d}_{pos:x}.bin';(dest/name).write_bytes(raw)
                matches.append(dict(ordinal=ordinal,offset=pos,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=name,hits=hits))
    report=dict(archive=str(path),archive_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),terms=[t.decode()for t in terms],scanned=scanned,bad=bad,matches=matches)
    (dest/'index.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
