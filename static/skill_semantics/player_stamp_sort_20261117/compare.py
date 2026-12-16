"""分进程比较真实双Coordinator完整和光；计时只含owner执行，不含夹具收包等待。"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import argparse,hashlib,itertools,json,pickle,sys,time,uuid
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
OUT=Path(__file__).resolve().parent
from static.skill_semantics import test_player_combat_session as fixture
import native_player_combat_transfer as transfer


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--variant',choices=('before','after'),required=True)
    parser.add_argument('--label',required=True);args=parser.parse_args()
    report=OUT/(args.label+'.json')
    if report.exists():raise FileExistsError(report)
    def sources():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('*.py')}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    before=sources();role_before=roles();old={}
    exec(compile((OUT/'native_player_combat_transfer.before.py').read_bytes(),'stamp_before','exec'),old)
    plain=old['_plain']if args.variant=='before'else transfer._plain
    identities=itertools.count(1);x=fixture.PlayerCombatSessionTests();samples=[];stamps=[]
    original_stamp=transfer._stamp;checking=False
    def stamp(value):
        nonlocal checking
        start=time.perf_counter_ns();result=original_stamp(value)
        if checking:stamps.append((time.perf_counter_ns()-start)/1e6)
        return result
    try:
        with patch.object(transfer,'_plain',plain),patch.object(transfer,'_stamp',stamp),\
             patch.object(fixture,'time',SimpleNamespace(monotonic=lambda:1000.)),\
             patch('uuid.uuid4',side_effect=lambda:uuid.UUID(int=next(identities))),patch('time.time',return_value=1794830400.):
            x.setUp()
            for owner in(x.a,x.b):
                def clocks(owner=owner):
                    owner.c.active[1].power4.clock=lambda:x.now;owner.c.active[1].reset_power4()
                    owner.store.wall_clock=lambda:1794830400.
                owner.call(clocks)
            x.duel();delivered={owner.role['actor_id']:[]for owner in(x.a,x.b)}
            for owner in(x.a,x.b):
                send=owner.send
                def track(packet,owner=owner,send=send):
                    raw=send(packet)
                    if raw is not None:delivered[owner.role['actor_id']].append(raw.hex())
                    return raw
                owner.send=track
            x.cast()
            for label,owner in(('source_submit',x.a),('target_receive',x.b),('source_settle',x.a)):
                def measured():
                    nonlocal checking
                    at=len(stamps);checking=True;start=time.perf_counter_ns()
                    try:packets=list(owner.c.iter_replies())
                    finally:checking=False
                    samples.append(dict(label=label,elapsed_ms=(time.perf_counter_ns()-start)/1e6,
                        stamp_ms=sum(stamps[at:]),stamp_calls=len(stamps)-at))
                    return packets
                for packet in owner.call(measured):owner.send(packet)
            jobs=list(x.service.transfers.jobs.values())
            if len(jobs)!=1 or jobs[0].status!='settled' or not jobs[0].target_committed:
                raise AssertionError([(j.status,j.error)for j in jobs])
            job=jobs[0]
            actual_values=[(job.request.token,job.request.key,vars(job.request.source),vars(job.request.target),
                job.request.payload,job.request.created,job.request.deadline),vars(job.ack)]
            for value in actual_values:
                if original_stamp(value)!=old['_stamp'](value):raise AssertionError('真实Request/ACK签名不等价')
            snapshots=[]
            for owner in(x.a,x.b):
                value=owner.state()
                snapshots.append(dict(hp=value['hp'],powers=value['powers'],saved=json.loads(value['file']),
                    cooldowns=value['cooldowns'],rng=owner.call(lambda:hashlib.sha256(pickle.dumps(owner.c.world_mobs.rng.getstate())).hexdigest())))
            outcome=dict(snapshots=snapshots,packets=delivered,hit=job.ack.value['hit'],damage=job.ack.value['plan']['damage'],
                new_hp=job.ack.value['plan']['new_hp'],new_dingli=job.ack.value['plan']['new_dingli'],status=job.status)
    finally:x.doCleanups()
    after=sources();data=dict(variant=args.variant,samples=samples,outcome=outcome,
        source_before=before,source_after=after,changed_sources=[p for p in before if before[p]!=after.get(p)],
        real_character_unchanged=role_before==roles(),request_ack_signature_equivalent=True,client_validated=False,
        scope='单次真实双Coordinator/socket/Store，固定时钟和UUID；owner计时未开cProfile，非客户端按键/渲染耗时')
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('variant','samples','changed_sources','real_character_unchanged')},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
