"""只读原词缀管理器已加载的部位/槽位界面配置，不读取装配进度。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
EVIDENCE=HERE/'static/affix/affix_manager_constructor_native_1112.txt'


def capture(read,base,proof,exe_hash,request):
    def u64(address):return struct.unpack('<Q',read(address,8))[0]
    def vector(raw,offset,stride):
        a,b,c=struct.unpack_from('<QQQ',raw,offset)
        if not a<=b<=c or(b-a)%stride or c-a>65536:raise ValueError('Original affix UI vector bounds')
        data=read(a,b-a)if a<b else b''
        if a<b and read(a,b-a)!=data:raise ValueError('Original affix UI vector changed')
        return data
    def text(raw,offset):
        data=raw[offset:offset+16];tag=data[15];n=struct.unpack_from('<I',data,8)[0]if tag&128 else 15-tag
        if not 0<=n<=512:raise ValueError('Original affix UI string bounds')
        return(read(struct.unpack_from('<Q',data)[0],n)if tag&128 else data[:n]).decode('utf8')
    slot=base+0x67ef980-0x400000;manager=u64(slot)
    if not manager:raise ValueError('Original affix manager not initialized; no native call is made')
    head=read(manager+0x410,0x58);raw=vector(head,0x18,0x40);rows=[]
    for offset in range(0,len(raw),0x40):
        row=raw[offset:offset+0x40];names=vector(row,0x28,16)
        rows.append(dict(equip_position=struct.unpack_from('<i',row)[0],title=text(row,0x18),
            slot_names=[text(names,i)for i in range(0,len(names),16)],raw_hex=row.hex()))
    if u64(slot)!=manager or read(manager+0x410,0x58)!=head:raise ValueError('Original affix UI manager changed')
    return dict(conditions=dict(capture_complete=True),stable=True,equipment=rows,
        boundary='Original already-initialized UI configuration only. Player assembly progress not read.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    out=HERE/'static/affix'/(args.session+'_assemble_config.json')
    if out.exists():raise FileExistsError('Retained UI config capture already exists')
    paths=[Path(__file__),Path(original.__file__),EVIDENCE];namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:dict(scope='AffixAssembleEquipConfig rows only'),capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    result=types.FunctionType(original.run.__code__,namespace)(args.session);result['schema']='owned-affix-assemble-ui-config-v1'
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print('read_only',result['read_only'],'equipment',len(result['equipment']),'bytes',result['bytes_read'])
