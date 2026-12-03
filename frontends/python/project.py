"""Static Python source discovery and byte positions; no project execution."""
import ast
from bisect import bisect_left
import configparser
import hashlib
import io
import os
from pathlib import Path
import re
import tokenize
import tomllib
import unicodedata

EXCLUDED = {
    'venv', 'virtualenv', 'env', 'site-packages', 'dist-packages', '__pycache__',
    'node_modules', 'build', 'dist', 'target', 'vendor', 'vendored', 'generated',
    'third_party', 'third-party', 'htmlcov',
}
SHEBANG = re.compile(rb'^#![^\r\n]*\bpython(?:[0-9]+(?:\.[0-9]+)*)?(?:\s|$)')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def discover(root):
    sources, configs = {}, {}
    for base, dirs, files in os.walk(root, followlinks=False):
        base = Path(base)
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in EXCLUDED
                         and not (base / d).is_symlink()
                         and not (base / d / 'pyvenv.cfg').is_file())
        for name in sorted(files):
            path = base / name
            if path.is_symlink() or not path.is_file():
                continue
            if name in ('pyproject.toml', 'setup.cfg'):
                configs[path] = path.read_bytes()
            if path.suffix in ('.py', '.pyi'):
                sources[path] = path.read_bytes()
            elif not path.suffix and not name.startswith('.'):
                with path.open('rb') as stream:
                    if SHEBANG.match(stream.readline(512)):
                        stream.seek(0)
                        sources[path] = stream.read()
    return sources, configs


def configuration(root, configs):
    roots = {root}
    packages, issues = {}, []
    if (root / 'src').is_dir() and not (root / 'src').is_symlink():
        roots.add(root / 'src')
    for path, data in sorted(configs.items()):
        directory = path.parent
        roots.add(directory)
        if (directory / 'src').is_dir() and not (directory / 'src').is_symlink():
            roots.add(directory / 'src')
        if path.name == 'setup.cfg':
            try:
                cfg = configparser.ConfigParser(interpolation=None)
                cfg.read_string(data.decode('utf-8'))
                if cfg.has_option('metadata','name'):
                    packages[directory.relative_to(root).as_posix()] = cfg.get('metadata','name')
                for mapping in cfg.get('options','package_dir',fallback='').splitlines():
                    if not mapping.strip():
                        continue
                    key, sep, value = mapping.partition('=')
                    candidate = (directory / value.strip()).resolve()
                    if sep and not key.strip() and candidate.is_relative_to(root) and candidate.is_dir():
                        roots.add(candidate)
                    else:
                        issues.append('Unsupported setup.cfg package mapping: '+path.relative_to(root).as_posix())
            except (configparser.Error, UnicodeError, OSError):
                issues.append('Unreadable setup.cfg: '+path.relative_to(root).as_posix())
            continue
        try:
            doc = tomllib.loads(data.decode('utf-8'))
            project = doc.get('project', {})
            if isinstance(project.get('name'), str):
                packages[directory.relative_to(root).as_posix()] = project['name']
            setuptools = doc.get('tool', {}).get('setuptools', {})
            mappings = setuptools.get('package-dir', {})
            for package, value in mappings.items():
                candidate = (directory / value).resolve()
                if not package and candidate.is_relative_to(root) and candidate.is_dir():
                    roots.add(candidate)
                else:
                    issues.append('Unsupported explicit package mapping: ' + path.relative_to(root).as_posix())
            if project.get('dynamic'):
                issues.append('Dynamic packaging metadata is not evaluated: ' + path.relative_to(root).as_posix())
        except (ValueError, TypeError, AttributeError, OSError):
            issues.append('Unreadable static project configuration: ' + path.relative_to(root).as_posix())
    return sorted(roots, key=lambda p: (-len(p.parts), p.as_posix())), packages, issues


class Source:
    """One physical source; AST byte columns and Jedi character columns differ."""
    def __init__(self, raw, path):
        self.raw = raw
        self.path = path
        self.text = None
        self.error = None
        self.lines = []
        try:
            encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
            text = raw.decode(encoding)
            bom = 3 if raw.startswith(b'\xef\xbb\xbf') else 0
            if text.encode('utf-8') != raw[bom:]:
                raise UnicodeError('Source cannot be represented as exact UTF-8')
            self.text = text
            offset = bom
            for match in re.finditer(r'[^\r\n]*(?:\r\n|\r|\n|$)', text):
                physical = match.group()
                if not physical and match.start() != len(text):
                    continue
                line = physical.rstrip('\r\n')
                columns = None
                if not line.isascii():
                    columns = [0]
                    for char in line:
                        columns.append(columns[-1] + len(char.encode('utf-8')))
                self.lines.append((offset, columns, line))
                offset += len(physical.encode('utf-8'))
        except (SyntaxError, UnicodeError, LookupError, ValueError) as exc:
            self.error = type(exc).__name__

    def parse_tree(self):
        if self.text is None:
            return None
        try:
            return ast.parse(self.text, filename=str(self.path), type_comments=True)
        except (SyntaxError, ValueError) as exc:
            self.error = type(exc).__name__
            return None

    def byte(self, line, column):
        return self.lines[line - 1][0] + column

    def character(self, line, byte_column):
        columns = self.lines[line - 1][1]
        return byte_column if columns is None else bisect_left(columns, byte_column)

    def span(self, node):
        return [self.byte(node.lineno, node.col_offset),
                self.byte(node.end_lineno, node.end_col_offset)]

    def name_span(self, line, column, name):
        offset, columns, text = self.lines[line-1]
        end = column
        while end < len(text) and ('a'+text[end]).isidentifier():
            end += 1
        if unicodedata.normalize('NFKC', text[column:end]) != unicodedata.normalize('NFKC',name):
            return None
        return [offset+column, offset+end] if columns is None else [offset+columns[column], offset+columns[end]]
