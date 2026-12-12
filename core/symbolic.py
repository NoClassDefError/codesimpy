"""Fast symbolic Jacobians through common-subexpression elimination (CSE).

``sp.Matrix.jacobian`` differentiates every entry of the fully expanded model.
Converter models with limiters (``Abs``, ``tanh``) repeat large subexpressions,
so the expanded Jacobian swells (e.g. 1.8k -> 39k operations) and takes tens of
seconds. Here the model is first reduced with CSE into intermediates ``w_k``,
and the chain rule is applied through them (forward mode). This gives the same
Jacobian, typically 50-100x faster and many times smaller, written in terms of
the intermediates.

The module also provides the limiter operations of the device models (``realAbs``,
``realMax``, ``realMin``, ``pos``, ``saturate``). They are built on :class:`RealAbs`,
which, unlike ``sp.Abs``, does not try to simplify a symbolic argument: when a grid
substitutes large port expressions into a model, ``sp.Abs`` re-runs sign and
assumption queries on every rebuilt node, which dominated model construction
(e.g. CIGRE14DER: model load 28 s -> 10 s with ``RealAbs``).
"""

from __future__ import annotations

import ast
import inspect
import weakref
from functools import reduce
from typing import Any, Iterable, Sequence

import numpy as np
import sympy as sp

Replacements = list[tuple[sp.Symbol, sp.Expr]]


# ---------------------------------------------------------------- limiters
class RealSign(sp.Function):
    """``sign(x)`` of a real argument; evaluates numbers only.

    The derivative of :class:`RealAbs`. Its own derivative is taken as zero
    (as for ``sp.sign`` away from 0), and it compiles to ``numpy.sign``.
    """

    is_real = True

    @classmethod
    def eval(cls, arg):
        if arg.is_Number:
            return sp.sign(arg)
        return None

    def fdiff(self, argindex=1):
        return sp.S.Zero

    def _numpycode(self, printer):
        return f"{printer._module_format('numpy.sign')}({printer._print(self.args[0])})"

    _lambdacode = _numpycode


class RealAbs(sp.Function):
    """``|x|`` of a real argument; evaluates numbers only.

    Numerically identical to ``sp.Abs`` for real arguments, with derivative
    :class:`RealSign`, compiled to ``numpy.abs``. Substitution and rebuilding stay
    cheap because a symbolic argument is left as it is.
    """

    is_real = True
    is_nonnegative = True

    @classmethod
    def eval(cls, arg):
        if arg.is_Number:
            return abs(arg)
        if isinstance(arg, RealAbs):
            return arg
        return None

    def fdiff(self, argindex=1):
        return RealSign(self.args[0])

    def _numpycode(self, printer):
        return f"{printer._module_format('numpy.abs')}({printer._print(self.args[0])})"

    _lambdacode = _numpycode


def realAbs(x: Any) -> sp.Expr:
    """``|x|`` (see :class:`RealAbs`)."""
    return RealAbs(sp.sympify(x))


def pos(x: Any) -> sp.Expr:
    """Positive part ``max(x, 0) = (x + |x|) / 2``."""
    return (x + realAbs(x)) / 2


def realMax(first: Any, *others: Any) -> sp.Expr:
    """Maximum of real arguments, ``max(a, b) = (a + b + |a - b|) / 2`` pairwise."""
    return reduce(lambda a, b: (a + b + realAbs(a - b)) / 2, others, first)


def realMin(first: Any, *others: Any) -> sp.Expr:
    """Minimum of real arguments, ``min(a, b) = (a + b - |a - b|) / 2`` pairwise."""
    return reduce(lambda a, b: (a + b - realAbs(a - b)) / 2, others, first)


def saturate(x: Any, lower: Any, upper: Any) -> sp.Expr:
    """``x`` clipped to ``[lower, upper]`` (requires ``lower <= upper``)."""
    return lower + pos(x - lower) - pos(x - upper)


