"""保留原生文本中Medal字段/结构打印器交叉引用，不读运行进程。"""
from pathlib import Path
import json,re,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as n

if __name__=='__main__':
    raw=n.EXE_PATH.read_bytes();targets={}
    names=['stMedal_info_query_req','stMedal_info_query_rsp','stMedal_info','stMedal_pkg','stMedal_reward_get_req','stMedal_reward_get_rsp',
        'stMedal_exp_sync','stMedal_exp','stMedal_exp_value','stMedal_season_change_ntf','stPay_medal_buy_req','stPay_medal_buy_rsp',
        'Data.Table.CommonRewardPttTable','CommonRewardPttTable0.xml','CommonRewardPttTable','m_vecCommonRewardPtts']
    for name in names:
        pos=0
        while(hit:=raw.find(name.encode(),pos))>=0:
            pos=hit+len(name)
            if raw[pos:pos+1]not in(b']',b'\0'):continue
            off=hit-1 if raw[hit-1:hit]==b'['else hit
            targets[n.IB+n.PE.get_rva_from_offset(off)]=name
    matches=[];pattern=re.compile(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for region in n.MAP['regions']:
        code=n.DUMP[region['off']:region['off']+region['size']]
        for m in pattern.finditer(code):
            at=m.start()
            if at+7>len(code):continue
            addr=region['va']+at;target=addr+7+struct.unpack_from('<i',code,at+3)[0]
            if target in targets:matches.append(dict(name=targets[target],xref=hex(addr),target=hex(target)))
    out=dict(schema='retained-medal-struct-xrefs-v1',read_only=True,process_access=False,targets={hex(k):v for k,v in targets.items()},matches=matches)
    (HERE/'medal_resources/native_struct_xrefs_20261112.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(matches,ensure_ascii=False))
