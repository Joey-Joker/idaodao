"""Freeze saved-source martial-rank findings and optional supplied-rd request.

No live reader/launcher/Store/router is created. Run from the source root with
python -m static.learning.audit_martial_rank_growth. Outputs are evidence only.
"""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import re
from static.learning import skill_rank_resource_reader as reader
from static.learning import martial_rank_protocol as protocol
from static.skill_semantics.audit_native_animation_identity import saved

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def audit():
    guards={**reader.GUARDS,**protocol.GUARDS}
    for name,(va,data)in guards.items():
        if saved.rd(va,len(bytes.fromhex(data))).hex()!=data:
            raise ValueError('Saved original guard mismatch: '+name)
    request=reader.manifest()
    legacy=(HERE/'skill_rank_original_table.xml').read_bytes()
    split=(HERE/'skill_rank_original_split.xml').read_bytes()
    tablebin=CORE.parent/'server_build/out/tablebin_decomp.bin'
    with tablebin.open('rb')as f:
        for offset,raw in((2504248846,legacy),(797882687,split)):
            f.seek(offset)
            if f.read(len(raw))!=raw:raise ValueError('Exact saved table object slice changed')
    legacy_rows=re.findall(rb'<m_Items\s+nLearnID="[^\"]+"[^>]+>',legacy)
    refs=re.findall(rb'<mRefTable\s+\[RefObj\]="([^\"]+)"',split)
    assert len(legacy_rows)==56 and len(refs)==28
    assert sum(b'.MenPai.'in x for x in refs)==14
    assert sum(b'_Lv1"'in row for row in legacy_rows)==49
    assert all(b'nNeedMoney="0"'in row and b'nNeedExpr="0"'in row for row in legacy_rows)
    return dict(schema='ordinary-martial-rank-source-audit-v1',read_only=True,
        actual_resource_capture_performed=False,ordinary_rank_upgrade_added=False,
        original_sources=dict(executable_sha256=reader.EXE_SHA256,
            saved_text_sha256=sha(saved.DUMP_PATH),
            original_legacy_object=dict(start=2504248846,bytes=len(legacy),rows=56,
                explicitly_named_lv1=49,common_light_skill_rows=7,
                sha256=hashlib.sha256(legacy).hexdigest(),scope='Legacy49 Lv1-named career rows and7 common light skills; not a current high-rank price source'),
            original_split=dict(start=797882687,bytes=len(split),declared_count=8,
                actual_references=[x.decode()for x in refs],total_reference_count=28,career_reference_count=14,
                sha256=hashlib.sha256(split).hexdigest(),
                scope='Current career split links; member prices/prerequisites remain undecoded')),
        backend=dict(
            rank_initialization=['native_gameplay.py:72','native_gameplay.py:112'],
            initialization='Ordinary profile IDs publish rank1 unless exact skill_entries are supplied; actor level130 does not make rank7/8',
            native_gameplay_router='native_gameplay.py:154: accepts battle/learn-all/skillbar/cast, no ordinary0x10CD rank route',
            initial_learning='native_offline_learning.decorate_profile preserves existing entries; new unlocks begin at rank1',
            books='native_skill_books handles original common-book unlocks, not ordinary martial rank progression',
            growth='native_growth_profile merges requested identity/heart ranks, not automatic ordinary rank growth',
            persistence='native_purchase_store.State has no ordinary martial rank field',
            existing_cultivation_payment='native_cultivation.py:68 checks funds and debits proposed wallets; D39 xiuwei sync exists; no martial price inferred',
            other_route_warning='QSUpgradeCareerSkill/0xC4F is IDENTITY_TALENT_LEARN_REQ, not ordinary martial upgrading'),
        original_ui=dict(
            entry='UPGRADE_SKILL at346359B, currentFullSkillID at34635C2',
            next='49E6D20 reads original level_group+08 and rank byte+28, adds one rank and looks up49E6D80; result[0] is nextFullSkillID',
            current_modern_gfx_calls_this_branch='UNKNOWN; existence of original native branch does not prove current UI exposes it',
            CanLearnSpell='217FA80 validates one numeric argument then returns true; incomplete eligibility, not authorization',
            CheckSkillLearn='Lua21E11D0 exists; full predicate route not yet reconstructed'),
        protocol=dict(request=dict(opcode='0x10CD',native_storage_bytes=20,wire_body_bytes=8,
                fields=['u32 learn_type=1','u32 exact nextFullSkillID'],layout='>II',
                not_fields=['logical_group','rank','SkillLearn row index']),
            notification=dict(opcode='0x10D1',wire_body_bytes=12,fields=['u64 actorRID','u32 newFullSkillID'],layout='>QI',
                codec='3B08090 original decoder;3B080C0 original debug labels',
                actual_notification_handler='UNKNOWN; UI_CODE_NOTIFY_SKILL_LEVELUP/1E6F3D0 existence is not proof of10D1 routing')),
        resource_reader=dict(entry='skill_rank_resource_reader.capture(rd,base,manifest,exe_sha256=...)',
            owned_process_verified_by_caller=True,opens_or_attaches_process=False,
            IDs=len(request['ids']),level_groups=len({r['level_group']for r in request['ids']}),
            table='world+1A8, exact SkillLearnTable complete vtable56E50B8, m_Items78/80/88, stride256',
            fields=dict(actor_level='i32+38',money='i32+3C',experience='i32+40',
                nNeedXiuwei='i32+44',UpBySelf='i32+48',UpProb='i32+4C',RandomLearn='i32+50',
                nBanggong='i32+9C',nXiuwei='i64+A0 DISTINCT from nNeedXiuwei'),
            unknown='Careers/deco/unlock/tutorial/callback prerequisites remain raw; no complete quote or inferred cost',
            bounds=dict(max_rows=reader.MAX_ROWS,max_ids=reader.MAX_IDS,max_bytes=reader.MAX_BYTES,
                max_seconds=reader.MAX_SECONDS,max_read_calls=100000,max_read_bytes=65536,max_bucket_nodes=128),
            stable='Whole table, context, heads, nodes, FullSkill definitions, guards and source manifests reread; any mismatch rejects',
            bind='BoundResources requires independently trusted snapshot SHA and exact current source/version manifest; authorizes_upgrade=False',
            enabled=False,manifest_sha256=reader.digest(request)),
        decisions=['Do not auto-raise rank or add a free/max-rank purchase path.',
            'Original Lv1 zero costs and heart-skill costs are not ordinary higher-rank prices.',
            'Resolve current rank rules/prerequisites/costs and modern UI evidence before proposing a separate progression system.',
            '19150002 exact rank7/8 predicates do not alone prove that modern rank1 is erroneous.',
            'Shendao flaw-stack producer remains unproven; no invented layers or automatic rank changes.'],
        saved_byte_guards={name:dict(va=hex(va),bytes=data)for name,(va,data)in guards.items()})


