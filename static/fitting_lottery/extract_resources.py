"""从原始缓存中提取神池问影所用表；不运行游戏或配置脚本。"""
from pathlib import Path
from compression import zstd
import hashlib,json,re,struct,sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames

TERMS=(b'LuckyDrawTable',b'SSRCfgTable',b'SSRGroupTable',b'ConditionRewardTable',
       b'FittingLotteryCfg',b'FittingLotteryUnlock',b'SSRDrawReward')

def main():
    sources=[]
    for name in ('Cache/otherbin.sfc','data_org_dyn.sfc'):
        path=ROOT/name
        result=dict(source=name,source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),decoded=0,bad=0,hits=[])
        with path.open('rb') as stream:
            for frame in scan_zstd_frames(path):
                stream.seek(frame-4);size=struct.unpack('<I',stream.read(4))[0]
                if not 0<size<=8*1024*1024:
                    result['bad']+=1;continue
                try:raw=zstd.ZstdDecompressor().decompress(stream.read(size),max_length=64*1024*1024)
                except zstd.ZstdError:
                    result['bad']+=1;continue
                result['decoded']+=1
                terms=[t.decode() for t in TERMS if t in raw]
                if not terms:continue
                filename=f'cache_{path.stem}_{frame}.bin'
                (HERE/filename).write_bytes(raw)
                result['hits'].append(dict(file=filename,frame=frame,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),terms=terms,head=raw[:100].decode('utf8','replace')))
        sources.append(result)
        print(name,result['decoded'],result['bad'],[(h['file'],h['terms']) for h in result['hits']],flush=True)
    (HERE/'cache_resources.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2),encoding='utf8')

if __name__=='__main__':main()
