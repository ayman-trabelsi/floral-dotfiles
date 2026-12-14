"""Sums for the Floral calculator: qalc when it is installed, a small safe evaluator otherwise.

qalc (from libqalculate, which rofi-calc already pulls in) understands units, currencies,
percentages and dates. Without it, plain arithmetic, powers and the usual math functions
still work. History is kept in ~/.local/state/floral/calculator.json, newest first.
"""
import ast
import json
import math
import operator
import os
from pathlib import Path
import re
import shutil
import subprocess

HISTORY_COUNT = 50
PERCENT_OF = re.compile(r'(\d+(?:[.,]\d+)?)\s*%\s*of\s+', re.IGNORECASE)
TYPED = str.maketrans({'×': '*', '÷': '/', '−': '-', ',': '.'})


def normalise(expression):
    """What people type, in a form both engines read: 12% of 80, 3 × 4, 2,5 + 1."""
    text = PERCENT_OF.sub(lambda m: f'({m.group(1)}/100)*', expression.strip())
    return text.translate(TYPED) if not re.search(r'[A-Za-z]{2,}', text) else text.translate(
        {ord('×'): '*', ord('÷'): '/', ord('−'): '-'})


# --- fallback evaluator ---------------------------------------------------------------
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
             ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
             ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
NAMES = {'pi': math.pi, 'e': math.e, 'tau': math.tau}
FUNCTIONS = {name: getattr(math, name) for name in (
    'sqrt', 'sin', 'cos', 'tan', 'asin', 'acos', 'atan', 'exp', 'floor', 'ceil', 'factorial', 'log10', 'log2')}
FUNCTIONS.update(ln=math.log, log=math.log10, abs=abs, round=round)


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 10000:
            raise ValueError('too big')
        return OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in NAMES:
        return NAMES[node.id]
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS
            and not node.keywords and len(node.args) <= 2):
        return FUNCTIONS[node.func.id](*(_eval(arg) for arg in node.args))
    raise ValueError('not a sum')


def format_number(value):
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise ValueError('no number')
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return f'{value:.10g}'
    return str(value)


def python_eval(expression):
    text = normalise(expression).replace('^', '**')
    try:
        return format_number(_eval(ast.parse(text, mode='eval')))
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError, RecursionError):
        return None


# --- qalc -----------------------------------------------------------------------------
def _same(result, expression):
    squash = lambda text: re.sub(r'[\s()]', '', text).replace('×', '*').replace('−', '-')
    return squash(result) == squash(expression)


def qalc_eval(expression, qalc='qalc'):
    text = normalise(expression)
    try:
        output = subprocess.run([qalc, '-t', text], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    lines = [line for line in lines if not line.lower().startswith(('warning', 'error'))]
    if not lines:
        return None
    result = lines[-1]
    if _same(result, text) or _same(result, expression):
        return None  # qalc echoes what it could not work out
    return result.strip('"')


SUM_SIGNS = re.compile(r'[-+*/^%×÷−()]|\b(to|in|of)\b|^\s*=|\b(sqrt|sin|cos|tan|log|ln)\b', re.IGNORECASE)


def looks_like_sum(text):
    """True for what the app launcher should answer: "2+2", "12% of 80", "5 km to mi", "=pi"."""
    text = text.strip()
    if text.startswith('='):
        return len(text) > 1
    return bool(re.search(r'\d', text)) and bool(SUM_SIGNS.search(text))


def evaluate(expression):
    """The result as text, or None while the sum is incomplete or not a sum at all."""
    expression = expression.strip().removeprefix('=')
    if not expression.strip() or expression.rstrip()[-1] in '+-*/^×÷−(,.':
        return None  # still typing: qalc would quietly drop the dangling operator
    if shutil.which('qalc'):
        return qalc_eval(expression)
    return python_eval(expression)


# --- history --------------------------------------------------------------------------
def state_path():
    base = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
    return base / 'floral/calculator.json'


def history(path=None):
    path = Path(path or state_path())
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    items = data.get('history', []) if isinstance(data, dict) else []
    return [i for i in items if isinstance(i, dict) and isinstance(i.get('expression'), str)
            and isinstance(i.get('result'), str)][:HISTORY_COUNT]


def _save(items, path):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps({'history': items}, ensure_ascii=False), encoding='utf-8')
        temp.replace(path)
    except OSError:
        pass


def remember(expression, result, path=None):
    path = Path(path or state_path())
    entry = {'expression': expression.strip(), 'result': result}
    items = [entry] + [i for i in history(path) if i['expression'] != entry['expression']]
    _save(items[:HISTORY_COUNT], path)
    return items[:HISTORY_COUNT]


def clear(path=None):
    _save([], Path(path or state_path()))
