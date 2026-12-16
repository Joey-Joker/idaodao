from pathlib import Path
import ast,copy,hashlib,json

HERE=Path(__file__).resolve().parent
CODE=HERE.parents[2]
OUT=HERE/'youyu_speed_original_closure_20261112.json'

def sha(raw):return hashlib.sha256(raw).hexdigest()

def main():
    original=HERE/'youyu_duet_follow_native_facts_20261112.json'
    raw=original.read_bytes();data=json.loads(raw)
    assert sha(raw)=='69e4c67094b5e93066f12e3f8f0caeb0a41f7920d0f21ff87e215bdf7e56849c'
    modifiers={}
    for bid in('401273','401274','401276'):
        buffs=data['raw_buffs'][bid]
        frames=buffs['functions']['PersistFunc']['frames']
        mods=[]
        for frame in frames:
            for op in frame['operations']:
                if op['operation_name']=='ModifyProperty':
                    mods.append(dict(frame=frame['index'],conditions=copy.deepcopy(frame['conditions']),property=op['arguments'][0]['value'],mode=op['arguments'][1]['value'],amount=int(op['arguments'][2]['value']),original_operation=copy.deepcopy(op)))
        assert [(m['property'],m['mode'],m['amount'])for m in mods]==[('SpeedWalk','Add',-360),('SpeedBack','Add',-360)]
        assert all(not m['conditions']for m in mods)
        assert buffs['group']==int(bid) and buffs['maxStack']==1
        modifiers[bid]=dict(group=buffs['group'],maxStack=buffs['maxStack'],param=buffs['param'],behavior=buffs['behavior'],walk_add=-360,back_add=-360,operations=mods)
    code_refs=[]
    specs=[('fashion_youyu_effects.py',{'capture','quote','prepare_side'}),('native_entry_skills.py',{'operations','add_buff'}),('literal_skill_books.py',{'before_cast','before_add_buff','outgoing'}),('fashion_speed_skills.py',{'sources','stage'})]
    for name,wanted in specs:
        path=CODE/name;raw=path.read_bytes();tree=ast.parse(raw.decode('utf8'));lines=raw.decode('utf8').splitlines()
        selected=[]
        for node in ast.walk(tree):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))and node.name in wanted:
                snippet='\n'.join(lines[node.lineno-1:node.end_lineno])+'\n'
                selected.append(dict(function=node.name,line=node.lineno,end_line=node.end_lineno,sha256=sha(snippet.encode('utf8')),source=snippet))
        code_refs.append(dict(path=str(path.resolve()),sha256=sha(raw),functions=selected))
    callbacks={}
    for sid in('20201198','20201199','20201200','20201204'):
        r=data['raw_skills'][sid]
        callbacks[sid]=dict(id=r['id'],group=r['group_at8'],raw_hex=r['raw_hex'],raw_sha256=r['raw_sha256'],selection=copy.deepcopy(r['selection']),functions=copy.deepcopy(r['functions']))
    buff_closure={str(bid):copy.deepcopy(data['raw_buffs'][str(bid)])for bid in(401273,401274,401276,401277,401279,401280)}
    f={
        'schema':'original-youyu-speed-causality-closure-v1',
        'method':'Read-only fixed original retained JSON and relevant existing implementation source. No production/test edits, execution of Entry/quote, true Store/actor state, RPM/native/REA setup/client operation.',
        'original_source':dict(path=str(original.resolve()),bytes=original.stat().st_size,sha256=sha(original.read_bytes())),
        'related_original_sources':[dict(path=str(p.resolve()),sha256=sha(p.read_bytes()))for p in(HERE/'youyu_fixed_behavior_facts_20261112.json',HERE/'youyu_solo_dynamic_permission_facts_20261112.json')],
        'implementation_read_snapshot':code_refs,
        'complete_relevant_skill_callbacks':callbacks,
        'complete_relevant_buff_definitions':buff_closure,
        'exact_speed_modifiers':modifiers,
        'roles':{'A':'original199 EventSource / joining initiator','B':'original199 EventTarget / selected other actual player'},
        'source_and_recipient_matrix':[
            dict(callback='198 Logic frame0',operation='AddBuff',buff=401273,source='A',recipient='A',literal_duration=0),
            dict(callback='199 PreCast frame0',condition='B lacks401280 in PreCast invocation snapshot',operation='AddBuff',buff=401274,source='B',recipient='A',literal_duration=0),
            dict(callback='199 PreCast frame0',condition='B lacks401280 in PreCast invocation snapshot',operation='AddBuff',buff=401279,source='B',recipient='A',literal_duration=0),
            dict(callback='199 PreCast frame0',condition='B lacks401280 in PreCast invocation snapshot',operation='AddBuff',buff=401280,source='A',recipient='B',literal_duration=0),
            dict(callback='199 PreCast frame0',condition='B lacks401280 in PreCast invocation snapshot',operation='AddBuff',buff=401277,source='A',recipient='B',literal_duration=0),
            dict(callback='199 Logic frame0',condition='B has401273 in Logic invocation snapshot',operation='ClearBuff',buff=401273,recipient='B',source_filter='All'),
            dict(callback='199 Logic frame0',condition='B has401273 in Logic invocation snapshot',operation='AddBuff',buff=401276,source='A',recipient='B',literal_duration=0),
            dict(callback='199 Logic frame1',condition='B has401273 in same Logic invocation snapshot',operation='AddBuff',buff=401279,source='B',recipient='B',literal_duration=0),
            dict(callback='199 Logic frame2',condition='A has401273 in Logic invocation snapshot',operation='ClearBuff',buff=401273,recipient='A',source_filter='All'),
        ],
        'snapshot_and_creation_order':[
            'The original199 resource preserves ordered PreCast frame0(B lacks280),frame1(B has280 clears A1007),frame2(A401513 blocks); ordered Logic frame0(B273 clears273/adds276),frame1(B273 adds B-self279),frame2(A273 clears A273). Full raw conditions/ops above are not flattened or reordered.',
            'Current Effects.quote captures each actual owner, combines only copied actor Buff rows, saves prior, checks all original blocking PreCast frames before mutation, calls literal before_cast, then Entry.operations PreCast followed by Entry.operations Logic, then outgoing against prior.',
            'Current Entry.operations for literal rows freezes predicates ONCE PER CALLBACK invocation, while applying operations sequentially to a mutable draft. Therefore PreCast uses its entry snapshot; Logic uses a NEW snapshot after all PreCast changes. It is not a separate fresh predicate snapshot for every frame.',
            'When B initially solo273 and lacks280, PreCast frame0 adds B280; PreCast frame1 still sees its original no280 predicate and does not clear A1007 merely because frame0 just added280. At Logic entry B273 exists; frame0 clears B273 and adds B276, but frame1 still sees Logic-entry B273 and adds B-self279. Frame2 clears any A273 seen at Logic entry.',
            'This callback-snapshot rule is the established local Entry interpreter policy. Static authored frames/order alone do not independently reconstruct original server predicate-snapshot timing; do not label this source read a new native server-clock proof.',
        ],
        'single_application_and_overlap':[
            'Original199 NeedsStatus frame1 blocks when A already has276 OR274; frame0 blocks unless B carries at least one273/276/274; frame2 blocks A401515/401514. This is the captured original admission protecting an ordinary already-grouped A from joining and accumulating another role through199; it is distinct from permanent-book admission.',
            'Each actual active273/274/276 instance contributes exactly one(-360,-360) modifier. Each has distinct group==its ownID and maxStack1; there is no original same-group metadata that makes all three globally exclusive.',
            'In the complete valid A-joins-solo-B branch, final A has274(sourceB) and no273; final B has276(sourceA) and no273. Each final owner therefore has one speed modifier(-360,-360), not-720 from a stale solo modifier.',
            'Intermediate mutable draft can briefly contain A273+new274, before Logic frame2, and B273 is explicitly cleared before B276 add. Publish speed from the final atomic effects state, not after each individual AddBuff. Do not turn equal modifier amounts into a generic deduplication rule across unrelated Buffs.',
            'If B is already a valid group role274/276 without273, the Logic B273 frames do not create a new276 or clear an existing role instance. Its existing original Buff source/serial remains relevant. Evaluate the full original branches; do not force a generic conversion from every target role.',
            'No unconditional speed inverse is authored as an extra+360 Add operation. On removal, compose from the current authoritative role baseline and remaining active sources; removing the only Youyu speed instance removes one-360 term. This does not newly establish original clamp/floor or a fixed final numeric movement speed.',
        ],
        'leave200_boundary':{
            'original_PreCast':'If A has1007, ClearBuff(All sources,A,ID1007).',
            'original_Logic':['ClearBuff(All sources,A,ID401274)','ClearBuff(All sources,A,ID401276)','ClearBuff(All sources,A,ID401277)'],
            'speed_effect':'Removes speed from274/276 on the executing owner A, including a Buff whose real source is foreignB. It does not require that old Buff.source==A.',
            'not_directly_cleared':['A401273','A401279','A401280','any B-owned Buff'],
            'solo_stop':'Original20201204 Logic explicitly clears A401273; solo dynamic self stop is204. Root200 must not be described as clearing solo273.',
            'foreign_owner_boundary':'No raw200 operation clears the remote actor B speed Buff or automatically restores every actor in a follow chain. Any group relationship cleanup/last-follower propagation needs its own original/evidenced transaction; do not extend this raw ClearBuff scope.',
            'remaining_sources':'If other speed sources remain, removal of a group Buff does not mean reset to a hardcoded walk/back baseline. Recompose remaining original owner sources once, with current authority.',
        },
        'provenance_and_minimal_projection':[
            'The original Buff.source RID is part of the creation cause: A274 is sourced by B, B276 by A in the initial-solo branch. Changing either source to self would falsify original AddBuff arguments and FollowLink context.',
            'Current fashion_speed_skills.sources admits only literal rows whose source==controller.actor and whose anchor is in this owner profile _literal_book_skills. Consequently it excludes those two genuine foreign-source group role Buffs, even when Effects.quote has produced them from original199 on real captured participants.',
            'The necessary narrow authority is the sealed original199 effect creation/removal for each receiving owner, preserving source,recipient,root,actual serial and same actor/session/scene scope. Validate that exact cause rather than treating any foreign literal_book row as an authorized speed source.',
            'The receiving B276 was caused by A executing199; it need not imply that B permanently learned199. Native effective-skill versus permanent-book boundaries were established separately. Do not rewrite source=self or require B own book anchor merely to make this modifier pass a self-only filter.',
            'Apply each final role modifier once under that recipient own speed authority and remove it on that recipient original200 clear. Keep current two-owner atomic commit and final shared-state/packet validation; this read-only note neither creates a new permission source nor grants skills.',
        ],
        'validation':dict(three_buffs_each_exact_two_unconditional_Add_minus360=True,distinct_groups_and_maxStack1=True,all_related_original_ops_preserved=True,no_entry_or_quote_executed=True),
        'unknown':['The original server generic snapshot clock, group-wide last-member cleanup and any server clamp/floor are not recovered by this fixed read.',
                   'Observed source code is a read-time snapshot; it is not a claim that the needed foreign-source speed projection was implemented or tested.'],
    }
    OUT.write_text(json.dumps(f,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(OUT.resolve()),sha256=sha(OUT.read_bytes()),bytes=OUT.stat().st_size,modifiers={k:(v['walk_add'],v['back_add'])for k,v in modifiers.items()}),ensure_ascii=False))

if __name__=='__main__':main()
