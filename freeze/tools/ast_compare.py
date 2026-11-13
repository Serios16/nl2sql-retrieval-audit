"""
freeze/tools/ast_compare.py — show that a renamed Python file is the old file under two declared maps.

    python3 freeze/tools/ast_compare.py OLD NEW [--old-rel PATH] [--new-rel PATH]
                                        [--names FILE] [--paths FILE]

OLD and NEW are two files on disk; OLD is typically `git show REV:path` saved to a file.
--old-rel and --new-rel give the path each file has inside the repository (default: OLD and NEW
as typed). --names is a tab-separated file `scope old new` of identifier renames, where scope is
`*` or the new file's repository path. --paths is a rename map in the format of
freeze/tools/renames.tsv (default: that file).

The old file's syntax tree is rewritten and must then equal the new file's:

  identifiers       every identifier the name map lists is renamed, wherever it occurs (names,
                    attributes, definitions, arguments, imports). The map must be one-to-one,
                    and no new identifier may already occur in the old file, so the renaming
                    cannot merge two different names.
  string constants  every old path of the rename map that stands as a whole token inside a
                    string is replaced by its new path. No new path may already occur in a
                    string of the old file. Docstrings are string constants like any other.
  path expressions  a call of os.path.join / dirname / abspath / realpath over names and
                    strings, and the second argument of sys.path.insert, is a path expression.
                    Where one differs between the two files, both sides are resolved from
                    __file__ to a path inside the repository. Equal paths, or a file path whose
                    new location is the one the rename map gives, are VERIFIED. Anything else
                    (a folder, or an expression that cannot be resolved) is printed for REVIEW.

Also required: the same source encoding, the same number of lines, and every statement on the
line it was on. Comments are not part of the tree and are not compared.

Exit 0: equal under the maps. Exit 3: equal except for the path expressions printed for review.
Exit 1: different. Exit 2: the arguments or a map cannot be used.
"""
import argparse
import ast
import os
import posixpath
import sys
import tokenize

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from acceptance import RenameMap     # noqa: E402  (one definition of a path token)

PATH_FUNCS = ("join", "dirname", "abspath", "realpath")
SLOT = "<path expression>"


def identifiers(tree):
    """Every identifier in a tree, dotted names split into their parts."""
    out = set()
    for node in ast.walk(tree):
        for value in _names_of(node):
            out.update(value.split("."))
    return out


def _names_of(node):
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        return [node.attr]
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, ast.arg):
        return [node.arg]
    if isinstance(node, ast.keyword):
        return [node.arg] if node.arg else []
    if isinstance(node, ast.alias):
        return [node.name] + ([node.asname] if node.asname else [])
    if isinstance(node, ast.ImportFrom):
        return [node.module] if node.module else []
    if isinstance(node, (ast.Global, ast.Nonlocal)):
        return list(node.names)
    if isinstance(node, ast.ExceptHandler):
        return [node.name] if node.name else []
    return []


def rename_identifiers(tree, names):
    one = lambda s: names.get(s, s)
    dotted = lambda s: names[s] if s in names else ".".join(one(p) for p in s.split("."))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            node.id = one(node.id)
        elif isinstance(node, ast.Attribute):
            node.attr = one(node.attr)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            node.name = one(node.name)
        elif isinstance(node, ast.arg):
            node.arg = one(node.arg)
        elif isinstance(node, ast.keyword) and node.arg:
            node.arg = one(node.arg)
        elif isinstance(node, ast.alias):
            node.name = dotted(node.name)
            node.asname = one(node.asname) if node.asname else None
        elif isinstance(node, ast.ImportFrom) and node.module:
            node.module = dotted(node.module)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            node.names = [one(n) for n in node.names]
        elif isinstance(node, ast.ExceptHandler) and node.name:
            node.name = one(node.name)


def is_path_call(node):
    """os.path.<join|dirname|abspath|realpath>(...) over names, attributes, strings and such calls."""
    if not (isinstance(node, ast.Call) and not node.keywords
            and isinstance(node.func, ast.Attribute) and node.func.attr in PATH_FUNCS
            and ast.unparse(node.func.value) == "os.path"):
        return False
    return all(is_path_call(a) or isinstance(a, (ast.Name, ast.Attribute))
               or (isinstance(a, ast.Constant) and isinstance(a.value, str)) for a in node.args)


def is_sys_path_insert(node):
    return (isinstance(node, ast.Call) and len(node.args) == 2 and not node.keywords
            and ast.unparse(node.func) == "sys.path.insert")


