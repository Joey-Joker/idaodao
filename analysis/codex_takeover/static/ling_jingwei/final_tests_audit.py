from pathlib import Path
p=Path('analysis/codex_takeover/static/ling_jingwei/test_jingwei_catalog.py')
s=p.read_text(encoding='utf8').replace("if __name__=='__main__'",''' def test_breakdown_uses_exact_resource_reward_and_count(self):
  original={'bag':{'101':3}}
  plan=quote({'level':130},original,{'action':'breakdown','pieces':[{'piece':101,'count':2}]},0)
  self.assertEqual(plan['progress']['bag'],{'101':1})
  self.assertEqual(plan['grants'],[{'template_id':45100001,'count':2,'flags':1}])
  self.assertEqual(plan['costs'],{});self.assertEqual(original,{'bag':{'101':3}})
  with self.assertRaises(ValueError):quote({'level':130},original,{'action':'breakdown','pieces':[{'piece':101,'count':4}]},0)
if __name__=='__main__' ''');p.write_text(s,encoding='utf8')
p=Path('analysis/codex_takeover/static/ling_jingwei/AUDIT.txt');s=p.read_text(encoding='utf8').replace('尚须恢复虚实符额外生成概率、初始子词条去重规则、iLingli计算后才可完整forge成功。','''初始原服务端抽法不可由客户端确认；root已授权显式OFFLINE本地重建策略：
  原pool权重、原固定词条品质/数量、原iDefaultWeight；allowed组内不放回抽取，
  先抽高品质再抽低品质；蓄势符原参数8/32/60作为百分制分子、分母100是本地设计。
  不将此策略冒充原服务端。quote仅开放所有可能输出均为已鉴定GREEN/BLUE的选项。
  每件实际功力必须由根层lingshi_power_for_skills按原AddAttr计算，缺失即拒绝；不填假0。
  206D结果需创建和同步真实ext5装备之后用分配的SID构造，最多30件，已CPU验证。
  iLingli为功力缓存：原错误文本明确称“灵势功力”，原consumer从物件+1E5显示。
  identified=0显示???，>0显示真实功力，创建已鉴定物件用1。
  主/子属性展示倍率=1+refine/10000（2908E84..98、2908F26..35）。''')
s+='''
追加实现 2026-10-30
  灵势明确enum注册4B7D5D8..4B7DA2C：quality1..4、entryQuality1..5、slot0..11。
  native_lingshi_catalog enum_quality/enum_slot/validate_template_item交叉校验原表域。
  quote forge返回逐件ext5完整grants与response_after_grants描述，由root统一事务赋SID。
  纯业务测试使用受控功力计算stub，仅验证数据流，绝不作为游戏原功力。
  经纬named quote新增方案创建、改名、删除、切换（棋子守恒），及按原表分解奖励。
  数字UI字段仍须根层现场核对；方案index标准化为0-based，切换不复制棋子。
  tests: jingwei_protocol4，lingshi_protocol4，catalog5，jingwei_catalog6，共19项。
''';p.write_text(s,encoding='utf8')
