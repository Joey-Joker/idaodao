"""Cold real-owner principal-root audit, never starts or reads a client."""
from pathlib import Path
import copy,json,sys,traceback,time,math
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as fixture
from native_career_entry_resources import catalog,DEDICATED


def run(careers=range(14)):
    profiles=fixture.load_profiles(130);fixture.fixture.RuntimeTests.setUpClass()
    original,_=catalog();rows=[]
    for career in careers:
        profile=copy.deepcopy(profiles[career]);profile['_description_semantics_enabled']=True
        for principal in original[career]['principal_skills']:
            root=principal['skill_id']
            if root not in profile['skills']or principal.get('passive_symbol'):continue
            source=next(r for r in profile['resources']['rows']if r['id']==root)
            if(source['words'][15]>>16)&255:continue
            case=None;row=dict(career=career,root=root,name=principal['name'])
            try:
                case=fixture.RouteCase(profile)
                # The original fixture places the player100cm east of the
                # boss. Its default direction0 faces away from every front
                # rectangle;use the actual selected-hostile direction here.
                from static.world_mobs.test_world_mob_runtime import request
                raw=request(root,510,case.r.boss['actor'],direction=math.pi)
                pre=case.r.preflight(0x172,raw)
                result=pre if pre is not None else case.r.accepted(case.skills.handle_request(0x172,raw)or[])
                case.inputs.append(dict(spell=root,flow=510,typed172=raw.hex()));case.outputs.extend(result)
                row['scenario']=dict(owner='actual isolated original private runtime',facing_radians=math.pi,
                    live_client=False,all_preconditions_prepared=False)
                entry=case.skills.entry_skills
                last=(case.skills.wudu_advanced.last_result if career==5 and root in DEDICATED
                      else case.skills.gaibang_xp.last_result if career==3 and root==13400001 else entry.last_result)
                row['accepted']=copy.deepcopy(last or{})
                pending=entry.pending
                if pending and pending['plan']['spell']==root:
                    from native_career_phase_sources import catalog as source_catalog
                    row['planned_stages']=[dict(skill=s['skill'],leaves=list(source_catalog(entry,s['row'])[1]))for s in pending['plan']['stages']]
                if row['accepted'].get('accepted'):
                    case.drain();row['state']='routed'
                else:row['state']='rejected'
                row['phases']=[v for k,v in case.events if k=='career_description_phase_committed']
                row['rejects']=[v for k,v in case.events if k.endswith('rejected')]
                row['actual_primary_hits']=[v for k,v in case.events if k=='dungeon_player_hit']
                row['positive_primary_hit_count']=sum(v.get('damage',0)>0 for v in row['actual_primary_hits'])
                row['unexecuted']=[a for k,v in case.events if k in('career_description_phase_committed','career_description_cast_committed')for a in v.get('unexecuted',())]
            except Exception as error:
                row.update(state='exception',exception=type(error).__name__+': '+str(error),traceback=traceback.format_exc())
            finally:
                if case:case.close()
            rows.append(row)
        print('career',career,'roots',len([r for r in rows if r['career']==career]),flush=True)
    return dict(schema='cold-real-owner-description-runtime-audit-v1',client_started=False,
        gameplay_completed=False,scope='principal active roots under grounded solo private fixture; admission failures retained',
        rows=rows,counts={key:sum(r['state']==key for r in rows)for key in('routed','rejected','exception','dedicated_owner_pending')})

if __name__=='__main__':
    careers=[int(v)for v in sys.argv[1:]]or list(range(14));result=run(careers)
    path=Path(__file__).with_name('description_runtime_audit_'+('-'.join(map(str,careers)))+'.json')
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(result['counts']);print(path)
