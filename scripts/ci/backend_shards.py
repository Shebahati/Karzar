#!/usr/bin/env python3
"""Deterministic full-collection sharding; weights are hints, never an allowlist."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

WEIGHTS = Path(__file__).with_name('backend_shard_weights.csv')
ARTIFACT_PREFIX = 'karzar-backend-shard-'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_weights(path=WEIGHTS):
    result = {}
    with Path(path).open(newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            name = row['module']
            p = f'tests/{name}.py'
            require(re.fullmatch(r'test_[a-zA-Z0-9_]+', name) and p not in result, 'invalid/duplicate weight')
            n, ms = (int(row[k]) for k in ('count', 'ms'))
            require(n > 0 and ms >= 0, 'invalid weight')
            result[p] = (n, ms)
    require(result, 'empty weights')
    return result


def module_of(node):
    module, sep, suffix = node.partition('::')
    p = PurePosixPath(module)
    require(bool(sep and suffix) and not p.is_absolute() and '..' not in p.parts and p.suffix == '.py', f'invalid node: {node}')
    return module


def partition(nodes, weights):
    require(nodes and len(nodes) == len(set(nodes)), 'empty or duplicate collection')
    counts = collections.Counter(module_of(n) for n in nodes)
    require(len(counts) >= 2, 'at least two modules required')
    # Unknown or expanded modules remain mandatory. Historical durations only balance load.
    estimated = {}
    for module, n in counts.items():
        if module in weights:
            old_n, old_ms = weights[module]
            estimated[module] = max(1, round(old_ms*n/old_n))
        else:
            estimated[module] = 300*n
    bins = [set(), set()]
    loads = [0, 0]
    for module in sorted(counts, key=lambda p: (-estimated[p], p)):
        i = min(range(2), key=lambda x: (loads[x], len(bins[x]), x))
        bins[i].add(module)
        loads[i] += estimated[module]
    require(all(bins), 'empty shard')
    return [[n for n in nodes if module_of(n) in b] for b in bins]


def identity():
    return {k: os.environ[k] for k in ('GITHUB_SHA','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT')}


def check_outcomes(nodes, outcomes):
    require(isinstance(outcomes, dict) and set(outcomes) == set(nodes) and len(nodes) == len(outcomes), 'missing/extra outcomes')
    require(all(v in ('passed','skipped','xfailed','xpassed') for v in outcomes.values()), 'nonpassing outcome')


def verify_reports(reports, weights, expected_identity):
    require(len(reports) == 2, 'expected exactly two reports')
    reports = sorted(reports, key=lambda x: x['index'])
    require([r['index'] for r in reports] == [0,1], 'duplicate/missing shard')
    full = reports[0]['collection']
    assigned = partition(full, weights)
    combined = {}
    for i, report in enumerate(reports):
        require(report['identity'] == expected_identity and report['exitstatus'] == 0 and report['valid'] is True, 'invalid report identity/status')
        require(report['collection'] == full, 'collection mismatch between runners')
        require(report['selected'] == assigned[i], 'incorrect assignment/order')
        outcomes = report['outcomes']
        check_outcomes(assigned[i], outcomes)
        require(not (combined.keys() & outcomes.keys()), 'duplicate execution')
        combined.update(outcomes)
    check_outcomes(full, combined)
    require(reports[0]['coverage_version'] == reports[1]['coverage_version'], 'coverage version mismatch')
    return combined


def outcome_from_phases(phases):
    require(set(phases) in ({'setup','call','teardown'}, {'setup','teardown'}), 'missing/extra phases')
    require(phases['teardown'] == ('passed', False), 'teardown failed')
    setup, setup_x = phases['setup']
    if setup == 'skipped':
        require('call' not in phases, 'call after skipped setup')
        return 'xfailed' if setup_x else 'skipped'
    require(setup == 'passed' and not setup_x and 'call' in phases, 'setup failed')
    call, call_x = phases['call']
    require(call in ('passed','skipped'), 'call failed')
    if call_x:
        return 'xpassed' if call == 'passed' else 'xfailed'
    return call


def selftest():
    import copy
    w = {'tests/test_a.py': (1,100), 'tests/test_b.py': (1,200), 'tests/test_deleted.py': (2,50)}
    full = ['tests/test_a.py::test_a','tests/test_a.py::test_new','tests/test_b.py::test_b','tests/new/test_c.py::test_c']
    expected = {n:'passed' for n in full}; expected[full[1]]='skipped'
    ident={'GITHUB_SHA':'abc','GITHUB_RUN_ID':'1','GITHUB_RUN_ATTEMPT':'1'}
    assigned=partition(full,w)
    reports=[dict(index=i,identity=ident,exitstatus=0,valid=True,collection=full,selected=ns,outcomes={n:expected[n] for n in ns},coverage_version='x') for i,ns in enumerate(assigned)]
    require(verify_reports(reports,w,ident)==expected,'positive reconciliation failed')
    negatives=[]
    for kind in ('missing','duplicate','wrong_commit','wrong_attempt','wrong_collection','failed','wrong_assignment','version','duplicate_node','nonpass'):
        bad=copy.deepcopy(reports)
        if kind=='missing': bad[0]['outcomes'].pop(next(iter(bad[0]['outcomes'])))
        elif kind=='duplicate': bad[1]['index']=0
        elif kind=='wrong_commit': bad[1]['identity']['GITHUB_SHA']='other'
        elif kind=='wrong_attempt': bad[1]['identity']['GITHUB_RUN_ATTEMPT']='2'
        elif kind=='wrong_collection': bad[1]['collection']=full[::-1]
        elif kind=='failed': bad[0]['exitstatus']=1
        elif kind=='wrong_assignment': bad[0]['selected']=bad[1]['selected']
        elif kind=='version': bad[0]['coverage_version']='other'
        elif kind=='duplicate_node': bad[0]['collection']=full+[full[0]]
        elif kind=='nonpass': bad[0]['outcomes'][next(iter(bad[0]['outcomes']))]='failed'
        try: verify_reports(bad,w,ident)
        except ValueError: negatives.append(kind)
        else: raise AssertionError('accepted '+kind)
    good=('passed',False); skip=('skipped',False); xf=('skipped',True); xp=('passed',True)
    for phases, expected_outcome in [({'setup':good,'call':good,'teardown':good},'passed'),({'setup':skip,'teardown':good},'skipped'),({'setup':xf,'teardown':good},'xfailed'),({'setup':good,'call':xf,'teardown':good},'xfailed'),({'setup':good,'call':xp,'teardown':good},'xpassed')]:
        require(outcome_from_phases(phases)==expected_outcome,'phase outcome mismatch')
    for phases in ({'setup':good,'call':('failed',False),'teardown':good},{'setup':good,'call':good},{'setup':good,'call':good,'teardown':('failed',False)}):
        try: outcome_from_phases(phases)
        except ValueError: pass
        else: raise AssertionError('accepted invalid phases')
    actual=read_weights(); historical=[f'{p}::test_{i}' for p,(n,_) in actual.items() for i in range(n)]
    bins=partition(historical,actual)
    require([len(x) for x in bins]==[1357,1545],'historical assignment changed')
    print('SHARDS_SELFTEST=PASS dynamic_new_removed_expanded=PASS negatives='+','.join(negatives))


def verify_artifacts(root):
    import coverage
    import shutil
    weights=read_weights()
    root=Path(root).resolve()
    ident=identity()
    names=[f'{ARTIFACT_PREFIX}{ident["GITHUB_RUN_ATTEMPT"]}-{i}' for i in range(2)]
    require(sorted(p.name for p in root.iterdir())==names,'unexpected artifact set')
    reports=[json.loads((root/n/'report.json').read_text()) for n in names]
    outcomes=verify_reports(reports,weights,ident)
    require(reports[0]['coverage_version']==coverage.__version__,'gate coverage version mismatch')
    combined_dir=root.parent/'combined-coverage'
    combined_dir.mkdir(exist_ok=False)
    repo=Path.cwd().resolve()
    for i,n in enumerate(names):
        src=root/n/'coverage.data'
        data=coverage.CoverageData(basename=str(src)); data.read()
        require(not data.has_arcs(),'unexpected branch coverage mode')
        files=data.measured_files(); require(files,'empty coverage')
        for f in files:
            p=Path(f).resolve()
            require(p.is_relative_to(repo/'app') and p.is_file(),'coverage path mismatch: '+f)
        shutil.copyfile(src,combined_dir/f'.coverage.{i}')
    env={**os.environ,'COVERAGE_FILE':str(combined_dir/'.coverage')}
    subprocess.run([sys.executable,'-m','coverage','combine','--keep',str(combined_dir)],env=env,check=True)
    subprocess.run([sys.executable,'-m','coverage','report','--fail-under=68'],env=env,check=True)
    subprocess.run([sys.executable,'-m','coverage','json','-o',str(combined_dir/'coverage.json')],env=env,check=True)
    pct=json.loads((combined_dir/'coverage.json').read_text())['totals']['percent_covered']
    summary={'identity':ident,'nodes':len(outcomes),'outcomes':dict(collections.Counter(outcomes.values())), 'coverage_pct':pct,'exact_partition':'PASS'}
    (combined_dir/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    (combined_dir/'outcomes.json').write_text(json.dumps(outcomes,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,indent=2)); print('BACKEND_COMBINED_GATE=PASS')


if __name__ != '__main__':
    import pytest
    import coverage
    _weights=None; _full=[]; _selected=[]; _reports={}; _errors=[]; _index=None

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(session,config,items):
        global _weights,_full,_selected,_index
        _weights=read_weights(os.environ.get('KARZAR_SHARD_WEIGHTS',str(WEIGHTS)))
        _index=int(os.environ['KARZAR_SHARD_INDEX']); require(_index in (0,1),'invalid shard index')
        _full=[i.nodeid for i in items]
        _selected=partition(_full,_weights)[_index]
        chosen=set(_selected); removed=[i for i in items if i.nodeid not in chosen]
        items[:]=[i for i in items if i.nodeid in chosen]
        config.hook.pytest_deselected(items=removed)

    def pytest_collection_finish(session):
        require([i.nodeid for i in session.items]==_selected,'postpartition collection changed')

    def pytest_runtest_logreport(report):
        node=report.nodeid; phases=_reports.setdefault(node,{})
        if report.when in phases: _errors.append('duplicate phase: '+node)
        phases[report.when]=(report.outcome,hasattr(report,'wasxfail'))

    def pytest_sessionfinish(session,exitstatus):
        report_path=Path(os.environ['KARZAR_SHARD_REPORT']); valid=False; outcomes={}; error=None
        try:
            require(exitstatus==0 and _weights is not None and not _errors,'pytest nonzero or invalid report phases')
            require(set(_reports)==set(_selected),'executed node scope mismatch')
            outcomes={n:outcome_from_phases(p) for n,p in _reports.items()}
            check_outcomes(_selected,outcomes); valid=True
        except Exception as exc:
            error=str(exc)
            if exitstatus==0: session.exitstatus=pytest.ExitCode.TESTS_FAILED
        report_path.parent.mkdir(parents=True,exist_ok=True)
        report_path.write_text(json.dumps(dict(index=_index,identity=identity(),exitstatus=int(session.exitstatus),valid=valid,collection=_full,selected=_selected,outcomes=outcomes,error=error,coverage_version=coverage.__version__),ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('mode',choices=('selftest','verify')); parser.add_argument('--artifacts',type=Path); args=parser.parse_args()
    if args.mode=='selftest': selftest()
    else:
        require(args.artifacts is not None,'missing artifacts path'); verify_artifacts(args.artifacts)
