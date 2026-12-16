"""普通执行缩锁相关既有回归；显式类名避免导入夹具重复执行。"""
from pathlib import Path
import hashlib,json,sys,time,unittest
CORE=Path(__file__).resolve().parents[3];sys.path.insert(0,str(CORE));HERE=Path(__file__).resolve().parent
NAMES=[
 'static.learning.test_fashion_youyu_transaction.YouyuTransactionTests',
 'static.learning.test_fashion_youyu_cast.YouyuCastTests',
 'static.learning.test_fashion_youyu_delivery.YouyuDeliveryTests',
 'static.learning.test_fashion_youyu_session.YouyuSessionTests',
 'static.learning.test_fashion_youyu_auto_session.YouyuAutoSessionTests',
 'static.learning.test_fashion_youyu_auto_session.YouyuPrivateAutoSessionTests',
 'static.learning.test_fashion_youyu_group_cleanup.YouyuGroupCleanupTests',
 'static.learning.test_fashion_youyu_peer_state.YouyuPeerStateTests',
 'static.skill_semantics.test_youyu_ordinary_execution_gate',
]
SOURCE=['fashion_youyu_transaction.py','fashion_youyu_cast.py','career_session.py','fashion_youyu_effects.py',
        'fashion_youyu_delivery.py','fashion_youyu_groups.py','fashion_youyu_group_cleanup.py',
        'static/skill_semantics/test_youyu_ordinary_execution_gate.py']
LABEL='regression'
if '--delta'in sys.argv:
    LABEL='final_delta'
    NAMES=[
        'static.learning.test_fashion_youyu_session.YouyuSessionTests',
        'static.learning.test_fashion_youyu_delivery.YouyuDeliveryTests',
        'static.learning.test_fashion_youyu_auto_session.YouyuAutoSessionTests',
        'static.learning.test_fashion_youyu_auto_session.YouyuPrivateAutoSessionTests',
        'static.skill_semantics.test_player_combat_session.PlayerCombatSessionTests',
        'static.skill_semantics.test_youyu_coordinator_concurrency',
        'static.skill_semantics.test_youyu_ordinary_delivery_race',
    ]
    SOURCE.extend(['static/skill_semantics/test_youyu_coordinator_concurrency.py',
        'static/skill_semantics/test_youyu_ordinary_delivery_race.py',
        'static/skill_semantics/test_player_combat_session.py',
        'native_player_combat_service.py','native_player_combat_transfer.py','native_player_combat_relation.py'])
def hashes():return {name:hashlib.sha256((CORE/name).read_bytes()).hexdigest()for name in SOURCE}
def flatten(suite):
    for test in suite:
        if isinstance(test,unittest.TestSuite):yield from flatten(test)
        else:yield test.id()
before=hashes();suite=unittest.defaultTestLoader.loadTestsFromNames(NAMES);ids=list(flatten(suite));start=time.perf_counter()
with (HERE/(LABEL+'.log')).open('w',encoding='utf8')as log:result=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
after=hashes();report=dict(names=NAMES,test_ids=ids,executions=result.testsRun,seconds=time.perf_counter()-start,
    success=result.wasSuccessful(),failures=[(t.id(),e)for t,e in result.failures],errors=[(t.id(),e)for t,e in result.errors],
    skipped=result.skipped,source_before=before,source_after=after,changed_sources=[n for n in before if before[n]!=after[n]])
(HERE/(LABEL+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(json.dumps({k:report[k]for k in('executions','seconds','success','changed_sources')},ensure_ascii=False))
raise SystemExit(0 if result.wasSuccessful()else 1)
