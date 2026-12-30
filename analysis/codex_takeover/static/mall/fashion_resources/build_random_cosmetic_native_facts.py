"""摸牌/蜜桃固定QS闭包及随机原语的证据边界；无进程访问。"""
from pathlib import Path
import hashlib,json,sys

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static')]
import current_listen_static as s
import literal_skill_books as books


def main():
    sources={}
    def read(path):
        raw=path.read_bytes();sources[str(path)]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest());return raw
    for p in [Path(__file__),Path(s.__file__),books.CAPTURE,books.BUFF_CAPTURE,books.CATEGORY_CAPTURE,
        books.TEMP_SKILL_CAPTURE,books.TEMP_BUFF_CAPTURE,books.TEMP_CATEGORY_CAPTURE]:read(p)
    m=books.material();buffs=books.buff_material()
    skill_ids=[20201388,20201389,20201390,20201391,20201409,20201410]
    buff_ids=[*range(401595,401612),401635,401636,*range(401655,401661)]
    raw_skills={str(k):m['rows'][k]for k in skill_ids};raw_buffs={str(k):buffs[k]for k in buff_ids}
    random=[]
    for sid in [20201389,20201390,20201391,20201409]:
        frames=m['rows'][sid]['functions']['LogicFunc']['frames'];head=frames[0]
        assert [v['operation_name']for v in head['conditions']]==['RandomResultGen']
        assert [v['operation_name']for v in head['operations']]==['Noop']
        assert not head['operations'][0]['arguments']
        maximum=int(head['conditions'][0]['arguments'][0]['value']);ranges=[]
        for fr in frames[1:]:
            assert [v['operation_name']for v in fr['conditions']]==['RandomResultInRange']
            assert [v['operation_name']for v in fr['operations']]==['AddBuff']
            ranges.append(dict(literals=[a['value']for a in fr['conditions'][0]['arguments']],buff=int(fr['operations'][0]['arguments'][2]['value']),duration_literal=fr['operations'][0]['arguments'][3]['value']))
        random.append(dict(skill=sid,gen_literal=maximum,gen_frames=1,noop_frames=1,ranges=ranges,
            negation_or_else_tokens=[],conditional_counts=len(frames),
            local_closed_integer_match_counts=[sum(int(r['literals'][0])<=v<=int(r['literals'][1])for v in range(maximum+1))for r in ranges]))
    # Bounded negative searches of the supplied native files, not a runtime registry claim.
    names=['RandomResultGen','RandomResultInRange','Noop'];namespaces=[]
    for path in [s.EXE_PATH,CORE.parents[1]/'XVersion/WuXia_Client_dx12Base.dll']:
        raw=read(path);observations={}
        for name in names:
            observations[name]={enc:raw.find(name.encode(enc))for enc in ['ascii','utf-16-le','utf-16-be']}
        namespaces.append(dict(path=str(path),searches=observations))
    namespaces.append(dict(path=str(s.DUMP_PATH),searches={n:s.DUMP.find(n.encode())for n in names}))
    ranges=[('Ordered expression frames/shared context',0x1b1e320,0x193),
        ('Condition callback lookup/default byte',0x1b1e530,0x1e9),
        ('Action callback lookup/unhandled continuation',0x1b1e7e0,0x2cf),
        ('Advance original frame index',0x209eac0,0x111)]
    guards=[];asm=[]
    for label,va,size in ranges:
        raw=s.rd(va,size);guards.append(dict(label=label,va=hex(va),size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),raw_hex=raw.hex()))
        asm.append('\n'+label+' '+hex(va))
        asm.extend(f'{i.address:08x} {i.bytes.hex():28} {i.mnemonic:8} {i.op_str}'for i in s.MD.disasm(raw,va))
    producer=[]
    for kind,rows in [('skill',m['rows']),('buff',buffs)]:
        for sid,row in rows.items():
            for fn,f in row['functions'].items():
                for fr in f['frames']:
                    for op in fr['operations']:
                        v=[a['value']for a in op['arguments']]
                        if op['operation_name']=='AddBuff'and len(v)>2 and v[2]=='401635':producer.append(dict(kind=kind,id=sid,function=fn,operation=op))
    assert not producer and 20201398 not in m['rows']
    result=dict(schema='random-cosmetic-fixed-native-facts-v1',method='Existing fixed raw captures and supplied static binaries only; no RPM/native invocation, process writes, client control or production edits',sources=sources,
        raw_books={str(k):m['books'][k]for k in [2020116,2020121]},raw_skills=raw_skills,raw_buffs=raw_buffs,random_graphs=random,
        native_name_searches=namespaces,guards=guards,
        known_framework=['1B1E320 resets the expression frame cursor, passes the same event-context pointer to each condition/action call, then209EAC0 advances the frame index. Frames are ordered and are not an automatic first-match/else-if selection.',
            'Each fixed random Logic graph has exactly one RandomResultGen condition in its first frame and a zero-argument Noop action; remaining frames contain only RandomResultInRange conditions and AddBuff actions. No range frame asks for a new generation.',
            '1B1E690..6B5 falls back to the BYTE at conditionCell+0C if no callback is registered. The captured random conditions have byte+0C=1; full word12 can contain unrelated upper bytes. This fallback neither generates randomness nor proves range endpoints.',
            '1B1E9E6..EA58 logs an unhandled action and continues. Without a registered Noop handler this explains only client-side skipping, not the actual original server Noop implementation.'],
        exact_random_unknown=['No original Gen/InRange callback, stored-result field, PRNG algorithm, seed, integer-versus-float domain, endpoint rule, uniformity or independent-original distribution has been recovered.',
            'ASCII/UTF16 negative name results in the examined EXE and actual dx12Base DLL are bounded observations. The Base DLL includes a protected.tvm0 section, and current runtime registries were not sampled. Do not infer every dynamically registered/client-related/server implementation is absent.',
            'Generation/range semantics cannot be inferred from suggestive names or these source intervals. Noop is syntactically zero-argument but has no recovered original server implementation.'],
        lifecycle=dict(mopai='17 Buffs401595..611 are individual groups/behaviors,param0,category131. Their only QS callback is SkillOut(ID20201398)->DestructBuff. Other casts should not be made to clear them merely for convenience. Root20201388 requires401635 and adds401636/2500;401635/636 have no QS frames. Current captured closure contains neither401635 producer nor skill20201398 definition.',
            peach='6 Buffs401655..660 share group401655,category115,param0;Persist=-150SpeedWalk/-150SpeedBack+StatusInteraction+LearnSkill20201410. SkillOut blocks20201409/903069/1108001,destructs on20201410;BuffIn1012/3101 destructs. Temporary20201410 is captured behavior0 with all QS frames empty. Root20201409 CD1000 and Battle/category58/category115 gate remain required.',
            current_group_execution='Pure temporary actual Entry.add_buff experiment: sequential401655,401656 both remain in ledger(group401655,different serials),161x2,no162. Existing replace_rank is only镇派199900..919. There is no verified generic original-server same-group replacement here.'),
        local_recommendation=dict(status='Explicit LOCAL proposal; not restored original random algorithm, endpoints, probabilities or group replacement',
            generator='Only allow the fixed known family. One invocation chooses exactly one locally uniform integer0..N inclusive, using N from the original Gen literal; bind that result to the invocation. Range conditions only read it and never re-sample. Missing/second generation is an explicit error.',
            noop='Allow zero-effect LOCAL Noop only at the validated zero-argument source frame; do not silently accept other unknown actions.',
            range='LOCAL closed-interval low<=roll<=high, evaluate every original frame in source order. Peach boundary10/20/30/40/50 intentionally matches and executes two source AddBuff frames; never silently convert this to first-match.',
            group='If selecting this policy, separately declare LOCAL last-applied-wins ONLY for these six peach Buffs/group401655. Execute matching source operations in order, remove the superseded exact serial with162, then retain the later instance; speed/status/temp projections follow final state. Do not generalize it to other groups or claim it was inferred from group alone.',
            tests='Force all range endpoints and interiors; assert one RNG call, all matching source frames executed, exact162/161 order, final single peach Buff/-150 speed/temporary exit, duplicate accepted flow does not re-roll, failure does not leak proposed effects.',
            admission='Peach complete QS/lifecycle closure can use existing Entry+temporary grant+Status54+DA3 cleanup after explicit LOCAL random/group policy. Mopai lacks original marker producer and exit definition; keep whole-book completion unclaimed and do not invent/grant20201398.'),
        no_live_acceptance=True)
    base=HERE/'random_cosmetic_native_facts_20261112'
    base.with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    base.with_suffix('.asm.txt').write_text('\n'.join(asm),encoding='utf8')
    base.with_suffix('.txt').write_text('''摸牌/变蜜桃随机原语与闭包

已证原图：每次Logic表达式首帧只有一次RandomResultGen(N)→Noop()；后续独立顺序帧只有RandomResultInRange→AddBuff，没有各帧重新生成或自动else-if。
1B1E320/209EAC0证明原逐帧执行及共享eventCtx指针；不证明随机值存储字段、区间端点或分布。
EXE/历史text及实际XVersion/WuXia_Client_dx12Base.dll未发现这3个名字的ASCII/UTF16注册字面。指定BaseDLL_x64.dll两个精确路径不存在。
dx12Base有受保护.tvm0区，且未读当前注册map；因此这些只是限定阴性，不能声称所有实现不存在。
缺callback时1B1E690..6B5退回cell+0C单字节，当前值1。不能拿此默认true当随机算法。Noop无注册时1B1E9E6..EA58只记录并继续，也不是原server实现。

蜜桃：20201409→401655..660→临时20201410/SkillOut退出闭合；6个Buff同group401655但现Entry会同时保留多个ID，不会自动替换。
六Buff都有walk/back -150、StatusInteraction54、临时退出；阻止重变/903069/1108001，退出20201410或BuffIn1012/3101销毁。
原Battle/category58/115准入仍保留。初始持久时长0是原字面，不能改成猜测TTL。
摸牌：book还学习20201388，原要求401635、加401636/2500；当前闭包无401635 producer，20201398也未captured。17张牌唯一SkillOut退出指向20201398，不应冒称整书完整或乱授予隐藏技能。

明确LOCAL建议：固定家族每个Logic调用仅生成一次0..N含端点整数；全部源区间按LOCAL闭区间共享该结果、顺序执行。蜜桃边界会命中两个源帧，不能悄悄跳帧。
如需单蜜桃姿态，另明确LOCAL仅本6Buff同组“后应用替换先应用”，真实执行两帧，发原旧实例162并加新161，最终只留一份-150速度/交互/临时退出来源。
此建议不称原PRNG、原端点、原概率或原同组规则已经还原；摸牌不同组不能套用该替换。
本项只读原文件/历史代码和纯临时Entry实验，无新RPM、原生调用、进程写入、客户端启停或生产修改。
''',encoding='utf8')
    print(json.dumps(dict(path=str(base.with_suffix('.json')),sha256=hashlib.sha256(base.with_suffix('.json').read_bytes()).hexdigest(),skills=skill_ids,buffs=len(buff_ids)),ensure_ascii=False))


if __name__=='__main__':main()
