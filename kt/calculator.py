"""内置计算器：安全表达式求值 + 符号数学（求导/积分/极限/方程/化简）。

- 普通数值表达式：用安全 AST 求值（禁止任意代码执行 / 禁止下划线属性访问）。
- 符号运算：走 sympy（支持 lim / integral / derivative / solve / factor / expand）。
"""
from __future__ import annotations

import ast
import math
import operator as _op

# 允许的二元/一元/幂运算
_BINOPS = {
    ast.Add: _op.add, ast.Sub: _op.sub, ast.Mult: _op.mul, ast.Div: _op.truediv,
    ast.FloorDiv: _op.floordiv, ast.Mod: _op.mod, ast.Pow: _op.pow,
    ast.BitXor: _op.xor, ast.BitAnd: _op.and_, ast.BitOr: _op.or_,
    ast.LShift: _op.lshift, ast.RShift: _op.rshift,
}
_UNOPS = {ast.UAdd: _op.pos, ast.USub: _op.neg, ast.Not: _op.not_, ast.Invert: _op.invert}
_CMPOPS = {
    ast.Eq: _op.eq, ast.NotEq: _op.ne, ast.Lt: _op.lt, ast.LtE: _op.le,
    ast.Gt: _op.gt, ast.GtE: _op.ge,
}
_BOOLOPS = {ast.And: lambda a, b: a and b, ast.Or: lambda a, b: a or b}

_FUNCS = {
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin,
    "acos": math.acos, "atan": math.atan, "sqrt": math.sqrt, "log": math.log,
    "log10": math.log10, "exp": math.exp, "abs": abs, "floor": math.floor,
    "ceil": math.ceil, "round": round, "factorial": math.factorial, "fabs": math.fabs,
    "degrees": math.degrees, "radians": math.radians, "hypot": math.hypot,
}
_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau, "inf": math.inf}