def write_evidence():
    report=audit();request=reader.manifest()
    for name,value in(('martial_rank_growth_audit.json',report),('skill_rank_capture_request.prepared.json',request)):
        (HERE/name).write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    ranges=((0x346359B,0x80),(0x49E6D20,0x60),(0x3B07B10,0x90),
        (0x3B079D0,0x55),(0x3B08090,0xC0),(0x1CB45D0,0x55),
        (0x30903D0,0xD0),(0x3090690,0x155),(0x3090BD0,0xB0),(0x49E7220,0x55),(0x217FA80,0x80))
    text=io.StringIO()
    with contextlib.redirect_stdout(text):
        for va,n in ranges:saved.dis(va,n)
    (HERE/'martial_rank_growth_asm.txt').write_text(text.getvalue(),encoding='utf8')
    files=('skill_rank_resource_reader.py','martial_rank_protocol.py','test_skill_rank_resource_reader.py',
        'audit_martial_rank_growth.py','skill_rank_original_table.xml','skill_rank_original_split.xml',
        'martial_rank_growth_audit.json','martial_rank_growth_asm.txt','skill_rank_capture_request.prepared.json')
    animation=('native_animation_rate_diagnostic_handoff.json','native_animation_rate_candidate_handoff.json',
        'native_animation_rate_diagnostic.prepared.js','shendao_original_speed_buff_audit.json')
    ah=CORE/'static/skill_semantics'
    handoff=dict(schema='martial-rank-and-animation-read-only-frozen-handoff-v1',
        frozen=True,loaded=False,actual_process_capture=False,shared_startup_modified=False,
        ordinary_rank_upgrade_system_added=False,automatic_rank_changes=False,native_rate_writer_added=False,
        files={f:sha(HERE/f)for f in files},animation_files={f:sha(ah/f)for f in animation},
        tests=dict(python_mixed=34,python_seconds=9.459,node_isolated_cases=34,
            note='Node runner reports one file containing34 isolated assertions; neither suite contacts Frida/process/real Store'),
        optional_final_validation=dict(
            skilllearn='Only if Main explicitly chooses: fresh source-consistent helper process; caller verifies exact exe/owned readonly handle and supplies rd/base; generate current manifest; capture bounded rows; persist result outside this module; independently pin SHA before BoundResources.',
            sample_manifest='skill_rank_capture_request.prepared.json is a prepared source-version sample. If shared sources change it must fail validation; regenerate against reviewed final sources, never bypass hash guards.',
            collector='Prepared JS may be optionally loaded after relevant original text is unpacked. Six guarded hooks,default disarmed; explicitly arm RPC only for planned unified verification. No native mutation or playback repair.',
            dependencies='Python resource reader uses stdlib + current local profile/static JSON; no Frida needed. Prepared diagnostic JS needs existing owned Frida Process/Interceptor/rpc/send. Saved audit/tests additionally use pefile/capstone and historical saved text/PE.',
            not_startup_dependency=True,optional_failure='Fail closed and record unavailable; must not block normal game startup or automatically enable an upgrade/rate writer.'),
        retained_unknowns=['Modern GFX still calling original UPGRADE_SKILL branch',
            'Actual0x10D1 handler and complete upgrade eligibility/prerequisite/cost meaning',
            'nNeedXiuwei i32+44 versus nXiuwei i64+A0 remain distinct; neither chosen as final charge',
            'Original19150002 exact high-rank GCD operations reaching current native animation playback',
            'Shendao flaw-stack producer and rank dependence remain unknown'],
        decision='Evidence/capture preparation only. No free/high-rank skill grant, no automatic rank growth, no unsafe animation writer.')
    (HERE/'martial_rank_final_handoff.json').write_text(json.dumps(handoff,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    return report


if __name__=='__main__':
    p=write_evidence()
    print(json.dumps(dict(guards=len(p['saved_byte_guards']),
        ids=p['resource_reader']['IDs'],groups=p['resource_reader']['level_groups'],actual_capture=False)))
