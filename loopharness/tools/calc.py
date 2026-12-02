"""calculator —— 用 AST 白名单求值，绝不 eval。

模型会给你任何东西：`__import__('os').system('rm -rf /')`、
`1+1; import os`、`open('/etc/passwd').read()`。
把表达式解析成 AST 后只放行数字与四则运算节点，
其余一律拒绝 —— 这是唯一安全的做法。
"""
import ast
import operator

from .base import ToolResult, ToolStrategy

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

MAX_POW = 1000  # 防止 9**9**9 打死进程


def safe_eval(expr: str) -> float | int:
    """只允许数字常量 + 四则运算 + 括号。"""
    node = ast.parse(expr, mode="eval")

    def walk(n):
        if isinstance(n, ast.Expression):
            return walk(n.body)
        if isinstance(n, ast.Constant):
            if isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
                return n.value
            raise ValueError(f"不允许的常量类型：{type(n.value).__name__}")
        if isinstance(n, ast.BinOp):
            op = _OPS.get(type(n.op))
            if op is None:
                raise ValueError(f"不允许的运算符：{type(n.op).__name__}")
            left, right = walk(n.left), walk(n.right)
            if isinstance(n.op, ast.Pow) and abs(right) > MAX_POW:
                raise ValueError("指数过大")
            return op(left, right)
        if isinstance(n, ast.UnaryOp):
            op = _OPS.get(type(n.op))
            if op is None:
                raise ValueError(f"不允许的一元运算符：{type(n.op).__name__}")
            return op(walk(n.operand))
        raise ValueError(f"不允许的语法节点：{type(n).__name__}")

    return walk(node)


def _fmt(v) -> str:
    if isinstance(v, float):
        if v.is_integer():
            return f"{int(v):,}"
        return f"{v:,.6f}".rstrip("0").rstrip(".")
    return f"{v:,}"


class Calculator(ToolStrategy):
    name = "calculator"
    description = "计算四则运算表达式（支持 + - * / // % ** 与括号）。"
    params = {"expression": {"type": "string", "description": "如 365*24*3600"}}
    required = ["expression"]

    def run(self, args, ctx) -> ToolResult:
        expr = self._s(args, "expression").strip()
        if not expr:
            return ToolResult(False, "表达式为空")
        # 容忍全角符号与中文乘除
        expr = expr.replace("×", "*").replace("÷", "/").replace("（", "(").replace("）", ")")
        expr = expr.replace(" ", "")
        try:
            value = safe_eval(expr)
        except SyntaxError:
            return ToolResult(False, f"表达式语法错误：{expr}")
        except Exception as e:
            return ToolResult(False, f"计算失败：{e}")
        return ToolResult(True, f"{expr} = {_fmt(value)}", meta={"value": value})
