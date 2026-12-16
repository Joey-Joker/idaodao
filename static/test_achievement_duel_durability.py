"""切磋 journal 持久化故障注入，只使用临时存档。

运行：E:/Python315/python.exe -B static/test_achievement_duel_durability.py

保留原 45 项审查中的 44 项进程内用例；独立进程无 ACK 恢复由另一专项覆盖，
此处不复制。使用真实 PurchaseStore._commit、journal 文件 I/O 和切磋成就记录器，
仅以最小角色序列化夹具隔离无关玩法。逐项结果与运行时间记录到同名 .log。
"""
import hashlib
import json
import sys
import traceback
from base64 import b64encode
from datetime import datetime, timedelta, timezone
from pathlib import Path


def main():
    script = Path(__file__).resolve()
    log_path = script.with_suffix('.log')
    zone = timezone(timedelta(hours=8))
    started = datetime.now(zone).isoformat(timespec='seconds')
    with log_path.open('w', encoding='utf-8', newline='\n') as log:
        def report(line):
            print(line, flush=True)
            log.write(line + '\n')
            log.flush()

        report('START ' + started)
        report('COMMAND ' + json.dumps([sys.executable, '-B', str(script)], ensure_ascii=True))
        report('SCRIPT_SHA256 ' + hashlib.sha256(script.read_bytes()).hexdigest())
        RESULTS = []
        import tempfile, pathlib, os, copy
        from dataclasses import dataclass, field, asdict
        from unittest.mock import patch
        SCRIPT=pathlib.Path(__file__).resolve()
        BASE=SCRIPT.parent.parent
        ROOT=BASE.parent.parent
        sys.path.insert(0,str(BASE))
        TMP=tempfile.TemporaryDirectory(prefix='duel_durable_review_')
        TEMP=pathlib.Path(TMP.name).resolve()
        sys.pycache_prefix=str(TEMP/'pycache')
        def audit(event,args):
            if event=='open' and isinstance(args[0],(str,bytes,os.PathLike)):
                p=pathlib.Path(os.fsdecode(args[0])).resolve()
                if p.is_relative_to(ROOT):
                    if not ((p.parent==BASE and p.suffix=='.py') or p==BASE/'static'/'achievements'/'catalog.json' or p==SCRIPT):
                        raise PermissionError('READ_SCOPE_BLOCKED: '+str(p))
                    mode=args[1] or ''
                    if any(c in mode for c in 'wax+') or args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
                        raise PermissionError('PRODUCTION_WRITE_BLOCKED: '+str(p))
        sys.addaudithook(audit)
        FILES=['achievement_duel_store.py','native_purchase_store.py','native_inventory_store.py',
               'native_player_combat_transfer.py']
        BEFORE={f:hashlib.sha256((BASE/f).read_bytes()).hexdigest() for f in FILES}
        import native_purchase_store as ns
        import achievement_duel_store as duel
        import achievement_events as ae
        import achievement_state as ach
        # Keep the real duel recorder; isolate unrelated gameplay delta recording.
        record_changes_original=ae.record_changes
        ae.record_changes=lambda old,new,store:None
        @dataclass
        class Fixture:
            achievements:dict=field(default_factory=dict)
            children:dict=field(default_factory=lambda:{'skills':{'request_ids':[]}})
            hp:int=100
            _social_revision:int=field(default=0,compare=False)
        class ReviewStore(ns.PurchaseStore):
            def _decode(self,doc):
                assert doc['schema']==ns.SCHEMA and doc['actor_id']==self.actor
                return Fixture(**doc['review_fixture'])
            def _validate(self,s):
                assert isinstance(s,Fixture)
                ach.validate(s.achievements)
            def _serialize(self,s):
                self._validate(s)
                return json.dumps({'schema':ns.SCHEMA,'actor_id':self.actor,'review_fixture':asdict(s)},sort_keys=True,separators=(',',':')).encode()
        def rolepath(root,actor):return root/f'role_inventory_{actor}.mall.json'
        def active_store(store):
            assert store._duel_recovery_enabled is False
            assert not duel.has_pending(store.path.parent,store.actor,store.path.name)
            state=store.state;raw=store.path.read_bytes()
            queued=ns._read_purchase_bytes(store.path.parent/duel.OUTBOX_FILE)
            store.recover_duel_victories()
            assert store._duel_recovery_enabled is True and store.state is state
            assert store.path.read_bytes()==raw
            assert ns._read_purchase_bytes(store.path.parent/duel.OUTBOX_FILE)==queued
            return store
        def seed(root,actor):
            p=rolepath(root,actor)
            p.write_text(json.dumps({'schema':ns.SCHEMA,'actor_id':actor,'review_fixture':asdict(Fixture())}),encoding='utf8')
            return active_store(ReviewStore(p,actor,{}))
        def openstore(root,actor):
            store=ReviewStore(rolepath(root,actor),actor,{})
            assert store._duel_recovery_enabled is False
            return store
        def rows(root):return duel._decode_outbox(ns._read_purchase_bytes(root/duel.OUTBOX_FILE))
        IDS={k:[str(r['dwAchvReqId']) for r in ae.event_requirements().get(k,())
                if r['dwAchvReqId'] in ae.referenced_requirement_ids()
                and all(r[f'iAchvReqParam{i}']==0 for i in range(1,7))] for k in (33,34,35,36,39)}
        assert all(IDS.values()),IDS
        def count(s,k):
            vals=[s.achievements.get('counters',{}).get(key,0) for key in IDS[k]]
            assert len(set(vals))==1,(k,vals)
            return vals[0]
        def draft(s,hp=None):
            d=copy.deepcopy(s.state)
            if hp is not None:d.hp=hp
            return d
        def victory(token,winner):return (token,winner.actor,12.4,winner.path.name)
        class Cut(BaseException):pass
        class Fault:
            def __init__(self,root,kind,stage,exception=OSError):
                self.root=root;self.kind=kind;self.stage=stage;self.exception=exception;self.fired=False
            def __enter__(self):
                original=ns._replace_purchase_bytes;unlink=pathlib.Path.unlink
                def checkpoint(path,when):
                    if self.fired or when!=self.stage:return
                    kind=('journal' if path.name==duel.JOURNAL_FILE else 'outbox' if path.name==duel.OUTBOX_FILE else 'actor')
                    if kind==self.kind:
                        self.fired=True;raise self.exception('injected '+kind+' '+when)
                def replace(path,data):
                    checkpoint(path,'before');original(path,data);checkpoint(path,'after')
                def remove(path,*a,**kw):
                    if path.parent==self.root and path.name==duel.JOURNAL_FILE and self.kind=='unlink':
                        if not self.fired and self.stage=='before':
                            self.fired=True;raise self.exception('injected unlink before')
                        result=unlink(path,*a,**kw)
                        if not self.fired and self.stage=='after':
                            self.fired=True;raise self.exception('injected unlink after')
                        return result
                    return unlink(path,*a,**kw)
                self.a=patch.object(ns,'_replace_purchase_bytes',replace);self.b=patch.object(pathlib.Path,'unlink',remove)
                self.a.start();self.b.start();return self
            def __exit__(self,*args):self.b.stop();self.a.stop()

        def case(name):
            p=TEMP/name;p.mkdir();return p
        def checked(name,fn):
            try:
                fn()
                RESULTS.append({'name':name,'ok':True})
                report('PASS '+name)
            except Exception as e:
                RESULTS.append({'name':name,'ok':False,'error':repr(e),'trace':traceback.format_exc()})
                report('FAIL '+name+' '+repr(e))
                report(traceback.format_exc())
        def publish(root,token='a'*32):
            s=seed(root,101);t=seed(root,202)
            t._commit(draft(t,1),duel_victory=victory(token,s))
            return s,t

        def baseline():
            r=case('baseline');s,t=publish(r)
            before={p.name:p.read_bytes() for p in r.iterdir()}
            loaded=openstore(r,101)
            assert {p.name:p.read_bytes() for p in r.iterdir()}==before
            assert count(loaded.state,33)==0 and len(rows(r))==1
            queued=(r/duel.OUTBOX_FILE).read_bytes()
            loaded._commit(draft(loaded,99))
            assert loaded._duel_recovery_enabled is False and count(loaded.state,33)==0
            assert (r/duel.OUTBOX_FILE).read_bytes()==queued
            loaded.recover_duel_victories();loaded.recover_duel_victories()
            assert loaded._duel_recovery_enabled is True
            loaded._commit(draft(loaded))
            assert count(loaded.state,33)==1 and rows(r)==[]
            assert count(openstore(r,101).state,33)==1
            assert count(openstore(r,202).state,34)==1
            assert not (r/duel.JOURNAL_FILE).exists()
        checked('normal_explicit_claim_and_repeated_recovery',baseline)

        def abort_before_journal():
            r=case('abort');s=seed(r,101);t=seed(r,202);old=t.state;d=draft(t,1);saved=t.path.read_bytes()
            with Fault(r,'journal','before') as f:
                try:t._commit(d,duel_victory=victory('b'*32,s))
                except OSError:pass
                else:raise AssertionError('expected failure')
            assert f.fired and t.state is old and d.achievements=={}
            assert t.path.read_bytes()==saved and not rows(r) and not (r/duel.JOURNAL_FILE).exists()
        checked('journal_failure_before_commit_keeps_old_state',abort_before_journal)

        for mode in ('publish','claim'):
            for kind in ('actor','outbox','unlink'):
                for stage in ('before','after'):
                    name=f'oserror_{mode}_{kind}_{stage}'
                    def test(mode=mode,kind=kind,stage=stage,name=name):
                        r=case(name)
                        if mode=='publish':
                            s=seed(r,101);t=seed(r,202);owner=t;d=draft(t,1);kwargs={'duel_victory':victory('c'*32,s)}
                        else:
                            s,t=publish(r);owner=s;d=draft(s);kwargs={}
                        with Fault(r,kind,stage) as f:owner._commit(d,**kwargs)
                        assert f.fired and owner.state is d and owner.persisted_sha256==ns._save_digest(owner._serialize(d))
                        assert (r/duel.JOURNAL_FILE).exists()==(not(kind=='unlink' and stage=='after'))
                        ns.read_purchase_save(owner.path)
                        assert not (r/duel.JOURNAL_FILE).exists()
                        owner._commit(draft(owner))
                        recovered=openstore(r,101);recovered.recover_duel_victories();recovered.recover_duel_victories()
                        assert count(recovered.state,33)==1 and rows(r)==[]
                        assert count(openstore(r,202).state,34)==1
                    checked(name,test)

        for mode in ('publish','claim'):
            for kind in ('journal','actor','outbox','unlink'):
                for stage in ('before','after'):
                    name=f'crash_{mode}_{kind}_{stage}'
                    def test(mode=mode,kind=kind,stage=stage,name=name):
                        r=case(name)
                        if mode=='publish':
                            s=seed(r,101);t=seed(r,202);owner=t;d=draft(t,1);kwargs={'duel_victory':victory('d'*32,s)}
                        else:
                            s,t=publish(r);owner=s;d=draft(s);kwargs={}
                        with Fault(r,kind,stage,Cut) as f:
                            try:owner._commit(d,**kwargs)
                            except Cut:pass
                            else:raise AssertionError('crash point not reached')
                        assert f.fired
                        restarted=openstore(r,101);restarted.recover_duel_victories();restarted.recover_duel_victories()
                        loser=openstore(r,202)
                        expected=0 if mode=='publish' and kind=='journal' and stage=='before' else 1
                        assert count(restarted.state,33)==expected
                        assert count(loser.state,34)==expected
                        assert rows(r)==[] and not (r/duel.JOURNAL_FILE).exists()
                    checked(name,test)

        def ordering():
            r=case('ordering');a=seed(r,101);b=seed(r,202);c=seed(r,303)
            a=openstore(r,101)
            b._commit(draft(b,1),duel_victory=victory('e'*32,a))
            a._commit(draft(a,1),duel_victory=victory('f'*32,c))
            assert (count(a.state,33),count(a.state,34),count(a.state,35),count(a.state,36))==(1,1,0,1)
            assert a._duel_recovery_enabled is False
            c.recover_duel_victories();assert count(c.state,33)==1 and rows(r)==[]
        checked('older_win_precedes_new_defeat',ordering)


        def journal_rows(t,s):
            d=draft(t,1);out=duel.prepare(t.path,t.actor,d,victory('2'*32,s),consume=True);data=t._serialize(d)
            return [[t.path.name,t.persisted_sha256,ns._save_digest(data),b64encode(data).decode()],
                    [duel.OUTBOX_FILE,ns._save_digest(out[0]),ns._save_digest(out[1]),b64encode(out[1]).decode()]]
        def expect_reject(r):
            before={p.name:p.read_bytes() for p in r.iterdir()}
            try:duel.recover(r)
            except (ValueError,TypeError):pass
            else:raise AssertionError('invalid journal was accepted')
            assert {p.name:p.read_bytes() for p in r.iterdir()}==before
        for mode in ('raw_too_large','role_too_large','outbox_too_large','bad_base64','role_digest','outbox_digest','wrong_schema','wrong_actor','duplicate_tokens','second_row_conflict','first_row_conflict'):
            def test(mode=mode):
                r=case(mode);s=seed(r,101);t=seed(r,202);js=journal_rows(t,s)
                def content(i,data):js[i][2]=ns._save_digest(data);js[i][3]=b64encode(data).decode()
                if mode=='raw_too_large':
                    (r/duel.JOURNAL_FILE).write_bytes(b' '*(3*ns.MAX_BYTES+1));expect_reject(r);return
                if mode=='role_too_large':content(0,b' '*(ns.MAX_BYTES+1))
                if mode=='outbox_too_large':content(1,b'[]'+b' '*(ns.MAX_BYTES-1))
                if mode=='bad_base64':js[0][3]='!not-base64!'
                if mode=='role_digest':js[0][2]='0'*64
                if mode=='outbox_digest':js[1][2]='0'*64
                if mode in ('wrong_schema','wrong_actor'):
                    doc={'schema':ns.SCHEMA,'actor_id':202,'review_fixture':asdict(Fixture())}
                    if mode=='wrong_schema':doc['schema']='other'
                    else:doc['actor_id']=303
                    content(0,json.dumps(doc).encode())
                if mode=='duplicate_tokens':content(1,json.dumps([['2'*32,101,13,s.path.name]]*2).encode())
                if mode=='second_row_conflict':(r/duel.OUTBOX_FILE).write_bytes(b'[]')
                if mode=='first_row_conflict':t.path.write_bytes(b'{}')
                (r/duel.JOURNAL_FILE).write_text(json.dumps(js),encoding='ascii')
                expect_reject(r)
            checked(mode+'_rejects_before_any_write',test)

        def exact_max_both_rows():
            r=case('exact_max_both_rows');s=seed(r,101);t=seed(r,202)
            raw=json.dumps({'schema':ns.SCHEMA,'actor_id':202,'padding':''},separators=(',',':')).encode()
            role=raw[:-2]+b'x'*(ns.MAX_BYTES-len(raw))+raw[-2:]
            assert len(role)==ns.MAX_BYTES
            ledger=b'[]'+b' '*(ns.MAX_BYTES-2)
            duel.begin(t.path,t.persisted_sha256,role,(None,ledger))
            journal_size=(r/duel.JOURNAL_FILE).stat().st_size
            assert journal_size<3*ns.MAX_BYTES
            duel.recover(r);duel.recover(r)
            assert t.path.read_bytes()==role and (r/duel.OUTBOX_FILE).read_bytes()==ledger
            assert not (r/duel.JOURNAL_FILE).exists()
            return journal_size
        checked('two_MAX_BYTES_rows_fit_recovery_read_bound',exact_max_both_rows)

        def recovery_failure_blocks_next_journal():
            r=case('persistent_finish_error');s=seed(r,101);t=seed(r,202)
            original=ns._replace_purchase_bytes
            def failing(path,data):
                if path==t.path:raise OSError('actor unavailable')
                return original(path,data)
            with patch.object(ns,'_replace_purchase_bytes',failing):
                d=draft(t,1);t._commit(d,duel_victory=victory('3'*32,s))
                assert t.state is d
                committed=(r/duel.JOURNAL_FILE).read_bytes()
                try:t._commit(draft(t,2),duel_victory=victory('4'*32,s))
                except OSError:pass
                else:raise AssertionError('new transaction overwrote pending journal')
                assert (r/duel.JOURNAL_FILE).read_bytes()==committed
            fresh=openstore(r,101);fresh.recover_duel_victories()
            assert count(fresh.state,33)==1 and rows(r)==[]
            assert count(openstore(r,202).state,34)==1
        checked('unfinished_durable_journal_cannot_be_overwritten',recovery_failure_blocks_next_journal)

        AFTER={f:hashlib.sha256((BASE/f).read_bytes()).hexdigest() for f in FILES}
        finished=datetime.now(zone).isoformat(timespec='seconds')
        passed=sum(row['ok'] for row in RESULTS)
        stable=BEFORE==AFTER
        summary={'started_at':started,'finished_at':finished,'passed':passed,'total':len(RESULTS),
                 'source_unchanged_during_test':stable,'source_sha256_before':BEFORE,
                 'source_sha256_after':AFTER,'omitted_from_original_45':['fresh_python_process_without_ack_recovers_once'],
                 'activation_contract':'cold_constructor_disabled; explicit_active_helper; defeat_consumes_while_disabled',
                 'script_path':str(script),'log_path':str(log_path)}
        report('SUMMARY '+json.dumps(summary,ensure_ascii=True,sort_keys=True))
        report('END '+finished)
        ae.record_changes=record_changes_original
        TMP.cleanup()
        return 0 if len(RESULTS)==44 and passed==44 and stable else 1


if __name__ == '__main__':
    raise SystemExit(main())
