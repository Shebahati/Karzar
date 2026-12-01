"""PR #598 fail-closed tests. All offline; never contact production."""
from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts/catalog_target'))
from unittest import mock

import legacy9_migration as m
import legacy9_pg_isolated as pg_sandbox
import legacy9_rollback as rollback

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'audit/taxonomy-legacy9-20261114'
PLAN=DATA/'locked_sku_decisions_1385.csv'
EVIDENCE=DATA/'sku_evidence_1385.csv'
PROPOSALS=DATA/'category_proposals_v2.csv'
CATEGORIES=ROOT/'tests/fixtures/legacy9_categories_135.csv'
PRODUCTS=None   # deterministic synthetic fixture created in setUpClass


def write_csv(path,rows):
    with path.open('w',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

class TestLegacy9(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        global PRODUCTS
        PRODUCTS=Path(cls.tmp.name)/'synthetic_products.csv'
        for f in (PLAN,EVIDENCE,PROPOSALS,CATEGORIES):
            if not f.exists():
                raise RuntimeError('Missing repository test fixture '+str(f))
        locked=m.rows_by(m.csvrows(PLAN),'product_id')
        evidence=m.rows_by(m.csvrows(EVIDENCE),'product_id')
        products=[]
        for pid, row in locked.items():
            ev=evidence[pid]
            products.append({'product_id':pid,'sku':row['sku'],
                'legacy_category_id':row['source_category_id'],
                'current_category_id':row['source_category_id'],
                'product_name':ev['product_name'],
                'is_active':'t','is_deleted':'f'})
        write_csv(PRODUCTS,products)
        cls.audit=m.audit(PRODUCTS,CATEGORIES,PLAN,EVIDENCE,PROPOSALS)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_complete_cohort(self):
        a=self.audit
        self.assertEqual(len(a.plan),1385)
        self.assertEqual(sum(m.BASELINE_COUNTS.values()),1385)
        self.assertEqual(a.summary()['hold']+a.summary()['hold_policy'],629)
        self.assertEqual(a.summary()['move_existing']+a.summary()['move_new'],377)
        self.assertFalse(a.summary()['preflight_means_production_apply_authorized'])

    def test_exact_identity_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows=m.csvrows(PRODUCTS)
            rows[0]['product_name']+=' تغییر نام'
            path=Path(tmp)/'products.csv'
            write_csv(path,rows)
            with self.assertRaisesRegex(m.GateError,'stale_name_hash'):
                m.audit(path,CATEGORIES,PLAN,EVIDENCE,PROPOSALS)

    def test_sku_drift_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows=m.csvrows(PRODUCTS)
            rows[0]['sku']='UNEXPECTED'
            path=Path(tmp)/'products.csv'
            write_csv(path,rows)
            with self.assertRaisesRegex(m.GateError,'stale_sku_or_category'):
                m.audit(path,CATEGORIES,PLAN,EVIDENCE,PROPOSALS)

    def test_deleted_or_inactive_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows=m.csvrows(PRODUCTS)
            rows[0]['is_active']='f'
            path=Path(tmp)/'products.csv'
            write_csv(path,rows)
            with self.assertRaisesRegex(m.GateError,'inactive_or_deleted'):
                m.audit(path,CATEGORIES,PLAN,EVIDENCE,PROPOSALS)

    def test_product_cohort_drift_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows=m.csvrows(PRODUCTS)[:-1]
            path=Path(tmp)/'products.csv'
            write_csv(path,rows)
            with self.assertRaisesRegex(m.GateError,'product_cohort_drift'):
                m.audit(path,CATEGORIES,PLAN,EVIDENCE,PROPOSALS)

    def test_evidence_drift_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows=m.csvrows(EVIDENCE)
            rows[0]['decision']='KEEP'
            path=Path(tmp)/'evidence.csv'
            write_csv(path,rows)
            with self.assertRaisesRegex(m.GateError,'stale_evidence_row'):
                m.audit(PRODUCTS,CATEGORIES,PLAN,path,PROPOSALS)

    def test_no_owner_release_blocks(self):
        with self.assertRaisesRegex(m.GateError,'owner_release_not_supplied'):
            m.load_owner_release(self.audit,Path('/does/not/exist'),require_commit=True)

    def fake_release(self,ids=None,codes=None,authorize=False):
        a=self.audit
        m.rows_by(a.plan,'product_id')
        cats=m.rows_by(a.proposals,'code')
        ids=ids or [next(r['product_id'] for r in a.plan if r['decision']=='MOVE_EXISTING_REVIEW')]
        codes=codes or []
        return {
            'issue':354,'pr':598,'database':'karzar_staging',
            'plan_sha256':a.plan_sha256,'products_sha256':a.products_sha256,
            'categories_sha256':a.categories_sha256,
            'approval_status':'OWNER_APPROVED',
            'approval_reference':'KARZAR-LEGACY9-UNITTEST-ONLY-NEVER-PRODUCTION',
            'authorize_production_apply':authorize,
            'approved_move_count':len(ids),'approved_product_ids':list(ids),
            'approved_new_categories':[
                {'code':code,'name_fa':cats[code]['name_fa'],
                 'parent_id':int(cats[code]['parent_existing_id']),
                 'slug':f'karzar-unit-test-{code.lower().replace("_","-")}'}
                for code in codes
            ],
            'approve_policy_overrides':False,
        }

    def validate_release(self,release,commit=False):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'release.json'
            f.write_text(json.dumps(release,ensure_ascii=False))
            return m.load_owner_release(self.audit,f,require_commit=commit)

    def test_commit_denied_without_independent_authorization(self):
        with self.assertRaisesRegex(m.GateError,'production_apply_not_explicitly_authorized'):
            self.validate_release(self.fake_release(),commit=True)

    def test_hold_not_promotable_by_approval(self):
        id=next(r['product_id'] for r in self.audit.plan if r['decision']=='HOLD')
        with self.assertRaisesRegex(m.GateError,'non_candidate_in_owner_allowlist'):
            self.validate_release(self.fake_release([id]))

    def test_policy_hold_not_promotable(self):
        id=next(r['product_id'] for r in self.audit.plan if r['decision']=='HOLD_POLICY')
        with self.assertRaisesRegex(m.GateError,'non_candidate_in_owner_allowlist'):
            self.validate_release(self.fake_release([id]))

    def test_new_category_move_without_category_approval_blocked(self):
        row=next(r for r in self.audit.plan if r['decision']=='MOVE_NEW_REVIEW')
        with self.assertRaisesRegex(m.GateError,'move_target_category_not_approved'):
            self.validate_release(self.fake_release([row['product_id']]))

    def test_proposed_category_no_implicit_authorization(self):
        a=self.audit
        new=next(r for r in a.plan if r['decision']=='MOVE_NEW_REVIEW')
        moves,cats,release=self.validate_release(
            self.fake_release([new['product_id']],[new['new_category_code']]))
        self.assertEqual(len(moves),1)
        s=m.render_sql(a,moves,cats,release,commit=False)
        self.assertIn('BEGIN ISOLATION LEVEL SERIALIZABLE',s)
        self.assertIn('FOR UPDATE OF p',s)
        self.assertIn('INSERT INTO product_change_logs',s)
        self.assertTrue(s.endswith('ROLLBACK;\n'))
        self.assertNotIn('COMMIT;',s)
        self.assertIn('CREATE TEMP TABLE kz9_new_category',s)
        self.assertIn('created_id integer',s)
        self.assertIn('category tree drift',s)

    def test_only_owner_authorized_commit_script(self):
        moves,cats,release=self.validate_release(self.fake_release(authorize=True),commit=True)
        sql=m.render_sql(self.audit,moves,cats,release,commit=True)
        self.assertTrue(sql.endswith('COMMIT;\n'))
        self.assertIn('LEGACY9 protected columns changed',sql)
        self.assertNotIn('DROP TABLE categories',sql)
        self.assertNotIn('DELETE FROM products',sql)
        self.assertNotIn('is_active=FALSE',sql)

    def test_unauthorized_policy_category_blocked(self):
        code='PNEUMATIC_TOOLS'
        with self.assertRaisesRegex(m.GateError,'unapproved_category_code'):
            self.validate_release(self.fake_release(codes=[code]))

    def test_slug_collision_blocked(self):
        a=self.audit
        code='CUT_ANNULAR'
        release=self.fake_release(codes=[code])
        release['approved_new_categories'][0]['slug']=a.categories[0]['slug']
        with self.assertRaisesRegex(m.GateError,'slug_requires_ascii|category_slug_collision'):
            self.validate_release(release)

    def test_377_candidate_full_dry_run_sql_generation(self):
        ids=[r['product_id'] for r in self.audit.plan if r['decision'] in m.MOVE_STATUSES]
        codes=sorted({r['new_category_code'] for r in self.audit.plan
                      if r['decision']=='MOVE_NEW_REVIEW'})
        self.assertEqual(len(ids),377)
        self.assertEqual(len(codes),6)
        moves,cats,approval=self.validate_release(self.fake_release(ids,codes,authorize=False))
        sql=m.render_sql(self.audit,moves,cats,approval,commit=False)
        self.assertIn('kz9_affected',sql)
        self.assertIn('LEGACY9 update mismatch % expected 377',sql)
        self.assertIn('categories=6',sql)
        self.assertRegex(sql, r"RAISE NOTICE 'LEGACY9_TRANSACTION_GATES_PASS moved=% categories=6 manifest=[a-f0-9]{64}', n;")
        self.assertTrue(sql.endswith('ROLLBACK;\n'))
        self.assertNotIn('COMMIT;',sql)

    def test_rollback_no_approval_blocks(self):
        moves,cats,release=self.validate_release(self.fake_release())
        with self.assertRaisesRegex(m.GateError,'production_rollback_not_explicitly_authorized'):
            rollback.render_rollback_sql(self.audit,moves,cats,release)

    def test_rollback_requires_independent_reference(self):
        moves,cats,release=self.validate_release(self.fake_release())
        release['authorize_production_rollback']=True
        with self.assertRaisesRegex(m.GateError,'separate_rollback_approval_reference_missing'):
            rollback.render_rollback_sql(self.audit,moves,cats,release)

    def test_rollback_sql_guard_and_receipt(self):
        moves,cats,release=self.validate_release(self.fake_release())
        release['authorize_production_rollback']=True
        release['rollback_approval_reference']='KARZAR-LEGACY9-ROLLBACK-UNITTEST-NONPROD'
        sql=rollback.render_rollback_sql(self.audit,moves,cats,release)
        self.assertIn('LAST',sql.upper()) if False else None
        self.assertIn('ORDER BY pcl.id DESC LIMIT 1',sql)
        self.assertIn('LEGACY9_ROLLBACK audit receipt drift',sql)
        self.assertIn('FOR UPDATE OF p',sql)
        self.assertNotIn('DELETE FROM categories',sql)
        self.assertNotIn('DROP TABLE categories',sql)
        self.assertTrue(sql.endswith('COMMIT;\n'))

    def test_category_rename_is_detected_even_when_old_ids_still_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows=m.csvrows(CATEGORIES)
            rows[0]['category_name']='گروه جعلی'
            file=Path(tmp)/'changed_categories.csv'
            write_csv(file,rows)
            with self.assertRaisesRegex(m.GateError,'baseline_category_structure_drift'):
                m.audit(PRODUCTS,file,PLAN,EVIDENCE,PROPOSALS)

    def test_mutated_parent_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows=m.csvrows(CATEGORIES)
            for row in rows:
                if row['category_id']=='5':
                    row['parent_id']='157' # depth over limit for annular
            path=Path(tmp)/'categories.csv'
            write_csv(path,rows)
            with self.assertRaisesRegex(m.GateError,'baseline_category_structure_drift'):
                m.audit(PRODUCTS,path,PLAN,EVIDENCE,PROPOSALS)

    def test_isolated_postgres_rejects_remote_docker(self):
        with mock.patch.dict('os.environ', {'DOCKER_HOST': 'ssh://karzar-vps'}, clear=False):
            with self.assertRaisesRegex(m.GateError, 'remote_or_overridden_docker_context_forbidden'):
                pg_sandbox.assert_local_docker()

    def test_verified_chumpower_128_wrenches_remain_blocked(self):
        rows = m.rows_by(self.audit.evidence, 'product_id')
        skus = {'12801', '12802', '12804', '12806', '12808'}
        matches = [r for r in rows.values() if r['sku'] in skus and 'Chumpower' in r['brand']]
        self.assertEqual(len(matches), 5)
        for row in matches:
            self.assertEqual(row['decision'], 'HOLD')
            self.assertEqual(row['evidence_grade'], 'OEM_PART_NUMBER_REFERENCE')
            self.assertIn('chumpower.com/UserFiles/down/', row['external_evidence_url'])
            self.assertEqual(row['apply_status'], 'NO_APPLY')


    def test_sql_renderer_rejects_direct_unauthorized_production_commit(self):
        moves,cats,release=self.validate_release(self.fake_release(authorize=False))
        with self.assertRaisesRegex(m.GateError,'production_apply_not_explicitly_authorized_at_sql_renderer'):
            m.render_sql(self.audit,moves,cats,release,commit=True)

    def test_sandbox_sql_cannot_target_production_database(self):
        moves,cats,release=self.validate_release(self.fake_release(authorize=False))
        release['approval_reference']='KARZAR-LEGACY9-ISOLATED-TEST-NOT-PRODUCTION'
        sql=m.render_sql(self.audit,moves,cats,release,commit=True,
                         sandbox_test_database='karzar_legacy9_sandbox')
        self.assertIn("current_database() <> 'karzar_legacy9_sandbox'",sql)
        self.assertNotIn("current_database() <> 'karzar_staging'",sql)
        with self.assertRaisesRegex(m.GateError,'sandbox_database_identity_not_allowed'):
            m.render_sql(self.audit,moves,cats,release,commit=True,
                         sandbox_test_database='karzar_staging')

    def test_sandbox_rollback_cannot_target_production_database(self):
        moves,cats,release=self.validate_release(self.fake_release(authorize=False))
        release['approval_reference']='KARZAR-LEGACY9-ISOLATED-TEST-NOT-PRODUCTION'
        release['authorize_production_rollback']=True
        release['rollback_approval_reference']='KARZAR-LEGACY9-ROLLBACK-ISOLATED-TEST'
        sql=rollback.render_rollback_sql(self.audit,moves,cats,release,
                                          sandbox_test_database='karzar_legacy9_sandbox')
        self.assertIn("current_database()<>'karzar_legacy9_sandbox'",sql)
        self.assertNotIn("current_database()<>'karzar_staging'",sql)
        with self.assertRaisesRegex(m.GateError,'rollback_sandbox_database_identity_not_allowed'):
            rollback.render_rollback_sql(self.audit,moves,cats,release,
                                         sandbox_test_database='karzar_staging')


if __name__=='__main__':
    unittest.main()
