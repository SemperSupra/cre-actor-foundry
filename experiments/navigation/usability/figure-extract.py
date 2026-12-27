#!/usr/bin/env python3
"""Extract a factual static Python-module relationship graph from SymPy 1.14.0.

Uses installed distribution file inventory, does not execute/import SymPy, and
emits only identifiers and explicit internal import relationships, no source.
"""
import argparse
import ast
import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path, PurePosixPath
from collections import Counter


def generate(distribution='sympy'):
    dist = importlib.metadata.distribution(distribution)
    if dist.version != '1.14.0':
        raise ValueError(f'Expected SymPy 1.14.0; found {dist.version}')
    modules = {}
    for entry in dist.files or []:
        rel = PurePosixPath(str(entry))
        if rel.parts[0] != 'sympy' or rel.suffix != '.py':
            continue
        package = rel.name == '__init__.py'
        module = '.'.join(rel.parts[:-1] if package else (*rel.parts[:-1], rel.stem))
        assert module not in modules, f'Duplicate module {module}'
        modules[module] = (Path(dist.locate_file(entry)), package, str(rel))
    edges = set()
    parse_failures = []
    source_receipt = hashlib.sha256()
    groups = {}
    def add(source, destination):
        # Only exact inventoried module identifiers, no guesses about exports.
        if destination in modules and source != destination:
            edges.add((source, destination))
    for name in sorted(modules):
        path, ispackage, rel = modules[name]
        data = path.read_bytes()
        source_receipt.update(f'{rel}\0{hashlib.sha256(data).hexdigest()}\n'.encode())
        bits = name.split('.')
        groups[name] = '.'.join(bits[:2]) if len(bits)>2 or (len(bits)==2 and ispackage) else 'sympy (root)'
        try:
            tree = ast.parse(data, filename=rel)
        except (SyntaxError, ValueError) as err:
            parse_failures.append((rel, str(err)))
            continue
        package = name if ispackage else name.rpartition('.')[0]
        for statement in ast.walk(tree):
            if isinstance(statement, ast.Import):
                for alias in statement.names:
                    add(name, alias.name)
            elif isinstance(statement, ast.ImportFrom):
                target = statement.module or ''
                if statement.level:
                    try:
                        target = importlib.util.resolve_name('.'*statement.level+target, package)
                    except ImportError:
                        continue
                add(name, target)
                for alias in statement.names:
                    if alias.name != '*':
                        add(name, target+'.'+alias.name)
    nodes = sorted(modules)
    edges = sorted(edges)
    assert len(nodes)>1000 and not parse_failures
    assert len(set(nodes))==len(nodes) and len(set(edges))==len(edges)
    assert all(a in modules and b in modules and a!=b for a,b in edges)
    result = {'nodes':nodes, 'edges':edges, 'groups':groups}
    stats = {'distribution':dist.name, 'version':dist.version, 'node_count':len(nodes), 'edge_count':len(edges),
             'groups':len(set(groups.values())), 'test_nodes':sum('tests' in m.split('.') or m.split('.')[-1].startswith('test_') for m in nodes),
             'isolated_nodes':len(set(nodes)-{v for pair in edges for v in pair}), 'parse_failures':parse_failures,
             'source_inventory_sha256':source_receipt.hexdigest(), 'max_group_size':max(Counter(groups.values()).values())}
    return result, stats

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args=parser.parse_args()
    graph, stats=generate()
    raw=(json.dumps(graph, ensure_ascii=True,separators=(',',':'),sort_keys=True)+'\n').encode()
    args.output.write_bytes(raw)
    stats['fixture_sha256']=hashlib.sha256(raw).hexdigest()
    print(json.dumps(stats,sort_keys=True))
