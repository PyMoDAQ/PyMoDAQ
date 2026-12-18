"""The Python code blocks of the documentation parse, and their PyMoDAQ imports exist and are not deprecated.

Each ``.. code-block:: python`` (or ``ipython3``, ``pycon``...) of ``docs/src`` (except the generated API pages and the
changelogs) is parsed; a ``.. code-block::`` without language may not be Python, so only its imports are checked. Every ``import``/``from ... import`` of a PyMoDAQ package found in it must resolve against the
packages of this repository: the module exists, the imported names exist, and the module is not one of the deprecated
shims (a module emitting a ``deprecation_msg``/``DeprecationWarning`` when imported) nor a deprecated name.

A block that is deliberately partial (an excerpt that does not parse on its own) is marked with the ``no-check``
class::

    .. code-block:: python
       :class: no-check

Its imports are still checked, line by line.

Run from the root of the repository: ``python -m pytest docs/tests``.
"""
import ast
import importlib
import re
import textwrap
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'docs' / 'src'
SKIPPED_FOLDERS = ('api', 'changelogs')
LANGUAGES = {'python', 'python3', 'py', 'ipython', 'ipython3', 'pycon'}
# the packages of this repository: imports of other packages (plugins used as examples, third parties) are not checked
CHECKED_PACKAGES = ('pymodaq', 'pymodaq_utils', 'pymodaq_data', 'pymodaq_gui', 'pymodaq_scripting', 'pymodaq_ontology')

DIRECTIVE_RE = re.compile(r'^(?P<indent>[ \t]*)\.\. code-block::[ \t]*(?P<language>\S*)[ \t]*$')
OPTION_RE = re.compile(r'^[ \t]*:(?P<name>[\w-]+):(?P<value>.*)$')
PROMPT_RE = re.compile(r'^(>>>|\.\.\.)( |$)')
IPYTHON_PROMPT_RE = re.compile(r'^(In \[\d+\]:|\s+\.\.\.:)( |$)')
IMPORT_LINE_RE = re.compile(r'^\s*(from\s+\S+\s+import\s+.+|import\s+\S.*)$')


@dataclass
class Block:
    page: Path
    line: int  # line of the directive, 1-based
    code: str
    check_syntax: bool = True

    @property
    def location(self) -> str:
        return f'{self.page.relative_to(SRC).as_posix()}:{self.line}'


@dataclass
class ImportCheck:
    module: str
    names: list = field(default_factory=list)  # empty for ``import module``
    level: int = 0


def _strip_prompts(code: str) -> str:
    """Python source of a doctest or IPython session: the prompted lines, prompts removed (outputs dropped)"""
    lines = code.splitlines()
    if any(PROMPT_RE.match(line) for line in lines):
        return '\n'.join(PROMPT_RE.sub('', line, count=1) for line in lines if PROMPT_RE.match(line))
    if any(IPYTHON_PROMPT_RE.match(line) for line in lines):
        return '\n'.join(IPYTHON_PROMPT_RE.sub('', line, count=1) for line in lines if IPYTHON_PROMPT_RE.match(line))
    return code


def _ipython_magics_removed(code: str) -> str:
    """IPython magics and shell escapes are not Python: comment them out"""
    return re.sub(r'^(\s*)([%!])', r'\1# \2', code, flags=re.M)


def collect_blocks() -> list:
    blocks = []
    for page in sorted(SRC.rglob('*.rst')):
        if page.relative_to(SRC).parts[0] in SKIPPED_FOLDERS:
            continue
        lines = page.read_text(encoding='utf-8').splitlines()
        i = 0
        while i < len(lines):
            match = DIRECTIVE_RE.match(lines[i])
            if not match or match['language'].lower() not in LANGUAGES | {''}:
                i += 1
                continue
            indent = len(match['indent'].expandtabs())
            start, j, classes = i, i + 1, ''
            while j < len(lines) and (option := OPTION_RE.match(lines[j])):
                if option['name'] == 'class':
                    classes = option['value']
                j += 1
            body = []
            while j < len(lines) and (not lines[j].strip() or len(lines[j].expandtabs()) - len(
                    lines[j].expandtabs().lstrip()) > indent):
                body.append(lines[j].expandtabs())
                j += 1
            code = textwrap.dedent('\n'.join(body)).strip('\n')
            code = _ipython_magics_removed(_strip_prompts(code))
            # a block without language may be Python or not: only its imports are checked
            blocks.append(Block(page, start + 1, code,
                                check_syntax=bool(match['language']) and 'no-check' not in classes.split()))
            i = j
    return blocks


