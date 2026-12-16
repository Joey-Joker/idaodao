"""Saved original Buff flag semantics; no buff producer/remover/live access.

Classification evidence and manual-cancel eligibility are distinct from a
server skill's dispel permission. Unknown server permission remains unknown.
"""
from pathlib import Path
import contextlib,copy,hashlib,io,json,struct
from static.skill_semantics.audit_native_animation_identity import saved

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
SOURCE=CORE/'static/combat/shared_buff_resources.json'
SOURCE_SHA='884583d15dfc7590b293379ede8ceb0e61d4f77211b3569365ada3018d6b45e1'
GUARDS={
    'debuff_field_offset':(0x48C44BC,'4881c1b2000000'),
    'debuff_field_name':(0x48C44E4,'488d154dbf9400'),
    'debuff_field_size':(0x48C4510,'41b801000000'),
    'removable_field_offset':(0x48C4586,'4881c1b3000000'),
    'removable_field_name':(0x48C45AE,'488d1573be9400'),
    'removable_field_size':(0x48C45DA,'41b801000000'),
    'manual_world_buff_manager':(0x25A7C9B,'488b0db6d393044c8b81f0020000'),
    'manual_definition_lookup':(0x25A7CEE,'8b13498bc8e808af3102'),
    'manual_nonzero_debuff_skips_remove':(0x25A7CFD,'80b8b2000000007529'),
    'manual_remove_opcode':(0x25A7D1E,'baa4010000'),
    'manual_send':(0x25A7D2A,'e821747aff'),
    'second_definition_lookup':(0x1A17CD0,'418bd0488bcee825afea02'),
    'second_nonzero_debuff_skips_remove':(0x1A17CE0,'80b8b2000000007529'),
    'second_remove_opcode':(0x1A17D01,'baa4010000'),
    'RemoveClientBuff_registration':(0x532EDA0,struct.pack('<QQ',0x5599988,0x2229D70).hex()),
    'RemoveServerBuff_registration':(0x532EF00,struct.pack('<QQ',0x559A0D8,0x222B8A0).hex()),
    'RemoveServerBuff_queue':(0x222B960,'e8cb885100'),
    'show_nuqi_offset':(0x48C4650,'4881c1b4000000'),
    'show_dingli_offset':(0x48C476E,'4881c1b5000000'),
    'team_buff_offset':(0x48C488C,'4881c1b6000000'),
    'boss_panel_offset':(0x48C49A2,'4881c1b7000000'),
    'highlight_offset':(0x48C4AB8,'4881c1b8000000'),
}


def _source():
    raw=SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('Exact original fixed215 Buff source changed')
    p=json.loads(raw)
    if p.get('schema')!='original-shared-buff-materials-v1'or len(p['definitions'])!=215:
        raise ValueError('Exact captured215 definitions required')
    return p


def captured_flag_facts(buff_id,*,raw_hex=None,raw_sha256=None):
    """Evidence getter only. Caller must separately own the actual live ledger.

    This never grants a clear, regardless of bRemovable. It deliberately does
    not inspect a live Actor or take timestamps/producer/source/scope as proof.
    """
    if type(buff_id)is not int or not 0<buff_id<2**31:raise ValueError('Exact original Buff ID required')
    d=_source()['definitions'].get(str(buff_id))
    if d is None:return None
    raw=bytes.fromhex(d['raw_hex'])
    if len(raw)!=0xC0 or hashlib.sha256(raw).hexdigest()!=d['raw_sha256']or struct.unpack_from('<I',raw)[0]!=buff_id:
        raise ValueError('Captured original Buff raw/hash/ID disagreement')
    if raw[0xB2]!=d['flags']['debuff']or raw[0xB3]!=d['flags']['removable']:
        raise ValueError('Captured flags differ from original raw bytes')
    if (raw_hex is not None and raw_hex!=d['raw_hex'])or(raw_sha256 is not None and raw_sha256!=d['raw_sha256']):
        raise ValueError('Provided Buff definition is not exact captured source')
    return dict(id=buff_id,definition_sha256=d['raw_sha256'],source_sha256=SOURCE_SHA,
        bDebuff=raw[0xB2],bRemovable=raw[0xB3],native_bDebuff_class=raw[0xB2]!=0,
        gameplay_negative_effects_complete=None,
        manual_remove_blocked_by_negative_flag=raw[0xB2]!=0,
        generic_server_dispel_permission=None,live_record_owned=False,native_producer_recovered=False,
        evidence='48C44BC/44E4 original metadata +25A7CF3/CFD actual definition lookup/manual-cancel branch')


