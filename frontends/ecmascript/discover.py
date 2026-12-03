"""Cheap eligibility probe; the compiler owns ECMAScript project discovery."""
import re

SOURCE = re.compile(r'\.(?:[cm]?[jt]s|[jt]sx)$',re.I)
IGNORED = {'vendor','vendors','dist','build','out','coverage'}


def discover(root, paths):
    inputs, found = [], False
    for p in paths:
        if any(d in IGNORED for d in p.relative_to(root).parts[:-1]):
            continue
        if SOURCE.search(p.name):
            inputs.append(p)
            found = True
        elif p.name.endswith('.json'):
            # Extended compiler configurations can use arbitrary JSON names.
            inputs.append(p)
    return ([root],inputs) if found else ([],[])
