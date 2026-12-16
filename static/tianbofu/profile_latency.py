"""只在临时角色初始化完成后测量12怪战斗，不连接游戏进程。"""
import cProfile,collections,copy,json,pickle,pstats,shutil,struct,sys,time
from pathlib import Path
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static')]
import test_all_dungeon_session_integration as fixture
from static.dungeons.test_dungeon_runtime import request

if '--prior-build' in sys.argv:
    import inspect,textwrap,native_entry_skills as entries,native_career_action_owner as actions
    import native_zhenwu_guixuan_gather as gather
    import native_career_area_owner as area,native_career_target_motion as target_motion
    source=(CORE/'native_entry_skills.py').read_text('utf8')
    begin=source.index('    def row(self,sid):');end=source.index('    def stage_row(',begin)
    row=source[begin:end];start=row.index('        profile_key=');finish=row.index('        out=copy.deepcopy(self.rows[sid])')
    row=row[:start]+row[finish:]
    start=row.index('        out=project_effective_row(self.profile,out)')
    row=row[:start]+'        return project_effective_row(self.profile,out)'+chr(10)
    ns=dict(entries.__dict__);exec(compile(textwrap.dedent(row),entries.__file__,'exec'),ns);entries.EntrySkills.row=ns['row']
    source=(CORE/'native_career_action_owner.py').read_text('utf8')
    source=source.replace('p.after_world_state,p.expected_external_world_state,p.private_nodes,p.quotes)','p.after_world_state,p.expected_external_world_state)')
    source=source.replace('packets=tuple(b.hex()for b in p.packets),deferred=p.unexecuted_deferred,','private_nodes=p.private_nodes,quotes=p.quotes,packets=tuple(b.hex()for b in p.packets),deferred=p.unexecuted_deferred,')
    ns=dict(actions.__dict__);exec(compile(source,actions.__file__,'exec'),ns);actions._fingerprint=ns['_fingerprint']
    source=inspect.getsource(area._payload)
    source=source[:source.index('    targets=')]+source[source.index('    return _hash'): ]
    source=source.replace('targets=targets_sha256','targets=[(t.actor,t.generation,t.before,t.physical,t.wire)for t in p.targets]')
    ns=dict(area.__dict__);exec(compile(source,area.__file__,'exec'),ns);area._payload=ns['_payload']
    for name in('_effect_signature','_job_hash','_payload'):
        source=inspect.getsource(getattr(target_motion,name)).replace('_snapshot_hash(', '_hash(')
        source=source.replace('before_store=j.before_store','before_store=_store(j.before_store)').replace('store_base=j.store_base','store_base=_store(j.store_base)')
        source=source.replace('store=p.after_store_state','store=_store(p.after_store_state)')
        ns=dict(target_motion.__dict__);exec(compile(source,target_motion.__file__,'exec'),ns);setattr(target_motion,name,ns[name])
    capture=gather.capture;center=gather.center
    gather.capture=lambda p,primary,**kw:capture(p,primary)
    gather.center=lambda authority,action,**kw:center(authority,action)
    from native_career_target_registry import selected
    import native_career_owner_facts as owner_facts,native_career_mechanic_facts as mechanic_facts,native_career_target_conditions as conditions
    for target_module in(owner_facts,mechanic_facts,conditions):target_module.selected=lambda *a,**kw:selected(*a,snapshot=True)

if '--baseline' in sys.argv:
    import native_career_primary_batch as primary,native_career_sequence_hits as hits
    import native_career_owner_facts as facts,tianbofu_dungeon as tower
    source=(CORE/'native_career_primary_batch.py').read_text('utf8')
    source=source.replace("if private_caster is None:private_caster=source_caster(e,owner._player(context['position']),row)[0]"+chr(10)+'                caster=private_caster',
        "caster=owner._player(context['position'])")
    source=source.replace('if not private:caster,leaves,_=source_caster(e,caster,row)','caster,leaves,_=source_caster(e,caster,row)')
    ns=dict(primary.__dict__);exec(compile(source,primary.__file__,'exec'),ns)
    ns['Batch']=primary.Batch;primary.quote=ns['quote']
    source=(CORE/'native_career_sequence_hits.py').read_text('utf8')
    begin=source.index('    # 同一原始序列');end=source.index('    ordinal=',begin)
    source=source[:begin]+"    expected=tuple(i for i,s in enumerate(stages,1)if can_damage(e,s['row']))"+chr(10)+source[end:]
    ns=dict(hits.__dict__);exec(compile(source,hits.__file__,'exec'),ns);hits.record=ns['record']
    real_within=facts.within
    facts.within=lambda *a,**kw:real_within(*a,**dict(kw,snapshot=True))
    tower.perf_counter=lambda:0.