def audit():
    for name,(va,h)in GUARDS.items():
        if saved.rd(va,len(bytes.fromhex(h))).hex()!=h:raise ValueError('Original saved guard: '+name)
    if saved.string(0x5210438)!='bDebuff'or saved.string(0x5210428)!='bRemovable':
        raise ValueError('Exact original flag labels changed')
    p=_source();rows=[captured_flag_facts(int(k))for k in p['definitions']]
    neg=[r['id']for r in rows if r['native_bDebuff_class']]
    manual=[r['id']for r in rows if r['bRemovable']]
    assert len(neg)==41 and len(manual)==20 and not(set(neg)&set(manual))
    return dict(schema='saved-original-buff-negative-semantics-v1',read_only=True,loaded=False,
        production_source_changed=False,producer_recovered=False,cleansing_implemented=False,
        original_executable_sha256=hashlib.sha256(saved.EXE_PATH.read_bytes()).hexdigest(),
        saved_text_sha256=hashlib.sha256(saved.DUMP_PATH.read_bytes()).hexdigest(),
        source=dict(path=str(SOURCE.relative_to(CORE)),sha256=SOURCE_SHA,definitions=215),
        fields=dict(bDebuff=dict(offset='0xB2',size=1,metadata='48C44BC/44E4/4510'),
            bRemovable=dict(offset='0xB3',size=1,metadata='48C4586/45AE/45DA')),
        consumers=[dict(function='25A7BF0',lookup='world+2F0→48C2C00 at25A7CF3',
                actual='25A7CFD cmp[definition+B2],0;nonzero jumps25A7D2F, skipping0x1A4 send',
                boundary='Manual cancellation of exact own-RID Buff instance; not a general server dispel'),
            dict(function='1A16340',lookup='1A17CD6→48C2C00',
                actual='1A17CE0 nonzeroB2 skips0x1A4 at1A17D01; only zero branch sends',
                boundary='Additional original manual-removal consumer; not evidence that a skill may remove every negative')],
        captured_bDebuff_ids=sorted(neg),captured_bRemovable_ids=sorted(manual),
        captured=dict(native_bDebuff41_all_removable_zero=True,removable20_all_bDebuff_zero=True,
            nonnegative_nonremovable=154),
        registration=dict(RemoveClientBuff='532EDA0→2229D70 handles exact local native Buff instance',
            RemoveServerBuff='532EF00→222B8A0→2744230 queues ActorRID+BuffID; API name alone does not grant dispel'),
        current_knack=dict(group=19112100,current_description='啄星辰·武曲:解除所有负面',
            original_physical='static/knack/deco_groups.json:19112100 source-only DF_PENETRATION; no captured Logic/PreCast',
            exact_raw_sha256='18e87eec59e03c7c0df7621578d612402ffb8eb85c5c247566010ac71a7d6965',
            warning='Do not rename DF_PENETRATION to ClearDebuff or invent a native callback'),
        unavailable=dict(
            native_generic_ClearDebuff='No exact string/registered callback recovered from saved PE; no proof of permission usingB2/B3',
            native_generic_ClearBuff='Saved PE contains no exact ClearBuff string; original mixed tablebin contains1293 ClearBuff text occurrences across XML/scripts/binary, not1293 decoded callbacks. Bounded term decoder accepts11binaryops;146unique script calls are142Id/ID and4Category. None recovered proves generic adverse-flag permission.',
            bRemovable_server_rule='UNKNOWN; do not requireB2&&B3, do not infer nonzeroB3 permits server cleansing',
            new_NPC_negative_producer='NOT recovered'),
        counterexamples={str(sid):dict(definition_sha256=p['definitions'][str(sid)]['raw_sha256'],
            reason=why,functions=copy.deepcopy(p['definitions'][str(sid)].get('functions',{})))for sid,why in(
                (160030,'Existing foreign protective state must be retained despite originalB2=1'),
                (1012,'PersistFunc StatusWater: native environmental state, not universally harmful'),
                (20003032,'Charge/蓄劲 state has originalB2=1; do not cleanse as harmful by flag alone'),
                (140003,'PersistFunc StatusInvisible, protection/stealth state, not universally harmful'),
                (11030,'PersistFunc StatusInteraction, not universally harmful'))},
        remaining_flags='Original metadata afterB3 names bShowNuqi/B4,bShowDingli/B5,bTeamBuff/B6,bBossPanelBuff/B7,bHighLight/B8 and broadcast type. No proved cannot-dispel boolean in this captured prefix; absence here does not prove no rule elsewhere.',
        supported_expansion='NONE currently: do not clear all41 byB2. Existing exact adverse ModifyStatus contracts remain separate; newly seen11010 StatusSoar lacks intent/category/permission proof and is not an authorized additional cleanser member.',
        possible_main_policy='OriginalB2 is a source-qualified native flag and manual-removal discriminator ONLY. It is not by itself an adverse-effect or server-cleanse whitelist. Keep current3 exact contracts until each added original effect is separately proved harmful and permitted by the current description-owned policy.',
        guard_bytes={n:dict(va=hex(v),bytes=b)for n,(v,b)in GUARDS.items()})


