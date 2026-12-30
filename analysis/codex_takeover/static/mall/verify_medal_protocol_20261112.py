"""原赛季战令分发器/解码指令逐字段验证；不执行游戏代码或访问存档。"""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT),str(HERE)]
import medal_protocol as p
from emulate_empty_actor import CPU,OUTPUT,STREAM
from static import current_listen_static as native

def decode(body,mid):
    cpu=CPU(body);cpu.reg.update(rdx=mid,r8=STREAM)
    assert cpu.run(0x3cb6180)==(0,len(body)),(hex(mid),len(body))
    return cpu

if __name__=='__main__':
    before={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in('medal_protocol.py','static/mall/verify_medal_protocol_20261112.py')}
    actor=281475032260659;cases=[]
    for count in(0,1,2,50,200):
        rewards=[(i+1,i%2,(i+1)%2,i%3==0 and 1 or 0)for i in range(count)]
        for error in(0,-120008):
            packet=p.build_query(37,0,experience=1000,paid=1,pay_locked=0,rewards=rewards,elite=1,error=error)
            cpu=decode(packet[12:],p.QUERY_RSP);core=OUTPUT+12
            assert [cpu.read(OUTPUT+i*4,4)for i in range(3)]==[37,0,error&0xffffffff]
            assert [cpu.read(core+i*4,4)for i in range(3)]==[37,0,1000]
            assert [cpu.read(core+off,size)for off,size in((12,1),(13,1),(14,4),(0x58a,1))]==[1,0,count,1]
            for i,row in enumerate(rewards):
                base=core+0x12+7*i
                assert(cpu.read(base,4),cpu.read(base+4,1),cpu.read(base+5,1),cpu.read(base+6,1))==row
            cases.append(dict(mid=p.QUERY_RSP,rewards=count,error=error,bytes=len(packet)-12))
    for flags in((1,0,0),(0,1,0),(0,0,1),(1,1,1),(0,0,0)):
        body=struct.pack('>iiiBBB',37,0,3,*flags);cpu=decode(body,p.REWARD_REQ)
        assert [cpu.read(OUTPUT+i*4,4)for i in range(3)]==[37,0,3]
        assert tuple(cpu.read(OUTPUT+12+i,1)for i in range(3))==flags
        raw=struct.pack('>IIQQI',28+len(body),p.REWARD_REQ,12,actor,p.REWARD_REQ)+body
        command=p.decode_request(p.REWARD_REQ,raw,actor)
        assert tuple(command[k]for k in('free','paid','elite'))==flags
        for error in(0,-120008):
            packet=p.build_reward(37,0,3,free=flags[0],paid=flags[1],elite=flags[2],error=error)
            cpu=decode(packet[12:],p.REWARD_RSP)
            assert [cpu.read(OUTPUT+i*4,4)for i in range(4)]==[37,0,error&0xffffffff,3]
            assert tuple(cpu.read(OUTPUT+16+i,1)for i in range(3))==flags
            cases.append(dict(mid=p.REWARD_RSP,flags=flags,error=error,bytes=len(packet)-12))
        for bad in(raw[:-1],raw+b'\0',raw[:16]+(actor+1).to_bytes(8,'big')+raw[24:]):
            try:p.decode_request(p.REWARD_REQ,bad,actor)
            except ValueError:pass
            else:raise AssertionError('Invalid medal request accepted')
    for season,medal in((37,0),(1012,1001),(0,8)):
        body=struct.pack('>ii',season,medal);cpu=decode(body,p.QUERY_REQ)
        assert(cpu.read(OUTPUT,4),cpu.read(OUTPUT+4,4))==(season,medal)
        raw=struct.pack('>IIQQI',36,p.QUERY_REQ,22,actor,p.QUERY_REQ)+body
        assert p.decode_request(p.QUERY_REQ,raw,actor)==dict(action='medal_query',season_id=season,medal_id=medal)
        packet=p.build_experience(season,medal,1500);cpu=decode(packet[12:],p.EXP_SYNC)
        assert [cpu.read(OUTPUT+i*4,4)for i in range(3)]==[season,medal,1500]
        for clear in(0,1):
            packet=p.build_season_change(season,medal,clear);cpu=decode(packet[12:],p.SEASON_CHANGE)
            assert(cpu.read(OUTPUT,4),cpu.read(OUTPUT+4,4),cpu.read(OUTPUT+8,1))==(season,medal,clear)
        cases.append(dict(query=True,experience=True,season_change=True,season=season,medal=medal))
    for kwargs in(dict(rewards=[(1,0,0,0)]*201),dict(paid=2),dict(elite=True)):
        args=dict(experience=0,paid=0,pay_locked=0,rewards=[],elite=0);args.update(kwargs)
        try:p.info(37,0,**args)
        except ValueError:pass
        else:raise AssertionError('Invalid medal state accepted')
    assert all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest for name,digest in before.items())
    out=dict(schema='original-medal-protocol-verification-v1',read_only=True,game_process_access=False,native_execution=False,save_access=False,
        method='Interpret retained native decoder instructions with original stMedal_pkg dispatcher0x3cb6180;0x39a39b0 does not dispatch this family.',
        source_hashes=before,cases=cases,retained_sources={str(path):hashlib.sha256(path.read_bytes()).hexdigest()for path in(native.DUMP_PATH,native.MAP_PATH,native.EXE_PATH)},
        runtime_enabled=False,scope='Query/reward/experience/season wire only. Item unlock,persistence,experience acquisition and reward delivery remain unfinished.')
    (HERE/'medal_resources/protocol_verification_20261112.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(cases=len(cases),status='passed',runtime_enabled=False)))
