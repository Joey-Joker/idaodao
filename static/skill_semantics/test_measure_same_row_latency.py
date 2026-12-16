import tempfile
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from static.skill_semantics import measure_same_row_latency as measure


class SameRowLatencyTests(unittest.TestCase):
    def test_paired_run_alternates_order_and_restores_current_function(self):
        sequence=SimpleNamespace()
        before=lambda:None
        current=lambda:None
        order=[]

        def sample(number):
            mode='before'if sequence._row_stamp is before else'current'
            order.append((number,mode))
            return dict(number=number,route_ms=1 if mode=='before'else 2,poll_ms=3,hit_ms=4,total_ms=8,
                outcome={'damage':[123],'packet_sha256':'same'},after_store_sha256='same-store')

        warmups,pairs=measure.run_paired(sequence,before,current,sample,2,2)
        self.assertEqual([(number,mode)for number,mode in order],
            [(0,'before'),(0,'current'),(1,'current'),(1,'before'),
             (0,'before'),(0,'current'),(1,'current'),(1,'before')])
        self.assertEqual([pair['order']for pair in warmups+pairs],
            [['before','current'],['current','before'],['before','current'],['current','before']])
        self.assertTrue(all(pair['before_result_sha256']==pair['current_result_sha256']for pair in pairs))
        self.assertIs(sequence._row_stamp,current)

    def test_paired_run_rejects_different_outcome_and_restores_current(self):
        sequence=SimpleNamespace()
        before=lambda:None
        current=lambda:None

        def sample(number):
            mode='before'if sequence._row_stamp is before else'current'
            return dict(outcome={'damage':[1 if mode=='before'else 2]},after_store_sha256='same-store')

        with self.assertRaisesRegex(AssertionError,'Outcome differs'):
            measure.run_paired(sequence,before,current,sample,1,0)
        self.assertIs(sequence._row_stamp,current)

    def test_ast_loader_extracts_saved_function_and_source_hashes(self):
        with tempfile.TemporaryDirectory()as folder:
            path=Path(folder)/'sequence.txt'
            path.write_text('def _row_stamp(value):\n    return marker + value\n',encoding='utf8')
            sequence=SimpleNamespace(marker=3)
            function,metadata=measure.row_stamp_from(path,sequence)
        self.assertEqual(function(4),7)
        self.assertEqual(len(metadata['container_sha256']),64)
        self.assertEqual(len(metadata['function_sha256']),64)

    def test_compare_keeps_compatibility_with_existing_report_shapes(self):
        with tempfile.TemporaryDirectory()as folder:
            path=Path(folder)/'prior.json'
            path.write_text(json.dumps(dict(samples=[dict(outcome={'damage':[1]})],
                statistics_ms={key:{'p50':10}for key in('route_ms','poll_ms','hit_ms','total_ms')})),encoding='utf8')
            report=dict(samples=[dict(outcome={'damage':[1]})],
                statistics_ms={key:{'p50':5}for key in('route_ms','poll_ms','hit_ms','total_ms')})
            measure.compare_report(report,path)
        self.assertTrue(report['baseline_outcomes_equal'])
        self.assertEqual(report['statistics_reduction']['route_ms'],0.5)


if __name__=='__main__':
    unittest.main()
