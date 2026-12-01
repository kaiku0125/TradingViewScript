"""Read `var float` constants out of PNLRebalance as plain arithmetic.

The weekly sync, check_pnl_rebalance.py and the web dashboard all read constants
through parse_numeric_constant, so a file one of them accepts the others accept too.
"""

import ast
from typing import Dict


def safe_eval(expression: str, variables: Dict[str, float]) -> float:
    node = ast.parse(expression, mode="eval")

    def _eval(current: ast.AST) -> float:
        if isinstance(current, ast.Expression):
            return _eval(current.body)
        if isinstance(current, ast.Constant) and isinstance(current.value, (int, float)):
            return float(current.value)
        if isinstance(current, ast.Name):
            if current.id not in variables:
                raise ValueError(f"Unknown variable in expression: {current.id}")
            return variables[current.id]
        if isinstance(current, ast.UnaryOp) and isinstance(current.op, (ast.UAdd, ast.USub)):
            value = _eval(current.operand)
            return value if isinstance(current.op, ast.UAdd) else -value
        if isinstance(current, ast.BinOp) and isinstance(
            current.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)
        ):
            left = _eval(current.left)
            right = _eval(current.right)
            if isinstance(current.op, ast.Add):
                return left + right
            if isinstance(current.op, ast.Sub):
                return left - right
            if isinstance(current.op, ast.Mult):
                return left * right
            return left / right
        raise ValueError(f"Unsupported expression: {expression}")

    return _eval(node)


def extract_float_expressions(content: str) -> Dict[str, str]:
    expressions: Dict[str, str] = {}
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped.startswith("var float "):
            continue
        without_prefix = stripped[len("var float ") :]
        if " = " not in without_prefix:
            continue
        constant_name, expr = without_prefix.split(" = ", 1)
        expressions[constant_name.strip()] = expr.split("//", 1)[0].strip()
    return expressions


def parse_numeric_constant(content: str, name: str) -> float:
    expressions = extract_float_expressions(content)
    cache: Dict[str, float] = {}

    def resolve(current_name: str) -> float:
        if current_name in cache:
            return cache[current_name]
        if current_name not in expressions:
            raise ValueError(f"Could not find constant {current_name}")
        resolved = safe_eval(expressions[current_name], {key: resolve(key) for key in expressions if key in cache})
        cache[current_name] = resolved
        return resolved

    while name not in cache:
        unresolved = [key for key in expressions if key not in cache]
        progressed = False
        for current_name in unresolved:
            try:
                cache[current_name] = safe_eval(expressions[current_name], cache)
                progressed = True
            except ValueError:
                continue
        if not progressed:
            break

    return resolve(name)
