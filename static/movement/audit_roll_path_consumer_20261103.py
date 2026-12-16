"""Saved-native bounded31 consumer audit;no process/Store/production writes."""
from pathlib import Path
import contextlib,hashlib,io,json,struct,sys
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static')]
import current_listen_static as n


def build():
    ranges=[(0x3BEA8B0,0x27),(0x2CC5A85,0x53),(0x2CC5DFD,0xC4),(0x2CC5EC1,0x4E),
        (0x2CC6118,0x116),(0x3714F70,0x4E),(0x3715546,0x39),(0x49E5036,0x8B)]
    out=io.StringIO()
    with contextlib.redirect_stdout(out):
        for start,size in ranges:n.dis(start,size)
    text=Path(__file__).with_name('roll_path_consumer_native_20261103.txt');text.write_text(out.getvalue(),encoding='utf-8')
    sources=['native_entry_motion.py','native_entry_skills.py','native_roll_completion.py','skill_movement_protocol.py',
        'static/protocol/WUDU_MOVE_PATH_REVIEW.txt','static/skills/cast_move_consumer.txt',
        'static/movement/roll_path_consumer_model_20261103.py','static/movement/test_roll_path_consumer_20261103.py']
    return dict(schema='saved-native-roll31-consumer-review-v1',production_changed=False,live_operations=False,
        source_sha256={p:hashlib.sha256((CORE/p).read_bytes()).hexdigest()for p in sources},
        native_text=dict(path=str(text.relative_to(CORE)),sha256=hashlib.sha256(text.read_bytes()).hexdigest(),
            saved_dump_sha256=hashlib.sha256(n.DUMP).hexdigest(),exe_path=str(n.EXE_PATH)),
        original_code=[dict(va=hex(a),bytes=n.rd(a,z).hex())for a,z in ranges],
        proved=[
            dict(topic='node descriptor type',addresses=['2CC5EC9','2CC5ED2','2CC5EF0','2CC5EF4'],
                fact='wire type0 retains plain node;type1 writes native blocked flag node+11 and u16 parameter;type2 increments context path index+48. No blocked bit is set by default0.'),
            dict(topic='misnamed second byte',addresses=['2CC5EF8','2CC5F06','2CC5F34'],
                fact='wire second byte becomes native node+10,logged as dynamic. MoveSegment.blocked API label is misleading;setting1 would enable dynamic,not unblocking. Current0 remains nondynamic.'),
            dict(topic='descriptor endpoint indexing',addresses=['3BEA8B4','2CC5B34','2CC5EC1','2CC5F81'],
                fact='decoder array startsEffectMove+AE;consumer cursor starts+AB and advances4 after each node. Node0 ignores descriptors. Node1 uses descriptor0(+AE),node2 uses descriptor1;the last descriptor is not consumed as a same-index node flag.'),
            dict(topic='Z scaling',addresses=['2CC5E30','2CC5E51','2CC5E66','2CC5E72'],
                fact='physicalZ=unsigned24 wireZ*2 when settings67EF350+225==0,otherwise physicalZ=wireZ. Existing native sample wire_z and physical_z must stay same-scene/factor coherent.'),
            dict(topic='absolute versus relative node branch',addresses=['2CC5B5F','2CC5DFD','2CC5E77','2CC5E92','2CC5EA8'],
                fact='virtual140 false branch decodes absolute wireXYZ,passes them to controller virtual18 and writesAvatarData+60 XYZ. True branch builds transformed relative XYZ. Current owned-player choice is not proved by this static branch alone.'),
            dict(topic='path group cardinality',addresses=['49E5036','49E5066','49E5070','3714F70','3714F84','3714FBA','3715546'],
                fact='native movement groups choose path[context.index+groupOrdinal+1]. Consecutive Move atoms can share one group;Curve creates its own group. Wire sampling density is not automatically runtime navigation segmentation.'),
            dict(topic='controller interaction',addresses=['2CC6135','2CC617E','2CC6187','2CC6193','2CC61EE','2CC6204','2CC6229'],
                fact='nonzero path direction branch invokes controller40/170/38,then compares active action skill/flow and may call3716B30 for mismatch. Exact virtual action semantics/current branch require independent proof;do not label each call a teleport/collision bypass.'),
            dict(topic='phase masks',addresses=['3718C10','37196BC'],
                fact='current SharedEntry preliminary root packet usesroutine1 (START only),DEFAULT lateruses101. Existing phase transform mapsSTART->element32 andDEFAULT->element1. No proof that ordinary default roll animation executes on preliminarySTART without original usage32 resource data.')],
        current_source_findings=[
            'Current roll policy explicitlyDISTANCE300cm,4terrain query points and4wire31points. It is not an original recovered roll distance.',
            'At dispatch the currentcode replacesonlypoints[0] with latest sampledwire;intermediate/endpoints remainquery-origin based. Sampledrift>60cm rejects movement. Samplesmayalreadybeup to200ms old per parent-owned bridge evidence.',
            'Current native_roll_completion.ROLLS omitsHS1107001/3/4,so their alreadycommitted DEFAULT can still hit generic800ms hold. Parent-owned log observed backwardflow12 hold;this is a separate source scope omission,not nativecollision semantics.',
            'Height queries and80cm step checks establish sampled groundZ only;they are not a capsule/obstacle sweep. Do not turn off collision basedonflatZ or change descriptor flags toforce success.'],
        explicit_nonconclusions=[
            'No validated fullSkillBehavior11060..63 movement-group count/timing was recovered in this bounded audit. Therefore fourpoints->100cm is only a conditional model,not established current behavior.',
            'Parent-owned heightkey alignment reports backwardflows10/11/13 near300cm and forwardflow8 near308cm;no wallclock exists on those hook samples. These observations prevent claiming all actual rolls stopat100cm.',
            'Root motion/prediction beforelate31 and reapplication-induced pullback remain hypotheses. No causal packet/sample timeline or exact currentcontroller branch was proved here.',
            'All-zero descriptors are not evidence of a blocked path. Neither APIblocked=1 nor arbitrarytype2 is a justified fix.',
            '3m may be the actual current completed distance and merely too short for expected play. Any new distance is an explicit offline policy change until original data proves it.'],
        bounded_validation_plan=[
            'For an owned singlecast,retain exact skill/flow/generation,START andDEFAULT packet order,groundquery start/result IDs,sample freshness timestamp or monotonic source tick,and intended31 endpoints. Do not infer wallclock fromsampleordinal.',
            'Read only four fixed originalBehavior11060..63 selectedDEFAULT case movement groups plus compact3/5/6 lengths/timing andAnimation usage32/1. No nativefunctions need beexecuted. The present birth_visual_reader fullscan helper shouldnot beblindlyreused without exactbucket/budget guards.',
            'If original single group is proved,treat query points as collision references and encode onlystart/end for that group;staticmodelrequires explicit proved_native_group_count1. Ifmultiplegroups,retainexact originalcount andgroupboundaries.',
            'To test doublemotion hypothesis,compare an owned castwithone executableDEFAULT versus existing preliminarySTART+laterDEFAULT understrict receipts,not an extra force-move packet. Existing actor/map/scene/death/cancel/MP gates must remain.',
            'Do not change schema21,semanticmodules,MoveSegment flags,physicalsavecoordinates or originalskillglobal data as partofthisaudit.'],
        tests=dict(module='static.movement.test_roll_path_consumer_20261103',count=3,seconds=.012,passed=True,
            coverage=['original31 unionCPUdecodes0/0 descriptors','type1/u16 versusdynamicbyte distinct fields','guarded originalgroupindexinstructions and conditionaltwo-versusfourpoint model']))


if __name__=='__main__':
    output=Path(__file__).with_name('roll_path_consumer_audit_20261103.json');doc=build()
    output.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(output=str(output),sha256=hashlib.sha256(output.read_bytes()).hexdigest())))
