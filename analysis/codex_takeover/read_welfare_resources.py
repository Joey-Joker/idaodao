"""只读已拥有离线会话中的福利配置，不调用游戏函数。"""
from pathlib import Path
import argparse,hashlib,json,struct,types
import read_entry_buff_conditions as original

HERE=Path(__file__).resolve().parent;OUT=HERE/'static/welfare'

def capture(read,base,proof,exe_hash,request):
    def u64(p):return struct.unpack('<Q',read(p,8))[0]
    world_slot=base+0x6ee5058-0x400000;world=u64(world_slot)
    tables={}
    for name,off,stride in (('reward_groups',0xb70,0x28),('reward_items',0xb78,0x70)):
        address=u64(world+off);head=read(address+0x20,24);begin,end,cap=struct.unpack('<QQQ',head)
        if not begin<=end<=cap or (end-begin)%stride or end-begin>stride*4096:raise ValueError('Welfare table vector bounds')
        raw=read(begin,end-begin);rows=[]
        for pos in range(0,len(raw),stride):
            rowraw=raw[pos:pos+stride]
            row=dict(raw_hex=rowraw.hex())
            if name=='reward_items':
                row.update(zip(('iID','iRewardCount','iRewardGroupID','iMinLevel','iMaxLevel','iStartDate','iEndDate','iExp','iXiuwei','iIdentityExp'),struct.unpack_from('<10i',rowraw)))
                row['bBound']=bool(rowraw[0x58])
                row.update(zip(('iMoneyType1','iMoneyType2','iDianquan','iActivePoint','iActivityId'),struct.unpack_from('<5i',rowraw,0x5c)))
                arrays=(('iItemIdArray',0x28),('iItemNumArray',0x40))
            else:
                row.update(zip(('iID','eRewardType','iAccuSigninCount','iWeekDayNum'),struct.unpack_from('<4i',rowraw)))
                arrays=(('iRewardItemIdArray',0x10),)
            for key,offset in arrays:
                a,b,c=struct.unpack_from('<QQQ',rowraw,offset)
                if not a<=b<=c or (b-a)%4 or b-a>4096:raise ValueError('Welfare reward array bounds')
                row[key]=list(struct.unpack('<'+str((b-a)//4)+'i',read(a,b-a)))if b>a else []
            rows.append(row)
        if read(address+0x20,24)!=head or u64(world+off)!=address:raise ValueError('Welfare table changed')
        tables[name]=dict(world_offset=off,stride=stride,rows=rows)
    if u64(world_slot)!=world:raise ValueError('World changed during welfare read')
    return dict(conditions=dict(capture_complete=True),tables=tables)

def run(token):
    ns=dict(original.run.__globals__)
    ns.update(load_request=lambda:{},capture=capture,source_hashes=lambda request:{Path(__file__).name:hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    return types.FunctionType(original.run.__code__,ns,'read_owned_welfare',original.run.__defaults__)(token)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--session',required=True);args=p.parse_args()
    result=run(args.session);out=OUT/(args.session+'_resources.json')
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8');print(out)
