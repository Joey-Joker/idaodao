"""Saved native/retained resource audit for identity vitality. No live access."""
from pathlib import Path
import contextlib,hashlib,io,json,struct,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native

def main():
    cases={}
    for opcode in (0xE11,0xE12,0xE13):
        index=native.rd(0x3c35624+(opcode-0xdad),1)[0]
        cases[hex(opcode)]=hex(native.IB+struct.unpack('<I',native.rd(0x3c35604+index*4,4))[0])
    assert cases=={'0xe11':'0x3c33f22','0xe12':'0x3c33f44','0xe13':'0x3c33f66'}
    output=io.StringIO()
    with contextlib.redirect_stdout(output):
        for start,size in [(0x3c33e6e,0x119),(0x393f120,0x2cf),
                           (0x38f24d0,0xa9),(0x1d57873,0x3c),
                           (0x3756e90,0x1e2),(0x1d9fa20,0x366),
                           (0x1ca61ee,0x3a),(0x1e38850,0x63),
                           (0x1eb0607,0x9f),(0x1d96d07,0x24)]:native.dis(start,size)
    native_path=HERE/'vitality_native_evidence.txt'
    native_path.write_text(output.getvalue(),encoding='utf-8')
    sources={}
    for file in (ROOT/'static/attr_level_rows.json',
                 HERE/'resource_tables/Data.Table.VitalityRestoreCfgTable_177872005.xml',
                 HERE/'resource_tables/compiler_1220465.xml',HERE/'vitality_level_evidence.json'):
        if file.exists():sources[str(file)]=hashlib.sha256(file.read_bytes()).hexdigest()
    report={
      'status':'CODEC_AND_OWNER_UI_SOURCE_PROVEN_RECOVERY_DEFAULTS_PARTIAL',
      'dispatch':cases,
      'sync':{'opcode':0xE11,'decoder':'0x393f120','body_bytes':24,
              'fields':[{'name':name,'native_offset':i*4,'wire':fmt} for i,(name,fmt) in enumerate(zip(
                 ('iCur_value','iMax_value','dwNext_restore','dwLast_update','iRestore_sec','iRestore_count'),
                 ('BEi32','BEi32','BEu32','BEu32','BEi32','BEi32')))],
              'consumer':'0x3756e90->0x1d9fa20','global':'0x67efa48',
              'effect':'Replace exact24B own vitality data; emit EVENT_VITALITY_CHANGE and refresh visible personal panel'},
      'change':{'opcode':0xE12,'decoder':'0x38f24d0','body_bytes':4,'wire':'BEi32',
                'consumer':'0x3756ed0','effect':'positive add notice / negative consume notice / zero no notice; does NOT mutate current'},
      'lack_notice':{'opcode':0xE13,'decoder':'0x38f24d0','body_bytes':4,'wire':'BEi32',
                     'consumer':'0x3756ff0','effect':'nonzero selector displays original lack notice'},
      'owner_panel':{'source':'global vitality object current+0 maximum+4, not combat power registry',
                     'getter_projection':'0x1eb061a calls1d9fbb0',
                     'format':'0x1eb061f..0x1eb06a1 directly formats current/max with%d/%d',
                     'ui_divisor':1,'bar_ratio':'current/max only',
                     'separate_other_actor_fallback':'actor-detail object+177c8/+177cc at1eb0656..0689'},
      'base_maximum':{'source':'UNIT_ATTR_LEVEL_RES_TABLE vitality_max',
                      'all14_careers_identical':True,
                      'level_runs':[[1,9,0],[10,40,24000],[41,50,32000],[51,60,40000],[61,70,48000],[71,80,56000],[81,200,64000]],
                      'combat_precision_not_applicable':True,
                      'unknown_addons':'Do not grant unowned monthly-card/other cap or recovery bonuses'},
      'continuous_prediction':{
          'function':'0x1d9fbb0','clock':'session server-time offset+f8 plus CRT time seconds',
          'enabled':'restore_sec>0',
          'next_restore_sentinel':0xFFFFFFFF,
          'sentinel_below_max':'schedule next_restore=now+restore_sec; no immediate grant',
          'due':'n=(now-next_restore)//restore_sec+1; current+=n*restore_count; clamp maximum',
          'after_due_below_max':'next_restore=now+restore_sec-((now-old_next_restore)%restore_sec)',
          'at_max':'current=maximum;next_restore=FFFFFFFF',
          'original_default_sec_and_count':'NOT RECOVERED; supplied by serverE11, not proven in local static defaults'},
      'daily_prediction':{
          'table':'world+7e0 Data.Table.VitalityRestoreCfgTable',
          'row_stride':12,'restore_time_offset':4,'restore_rate_offset':8,
          'source_row':{'iID':1,'iRestoreTime':43200,'iRestoreRate':14},
          'native_reader':'1d9fd20 sums row+8 directly for timeOfDay in[start,end)',
          'native_addition':'1d9fcef adds returned sum directly to current and clamps max; no multiply/divide by maximum in this path',
          'authoring_description':'iRestoreTime当天第几秒;iRestoreRate回复比例,最大值的比例',
          'unresolved_difference':'Authoring calls rate a proportion, while captured native predictor uses flat row value; original server percentage conversion has not been recovered.',
          'offline_catchup_limit':'Client getter handles same-day interval or previous/current day slices, not a proven authoritative arbitrary-offline-duration algorithm'},
      'production_gap':{
          'no_existing_identity_vitality_handler_at_task_start':True,
          'career_profiles':'Builds combat power/fight definitions, skipping server-only vitality_max level field',
          'item_effects':'Existing restore examples coverHP0/MP1 only, not vitality',
          'minimal_wiring':['Load per-role identity.vitality before enter; sendE11 after restoring authoritative state.',
                            'Debit current in the SAME atomic transaction as identity materials/wallet/reward changes.',
                            'After commit sendE11 absolute state; optionalE12 signed notice. Never useE12 as state update.',
                            'Apply only independently resolved original recovery policy and persist its anchor; do not refill every login.',
                            'Do not encode identity vitality throughDA3type26 or primary iStamina(root constitution).']},
      'source_sha256':sources,
      'native_evidence_sha256':hashlib.sha256(native_path.read_bytes()).hexdigest(),
      'no_runtime_access_or_state_mutation':True}
    (HERE/'vitality_native_audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'codec_opcodes':list(cases),'native_ui_divisor':1,'level130_base_max':64000,
                      'continuous_default_unresolved':True,'daily_authoring_vs_native_difference':True}))

if __name__=='__main__':main()
