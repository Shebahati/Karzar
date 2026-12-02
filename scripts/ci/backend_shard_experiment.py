#!/usr/bin/env python3
"""Fixed-snapshot, two-runner CI pilot; does not replace the required test check."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import re
import subprocess
import sys
from pathlib import Path

WEIGHTS = Path(__file__).with_name('backend_shard_weights.csv')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_weights(path=WEIGHTS):
    result = {}
    with Path(path).open(newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            name = row['module']
            require(re.fullmatch(r'test_[a-zA-Z0-9_]+', name) and f'tests/{name}.py' not in result, 'invalid/duplicate module')
            n, ms, skipped = (int(row[k]) for k in ('count', 'ms', 'skipped'))
            require(n > 0 and ms >= 0 and 0 <= skipped <= n, 'invalid weight')
            result[f'tests/{name}.py'] = (n, ms, skipped)
    require(len(result) >= 2, 'empty plan')
    return result


def partition(weights):
    bins = [[], []]
    loads = [0, 0]
    for module, (_, ms, _) in sorted(weights.items(), key=lambda row: (-row[1][1], row[0])):
        i = min(range(2), key=lambda x: (loads[x], len(bins[x]), x))
        bins[i].append(module)
        loads[i] += ms
    require(all(bins), 'empty shard')
    return [sorted(x) for x in bins]


def module_of(node):
    module, sep, suffix = node.partition('::')
    require(bool(sep and suffix), f'invalid node: {node}')
    return module


def check_collection(nodes, weights):
    require(len(nodes) == len(set(nodes)), 'duplicate collection nodes')
    actual = collections.Counter(module_of(n) for n in nodes)
    expected = collections.Counter({p: v[0] for p, v in weights.items()})
    require(actual == expected, f'collection scope changed: missing/changed {expected.keys()-actual.keys()}, added {actual.keys()-expected.keys()}, count delta {dict(actual-expected)} / {dict(collections.Counter(expected)-actual)}')


def selected_nodes(nodes, weights, index):
    require(index in (0, 1), 'invalid shard index')
    check_collection(nodes, weights)
    modules = set(partition(weights)[index])
    return [n for n in nodes if module_of(n) in modules]


def check_outcomes(nodes, outcomes, weights):
    require(set(outcomes) == set(nodes) and len(nodes) == len(outcomes), 'missing/extra outcomes')
    require(all(v in ('passed', 'skipped') for v in outcomes.values()), 'nonpassing outcome')
    counts = collections.Counter(module_of(n) for n,v in outcomes.items() if v == 'skipped')
    for p in {module_of(n) for n in nodes}:
        require(counts[p] == weights[p][2], f'skip-count drift: {p}')


def verify_reports(reports, weights, commit):
    require(len(reports) == 2, 'expected exactly two reports')
    reports = sorted(reports, key=lambda x: x['index'])
    require([r['index'] for r in reports] == [0, 1], 'duplicate/missing shard')
    full = reports[0]['collection']
    check_collection(full, weights)
    combined = {}
    for i, report in enumerate(reports):
        require(report['commit'] == commit and report['exitstatus'] == 0 and report['valid'] is True, 'invalid report identity/status')
        require(report['collection'] == full, 'collection mismatch between runners')
        nodes = selected_nodes(full, weights, i)
        require(report['selected'] == nodes, 'incorrect assignment/order')
        outcomes = report['outcomes']
        check_outcomes(nodes, outcomes, weights)
        require(not (combined.keys() & outcomes.keys()), 'duplicate execution')
        combined.update(outcomes)
    check_outcomes(full, combined, weights)
    require(reports[0]['coverage_version'] == reports[1]['coverage_version'], 'coverage version mismatch')
    return combined


def outcome_from_phases(phases):
    require(set(phases) in ({'setup','call','teardown'}, {'setup','teardown'}), 'missing/extra phases')
    require(phases['teardown'] == 'passed', 'teardown failed')
    if phases['setup'] == 'skipped':
        require('call' not in phases, 'call after skipped setup')
        return 'skipped'
    require(phases['setup'] == 'passed' and phases.get('call') in ('passed','skipped'), 'setup/call failed')
    return phases['call']


def plan(weights):
    return [{'index': i, 'modules': len(b), 'nodes': sum(weights[p][0] for p in b),
             'estimated_s': sum(weights[p][1] for p in b)/1000,
             'skipped': sum(weights[p][2] for p in b)} for i,b in enumerate(partition(weights))]


def selftest():
    w = {'tests/test_a.py': (2, 100, 1), 'tests/test_b.py': (1, 200, 0), 'tests/test_c.py': (1, 50, 0)}
    full = ['tests/test_a.py::test_a','tests/test_a.py::test_skip','tests/test_b.py::test_b','tests/test_c.py::test_c']
    result = {n: 'skipped' if n.endswith('test_skip') else 'passed' for n in full}
    reports = []
    for i in range(2):
        selected = selected_nodes(full,w,i)
        reports.append(dict(index=i,commit='abc',exitstatus=0,valid=True,collection=full,selected=selected,
                            outcomes={n:result[n] for n in selected},coverage_version='x'))
    require(verify_reports(reports,w,'abc') == result, 'positive reconciliation failed')
    import copy
    negatives = []
    for kind in ('missing','duplicate','wrong_commit','wrong_collection','failed','skip_drift','wrong_assignment','version'):
        bad = copy.deepcopy(reports)
        if kind == 'missing': bad[0]['outcomes'].pop(next(iter(bad[0]['outcomes'])))
        elif kind == 'duplicate': bad[1]['index']=0
        elif kind == 'wrong_commit': bad[1]['commit']='other'
        elif kind == 'wrong_collection': bad[1]['collection']=full[::-1]
        elif kind == 'failed': bad[0]['exitstatus']=1
        elif kind == 'skip_drift':
            rr=next(x for x in bad if any(v=='skipped' for v in x['outcomes'].values()))
            rr['outcomes'][next(n for n,v in rr['outcomes'].items() if v=='skipped')]='passed'
        elif kind == 'wrong_assignment': bad[0]['selected']=bad[1]['selected']
        elif kind == 'version': bad[0]['coverage_version']='other'
        try: verify_reports(bad,w,'abc')
        except ValueError: negatives.append(kind)
        else: raise AssertionError('accepted '+kind)
    require(outcome_from_phases({'setup':'passed','call':'passed','teardown':'passed'})=='passed','phase pass')
    require(outcome_from_phases({'setup':'skipped','teardown':'passed'})=='skipped','phase skip')
    for phases in ({'setup':'passed','call':'failed','teardown':'passed'}, {'setup':'passed','call':'passed'}, {'setup':'passed','call':'passed','teardown':'failed'}):
        try: outcome_from_phases(phases)
        except ValueError: pass
        else: raise AssertionError('accepted invalid phases')
    actual=read_weights()
    require((len(actual),sum(x[0] for x in actual.values()),sum(x[1] for x in actual.values()),sum(x[2] for x in actual.values()))==(214,2902,880903,20),'historical weights integrity')
    print('SELFTEST=PASS negatives='+','.join(negatives))
    print(json.dumps(plan(actual),indent=2))


def verify_artifacts(root, commit):
    import coverage
    import shutil
    weights=read_weights()
    root=Path(root).resolve()
    require(sorted(p.name for p in root.iterdir())==['karzar-shard-0','karzar-shard-1'],'unexpected artifact set')
    reports=[json.loads((root/f'karzar-shard-{i}'/'report.json').read_text()) for i in range(2)]
    outcomes=verify_reports(reports,weights,commit)
    require(reports[0]['coverage_version']==coverage.__version__, 'gate coverage version mismatch')
    combined_dir=root.parent/'combined-coverage'
    combined_dir.mkdir(exist_ok=False)
    repo=Path.cwd().resolve()
    for i in range(2):
        src=root/f'karzar-shard-{i}'/'coverage.data'
        data=coverage.CoverageData(basename=str(src))
        data.read()
        require(not data.has_arcs(), 'unexpected branch coverage mode')
        files=data.measured_files()
        require(bool(files), 'empty coverage')
        for f in files:
            p=Path(f).resolve()
            require(p.is_relative_to(repo/'app') and p.is_file(),'coverage path mismatch: '+f)
        shutil.copyfile(src,combined_dir/f'.coverage.{i}')
    env={**os.environ,'COVERAGE_FILE':str(combined_dir/'.coverage')}
    subprocess.run([sys.executable,'-m','coverage','combine','--keep',str(combined_dir)],env=env,check=True)
    subprocess.run([sys.executable,'-m','coverage','report','--fail-under=68'],env=env,check=True)
    subprocess.run([sys.executable,'-m','coverage','json','-o',str(combined_dir/'coverage.json')],env=env,check=True)
    pct=json.loads((combined_dir/'coverage.json').read_text())['totals']['percent_covered']
    require(pct>=72.95, f'pilot coverage regression relative to PR651: {pct:.4f}%')
    summary={'commit':commit,'nodes':len(outcomes),'outcomes':dict(collections.Counter(outcomes.values())),
             'coverage_pct':pct,'exact_partition':'PASS','baseline_module_counts':'PASS',
             'baseline_exact_per_node_comparison':'PENDING_HOSTED_LOG_RECONCILIATION'}
    (combined_dir/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    (combined_dir/'outcomes.json').write_text(json.dumps(outcomes,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,indent=2)); print('SHARD_EXPERIMENT_GATE=PASS')


# Loaded exclusively via `pytest -p scripts.ci.backend_shard_experiment`.
if __name__ != '__main__':
    import pytest
    import coverage
    _weights = None
    _full = []
    _selected = []
    _reports = {}
    _errors = []
    _index = None

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(session, config, items):
        global _weights, _full, _selected, _index
        _weights = read_weights(os.environ.get('KARZAR_SHARD_WEIGHTS',str(WEIGHTS)))
        _index = int(os.environ['KARZAR_SHARD_INDEX'])
        _full = [i.nodeid for i in items]
        _selected = selected_nodes(_full,_weights,_index)
        chosen=set(_selected)
        removed=[i for i in items if i.nodeid not in chosen]
        items[:]=[i for i in items if i.nodeid in chosen]
        config.hook.pytest_deselected(items=removed)

    def pytest_collection_finish(session):
        require([i.nodeid for i in session.items]==_selected,'postpartition collection changed')

    def pytest_runtest_logreport(report):
        node=report.nodeid
        phases=_reports.setdefault(node,{})
        if report.when in phases or hasattr(report,'wasxfail'):
            _errors.append('duplicate phase or xfail: '+node)
        phases[report.when]=report.outcome

    def pytest_sessionfinish(session, exitstatus):
        report_path=Path(os.environ['KARZAR_SHARD_REPORT'])
        valid=False; outcomes={}; error=None
        try:
            require(exitstatus==0 and _weights is not None and not _errors,'pytest nonzero or invalid report phases')
            require(set(_reports)==set(_selected),'executed node scope mismatch')
            outcomes={n:outcome_from_phases(p) for n,p in _reports.items()}
            check_outcomes(_selected,outcomes,_weights)
            valid=True
        except Exception as exc:
            error=str(exc)
            if exitstatus==0: session.exitstatus=pytest.ExitCode.TESTS_FAILED
        report_path.parent.mkdir(parents=True,exist_ok=True)
        report_path.write_text(json.dumps(dict(index=_index,commit=os.environ['GITHUB_SHA'],exitstatus=int(session.exitstatus),valid=valid,
                         collection=_full,selected=_selected,outcomes=outcomes,error=error,coverage_version=coverage.__version__),ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('selftest','plan','verify'))
    parser.add_argument('--artifacts',type=Path)
    args=parser.parse_args()
    if args.mode=='selftest': selftest()
    elif args.mode=='plan': print(json.dumps(plan(read_weights()),indent=2))
    else:
        require(args.artifacts is not None,'missing artifacts path')
        verify_artifacts(args.artifacts,os.environ['GITHUB_SHA'])
