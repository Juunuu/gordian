#!/usr/bin/env python3
"""Independent AST/Jedi producer of Gordian schema-3 observations."""
import argparse
import ast
from collections import Counter
from pathlib import Path
import platform
import subprocess
import sys
import sysconfig
import tempfile
import time

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]


def launch():
    # The caller's interpreter is trusted. The worker never processes site hooks,
    # PYTHONPATH or a project-selected environment.
    paths = sorted({sysconfig.get_path(k) for k in ('purelib', 'platlib')})
    command = [sys.executable, '-I', '-S', '-B', str(Path(__file__).resolve()), '--worker']
    for path in paths:
        command += ['--engine-path', path]
    return subprocess.call(command + sys.argv[1:])


def main():
    if '--worker' not in sys.argv:
        return launch()
    if not (sys.flags.isolated and sys.flags.no_site):
        raise RuntimeError('Worker requires isolated Python with site disabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--dependency-path', type=Path, action='append', default=[],
                        help='Static dependency source/stub search directory; never executed')
    parser.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--engine-path', action='append', default=[], help=argparse.SUPPRESS)
    args = parser.parse_args()
    # Only the installed engine and Gordian's own modules are imported here.
    sys.path.extend(args.engine_path)
    sys.path.insert(0, str(CORE))
    sys.path.insert(0, str(HERE))
    from common import MapError
    try:
        extract(args)
    except (MapError, OSError, ValueError, RuntimeError, ImportError) as exc:
        print(f'Python extraction failed: {exc}', file=sys.stderr)
        return 1
    return 0


def static_engine(cache, search, installed, stdlib):
    import jedi
    import parso
    from jedi.api.environment import InterpreterEnvironment
    from jedi.inference.compiled import access
    from jedi.inference import sys_path as jedi_sys_path
    from jedi.inference.compiled.subprocess import functions
    if (jedi.__version__, parso.__version__) != ('0.20.0', '0.8.7'):
        raise RuntimeError('Install the exact Python frontend requirements')
    jedi.settings.cache_directory = str(cache)
    jedi.settings.auto_import_modules = []
    jedi.settings.allow_unsafe_interpreter_executions = False
    # Jedi's compiled path normally calls __import__, even with unsafe
    # extensions disabled when a module lies on its base search path.
    # Permit only objects of already loaded interpreter builtin modules.
    def builtin_only(state, dotted_name, sys_path):
        if dotted_name in sys.builtin_module_names and dotted_name in sys.modules:
            return access.create_access_path(state, sys.modules[dotted_name])
        return None
    access.load_module = builtin_only
    # Source code cannot change the controlled static search environment.
    jedi_sys_path.check_sys_path_modifications = lambda module_context: []
    original_info = functions.get_module_info
    def within_search(path):
        return any(Path(path).resolve().is_relative_to(base) for base in search)
    def static_info(state, sys_path=None, full_name=None, **kwargs):
        if sys_path is not None:
            sys_path = [p for p in sys_path if within_search(p)]
        if kwargs.get('path') is not None:
            kwargs['path'] = [p for p in kwargs['path'] if within_search(p)]
            if not kwargs['path']:
                return None, None
        value, package = original_info(state, sys_path=sys_path, full_name=full_name, **kwargs)
        path = getattr(value, 'path', None)
        if path is not None and not within_search(path):
            return None, None
        return value, package
    functions.get_module_info = static_info
    # Defence in depth: reject project/dependency file execution and process
    # creation. This is not an OS sandbox or a defence against engine exploits.
    runtime = [stdlib]
    if sys.platform == 'win32':
        runtime.append(Path(sys.base_prefix, 'DLLs').resolve())
    trusted = [Path(jedi.__file__).resolve().parent, Path(parso.__file__).resolve().parent]
    own = {HERE / 'extract.py', HERE / 'project.py', CORE / 'common.py', CORE / 'snapshot.py'}
    def audit(event, args):
        if event in ('subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn'):
            raise RuntimeError('Semantic worker may not launch processes')
        name = (args[0].co_filename if event == 'exec' else
                args[1] if event == 'import' else None)
        if isinstance(name, str) and not name.startswith('<'):
            p = Path(name).resolve()
            is_stdlib = any(p.is_relative_to(t) for t in runtime) and not any(
                p.is_relative_to(t) for t in installed)
            if p not in own and not is_stdlib and not any(p.is_relative_to(t) for t in trusted):
                raise RuntimeError('Semantic worker denied non-engine code execution')
    sys.addaudithook(audit)
    return jedi, parso, InterpreterEnvironment()


