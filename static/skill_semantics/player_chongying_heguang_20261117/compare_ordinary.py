"""独立进程加载准确前版或当前模块，比较普通和光完整 owner 路径。"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import argparse,hashlib,importlib.abc,importlib.util,itertools,json,pickle,sys,time,uuid

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--variant',choices=('before','after'),required=True)
    parser.add_argument('--label',required=True)
    args=parser.parse_args();report=OUT/(args.label+'.json')
    if report.exists():raise FileExistsError(report)
    baseline={p.stem:p for p in (OUT/'baseline').glob('*.py')}
    baseline_sha={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in baseline.values()}
    loaded={}
    class PreviousLoader(importlib.abc.Loader):
        def __init__(self,source):self.source=source
        def create_module(self,spec):return None
        def exec_module(self,module):
            # 执行准确旧字节，但资源相对路径仍属于原生产模块所在目录。
            module.__file__=str(ROOT/self.source.name)
            exec(compile(self.source.read_bytes(),module.__file__,'exec'),module.__dict__)
    class Previous(importlib.abc.MetaPathFinder):
        def find_spec(self,fullname,path=None,target=None):
            if fullname in baseline:
                source=baseline[fullname];loaded[fullname]=str(source)
                return importlib.util.spec_from_file_location(fullname,ROOT/source.name,loader=PreviousLoader(source))
    if args.variant=='before':sys.meta_path.insert(0,Previous())
    from static.skill_semantics import test_player_combat_session as fixture
    import native_player_combat_transfer as transfer
    from native_purchase_store import PurchaseStore

    def sources():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('*.py')}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in (*ROOT.glob('role_inventory_*.mall.json'),ROOT/'offline_inventory.mall.json')}
    before=sources();role_before=roles()
    identities=itertools.count(1);x=fixture.PlayerCombatSessionTests();samples=[];stamps=[]
    original_stamp=transfer._stamp;original_request=transfer._request_signature
    checking=False;request_calls=[]
    fixed_defaults=dict(PurchaseStore.__init__.__kwdefaults__,wall_clock=lambda:1794830400.,
        mono_clock=lambda:getattr(x,'now',1000.))
    def stamp(value):
        start=time.perf_counter_ns();result=original_stamp(value)
        if checking:stamps.append((time.perf_counter_ns()-start)/1e6)
        return result
    def request_signature(request):
        if checking:request_calls.append(request.token)
        return original_request(request)
    try:
        with patch.object(PurchaseStore.__init__,'__kwdefaults__',fixed_defaults),\
             patch.object(transfer,'_stamp',stamp),patch.object(transfer,'_request_signature',request_signature),\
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
                    at=len(stamps);requests_before=len(request_calls);checking=True;start=time.perf_counter_ns()
                    try:packets=list(owner.c.iter_replies())
                    finally:checking=False
                    samples.append(dict(label=label,elapsed_ms=(time.perf_counter_ns()-start)/1e6,
                        stamp_ms=sum(stamps[at:]),stamp_calls=len(stamps)-at,
                        request_signature_calls=len(request_calls)-requests_before))
                    return packets
                for packet in owner.call(measured):owner.send(packet)
            jobs=list(x.service.transfers.jobs.values())
            if len(jobs)!=1 or jobs[0].status!='settled' or not jobs[0].target_committed:
                raise AssertionError([(j.status,j.error)for j in jobs])
            job=jobs[0]
            if job.signature!=original_request(job.request)or job.ack_signature!=original_stamp(vars(job.ack)):
                raise AssertionError('实际已结算 Request/ACK 签名不一致')
            snapshots=[]
            for owner in(x.a,x.b):
                value=owner.state()
                snapshots.append(dict(hp=value['hp'],powers=value['powers'],saved=json.loads(value['file']),
                    cooldowns=value['cooldowns'],rng=owner.call(lambda:hashlib.sha256(pickle.dumps(owner.c.world_mobs.rng.getstate())).hexdigest())))
            outcome=dict(snapshots=snapshots,packets=delivered,hit=job.ack.value['hit'],damage=job.ack.value['plan']['damage'],
                new_hp=job.ack.value['plan']['new_hp'],new_dingli=job.ack.value['plan']['new_dingli'],status=job.status)
    finally:
        if not x.doCleanups():raise AssertionError('临时 Coordinator/Store 清理失败')
    after=sources();roles_after=roles()
    data=dict(variant=args.variant,samples=samples,outcome=outcome,baseline_sha256=baseline_sha,baseline_loaded=loaded,
        source_before=before,source_after=after,changed_sources=[p for p in before if before[p]!=after.get(p)],
        real_character_before=role_before,real_character_after=roles_after,real_character_unchanged=role_before==roles_after,
        request_ack_signature_consistent=True,client_validated=False,
        scope='独立进程通过 import finder 加载本轮准确 baseline 或当前模块；其余生产相同；真实双 Coordinator/socket/Store，固定时钟与 UUID，未开 cProfile；单次离线测量')
    report.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:data[k]for k in('variant','samples','changed_sources','real_character_unchanged','baseline_loaded')},ensure_ascii=False),flush=True)
    if data['changed_sources']or not data['real_character_unchanged']:raise SystemExit(1)


if __name__=='__main__':main()