def cseJacobian(
    expressions: Iterable[sp.Expr] | sp.MatrixBase,
    variables: Sequence[sp.Symbol],
    *,
    prefix: str = "w",
    intermediates: Replacements = (),
) -> tuple[Replacements, sp.ImmutableMatrix]:
    """Jacobian of ``expressions`` with respect to ``variables`` in CSE form.

    Returns ``(replacements, J)``: ``replacements`` is the ordered list of
    intermediates ``(w_k, expression)``, where each expression may use earlier
    intermediates, and ``J`` is written in terms of ``variables``, parameters and
    the ``w_k``. Substituting the intermediates back in reverse order yields
    ``Matrix(expressions).jacobian(variables)``.

    ``intermediates`` are ordered ``(symbol, expression)`` definitions of symbols
    that ``expressions`` use (e.g. the reduced bus voltages of
    ``RLGrid.localDAEreduction``); the chain rule goes through them and they
    lead the returned replacements.

    The intermediates are real symbols. With complex symbols SymPy keeps
    ``d|w|/dw`` as an unevaluated ``Derivative``.
    """
    rows = list(expressions)
    variables = list(variables)
    if not rows:
        return [], sp.ImmutableMatrix(sp.zeros(0, len(variables)))
    defined: Replacements = []
    names = sp.numbered_symbols(f"{prefix}d", real=True)
    for symbol, definition in intermediates:
        # One definition at a time: a definition may use the symbols defined before it.
        head, reducedDefinition = sp.cse([definition], symbols=names, optimizations="basic")
        defined += head + [(symbol, reducedDefinition[0])]
    replacements, reduced = sp.cse(
        rows, symbols=sp.numbered_symbols(prefix, real=True), optimizations="basic",
    )
    replacements = defined + replacements
    # Large systems are sparse: a gradient is a {column: derivative} dict of the variables it
    # depends on, so each intermediate costs its own nonzeros, not one entry per variable.
    gradients: dict[sp.Symbol, dict[int, sp.Expr]] = {}
    columnOf = {variable: column for column, variable in enumerate(variables)}

    def gradient(expression: sp.Expr) -> dict[int, sp.Expr]:
        present = expression.free_symbols
        row = {columnOf[variable]: sp.diff(expression, variable) for variable in present & columnOf.keys()}
        for intermediate in present & gradients.keys():
            derivative = sp.diff(expression, intermediate)
            for column, entry in gradients[intermediate].items():
                row[column] = row.get(column, sp.S.Zero) + derivative * entry
        return row

    for symbol, expression in replacements:
        gradients[symbol] = gradient(expression)
    jacobian = sp.zeros(len(reduced), len(variables))
    for i, expression in enumerate(reduced):
        for column, entry in gradient(expression).items():
            jacobian[i, column] = entry
    if jacobian.has(sp.Derivative):
        raise ValueError("Jacobian contains unresolved symbolic derivatives")
    return pruneReplacements(replacements, jacobian), sp.ImmutableMatrix(jacobian)


def splitColumns(
    replacements: Replacements, jacobian: sp.MatrixBase, columns: int,
) -> tuple[tuple[Replacements, sp.ImmutableMatrix], tuple[Replacements, sp.ImmutableMatrix]]:
    """Split a CSE Jacobian into its first ``columns`` columns and the rest.

    Each part keeps only the intermediates it uses, so one CSE pass serves
    e.g. both ``dF/dx`` and ``dF/du``.
    """
    left = sp.ImmutableMatrix(jacobian[:, :columns])
    right = sp.ImmutableMatrix(jacobian[:, columns:])
    return (
        (pruneReplacements(replacements, left), left),
        (pruneReplacements(replacements, right), right),
    )


def pruneReplacements(replacements: Replacements, expressions: Any) -> Replacements:
    """Keep only the intermediates ``expressions`` needs, directly or transitively."""
    used = sp.Matrix(expressions).free_symbols if not isinstance(expressions, set) else expressions
    needed = {symbol for symbol, _ in replacements if symbol in used}
    for symbol, expression in reversed(replacements):
        if symbol in needed:
            needed.update(expression.free_symbols)
    return [(symbol, expression) for symbol, expression in replacements if symbol in needed]