class Observations:
    def __init__(self, root, raw, configs, roots, packages, search, jedi, environment, limitations):
        from project import Source
        from snapshot import digest
        self.digest = digest
        self.root, self.raw, self.roots = root, raw, roots
        self.search = search
        self.jedi, self.environment = jedi, environment
        self.project = jedi.Project(root, sys_path=[str(p) for p in search],
                                    smart_sys_path=False, load_unsafe_extensions=False)
        self.sources = {p: Source(data, p) for p, data in raw.items()}
        self.external_sources = {}
        self.files, self.modules, self.entities, self.relationships, self.contexts = {}, {}, {}, {}, {}
        self.file_by_path, self.module_by_path, self.definitions = {}, {}, {}
        self.coverage, self.diagnostics, self.omitted = [], [], []
        self.limitations = limitations
        self.config = dict(import_roots=[p.relative_to(root).as_posix() for p in roots],
                           packages=packages, dependency_search=[{'slot':i,'name':p.name} for i,p in enumerate(search)
                                                                if p not in roots],
                           interpreter=platform.python_version(), platform=sys.platform,
                           implementation=platform.python_implementation(),
                           encoding='exact UTF-8; optional BOM', smart_sys_path=False,
                           compiled_imports='already-loaded interpreter builtins only')
        self.context = self.intern(self.contexts, dict(producer='python', root='workspace',
            package=packages.get('.', 'workspace'), member=True, label='Python workspace',
            anchor={'layout':'static-python'}, configuration=self.config, deps=[]))
        for path in self.sources:
            self.file(path)

    def intern(self, table, row):
        ident = self.digest(row)
        table.setdefault(ident, dict(row, id=ident))
        return ident

    def logical(self, path):
        if path in self.sources:
            return 'workspace/' + path.relative_to(self.root).as_posix(), 'workspace', None
        for index, base in enumerate(self.search):
            if path.is_relative_to(base):
                return f'external/search-{index}/' + path.relative_to(base).as_posix(), 'external', index
        # Jedi ships type stubs outside the normal import search list.
        base = Path(self.jedi.__file__).resolve().parent
        if path.is_relative_to(base):
            return 'runtime/jedi/' + path.relative_to(base).as_posix(), 'runtime', 'jedi'
        if path.is_relative_to(self.root):
            return 'external/excluded/' + path.relative_to(self.root).as_posix(), 'external', 'excluded'
        # Do not disclose absolute paths in portable observations.
        return 'external/other/' + self.digest(str(path)) + '/' + path.name, 'external', 'other'

    def file(self, path, referenced=False):
        from project import sha
        if path not in self.file_by_path:
            logical, scope, _ = self.logical(path)
            ident = self.digest(logical)
            src = self.sources.get(path)
            available = src is not None and src.text is not None
            roles = {}
            if src:
                parts = path.relative_to(self.root).parts
                if path.suffix == '.pyi':
                    roles = {'declaration': ['Python stub suffix']}
                elif 'tests' in parts or 'test' in parts or path.name.startswith('test_') or path.name=='conftest.py':
                    roles = {'test-support' if path.name=='conftest.py' else 'integration-test':
                             ['path-probable: Python test naming']}
                else:
                    roles = {'implementation': ['path-probable: Python source']}
            self.files[ident] = dict(id=ident, path=logical, language='python', encoding='utf-8',
                scope=scope, workspace=scope=='workspace', generated=False, available=available,
                sha256=sha(src.raw) if available else None, bytes=len(src.raw) if available else None,
                inventoried=src is not None, active_contexts=[],
                referenced=False, roles=roles)
            self.file_by_path[path] = ident
        ident = self.file_by_path[path]
        if referenced:
            self.files[ident]['referenced'] = True
        return ident

    def module(self, path, qualified=None):
        if path not in self.module_by_path:
            file = self.file(path)
            logical, scope, slot = self.logical(path)
            if scope == 'workspace':
                context = self.context
                relative = next(path.relative_to(r) for r in self.roots if path.is_relative_to(r))
                parts = list(relative.with_suffix('').parts)
                if parts[-1] == '__init__':
                    parts.pop()
                parts = parts or ['__init__']
            else:
                context = self.intern(self.contexts, dict(producer='python',
                    root=logical.rsplit('/', 1)[0], package=qualified or path.stem,
                    member=False, label=qualified or path.stem, anchor={'external':str(slot)},
                    configuration=self.config, deps=[]))
                parts = (qualified or path.stem).split('.')
            self.module_by_path[path] = self.intern(self.modules,
                dict(context=context, path=parts, source={'file':file,'bytes':None}))
        return self.module_by_path[path]

    def entity(self, path, kind, name, qualified, span):
        module = self.module(path)
        return self.intern(self.entities, dict(context=self.modules[module]['context'],
            module=module, kind=kind, name=name, qualified=qualified,
            source={'file':self.file(path),'bytes':span}))

    def declaration(self, name):
        from project import Source
        path = name.module_path
        if path is None:
            # Compiled and source-less definitions have no architectural endpoint.
            return self.intern(self.entities, dict(context=None, module=None, kind=name.type,
                name=name.name, qualified=name.full_name, source=None))
        path = Path(path).resolve()
        key = (path, name.line, name.column, name.name, name.type)
        if key in self.definitions:
            return self.definitions[key]
        span = None
        if name.type != 'module' and name.line is not None and name.column is not None:
            src = self.sources.get(path)
            if src is None:
                if path not in self.external_sources:
                    try:
                        self.external_sources[path] = Source(path.read_bytes(), path)
                    except OSError:
                        self.external_sources[path] = None
                src = self.external_sources[path]
            if src and src.text is not None:
                try:
                    span = src.name_span(name.line, name.column, name.name)
                except (IndexError, ValueError):
                    pass
        self.module(path, name.module_name)
        ident = self.entity(path, name.type, name.name, name.full_name or name.name, span)
        self.definitions[key] = ident
        return ident

    def emit(self, path, owner, kind, facets, span, candidates=(), contract=False, indirect=False, boundary=None):
        source = self.file(path, True)
        targets = sorted(set(candidates))
        target = targets[0] if len(targets)==1 and not indirect else None
        resolution = ('indirect' if indirect or len(targets)>1 else
                      'unresolved' if target is None else 'contract' if contract else 'resolved')
        dest = self.entities[target]['source'] if target else None
        if dest:
            self.files[dest['file']]['referenced'] = True
        for alternative in targets:
            location = self.entities[alternative]['source']
            if location:
                self.files[location['file']]['referenced'] = True
        evidence = {'references':{f'alternative_{i}':{'table':'entities','id':v}
                                    for i,v in enumerate(targets) if v != target}}
        if boundary:
            fact, argument = boundary
            evidence['metadata'] = {'boundary_candidate':fact}
            evidence['locations'] = {'boundary_argument':{'file':source,'bytes':argument}}
        self.intern(self.relationships, dict(kind=kind, facets=sorted(facets), context=self.context,
            owner=owner, target=target, site={'file':source,'bytes':span}, target_site=dest,
            from_file=source, to_file=dest['file'] if dest else None,
            resolution=resolution, evidence=evidence))

    def inspect(self, path, src):
        module = self.module(path)
        label = '.'.join(self.modules[module]['path'])
        tree = src.parse_tree()
        if tree is None:
            self.omitted.append({'source':self.files[self.file(path)]['path'],'reason':src.error})
            return
        self.files[self.file(path)]['active_contexts'] = [self.context]
        script = self.jedi.Script(src.text, path=path, project=self.project, environment=self.environment)
        declarations = {}
        try:
            for name in script.get_names(all_scopes=True, definitions=True, references=False):
                if name.module_path and Path(name.module_path).resolve()==path:
                    ident = self.declaration(name)
                    declarations.setdefault((name.line, name.name, name.type), []).append(ident)
        except (ValueError, TypeError, KeyError, RecursionError, AttributeError) as exc:
            self.diagnostic(path, module, None, exc)
        owner = self.entity(path, 'module', label.split('.')[-1], label, None)
        visitor = Operations(self, path, src, script, declarations, owner, label)
        visitor.visit(tree)
        self.coverage.append(dict(context=self.context, module=module,
            site={'file':self.file(path),'bytes':None}, considered=visitor.considered,
            unresolved=visitor.unresolved, diagnostic_count=visitor.errors))

    def diagnostic(self, path, module, span, exc):
        self.diagnostics.append(dict(site={'file':self.file(path),'bytes':span},
            module=module, message=type(exc).__name__))

    def snapshot(self, configs, versions):
        from project import sha
        counts = Counter(r['resolution'] for r in self.relationships.values())
        return dict(schema=3, producers={'python':{'version':'0.1.0','compatibility':{
            **versions, 'boundary_facts':{'process.script':1}, 'normalizer':sha((HERE/'extract.py').read_bytes()),
            'discovery':sha((HERE/'project.py').read_bytes())}}},
            selection=self.config, status='degraded_static' if self.omitted or self.diagnostics else 'partial_static',
            limitations=self.limitations, coverage={'resolution_unresolved':counts['unresolved'],
                'resolution_indirect':counts['indirect'], 'resolution_contract':counts['contract'],
                'resolution_resolved':counts['resolved']},
            diagnostics={'semantic_errors':len(self.diagnostics)}, omitted_units=self.omitted,
            file_coverage=self.coverage, diagnostic_sites=self.diagnostics,
            contexts=sorted(self.contexts.values(),key=lambda r:r['id']),
            modules=sorted(self.modules.values(),key=lambda r:r['id']),
            files=sorted(self.files.values(),key=lambda r:r['id']),
            entities=sorted(self.entities.values(),key=lambda r:r['id']),
            relationships=sorted(self.relationships.values(),key=lambda r:r['id']),
            provenance={'inputs':{p.relative_to(self.root).as_posix():sha(data)
                                  for p,data in sorted({**self.raw,**configs}.items())}})


