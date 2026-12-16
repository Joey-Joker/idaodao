"""Strictly decode retained unencrypted Longzhu scalar tables."""
import hashlib,json,mmap,struct,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'static/npc'))
from extract_npc_functions import Reader
HERE=Path(__file__).resolve().parent
SOURCE=ROOT.parent/'server_build/out/tablebin_decomp.bin'
CONFIG=[('EquipPosTeJiLevelTable','Data.Table.EquipTejiTable.EquipPosTejiLevelTable',
 ['iId','nPosition','iAlloc_Level','iAlloc_Judge_Level','eCareer','iInitialTeJiID']),
 ('TeJiItemTable','Data.Table.EquipTejiTable.TeJiItemTable',['iId','iItem_id','nTeji1ID','nTeji2ID']),
 ('TeJiFanHuanTable','DATA.TABLE.EquipEnhance.TeJiFanHuanTable',['nId','nEquipPos','nLevel','nExp','nItemId','nMoney'])]
def main():
    result=[]
    with SOURCE.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for name,path,fields in CONFIG:
            token=bytes([len(name)])+name.encode();start=mm.find(token+token)
            if start<0:raise ValueError('Missing plain table '+name)
            raw=mm[start:start+1_000_000];r=Reader(raw)
            if r.short_string()!=name or r.short_string()!=name or r.number('H')!=1:raise ValueError('Bad table header')
            count=r.number('I');rows=[]
            if not 1<=count<=100000:raise ValueError('Bad count')
            for i in range(count):
                at=r.pos
                if r.number('H')!=len(fields):raise ValueError('Bad row field count')
                values=[r.number('i')for field in fields]
                if struct.pack('<H'+'i'*len(fields),len(fields),*values)!=raw[at:r.pos]:raise ValueError('Reencoding mismatch')
                rows.append(dict(zip(fields,values),source_offset=start+at))
            trailer=(r.short_string(),r.number('H'),r.string(),r.number('I'))
            if trailer!=('GameObj',2,path,1024):raise ValueError(('Bad source trailer',name,trailer))
            result.append(dict(table=name,source=str(SOURCE),offset=start,length=r.pos,
               sha256=hashlib.sha256(raw[:r.pos]).hexdigest(),fields=fields,rows=rows,
               checks=['row count','field count','every row byte-for-byte reencoded','exact GameObj trailer']))
    (HERE/'plain_tables.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print([(t['table'],len(t['rows']),t['offset'])for t in result])
if __name__=='__main__':main()
