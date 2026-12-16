"""拆分实际owner线程主击提交与受方报价耗时；保留cProfile原始证据。"""
from pathlib import Path
import cProfile,hashlib,io,json,pstats,sys,time
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
OUT=Path(__file__).resolve().parent
from static.skill_semantics import test_player_combat_session as fixture


def main():
    path=OUT/'profile.json'
    if path.exists():raise FileExistsError('保留已有profile')
    def sources():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('*.py')}
    before=sources();roles=lambda:{p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    role_before=roles();x=fixture.PlayerCombatSessionTests();x.setUp();rows=[]
    try:
        x.duel();x.cast()
        for label,owner in (('source_submit',x.a),('target_receive',x.b),('source_settle',x.a)):
            def measured():
                profiler=cProfile.Profile();start=time.perf_counter_ns();profiler.enable()
                packets=list(owner.c.iter_replies())
                profiler.disable();elapsed=(time.perf_counter_ns()-start)/1e6
                profiler.dump_stats(str(OUT/(label+'.prof')))
                stream=io.StringIO();pstats.Stats(profiler,stream=stream).sort_stats('cumulative').print_stats(25)
                rows.append(dict(label=label,milliseconds=elapsed,packets=len(packets),stats=stream.getvalue()))
                return packets
            for packet in owner.call(measured):owner.send(packet)
        jobs=list(x.service.transfers.jobs.values())
        if len(jobs)!=1 or jobs[0].status!='settled':raise AssertionError([(j.status,j.error)for j in jobs])
    finally:x.doCleanups()
    after=sources();data=dict(samples=rows,changed_sources=[p for p in before if before[p]!=after[p]],
        source_before=before,source_after=after,real_character_unchanged=role_before==roles(),
        scope='单次实际双Coordinator原和光；owner线程cProfile含开销与并行CPU干扰，仅定位成本，非客户端计时')
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(samples=[dict(label=r['label'],milliseconds=r['milliseconds'],packets=r['packets'])for r in rows],changed_sources=data['changed_sources'],real_character_unchanged=data['real_character_unchanged']),ensure_ascii=False))


if __name__=='__main__':main()
