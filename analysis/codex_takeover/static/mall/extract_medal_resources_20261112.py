"""从既有解压资源流提取原Medal/BattlePass表；不访问游戏进程。"""
from pathlib import Path
import hashlib,json,mmap,re,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'feature_resources'))
from extract_tables import SOURCE,extract_at

if __name__=='__main__':
    out=HERE/'medal_resources';out.mkdir(exist_ok=True);tables=[];seen=set()
    with SOURCE.open('rb')as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for prefix in(b'<Medal',b'<BattlePass'):
            pos=0
            while(hit:=mm.find(prefix,pos))>=0:
                pos=hit+len(prefix);end=mm.find(b'>',hit,min(len(mm),hit+200))
                if end<0:continue
                name=mm[hit+1:end]
                if not re.fullmatch(rb'[A-Za-z_0-9]+',name):continue
                start,raw=extract_at(mm,hit)
                if start in seen:continue
                seen.add(start);dest=out/(name.decode()+'_'+str(start)+'.xml');dest.write_bytes(raw)
                tables.append(dict(name=name.decode(),source=str(SOURCE),offset=start,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=dest.name))
    (out/'manifest.json').write_text(json.dumps(dict(schema='original-medal-table-extraction-v1',read_only=True,tables=tables),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(tables=len(tables),rows=[dict(name=t['name'],offset=t['offset'],size=t['size'])for t in tables]),ensure_ascii=False))