class Operations(ast.NodeVisitor):
    """AST supplies operation and lexical owner; Jedi supplies declarations."""
    def __init__(self, obs, path, source, script, declarations, owner, qualified):
        self.obs, self.path, self.source, self.script = obs, path, source, script
        self.declarations, self.owner, self.qualified = declarations, owner, qualified
        self.considered = self.unresolved = self.errors = 0
        self.cache = {}

    def query(self, line, column):
        key = line, column
        if key not in self.cache:
            try:
                # goto gives declarations rather than inferred return values.
                self.cache[key] = self.script.goto(line, column, follow_imports=True, prefer_stubs=True)
            except (ValueError, TypeError, KeyError, RecursionError, AttributeError) as exc:
                self.errors += 1
                self.obs.diagnostic(self.path, self.obs.module(self.path), None, exc)
                self.cache[key] = []
        return self.cache[key]

    def location(self, node):
        if isinstance(node, ast.Attribute):
            line = node.end_lineno
            end = self.source.character(line,node.end_col_offset)
            text = self.source.lines[line-1][2][:end]
            column = len(text)
            while column and ('a'+text[column-1]).isidentifier():
                column -= 1
            return line, column
        return node.lineno, self.source.character(node.lineno,node.col_offset)

    def operation(self, node, kind, facets, contract=False, indirect=False, position=None, call=None):
        line, column = position or self.location(node)
        names = self.query(line,column)
        targets = [self.obs.declaration(n) for n in names]
        if kind == 'call':
            types = {n.type for n in names}
            if types == {'class'}:
                kind = 'constructor'
            elif types == {'function'} and isinstance(node, ast.Attribute):
                receiver = (self.query(*self.location(node.value))
                            if isinstance(node.value,(ast.Name,ast.Attribute)) else [])
                if not receiver or any(n.type!='module' for n in receiver):
                    kind, contract = 'method_call', True
            elif types != {'function'}:
                indirect = bool(names)
        elif kind == 'reference' and names and all(n.type in ('function','class') for n in names):
            kind, facets = 'callable_reference', ['behaviour']
        if any(n.module_path and Path(n.module_path).suffix=='.pyi' for n in names):
            contract = True
        if not targets:
            self.unresolved += 1
        self.considered += 1
        self.obs.emit(self.path,self.owner,kind,facets,self.source.span(node),targets,contract,indirect,
                      self.process_boundary(call,names) if call is not None else None)
        return names

    def expression(self, node, kind, facets, contract=False):
        if node is None:
            return
        if isinstance(node,(ast.Name,ast.Attribute)):
            self.operation(node,kind,facets,contract)
            if isinstance(node,ast.Attribute):
                self.visit(node.value)
        elif isinstance(node, ast.Call) and kind == 'decorator':
            self.expression(node.func,kind,facets,contract)
            for argument in node.args:
                self.visit(argument)
            for keyword in node.keywords:
                self.visit(keyword.value)
        elif isinstance(node, ast.Subscript):
            self.expression(node.value,kind,facets,contract)
            self.expression(node.slice,kind,facets,contract)
        elif isinstance(node, (ast.Tuple,ast.List)):
            for child in node.elts:
                self.expression(child,kind,facets,contract)
        elif isinstance(node,ast.BinOp) and isinstance(node.op,ast.BitOr):
            self.expression(node.left,kind,facets,contract)
            self.expression(node.right,kind,facets,contract)
        elif isinstance(node,ast.Constant) and isinstance(node.value,str):
            # No fabricated forward-reference destination.
            self.considered += 1
            self.unresolved += 1
            self.obs.emit(self.path,self.owner,kind,facets,self.source.span(node))
        else:
            self.visit(node)

    def visit_Name(self, node):
        if isinstance(node.ctx,ast.Load):
            self.operation(node,'reference',[])

    def visit_Attribute(self,node):
        self.operation(node,'attribute_access',['behaviour'],contract=True)
        self.visit(node.value)

    def visit_Call(self,node):
        function = node.func
        if isinstance(function,(ast.Name,ast.Attribute)):
            names = self.operation(function,'call',['behaviour'],call=node)
            if isinstance(function,ast.Attribute):
                self.visit(function.value)
            # Recognize the mechanism by its semantic definition, not its spelling.
            if len(names)==1 and self.import_mechanism(names[0]):
                self.dynamic_import(node)
        else:
            self.considered += 1
            self.obs.emit(self.path,self.owner,'call',['behaviour'],self.source.span(function),indirect=True)
            self.visit(function)
        for argument in node.args:
            self.visit(argument)
        for keyword in node.keywords:
            self.visit(keyword.value)

    def standard(self, name, qualified):
        if name.full_name not in qualified:
            return False
        if name.module_path is None:
            return name.full_name.startswith('builtins.')
        path = Path(name.module_path).resolve()
        typeshed = Path(self.obs.jedi.__file__).resolve().parent/'third_party'/'typeshed'/'stdlib'
        stdlib = Path(sysconfig.get_path('stdlib')).resolve()
        return path.is_relative_to(typeshed) or (path.is_relative_to(stdlib) and
            not any(path.is_relative_to(p) for p in self.obs.roots))

    def standard_node(self,node,qualified):
        if not isinstance(node,(ast.Name,ast.Attribute)):
            return False
        names=self.query(*self.location(node))
        return len(names)==1 and self.standard(names[0],qualified)

    def script_path(self,node,allow_alias=True):
        # A small explicit expression grammar, not a Python interpreter.
        if isinstance(node,ast.Call) and len(node.args)==1 and not node.keywords:
            if self.standard_node(node.func,{'builtins.str'}):
                return self.script_path(node.args[0],allow_alias)
        if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Div) and isinstance(node.right,ast.Constant):
            value=node.right.value
            if isinstance(value,str) and value and not any(p in ('','.','..') for p in value.split('/')) and '\\' not in value and ':' not in value:
                base=self.script_path(node.left,allow_alias)
                return base/value if base is not None else None
        if isinstance(node,ast.Attribute) and node.attr=='parent':
            call=node.value
            if isinstance(call,ast.Call) and not call.args and not call.keywords and isinstance(call.func,ast.Attribute) and call.func.attr=='resolve':
                path=call.func.value
                if isinstance(path,ast.Call) and len(path.args)==1 and not path.keywords and self.standard_node(path.func,{'pathlib.Path'}):
                    arg=path.args[0]
                    if isinstance(arg,ast.Name) and arg.id=='__file__' and not self.bound_names('__file__'):
                        return self.path.parent
        if allow_alias and isinstance(node,ast.Name):
            assignments=[s for s in self.process_tree.body if isinstance(s,ast.Assign) and
                         len(s.targets)==1 and isinstance(s.targets[0],ast.Name) and s.targets[0].id==node.id]
            if len(assignments)==1 and self.bound_names(node.id)==1:
                stmt=assignments[0]
                names=self.query(*self.location(node))
                if len(names)==1 and names[0].module_path and Path(names[0].module_path).resolve()==self.path and names[0].line==stmt.lineno:
                    return self.script_path(stmt.value,False)
        return None

    def bound_names(self,name):
        return sum((isinstance(n,ast.Name) and n.id==name and isinstance(n.ctx,(ast.Store,ast.Del))) or
                   (isinstance(n,ast.arg) and n.arg==name) or
                   (isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==name) or
                   (isinstance(n,ast.alias) and (n.asname or n.name.split('.')[0])==name) or
                   (isinstance(n,ast.ExceptHandler) and n.name==name)
                   for n in ast.walk(self.process_tree))

    def process_boundary(self,node,names):
        apis={'subprocess.'+v for v in ('run','call','check_call','check_output','Popen')}
        if len(names)!=1 or not self.standard(names[0],apis):
            return None
        fact={'mechanism':'process.script','selector':None,'binding':None}
        # Retain the attempt for dynamic or unsupported forms, but never create
        # a concrete destination from them.
        if any(k.arg in (None,'executable') or (k.arg=='shell' and
                   not (isinstance(k.value,ast.Constant) and k.value.value is False)) for k in node.keywords):
            return fact,self.source.span(node)
        if not node.args or not isinstance(node.args[0],(ast.List,ast.Tuple)):
            return fact,self.source.span(node)
        argv=node.args[0].elts
        if len(argv)<2:
            return fact,self.source.span(node)
        exe=argv[0]
        if isinstance(exe,ast.Constant) and exe.value in ('node','python','python3'):
            interpreter='node' if exe.value=='node' else 'python'
        elif self.standard_node(exe,{'sys.executable'}):
            interpreter='python'
        else:
            return fact,self.source.span(node)
        if not hasattr(self,'process_tree'):
            self.process_tree=self.source.parse_tree()
        script=self.script_path(argv[1])
        # A relative literal is only a repository path with an explicit,
        # source-anchored working directory; never assume the launcher's cwd.
        arg=argv[1]
        if script is None and isinstance(arg,ast.Constant) and isinstance(arg.value,str):
            value=arg.value.removeprefix('./')
            if value and not any(p in ('','.','..') for p in value.split('/')) and '\\' not in value and ':' not in value:
                cwd=next((k.value for k in node.keywords if k.arg=='cwd'),None)
                if cwd is not None and (base:=self.script_path(cwd)) is not None:
                    script=base/value
        fact['binding']=interpreter
        if script is not None and script.is_relative_to(self.obs.root):
            fact['selector']='workspace/'+script.relative_to(self.obs.root).as_posix()
        return fact,self.source.span(argv[1])

    def import_mechanism(self,name):
        if name.full_name not in ('importlib.import_module','builtins.__import__'):
            return False
        if name.module_path is None:
            return name.full_name=='builtins.__import__'
        path=Path(name.module_path).resolve()
        typeshed=Path(self.obs.jedi.__file__).resolve().parent/'third_party'/'typeshed'/'stdlib'
        stdlib=Path(sysconfig.get_path('stdlib')).resolve()
        return path.is_relative_to(typeshed) or (path.is_relative_to(stdlib) and
                not any(path.is_relative_to(p) for p in self.obs.roots))

    def dynamic_import(self,node):
        self.considered += 1
        targets = []
        # A literal absolute module name is considered only after the caller
        # was resolved to the standard import mechanism. Let Jedi resolve it.
        if len(node.args)==1 and not node.keywords and isinstance(node.args[0],ast.Constant):
            value=node.args[0].value
            if isinstance(value,str) and all(p.isidentifier() for p in value.split('.')):
                try:
                    code='import '+value
                    script=self.obs.jedi.Script(code, project=self.obs.project,
                                               environment=self.obs.environment)
                    names=script.goto(1,len(code)-len(value.rsplit('.',1)[-1]),
                                      follow_imports=True,prefer_stubs=True)
                    targets=[self.obs.declaration(n) for n in names if n.type=='module']
                except (ValueError, TypeError, KeyError, RecursionError, AttributeError) as exc:
                    self.errors += 1
                    self.obs.diagnostic(self.path,self.obs.module(self.path),None,exc)
        self.obs.emit(self.path,self.owner,'dynamic_import',['api'],self.source.span(node),
                      targets,indirect=not targets)

    def visit_Import(self,node):
        for alias in node.names:
            kind = 're_export' if self.path.name in ('__init__.py','__init__.pyi') or alias.asname==alias.name else 'import'
            line,column=self.location(alias)
            column += len(alias.name)-len(alias.name.rsplit('.',1)[-1])
            self.operation(alias,kind,['api'],position=(line,column))

    visit_ImportFrom = visit_Import

    def enter(self,node,kind,name,body):
        old_owner,old_qualified=self.owner,self.qualified
        matches=self.declarations.get((node.lineno,name,kind),[])
        self.qualified += '.'+name
        self.owner=matches[0] if len(matches)==1 else self.obs.entity(
            self.path,kind,name,self.qualified,self.source.span(node))
        for child in body:
            self.visit(child)
        self.owner,self.qualified=old_owner,old_qualified

    def visit_FunctionDef(self,node):
        for decorator in node.decorator_list:
            self.expression(decorator,'decorator',['behaviour'],True)
        for arg in [*node.args.posonlyargs,*node.args.args,*node.args.kwonlyargs,
                    *([node.args.vararg] if node.args.vararg else []),
                    *([node.args.kwarg] if node.args.kwarg else [])]:
            self.expression(arg.annotation,'type_reference',['structure'],True)
        self.expression(node.returns,'type_reference',['structure'],True)
        for default in [*node.args.defaults,*node.args.kw_defaults]:
            if default is not None:
                self.visit(default)
        self.enter(node,'function',node.name,node.body)

    visit_AsyncFunctionDef=visit_FunctionDef

    def visit_ClassDef(self,node):
        for base in node.bases:
            self.expression(base,'inheritance',['structure'],True)
        for keyword in node.keywords:
            self.expression(keyword.value,'class_contract',['structure'],True)
        for decorator in node.decorator_list:
            self.expression(decorator,'decorator',['behaviour'],True)
        self.enter(node,'class',node.name,node.body)

    def visit_Lambda(self,node):
        for default in [*node.args.defaults,*node.args.kw_defaults]:
            if default is not None:
                self.visit(default)
        self.enter(node,'lambda','<lambda>',[node.body])

    def visit_AnnAssign(self,node):
        self.expression(node.annotation,'type_reference',['structure'],True)
        self.visit(node.target)
        if node.value:
            self.visit(node.value)


