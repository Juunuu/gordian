#!/usr/bin/env python3
"""Cargo RUSTC_WRAPPER. The private trace contains compiler environment; never publish it."""
import json
import os
import subprocess
import sys
from pathlib import Path


def has(args, name):
    return any(a == name or a.startswith(name + '=') for a in args)


def is_compilation(args):
    modes=set()
    for i,arg in enumerate(args):
        if arg.startswith('--json='): modes.update(arg.split('=',1)[1].split(','))
        elif arg=='--json' and i+1<len(args): modes.update(args[i+1].split(','))
    return all(has(args,k) for k in ('--crate-name','--out-dir','--emit')) and 'artifacts' in modes


def main():
    compiler, *args = sys.argv[1:]
    if not is_compilation(args):
        os.execvp(compiler, [compiler, *args])
    directory = Path(os.environ['GORDIAN_TRACE'])
    # mkstemp avoids PID reuse even on large workspaces.
    import tempfile
    fd, name = tempfile.mkstemp(prefix='unit-', suffix='.json', dir=directory)
    os.close(fd)
    path = Path(name)
    cfg = subprocess.run([compiler, *args, '--print', 'cfg'], capture_output=True,
                         text=True, encoding='utf-8', close_fds=False)
    # The real compiler receives its unchanged invocation, including Cargo's jobserver.
    record = dict(args=args, cwd=os.getcwd(), env=dict(os.environ), cfg=cfg.stdout.splitlines(),
                  print_exit=cfg.returncode, artifacts=[], exit=None)
    if cfg.returncode:
        print(cfg.stderr, file=sys.stderr)
        path.write_text(json.dumps(record))
        return cfg.returncode
    with subprocess.Popen([compiler, *args], stderr=subprocess.PIPE, close_fds=False) as process:
        assert process.stderr is not None
        for line in process.stderr:
            try:
                msg = json.loads(line)
                if msg.get('$message_type') == 'artifact' and msg.get('emit') in ('metadata', 'link'):
                    record['artifacts'].append(msg['artifact'])
            except (ValueError, AttributeError):
                pass
            sys.stderr.buffer.write(line)
            sys.stderr.buffer.flush()
        record['exit'] = process.wait()
    path.write_text(json.dumps(record))
    return record['exit']


if __name__ == '__main__':
    sys.exit(main())
