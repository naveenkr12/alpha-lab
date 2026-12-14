"""Static vetting of candidate signal code (AST whitelist). Defence in depth, NOT a security boundary.

Candidate contract:  def compute_signal(f, ops): ... return DataFrame[date x ticker]   (higher score = expected outperformance)
Rejected: imports, loops, subscripts, dunder access, string literals (no tickers/dates), unknown features/ops,
negative shifts/lags (look-ahead), centered rolling windows, and time-axis reductions (full-sample statistics).
"""
from __future__ import annotations
import ast, hashlib
from dataclasses import dataclass, field

from .features import ALL_FEATURE_NAMES as FEATURE_NAMES, OPS_NAMES

ALLOWED_BUILTINS = {"abs", "min", "max", "len", "float", "int", "round"}
NP_ALLOWED = {"log", "sqrt", "abs", "sign", "exp", "nan", "inf", "minimum", "maximum"}
METHODS = {"abs", "clip", "where", "mask", "fillna", "replace", "rank", "mean", "std", "sum", "min", "max", "median",
           "rolling", "ewm", "expanding", "shift", "diff", "pct_change", "add", "sub", "mul", "div", "gt", "lt", "ge",
           "le", "eq", "ne", "isna", "notna", "pow", "corr", "skew", "count", "round"}
REDUCERS = {"mean", "std", "sum", "min", "max", "median", "count", "skew", "rank"}   # need axis=1 unless on rolling/ewm/expanding
LAG_METHODS = {"shift", "diff", "pct_change"}
LAG_OPS = {"delay", "delta", "ret"}
WINDOW_OPS = {n for n in OPS_NAMES if n.startswith("ts_")}
ALLOWED_NODES = (ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign, ast.AugAssign, ast.Expr,
                 ast.Name, ast.Load, ast.Store, ast.Constant, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.Call,
                 ast.Attribute, ast.keyword, ast.Tuple, ast.List, ast.IfExp,
                 ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.FloorDiv, ast.USub, ast.UAdd, ast.Not,
                 ast.Invert, ast.And, ast.Or, ast.BitAnd, ast.BitOr, ast.BitXor,
                 ast.Gt, ast.Lt, ast.GtE, ast.LtE, ast.Eq, ast.NotEq)


class VetError(Exception):
    pass


@dataclass
class VetResult:
    ok: bool
    errors: list = field(default_factory=list)
    n_nodes: int = 0
    n_numeric_constants: int = 0
    features_used: list = field(default_factory=list)
    ops_used: list = field(default_factory=list)
    fingerprint: str = ""
    structure_fingerprint: str = ""


def _is_negative_const(node) -> bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value < 0
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return True
    return False


def _has_kw(call: ast.Call, name: str, value=None) -> bool:
    for k in call.keywords:
        if k.arg == name:
            if value is None:
                return True
            return isinstance(k.value, ast.Constant) and k.value.value == value
    return False


def _canon(tree: ast.AST, strip_consts: bool) -> str:
    class T(ast.NodeTransformer):
        def __init__(self):
            self.m = {}
        def visit_Name(self, n):
            if n.id in ("f", "ops", "np") or n.id in ALLOWED_BUILTINS:
                return n
            self.m.setdefault(n.id, f"v{len(self.m)}")
            return ast.copy_location(ast.Name(id=self.m[n.id], ctx=n.ctx), n)
        def visit_Constant(self, n):
            if strip_consts and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
                return ast.copy_location(ast.Constant(value=0), n)
            return n
        def visit_FunctionDef(self, n):
            n.name = "compute_signal"
            n.body = [b for b in n.body if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant)
                                                and isinstance(b.value.value, str))]
            self.generic_visit(n)
            return n
    t = T().visit(ast.parse(ast.unparse(tree)))
    return hashlib.sha1(ast.dump(t, annotate_fields=False).encode()).hexdigest()[:16]


