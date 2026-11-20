#!/usr/bin/env python3
"""PR598 Step 9: offline, fail-closed, non-authorizing current-only rebase.

Reads an owner-approved frozen review overlay, the verified Nov17 baseline,
AND the complete Nov18 repeatable-read forensic folder. Never connects to a
DB, executes SQL, edits Git, or grants production APPLY authority.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys
import tempfile

import legacy9_migration as legacy
from legacy9_step9_overlay import review_overlay

FRESH_REQUIRED = (
    '01_CURRENT_ALL_CATEGORIES.csv',
    '02_CURRENT_LOCKED_IDS_WITH_DELETIONS.csv',
    '03_CURRENT_NONDELETED_LEGACY_9.csv',
    '04_PRODUCT_DRIFT_EVENTS.csv',
    '05_CATEGORY_SEMANTIC_DIFFS.csv',
    '06_NEW_CATEGORY_COLLISIONS.csv',
)
FRESH_SHA = {
    '01_CURRENT_ALL_CATEGORIES.csv': '3a365483e73583e4f4c331f6f038ec06bc4022583d011f2089de14bb20da4ffe',
    '02_CURRENT_LOCKED_IDS_WITH_DELETIONS.csv': '2749d41cbd0cb6047e18d4fd348b04d97618caf10b574c1f47db0953d6fcbf21',
    '03_CURRENT_NONDELETED_LEGACY_9.csv': '3624df3835a86caf5d5576af4cd7ef370432a91f15dc89a7fe9bda0cf83db252',
    '04_PRODUCT_DRIFT_EVENTS.csv': '083ca4faa5df865eba65bd3ab63df3f83c8d47a9692475cfb058326ae2dc8b04',
    '05_CATEGORY_SEMANTIC_DIFFS.csv': '82cb8fae5f221f9cf0594e923eda44d1252c3fe05a91351eb003ae45b81e733f',
    '06_NEW_CATEGORY_COLLISIONS.csv': '9c3a17e0a92d838824b2fbc548de0e9775d5a049cfd5bdb8d49f9d8db7d5b478',
}
BASE_PRODUCT_SHA = '200c8e1bda17c39f0dcf1378df10f6f2bdd421e921a413d0ea93483beb69695d'
BASE_CATEGORY_SHA = '13872d8ab0957c0e57194cc31901b4bebed1271c880710dc790929c538c08a86'
SYSTEM_ID = '7664189378775347234'
BRANCH = 'fix/issue-354-legacy9-taxonomy-resolution'
SOURCE_PR_HEAD = 'a81add12c34ebf8c0b57adeef40f80ce15998603'
EXCLUDED_APPROVED = {4295, 4300, 4326, 4328, 4361, 4362, 4363, 4370}


def gate(test: bool, message: str) -> None:
    if not test:
        raise legacy.GateError('fresh_rebase_' + message)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def index(rows: list[dict[str, str]], key: str):
    return legacy.rows_by(rows, key)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def istrue(value: str) -> bool:
    gate(str(value).lower() in ('true','false','t','f','1','0'), 'bad_bool')
    return str(value).lower() in ('true','t','1')


def validate_receipts(folder: Path, baseline: Path) -> dict:
    summary = read_json(folder/'SUMMARY.json')
    proof = summary.get('read_only_proof') or {}
    gate(summary.get('status') == 'BLOCKED_LIVE_DRIFT_NO_APPLY'
         and summary.get('mode') == 'FRESH_LIVE_SINGLE_REPEATABLE_READ_READ_ONLY'
         and summary.get('production_write') is False
         and summary.get('authorized_production_apply') is False
         and summary.get('pr') == 598 and summary.get('pr_head') == SOURCE_PR_HEAD,
         'wrong_fresh_receipt')
    gate(proof.get('database') == 'karzar_staging'
         and proof.get('user') == 'karzar_staging'
         and proof.get('system_id') == SYSTEM_ID
         and proof.get('transaction_read_only') == 'on'
         and proof.get('isolation') == 'repeatable read'
         and proof.get('ssh_hostname') == 'srv5944957438', 'wrong_db_or_readonly_proof')
    gate(summary.get('historical_locked_rows') == 1385
         and summary.get('live_locked_id_rows_returned') == 1385
         and summary.get('live_non_deleted_in_old_nine_categories') == 1365
         and summary.get('live_categories') == 135
         and summary.get('row_drift_event_count') == 355
         and summary.get('row_drift_by_kind') == {'SOFT_DELETED':20,'NOT_ACTIVE':20,'NAME_HASH':315}
         and summary.get('category_semantic_drift_events') == 0
         and summary.get('candidate_new_leaf_collisions') == 0
         and summary.get('new_live_ids_in_old_categories') == 0, 'unexpected_fresh_census')
    for name in FRESH_REQUIRED:
        gate(sha(folder/name) == FRESH_SHA[name]
             and summary.get('files_sha256',{}).get(name) == FRESH_SHA[name],
             'fresh_file_sha_mismatch:'+name)
    gate(sha(baseline/'02_LOCKED_1385_PRODUCTS.csv') == BASE_PRODUCT_SHA
         and sha(baseline/'01_ALL_CATEGORIES.csv') == BASE_CATEGORY_SHA,
         'nov17_baseline_mismatch')
    original = read_json(baseline/'SUMMARY.json')
    gate(original.get('result') == 'PASS'
         and original.get('product_drift_events') == 0
         and original.get('category_drift_events') == 0
         and (original.get('read_only_proof') or {}).get('transaction_read_only') == 'on',
         'nov17_baseline_receipt_invalid')
    return summary


def events_against_historical(historical: legacy.Audit, live: dict, approved: set[int]) -> list[dict]:
    out = []
    def add(pid, field, old, current):
        out.append({'product_id':str(pid),
                    'approval':'APPROVED_550' if int(pid) in approved else 'PROTECTED_835',
                    'field':field, 'old':str(old), 'current':str(current)})
    oldplan = index(historical.plan, 'product_id')
    for pid in sorted(historical.products_by_id, key=int):
        plan = oldplan[pid]
        current = live.get(pid)
        if current is None:
            add(pid,'HARD_MISSING_OR_ID_NOT_RETURNED','PRESENT','MISSING')
            continue
        if istrue(current['is_deleted']):
            add(pid,'SOFT_DELETED','false',current['is_deleted'])
        if current['sku'] != plan['sku']:
            add(pid,'SKU',plan['sku'],current['sku'])
        if current['current_category_id'] != plan['source_category_id']:
            add(pid,'CATEGORY',plan['source_category_id'],current['current_category_id'])
        new_hash = hashlib.sha256(current['product_name'].encode('utf-8')).hexdigest()
        if new_hash != plan['name_sha256']:
            add(pid,'NAME_HASH',plan['name_sha256'],new_hash)
        if not istrue(current['is_active']):
            add(pid,'NOT_ACTIVE','true',current['is_active'])
    return out


def csv_write(path: Path, rows: list[dict[str,str]]):
    gate(bool(rows), 'empty_csv_output')
    with path.open('w', encoding='utf-8', newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]), extrasaction='raise')
        w.writeheader(); w.writerows(rows)


def run(repo: Path, baseline: Path, fresh: Path, output: Path) -> dict:
    gate(not output.exists(), 'output_already_exists')
    summary = validate_receipts(fresh, baseline)
    root = repo/'audit/taxonomy-legacy9-20261114'
    ledger = root/'rebases/20261118/owner_approved_550_review_only.json'
    old = legacy.audit(baseline/'02_LOCKED_1385_PRODUCTS.csv',
                       baseline/'01_ALL_CATEGORIES.csv',
                       root/'locked_sku_decisions_1385.csv',
                       root/'sku_evidence_1385.csv',
                       root/'category_proposals_v2.csv')
    review = review_overlay(old, ledger)
    gate(len(review.plan) == 1385, 'historical_plan_size_changed')
    current_rows = legacy.csvrows(fresh/FRESH_REQUIRED[1])
    current = index(current_rows,'product_id')
    category_rows = legacy.csvrows(fresh/FRESH_REQUIRED[0])
    legacy_rows = legacy.csvrows(fresh/FRESH_REQUIRED[2])
    observed_events = legacy.csvrows(fresh/FRESH_REQUIRED[3])
    gate(len(current_rows) == 1385 and set(current) == set(old.products_by_id), 'current_id_set_drift')
    gate(len(category_rows) == 135 and
         legacy.category_structure_fingerprint(category_rows) ==
         legacy.category_structure_fingerprint(old.categories), 'category_structure_changed')
    gate(set(index(legacy_rows,'product_id')).issubset(current), 'legacy_extra_id')
    gate(len((fresh/FRESH_REQUIRED[4]).read_text(encoding='utf-8-sig').splitlines()) == 1,
         'semantic_category_events')
    gate(len((fresh/FRESH_REQUIRED[5]).read_text(encoding='utf-8-sig').splitlines()) == 1,
         'new_leaf_collision_events')
    approved = {int(r['product_id']) for r in review.plan if r['decision'] in legacy.MOVE_STATUSES}
    gate(len(approved) == 550, 'approved_count_changed')
    derived = events_against_historical(old, current, approved)
    gate(derived == observed_events, 'drift_events_mismatch')
    gate(Counter(e['field'] for e in derived) == {'SOFT_DELETED':20,'NOT_ACTIVE':20,'NAME_HASH':315},
         'new_drift_kind')
    deleted = {int(pid) for pid,r in current.items() if istrue(r['is_deleted'])}
    inactive = {int(pid) for pid,r in current.items() if not istrue(r['is_active'])}
    gate(len(deleted) == 20 and deleted == inactive
         and deleted & approved == EXCLUDED_APPROVED, 'deleted_ids_or_active_flags_unexpected')
    remaining = set(current)-{str(x) for x in deleted}
    gate(set(index(legacy_rows,'product_id')) == remaining, 'legacy_non_deleted_set_drift')
    gate(all(r['current_category_id'] in {str(i) for i in legacy.SOURCE_COUNTS}
             for r in legacy_rows), 'out_of_scope_category')
    gate(len(remaining) == 1365 and len(approved-deleted) == 542 and
         len(remaining)-len(approved-deleted) == 823, 'rebase_count_mismatch')
    plan = []
    evidence = []
    product_rows = []
    for r in review.plan:
        pid = r['product_id']
        if pid not in remaining:
            continue
        freshrow = current[pid]
        row = dict(r)
        row['name_sha256'] = hashlib.sha256(freshrow['product_name'].encode('utf-8')).hexdigest()
        plan.append(row)
        ev = dict(review.evidence_by_id[pid])
        ev['product_name'] = freshrow['product_name']
        evidence.append(ev)
        prod = dict(freshrow)
        prod['legacy_category_id'] = prod['current_category_id']
        product_rows.append(prod)
    proposals = []
    for r in review.proposals:
        updated = dict(r)
        updated['required_migration_count'] = str(sum(
            p['decision']=='MOVE_NEW_REVIEW' and p['new_category_code']==r['code'] for p in plan))
        gate(int(updated['required_migration_count']) > 0, 'empty_approved_leaf:'+r['code'])
        proposals.append(updated)
    dist = Counter(p['decision'] for p in plan)
    gate(sum(dist[s] for s in legacy.MOVE_STATUSES) == 542
         and dist['MOVE_EXISTING_REVIEW'] == 58 and dist['MOVE_NEW_REVIEW'] == 484
         and len(proposals) == 17, 'move_distribution_changed')
    # Write into private temporary directory, audit there, publish only if all gates pass.
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.pr598-rebase-',dir=output.parent) as work:
        tmp = Path(work)
        files = {'01_REBASED_CURRENT_PRODUCTS.csv':product_rows,
                 '02_REBASED_PLAN_1365.csv':plan,
                 '03_REBASED_EVIDENCE_1365.csv':evidence,
                 '04_REBASED_CATEGORIES_17.csv':proposals}
        for name,records in files.items(): csv_write(tmp/name,records)
        validated = legacy.audit(tmp/'01_REBASED_CURRENT_PRODUCTS.csv',
                                 fresh/'01_CURRENT_ALL_CATEGORIES.csv',
                                 tmp/'02_REBASED_PLAN_1365.csv',
                                 tmp/'03_REBASED_EVIDENCE_1365.csv',
                                 tmp/'04_REBASED_CATEGORIES_17.csv',
                                 require_baseline=False)
        gate(len(validated.plan) == 1365, 'rebase_validation_failed')
        manifest = {'status':'REBASE_REVIEW_ONLY_NOT_RELEASE_READY',
                    'source_fresh_snapshot':summary['read_only_proof']['snapshot_transaction_time'],
                    'historical_rows':1385,'current_rows':1365,
                    'approved_current_moves':542,'protected_current':823,
                    'approved_deleted_skipped':sorted(EXCLUDED_APPROVED),
                    'all_soft_deleted_skipped':sorted(deleted),
                    'new_category_proposals':17,'existing_moves':58,'new_moves':484,
                    'name_hash_changes_historical':315,
                    'decision_counts':dict(dist),
                    'file_sha256':{name:sha(tmp/name) for name in files},
                    'source_sha256':dict(FRESH_SHA),
                    'historical_ledger_sha256':sha(ledger),
                    'requires_fresh_live_preflight':True,
                    'production_apply_authorized':False,
                    'sql_emitted':False,'db_access':'NONE','git_mutations':'NONE'}
        (tmp/'05_REBASE_MANIFEST.json').write_text(
            json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        tmp.rename(output)
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--fresh',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    try:
        receipt=run(a.repo,a.baseline,a.fresh,a.output)
        print(json.dumps(receipt,ensure_ascii=False,indent=2))
    except (legacy.GateError,KeyError,ValueError,OSError,TypeError,json.JSONDecodeError) as e:
        print('PR598_REBASE_BLOCKED_NO_APPLY: '+str(e),file=sys.stderr)
        return 2
    return 0

if __name__ == '__main__':
    raise SystemExit(main())