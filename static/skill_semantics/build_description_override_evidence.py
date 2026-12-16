"""Build source-qualified conflict inventory from original retained resources."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_knack_semantics import resources
SPEC=(
 (3,13102101,13102120,'gaibang.pishan_qisha_current','物理长提示要求满技触发金刚碎且命中霸体目标时，该重击伤害额外提升80%。'),
 (3,13103001,13103030,'gaibang.lixian_pojun_current','非控制状态施放时调息减少15秒，后续输入沿用首段调息。'),
 (8,19170201,19108100,'shendao.yingji_wuqu_current','按物理长提示，命中单个玩家目标时伤害增加25%。'),
 (8,19170201,19108200,'shendao.yingji_qisha_current','按物理长提示，已选七杀且目标为已知非玩家时伤害乘1.5；玩家或身份未知不加本项。'),
 (8,19170201,19108300,'shendao.yingji_pojun_current','按物理长提示，鹰击长空原地释放，命中玩家目标越多伤害越高。'),
 (8,19104001,19107200,'shendao.xiao_qisha_current','按已选组长提示，对非玩家释放回满刀意、伤害提高50%，已移除目录下一击必会心；原玩家输入保留原刀意与伤害；惊羽生产、叠层和啄七杀追加伤害联动待恢复。'),
 (8,19108001,19113200,'shendao.kuang_qisha_current','按物理长提示，七杀蓄劲300ms，已知霸体目标伤害乘3.5；身体段数保留明确LOCAL，原PreCast与子阶段绑定分别保留。'),
 (8,19191001,19103020,'shendao.tianjiang_qisha_current','direct second-stage counter replaces blocking stance20%NPC reduction'),
 (8,19290001,19112100,'shendao.zhuo_wuqu_current','武曲按门派武功长提示解除自身压制，起手目标距离不超过1000cm时免刀意，超过时消耗50。'),
 (8,19290001,19112200,'shendao.zhuo_qisha_current','七杀按已选组长提示免刀意、13秒调息，取消失明和碎甲，对非玩家四倍伤害；30层惊羽追加伤害的生产链与系数待恢复。'),
 (8,19030001,19030101,'shendao.canghai_qisha_current','按物理长提示，已选七杀且真实沧海有效期间对已知非玩家伤害乘1.2，不要求破绽层数；融合来源保持单一增伤归属。'),
 (8,19030001,19030201,'shendao.canghai_pojun_current','preserve stance, actual windfire pull and stat gain replace old remove stance/CD90s'),
 (10,11121001,11111024,'conglong.pulao_wuqu_current','按物理长提示，武曲保留原字段64减调息3000ms，由选中叠加执行一次；不额外增加单体或多目标伤害。'),
 (12,11151101,11316300,'changsheng.core_wuqu_current','凤仪超过60时按本地线性规则每点减125毫秒，100点时达到门派长说明的5秒上限。'),
 (12,11151101,11316200,'changsheng.core_qisha_current','fixed15s/NPC30% with baseCD80000 replaces CD-30000 and old15%/player penalty'),
 (12,11150901,11315300,'changsheng.escape_wuqu_current','area airborne and clear Dingli-break replace old2s armor/+15 resource'),
 (12,11151401,11311300,'changsheng.blood_wuqu_current','current large NPC damage replaces old4s disorder'),
 (12,11151401,11311200,'changsheng.blood_qisha_current','current prose says Wuqu but selected Qisha applies second4s disorder;do not change selection'),
 (12,11150401,11312200,'changsheng.burst_qisha_current','惊尘寰两段对已知非玩家目标的伤害各乘2.7。'),
 (12,11150702,11313300,'changsheng.right_wuqu_current','掠瑶台两式的定力伤害乘1.5。'),
 (12,11151601,11314200,'changsheng.high_qisha_current','织绮云四段对已知非玩家目标的伤害各乘2。'),
 (8,19108001,19113100,'shendao.kuang_wuqu_current','current actual target flaw consumption and suppression replace old broken/airborne and Canghai extra pre-charge slash'),
)
# 固定历史短合同及其旧哈希；现行合同文案取各物理行的长提示。
SHORT_CONTRACT_HISTORY={
 19107200:('next actual attack critical replaces old NPC multiplier/stacks',
  '772fa7622cb1c65921f93ebf3a11183adf660825114118979e4f4fac1be0fea1'),
 19112200:('base cost50/CD28000, blind/armor retained, team critdamage+.1/30s replaces free/CD13/NPC4',
  '01bd8345d89ec48a0ac35b1ea7dacf6f50c42a896546448c5583de9feb1225e1'),
 19112100:('all-removable negative cleanse replaces narrow suppression/near no-cost',
  'a556e9ea0f60428fec757a80851e8bfe5c0861ebecd7f42ba5cc7311847cefad'),
 13103030:('current actual uncontrolled CD-15000 and drinking replaces obsolete Category1/4 Other predicate plus AddBuff1300092000','af1cce7c5291b573cd5d6947ab4efb9491010a4a23bde98b8c09ac80ebf74e0b'),
 13102120:('crit+.5 and per-cast armor replaces conditional+.2','f5e99784eb14be554bebf08720d323efdcc44e00e23bb0cb0cc1952181b918e4'),
 11316300:('over60 max10000ms reduction replaces max5000',
  '6e7e701e29c1abfc0d26c797fafea1eaec606fbe0fb4cbdbc036ed22ab3ed8d2'),
 11312200:('NPC total2 replaces +170%',
  'dd76abefac535c5268664e98e8a915334bf4733cd3a37f39fd4cb90f8ceefe4d'),
 11313300:('Dingli1.3 replaces old1.5',
  'a483d88fc3664962614edc7419d3519dede9465f2db7ed0a40d03016f1fe6b8d'),
 11314200:('NPC1.5 replaces old2',
  '4d4deb43e130f39929c757ea25273d97b90616bc4df50a54ef0b9024d3c5781c'),
 19108100:('faster followup replaces old single-player damage',
  '6ae765f8c84e4c2ce365a1db960df2899a4d50fdd53bd2cf8d3054f38f901acc'),
 19108300:('reduce Kuang cooldown on actual hit replaces stationary multi-player damage',
  'e11a76dd80c7dc6d14e03b980a0067468f15bd544f2f5209cfba9f1173bcece1'),
 19108200:('all-target damage+25% replaces NPC+50%',
  '2a0060e97b47f74319d1a0a6bc6351fee45b22679545e3c8e94f1e36697b86dd'),
 19113200:('charge300ms plus local shorter channel and boss total3 replace legacy3.5',
  '59aa0f59c01402e597295acf76024770b515bfd2d5917fc2b36b827e3ca093db'),
 19030101:('needs actual three target flaws for NPC20%',
  '20852c6fbd0dfd0941b962f5ca9a0cbb6c100bf2e87aec32d36c54e112046f1a'),
 11111024:('actual single-target damage+30% replaces CD-3000',
  '5533ddc8257bfa727ed64090396580698be5bcf585d5acede1e7ad59fd3ce4d1'),
}
def blob(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def sha(v):return hashlib.sha256(blob(v).encode()).hexdigest()
def build():
 r=resources();c=r['catalog'];knpath=ROOT/'static/knack/catalog.json';kn=json.loads(knpath.read_bytes());current=kn['tables']['KnackCfgTable'];out=[]
 for career,root,gid,owner,policy in SPEC:
  contract=next(a for a in current if a.get('iSkillDecoID')==gid)
  contract_sha256=sha(contract)
  if gid in SHORT_CONTRACT_HISTORY:
   old_policy,old_sha256=SHORT_CONTRACT_HISTORY[gid]
   if contract_sha256!=old_sha256:raise ValueError('Historical short contract changed: '+str(gid))
  for did in c['groups'][str(gid)]:
   definition=c['definitions'][str(did)];tail=r['tails'][str(did)];frames=[]
   if definition['group_id']!=gid:raise ValueError('Exact conflict row belongs to another group')
   # Exact field68 known replacement: Pishan two conditionalCrit+.2 and
   # Kuang body ReadingTime1000. Keep Kuang ChangeSkillBehavior19108401.
   suppress=list(definition['fields'])
   if did==19113202:suppress=[72]
   if did==11111024:suppress=[]
   for field,name in((55,'NeedsCostExtraFunc'),(62,'NeedsStatusFunc'),(68,'PreCastFunc'),(71,'LogicFunc')):
    if field not in definition['fields']:continue
    for f in tail['functions'][name]['frames']:
     frames.append(dict(field=field,function=name,index=f['index'],sha256=sha(f),frame=f,
      suppressed=field in suppress))
   collateral=[f for f in definition['fields']if f not in suppress]
   required=[owner]
   if collateral:required += ['restore_original_field:%s:%s'%(did,f)for f in collateral]
   row=dict(career=career,root=root,group_id=gid,row_id=did,fields=definition['fields'],
    suppressed_fields=suppress,type=definition['type'],target_groups=definition['level_group_ids'],
    definition_sha256=sha(definition),tail_sha256=sha(tail),source_rows=definition['sources'],
    legacy_tips=tail['tips'],legacy_cd=tail['cd_length']if 64 in definition['fields']else None,
    legacy_frames=frames,legacy_field72_payload='UNCAPTURED_NOT_PARSED'if 72 in definition['fields']else None,
    legacy_prefix_numeric=definition['numeric_prefix'],wire_collateral_fields=collateral,
    required_owners=required,current_contract=contract,current_contract_sha256=contract_sha256,
    current_policy=policy,server_owner=owner)
   if gid in SHORT_CONTRACT_HISTORY:
    selected_tip=r['tails'][str(gid)]['tips'] if gid==19112200 else tail['tips']
    row['current_contract']=dict(contract,szKnackTips=selected_tip)
    row['current_contract_sha256']=old_sha256
    row['historical_short_contract']=dict(current_contract=contract,current_policy=old_policy,
     current_contract_sha256=old_sha256,status='historical_catalog_short_tip_before_long_description_alignment_20261125')
    row['current_contract_sha256_scope']='historical_short_contract.current_contract；保留原哈希，不代表现行长合同哈希或本轮行为验证。'
    row['current_contract_authority']='门派武功悬停入口按已选组ID读取组主行tips；子行物理字段仍按原组合展开。各行legacy_tips保留其原文，现行合同取组主行长提示。'
   out.append(row)
 return dict(schema='source-qualified-description-overrides-v1',gate='_description_semantics_enabled is True',
  scope=str(len(SPEC))+' selected contradictory current-description groups;not an all14career conflict-complete claim',
  source_files=[dict(path='static/knack/catalog.json',sha256=hashlib.sha256(knpath.read_bytes()).hexdigest()),
   dict(path='static/knack/deco_groups.json',sha256=r['source_sha256'])],rules=out,
  guardrails=['Selection/committed decorator IDs never modified.','Unknown PENETRATION field72 payload is not parsed or claimed executed.',
   'Wire candidate withheld until every exact server owner plus collateral field owner is supplied.',
   'No raw skill/buff ID invented;all provenance retained from two hash-validated physical copies.'])
if __name__=='__main__':
 r=build();p=ROOT/'static/skill_semantics/description_override_evidence.json';p.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n','utf8')
 print(json.dumps(dict(groups=len(SPEC),physical_rows=len(r['rules'])),ensure_ascii=False))