def vet_code(code: str, max_nodes: int = 10_000) -> VetResult:
    res = VetResult(ok=False)
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        res.errors.append(f"SyntaxError: {e}")
        return res
    fdefs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    others = [n for n in tree.body if not isinstance(n, ast.FunctionDef)
              and not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str))]
    if len(fdefs) != 1 or fdefs[0].name != "compute_signal" or others:
        res.errors.append("Code must contain exactly one top-level function `compute_signal(f, ops)` (no imports/other statements).")
        return res
    fn = fdefs[0]
    if [a.arg for a in fn.args.args] != ["f", "ops"] or fn.decorator_list or fn.args.defaults:
        res.errors.append("Signature must be exactly `def compute_signal(f, ops):` with no decorators/defaults.")
    assigned = {"f", "ops", "np"}
    feats, opsu = set(), set()
    doc_ok = fn.body and isinstance(fn.body[0], ast.Expr) and isinstance(fn.body[0].value, ast.Constant) \
        and isinstance(getattr(fn.body[0].value, "value", None), str)
    n_nodes = 0
    n_num = 0
    for node in ast.walk(fn):
        n_nodes += 1
        if node is fn or isinstance(node, (ast.arguments, ast.arg)):
            continue
        if not isinstance(node, ALLOWED_NODES):
            res.errors.append(f"Disallowed syntax: {type(node).__name__} (line {getattr(node, 'lineno', '?')})")
            continue
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                if not (doc_ok and node is fn.body[0].value):
                    res.errors.append(f"String literal not allowed (no tickers/dates/feature names as strings): {node.value!r}")
            elif isinstance(node.value, (int, float, bool)) or node.value is None:
                if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                    n_num += 1
            else:
                res.errors.append(f"Disallowed constant {node.value!r}")
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            res.errors.append(f"Underscore names not allowed: {node.id}")
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            res.errors.append(f"Underscore attributes not allowed: {node.attr}")
        if isinstance(node, ast.Assign):
            for t in node.targets:
                for nm in ast.walk(t):
                    if isinstance(nm, ast.Name):
                        if nm.id in ("f", "ops", "np"):
                            res.errors.append(f"Cannot reassign reserved name {nm.id}")
                        assigned.add(nm.id)
        if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            assigned.add(node.target.id)
        if isinstance(node, ast.Attribute):
            v = node.value
            if isinstance(v, ast.Name) and v.id == "f":
                if node.attr not in FEATURE_NAMES:
                    res.errors.append(f"Unknown feature f.{node.attr}. Available: {', '.join(FEATURE_NAMES)}")
                feats.add(node.attr)
            elif isinstance(v, ast.Name) and v.id == "ops":
                if node.attr not in OPS_NAMES:
                    res.errors.append(f"Unknown op ops.{node.attr}")
                opsu.add(node.attr)
            elif isinstance(v, ast.Name) and v.id == "np":
                if node.attr not in NP_ALLOWED:
                    res.errors.append(f"np.{node.attr} not allowed (allowed: {sorted(NP_ALLOWED)})")
            else:
                if node.attr not in METHODS:
                    res.errors.append(f"Method/attribute .{node.attr} not allowed (allowed: {sorted(METHODS)})")
        if isinstance(node, ast.Call):
            fn_node = node.func
            if isinstance(fn_node, ast.Name):
                if fn_node.id not in ALLOWED_BUILTINS:
                    res.errors.append(f"Call to {fn_node.id}() not allowed")
            elif isinstance(fn_node, ast.Attribute):
                name, recv = fn_node.attr, fn_node.value
                is_ops = isinstance(recv, ast.Name) and recv.id == "ops"
                is_np = isinstance(recv, ast.Name) and recv.id == "np"
                if not is_ops and not is_np:
                    if name in LAG_METHODS and node.args and _is_negative_const(node.args[0]):
                        res.errors.append(f".{name}() with negative periods looks into the future")
                    if name in LAG_METHODS:
                        for k in node.keywords:
                            if k.arg == "periods" and _is_negative_const(k.value):
                                res.errors.append(f".{name}(periods<0) looks into the future")
                    if name == "rolling" and _has_kw(node, "center", True):
                        res.errors.append("rolling(center=True) uses future data")
                    if name in REDUCERS:
                        on_window = isinstance(recv, ast.Call) and isinstance(recv.func, ast.Attribute) \
                            and recv.func.attr in ("rolling", "ewm", "expanding")
                        if not on_window and not _has_kw(node, "axis", 1):
                            res.errors.append(f".{name}() without axis=1 reduces over TIME (full-sample statistic = look-ahead). "
                                              f"Use ops.ts_* or pass axis=1 for a cross-sectional statistic.")
                if is_ops and name in LAG_OPS and len(node.args) >= 2 and _is_negative_const(node.args[1]):
                    res.errors.append(f"ops.{name} with negative lag looks into the future")
                if is_ops and name in WINDOW_OPS:
                    wi = 2 if name == "ts_corr" else 1
                    if len(node.args) > wi and _is_negative_const(node.args[wi]):
                        res.errors.append(f"ops.{name} with negative window")
            else:
                res.errors.append("Indirect calls not allowed")
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id not in assigned and node.id not in ALLOWED_BUILTINS and node.id not in ("True", "False", "None"):
                res.errors.append(f"Name '{node.id}' is not defined before use / not allowed")
    if not any(isinstance(n, ast.Return) for n in ast.walk(fn)):
        res.errors.append("compute_signal must return a DataFrame")
    if n_nodes > max_nodes:
        res.errors.append(f"Too complex: {n_nodes} AST nodes > {max_nodes}")
    res.n_nodes, res.n_numeric_constants = n_nodes, n_num
    res.features_used, res.ops_used = sorted(feats), sorted(opsu)
    res.ok = not res.errors
    # dedupe messages
    seen, uniq = set(), []
    for e in res.errors:
        if e not in seen:
            seen.add(e); uniq.append(e)
    res.errors = uniq
    if res.ok:
        res.fingerprint = _canon(tree, False)
        res.structure_fingerprint = _canon(tree, True)
    return res
