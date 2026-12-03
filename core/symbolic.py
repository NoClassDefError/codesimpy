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

from functools import reduce
from typing import Any, Iterable, Sequence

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
    gradients: dict[sp.Symbol, sp.Matrix] = {}
    columnOf = {variable: column for column, variable in enumerate(variables)}

    def gradient(expression: sp.Expr) -> sp.Matrix:
        # Large systems are sparse: only the variables present have a derivative.
        present = expression.free_symbols
        row = sp.zeros(1, len(variables))
        for variable in present & columnOf.keys():
            row[0, columnOf[variable]] = sp.diff(expression, variable)
        for intermediate in present & gradients.keys():
            row += sp.diff(expression, intermediate) * gradients[intermediate]
        return row

    for symbol, expression in replacements:
        gradients[symbol] = gradient(expression)
    jacobian = sp.Matrix.vstack(*[gradient(expression) for expression in reduced]) \
        if variables else sp.zeros(len(reduced), 0)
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