def parse(code: str) -> ast.AST:
    """``ast.parse``, without the SyntaxWarnings of the examples (invalid escape sequences...)"""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', SyntaxWarning)
        return ast.parse(code)


def _imports_of_tree(tree: ast.AST) -> list:
    checks = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            checks.extend(ImportCheck(alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            checks.append(ImportCheck(node.module or '', [alias.name for alias in node.names], node.level))
    return checks


def imports_of(block: Block) -> list:
    """The imports of a block; from its import lines alone when the whole block does not parse"""
    try:
        return _imports_of_tree(parse(block.code))
    except SyntaxError:
        checks = []
        for line in block.code.splitlines():
            if IMPORT_LINE_RE.match(line):
                try:
                    checks.extend(_imports_of_tree(parse(line.strip().rstrip('\\').rstrip('(').strip())))
                except SyntaxError:
                    pass
        return checks


def _is_checked(module: str) -> bool:
    return module.split('.')[0] in CHECKED_PACKAGES


def _deprecated_modules() -> set:
    """Dotted names of the modules of this repository that emit a deprecation warning when imported"""
    deprecated = set()
    for path in ROOT.glob('packages/*/src/**/*.py'):
        tree = parse(path.read_text(encoding='utf-8'))
        for node in tree.body:  # module level only: a deprecation inside a function is about that function
            call = node.value if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) else None
            if call is None:
                continue
            func = call.func
            if (isinstance(func, ast.Name) and func.id == 'deprecation_msg') or (
                    isinstance(func, ast.Attribute) and func.attr == 'warn'
                    and any('DeprecationWarning' in ast.dump(a) for a in call.args[1:2])):
                parts = path.relative_to(ROOT / 'packages').with_suffix('').parts[2:]  # drop '<package>/src'
                deprecated.add('.'.join(parts[:-1] if parts[-1] == '__init__' else parts))
    return deprecated


DEPRECATED_MODULES = _deprecated_modules()


def problems_of(check: ImportCheck) -> list:
    """What is wrong with one import, as messages (empty when fine)"""
    if check.level or not _is_checked(check.module):
        return []
    if check.module in DEPRECATED_MODULES:
        return [f'{check.module} is deprecated (it warns when imported)']
    try:
        module = importlib.import_module(check.module)
    except ImportError as error:
        return [f'import {check.module}: {error}']
    problems = []
    for name in check.names:
        if name == '*':
            continue
        submodule = f'{check.module}.{name}'
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            found = hasattr(module, name)
        if not found:
            try:
                importlib.import_module(submodule)
                found = True
            except ImportError:
                pass
        if not found:
            problems.append(f'from {check.module} import {name}: no such name')
        elif submodule in DEPRECATED_MODULES:
            problems.append(f'{submodule} is deprecated (it warns when imported)')
        elif any(issubclass(w.category, DeprecationWarning) for w in caught):
            problems.append(f'from {check.module} import {name}: deprecated ({caught[0].message})')
    return problems


BLOCKS = collect_blocks()


def test_blocks_are_found():
    if not SRC.is_dir():
        pytest.skip('docs not available')
    assert len(BLOCKS) > 100


@pytest.mark.parametrize('block', [b for b in BLOCKS if b.check_syntax], ids=lambda b: b.location)
def test_block_parses(block):
    try:
        parse(block.code)
    except SyntaxError as error:
        pytest.fail(f'{block.location}: line {error.lineno} of the block: {error.msg} '
                    f'(mark a deliberately partial block with ":class: no-check")')


@pytest.mark.parametrize('block', [b for b in BLOCKS if any(_is_checked(c.module) and not c.level
                                                            for c in imports_of(b))],
                         ids=lambda b: b.location)
def test_block_imports(block):
    problems = [problem for check in imports_of(block) for problem in problems_of(check)]
    assert not problems, f'{block.location}: ' + '; '.join(problems)
