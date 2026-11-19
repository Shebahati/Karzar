#!/usr/bin/env python3
"""Build explicit, separate owner-approved PR598 rollback SQL; never connects to DB.

Rollback requires the SAME original release identity, exact approved IDs, and a
new `authorize_production_rollback: true` authorization. SQL checks that the
last category_id audit entry is from this exact rollout before restoring IDs.
It deliberately keeps newly created category nodes; never deletes SEO routes.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
from legacy9_migration import (Audit, GateError, EXPECTED_DB, audit, load_owner_release,
                               manifest_digest, sqlstr)


def render_rollback_sql(a: Audit, moves: list[dict], cats: list[dict], release: dict, *, sandbox_test_database: str | None = None) -> str:
    if release.get('authorize_production_rollback') is not True:
        raise GateError('production_rollback_not_explicitly_authorized')
    if release.get('authorize_production_apply') is True:
        raise GateError('rollback_requires_separate_owner_authorization')
    ref=release.get('rollback_approval_reference')
    if not isinstance(ref,str) or not ref.startswith('KARZAR-LEGACY9-ROLLBACK-') or len(ref)<32:
        raise GateError('separate_rollback_approval_reference_missing')
    if sandbox_test_database is None:
        target_database = EXPECTED_DB
    else:
        if sandbox_test_database != 'karzar_legacy9_sandbox':
            raise GateError('rollback_sandbox_database_identity_not_allowed')
        if release.get('approval_reference') != 'KARZAR-LEGACY9-ISOLATED-TEST-NOT-PRODUCTION':
            raise GateError('rollback_sandbox_reference_not_allowed')
        if release.get('authorize_production_apply') is True:
            raise GateError('rollback_sandbox_production_apply_forbidden')
        target_database = sandbox_test_database
    mh=manifest_digest(moves,cats,release)
    reason='legacy9 PR598 owner-approved category move manifest_sha256='+mh
    rollback_reason='legacy9 PR598 owner-approved rollback manifest_sha256='+mh
    spec={p['code']:p for p in cats}
    items=[]
    for p in moves:
        dest_id=p['destination_existing_id']
        dest_slug=spec[p['new_category_code']]['slug'] if p['decision']=='MOVE_NEW_REVIEW' else ''
        items.append('('+','.join((str(int(p['product_id'])),sqlstr(p['sku']),str(int(p['source_category_id'])),
                                  'NULL' if not dest_id else str(int(dest_id)),
                                  'NULL' if not dest_slug else sqlstr(dest_slug),
                                  sqlstr(p['name_sha256'])))+')')
    if not items:
        raise GateError('rollback_without_approved_move')
    return f'''-- PR598 guarded owner-authorized rollback. SQL is generated, NOT executed.
-- Run only after separately verifying production host/database and receipt.
-- New categories intentionally retained to avoid broken SEO links.
BEGIN ISOLATION LEVEL SERIALIZABLE;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='90s';
SELECT pg_advisory_xact_lock(hashtext('karzar:pr598:legacy9:category_migration'));
CREATE TEMP TABLE kz9_rb_target (
 id integer PRIMARY KEY, sku text NOT NULL, old_id integer NOT NULL,
 dest_existing_id integer, dest_slug text, name_sha text NOT NULL
) ON COMMIT DROP;
INSERT INTO kz9_rb_target VALUES
{',\n'.join(items)};
DO $kz9$
DECLARE n integer; logs integer;
BEGIN
 IF current_database()<>{sqlstr(target_database)} THEN
   RAISE EXCEPTION 'LEGACY9_ROLLBACK wrong database';
 END IF;
 IF (SELECT count(*) FROM kz9_rb_target)<>{len(moves)} THEN
   RAISE EXCEPTION 'LEGACY9_ROLLBACK count drift';
 END IF;
 PERFORM p.id FROM products p JOIN kz9_rb_target t ON t.id=p.id
   ORDER BY p.id FOR UPDATE OF p;
 SELECT count(*) INTO n FROM kz9_rb_target t
   JOIN products p ON p.id=t.id
   LEFT JOIN categories c ON c.slug=t.dest_slug
 WHERE p.deleted_at IS NULL AND p.is_active IS TRUE
   AND p.sku=t.sku
   AND encode(sha256(convert_to(p.name,'UTF8')),'hex')=t.name_sha
   AND p.category_id=COALESCE(t.dest_existing_id,c.id)
   AND p.category_id IS DISTINCT FROM t.old_id;
 IF n<>{len(moves)} THEN
   RAISE EXCEPTION 'LEGACY9_ROLLBACK identity/category drift: %',n;
 END IF;
 -- Refuse if the most recent category change wasn't the matching APPLY.
 SELECT count(*) INTO logs FROM kz9_rb_target t
 JOIN products p ON p.id=t.id
 JOIN LATERAL (
   SELECT pcl.* FROM product_change_logs pcl
   WHERE pcl.product_id=t.id AND pcl.field_name='category_id'
   ORDER BY pcl.id DESC LIMIT 1
 ) last_log ON TRUE
 WHERE last_log.reason={sqlstr(reason)}
   AND last_log.old_value=t.old_id::text
   AND last_log.new_value=p.category_id::text;
 IF logs<>{len(moves)} THEN
   RAISE EXCEPTION 'LEGACY9_ROLLBACK audit receipt drift: %',logs;
 END IF;
END $kz9$;
-- BEFORE UPDATE set_updated_at() normally changes updated_at; the only
-- allowed product changes in rollback are category_id and updated_at.
CREATE TEMP TABLE kz9_rb_before ON COMMIT DROP AS
  SELECT p.id, to_jsonb(p)-'category_id'-'updated_at' AS protected_json
  FROM products p JOIN kz9_rb_target t ON t.id=p.id;
CREATE TEMP TABLE kz9_rb_changed(id integer PRIMARY KEY, old_id integer, new_id integer) ON COMMIT DROP;
WITH changed AS (
 UPDATE products p SET category_id=t.old_id
 FROM kz9_rb_target t WHERE p.id=t.id AND p.category_id<>t.old_id
 RETURNING p.id, t.old_id, t.dest_existing_id
)
INSERT INTO kz9_rb_changed SELECT id,old_id,dest_existing_id FROM changed;
DO $kz9$
DECLARE n integer; diffs integer; logs integer;
BEGIN
 SELECT count(*) INTO n FROM kz9_rb_changed;
 IF n<>{len(moves)} THEN
   RAISE EXCEPTION 'LEGACY9_ROLLBACK update count mismatch: %',n;
 END IF;
 SELECT count(*) INTO diffs FROM kz9_rb_before b JOIN products p ON p.id=b.id
 WHERE to_jsonb(p)-'category_id'-'updated_at' IS DISTINCT FROM b.protected_json;
 IF diffs<>0 THEN
   RAISE EXCEPTION 'LEGACY9_ROLLBACK unrelated columns changed: %',diffs;
 END IF;
 INSERT INTO product_change_logs(product_id,field_name,old_value,new_value,reason,actor_user_id)
 SELECT t.id,'category_id',
   (SELECT l.new_value FROM product_change_logs l
    WHERE l.product_id=t.id AND l.field_name='category_id'
    ORDER BY l.id DESC LIMIT 1),
   t.old_id::text,{sqlstr(rollback_reason)},NULL
 FROM kz9_rb_target t;
 GET DIAGNOSTICS logs=ROW_COUNT;
 IF logs<>{len(moves)} THEN
   RAISE EXCEPTION 'LEGACY9_ROLLBACK audit log count mismatch: %',logs;
 END IF;
 RAISE NOTICE 'LEGACY9_ROLLBACK_GATES_PASS count={len(moves)} sha={mh}';
END $kz9$;
COMMIT;
'''


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    root=Path(__file__).resolve().parents[2]/'audit/taxonomy-legacy9-20261114'
    p.add_argument('--plan',type=Path,default=root/'locked_sku_decisions_1385.csv')
    p.add_argument('--evidence',type=Path,default=root/'sku_evidence_1385.csv')
    p.add_argument('--proposals',type=Path,default=root/'category_proposals_v2.csv')
    p.add_argument('--products',type=Path,required=True)
    p.add_argument('--categories',type=Path,required=True)
    p.add_argument('--owner-release',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args(argv)
    try:
        a=audit(args.products,args.categories,args.plan,args.evidence,args.proposals)
        moves,cats,release=load_owner_release(a,args.owner_release,require_commit=False)
        sql=render_rollback_sql(a,moves,cats,release)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(sql,encoding='utf8')
        print(f'LEGACY9_ROLLBACK_SQL_PREPARED count={len(moves)} path={args.output} not_executed=true')
        return 0
    except (GateError,OSError,KeyError,ValueError) as exc:
        print(f'LEGACY9_ROLLBACK_BLOCKED: {exc}',file=sys.stderr)
        return 2

if __name__=='__main__':
    sys.exit(main())
