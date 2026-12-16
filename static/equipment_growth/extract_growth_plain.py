"""按原反射顺序读取已有明文表；每行原字节重编码核对，不运行游戏。"""
from pathlib import Path
import hashlib,json,mmap,struct,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'static/npc'))
from extract_npc_functions import Reader,pack_string
SOURCE=ROOT.parent/'server_build/out/tablebin_decomp.bin'
EXPERIENCE=[('nLevel','i'),('nExp','i'),('nMoney','i'),('nRequireActorLevel','i'),('nCdActorLevel','i')]
SCHEMAS={
 'EquipEnhanceExpTable':EXPERIENCE,
 'EquipJiangXinExpTable':EXPERIENCE,
 'EquipEnhanceRateTable':[('nValueLv','i'),('eQuality','i'),('fExpRate','f')],
 'EquipFumoLearnTable':[(name,'i')for name in ('nID','nGroupID','nLearnLevel','nAutoLearnLevel','eEquipType')]+[('nEquipPosArray','array'),('nCategoryArray','array')]+[(name,'i')for name in ('nGongliMaxSubPos1','nGongliMaxSubPos2','nItemID')]+[(name,'str')for name in ('sName','sTips','sIconPath','sEquipNameAppend')],
 'EquipFumoAttrTable':[(name,'i')for name in ('nID','nSetID','nGongliMin','nGongliMax','nWeight','nAddEnhanceLevelMax')]+[(name,'array')for name in ('eAddPrimeAttrTypeArray','nAddPrimeAttrValueArray','eAddAttrTypeArray','nAddAttrValueArray','eMultiPrimeAttrTypeArray','nMultiPrimeAttrWeightArray','eMultiAttrTypeArray','nMultiAttrWeightArray')]+[('nGroupID','i')],
 'EquipFumoSetTable':[('nSetID','i'),('eEquipType','i'),('nEquipPosArray','array'),('eFumoSubPos','i')],
 'EquipFumoAccEffectTable':[(name,'i')for name in ('nID','nGroupID','nLevel','eEquipType','nGongliRequired','nEquipAdditionalID')],
 'EquipJiangXinAchieveTable':[('nName','str'),('nLevel','i'),('nAttrID','i'),('TipsScript','str'),('nDecoIDArray','array'),('nSpellIDArray','array'),('nItemDecoIDArray','array'),('fWeatherDefRatioUp','f'),('fWeatherDefRatioLow','f')],
}

def decode(name,raw,offset):
    fields=SCHEMAS[name];r=Reader(raw)
    if(r.short_string(),r.short_string(),r.number('H'))!=(name,name,1):raise ValueError('Original table header '+name)
    count=r.number('I')
    if not 0<=count<=10000:raise ValueError('Original row count '+name)
    rows=[]
    for index in range(count):
        start=r.pos
        if r.number('H')!=len(fields):raise ValueError('Original field count '+name+' row'+str(index))
        encoded=struct.pack('<H',len(fields));row={}
        for key,kind in fields:
            if kind=='str':
                value=r.string();encoded+=pack_string(value)
            elif kind=='array':
                length=r.number('I')
                if length>512:raise ValueError('Original array bound '+name+'.'+key)
                value=[r.number('i')for _ in range(length)]
                encoded+=struct.pack('<I',length)+struct.pack('<'+'i'*length,*value)
            else:
                value=r.number(kind);encoded+=struct.pack('<'+kind,value)
            row[key]=value
        if encoded!=raw[start:r.pos]:raise ValueError('Original row reencoding '+name)
        rows.append(dict(index=index,source_offset=offset+start,**row))
    trailer=r.short_string()
    if trailer=='QSSplitTableBase':
        if(r.number('H'),r.number('I'))!=(1,0):raise ValueError('Original split trailer '+name)
        trailer=r.short_string()
    if trailer!='GameObj'or r.number('H')!=2:raise ValueError('Original GameObj trailer '+name)
    path=r.string();flags=r.number('I')
    if not(path.endswith('.'+name)or path.endswith('.'+name+'0'))or flags&1024!=1024:raise ValueError('Original path/flags '+name)
    return dict(table=name,source=str(SOURCE),source_offset=offset,length=r.pos,sha256=hashlib.sha256(raw[:r.pos]).hexdigest(),path=path,flags=flags,fields=fields,rows=rows,checks=['exact original header','exact row field counts','every row reencoded byte-for-byte','original GameObj name/flags'])

def main():
    tables=[]
    with SOURCE.open('rb')as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ)as data:
        for name in SCHEMAS:
            token=bytes([len(name)])+name.encode();offset=data.find(token+token)
            if offset<0:raise ValueError('Missing retained plain table '+name)
            tables.append(decode(name,data[offset:offset+2_000_000],offset))
    result=dict(schema='original-equipment-growth-plain-tables-v1',tables=tables,scope='Original serialized definitions; not live runtime cache equivalence')
    path=HERE/'growth_plain_tables.json';path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print([(table['table'],len(table['rows']))for table in tables])

if __name__=='__main__':main()