def write():
    p=audit()
    (HERE/'native_debuff_semantics_audit.json').write_text(json.dumps(p,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    out=io.StringIO()
    with contextlib.redirect_stdout(out):
        for va,n in((0x48C44B7,0xB0),(0x48C4581,0x90),(0x25A7BF0,0x149),(0x1A17CD0,0x42),
            (0x222B931,0x3A),(0x2744230,0x6B)):
            saved.dis(va,n)
    (HERE/'native_debuff_semantics_asm.txt').write_text(out.getvalue(),encoding='utf8')
    d=_source()['definitions']
    contract=dict(schema='original-buff-bDebuff-flag-source-contract-v1',read_only=True,enabled=False,
        not_a_negative_effect_whitelist=True,not_a_server_cleanse_permission=True,
        source=p['source'],fields=p['fields'],guard_bytes=p['guard_bytes'],
        bRemovable_not_permission=True,
        definitions=[dict(id=sid,raw_sha256=d[str(sid)]['raw_sha256'],bDebuff=d[str(sid)]['flags']['debuff'],
            bRemovable=d[str(sid)]['flags']['removable'],group=d[str(sid)]['group'],
            fixed_categories=d[str(sid)]['categories'])for sid in p['captured_bDebuff_ids']],
        counterexamples={sid:dict(definition_sha256=v['definition_sha256'],reason=v['reason'])for sid,v in p['counterexamples'].items()},
        no_expansion_authorized=True,
        warning='41 exact records classify originalB2 only. Protective/charge/environment/interaction counterexamples proveB2 cannot be a blanket all-negative cleanser rule.')
    (HERE/'native_debuff_flag_contract.json').write_text(json.dumps(contract,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(guards=len(GUARDS),native_bDebuff=len(p['captured_bDebuff_ids']),server_permission='UNKNOWN',actual_load=False)))


if __name__=='__main__':write()
