"""Read-only retained resource/frontend gate audit for Zhiliao1301 12->13.

No process inspection, UI input, network packet, production/save edit or fee
transaction. Native anchors are retained unpacked code, not live observations.
"""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE/'static'))
import current_listen_static as native

def source(path):
    raw=(CORE/path).read_bytes()
    return dict(path=path,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def code(start,end,claim):
    raw=native.rd(start,end-start)
    if len(raw)!=end-start:raise ValueError('Retained UI code span unavailable')
    return dict(start=hex(start),end=hex(end),raw_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest(),claim=claim,
        instructions=[dict(va=hex(i.address),raw_hex=i.bytes.hex(),mnemonic=i.mnemonic,operands=i.op_str)
                      for i in native.MD.disasm(raw,start)])

def build():
    catalog=json.loads((HERE/'catalog.json').read_text(encoding='utf8'))
    rows=catalog['tables']['ZhiliaoLevelPttTable'];rows=rows.values()if isinstance(rows,dict)else rows
    levels={r['m_nZhiliaoLevelId']:r for r in rows}
    target=levels[130113];prior=levels[130112]
    if(target['m_nZhiliaoId'],target['m_nZhiliaoLevel'],target['m_nMoney2Cost'],target['m_nCostItemNumArray'])!=(1301,13,34000000,[14,5400]):
        raise ValueError('Exact reported Peacock Zhiliao transition changed')
    raw=(CORE/'offline_sessions/a54e965d470840f1848b279d865fed46.server.jsonl').read_bytes()
    records=[]
    for line in raw.splitlines():
        try:records.append(json.loads(line))
        except json.JSONDecodeError:continue
    requests=[]
    for index,row in enumerate(records):
        if row.get('kind')!='request'or row.get('mid')!=0x76c7:continue
        wire=bytes.fromhex(row['hex'])
        if len(wire)>=32 and int.from_bytes(wire[28:32],'big')==1301:
            requests.append(dict(record=index+1,time=row.get('time')))
    commits=[r for r in records if r.get('kind')=='shenbing_committed'
        and r.get('command',{})==dict(action='levelup_zhiliao',value=1301)]
    rejects=[r for r in records if r.get('kind')=='shenbing_rejected']
    sources=[source(p)for p in(
        'static/shenbing/catalog.json',
        'static/shenbing/Data.Table.Shenbing.ZhiliaoLevelPttTable0_28701957.xml',
        'static/shenbing/growth_open_428553322.xml',
        'static/shenbing/advanced_ui_dump.txt','static/shenbing/zhiliao_gate_ui.txt',
        'static/shenbing/SHENBING_STATE_GATE_AUDIT.txt',
        'static/dungeons/event_chain/common_logic/Common_26130369.lua')]
    return dict(schema='retained-peacock-zhiliao-12-to13-frontend-audit-v1',read_only=True,
        source_type='retained original native code/resources plus bounded saved log prefix; not REA Evidence',
        target=dict(shenbing_id=13,zhiliao_id=1301,current_level=12,target_level=13,level_row_id=130113),
        reported_current_user_symptom='请稍后再点击；本次点击没有观察到76C7',
        original_lua=dict(path='static/dungeons/event_chain/common_logic/Common_26130369.lua',
            module='Logic.GamePlay.ShenBingJiaZi',GetZhiliaoLvDelaySeconds=2,GetChapterLvDelaySeconds=2,
            limitation='Configuration establishes two-second UI delays, not the Flash timer implementation or a new level13 prerequisite.'),
        prior_resource=prior,target_resource=target,sources=sources,
        binary=dict(exe_path=str(native.EXE_PATH),exe_sha256=hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            retained_dump_path=str(native.DUMP_PATH),retained_dump_sha256=hashlib.sha256(native.DUMP).hexdigest()),
        anchors=[
            code(0x2fdd5bb,0x2fdd71d,'ZhiliaoLvUp callback: exact2 UI arguments, current+1; only targets>16 check parent zhuhun; ordinary gate then76C7.'),
            code(0x2c8f68f,0x2c8f6b1,'Positive Money2Cost compared against sum of two64-bit balances with unsigned JAE.'),
            code(0x2c93786,0x2c937e8,'bCanZhiliaoLv: child exists, level<16, ready-at absent/expired, then resource gate.'),
            code(0x2c8c5be,0x2c8c639,'bCanLvUp also checks actor against GrowthOpen13; then same child/cooldown/resource gate.'),
            code(0x2c8c324,0x2c8c383,'Snapshot imports child level and ready-at, then derives chapter=(level+4)//4 and inner remainder(0->4).'),
            code(0x2677810,0x26778d3,'Material gate sums count across exact slot intervals, rather than requiring one stack.'),
            code(0x2c96930,0x2c96975,'C8 success consumer writes child ready-at only, with no Flash waiting-latch callback.'),
            code(0x2c969c6,0x2c96a66,'C9 rebuilds manager; direct Flash refresh unless ZhuHun animation state+118 is nonzero, in which case sets deferred flag+110.'),
            code(0x2fdd8f0,0x2fdd95b,'Panel frame update accumulates supplied dt and later refreshes deferred dirty state when animation+118 is zero.'),
            code(0x2fdcac3,0x2fdcafD,'OnZhuHunBtnClick sets animation-state+118 before76CC; this is not proof of the ordinary two-second upgrade latch.'),
            code(0x2fdcb02,0x2fdcbcA,'OnZhuHunAnimCallback advances the animation-specific+118 state.'),
            code(0x2fdda03,0x2fdda47,'Original show=true path calls Flash setData and native panel initialization; reopening can rebuild data, but timer/latch reset is not proved.')],
        bounded_log=dict(path='offline_sessions/a54e965d470840f1848b279d865fed46.server.jsonl',prefix_bytes=len(raw),
            prefix_sha256=hashlib.sha256(raw).hexdigest(),records=len(records),zhiliao1301_request_count=len(requests),
            last_request=requests[-1]if requests else None,
            committed_levels=[r['source']['row_id']%100 for r in commits],shenbing_rejected_count=len(rejects),
            limitation='Only this saved prefix was examined; later append or user clicks are outside the observation.'),
        conclusions=[
            'Transition1301 level12->13 has no additional chapter-order or parent-zhuhun gate in the recovered native callback.',
            'Original row130113 has actor79, cooldown0, empty achievement/quest/event/plot arrays, no reward/deco, material14/5400 and34M Money2Cost.',
            'The recovered native Money2 gate uses unsigned64-bit aggregate balances; a signed32 overflow explanation is contradicted by this path.',
            'ActorBag predicate scans absolute0x33..0x32E and0x367..0x36E; counts accumulate across stacks in signed32. Reported normal-bag positions8/11/15/40 fit the ordinary mapping and totals81597 are far below signed32.',
            'bCanLvUp/bCanZhiliaoLv additionally depend on actual client child row, ready-at and current global actor/GrowthOpen data; those client cache values were not read.',
            'Original Lua module provides GetZhiliaoLvDelaySeconds=2 and GetChapterLvDelaySeconds=2; it adds no fourth-chapter gate.',
            'C8 success writes ready-at only. C9 explicitly refreshes the Flash panel or defers refresh during the separate ZhuHun animation state. Repeated C8 is not a proved ordinary waiting-lock reset.',
            'The recovered panel upgrade handler is Flash/C++ string dispatch ZhiliaoLvUp; extracted Lua supplies configuration/tips, not the unrecovered Flash waiting-latch implementation.',
            'Original show=true invokes setData. Closing/reopening is therefore a data rebuild path; its ability to clear the particular waiting latch remains unproved.'],
        unknowns=[
            'Actual selected UI ID/argument count, Flash lock-break/disabled state and current computed bCanLvUp were not observed.',
            'The original Flash code emitting 请稍后再点击 and its timer/clock source were not recovered. UI delay2s and native ready-at0 are separate evidence.',
            'Current native cache balance, item count, ready-at and level were not sampled; saved values alone cannot prove current client cache equality.',
            'No current original panel SWF/ActionScript implementation was recovered, so hidden frontend-only state cannot be excluded.',
            'No C7 for this specific new click proves an upstream problem, but does not alone distinguish disabled UI, callback not invoked, stale cache or a native gate failure.'])

def main():
    report=build();path=HERE/'PEACOCK_CHAPTER4_UI_AUDIT_20261102.json'
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    text=['孔雀翎质料1301：12→13只读前端审计（2026-11-02）',
          '对象是质料1301第四章，非神兵13升14。没有操作游戏、进程、UI、报文或存档。','',
          *report['conclusions'],'','有限未知：',*report['unknowns']]
    (HERE/'PEACOCK_CHAPTER4_UI_AUDIT_20261102.txt').write_text('\n'.join(text)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        target=report['target'],log=report['bounded_log']),ensure_ascii=False))

if __name__=='__main__':main()
