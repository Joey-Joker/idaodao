"""当前完整会话分发的三面饰交易闭环，仅写系统临时角色。"""
from pathlib import Path
from unittest.mock import patch
import hashlib,json,struct,sys,tempfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'static'))
import native_inventory_store as io
import test_career_session_integration as fixture
from native_role_store import save_roles
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion


def run():
    names=['verify_mall_nonrepeat_current_session.py','career_session.py','native_force_entities.py',
        'static/calendar/resources_force_ordinary_catalog.json','literal_skill_books.py',
        'gift_nonrepeat_rules.py','gift_catalog.py','native_mall.py','native_gifts.py','native_fashion.py',
        'static/test_career_session_integration.py']
    hashes={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest()for n in names}
    writer=io.atomic_replace;targets=set()
    def guard(source,target):
        destination=Path(target).resolve()
        assert destination.is_relative_to(Path(tempfile.gettempdir()).resolve()),str(destination)
        targets.add(str(destination));return writer(source,target)
    with patch.object(io,'atomic_replace',side_effect=guard):
        case=fixture.CareerSessionTests();case.setUp()
        try:
            role=dict(case.session.roles.roles[0],career=5,level=130)
            save_roles(case.root/'offline_roles.json',[role])
            session=case.fresh();case.login(session);case.select(session,role)
            mall=session.active[2];now=[100.];session.gifts.clock=lambda:now[0];session.gifts.randbelow=lambda n:0
            def packet(mid,body,tick):return struct.pack('>IIIIQI',28+len(body),mid,0,tick,role['actor_id'],mid)+body
            def code(replies,mid,offset):
                return int.from_bytes(next(p for p in replies if int.from_bytes(p[4:8],'big')==mid)[offset:offset+4],'big',signed=True)
            before=dict(mall.store.state.wallets)
            buy=packet(0x3a6b,struct.pack('>BiiiiB',0,1,9829,3,17400,1)+bytes(5)+struct.pack('>ii',-1,0),1)
            assert code(session.handle_request(0x3a6b,buy),0x3a6c,12)==0
            assert mall.store.state.wallets=={**before,'bound_points':before['bound_points']-17400}
            saved=mall.store.path.read_bytes();assert code(session.handle_request(0x3a6b,buy),0x3a6c,12)==0
            assert mall.store.path.read_bytes()==saved
            for index,tid in enumerate((8105238,8105239,8105240),1):
                now[0]+=1;box=next(i for i in mall.store.state.items if i.template_id==2220409)
                opening=packet(0x3e80,struct.pack('>BBHBIHHHi',3,2,box.position,0,0,1,0,0,77),10+index)
                assert code(session.handle_request(0x3e80,opening),0x3e81,13)==0
                saved=mall.store.path.read_bytes();assert code(session.handle_request(0x3e80,opening),0x3e81,13)==0
                assert mall.store.path.read_bytes()==saved
                item=next(i for i in mall.store.state.items if i.template_id==tid)
                collecting=packet(0x48a,struct.pack('>BBHi',1,2,item.position,77),20+index)
                assert code(session.handle_request(0x48a,collecting),0x48b,12)==0
            assert all(mall.store.state.fashion_owned[f]==0 for f in(1167,1197,1203))
            ids=[0]*35;ids[1]=1167
            assert code(session.handle_request(0x48a,packet(0x48a,b'\2\1'+build_set_wire(ids,name='听情')+struct.pack('>i',77),30)),0x48b,12)==0
            assert code(session.handle_request(0x48a,packet(0x48a,b'\3\1'+bytes(4),31)),0x48b,12)==0
            assert project_role_fashion(mall.store.state)['equipment'][17]==8105238
            fresh=case.fresh();case.login(fresh);case.select(fresh,role)
            assert project_role_fashion(fresh.active[2].store.state)['equipment'][17]==8105238
        finally:case.tearDown()
    assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h for n,h in hashes.items())
    report=dict(schema='mall-nonrepeat-current-session-smoke-v1',source_hashes=hashes,
        real_role_written=False,game_window_verified=False,product=9829,source_item=2220409,
        verified='当前完整CareerSession分发：买3盒扣17400绑定点券→三面饰不重复开出→逐一收藏→选中套装→原Avatar17投影→新会话重载；购买和开箱同请求重放不重复扣款或发奖。',
        inventory_write_scope=dict(enforced_system_temp=True,checked_argument='atomic_replace(source,target): target',destinations=sorted(targets)))
    (ROOT/'static/mall/nonrepeat_current_session_smoke_20261112.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(passed=True,final_temp_destinations=len(targets))))


if __name__=='__main__':run()
