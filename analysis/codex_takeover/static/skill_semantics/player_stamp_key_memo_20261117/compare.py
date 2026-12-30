"""待运行：同版真实普通和光；进程内仅替换准确旧/候选 _plain。"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import argparse,ast,hashlib,itertools,json,math,pickle,sys,time,uuid

ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))


def sources():
    paths=(*ROOT.glob('*.py'),*OUT.rglob('*.py'),
        ROOT/'static/skill_semantics/test_player_combat_session.py',
        ROOT/'static/test_career_session_integration.py')
    return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in paths}


def roles():
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in (*ROOT.glob('role_inventory_*.mall.json'),ROOT/'offline_inventory.mall.json')}


def load_plain(path):
    tree=ast.parse(path.read_bytes(),filename=str(path))
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name=='_plain')
    namespace={'math':math}
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),namespace)
    return namespace['_plain'],ast.dump(node,include_attributes=False)


def stamp_with(plain,value):
    return hashlib.sha256(repr(plain(value)).encode('utf8')).hexdigest()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--variant',choices=('before','after'),required=True)
    parser.add_argument('--label',required=True)
    args=parser.parse_args()
    if not args.label or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-'for c in args.label):
        raise ValueError('报告标签只接受字母、数字、下划线或连字符')
    report=OUT/(args.label+'.json')
    if report.exists():raise FileExistsError(report)
    manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf8'))
    paths={'before':OUT/'native_player_combat_transfer.py.before',
           'after':OUT/'candidate/native_player_combat_transfer.py'}
    hashes={name:hashlib.sha256(path.read_bytes()).hexdigest()for name,path in paths.items()}
    if hashes!=dict(before=manifest['production_sha256'],after=manifest['candidate_sha256']):
        raise ValueError('准确旧/候选源码与已审查manifest不一致')
    functions={name:load_plain(path)for name,path in paths.items()}
    if load_plain(ROOT/'native_player_combat_transfer.py')[1]!=functions['before'][1]:
        raise ValueError('生产_plain已改变，须先重新确定同版基线')
    before=sources();role_before=roles()
    from static.skill_semantics import test_player_combat_session as fixture
    import native_player_combat_transfer as transfer
    from native_purchase_store import PurchaseStore
    plain=functions[args.variant][0]
    identities=itertools.count(1);x=fixture.PlayerCombatSessionTests();samples=[];stamps=[];request_calls=[]
    original_stamp=transfer._stamp;original_request=transfer._request_signature;checking=False
    fixed_defaults=dict(PurchaseStore.__init__.__kwdefaults__,wall_clock=lambda:1794830400.,
        mono_clock=lambda:getattr(x,'now',1000.))
    def stamp(value):
        start=time.perf_counter_ns();result=original_stamp(value)
        if checking:stamps.append((time.perf_counter_ns()-start)/1e6)
        return result
    def request_signature(request):
        if checking:request_calls.append(request.token)
        return original_request(request)
    def owner_state(owner):
        value=owner.state()
        return dict(hp=value['hp'],powers=value['powers'],saved=json.loads(value['file']),
            saved_bytes_sha256=hashlib.sha256(value['file']).hexdigest(),cooldowns=value['cooldowns'],
            rng=owner.call(lambda:hashlib.sha256(pickle.dumps(owner.c.world_mobs.rng.getstate())).hexdigest()))
    try:
        with patch.object(PurchaseStore.__init__,'__kwdefaults__',fixed_defaults),\
             patch.object(transfer,'_plain',plain),patch.object(transfer,'_stamp',stamp),\
             patch.object(transfer,'_request_signature',request_signature),\
             patch.object(fixture,'time',SimpleNamespace(monotonic=lambda:1000.)),\
             patch('uuid.uuid4',side_effect=lambda:uuid.UUID(int=next(identities))),\
             patch('time.time',return_value=1794830400.):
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
            before_cast=[owner_state(owner)for owner in(x.a,x.b)]
            x.cast()
            after_cast=[owner_state(owner)for owner in(x.a,x.b)]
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
                raise AssertionError([(job.status,job.error)for job in jobs])
            job=jobs[0];facts=job.request.payload['source']['facts']
            if(facts['root']!=fixture.ROOT or facts['ordinal']!=1 or facts['last_phase']is not True
               or facts.get('zhenwu_empowered_heguang')is not False):
                raise AssertionError('性能基线必须为普通和光唯一原段，不能混入冲盈三段')
            if job.signature!=original_request(job.request)or job.ack_signature!=original_stamp(vars(job.ack)):
                raise AssertionError('实际已结算Request/ACK签名不一致')
            outcome=dict(before_cast=before_cast,after_cast=after_cast,
                snapshots=[owner_state(owner)for owner in(x.a,x.b)],packets=delivered,
                hit=job.ack.value['hit'],damage=job.ack.value['plan']['damage'],
                new_hp=job.ack.value['plan']['new_hp'],new_dingli=job.ack.value['plan']['new_dingli'],
                status=job.status,target_committed=job.target_committed,ack_accepted=job.ack.accepted,
                source_accepted=x.a.call(lambda:x.a.e.last_result['accepted']))
            # 计时窗口之后，独立检查同一真实Request/ACK字节；不同进程的Entry id不作相等假设。
            request_value=(job.request.token,job.request.key,vars(job.request.source),vars(job.request.target),
                job.request.payload,job.request.created,job.request.deadline)
            signature_checks={}
            for name,value,expected in(('request',request_value,job.signature),('ack',vars(job.ack),job.ack_signature)):
                old_digest=stamp_with(functions['before'][0],value)
                new_digest=stamp_with(functions['after'][0],value)
                if old_digest!=new_digest or old_digest!=expected:raise AssertionError('真实'+name+'旧/候选签名不一致')
                signature_checks[name]=dict(before=old_digest,after=new_digest,stored=expected,equal=True)
            # 每进程仅4次payload重算，ABBA/BAAB交错；不计入上方owner/stamp样本。
            order=('before','after','after','before')if args.variant=='before'else('after','before','before','after')
            micro=[]
            for variant in order:
                start=time.perf_counter_ns();digest=stamp_with(functions[variant][0],job.request.payload)
                micro.append(dict(variant=variant,elapsed_ms=(time.perf_counter_ns()-start)/1e6,sha256=digest))
            if len({row['sha256']for row in micro})!=1:raise AssertionError('真实payload交错重算不等价')
    finally:
        if not x.doCleanups():raise AssertionError('临时 Coordinator/Store 清理失败')
    after=sources();role_after=roles()
    changed=[name for name in sorted(before.keys()|after.keys())if before.get(name)!=after.get(name)]
    data=dict(variant=args.variant,samples=samples,outcome=outcome,payload_micro=micro,
        request_ack_signatures=signature_checks,source_before=before,source_after=after,changed_sources=changed,
        exact_plain_sha256=hashes,real_character_unchanged=role_before==role_after,
        role_before=role_before,role_after=role_after,request_ack_signature_equivalent=True,client_validated=False,
        scope='单次固定时钟/UUID真实双Coordinator/socket/Store；仅AST _plain旧/候选切换；所有边界重算，owner计时不含收包/状态采集/交错payload小测；非客户端按键到渲染耗时')
    with report.open('x',encoding='utf8')as stream:stream.write(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({key:data[key]for key in('variant','samples','changed_sources','real_character_unchanged')},ensure_ascii=False),flush=True)
    if changed or not data['real_character_unchanged']:raise SystemExit(1)


if __name__=='__main__':main()
