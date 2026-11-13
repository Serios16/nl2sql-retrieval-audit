"""
freeze/tools/ast_compare.py — show that a renamed Python file differs from the old one only in
its import statements and its path expressions.

    python3 freeze/tools/ast_compare.py OLD NEW [--old-rel PATH] [--new-rel PATH]
                                        [--paths FILE] [--pairs FILE] [--review-file FILE]

OLD and NEW are two files on disk; OLD is typically `git show REV:path` saved to a file.
--old-rel and --new-rel give the path each file has inside the repository (default: OLD and NEW
as typed). --paths is a rename map in the format of freeze/tools/renames.tsv (default: that
file). --pairs is a JSON list of {"file": new path, "old": string, "new": string}: exact
string replacements declared for one file. --review-file gets every REVIEW, KEPT, PAIR and
IMPORT line appended, under a heading that names the file.

No identifier may change anywhere: not a name, an attribute, a definition, an argument or a
keyword. The two syntax trees must be equal after three kinds of node are set aside:

  import statements  An import may change, but it must still bind exactly the same names, in the
                     same order (`import gold_questions as gold_spec` for `import gold_spec`).
                     A changed import is VERIFIED when the rename map has a file row from the
                     module the old statement named to the module the new one names; otherwise
                     it is printed as an IMPORT line for review.

  path expressions   A call of os.path.join / dirname / abspath / realpath over names and
                     strings, and the second argument of sys.path.insert. Each is resolved from
                     __file__ to a path inside the repository, on both sides.
                       - Changed, and the new target is the old target (or where the rename map
                         puts it): VERIFIED. Changed, and anything else: printed for REVIEW.
                       - Unchanged, in a file that moved: both sides are resolved all the same,
                         and UNEQUAL TARGETS FAIL. A target is equal when it is the same path,
                         the path the map gives, or a folder that the map moves a file out of
                         and into (the folder the file itself is in, for example).
                       - A path that starts from a bare string, and not from __file__, is not
                         resolved against the repository root. It is printed for REVIEW.

  string constants   A string must be one of: unchanged; exactly the old string with the old
                     path of every `file` row replaced by its new path, where it stands as a
                     whole token; or a declared pair. An unchanged string that contains such an
                     old path is printed as a KEPT line. A declared pair is printed as a PAIR
                     line. Docstrings are string constants like any other.

Also required: the same source encoding, the same number of lines, and every statement on the
line it was on. Comments are not part of the tree and are not compared.

Exit 0: equal. Exit 3: equal, with REVIEW or IMPORT lines that a person must read. Exit 1:
different. Exit 2: the arguments or the map cannot be used. KEPT and PAIR lines are printed and
written to the review file, and do not change the exit status.
"""
import argparse
import ast
import json
import os
import posixpath
import sys
import tokenize

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from acceptance import RenameMap     # noqa: E402  (one definition of a path token)

PATH_FUNCS = ("join", "dirname", "abspath", "realpath")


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


