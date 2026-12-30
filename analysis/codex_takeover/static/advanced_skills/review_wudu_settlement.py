"""Independent settlement edge probes using isolated temporary stores only."""
import json
from pathlib import Path
from unittest.mock import patch
from test_wudu_regeneration import RegenerationTests, ACTOR, power_values
from native_item_effects import ItemEffects


def fixture():
    case=RegenerationTests('test_expiry_recovers20pct_floor_once_with_original_absolute_wire_and_no_save_write')
    case.setUp();case.ready();case.gauge();case.mark()
    return case


def observe():
    RegenerationTests.setUpClass();result={}
    case=fixture()
    try:
        old_handler=case.rt.effect;old_powers=old_handler.powers
        replacement=ItemEffects(ACTOR,powers={9:(77,1001)})
        case.c.active[1].bag.effect_handler=replacement
        case.clock.advance(10);packets=case.rt.wudu_tracking.poll()
        assert replacement.powers[9]==(277,1001) and old_powers[9]==(0,3898)
        assert power_values(packets)==[(277,1001)]
        result['entire_effect_handler_replacement']={'old':old_powers[9],'new':replacement.powers[9],'wire':power_values(packets)}
    finally:case.doCleanups()
    case=fixture()
    try:
        old=dict(case.rt.wudu_tracking.marks);case.clock.advance(8.1)
        with patch('native_wudu_dungeon.build_buff_add',side_effect=ValueError('isolated new-mark packet failure')):
            try:case.cast(2,17121901)
            except ValueError:pass
            else:raise AssertionError('Expected injected packet failure')
        assert case.rt.wudu_tracking.marks==old and case.rt.effect.powers[9]==(0,3898)
        assert not case.gained()
        case.clock.advance(1.9);case.rt.wudu_tracking.poll()
        assert case.rt.effect.powers[9]==(779,3898) and len(case.gained())==1
        result['reimplant_add_packet_failure']={'old_mark_preserved_before_expiry':True,'no_pre_credit':True,'later_expiry_credit_once':779}
    finally:case.doCleanups()
    case=fixture()
    try:
        case.persist_hp(1);case.clock.advance(8.1);case.cast(2,17121901)
        assert case.rt.boss['hp'][0]==0 and case.rt.effect.powers[9]==(0,3898)
        assert not case.gained() and not case.rt.wudu_tracking.marks
        result['genuine_reimplant_killing_blow']={'target_dead':True,'gain':0,'marks':0}
    finally:case.doCleanups()
    case=fixture()
    try:
        case.gauge(0,4);case.clock.advance(10);packets=case.rt.wudu_tracking.poll()
        assert case.rt.effect.powers[9]==(0,4) and power_values(packets)==[]
        assert case.rt.wudu_tracking.poll()==[] and not case.rt.wudu_tracking.marks
        result['subfive_maximum_floor']={'maximum':4,'gain':0,'no_deferred_credit':True}
    finally:case.doCleanups()
    return result


if __name__=='__main__':
    out=observe()
    Path(__file__).with_name('wudu_settlement_review_probes.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(out,ensure_ascii=False,indent=2))
