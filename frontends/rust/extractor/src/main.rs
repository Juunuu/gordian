use hir::{Adt, AnyDiagnostic, Field, Semantics};
use hir::{
    AsAssocItem, CallableKind, Crate, Function, HasSource, Module, ModuleDef, Type, db::HirDatabase,
};
use hir_def::{
    DefWithBodyId, ExpressionStoreOwnerId, Lookup, ModuleId,
    expr_store::ExpressionStore,
    hir::{Expr, ExprId},
};
use hir_expand::{HirFileId, InFile};
use hir_ty::{InferenceResult, next_solver::GenericArgs};
use ide_db::{
    RootDatabase,
    defs::{Definition, IdentClass, NameClass, NameRefClass},
};
use load_cargo::{LoadCargoConfig, ProcMacroServerChoice, load_workspace};
use project_model::{CargoConfig, ProjectManifest, ProjectWorkspace};
use rustc_hash::{FxHashMap, FxHashSet};
use serde_json::{Value, json};
use std::{
    cell::RefCell,
    collections::{BTreeMap, BTreeSet},
    path::PathBuf,
    time::Instant,
};
use syntax::ast::{self, HasVisibility};
use syntax::{AstNode, TextRange};
use vfs::Vfs;

fn emit(value: Value) {
    println!("{value}");
}

struct Extractor<'a> {
    db: &'a RootDatabase,
    vfs: &'a Vfs,
    ids: RefCell<Identities>,
    seen: FxHashSet<ModuleDef>,
}

#[derive(Default)]
struct Identities {
    crates: FxHashMap<Crate, usize>,
    modules: FxHashMap<Module, usize>,
    definitions: FxHashMap<ModuleDef, usize>,
    fields: FxHashMap<Field, usize>,
    files: FxHashMap<vfs::FileId, usize>,
    next_entity: usize,
}

