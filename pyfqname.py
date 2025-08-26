# scripts/pyfqname.py
import ast, os, sys

def compute_module(file_path, workspace=None):
    file_path = os.path.abspath(file_path)
    if workspace:
        workspace = os.path.abspath(workspace)
        rel = os.path.relpath(file_path, workspace) if file_path.startswith(workspace) else os.path.basename(file_path)
    else:
        rel = os.path.basename(file_path)
    parts = rel.split(os.sep)
    if parts[-1] == "__init__.py":
        parts = parts[:-1]
    elif parts[-1].endswith(".py"):
        parts[-1] = parts[-1][:-3]
    return ".".join([p for p in parts if p and p != "."])

def find_project_root(start_path):
    cur = os.path.abspath(start_path)
    if os.path.isfile(cur):
        cur = os.path.dirname(cur)
    while True:
        if (
            os.path.isdir(os.path.join(cur, ".git"))
            or os.path.exists(os.path.join(cur, "pyproject.toml"))
            or os.path.exists(os.path.join(cur, "setup.cfg"))
            or os.path.exists(os.path.join(cur, "requirements.txt"))
            or os.path.exists(os.path.join(cur, "README.md"))
        ):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return None
        cur = parent

class ScopeFinder(ast.NodeVisitor):
    def __init__(self, line):
        self.line = line
        self.stack = []
        self.best = []

    def _compute_end_lineno(self, node):
        end = getattr(node, "end_lineno", None)
        if end is not None:
            return end
        # Fallback for older Python: use the max end of children or the node's own lineno
        max_end = getattr(node, "lineno", None)
        for child in ast.iter_child_nodes(node):
            child_end = self._compute_end_lineno(child)
            if child_end is not None and (max_end is None or child_end > max_end):
                max_end = child_end
        return max_end

    def visit_ClassDef(self, node):
        self._visit_scoped(node, ("class", node.name))

    def visit_FunctionDef(self, node):
        self._visit_scoped(node, ("function", node.name))

    def visit_AsyncFunctionDef(self, node):
        self._visit_scoped(node, ("function", node.name))

    def _visit_scoped(self, node, marker):
        start = getattr(node, "lineno", None)
        end = self._compute_end_lineno(node)
        if start is not None and end is not None and start <= self.line <= end:
            self.stack.append(marker)
            self.generic_visit(node)
            if len(self.stack) > len(self.best):
                self.best = self.stack[:]
            self.stack.pop()
        else:
            self.generic_visit(node)

def fq_info(file_path, line, workspace=None):
    with open(file_path, "r", encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src, filename=file_path)
    finder = ScopeFinder(line)
    finder.visit(tree)
    module = compute_module(file_path, workspace)

    names_only = [name for kind, name in finder.best]
    fqname = module + ("." + ".".join(names_only) if names_only else "")

    cls = next((name for kind, name in reversed(finder.best) if kind == "class"), "")
    func = next((name for kind, name in reversed(finder.best) if kind == "function"), "")

    # current line content (1-based line number)
    lines = src.splitlines()
    line_text = lines[line - 1] if 1 <= line <= len(lines) else ""

    return fqname, cls, func, line_text

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: pyfqname.py FILE [LINE] [WORKSPACE]", file=sys.stderr)
        sys.exit(1)
    file_path = sys.argv[1]
    line = int(sys.argv[2]) if len(sys.argv) >= 3 else 1
    # parse optional workspace and mode
    ws = None
    mode = None
    if len(sys.argv) >= 5:
        ws = sys.argv[3]
        mode = sys.argv[4]
    elif len(sys.argv) >= 4:
        if sys.argv[3].startswith("--"):
            mode = sys.argv[3]
        else:
            ws = sys.argv[3]

    abs_path = os.path.abspath(file_path) 
    project_root = os.path.abspath(ws) if ws else (find_project_root(abs_path) or os.getcwd())
    rel_path = os.path.relpath(abs_path, project_root)

    # location-only mode
    if mode in ("--loc", "--location-only"):
        print(f"{rel_path} {line}")
        sys.exit(0)

    fqname, cls, func, line_text = fq_info(file_path, line, ws)
    print(f"- fqname: `{fqname}`")
    if cls:
        print(f"- class: `{cls}`")
    if func:
        print(f"- function: `{func}`")
    print(f"- location: `{rel_path}#L{line}`")
    if line_text:
        display_text = line_text.lstrip()
        if "`" in display_text:
            print("- line:")
            print("```")
            print(display_text)
            print("```")
        else:
            print(f"- line: `{display_text}`")
