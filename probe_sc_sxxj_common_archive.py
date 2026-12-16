"""Bounded read-only reproduction of the original Common.sfc target-name probe."""
from pathlib import Path
from compression import zstd
import mmap, struct, hashlib, json, time

def main():
    source=Path(__file__).resolve().parents[2]/'SFC/Common.sfc'
    deadline=time.monotonic()+45
    total=count=bad=0
    hits=[]
    tail=b''
    with source.open('rb')as f:
        with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
            pos=0
            while(pos:=mm.find(b'\x28\xb5\x2f\xfd',pos))>=0:
                at=pos;pos+=4
                if time.monotonic()>deadline:raise ValueError('45s original Common probe budget')
                if at<4:continue
                length=struct.unpack_from('<I',mm,at-4)[0]
                if not 0<length<=8*1024*1024 or at+length>len(mm):bad+=1;continue
                try:raw=zstd.ZstdDecompressor().decompress(mm[at:at+length],max_length=32*1024*1024)
                except zstd.ZstdError:bad+=1;continue
                count+=1;total+=len(raw)
                if total>1024*1024*1024:raise ValueError('1GiB decoded Common probe budget')
                for needle in(b'sc_sxxj',b'SC_SXXJ'):
                    if needle in tail+raw:hits.append(dict(frame=at,needle=needle.decode(),raw_sha256=hashlib.sha256(raw).hexdigest()))
                tail=raw[-512:]
    print(json.dumps(dict(source=str(source),frames=count,bad=bad,decoded_bytes=total,hits=hits)))

if __name__=='__main__':main()