base=fixture.AllDungeonSessionIntegrationTests()
try:
    base.setUp();c=base.c
    role=dict(base.role,career=0)
    if '--real-role' in sys.argv:
        role=next(r for r in json.loads((CORE/'offline_roles.json').read_text('utf8'))['roles']if r['actor_id']==281475032260660)
        filename='role_inventory_'+str(role['actor_id'])+'.mall.json'
        shutil.copyfile(CORE/filename,base.f.root/filename)
    c.activate(role,base.f.uid);base.role=c.role
    print('profile_bytes',sorted(((k,len(pickle.dumps(v,5)))for k,v in c.profile.items()),key=lambda x:-x[1])[:8],flush=True)
    base.loaded(c.travel.location['map_id'])
    entry=c.active[0].entry_skills;clock=[100.]
    entry.clock=c.dungeon.clock=lambda:clock[0]
    base.terrain.clock=lambda:clock[0]
    round_id=3 if '--real-role' in sys.argv else 1
    c.handle_request(0x7fe9,base.req(0x7fe9,struct.pack('>iQii',0,0,round_id,0)))
    base.loaded(750000);base.sample(240500,106888,750000)
    c.dungeon.poll_replies();c.dungeon.poll_replies()
    if c.shadow and not c.shadow.created:c.shadow.initialize([240500,106888,500,0])
    nodes=list(c.dungeon.dungeon_units.values())
    for n in nodes:
        n['physical']=(240600,106888,1000,0);n['wire']=(240600,106888,500,0)
        n['step']=None;n['next_attack']=101.;n['aggro']=True
    def measure(name,action):
        base.sample(240500,106888,750000)
        prof=cProfile.Profile();started=time.perf_counter();cpu_started=time.thread_time()
        if '--plain' not in sys.argv:prof.enable()
        packets=action()
        prof.disable();elapsed=time.perf_counter()-started;cpu_elapsed=time.thread_time()-cpu_started
        if '--plain' not in sys.argv:prof.dump_stats(str(Path(__file__).with_name(name+'.pstats')))
        print(json.dumps(dict(name=name,seconds=elapsed,cpu_seconds=cpu_elapsed,packets=len(packets),hp=c.dungeon.store.state.powers[0],events=dict(collections.Counter(a[0]for a,k in base.events))),ensure_ascii=False),flush=True)
        if '--plain' not in sys.argv:pstats.Stats(prof).strip_dirs().sort_stats('cumulative').print_stats(18)
        errors=[dict(kind=a[0],**k)for a,k in base.events if a[0]=='career_description_phase_exception']
        if errors:raise AssertionError(errors)
        return packets
    clock[0]=102.
    measure('latency_ai',c.dungeon.poll_replies)
    if '--plain' in sys.argv:
        while any(n['next_attack']<=clock[0]for n in nodes):measure('latency_ai_resume',c.dungeon.poll_replies)
    measure('latency_cast',lambda:c.handle_request(0x172,request(18112101,77,nodes[0]['actor'],actor=c.role['actor_id'])))
    print('cast',entry.last_result,flush=True)
    for i in range(8):
        if entry.pending is None:break
        clock[0]=entry.pending['next_at']+.01
        if '--real-role' in sys.argv:
            from native_career_target_runtime import tick
            tick(c.dungeon,entry)
        measure('latency_phase'+str(i),lambda:c.accepted_combat(c.active[0].poll_replies()))
finally:base.doCleanups()
