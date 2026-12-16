"""临时双Coordinator的输入、根START与实际DEFAULT分段观察；非客户端延迟。"""
from pathlib import Path
from unittest.mock import patch
import hashlib,json,sys,time
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT))
OUT=Path(__file__).resolve().parent
from static.skill_semantics import test_player_combat_session as fixture
from static.world_mobs.test_world_mob_runtime import request
import native_career_tick_owner as tick


def main():
    target=OUT/'observed.json'
    if target.exists():raise FileExistsError('保留已有测量')
    def sources():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('*.py')}
    def roles():return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
    before=sources();role_before=roles();rows=[]
    for skill,selected in ((18110001,False),(18108001,True)):
        x=fixture.PlayerCombatSessionTests();x.setUp()
        try:
            if selected:x.duel()
            ticks=[];sent=[];start=None;send=fixture.LocalServer._send_response;poll=tick.poll
            def measured_tick(entry):
                at=time.perf_counter_ns()
                result=poll(entry)
                ticks.append(dict(actor=entry.actor,offset_ms=(at-start)/1e6,elapsed_ms=(time.perf_counter_ns()-at)/1e6,packets=len(result)))
                return result
            def measured_send(server,connection,response,session=None,reader=None):
                at=time.perf_counter_ns();result=send(server,connection,response,session,reader)
                mid=int.from_bytes(response[4:8],'big')
                row=dict(mid=mid,offset_ms=(at-start)/1e6,elapsed_ms=(time.perf_counter_ns()-at)/1e6,length=len(response),sha256=hashlib.sha256(response).hexdigest())
                if mid==0x15f:
                    row.update(skill=int.from_bytes(response[12:16],'big'),routine=int.from_bytes(response[35+8*response[32]:37+8*response[32]],'big'))
                sent.append(row);return result
            raw=request(skill,600,x.b.role['actor_id']if selected else 0,actor=x.a.role['actor_id'],direction=0.)
            with patch.object(tick,'poll',measured_tick),patch.object(fixture.LocalServer,'_send_response',measured_send):
                start=time.perf_counter_ns();x.a.dispatch(raw);dispatched=(time.perf_counter_ns()-start)/1e6
                x.flush(3);duration=(time.perf_counter_ns()-start)/1e6
            accepted=x.a.call(lambda:x.a.c.world_mobs.casts[(skill,600)]['charged'])
            jobs=list(x.service.transfers.jobs.values())
            default=x.a.call(lambda:any(p.get('done')and p['kind']=='default'for p in x.a.e.issued.values()))
            if not accepted or not default:raise AssertionError((skill,accepted,default,x.a.events[-6:]))
            rows.append(dict(skill=skill,dispatch_ms=dispatched,complete_observation_ms=duration,
                sent=sent,career_ticks=ticks,charged=accepted,default_settled=default,
                player_jobs=[dict(status=j.status,target_committed=j.target_committed,hit=j.ack.value['hit'])for j in jobs]))
        finally:x.doCleanups()
    after=sources();role_after=roles()
    report=dict(samples=rows,source_before=before,source_after=after,changed_sources=[p for p in before if before[p]!=after[p]],
        real_character_unchanged=role_before==role_after,role_before=role_before,role_after=role_after,
        client_validated=False,repeatability='每技能仅一次当前路径观察；同时另有关联回归运行，有CPU干扰，不作性能改善结论',
        scope='真实Coordinator/ReplaySession/双socket/临时Store；输入由夹具投递owner线程，非LocalServer recv，不含物理按键/渲染。packet offset含夹具收包、调度与实际业务；用于区分根START和DEFAULT，不当纯服务端耗时。')
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(samples=[dict(skill=r['skill'],dispatch_ms=r['dispatch_ms'],actions=[p for p in r['sent']if p['mid']==0x15f],career_ticks=r['career_ticks'])for r in rows],changed_sources=report['changed_sources'],real_character_unchanged=report['real_character_unchanged']),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