impl Extractor<'_> {
    fn path(&self, file: vfs::FileId) -> String {
        self.vfs.file_path(file).to_string()
    }

    fn context(&self, krate: Crate) -> usize {
        let mut ids = self.ids.borrow_mut();
        let next = ids.crates.len();
        *ids.crates.entry(krate).or_insert(next)
    }

    fn crate_context(&self, krate: Crate) -> Value {
        json!({"root":self.path(krate.root_file(self.db)),"hir_id":self.context(krate),
            "unit":krate.gordian_unit(self.db),"cfg_atoms":krate.cfg(self.db).clone().into_iter()
            .map(|atom| atom.to_string().replacen(" = ", "=", 1)).collect::<BTreeSet<_>>()})
    }

    fn file(&self, file: vfs::FileId) -> usize {
        if let Some(id) = self.ids.borrow().files.get(&file) {
            return *id;
        }
        let id = self.ids.borrow().files.len();
        self.ids.borrow_mut().files.insert(file, id);
        emit(json!({"kind":"file_def","id":id,"path":self.path(file)}));
        id
    }

    fn module(&self, module: Module) -> usize {
        if let Some(id) = self.ids.borrow().modules.get(&module) {
            return *id;
        }
        let id = self.ids.borrow().modules.len();
        self.ids.borrow_mut().modules.insert(module, id);
        let src = module.definition_source_range(self.db);
        let module_source = self.span(src.file_id, src.value);
        emit(json!({"kind":"module_def","id":id,"crate":self.context(module.krate(self.db)),
            "module_source":module_source,
            "module":module.path_segments(self.db).map(|name| name.as_str().to_string()).collect::<Vec<_>>() }));
        id
    }

    fn span(&self, file: HirFileId, range: TextRange) -> Value {
        let coordinates = [u32::from(range.start()), u32::from(range.end())];
        match file {
            HirFileId::FileId(file) => {
                json!({"file":self.file(file.file_id(self.db)), "bytes":coordinates})
            }
            HirFileId::MacroFile(id) => {
                let loc = id.loc(self.db);
                let call = id.call_node(self.db);
                let mapped = InFile::new(file, range)
                    .original_node_file_range_rooted_opt(self.db)
                    .map(|range| self.span(range.file_id.into(), range.range));
                let included =
                    loc.include_file_id(self.db, id).map(|file| self.file(file.file_id(self.db)));
                json!({"expansion_bytes":coordinates, "invocation":self.span(call.file_id,call.value.text_range()),
                    "rooted_mapping":mapped, "included_file":included, "expansion_kind":format!("{:?}",id.kind(self.db))})
            }
        }
    }

    fn node(&self, file: HirFileId, node: &syntax::SyntaxNode) -> Value {
        self.span(file, node.text_range())
    }

    fn definition(&self, def: ModuleDef) -> usize {
        if let Some(id) = self.ids.borrow().definitions.get(&def) {
            return *id;
        }
        let id = {
            let mut ids = self.ids.borrow_mut();
            let id = ids.next_entity;
            ids.next_entity += 1;
            ids.definitions.insert(def, id);
            id
        };
        macro_rules! source {
            ($item:expr) => {
                $item.source(self.db).map(|src| self.node(src.file_id, src.value.syntax()))
            };
        }
        let span = match def {
            ModuleDef::Module(it) => {
                let range = it.definition_source_range(self.db);
                Some(self.span(range.file_id, range.value))
            }
            ModuleDef::Function(it) => {
                it.source_with_range(self.db).map(|src| self.span(src.file_id, src.value.0))
            }
            ModuleDef::Adt(it) => source!(it),
            ModuleDef::EnumVariant(it) => source!(it),
            ModuleDef::Const(it) => source!(it),
            ModuleDef::Static(it) => source!(it),
            ModuleDef::Trait(it) => source!(it),
            ModuleDef::TypeAlias(it) => source!(it),
            ModuleDef::Macro(it) => {
                it.source(self.db).map(|src| self.node(src.file_id, src.value.syntax()))
            }
            ModuleDef::BuiltinType(_) => None,
        };
        let module = match def {
            ModuleDef::Module(it) => Some(it),
            _ => def.module(self.db),
        };
        let kind = match def {
            ModuleDef::Module(_) => "module",
            ModuleDef::Function(_) => "function",
            ModuleDef::Adt(Adt::Struct(_)) => "struct",
            ModuleDef::Adt(Adt::Enum(_)) => "enum",
            ModuleDef::Adt(Adt::Union(_)) => "union",
            ModuleDef::EnumVariant(_) => "variant",
            ModuleDef::Const(_) => "const",
            ModuleDef::Static(_) => "static",
            ModuleDef::Trait(_) => "trait",
            ModuleDef::TypeAlias(_) => "type_alias",
            ModuleDef::Macro(_) => "macro",
            ModuleDef::BuiltinType(_) => "builtin",
        };
        emit(
            json!({"kind":"entity_def","id":id,"entity_kind":kind,"name":def.name(self.db).map(|n| n.as_str().to_string()),
            "context":module.map(|it| self.module(it)), "source":span}),
        );
        id
    }

    fn field(&self, field: Field) -> usize {
        if let Some(id) = self.ids.borrow().fields.get(&field) {
            return *id;
        }
        let id = {
            let mut ids = self.ids.borrow_mut();
            let id = ids.next_entity;
            ids.next_entity += 1;
            ids.fields.insert(field, id);
            id
        };
        emit(
            json!({"kind":"entity_def","id":id,"entity_kind":"field","name":field.name(self.db).as_str(),
            "context":self.module(field.parent_def(self.db).module(self.db)),
            "source":field.source(self.db).map(|src| self.node(src.file_id,src.value.syntax()))}),
        );
        id
    }

    // The IDE classifier is used only inside an explicitly selected semantic file instance.
    // Lowered bodies remain the authority for invocation classification and expansion calls.
    fn references(&self, module: Module) {
        let Some(file) = module.as_source_file_id(self.db) else {
            return;
        };
        let sema = Semantics::new(self.db);
        sema.gordian_pin_file_module(file.file_id(self.db), module);
        let node = sema.module_definition_node(module);
        let mut diagnostics = Vec::new();
        module.diagnostics(self.db, &mut diagnostics, false);
        let mut inactive = Vec::new();
        let mut other = 0;
        let mut macro_errors = 0;
        for diagnostic in &diagnostics {
            match diagnostic {
                AnyDiagnostic::InactiveCode(d) if d.node.file_id == node.file_id => {
                    inactive.push(d.node.value.text_range())
                }
                AnyDiagnostic::InactiveCode(_) => {}
                AnyDiagnostic::MacroError(_) => {
                    macro_errors += 1;
                    other += 1;
                }
                _ => other += 1,
            }
        }
        let mut cfg_cache = FxHashMap::default();
        let cfg = module.krate(self.db).cfg(self.db);
        let mut considered = 0;
        let mut unresolved = 0;
        for syntax in node.value.descendants() {
            let range = syntax.text_range();
            if inactive.iter().any(|r| r.contains_range(range)) {
                continue;
            }
            // Avoid treating identifiers in raw macro token trees as active code.
            if syntax.ancestors().any(|n| ast::TokenTree::can_cast(n.kind())) {
                continue;
            }
            if !ast::NameRef::can_cast(syntax.kind()) && !ast::Name::can_cast(syntax.kind()) {
                continue;
            }
            if syntax.ancestors().any(|n| ast::Attr::can_cast(n.kind())) {
                continue;
            }
            if syntax.ancestors().filter_map(ast::AnyHasAttrs::cast).any(|node| {
                !*cfg_cache.entry(node.clone()).or_insert_with(|| {
                    hir_def::attrs::AttrFlags::is_cfg_enabled_for(&node, cfg).is_ok()
                })
            }) {
                continue;
            }
            let Some(scope) = sema.scope(&syntax) else {
                continue;
            };
            if scope.krate() != module.krate(self.db) {
                continue;
            }
            let class = IdentClass::classify_node(&sema, &syntax);
            let Some(class) = class else {
                if ast::NameRef::can_cast(syntax.kind()) {
                    considered += 1;
                    unresolved += 1;
                }
                continue;
            };
            let defs = match class {
                IdentClass::NameClass(NameClass::Definition(_)) => continue,
                // Method and field fallback may supply a candidate rather than a proven target.
                // Method invocations and field accesses are instead taken from HIR inference.
                IdentClass::NameRefClass(_)
                    if syntax.parent().is_some_and(|p| {
                        ast::MethodCallExpr::can_cast(p.kind())
                            || ast::FieldExpr::can_cast(p.kind())
                    }) =>
                {
                    continue;
                }
                IdentClass::NameClass(
                    NameClass::ConstReference(_) | NameClass::PatFieldShorthand { .. },
                )
                | IdentClass::NameRefClass(
                    NameRefClass::Definition(..)
                    | NameRefClass::FieldShorthand { .. }
                    | NameRefClass::ExternCrateShorthand { .. },
                ) => class.definitions_no_ops(),
                _ => continue,
            };
            considered += 1;
            for def in defs {
                let is_type = matches!(
                    &def,
                    Definition::Adt(_) | Definition::Trait(_) | Definition::TypeAlias(_)
                );
                let target = match def {
                    Definition::Module(it) => self.definition(it.into()),
                    Definition::Crate(it) => self.definition(it.root_module(self.db).into()),
                    Definition::Function(it) => self.definition(it.into()),
                    Definition::Adt(it) => self.definition(it.into()),
                    Definition::EnumVariant(it) => self.definition(it.into()),
                    Definition::Const(it) => self.definition(it.into()),
                    Definition::Static(it) => self.definition(it.into()),
                    Definition::Trait(it) => self.definition(it.into()),
                    Definition::TypeAlias(it) => self.definition(it.into()),
                    Definition::Macro(it) => self.definition(it.into()),
                    Definition::Field(it) => self.field(it),
                    _ => continue, // Local/generic/builtin entities do not form cross-file dependencies.
                };
                let role = if let Some(use_) = syntax.ancestors().find_map(ast::Use::cast) {
                    if use_.visibility().is_some() { "reexport" } else { "import" }
                } else if is_type
                    && syntax.ancestors().any(|n| {
                        ast::Type::can_cast(n.kind()) || ast::TypeBound::can_cast(n.kind())
                    })
                {
                    "type"
                } else {
                    "reference"
                };
                emit(
                    json!({"kind":"reference", "context":self.module(scope.module()), "site":self.span(node.file_id,range), "target":target,"role":role}),
                );
            }
        }
        emit(
            json!({"kind":"reference_coverage", "context":self.module(module), "source":self.span(node.file_id,node.value.text_range()),
            "considered":considered,"unresolved":unresolved,"other_diagnostics":other,"macro_errors":macro_errors}),
        );
    }

    fn method(&self, method: Function, resolved: Function, class: &str) -> Value {
        let contract = method
            .as_assoc_item(self.db)
            .and_then(|it| it.container_trait(self.db))
            .map(|_| self.definition(method.into()));
        let resolution = if contract.is_some() && resolved == method {
            "trait_declaration_or_default"
        } else {
            "concrete"
        };
        json!({"relation":class, "target":self.definition(resolved.into()),
            "resolution":resolution,"trait_contract":contract})
    }

    fn item(&mut self, item: ModuleDef) {
        if !self.seen.insert(item) {
            return;
        }
        let owner = self.definition(item);
        let is_test = match item {
            ModuleDef::Function(f) => f.is_test(self.db),
            _ => false,
        };
        emit(json!({"kind":"item","owner":owner,"test_attribute":is_test}));
        if let ModuleDef::Adt(adt) = item {
            let fields = match adt {
                Adt::Struct(s) => s.fields(self.db),
                Adt::Union(u) => u.fields(self.db),
                Adt::Enum(e) => {
                    e.variants(self.db).into_iter().flat_map(|v| v.fields(self.db)).collect()
                }
            };
            for field in fields {
                let field_def = self.field(field);
                emit(json!({"kind":"item","owner":field_def,"test_attribute":false}));
                field.ty(self.db).walk(self.db, |part| {
                    if let Some(target) = part.as_adt().map(ModuleDef::Adt).or_else(|| part.as_dyn_trait().map(ModuleDef::Trait)) {
                        emit(json!({"kind":"structural_type","owner":field_def,"target":self.definition(target),"role":"field_type"}));
                    }
                });
            }
        }
        if let ModuleDef::Function(f) = item {
            let params = f.assoc_fn_params(self.db);
            let result = f.ret_type(self.db);
            let types = params.iter().map(|p| p.ty()).chain(std::iter::once(&result));
            for (index, ty) in types.enumerate() {
                ty.walk(self.db, |part| {
                    let target = part.as_adt().map(ModuleDef::Adt)
                        .or_else(|| part.as_dyn_trait().map(ModuleDef::Trait));
                    if let Some(target) = target {
                        emit(json!({"kind":"signature_type","owner":owner,"target":self.definition(target),
                            "position":if index == params.len() { "return" } else { "parameter" },
                            "parameter_index":(index < params.len()).then_some(index),
                            "exact_reference_span":null}));
                    }
                });
            }
        }
        let Some(body) = item.as_def_with_body() else {
            return;
        };
        let Ok(id) = DefWithBodyId::try_from(body) else {
            return;
        };
        if let ModuleDef::Function(f) = item
            && !f.has_body(self.db)
        {
            return;
        }
        let store_owner = ExpressionStoreOwnerId::Body(id);
        let (store, maps) = ExpressionStore::with_source_map(self.db, store_owner);
        let inference = InferenceResult::of(self.db, id);
        emit(json!({"kind":"body","owner":owner,"expressions":store.exprs().count(),
            "lowering_diagnostics":maps.diagnostics().len(), "inference_diagnostics":inference.diagnostics().len()}));
        let krate = body.module(self.db).krate(self.db);
        let lang_items = hir_def::lang_item::lang_items(self.db, krate.base());
        let source = |id| {
            maps.expr_syntax(id).ok().map(|src| self.span(src.file_id, src.value.text_range()))
        };
        let ty = |id| Type::new_body(self.db, store_owner, inference.expr_ty(id));
        fn mark_closure(
            store: &ExpressionStore,
            ownership: &mut BTreeMap<ExprId, ExprId>,
            expr: ExprId,
            enclosing: Option<ExprId>,
        ) {
            if let Some(closure) = enclosing {
                ownership.insert(expr, closure);
            }
            let enclosing = match store[expr] {
                Expr::Closure { .. } => Some(expr),
                _ => enclosing,
            };
            store.walk_child_exprs(expr, |child| mark_closure(store, ownership, child, enclosing));
        }
        let mut ownership = BTreeMap::new();
        for root in store.expr_roots() {
            mark_closure(store, &mut ownership, root, None);
        }
        let mut callees = BTreeSet::new();
        for (_, expr) in store.exprs() {
            if let Expr::Call { callee, .. } = expr {
                callees.insert(*callee);
            }
        }
        for (id, expr) in store.exprs() {
            let fact = match expr {
                Expr::Call { callee, .. } => {
                    let original = ty(*callee);
                    let adjusted = inference
                        .expr_adjustment(*callee)
                        .and_then(|adjustments| adjustments.last())
                        .map(|adjust| Type::new_body(self.db, store_owner, adjust.target.as_ref()));
                    match adjusted
                        .as_ref()
                        .unwrap_or(&original)
                        .as_callable(self.db)
                        .map(|it| it.kind())
                    {
                        Some(CallableKind::Function(f)) => {
                            json!({"relation":"call","resolution":if f.as_assoc_item(self.db).and_then(|it| it.container_trait(self.db)).is_some() { "trait_declaration_or_default" } else { "function" },"target":self.definition(f.into())})
                        }
                        Some(CallableKind::TupleStruct(s)) => {
                            json!({"relation":"call","resolution":"constructor","target":self.definition(ModuleDef::Adt(s.into()))})
                        }
                        Some(CallableKind::TupleEnumVariant(v)) => {
                            json!({"relation":"call","resolution":"constructor","target":self.definition(v.into())})
                        }
                        Some(CallableKind::Closure(_)) => {
                            json!({"relation":"call","resolution":"closure","target":null})
                        }
                        Some(CallableKind::FnPtr) => {
                            json!({"relation":"call","resolution":"function_pointer","target":null})
                        }
                        Some(CallableKind::FnImpl(_)) => {
                            json!({"relation":"call","resolution":"call_trait","target":null})
                        }
                        None => {
                            json!({"relation":"call","resolution":"unresolved_or_unsupported","target":null})
                        }
                    }
                }
                Expr::MethodCall { receiver, .. } => match inference.method_resolution(id) {
                    Some((contract, args)) => {
                        let resolved = self
                            .db
                            .lookup_impl_method(ty(*receiver).param_env(self.db), contract, args)
                            .0
                            .left();
                        match resolved {
                            Some(resolved) => {
                                self.method(contract.into(), resolved.into(), "method")
                            }
                            None => {
                                json!({"relation":"method","resolution":"unsupported_builtin_derive","trait_contract":self.definition(Function::from(contract).into())})
                            }
                        }
                    }
                    None => json!({"relation":"method","resolution":"unresolved_or_unsupported"}),
                },
                Expr::BinaryOp { lhs, rhs, op: Some(op) } => {
                    use hir_ty::lang_items::lang_items_for_bin_op;
                    let Some((Some(method), Some(_))) = lang_items_for_bin_op(lang_items, *op)
                    else {
                        continue;
                    };
                    let args = GenericArgs::new_from_slice(&[
                        inference.expr_ty(*lhs).into(),
                        inference.expr_ty(*rhs).into(),
                    ]);
                    let resolved = self
                        .db
                        .lookup_impl_method(ty(*lhs).param_env(self.db), method, args)
                        .0
                        .left();
                    match resolved {
                        Some(resolved) => self.method(method.into(), resolved.into(), "operator"),
                        None => {
                            json!({"relation":"operator","resolution":"unsupported_builtin_derive"})
                        }
                    }
                }
                Expr::Field { .. } => {
                    match inference.field_resolution(id).and_then(|it| it.left()) {
                        Some(field) => {
                            json!({"relation":"field_reference","resolution":"resolved","target":self.field(field.into())})
                        }
                        None => continue,
                    }
                }
                Expr::Path(_) if !callees.contains(&id) => {
                    match ty(id).as_callable(self.db).map(|it| it.kind()) {
                        Some(CallableKind::Function(f)) => {
                            json!({"relation":"function_item_value","resolution":"function","target":self.definition(f.into())})
                        }
                        _ => continue,
                    }
                }
                Expr::Closure { .. } => json!({"relation":"closure_definition"}),
                _ => continue,
            };
            let closure = ownership.get(&id).and_then(|&id| source(id));
            emit(
                json!({"kind":"relation","owner":owner,"site":source(id), "closure":closure,"fact":fact}),
            );
        }
        for (invocation, id) in maps.macro_calls() {
            self.macro_fact(
                json!({"owner":owner}),
                invocation.file_id,
                invocation.value.text_range(),
                id,
            );
        }
    }

    fn macro_fact(
        &self,
        context: Value,
        file: HirFileId,
        range: TextRange,
        id: hir_expand::MacroCallId,
    ) {
        let loc = id.loc(self.db);
        let target = loc
            .def
            .ast_id()
            .map_either(
                |ast| self.span(ast.file_id, ast.to_range(self.db)),
                |ast| self.span(ast.file_id, ast.to_range(self.db)),
            )
            .into_inner();
        emit(json!({"kind":"macro","context":context,"site":self.span(file,range),
            "target":target,"defining_crate":self.context(loc.def.krate.into()),
            "expansion_kind":format!("{:?}",id.kind(self.db)),
            "included_file":loc.include_file_id(self.db,id).map(|f| self.file(f.file_id(self.db)))}));
    }

    fn visit(&mut self, module: Module) {
        let range = module.definition_source_range(self.db);
        let source = self.span(range.file_id, range.value);
        emit(json!({"kind":"module","context":self.module(module),"source":source,
            "declaration":module.declaration_source_range(self.db).map(|src| self.span(src.file_id,src.value))}));
        let id: ModuleId = module.into();
        let map = id.def_map(self.db);
        if module == module.krate(self.db).root_module(self.db) {
            for diagnostic in map.diagnostics() {
                emit(
                    json!({"kind":"definition_diagnostic","context":self.module(module),"diagnostic":format!("{diagnostic:?}")}),
                );
            }
        }
        if let Some(file) = range.file_id.file_id() {
            for error in file.parse_errors(self.db).into_iter().flatten() {
                emit(json!({"kind":"parse_diagnostic","context":self.module(module),
                    "site":self.span(range.file_id,error.range()),"message":error.to_string()}));
            }
        }
        let scope = &map[id].scope;
        for (invocation, &id) in scope.iter_macro_invoc() {
            self.macro_fact(
                json!(self.module(module)),
                invocation.file_id,
                invocation.to_range(self.db),
                id,
            );
        }
        for import in scope.imports().collect::<BTreeSet<_>>() {
            let loc = import.use_.lookup(self.db);
            let ast = hir_def::src::use_tree_to_ast(self.db, loc.id, import.idx);
            let resolved = scope.fully_resolve_import(self.db, import);
            let targets = [
                resolved.types.map(|it| it.def),
                resolved.values.map(|it| it.def),
                resolved.macros.map(|it| it.def.into()),
            ]
            .into_iter()
            .flatten()
            .map(|it| self.definition(it.into()))
            .collect::<Vec<_>>();
            emit(
                json!({"kind":"import","context":self.module(module),"site":self.node(loc.id.file_id,ast.syntax()),"targets":targets}),
            );
        }
        self.references(module);
        for m in module.legacy_macros(self.db) {
            self.item(m.into());
        }
        for item in module.declarations(self.db) {
            if let ModuleDef::Trait(trait_) = item {
                for associated in trait_.items(self.db) {
                    self.item(associated.into());
                }
            }
            self.item(item);
        }
        for implementation in module.impl_defs(self.db) {
            if let Some(contract) = implementation.trait_(self.db)
                && let Some(src) = implementation.source_with_range(self.db)
            {
                emit(
                    json!({"kind":"implements","context":self.module(module),"site":self.span(src.file_id,src.value.0),"target":self.definition(contract.into())}),
                );
            }
            for associated in implementation.items(self.db) {
                self.item(associated.into());
            }
        }
    }
}

fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt()
        .with_writer(std::io::stderr)
        .with_max_level(tracing_subscriber::filter::LevelFilter::WARN)
        .init();
    let argv: Vec<_> = std::env::args().collect();
    anyhow::ensure!(argv.len() == 4, "usage: gordian-engine WORKSPACE METADATA PROJECT_JSON");
    let project: Value = serde_json::from_reader(std::fs::File::open(&argv[3])?)?;
    let workspace_units: BTreeSet<usize> = project["crates"]
        .as_array()
        .into_iter()
        .flatten()
        .enumerate()
        .filter_map(|(i, c)| (c["is_workspace_member"].as_bool() == Some(true)).then_some(i))
        .collect();
    let config = CargoConfig {
        target: Some("x86_64-unknown-linux-gnu".into()),
        set_test: false,
        all_targets: false,
        sysroot: Some(project_model::RustLibSource::Discover),
        ..Default::default()
    };
    let load = LoadCargoConfig {
        load_out_dirs_from_check: false,
        with_proc_macro_server: ProcMacroServerChoice::Sysroot,
        prefill_caches: false,
        num_worker_threads: 1,
        proc_macro_processes: 1,
    };
    let start = Instant::now();
    let manifest_path = PathBuf::from(&argv[3]);
    let manifest = ProjectManifest::from_manifest_file(vfs::AbsPathBuf::assert_utf8(
        manifest_path.canonicalize()?,
    ))?;
    let workspace = ProjectWorkspace::load(manifest, &config, &|msg| eprintln!("{msg}"))?;
    let (db, vfs, server) = load_workspace(workspace, &config.extra_env, &load)?;
    eprintln!("load_seconds={:.6}", start.elapsed().as_secs_f64());
    let start = Instant::now();
    emit(
        json!({"kind":"config","target":"x86_64-unknown-linux-gnu","proc_macro_server":server.is_some()}),
    );
    hir_ty::attach_db(&db, || {
        let mut probe =
            Extractor { db: &db, vfs: &vfs, ids: Default::default(), seen: Default::default() };
        for krate in Crate::all(&db) {
            emit(json!({"kind":"crate","context":probe.crate_context(krate),
                "dependencies":krate.dependencies(&db).into_iter().map(|dep| json!({
                    "alias":dep.name.as_str(), "root":probe.path(dep.krate.root_file(&db)), "hir_id":probe.context(dep.krate)
                })).collect::<Vec<_>>()}));
            if !krate.gordian_unit(&db).is_some_and(|id| workspace_units.contains(&id)) {
                continue;
            }
            for module in krate.modules(&db) {
                probe.visit(module);
            }
        }
    });
    emit(json!({"kind":"end"}));
    eprintln!("extract_seconds={:.6}", start.elapsed().as_secs_f64());
    Ok(())
}