def resolve(node, env, rel):
    """A path expression as a path inside the repository ('' is its root), or None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return rel if node.id == "__file__" else env.get(node.id)
    if is_path_call(node):
        args = [resolve(a, env, rel) for a in node.args]
        if any(a is None for a in args) or not args:
            return None
        if node.func.attr == "dirname":
            return posixpath.dirname(args[0])
        if node.func.attr == "join":
            joined = posixpath.normpath(posixpath.join(*args))
            return "" if joined == "." else joined
        return args[0]
    return None


def path_environment(tree, rel):
    """Module-level `NAME = <path expression>` assignments, resolved in order."""
    env = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 \
                and isinstance(stmt.targets[0], ast.Name):
            value = resolve(stmt.value, env, rel)
            if value is not None and (is_path_call(stmt.value) or isinstance(stmt.value, ast.Name)):
                env[stmt.targets[0].id] = value
            else:
                env.pop(stmt.targets[0].id, None)
    return env


def take_path_expressions(tree):
    """Replace every outermost path expression by a placeholder; return them in tree order."""
    slots = []

    def visit(node):
        for field, value in ast.iter_fields(node):
            if isinstance(value, list):
                for i, item in enumerate(value):
                    if isinstance(item, ast.AST):
                        value[i] = swap(item, node, i)
            elif isinstance(value, ast.AST):
                setattr(node, field, swap(value, node, None))

    def swap(child, parent, index):
        second_of_insert = is_sys_path_insert(parent) and index == 1 \
            and child is parent.args[1] and isinstance(child, (ast.Name, ast.Attribute))
        if is_path_call(child) or second_of_insert:
            slots.append(child)
            return ast.copy_location(ast.Constant(value=SLOT), child)
        visit(child)
        return child

    visit(tree)
    return slots


def statements(tree):
    return [n for n in ast.walk(tree) if isinstance(n, ast.stmt)]


def load_names(path, new_rel):
    names = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) != 3:
                raise ValueError(f"name map: not three columns: {line.rstrip()!r}")
            scope, old, new = parts
            if scope in ("*", new_rel):
                if old in names and names[old] != new:
                    raise ValueError(f"name map: {old} is given two new names")
                names[old] = new
    return names


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.split("\n\n")[0])
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--old-rel")
    ap.add_argument("--new-rel")
    ap.add_argument("--names")
    ap.add_argument("--paths")
    args = ap.parse_args(argv)
    old_rel, new_rel = args.old_rel or args.old, args.new_rel or args.new
    try:
        rmap = RenameMap.load(args.paths)
        problems = rmap.structure_problems()
        names = load_names(args.names, new_rel) if args.names else {}
        sources = []
        for path in (args.old, args.new):
            with open(path, "rb") as fh:
                encoding = tokenize.detect_encoding(fh.readline)[0]
            with open(path, encoding=encoding) as fh:
                sources.append((encoding, fh.read()))
        old_tree, new_tree = (ast.parse(src) for _, src in sources)
    except (OSError, ValueError, SyntaxError) as e:
        print(f"ast_compare: cannot start: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    if problems:
        print("ast_compare: the rename map does not hold:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 2

    failures, review, verified = [], [], 0
    if sources[0][0] != sources[1][0]:
        failures.append(f"source encoding differs: {sources[0][0]} against {sources[1][0]}")
    lines = [src.count("\n") for _, src in sources]
    if lines[0] != lines[1]:
        failures.append(f"line count differs: {lines[0]} against {lines[1]}")

    # identifiers: only the entries the old file uses; one-to-one, onto names it does not have yet
    present = identifiers(old_tree)
    names = {o: n for o, n in names.items() if o != n and any(p in present for p in o.split("."))}
    targets = [p for n in names.values() for p in n.split(".")]
    for clash in sorted(set(targets) & present):
        failures.append(f"name map: new identifier {clash!r} already occurs in the old file")
    for dup in sorted({t for t in names.values() if list(names.values()).count(t) > 1}):
        failures.append(f"name map: two old identifiers are renamed to {dup!r}")
    old_env, new_env = path_environment(old_tree, old_rel), path_environment(new_tree, new_rel)
    rename_identifiers(old_tree, names)

    # string constants: through the path map
    for node in ast.walk(old_tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if rmap.fresh_problems([("a string", node.value)]):
                failures.append(f"line {node.lineno}: a string of the old file already contains "
                                f"a new path: {node.value[:80]!r}")
            node.value = rmap.locate(node.value)

    # path expressions: taken out of both trees, then compared pair by pair
    old_slots, new_slots = take_path_expressions(old_tree), take_path_expressions(new_tree)
    if len(old_slots) == len(new_slots):
        for o, n in zip(old_slots, new_slots):
            if ast.dump(o) == ast.dump(n):
                continue
            ro, rn = resolve(o, old_env, old_rel), resolve(n, new_env, new_rel)
            if ro is not None and rn is not None and (ro == rn or (
                    rmap.locate(ro) == rn and ro in rmap.new_of)):
                verified += 1
            else:
                review.append(f"line {n.lineno}: {ast.unparse(o)}  ->  {ast.unparse(n)}\n"
                              f"      resolves to {ro!r}  ->  {rn!r}")

    old_stmts, new_stmts = statements(old_tree), statements(new_tree)
    if ast.dump(old_tree) != ast.dump(new_tree):
        where = "the trees differ outside any statement"
        for o, n in zip(old_stmts, new_stmts):
            if type(o) is not type(n) or (not hasattr(o, "body") and ast.dump(o) != ast.dump(n)):
                where = (f"first difference: old line {o.lineno}: {ast.unparse(o)[:160]!r}\n"
                         f"                    new line {n.lineno}: {ast.unparse(n)[:160]!r}")
                break
        else:
            if len(old_stmts) != len(new_stmts):
                where = f"statement count differs: {len(old_stmts)} against {len(new_stmts)}"
        failures.append("the old tree, rewritten under the maps, is not the new tree\n  " + where)
    else:
        moved = [(o.lineno, n.lineno) for o, n in zip(old_stmts, new_stmts) if o.lineno != n.lineno]
        if moved:
            failures.append(f"{len(moved)} statement(s) changed line; first: old line "
                            f"{moved[0][0]}, new line {moved[0][1]}")

    print(f"{old_rel} -> {new_rel}")
    print(f"  identifiers renamed: {len(names)}   statements: {len(new_stmts)}   path expressions: "
          f"{len(new_slots)} ({verified} changed and verified, {len(review)} for review)")
    for item in review:
        print(f"  REVIEW  {item}")
    for item in failures:
        print(f"  DIFFERENT  {item}")
    if failures:
        print("RESULT: different")
        return 1
    print("RESULT: equal under the maps" + (", except the path expressions above" if review else ""))
    return 3 if review else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
