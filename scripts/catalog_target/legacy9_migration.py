#!/usr/bin/env python3
"""PR #598: fail-closed legacy-9 catalog audit and owner-gated SQL preparation.

Stdlib-only; NEVER opens a DB connection and NEVER executes SQL.  The generated
validate-only SQL ends in ROLLBACK; a COMMIT-bearing SQL file is emitted only
with independently supplied, content-bound owner authorization.

Example (no database writes):
  python scripts/catalog_target/legacy9_migration.py audit \
    --products /path/to/02_LEGACY_9_PRODUCTS.csv \
    --categories /path/to/01_ALL_CATEGORIES.csv \
    --output /tmp/legacy9-audit
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import sys

SOURCE_COUNTS = {47: 41, 55: 165, 116: 571, 117: 40, 125: 199,
                 156: 27, 158: 196, 160: 66, 164: 80}
BASELINE_COUNTS = {
    'KEEP': 377, 'KEEP_REVIEW': 2, 'MOVE_EXISTING_REVIEW': 20,
    'MOVE_NEW_REVIEW': 357, 'HOLD': 367, 'HOLD_POLICY': 262,
}
MOVE_STATUSES = {'MOVE_EXISTING_REVIEW', 'MOVE_NEW_REVIEW'}
REVIEW_STATUSES = set(BASELINE_COUNTS)
CODE_RE = re.compile(r'^[A-Z][A-Z0-9_]{2,63}$')
SHA_RE = re.compile(r'^[a-f0-9]{64}$')
# The owner controls this exact production-database identity in the local runner.
EXPECTED_DB = 'karzar_staging'
EXPECTED_CATEGORY_STRUCTURE_SHA256 = 'ab792b221bb3dbdf112f5ef47c534fbcafacc5ca1da173e9104ce07ec2a00023'

class GateError(Exception):
    """A hard stop; never downgrade this to a warning for owner-approved SQL."""


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def csvrows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding='utf-8-sig', newline='') as handle:
        rdr = csv.DictReader(handle)
        if not rdr.fieldnames:
            raise GateError(f'empty_or_no_header:{path}')
        rows = list(rdr)
    if not rows:
        raise GateError(f'empty_rows:{path}')
    return rows


def rows_by(rows: list[dict[str,str]], column: str) -> dict[str,dict[str,str]]:
    keys = [r[column] for r in rows]
    if len(keys) != len(set(keys)):
        raise GateError(f'duplicate:{column}')
    if any(not k for k in keys):
        raise GateError(f'empty:{column}')
    return dict(zip(keys, rows))


def category_structure_fingerprint(categories: list[dict[str,str]]) -> str:
    fields=('category_id','parent_id','category_name','slug')
    obj=[[row[k] for k in fields] for row in sorted(categories,key=lambda r:int(r['category_id']))]
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode('utf8')).hexdigest()


def sqlstr(s: object) -> str:
    """Use PostgreSQL standard-conforming quoted string; no interpolated SQL identifiers."""
    return "'" + str(s).replace("'", "''") + "'"


def boolvalue(value: str) -> bool:
    if value.lower() in {'t', 'true', '1'}:
        return True
    if value.lower() in {'f', 'false', '0'}:
        return False
    raise GateError(f'invalid_boolean:{value!r}')


def field(row: dict[str,str], name: str) -> str:
    if name not in row:
        raise GateError(f'missing_column:{name}')
    return row[name]


@dataclass
class Audit:
    plan: list[dict[str,str]]
    evidence: list[dict[str,str]]
    proposals: list[dict[str,str]]
    products: list[dict[str,str]]
    categories: list[dict[str,str]]
    categories_by_id: dict[str,dict[str,str]]
    evidence_by_id: dict[str,dict[str,str]]
    products_by_id: dict[str,dict[str,str]]
    plan_sha256: str
    products_sha256: str
    categories_sha256: str
    proposals_sha256: str = ""

    def summary(self) -> dict:
        counts = Counter(r['decision'] for r in self.plan)
        return {
            'status':'PASS', 'mode':'READ_ONLY_OFFLINE', 'row_count':len(self.plan),
            'source_counts':dict(sorted(Counter(int(r['source_category_id']) for r in self.plan).items())),
            'decisions':dict(sorted(counts.items())),
            'move_existing':counts['MOVE_EXISTING_REVIEW'],
            'move_new':counts['MOVE_NEW_REVIEW'],
            'hold':counts['HOLD'], 'hold_policy':counts['HOLD_POLICY'],
            'plan_sha256':self.plan_sha256,
            'products_sha256':self.products_sha256,
            'categories_sha256':self.categories_sha256,
            'preflight_means_production_apply_authorized':False,
        }


def audit(snapshot_products: Path, snapshot_categories: Path, planpath: Path,
          evidencepath: Path, proposalpath: Path, *, require_baseline: bool=True) -> Audit:
    plan, evidence, proposals = csvrows(planpath),csvrows(evidencepath),csvrows(proposalpath)
    products,categories = csvrows(snapshot_products),csvrows(snapshot_categories)
    if require_baseline and category_structure_fingerprint(categories) != EXPECTED_CATEGORY_STRUCTURE_SHA256:
        raise GateError('baseline_category_structure_drift')
    p=rows_by(plan,'product_id'); e=rows_by(evidence,'product_id')
    live=rows_by(products,'product_id'); cat=rows_by(categories,'category_id')
    if require_baseline and len(p)!=1385:
        raise GateError(f'baseline_length_drift:{len(p)}')
    if set(p)!=set(e) or set(p)!=set(live):
        raise GateError('product_cohort_drift:'+json.dumps({
            'plan_not_live':sorted(set(p)-set(live))[:10],
            'live_not_plan':sorted(set(live)-set(p))[:10],
            'evidence_not_plan':sorted(set(e)-set(p))[:10]
        }))
    counts=Counter(int(row['source_category_id']) for row in plan)
    if require_baseline and dict(counts)!=SOURCE_COUNTS:
        raise GateError('source_counts_drift:'+str(dict(counts)))
    decisions=Counter(row['decision'] for row in plan)
    if require_baseline and dict(decisions)!=BASELINE_COUNTS:
        raise GateError('status_counts_drift:'+str(dict(decisions)))
    if set(decisions)-REVIEW_STATUSES:
        raise GateError('unknown_status:'+repr(set(decisions)-REVIEW_STATUSES))
    props=rows_by(proposals,'code')
    for code,row in props.items():
        if not CODE_RE.fullmatch(code):
            raise GateError('invalid_category_code:'+code)
        if field(row,'create_authorized') != 'NO':
            raise GateError('unauthorized_category_creation:'+code)
        parent=cat.get(row['parent_existing_id'])
        if not parent:
            raise GateError('missing_proposal_parent:'+code)
        seen={row['parent_existing_id']}
        depth=2
        while parent['parent_id']:
            pid=parent['parent_id']
            if pid in seen or pid not in cat:
                raise GateError('category_cycle_or_missing_ancestor:'+code)
            seen.add(pid)
            parent=cat[pid]
            depth+=1
        if depth>3:
            raise GateError('proposal_depth_gt_3:'+code)
    for id,row in p.items():
        actual=live[id]
        ev=e[id]
        if actual['sku']!=row['sku'] or actual['current_category_id']!=row['source_category_id']:
            raise GateError('stale_sku_or_category:'+id)
        if (hashlib.sha256(actual['product_name'].encode('utf8')).hexdigest()!=row['name_sha256']
            or not SHA_RE.fullmatch(row['name_sha256'])):
            raise GateError('stale_name_hash:'+id)
        if (not boolvalue(actual['is_active']) or boolvalue(actual['is_deleted'])):
            raise GateError('inactive_or_deleted:'+id)
        if (ev['product_name']!=actual['product_name'] or ev['sku']!=row['sku']
            or ev['source_category_id']!=row['source_category_id']
            or ev['decision']!=row['decision']
            or ev['destination_existing_id']!=row['destination_existing_id']
            or ev['new_category_code']!=row['new_category_code']):
            raise GateError('stale_evidence_row:'+id)
        kind=row['decision']; target=row['destination_existing_id']; code=row['new_category_code']
        if kind=='MOVE_EXISTING_REVIEW':
            if not target or target not in cat or target==row['source_category_id'] or code:
                raise GateError('invalid_existing_destination:'+id)
        elif kind=='MOVE_NEW_REVIEW':
            if target or code not in props or props[code]['status']=='POLICY_BLOCKED':
                raise GateError('invalid_new_destination:'+id)
        elif target or (code and kind!='HOLD_POLICY'):
            raise GateError('nonmove_has_destination:'+id)
    for r in products:
        if r['legacy_category_id']!=r['current_category_id']:
            # This census intentionally contains only direct-category products;
            # an inherited descendant cannot be silently conflated with a direct row.
            raise GateError('unexpected_descendant_scope:'+r['product_id'])
    for r in categories:
        if r['category_id'] not in cat:
            raise GateError('category_missing')
    for code,prop in props.items():
        n=sum(x['decision']=='MOVE_NEW_REVIEW' and x['new_category_code']==code for x in plan)
        if n!=int(prop['required_migration_count']):
            raise GateError(f'proposal_population_drift:{code}:{n}')
    return Audit(plan,evidence,proposals,products,categories,cat,e,live,
                 sha(planpath),sha(snapshot_products),sha(snapshot_categories),sha(proposalpath))


def load_owner_release(a: Audit, releasepath: Path, *, require_commit: bool) -> tuple[list[dict],list[dict],dict]:
    """Requires a separate owner-authored file, checksum-bound to the snapshots.

    The code intentionally ships NO approval file; the PR research data has all
    approval_status=PENDING and apply_status=NO_APPLY. A local caller cannot
    silently promote TITLE_ONLY rows or policy holds into production changes.
    """
    if not releasepath.is_file():
        raise GateError('owner_release_not_supplied')
    release=json.loads(releasepath.read_text(encoding='utf-8'))
    for key,value in {'issue':354,'pr':598,'database':EXPECTED_DB,
                      'plan_sha256':a.plan_sha256,
                      'products_sha256':a.products_sha256,
                      'categories_sha256':a.categories_sha256}.items():
        if release.get(key)!=value:
            raise GateError('owner_release_identity_mismatch:'+key)
    if release.get('approval_status')!='OWNER_APPROVED':
        raise GateError('owner_release_not_approved')
    if (not isinstance(release.get('approval_reference'),str)
        or not release['approval_reference'].startswith('KARZAR-LEGACY9-')
        or len(release['approval_reference'])<25):
        raise GateError('owner_release_reference_missing')
    if require_commit and release.get('authorize_production_apply') is not True:
        raise GateError('production_apply_not_explicitly_authorized')
    if (not isinstance(release.get('approved_product_ids'),list)
        or not isinstance(release.get('approved_new_categories'),list)):
        raise GateError('missing_explicit_owner_allowlists')
    ids=[str(x) for x in release['approved_product_ids']]
    if len(ids)!=len(set(ids)):
        raise GateError('duplicate_approved_id')
    planned=rows_by(a.plan,'product_id')
    moves=[]
    for id in ids:
        row=planned.get(id)
        if row is None or row['decision'] not in MOVE_STATUSES:
            raise GateError('non_candidate_in_owner_allowlist:'+id)
        if a.evidence_by_id[id]['owner_approval']!='PENDING':
            # PENDING in source evidence is expected: owner release is separate.
            # Any altered source report must be audited explicitly.
            raise GateError('source_evidence_changed:'+id)
        moves.append(row)
    props=rows_by(a.proposals,'code')
    approved=[]
    for x in release['approved_new_categories']:
        if not isinstance(x,dict):
            raise GateError('malformed_category_approval')
        code=x.get('code')
        old=props.get(code)
        if old is None or old['status']=='POLICY_BLOCKED':
            raise GateError('unapproved_category_code:'+str(code))
        if x.get('name_fa')!=old['name_fa'] or str(x.get('parent_id'))!=old['parent_existing_id']:
            raise GateError('category_approval_identity_drift:'+code)
        slug=x.get('slug')
        if not isinstance(slug,str) or not slug.strip() or len(slug)>200:
            raise GateError('invalid_category_slug:'+code)
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',slug):
            raise GateError('slug_requires_ascii_canonical_form:'+code)
        if old.get('slug') and slug != old['slug']:
            raise GateError('owner_canonical_slug_mismatch:'+code)
        if any(c['slug']==slug for c in a.categories):
            raise GateError('category_slug_collision:'+code)
        approved.append({'code':code,'name_fa':x['name_fa'],'parent_id':old['parent_existing_id'],'slug':slug})
    if len(approved)!=len({x['code'] for x in approved}):
        raise GateError('duplicate_category_approval')
    if len(approved)!=len({x['slug'] for x in approved}):
        raise GateError('duplicate_category_slug_approval')
    allowed_codes={x['code'] for x in approved}
    for x in moves:
        if x['decision']=='MOVE_NEW_REVIEW' and x['new_category_code'] not in allowed_codes:
            raise GateError('move_target_category_not_approved:'+x['product_id'])
    referenced_codes={x['new_category_code'] for x in moves if x['decision']=='MOVE_NEW_REVIEW'}
    if allowed_codes != referenced_codes:
        raise GateError('unused_or_missing_new_category_approval')
    if not moves:
        raise GateError('no_approved_product_moves')
    if len(moves)!=release.get('approved_move_count'):
        raise GateError('approved_move_count_mismatch')
    if release.get('approve_policy_overrides'):
        raise GateError('policy_override_not_supported_by_this_release')
    return moves,approved,release


def sqlvalues(lines: list[str]) -> str:
    if not lines:
        return 'SELECT 1 WHERE FALSE'
    return ',\n'.join(lines)


def manifest_digest(moves:list[dict],cats:list[dict],release:dict) -> str:
    return hashlib.sha256(json.dumps({'approval':release['approval_reference'],
        'moves':moves,'cats':cats},sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def render_sql(a: Audit, moves:list[dict], cats:list[dict], release:dict,
               *, commit:bool, sandbox_test_database: str | None = None) -> str:
    """Postgres 14+: validates whole locked cohort under row locks before writes.

    Even validate-only executes its trial mutations inside SERIALIZABLE and
    ALWAYS ROLLBACKs. Production COMMIT exists only with explicit owner artifact.
    """
    # Defense in depth: an internal direct caller cannot emit production COMMIT
    # SQL unless the independently reviewed release explicitly authorizes APPLY.
    # The integration test uses a DIFFERENT, fixed disposable database name;
    # its trial SQL will therefore reject the live karzar_staging database.
    if sandbox_test_database is None:
        if commit and release.get('authorize_production_apply') is not True:
            raise GateError('production_apply_not_explicitly_authorized_at_sql_renderer')
        target_database = EXPECTED_DB
    else:
        if sandbox_test_database != 'karzar_legacy9_sandbox':
            raise GateError('sandbox_database_identity_not_allowed')
        if release.get('approval_reference') != 'KARZAR-LEGACY9-ISOLATED-TEST-NOT-PRODUCTION':
            raise GateError('sandbox_owner_reference_not_allowed')
        if release.get('authorize_production_apply') is True:
            raise GateError('sandbox_must_not_have_production_authorization')
        target_database = sandbox_test_database
    # Nov19 review: only the byte-exact, approved 1365/542 candidate may be
    # prepared for Production. This function NEVER executes SQL; COMMIT
    # additionally requires an independently approved owner release object.
    # Historical 1385 paths remain compatible for old tests only.
    cohort_size = len(a.plan)
    if cohort_size not in (1385, 1365):
        raise GateError('unsupported_locked_cohort_size')
    if cohort_size == 1365:
        if len(moves) != 542 or len(cats) != 17:
            raise GateError('current_rebase_exact_move_or_category_count_mismatch')
        if {p['product_id'] for p in moves} != {
                p['product_id'] for p in a.plan if p['decision'] in MOVE_STATUSES}:
            raise GateError('current_rebase_approved_set_mismatch')
        if sandbox_test_database is None:
            expected = {
                'plan': 'e068dcc6bcb372e43a442c32c51a8d6aff51a7193ec03d7e114745b0b703211c',
                'products': 'ec26309e443a1bbc8d2aa35f457c75d1330295aed107740400f041567fb8c553',
                'categories': '3a365483e73583e4f4c331f6f038ec06bc4022583d011f2089de14bb20da4ffe',
                'proposals': '6cbf4eb0507fc9dab9545e264d33d5eda5b4ddb517fea609c9ed912bee298af5'
            }
            if (a.plan_sha256 != expected['plan']
                or a.products_sha256 != expected['products']
                or a.categories_sha256 != expected['categories']
                or a.proposals_sha256 != expected['proposals']):
                raise GateError('current_rebase_source_SHA_mismatch')
            if (release.get('source_pr_head') !=
                    '5a82529b1909b53b8f794238edf45e50e7d12eb7'
                or release.get('source_snapshot_time') !=
                    '2026-11-19 08:42:51.472242+00'
                or release.get('release_scope') != 'PR598_CURRENT_542_ONLY'):
                raise GateError('current_rebase_release_provenance_missing')
        elif sandbox_test_database != 'karzar_legacy9_sandbox':
            raise GateError('current_rebase_sandbox_database_identity_mismatch')
    approval=release['approval_reference']
    mh=manifest_digest(moves,cats,release)
    reason='legacy9 PR598 owner-approved category move manifest_sha256='+mh
    assert len(reason)<255
    snap=[f"({int(p['product_id'])},{sqlstr(p['sku'])},{int(p['source_category_id'])},{sqlstr(p['name_sha256'])})" for p in a.plan]
    move_rows=[f"({int(p['product_id'])},{sqlstr(p['decision'])},{('NULL' if not p['destination_existing_id'] else int(p['destination_existing_id']))},{('NULL' if not p['new_category_code'] else sqlstr(p['new_category_code']))})" for p in moves]
    cat_rows=[f"({sqlstr(p['code'])},{sqlstr(p['name_fa'])},{int(p['parent_id'])},{sqlstr(p['slug'])})" for p in cats]
    # Old category inventory guard prevents silent addition/removal after snapshot.
    cat_identity=[f"({int(p['category_id'])},{('NULL' if not p['parent_id'] else int(p['parent_id']))},{sqlstr(p['category_name'])},{sqlstr(p['slug'])})" for p in a.categories]
    data='''-- This script is generated. DO NOT MODIFY or bypass gates.
-- PREPARATION ONLY. Run with `psql -X -v ON_ERROR_STOP=1` on an
-- explicitly authorized operator session after separate server identity check.
-- Database must be karzar_staging. No unreviewed products or category IDs.
BEGIN ISOLATION LEVEL SERIALIZABLE;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='90s';
SELECT pg_advisory_xact_lock(hashtext('karzar:pr598:legacy9:category_migration'));
CREATE TEMP TABLE kz9_locked (id integer PRIMARY KEY, sku text NOT NULL, old_id integer NOT NULL, name_sha text NOT NULL) ON COMMIT DROP;
INSERT INTO kz9_locked VALUES
'''+sqlvalues(snap)+''';
CREATE TEMP TABLE kz9_move (id integer PRIMARY KEY, decision text NOT NULL, dest_id integer, dest_code text) ON COMMIT DROP;
INSERT INTO kz9_move VALUES
'''+sqlvalues(move_rows)+''';
CREATE TEMP TABLE kz9_new_category (code text PRIMARY KEY, name text NOT NULL, parent_id integer NOT NULL, slug text UNIQUE NOT NULL) ON COMMIT DROP;
'''
    if cats:
        data+='INSERT INTO kz9_new_category VALUES\n'+sqlvalues(cat_rows)+';\n'
    data+='CREATE TEMP TABLE kz9_existing_category (id integer PRIMARY KEY, parent_id integer, name text NOT NULL, slug text NOT NULL) ON COMMIT DROP;\nINSERT INTO kz9_existing_category VALUES\n'+sqlvalues(cat_identity)+';\n'
    # guard categories before creation; do NOT require global category count exact after last other maintenance, but verify old IDs/identity.
    data+=f'''DO $kz9$
DECLARE
  v_count integer;
  v_changed integer;
  v_id integer;
  r record;
BEGIN
  IF current_database() <> {sqlstr(target_database)} THEN
    RAISE EXCEPTION 'LEGACY9 wrong database %', current_database();
  END IF;
  IF current_setting('server_version_num')::int < 140000 THEN
    RAISE EXCEPTION 'LEGACY9 sha256(bytea) requires PostgreSQL 14+';
  END IF;
  IF (SELECT COUNT(*) FROM kz9_locked) <> {cohort_size} OR
     (SELECT COUNT(*) FROM kz9_move) <> {len(moves)} THEN
    RAISE EXCEPTION 'LEGACY9 staging count mismatch';
  END IF;
  IF (SELECT COUNT(*) FROM products WHERE category_id IN (47,55,116,117,125,156,158,160,164)
        AND deleted_at IS NULL) <> {cohort_size} THEN
    RAISE EXCEPTION 'LEGACY9 source category cohort drift';
  END IF;
  -- Lock every explicitly reviewed target identity before any category change.
  PERFORM p.id FROM products p JOIN kz9_locked l ON l.id=p.id
   ORDER BY p.id FOR UPDATE OF p;
  SELECT count(*) INTO v_count FROM products p JOIN kz9_locked l ON l.id=p.id
    WHERE p.deleted_at IS NULL AND p.is_active IS TRUE
      AND p.sku=l.sku AND p.category_id=l.old_id
      AND encode(sha256(convert_to(p.name,'UTF8')),'hex')=l.name_sha;
  IF v_count <> {cohort_size} THEN
    RAISE EXCEPTION 'LEGACY9 product identity mismatch % of {cohort_size}',v_count;
  END IF;
  -- Guard all 135 historical category IDs, names, parents and slugs before change.
  SELECT count(*) INTO v_count FROM categories c JOIN kz9_existing_category b ON b.id=c.id
    WHERE c.name=b.name AND c.parent_id IS NOT DISTINCT FROM b.parent_id AND c.slug=b.slug;
  IF v_count <> (SELECT count(*) FROM kz9_existing_category) THEN
    RAISE EXCEPTION 'LEGACY9 category tree drift';
  END IF;
  IF EXISTS (SELECT 1 FROM kz9_move m JOIN kz9_locked l ON l.id=m.id WHERE l.id IS NULL) THEN
    RAISE EXCEPTION 'LEGACY9 unapproved/missing move';
  END IF;
  IF EXISTS (SELECT 1 FROM kz9_move m LEFT JOIN kz9_locked l ON l.id=m.id WHERE l.id IS NULL)
     OR EXISTS (SELECT 1 FROM kz9_move WHERE decision NOT IN ('MOVE_NEW_REVIEW','MOVE_EXISTING_REVIEW')) THEN
    RAISE EXCEPTION 'LEGACY9 move outside approved plan';
  END IF;
  IF EXISTS (SELECT 1 FROM kz9_move m WHERE m.dest_code IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM kz9_new_category c WHERE c.code=m.dest_code)) THEN
    RAISE EXCEPTION 'LEGACY9 unapproved new category';
  END IF;
  IF EXISTS (SELECT 1 FROM kz9_move m WHERE m.dest_id IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM categories c WHERE c.id=m.dest_id)) THEN
    RAISE EXCEPTION 'LEGACY9 missing existing destination';
  END IF;
  IF EXISTS (SELECT 1 FROM kz9_new_category n JOIN categories c ON c.slug=n.slug) THEN
    RAISE EXCEPTION 'LEGACY9 category slug collision';
  END IF;
  IF EXISTS (SELECT 1 FROM kz9_new_category n JOIN categories c
              ON c.parent_id=n.parent_id AND c.name=n.name) THEN
    RAISE EXCEPTION 'LEGACY9 category parent/name collision';
  END IF;
  FOR r IN SELECT * FROM kz9_new_category ORDER BY code LOOP
    INSERT INTO categories(name,slug,parent_id,megamenu_hidden,megamenu_as_leaf)
      VALUES (r.name,r.slug,r.parent_id,FALSE,TRUE)
      RETURNING id INTO v_id;
    -- Store allocated IDs inside a transient, run-scoped map.
    UPDATE kz9_new_category SET created_id=v_id WHERE code=r.code;
  END LOOP;
END
$kz9$;
'''
    # fix stage created_id needs column; update SQL with adding column in initial temp definition
    data=data.replace('slug text UNIQUE NOT NULL) ON COMMIT DROP;',
                      'slug text UNIQUE NOT NULL, created_id integer) ON COMMIT DROP;')
    # INSERT with explicit column list required after adding id
    data=data.replace('INSERT INTO kz9_new_category VALUES\n',
                      'INSERT INTO kz9_new_category(code,name,parent_id,slug) VALUES\n')
    # Production products has BEFORE UPDATE set_updated_at() trigger that writes
    # NEW.updated_at=NOW(). Permit only category_id and this audit timestamp;
    # all other product columns remain protected by JSON equality.
    data+=f'''CREATE TEMP TABLE kz9_before ON COMMIT DROP AS
  SELECT p.id, p.category_id AS previous_category_id,
         to_jsonb(p) - 'category_id' - 'updated_at' AS protected_json
  FROM products p JOIN kz9_move m ON m.id=p.id;
CREATE TEMP TABLE kz9_affected (id integer PRIMARY KEY, old_id integer NOT NULL, new_id integer NOT NULL) ON COMMIT DROP;
WITH targets AS (
  SELECT m.id, p.category_id AS old_id,
    COALESCE(m.dest_id,n.created_id) AS new_id
  FROM kz9_move m JOIN products p ON p.id=m.id
  LEFT JOIN kz9_new_category n ON n.code=m.dest_code
), changed AS (
  UPDATE products p SET category_id=t.new_id
  FROM targets t
  WHERE p.id=t.id AND p.category_id=t.old_id AND t.old_id<>t.new_id
  RETURNING p.id
)
INSERT INTO kz9_affected(id,old_id,new_id)
SELECT t.id,t.old_id,t.new_id FROM targets t JOIN changed c ON c.id=t.id;
DO $kz9$
DECLARE
  n integer;
  diff integer;
  logs integer;
BEGIN
  SELECT count(*) INTO n FROM kz9_affected;
  IF n <> {len(moves)} THEN RAISE EXCEPTION 'LEGACY9 update mismatch % expected {len(moves)}', n; END IF;
  SELECT count(*) INTO diff FROM kz9_before b JOIN products p ON p.id=b.id
    WHERE to_jsonb(p) - 'category_id' - 'updated_at' IS DISTINCT FROM b.protected_json;
  IF diff <> 0 THEN RAISE EXCEPTION 'LEGACY9 protected columns changed %', diff; END IF;
  IF EXISTS (SELECT 1 FROM kz9_affected a JOIN products p ON p.id=a.id WHERE p.category_id<>a.new_id)
     THEN RAISE EXCEPTION 'LEGACY9 post-apply category drift'; END IF;
  INSERT INTO product_change_logs(product_id,field_name,old_value,new_value,reason,actor_user_id)
  SELECT a.id,'category_id',a.old_id::text,a.new_id::text,{sqlstr(reason)},NULL
  FROM kz9_affected a;
  GET DIAGNOSTICS logs = ROW_COUNT;
  IF logs <> {len(moves)} THEN RAISE EXCEPTION 'LEGACY9 audit log count %',logs; END IF;
  RAISE NOTICE 'LEGACY9_TRANSACTION_GATES_PASS moved=% categories={len(cats)} manifest={mh}', n;
END
$kz9$;
'''
    data+='COMMIT;\n' if commit else 'ROLLBACK;\n'
    return data


def main(argv:list[str]|None=None) -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['audit','prepare-validate','prepare-apply'])
    default=Path(__file__).resolve().parents[2]/'audit/taxonomy-legacy9-20261114'
    parser.add_argument('--plan',type=Path,default=default/'locked_sku_decisions_1385.csv')
    parser.add_argument('--evidence',type=Path,default=default/'sku_evidence_1385.csv')
    parser.add_argument('--proposals',type=Path,default=default/'category_proposals_v2.csv')
    parser.add_argument('--products',type=Path,required=True)
    parser.add_argument('--categories',type=Path,required=True)
    parser.add_argument('--owner-release',type=Path)
    parser.add_argument('--review-ledger',type=Path,help='Optional checked-in 550/835 owner classification overlay; NEVER grants APPLY')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        a=audit(args.products,args.categories,args.plan,args.evidence,args.proposals)
        if args.review_ledger:
            from legacy9_step9_overlay import review_overlay
            a=review_overlay(a,args.review_ledger)
        args.output.mkdir(parents=True,exist_ok=True)
        (args.output/'LEGACY9_PREFLIGHT.json').write_text(
            json.dumps(a.summary(),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        if args.mode=='audit':
            print('LEGACY9_READONLY_AUDIT_PASS')
            print(json.dumps(a.summary(),ensure_ascii=False,indent=2))
            return 0
        if args.owner_release is None:
            raise GateError('prepare_requires_separate_owner_release')
        commit=args.mode=='prepare-apply'
        moves,cats,release=load_owner_release(a,args.owner_release,require_commit=commit)
        s=render_sql(a,moves,cats,release,commit=commit)
        dest=args.output/('LEGACY9_OWNER_APPROVED_APPLY.sql' if commit else 'LEGACY9_VALIDATE_ONLY_ROLLBACK.sql')
        dest.write_text(s,encoding='utf8')
        print(f'LEGACY9_SQL_PREPARED status=NOT_EXECUTED mode={args.mode} moves={len(moves)} file={dest}')
        return 0
    except (GateError,OSError,ValueError,KeyError) as exc:
        print(f'LEGACY9_BLOCKED: {exc}',file=sys.stderr)
        return 2

if __name__=='__main__':
    sys.exit(main())