def expandCse(replacements: Replacements, matrix: sp.MatrixBase) -> sp.ImmutableMatrix:
    """Substitute the intermediates back, giving the fully expanded matrix."""
    expanded = sp.Matrix(matrix)
    for symbol, expression in reversed(replacements):
        expanded = expanded.xreplace({symbol: expression})
    return sp.ImmutableMatrix(expanded)


# Generated function -> {sparse: its Numba version}; entries go with the function.
_NATIVE: "weakref.WeakKeyDictionary[Any, dict[bool, Any]]" = weakref.WeakKeyDictionary()


def compileNative(function: Any, stateCount: int, referenceCount: int, sparse: bool = False):
    """Compile a generated (lambdify) matrix function to machine code with Numba.

    Returns ``native(state, reference, parameters)``, which takes the three arrays instead
    of one argument per symbol and returns the same 2-D array as ``function``. Interpreted,
    a call costs tens of microseconds for a few hundred scalar operations; compiled, about
    one. Division by zero gives inf/nan as in NumPy. The result is cached per function, so
    systems of the same structure compile once per process. Raises ``RuntimeError`` when
    the function cannot be compiled.

    With ``sparse``, returns ``(native, rows, columns)``: ``native`` returns a 1-D array of
    the entries that are not a literal 0, row by row, and ``rows``/``columns`` (int64) give
    their positions. A large Jacobian is then never stored as a dense matrix.
    """
    if sparse in _NATIVE.get(function, {}):
        return _NATIVE[function][sparse]
    import numba  # imported here: loading Numba takes a while and only simulations need it

    definition = ast.parse(inspect.getsource(function)).body[0]
    names = [argument.arg for argument in definition.args.args]
    returned = definition.body[-1]  # return array([[...], ...])
    rows = returned.value.args[0].elts if isinstance(returned, ast.Return) else None
    if not rows or not all(isinstance(row, ast.List) for row in rows):
        raise RuntimeError("cannot compile the model: unexpected generated code")
    lines = ["def native(_state_, _reference_, _parameter_):"]
    for index, name in enumerate(names):
        if index < stateCount:
            lines.append(f"    {name} = _state_[{index}]")
        elif index < stateCount + referenceCount:
            lines.append(f"    {name} = _reference_[{index - stateCount}]")
        else:
            lines.append(f"    {name} = _parameter_[{index - stateCount - referenceCount}]")
    lines += ["    " + ast.unparse(statement) for statement in definition.body[:-1]]
    entries = [(i, j, entry) for i, row in enumerate(rows) for j, entry in enumerate(row.elts)
               if not (isinstance(entry, ast.Constant) and entry.value == 0)]
    if sparse:
        lines.append(f"    _out_ = _np_.empty({len(entries)})")
        lines += [f"    _out_[{k}] = {ast.unparse(entry)}" for k, (_, _, entry) in enumerate(entries)]
    else:
        lines.append(f"    _out_ = _np_.zeros(({len(rows)}, {len(rows[0].elts)}))")
        lines += [f"    _out_[{i}, {j}] = {ast.unparse(entry)}" for i, j, entry in entries]
    lines.append("    return _out_")
    code = function.__code__
    namespace = {name: function.__globals__[name] for name in code.co_names if name in function.__globals__}
    namespace["_np_"] = np
    exec("\n".join(lines), namespace)
    native = numba.njit(namespace["native"], error_model="numpy")
    parameterCount = len(names) - stateCount - referenceCount
    try:
        native(np.ones(stateCount), np.ones(referenceCount), np.ones(parameterCount))  # compile now
    except Exception as error:
        raise RuntimeError(f"cannot compile the model with Numba: {error}") from error
    if sparse:
        native = (native, np.asarray([i for i, _, _ in entries], dtype=np.int64),
                  np.asarray([j for _, j, _ in entries], dtype=np.int64))
    _NATIVE.setdefault(function, {})[sparse] = native
    return native


def lambdifyCse(
    arguments: Sequence[sp.Symbol],
    replacements: Replacements,
    expressions: Any,
):
    """Compile ``expressions`` with precomputed intermediates (NumPy backend)."""
    return sp.lambdify(
        list(arguments), expressions, modules="numpy",
        cse=lambda reduced: (replacements, reduced), docstring_limit=0,
    )
