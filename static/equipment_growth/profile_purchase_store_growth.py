"""真实快照只读；所有 _commit 与候选猴补只在子进程的临时副本中运行。"""
import argparse,contextlib,copy,cProfile,hashlib,json,math,os,pstats,statistics,subprocess,sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
ACTOR=281475032260659
SOURCE=ROOT/f'role_inventory_{ACTOR}.mall.json'
CODE=('native_purchase_store.py','identity_state.py','identity_crafting.py','identity_craft_catalog.py','identity_reset.py')


def sha(raw):return hashlib.sha256(raw).hexdigest()
def timed(fn):
    start=time.perf_counter_ns();value=fn()
    return value,(time.perf_counter_ns()-start)/1e6


def quantiles(values):
    ordered=sorted(values)
    return dict(n=len(values),min=ordered[0],median=statistics.median(ordered),p95=ordered[math.ceil(.95*len(ordered))-1],max=ordered[-1])


def worker(snapshot,scenario,first_kind):
    import native_purchase_store as module
    import identity_crafting,identity_craft_catalog
    from native_mall_catalog import MallCatalog
    data=json.loads(Path(snapshot).read_bytes())
    if scenario=='synthetic_no_learned_recipes':
        for row in data['identity']['craft']['skills'].values():row['recipes']=[]
    elif scenario!='actual_snapshot':raise ValueError('Unknown benchmark scenario')
    with tempfile.TemporaryDirectory(prefix='codex-store-worker-')as folder:
        target=Path(folder)/SOURCE.name
        raw=(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+'\n').encode('utf-8');target.write_bytes(raw)
        policies,catalog_ms=timed(lambda:MallCatalog().policies)
        class MeasuredStore(module.PurchaseStore):
            def _validate(self,state):
                start=time.perf_counter_ns()
                try:return super()._validate(state)
                finally:
                    duration=(time.perf_counter_ns()-start)/1e6
                    if self.record is None:
                        if self.load_validation_ms is None:self.load_validation_ms=duration
                    else:self.record['validate_ms']=duration
        def construct():
            store=object.__new__(MeasuredStore);store.record=None;store.load_validation_ms=None
            store.__init__(target,ACTOR,policies,wall_clock=lambda:data['saved_at'],mono_clock=lambda:1000)
            return store
        store,load_ms=timed(construct)
        active=None
        def measured(name,fn,*args,**kwargs):
            start=time.perf_counter_ns()
            try:return fn(*args,**kwargs)
            finally:
                if active is not None:active[name]=active.get(name,0)+(time.perf_counter_ns()-start)/1e6
        original_dumps=module.json.dumps
        def dumps(obj,*args,**kwargs):
            if type(obj)is dict and obj.get('schema')==module.SCHEMA:
                return measured('serialize_json_ms',original_dumps,obj,*args,**kwargs)
            return original_dumps(obj,*args,**kwargs)
        original_temp=module.tempfile.NamedTemporaryFile
        class TempFile:
            def __init__(self,*args,**kwargs):self.file=measured('temp_open_ms',original_temp,*args,**kwargs)
            def __enter__(self):self.file.__enter__();return self
            def __exit__(self,*args):return measured('close_ms',self.file.__exit__,*args)
            @property
            def name(self):return self.file.name
            def write(self,raw):
                if active is not None:active['written_bytes']=len(raw)
                return measured('write_ms',self.file.write,raw)
            def flush(self):return measured('flush_ms',self.file.flush)
            def fileno(self):return self.file.fileno()
        original_fsync=module.os.fsync;original_replace=module.legacy.atomic_replace
        def fsync(fd):return measured('fsync_ms',original_fsync,fd)
        def replace(a,b):return measured('atomic_replace_ms',original_replace,a,b)
        def commit(kind):
            nonlocal active
            clone_ms=0
            if kind=='no_change':proposed=store.state
            else:
                proposed,clone_ms=timed(lambda:copy.deepcopy(store.state))
                pair=proposed.powers[0];proposed.powers[0]=(max(0,pair[0]-1),pair[1])
            record=dict(clone_ms=clone_ms);active=record;store.record=record
            try:_,record['commit_total_ms']=timed(lambda:store._commit(proposed))
            finally:active=None;store.record=None
            excluded=('validate_ms','serialize_json_ms','temp_open_ms','write_ms','flush_ms','fsync_ms','close_ms','atomic_replace_ms')
            record['other_document_encode_overhead_ms']=record['commit_total_ms']-sum(record.get(k,0)for k in excluded)
            return record
        order=(first_kind,'powers_only'if first_kind=='no_change'else'no_change')
        def series():return {kind:[commit(kind)for _ in range(8)]for kind in order}
        with contextlib.ExitStack()as stack:
            stack.enter_context(patch.object(module.json,'dumps',dumps));stack.enter_context(patch.object(module.tempfile,'NamedTemporaryFile',TempFile))
            stack.enter_context(patch.object(module.os,'fsync',fsync));stack.enter_context(patch.object(module.legacy,'atomic_replace',replace))
            baseline=series()
        store.record=None
        profiler=cProfile.Profile()
        profiler.enable()
        for _ in range(3):store._commit(store.state)
        profiler.disable();stats=pstats.Stats(profiler)
        top=[]
        for (filename,line,name),(primitive,calls,self_time,cumulative,callers)in sorted(stats.stats.items(),key=lambda row:row[1][3],reverse=True)[:25]:
            top.append(dict(file=filename,line=line,function=name,calls=calls,primitive_calls=primitive,self_ms=self_time*1000,cumulative_ms=cumulative*1000))
        # 只在此子进程的临时 Store 比较标量元信息查询；公共 raw_recipe 深拷贝契约不改。
        original_validator=identity_crafting.validate_crafting
        class MetadataView:
            def __init__(self,catalog):self.catalog=catalog
            def recipe(self,rid):
                try:raw=self.catalog.data['recipes'][str(rid)]['raw']
                except KeyError:raise identity_craft_catalog.CraftCatalogError('unknown_original_recipe')
                if raw['enSkillType']not in self.catalog.enums:raise identity_craft_catalog.CraftCatalogError('unknown_original_skill_type')
                return dict(recipe_id=int(raw['nRecipeID']),skill_type=self.catalog.enums[raw['enSkillType']],required_skill_level=int(raw['nSkillLevel']))
            def recipe_skill_type(self,rid):return self.recipe(rid)['skill_type']
            def skill(self,*args):return self.catalog.skill(*args)
            def proficiency(self,*args):return self.catalog.proficiency(*args)
        def candidate(value,*,catalog_data=None):
            return original_validator(value,catalog_data=MetadataView(catalog_data or identity_craft_catalog.catalog()))
        craft=copy.deepcopy(store.state.identity['craft']);craft_before=copy.deepcopy(craft)
        equal=candidate(craft)==original_validator(craft)and craft==craft_before
        with contextlib.ExitStack()as stack:
            stack.enter_context(patch.object(identity_crafting,'validate_crafting',candidate))
            stack.enter_context(patch.object(module.json,'dumps',dumps));stack.enter_context(patch.object(module.tempfile,'NamedTemporaryFile',TempFile))
            stack.enter_context(patch.object(module.os,'fsync',fsync));stack.enter_context(patch.object(module.legacy,'atomic_replace',replace))
            optimized=series()
        def summary(series):
            return {kind:dict(first_for_kind=samples[0],hot={key:quantiles([row.get(key,0)for row in samples[1:]])for key in samples[0]if key!='written_bytes'},written_bytes=samples[-1]['written_bytes'])for kind,samples in series.items()}
        return dict(scenario=scenario,cold_first_commit_kind=first_kind,input_json_bytes=len(raw),learned_recipes=sum(len(r['recipes'])for r in data['identity']['craft']['skills'].values()),
            baseline_is_current_unpatched_production=True,temporary_directory_volume=Path(folder).drive,
            startup=dict(mall_catalog_ms=catalog_ms,store_load_ms=load_ms,first_load_validate_ms=store.load_validation_ms),
            baseline=summary(baseline),candidate_metadata_view=summary(optimized),candidate_output_equal_and_input_unchanged=equal,
            cprofile=dict(commits=3,total_instrumented_ms=stats.total_tt*1000,top_cumulative=top),
            store_write_target_is_temporary=True,real_store_write_attempts=0)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--worker');parser.add_argument('--scenario',default='actual_snapshot');parser.add_argument('--first-kind',default='no_change');parser.add_argument('--snapshot-source',default=str(SOURCE));parser.add_argument('--output',default='static/equipment_growth/PURCHASE_STORE_PROFILE_20261106.json')
    args=parser.parse_args()
    if args.worker:
        print(json.dumps(worker(args.worker,args.scenario,args.first_kind),ensure_ascii=False));return
    snapshot_source=Path(args.snapshot_source).resolve();before=snapshot_source.read_bytes();real_before=SOURCE.read_bytes();codes_before={p:sha((ROOT/p).read_bytes())for p in CODE}
    with tempfile.TemporaryDirectory(prefix='codex-store-readonly-snapshot-')as folder:
        snapshot=Path(folder)/'source_snapshot.json';snapshot.write_bytes(before);runs=[]
        for scenario,first_kind in (('actual_snapshot','no_change'),('actual_snapshot','powers_only'),('actual_snapshot','powers_only'),('synthetic_no_learned_recipes','powers_only')):
            process=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--worker',str(snapshot),'--scenario',scenario,'--first-kind',first_kind],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',check=True)
            runs.append(json.loads(process.stdout))
    after=SOURCE.read_bytes();codes_after={p:sha((ROOT/p).read_bytes())for p in CODE};doc=json.loads(before)
    result=dict(schema='purchase-store-readonly-snapshot-profile-v1',timestamp_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
        python=sys.version,real_source=str(SOURCE),snapshot_input=dict(path=str(snapshot_source),bytes=len(before),sha256=sha(before),unchanged=before==snapshot_source.read_bytes()),
        source_before=dict(bytes=len(real_before),sha256=sha(real_before),version=doc['version']),snapshot_matches_real_initial=before==real_before,
        source_after=dict(bytes=len(after),sha256=sha(after)),source_sha_unchanged=sha(real_before)==sha(after),production_code_unchanged=codes_before==codes_after,
        code_sha_before=codes_before,code_sha_after=codes_after,
        source_counts={k:len(doc.get(k,[]))for k in('items','equipped','xinfa_fragments','receipts','gm_history','cultivation_history','shenbing_history')},
        method=dict(actual='Fresh Python process per run;real snapshot cloned to TemporaryDirectory;all writes remain in that directory',
            cold='Only baseline[cold_first_commit_kind].first_for_kind is the first commit after mandatory Store construction;other kind is already warm. Constructor resource loads included separately;not OS-cold cache',
            hot='7 following commits;reported p95=max for n7',phases='Existing real _commit with wrappers timing validate/JSON/temp open/write/flush/fsync/close/atomic replace;no reliability path removed',
            profile='Three no-change commits after warmup;cProfile overhead is separate and must not be read as native latency',
            synthetic='Only synthetic control removes learned recipe IDs;all other saved data remains. Never written to the real file',
            candidate='Temporary per-process validator metadata view,not a production patch;all recipes still checked for original identity/skill/level metadata',
            clock='Fixed snapshot saved_at plus mono1000 keeps original cooldown semantics stable within temp cases'),runs=runs)
    output=(ROOT/args.output).resolve();output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(report=str(output),report_sha256=sha(output.read_bytes()),source_sha_unchanged=result['source_sha_unchanged'],production_code_unchanged=result['production_code_unchanged'],
        runs=[dict(scenario=r['scenario'],input_bytes=r['input_json_bytes'],recipes=r['learned_recipes'],load=r['startup'],baseline_hot_commit=r['baseline']['powers_only']['hot']['commit_total_ms'],candidate_hot_commit=r['candidate_metadata_view']['powers_only']['hot']['commit_total_ms'])for r in runs]),ensure_ascii=False))


if __name__=='__main__':main()