def resolve(node, env, rel, first=True):
    """A path expression as a path inside the repository ('' is its root), or None. A string is
    only ever a segment joined onto something that came from __file__: a path that starts from
    a bare string is not resolved."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return None if first else node.value
    if isinstance(node, ast.Name):
        return rel if node.id == "__file__" else env.get(node.id)
    if is_path_call(node):
        args = [resolve(a, env, rel, first=(i == 0)) for i, a in enumerate(node.args)]
        if any(a is None for a in args) or not args:
            return None
        if node.func.attr == "dirname":        # above the repository root is "..", not the root
            up = args[0] == "" or all(part == ".." for part in args[0].split("/"))
            return posixpath.join(args[0], "..") if up else posixpath.dirname(args[0])
        if node.func.attr == "join":
            joined = posixpath.normpath(posixpath.join(*args))
            return "" if joined == "." else joined
        return args[0]
    return None


def starts_from_string(node):
    while is_path_call(node) and node.args:
        node = node.args[0]
    return isinstance(node, ast.Constant)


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


def set_aside(tree):
    """Replace every import statement, every outermost path expression and every other string
    constant by a placeholder; return the three lists in tree order."""
    imports, paths, strings = [], [], []

    def visit(node):
        for field, value in ast.iter_fields(node):
            if isinstance(value, list):
                for i, item in enumerate(value):
                    if isinstance(item, ast.AST):
                        value[i] = swap(item, node, i)
            elif isinstance(value, ast.AST):
                setattr(node, field, swap(value, node, None))

    def swap(child, parent, index):
        if isinstance(child, (ast.Import, ast.ImportFrom)):
            imports.append(child)
            return ast.copy_location(ast.Expr(value=ast.Constant(value="<import statement>")), child)
        second_of_insert = is_sys_path_insert(parent) and index == 1 \
            and child is parent.args[1] and isinstance(child, (ast.Name, ast.Attribute, ast.Constant))
        if is_path_call(child) or second_of_insert:
            paths.append(child)
            return ast.copy_location(ast.Constant(value="<path expression>"), child)
        if isinstance(child, ast.Constant) and isinstance(child.value, str):
            strings.append(child)
            return ast.copy_location(ast.Constant(value="<string>"), child)
        visit(child)
        return child

    visit(tree)
    return imports, paths, strings


def bound_names(node):
    """The names an import statement binds, in order."""
    return [a.asname or (a.name if isinstance(node, ast.ImportFrom) else a.name.split(".")[0])
            for a in node.names]


def module_files(node):
    """For each alias of an import statement, the module files it may name, as path suffixes:
    (suffix, name that must stay the same or None)."""
    out = []
    for a in node.names:
        if isinstance(node, ast.ImportFrom):
            base = (node.module or "").replace(".", "/")
            alts = [(f"{base}/{a.name}.py".lstrip("/"), None)]          # a submodule
            if base:
                alts.append((f"{base}.py", a.name))                     # a name inside a module
            out.append(alts)
        else:
            out.append([(a.name.replace(".", "/") + ".py", None)])
    return out


def import_verified(old, new, rmap):
    """Every alias of the new statement names the module the rename map moved the old one's to,
    and, where it takes a name out of a module, the same name."""
    files = [(o, n) for o, n, kind in rmap.rows if kind == "file"]
    for old_alts, new_alts in zip(module_files(old), module_files(new)):
        if old_alts == new_alts:
            continue
        if not any(old_keep == new_keep
                   and (oa == na or any(("/" + o).endswith("/" + oa) and ("/" + n).endswith("/" + na)
                                        for o, n in files))
                   for (oa, old_keep), (na, new_keep) in zip(old_alts, new_alts)):
            return False
    return True


def statements(tree):
    return [n for n in ast.walk(tree) if isinstance(n, ast.stmt)]


def main(argv):
    ap = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.split("\n\n")[0])
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--old-rel")
    ap.add_argument("--new-rel")
    ap.add_argument("--paths")
    ap.add_argument("--pairs")
    ap.add_argument("--review-file")
    args = ap.parse_args(argv)
    old_rel, new_rel = args.old_rel or args.old, args.new_rel or args.new
    try:
        rmap = RenameMap.load(args.paths)
        problems = rmap.structure_problems()
        pairs = set()
        if args.pairs:
            with open(args.pairs, encoding="utf-8") as fh:
                pairs = {(p["old"], p["new"]) for p in json.load(fh) if p["file"] == new_rel}
        sources = []
        for path in (args.old, args.new):
            with open(path, "rb") as fh:
                encoding = tokenize.detect_encoding(fh.readline)[0]
            with open(path, encoding=encoding) as fh:
                sources.append((encoding, fh.read()))
        old_tree, new_tree = (ast.parse(src) for _, src in sources)
    except (OSError, ValueError, KeyError, TypeError, SyntaxError) as e:
        print(f"ast_compare: cannot start: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    if problems:
        print("ast_compare: the rename map does not hold:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 2
    files_only = RenameMap([r for r in rmap.rows if r[2] == "file"])    # strings: file rows only
    moved = old_rel != new_rel

    failures, review, notes, verified = [], [], [], 0
    if sources[0][0] != sources[1][0]:
        failures.append(f"source encoding differs: {sources[0][0]} against {sources[1][0]}")
    lines = [src.count("\n") for _, src in sources]
    if lines[0] != lines[1]:
        failures.append(f"line count differs: {lines[0]} against {lines[1]}")

    old_env, new_env = path_environment(old_tree, old_rel), path_environment(new_tree, new_rel)
    (old_imp, old_paths, old_str), (new_imp, new_paths, new_str) = set_aside(old_tree), set_aside(new_tree)
    old_stmts, new_stmts = statements(old_tree), statements(new_tree)

    # everything that was not set aside must be identical
    same_shape = ast.dump(old_tree) == ast.dump(new_tree)
    if not same_shape:
        where = "the trees differ outside any simple statement"
        for o, n in zip(old_stmts, new_stmts):
            if type(o) is not type(n) or (not hasattr(o, "body") and ast.dump(o) != ast.dump(n)):
                where = (f"first difference: old line {o.lineno}: {ast.unparse(o)[:160]!r}\n"
                         f"                    new line {n.lineno}: {ast.unparse(n)[:160]!r}")
                break
        else:
            if len(old_stmts) != len(new_stmts):
                where = f"statement count differs: {len(old_stmts)} against {len(new_stmts)}"
        failures.append("outside imports, path expressions and strings the two files are not "
                        "the same code\n  " + where)
    else:
        shifted = [(o.lineno, n.lineno) for o, n in zip(old_stmts, new_stmts) if o.lineno != n.lineno]
        if shifted:
            failures.append(f"{len(shifted)} statement(s) changed line; first: old line "
                            f"{shifted[0][0]}, new line {shifted[0][1]}")

    if same_shape:      # the three lists pair up one to one only when the shapes are the same
        for o, n in zip(old_imp, new_imp):
            if ast.dump(o) == ast.dump(n):
                continue
            if bound_names(o) != bound_names(n):
                failures.append(f"line {n.lineno}: the import binds {bound_names(n)}, it bound "
                                f"{bound_names(o)}: {ast.unparse(o)!r} -> {ast.unparse(n)!r}")
            elif import_verified(o, n, rmap):
                verified += 1
            else:
                review.append(f"IMPORT  line {n.lineno}: {ast.unparse(o)}  ->  {ast.unparse(n)}")

        def target_equal(ro, rn):
            if ro == rn or rmap.locate(ro) == rn and ro in rmap.new_of:
                return True
            return any(posixpath.dirname(a) == ro and posixpath.dirname(b) == rn for a, b, _ in rmap.rows)

        for o, n in zip(old_paths, new_paths):
            changed = ast.dump(o) != ast.dump(n)
            if not changed and not moved:
                continue
            ro, rn = resolve(o, old_env, old_rel), resolve(n, new_env, new_rel)
            shown = (f"line {n.lineno}: {ast.unparse(o)}  ->  {ast.unparse(n)}\n"
                     f"      resolves to {ro!r}  ->  {rn!r}")
            if starts_from_string(o) or starts_from_string(n):
                review.append("REVIEW  " + shown + "\n      starts from a bare string: not resolved "
                              "against the repository root")
            elif changed:
                if ro is not None and rn is not None and (ro == rn or (
                        rmap.locate(ro) == rn and ro in rmap.new_of)):
                    verified += 1
                else:
                    review.append("REVIEW  " + shown)
            elif ro is not None and rn is not None and not target_equal(ro, rn):
                failures.append("an unchanged path expression now points elsewhere\n  " + shown)

        for o, n in zip(old_str, new_str):
            translated = files_only.locate(o.value)
            if n.value == o.value:
                if translated != o.value:
                    notes.append(f"KEPT    line {n.lineno}: {o.value[:150]!r}")
            elif n.value == translated:
                verified += 1
            elif (o.value, n.value) in pairs:
                notes.append(f"PAIR    line {n.lineno}: {o.value[:110]!r}  ->  {n.value[:110]!r}")
            else:
                failures.append(f"line {n.lineno}: a string changed, and is neither the exact "
                                f"translation by a file row nor a declared pair\n"
                                f"      old {o.value[:150]!r}\n      new {n.value[:150]!r}")

    print(f"{old_rel} -> {new_rel}")
    print(f"  statements: {len(new_stmts)}   imports: {len(new_imp)}   path expressions: "
          f"{len(new_paths)}   strings: {len(new_str)}   changed and verified: {verified}   "
          f"for review: {len(review)}   kept or paired strings: {len(notes)}")
    for item in review + notes:
        print("  " + item)
    for item in failures:
        print(f"  DIFFERENT  {item}")
    if args.review_file and (review or notes):
        with open(args.review_file, "a", encoding="utf-8") as fh:
            fh.write(f"## {old_rel} -> {new_rel}\n" + "".join(item + "\n" for item in review + notes))
    if failures:
        print("RESULT: different")
        return 1
    print("RESULT: equal" + (", with the lines above to review" if review else ""))
    return 3 if review else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
