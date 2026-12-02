"""SandboxedExecutor: the named component that runs the agent's generated Python.

A smolagents LocalPythonExecutor (an AST interpreter, not exec()) with the import
allowlist narrowed to exactly pandas, numpy and matplotlib. smolagents normally
also allows a set of stdlib modules (math, re, datetime, ...); we remove them.
Any other import raises an InterpreterError whose message names the allowed
modules, which the agent sees as an execution error and can recover from.
"""
from __future__ import annotations

import os

os.environ.setdefault("MPLBACKEND", "Agg")  # headless charts

from smolagents.local_python_executor import LocalPythonExecutor  # noqa: E402

ALLOWED_IMPORTS: tuple[str, ...] = ("pandas", "numpy", "matplotlib")
# Submodules of allowed packages (matplotlib.pyplot, pandas.tseries.offsets, ...) are allowed too.
AUTHORIZED_PATTERNS: list[str] = [p for m in ALLOWED_IMPORTS for p in (m, f"{m}.*")]
MAX_PRINT_CHARS = 4000  # cap on printed output returned to the model each step
EXEC_TIMEOUT_S = 60


class SandboxedExecutor(LocalPythonExecutor):
    name = "SandboxedExecutor"

    def __init__(self):
        super().__init__(additional_authorized_imports=list(ALLOWED_IMPORTS),
                         max_print_outputs_length=MAX_PRINT_CHARS, timeout_seconds=EXEC_TIMEOUT_S)
        # Drop smolagents' default stdlib allowances: pandas, numpy, matplotlib only.
        self.authorized_imports = list(AUTHORIZED_PATTERNS)


def build_executor() -> SandboxedExecutor:
    import pandas as pd

    from agent.chart_style import apply_style
    apply_style()  # dark Precedent chart look for everything the agent plots
    pd.set_option("display.max_rows", 20)  # a stray print(df) shows 20 rows, not hundreds
    pd.set_option("display.max_columns", 8)
    return SandboxedExecutor()
