"""有归属会话的六张原词缀表固定头部；只读，不调用或加载游戏资源。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent
TABLES={'AffixTable':(0x900,False),'AffixResonateTable':(0x908,False),
        'AffixUpgradeTable':(0x18d8,False),'AffixGenTable':(0x16e0,False),
        'AffixItemCfgTable':(0x2688,True),'AffixTransferCfgTable':(0x2698,True)}
EVIDENCE=HERE/'static/affix/affix_table_load_paths_native_1111.txt'
LAYOUT=HERE/'static/affix/affix_cfg_layout_native_1111.txt'


def capture(read,base,proof,exe_hash,request):
    def u64(address):return struct.unpack('<Q',read(address,8))[0]
    world_slot=base+0x6ee5058-0x400000;world=u64(world_slot);rows={}
    for name,(offset,indirect)in TABLES.items():
        slot=world+offset;holder=u64(slot);table=u64(holder)if indirect else holder
        raw=read(table,0x100)
        if u64(slot)!=holder or(indirect and u64(holder)!=table)or read(table,0x100)!=raw:
            raise ValueError('Original affix table header changed: '+name)
        rows[name]=dict(world_offset=hex(offset),indirect=indirect,holder=hex(holder),table=hex(table),
            raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest())
    if u64(world_slot)!=world:raise ValueError('Original table world changed')
    return dict(conditions=dict(capture_complete=True),stable=True,table_headers=rows,
        boundary='Offsets derived from retained native code. Fixed raw headers only; row layouts, values and consumer behavior not yet verified.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session',required=True);args=parser.parse_args()
    out=HERE/'static/affix'/(args.session+'_table_headers.json')
    if out.exists():raise FileExistsError('Retained affix capture already exists')
    paths=[Path(__file__),Path(original.__file__),EVIDENCE,LAYOUT]
    namespace=dict(original.run.__globals__)
    namespace.update(load_request=lambda:dict(tables=list(TABLES),header_bytes=0x100),capture=capture,
        source_hashes=lambda request:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in paths})
    result=types.FunctionType(original.run.__code__,namespace)(args.session)
    result['schema']='owned-affix-fixed-table-headers-v1'
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print('read_only',result['read_only'],'tables',len(result['table_headers']),'bytes',result['bytes_read'])
