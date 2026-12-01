"""PR598 fresh rebase: offline security regression tests (no DB, SSH, SQL)."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'/'catalog_target'))
import legacy9_migration as legacy
import legacy9_step9_fresh_rebase as fresh


class FreshRebaseSafetyTests(unittest.TestCase):
    def test_soft_deleted_and_name_drift_events(self):
        name='new title'
        oldname='old title'
        def digest(x):
            return hashlib.sha256(x.encode('utf8')).hexdigest()
        hist=SimpleNamespace(
            products_by_id={'11':{},'12':{}},
            plan=[
              {'product_id':'11','sku':'ABC','source_category_id':'116','name_sha256':digest(oldname)},
              {'product_id':'12','sku':'XYZ','source_category_id':'117','name_sha256':digest('same')},
            ])
        live={
          '11':{'sku':'ABC','current_category_id':'116','product_name':name,'is_deleted':'f','is_active':'t'},
          '12':{'sku':'XYZ','current_category_id':'117','product_name':'same','is_deleted':'t','is_active':'f'},
        }
        events=fresh.events_against_historical(hist,live,{11})
        self.assertEqual([(x['product_id'],x['field']) for x in events],
                         [('11','NAME_HASH'),('12','SOFT_DELETED'),('12','NOT_ACTIVE')])
        self.assertEqual(events[0]['approval'],'APPROVED_550')
        self.assertEqual(events[1]['approval'],'PROTECTED_835')

    def test_refuse_unrecognized_boolean(self):
        with self.assertRaisesRegex(legacy.GateError,'bad_bool'):
            fresh.istrue('unknown')

    def test_refuse_missing_fresh_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/'SUMMARY.json').write_text(json.dumps({'status':'PASS'}),encoding='utf-8')
            with self.assertRaisesRegex(legacy.GateError,'wrong_fresh_receipt'):
                fresh.validate_receipts(root,root)

    def test_refuse_output_overwrite_before_any_io(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            with self.assertRaisesRegex(legacy.GateError,'output_already_exists'):
                fresh.run(p,p,p,p)

    def test_only_review_contract_and_no_external_execution(self):
        src=Path(fresh.__file__).read_text(encoding='utf-8')
        for forbidden in ['subprocess.', 'psycopg', 'psql ', 'docker exec', 'COMMIT;', 'git push', 'ssh_run(']:
            self.assertNotIn(forbidden, src)
        self.assertIn("'production_apply_authorized':False",src)
        self.assertIn("'sql_emitted':False",src)

if __name__=='__main__':
    unittest.main()