class SafeEval:
    """用 AST 白名单实现的安全求值器（返回 float 或计算失败信息）。"""

    def __init__(self, max_nodes: int = 500):
        self._max_nodes = max_nodes

    def evaluate(self, expr: str):
        try:
            tree = ast.parse(expr, mode="eval")
        except SyntaxError as e:
            return None, f"语法错误: {e.msg}"
        if sum(isinstance(n, ast.AST) for n in ast.walk(tree)) > self._max_nodes:
            return None, "表达式过长"
        try:
            val = self._eval(tree.body)
        except (ZeroDivisionError, OverflowError, ValueError, TypeError, KeyError) as e:
            return None, f"计算错误: {e}"
        except Exception as e:  # noqa: BLE001
            return None, f"不支持的操作: {type(e).__name__}: {e}"
        return val, None

    def _eval(self, node):
        if isinstance(node, ast.Expression):
            return self._eval(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return node.value
            if isinstance(node.value, (int, float, complex)):
                return node.value
            raise ValueError("非法常量")
        if isinstance(node, ast.Name):
            if node.id in _CONSTS:
                return _CONSTS[node.id]
            raise KeyError(f"未定义变量 {node.id}")
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            return _BINOPS[type(node.op)](self._eval(node.left), self._eval(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNOPS:
            return _UNOPS[type(node.op)](self._eval(node.operand))
        if isinstance(node, ast.BoolOp) and type(node.op) in _BOOLOPS:
            return _BOOLOPS[type(node.op)](self._eval(node.values[0]), self._eval(node.values[1]))
        if isinstance(node, ast.Compare):
            left = self._eval(node.left)
            for op, comp in zip(node.ops, node.comparators):
                if type(op) not in _CMPOPS:
                    raise ValueError("非法比较")
                right = self._eval(comp)
                if not _CMPOPS[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCS:
                raise ValueError(f"不允许的函数 {getattr(node.func, 'id', '?')}")
            if node.keywords:
                raise ValueError("不允许关键字参数")
            args = [self._eval(a) for a in node.args]
            return _FUNCS[node.func.id](*args)
        raise ValueError("不支持的表达式")

    @staticmethod
    def safe_float(v):
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, complex):
            return float(v.real)
        raise TypeError("结果不是数值")


class Calculator:
    """面向用户的计算器：普通表达式 + 数学公式。"""

    def __init__(self):
        self._safe = SafeEval()

    def evaluate(self, expr: str) -> dict:
        """返回 {ok, value?, steps?, error?}"""
        expr = (expr or "").strip()
        if not expr:
            return {"ok": False, "error": "请输入表达式"}
        # 优先符号数学（含极限/积分/求导/求方程/化简/因式分解等关键词）
        if any(k in expr for k in ("lim(", "limit", "integral", "integrate", "derivative",
                                   "diff(", "solve", "factor", "expand", "simplify", "=")):
            result = self._symbolic(expr)
            if result["ok"]:
                return result
            # 符号失败则回退普通求值
        val, err = self._safe.evaluate(expr)
        if err:
            return {"ok": False, "error": err}
        try:
            return {"ok": True, "value": float(val), "kind": "numeric", "steps": [f" {expr} = {float(val):g}"]}
        except (TypeError, ValueError):
            return {"ok": True, "value": str(val), "kind": "literal", "steps": [f" {expr}"]}

    def _symbolic(self, expr: str) -> dict:
        import sympy as sp

        symbols = {s: sp.Symbol(s) for s in ("x", "y", "z", "a", "b", "c", "n", "t", "k")}
        try:
            # 1) 极限: lim(sin(x)/x, x, 0) 或 limit(...)
            if expr.startswith("lim(") or expr.startswith("limit("):
                body = expr[expr.find("(") + 1 : expr.rfind(")")].strip()
                parts = [p.strip() for p in body.split(",")]
                if len(parts) == 3:
                    f, var, pt = parts
                    pt = 0.0 if pt in ("0", "oo", "inf") else float(sp.sympify(pt))
                    v = symbols.get(var, sp.Symbol(var))
                    r = sp.limit(sp.sympify(f), v, pt)
                    return {"ok": True, "value": self._fmt(sp.nsimplify(r)), "kind": "symbolic",
                            "steps": [f" lim {f} = {self._fmt(r)}"]}
            # 2) = 方程
            if "=" in expr and not expr.startswith("=="):
                left, right = [p.strip() for p in expr.split("=", 1)]
                s = sp.sympify(f"{left} - ({right})")
                x = symbols.get("x", sp.Symbol("x"))
                sol = sp.solve(s, x)
                return {"ok": True, "value": self._fmt(sol), "kind": "solution",
                        "steps": [f" 解方程: x = {self._fmt(sol)}"]}
            # 3) 关键词包裹: factor(...) / expand(...) / simplify(...) / derivative(...) 等
            for kw, action in (("derivative", sp.diff), ("diff(", lambda e, *a: sp.diff(e, *a)),
                               ("integral", sp.integrate), ("integrate", sp.integrate),
                               ("factor", sp.factor), ("expand", sp.expand), ("simplify", sp.simplify),
                               ("limit", sp.limit), ("solve", sp.solve)):
                if expr.startswith(kw + "("):
                    body = expr[expr.find("(") + 1 : expr.rfind(")")].strip()
                    parts = [p.strip() for p in body.split(",")]
                    f = sp.sympify(parts[0])
                    if kw in ("derivative", "diff("):
                        var = symbols.get(parts[1], sp.Symbol(parts[1])) if len(parts) > 1 else symbols["x"]
                        order = int(parts[2]) if len(parts) > 2 else 1
                        r = sp.diff(f, var, order)
                        return {"ok": True, "value": self._fmt(r), "kind": "derivative", "steps": [f" d/d{var}({f}) = {self._fmt(r)}"]}
                    if kw in ("integral", "integrate"):
                        var = symbols.get(parts[1], sp.Symbol(parts[1])) if len(parts) > 1 else symbols["x"]
                        r = sp.integrate(f, var)
                        return {"ok": True, "value": self._fmt(r), "kind": "integral", "steps": [f" ∫{f} d{var} = {self._fmt(r)}"]}
                    r = getattr(sp, kw)(f)
                    return {"ok": True, "value": self._fmt(r), "kind": kw, "steps": [f" {kw}({f}) = {self._fmt(r)}"]}
            # 4) 普通带变量表达式的符号化简
            f = sp.sympify(expr)
            x = symbols.get("x", sp.Symbol("x"))
            r = sp.simplify(f)
            return {"ok": True, "value": self._fmt(r), "kind": "symbolic", "steps": [f" {expr} = {self._fmt(r)}"]}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"符号计算失败: {e}"}

    @staticmethod
    def _fmt(v) -> str:
        import sympy as sp

        if isinstance(v, (list, tuple)):
            return ", ".join(Calculator._fmt(x) for x in v)
        try:
            return sp.pretty(v, use_unicode=True).strip()
        except Exception:  # noqa: BLE001
            return str(v)


if __name__ == "__main__":
    c = Calculator()
    for e in ["2+3*4", "sqrt(144)", "lim(sin(x)/x, x, 0)", "derivative(x**3, x)", "integral(x**2, x)", "x**2-4=0", "factor(x**2-1)"]:
        print(e, "=>", c.evaluate(e))