def extract(args):
    from common import require
    from project import discover, configuration
    from snapshot import load_bundle, write_json
    started=time.monotonic()
    root, output=args.workspace.resolve(),args.output.resolve()
    require(root.is_dir(),'Workspace must be a directory')
    require(not output.exists() and not output.is_relative_to(root),'Output must be fresh and outside workspace')
    dependencies=[p.resolve() for p in args.dependency_path]
    require(all(p.is_dir() for p in dependencies),'Dependency paths must be directories')
    raw,configs=discover(root)
    require(bool(raw),'No Python source discovered')
    roots,packages,issues=configuration(root,configs)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.gordian-python-',dir=output.parent) as temp:
        staging=Path(temp)/'bundle'
        staging.mkdir()
        (staging/'sources').mkdir()
        # The worker's own installation directories and stdlib are searched as
        # data; dependency roots are explicit and never added to runtime sys.path.
        installed=[Path(p).resolve() for p in args.engine_path if Path(p).is_dir()]
        stdlib=Path(sysconfig.get_path('stdlib')).resolve()
        search=list(dict.fromkeys([*roots,*dependencies,*installed,stdlib]))
        jedi,parso,environment=static_engine(Path(temp)/'cache',search,installed,stdlib)
        limitations=[
            'Static observations are not Python runtime reachability or dispatch guarantees.',
            'No inspected imports, environment startup hooks or native extension loading; builtins already loaded only.',
            'Dynamic imports, reflection, monkey patching, forward-reference strings, callable parameters and descriptor dispatch may remain indirect or unresolved.',
            'Static search roots approximate packaging and do not evaluate executable configuration, editable-install hooks or project virtual environments.',
            'Excluded or external sources are not workspace members. External input content and transient edits are not fully verified.',
            'Unresolved imports may indicate missing dependencies; project dependency declarations are not installed or evaluated.',
            'Only exact UTF-8-compatible bytes are captured; invalid or unsupported sources are explicitly omitted.',
            *issues]
        obs=Observations(root,raw,configs,roots,packages,search,jedi,environment,limitations)
        for path,source in obs.sources.items():
            obs.inspect(path,source)
            if source.text is not None:
                (staging/'sources'/obs.file(path)).write_bytes(source.raw)
        snapshot=obs.snapshot(configs,dict(jedi=jedi.__version__,parso=parso.__version__))
        require(discover(root)==(raw,configs),'Workspace source/configuration changed during extraction')
        write_json(staging/'snapshot.json',snapshot)
        load_bundle(staging)
        run={'total_seconds':time.monotonic()-started}
        try:
            import resource
            rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            run['peak_self_rss_kib']=rss//1024 if sys.platform=='darwin' else rss
        except ImportError:
            pass
        write_json(staging/'run.json',run)
        require(discover(root)==(raw,configs),'Workspace source/configuration changed before publication')
        require(not output.exists(),'Output appeared during extraction')
        staging.rename(output)


if __name__=='__main__':
    sys.exit(main())
