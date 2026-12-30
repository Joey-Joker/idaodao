"""Existing on-disk Wudu gauge evidence only; no client access or save writes."""
import hashlib, json, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TIPS = ROOT/'static/skills/description_lua_audit.json'
CAPTURE = ROOT/'static/cultivation/runtime_20261031_222235/events.jsonl'
KNACK = ROOT/'static/jingmai/Data.Table.Acupoint.AcupointKnackTable_1265070484.xml'
LEVELS = ROOT/'static/attr_level_rows.json'


def main():
    tips = json.loads(TIPS.read_text(encoding='utf-8'))
    selected = [r for r in tips['rows'] if str(r['id']).startswith('171') and
                any(v in r['tips'] for v in ('蜃气','噬魂','蜃意'))]
    snapshot = next(x['payload']['snapshot'] for line in CAPTURE.read_text(encoding='utf-8-sig').splitlines()
                    if (x := json.loads(line)).get('payload',{}).get('kind') == 'wudu_tracking_resources')
    data = KNACK.read_text(encoding='utf-8-sig')
    original_knacks = []
    # The extracted table has native [XlsProp] attributes: preserve source,
    # rather than silently repairing it into a different XML document.
    for m in re.finditer(r'<m_vecAcupoints\s+([^>]+)>',data):
        attrs = dict(re.findall(r'(\w+)="([^"]*)"',m[1],re.S))
        if any(v in attrs.get('m_strTips','')+attrs.get('m_strAcupointName','')
               for v in ('蜃气','噬魂','飞雀')):
            original_knacks.append({'source_line':data.count('\n',0,m.start())+1,
                **{k:v for k,v in attrs.items() if k in ('m_nAcupointID','m_strAcupointName',
                    'm_strTips','m_nSkillDecoID','m_nSkillDecoIDName')}})
    levels = [r for r in json.loads(LEVELS.read_text(encoding='utf-8')) if r['career']=='AC_WUDU']
    assert len(levels)==200 and {r['attr_custom_0_restore'] for r in levels} == {'0'}
    assert '没有命中目标时回复部分消耗的蜃气' in next(r['tips'] for r in selected if r['id']==17104001)
    assert '每次噬魂蛊爆裂时回复蜃气' in next(r['tips'] for r in selected if r['id']==17131101)
    out = {
        'scope':'Original disk evidence; no core changes, process observation or gameplay state writes',
        'human_constraint':'User explicitly rejected temporary20-percent gains. Do not enable that rule or another guessed numeric substitute.',
        'sources':[{'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
                   for p in (TIPS,CAPTURE,KNACK,LEVELS)],
        'original_tooltip_byte_source':tips['summary']['source'],
        'tooltips':selected,'conditional_knack_texts':original_knacks,
        'base_regeneration':{'career':'AC_WUDU','levels':len(levels),'unique_custom0_restore_values':['0'],
            'examples':[{k:v for k,v in r.items() if k in ('career','level','attr_custom_0_max','attr_custom_0_restore')}
                        for r in levels if int(r['level']) in (1,100,130,200)]},
        'existing_capture_coverage':{'skill_ids':[r['id'] for r in snapshot['definitions']['rows']],
            'buff_ids':[r['id'] for r in snapshot['buffs']],
            'poison_group_rows':[r for r in snapshot['buffs'] if r.get('group')==171401],
            'skill_statements':[r for r in snapshot['statements'] if r['id'] in (17131101,17104301,17104001,17112001)]},
        'proved_textual_rules':[
            'Poison explodes after10sec or immediately when replanted during that window.',
            'Each explosion restores gauge; boss/player explosions restore more than other targets.',
            'Shenyi Wushuang immediately activates planted mirage/poison; exact hit count/state logic remains absent.',
            'Feique second-stage no-target hit result refunds part of consumed gauge, not a free entry cast.',
            'Feique second-stage exactly-one-target hit does50percent additional damage; this is not gauge gain.',
            'Conditional51002/19005100 Bat Wuqu voluntary shield removal restores35percent.',
            'Conditional50004/17110301 Parasite Pojun activation hitting3个以上 targets refills gauge.',
        ],
        'unknown':[
            'Numeric ordinary vs boss/player poison gauge gain; percent/max vs fixed units and rounding.',
            'Numeric Feique whiff refund and exact native second-stage completion/hit accounting.',
            'Whether target death/dispel/scene removal counts as a poison explosion (must not assume).',
            'Whether replant consumes the old poison and installs a new one vs another native chain.',
            'Whether 10sec pursuit marker and poison damage lifetime/stack semantics are identical.',
            'Exact actual group171401 members: existing capture only queried171405.',
        ],
        'next_pure_reader':'read_wudu_regeneration.js / readWuduRegenerationResources(base): six SkillData IDs17112001/17131101/17104301/17104001/17103001/17103101 + named171090 + actual Buff group171401 enumeration + all original callbacks',
    }
    (HERE/'wudu_regeneration_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Retained',len(selected),'original tooltips;',len(original_knacks),'conditional knack rows; all200 Wudu base restore0; no guessed gain enabled.')


if __name__=='__main__':main()
