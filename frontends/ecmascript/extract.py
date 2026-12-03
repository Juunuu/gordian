#!/usr/bin/env python3
"""Independent ECMAScript frontend, with canonical verification before publication."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from common import MapError, require
from snapshot import load_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    try:
        root, output = args.workspace.resolve(), args.output.resolve()
        require(root.is_dir(), 'Workspace must be a directory')
        require(not output.exists() and not output.is_relative_to(root),
                'Output must be fresh and outside the workspace')
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.gordian-ecmascript-', dir=output.parent) as temp:
            bundle = Path(temp) / 'bundle'
            subprocess.run(['node', str(HERE / 'extract.mjs'), str(root), str(bundle)], check=True)
            load_bundle(bundle)
            require(not output.exists(), 'Output appeared during extraction')
            bundle.rename(output)
        return 0
    except (MapError, OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f'ECMAScript extraction failed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
