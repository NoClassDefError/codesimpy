"""Radau IIA (order 5) integrator compiled with Numba: SciPy's ``Radau``, step for step.

``solve_ivp(method="Radau")`` runs its step loop in Python, about 1 ms per step for the
models here: more than the model evaluations once they are compiled
(:func:`codesimpy.core.symbolic.compileNative`). :func:`radauRun` is the same algorithm as
``scipy/integrate/_ivp/radau.py`` (collocation solved by simplified Newton, error estimate,
step-size control, Jacobian reuse, dense output), compiled and calling the compiled model
directly. Results agree with SciPy up to rounding: the linear systems are solved by the sparse
LU factorization below instead of LAPACK.

The Jacobian is sparse (each device couples to its own states and its bus): it is kept as the
values of a fixed CSC pattern (:func:`codesimpy.core.symbolic.compileNative` with ``sparse``),
and ``mu/h I - J`` is factorized on that pattern in a fill-reducing column order. A dense
factorization costs O(n^3), seconds for a thousand states, at every change of step size.

References are piecewise-linear tables (``np.interp``) evaluated inside the loop. Events, output
streaming and stop requests stay in Python: :func:`radauRun` returns after at most
``stepT.size`` steps with every step recorded (end points and dense output), and continues
from the solver state ``s`` on the next call. The kernel is compiled once per machine (it
takes the model as a function argument) and cached on disk.
"""

from __future__ import annotations

import numpy as np
import numba
from numba import types

S6 = 6 ** 0.5
C = np.array([(4 - S6) / 10, (4 + S6) / 10, 1.0])
E = np.array([-13 - 7 * S6, -13 + 7 * S6, -1.0]) / 3
MU_REAL = 3 + 3 ** (2 / 3) - 3 ** (1 / 3)
MU_COMPLEX = (3 + 0.5 * (3 ** (1 / 3) - 3 ** (2 / 3))
              - 0.5j * (3 ** (5 / 6) + 3 ** (7 / 6)))
T = np.array([
    [0.09443876248897524, -0.14125529502095421, 0.03002919410514742],
    [0.25021312296533332, 0.20412935229379994, -0.38294211275726192],
    [1.0, 1.0, 0.0]])
TI = np.array([
    [4.17871859155190428, 0.32768282076106237, 0.52337644549944951],
    [-4.17871859155190428, -0.32768282076106237, 0.47662355450055044],
    [0.50287263494578682, -2.57192694985560522, 0.59603920482822492]])
TI_REAL = TI[0].copy()
TI_COMPLEX = TI[1] + 1j * TI[2]
P = np.array([
    [13 / 3 + 7 * S6 / 3, -23 / 3 - 22 * S6 / 3, 10 / 3 + 5 * S6],
    [13 / 3 - 7 * S6 / 3, -23 / 3 + 22 * S6 / 3, 10 / 3 - 5 * S6],
    [1 / 3, -8 / 3, 10 / 3]])
NEWTON_MAXITER = 6
MIN_FACTOR = 0.2
MAX_FACTOR = 10.0
EPS = np.finfo(float).eps
#: Threshold partial pivoting: the diagonal entry is the pivot when it is at least this
#: fraction of the largest candidate (keeps the fill of the fill-reducing order).
PIVOT_TOLERANCE = 0.1

# Solver scalars kept in the array ``s`` between calls; NaN stands for SciPy's None.
TIME, H_ABS, H_ABS_OLD, ERROR_NORM_OLD, CURRENT_JAC, HAVE_LU, HAVE_SOL, NEWTON_TOL, T_OLD, \
    OUT_INDEX, STEPS, RESTART, FIRST_STEP, NFEV, NJEV, NLU = range(16)
SCALARS = 16
# Status returned by radauRun.
FINISHED, CONTINUE, TOO_SMALL_STEP = 0, 1, -1

_vector = types.float64[::1]
_matrix = types.float64[:, ::1]
#: Type of the compiled model functions: ``(state, reference, parameters) -> 2-D array``.
MODEL = types.FunctionType(_matrix(_vector, _vector, _vector))
#: Type of the compiled sparse Jacobian: ``(state, reference, parameters) -> nonzero values``.
SPARSE_MODEL = types.FunctionType(_vector(_vector, _vector, _vector))


@numba.njit(cache=True, error_model="numpy")
def _luFactor(Ap, Ai, Ax, q, tol):
    """Sparse LU factorization ``L U = P A[:, q]`` (real or complex), as CSparse's ``cs_lu``.

    ``A`` is in CSC form (``Ap``, ``Ai``, ``Ax``) and ``q`` a column order. Left-looking:
    column k of L and U is ``L \\ A[:, q[k]]``, its nonzeros found by a depth-first search
    in the graph of L, so the work is proportional to the flops. The pivot is the diagonal
    entry when at least ``tol`` times the largest candidate, else the largest. Returns
    ``(Lp, Li, Lx, Up, Ui, Ux, pinv)``: L with its unit diagonal first in each column, U
    with its diagonal last, both in pivot order, and ``pinv[i]`` the step of row i. A
    singular matrix gets a zero pivot, so the solves give inf/nan, as LAPACK's would.
    """
    n = Ap.size - 1
    capacity = 4 * Ai.size + n
    Lp = np.zeros(n + 1, np.int64)
    Li = np.empty(capacity, np.int64)
    Lx = np.empty(capacity, Ax.dtype)
    Up = np.zeros(n + 1, np.int64)
    Ui = np.empty(capacity, np.int64)
    Ux = np.empty(capacity, Ax.dtype)
    pinv = np.full(n, -1, np.int64)
    x = np.zeros(n, Ax.dtype)
    xi = np.empty(n, np.int64)  # nonzeros of column k in topological order: xi[top:]
    stack = np.empty(n, np.int64)
    pstack = np.empty(n, np.int64)
    marked = np.zeros(n, np.bool_)
    lnz = 0
    unz = 0
    for k in range(n):
        Lp[k] = lnz
        Up[k] = unz
        if lnz + n > Li.size:
            grownI = np.empty(2 * Li.size + n, np.int64)
            grownX = np.empty(2 * Li.size + n, Ax.dtype)
            grownI[:lnz] = Li[:lnz]
            grownX[:lnz] = Lx[:lnz]
            Li, Lx = grownI, grownX
        if unz + n > Ui.size:
            grownI = np.empty(2 * Ui.size + n, np.int64)
            grownX = np.empty(2 * Ui.size + n, Ax.dtype)
            grownI[:unz] = Ui[:unz]
            grownX[:unz] = Ux[:unz]
            Ui, Ux = grownI, grownX
        column = q[k]
        # Nonzeros of x = L \ A[:, column]: the rows reachable from those of A[:, column]
        # through the columns of L of the rows pivoted so far (cs_reach / cs_dfs).
        top = n
        for p in range(Ap[column], Ap[column + 1]):
            if marked[Ai[p]]:
                continue
            head = 0
            stack[0] = Ai[p]
            while head >= 0:
                j = stack[head]
                step = pinv[j]
                if not marked[j]:
                    marked[j] = True
                    pstack[head] = Lp[step] if step >= 0 else 0
                end = Lp[step + 1] if step >= 0 else 0
                done = True
                for pp in range(pstack[head], end):
                    i = Li[pp]
                    if marked[i]:
                        continue
                    pstack[head] = pp
                    head += 1
                    stack[head] = i
                    done = False
                    break
                if done:
                    head -= 1
                    top -= 1
                    xi[top] = j
        for p in range(top, n):
            marked[xi[p]] = False
        # Sparse triangular solve (cs_spsolve with a unit diagonal).
        for p in range(top, n):
            x[xi[p]] = 0
        for p in range(Ap[column], Ap[column + 1]):
            x[Ai[p]] = Ax[p]
        for px in range(top, n):
            j = xi[px]
            step = pinv[j]
            if step < 0:
                continue
            xj = x[j]
            for p in range(Lp[step] + 1, Lp[step + 1]):
                x[Li[p]] -= Lx[p] * xj
        # Pivot: U gets the pivoted rows, the largest free row is the candidate.
        pivotRow = -1
        largest = -1.0
        for p in range(top, n):
            i = xi[p]
            if pinv[i] < 0:
                if abs(x[i]) > largest:
                    largest = abs(x[i])
                    pivotRow = i
            else:
                Ui[unz] = pinv[i]
                Ux[unz] = x[i]
                unz += 1
        if pivotRow < 0:  # no free row in this column: structurally singular, zero pivot
            largest = 0.0
            for i in range(n):
                if pinv[i] < 0:
                    pivotRow = i
                    break
        if pinv[column] < 0 and abs(x[column]) >= largest * tol:
            pivotRow = column
        pivot = x[pivotRow]
        Ui[unz] = k
        Ux[unz] = pivot
        unz += 1
        pinv[pivotRow] = k
        Li[lnz] = pivotRow
        Lx[lnz] = 1
        lnz += 1
        for p in range(top, n):
            i = xi[p]
            if pinv[i] < 0:
                Li[lnz] = i
                Lx[lnz] = x[i] / pivot
                lnz += 1
            x[i] = 0
    Lp[n] = lnz
    Up[n] = unz
    for p in range(lnz):
        Li[p] = pinv[Li[p]]
    return Lp, Li, Lx, Up, Ui, Ux, pinv


@numba.njit(cache=True, error_model="numpy")
def _luSolve(lu, q, b):
    """Solve ``A x = b`` with a factorization ``lu`` of :func:`_luFactor`; returns a new array."""
    Lp, Li, Lx, Up, Ui, Ux, pinv = lu
    n = b.size
    x = np.empty(n, Lx.dtype)
    for i in range(n):
        x[pinv[i]] = b[i]
    for j in range(n):
        xj = x[j]
        for p in range(Lp[j] + 1, Lp[j + 1]):
            x[Li[p]] -= Lx[p] * xj
    for j in range(n - 1, -1, -1):
        x[j] /= Ux[Up[j + 1] - 1]
        xj = x[j]
        for p in range(Up[j], Up[j + 1] - 1):
            x[Ui[p]] -= Ux[p] * xj
    solution = np.empty(n, Lx.dtype)
    for k in range(n):
        solution[q[k]] = x[k]
    return solution


@numba.njit(cache=True, error_model="numpy")
def _rhs(f, t, y, params, refX, refY, refStart, wBase):
    """``wBase * f(y, u(t))``, the references interpolated from their tables."""
    u = np.empty(refStart.size - 1)
    for j in range(u.size):
        u[j] = np.interp(t, refX[refStart[j]:refStart[j + 1]], refY[refStart[j]:refStart[j + 1]])
    return wBase * f(y, u, params)[:, 0]


@numba.njit(cache=True, error_model="numpy")
def _jacobian(jac, t, y, params, refX, refY, refStart, wBase, rotation, position):
    """``wBase * (jac + rotation)`` as values of the CSC pattern: ``jac``'s nonzeros go to
    ``position``, ``rotation`` is already in the pattern."""
    u = np.empty(refStart.size - 1)
    for j in range(u.size):
        u[j] = np.interp(t, refX[refStart[j]:refStart[j + 1]], refY[refStart[j]:refStart[j + 1]])
    values = jac(y, u, params)
    J = rotation.copy()
    for k in range(position.size):
        J[position[k]] += values[k]
    return wBase * J


@numba.njit(cache=True, error_model="numpy")
def _norm(x):
    """RMS norm, as ``scipy.integrate._ivp.common.norm``."""
    return np.sqrt(np.sum(x * x) / x.size)


@numba.njit(cache=True, error_model="numpy")
def _predictFactor(hAbs, hAbsOld, errorNorm, errorNormOld):
    if np.isnan(errorNormOld) or np.isnan(hAbsOld) or errorNorm == 0:
        multiplier = 1.0
    else:
        multiplier = hAbs / hAbsOld * (errorNormOld / errorNorm) ** 0.25
    return min(1.0, multiplier) * errorNorm ** -0.25


@numba.njit(cache=True, error_model="numpy")
def _collocation(f, params, refX, refY, refStart, wBase, t, y, h, Z0, scale, tol,
                 luReal, luComplex, q):
    """``solve_collocation_system``: returns ``(converged, iterations, Z, rate)``."""
    n = y.size
    mReal = MU_REAL / h
    mComplex = MU_COMPLEX / h
    W = np.zeros((3, n))
    for i in range(3):
        for j in range(3):
            W[i] += TI[i, j] * Z0[j]
    Z = Z0.copy()
    F = np.empty((3, n))
    dW = np.empty((3, n))
    dWNormOld = np.nan
    rate = np.nan
    converged = False
    k = 0
    for k in range(NEWTON_MAXITER):
        for i in range(3):
            F[i] = _rhs(f, t + h * C[i], y + Z[i], params, refX, refY, refStart, wBase)
        if not np.all(np.isfinite(F)):
            break
        fReal = TI_REAL[0] * F[0] + TI_REAL[1] * F[1] + TI_REAL[2] * F[2] - mReal * W[0]
        fComplex = (TI_COMPLEX[0] * F[0] + TI_COMPLEX[1] * F[1] + TI_COMPLEX[2] * F[2]
                    - mComplex * (W[1] + 1j * W[2]))
        dWReal = _luSolve(luReal, q, fReal)
        dWComplex = _luSolve(luComplex, q, fComplex)
        dW[0] = dWReal
        dW[1] = dWComplex.real
        dW[2] = dWComplex.imag
        dWNorm = _norm(dW / scale)
        if not np.isnan(dWNormOld):
            rate = dWNorm / dWNormOld
        if not np.isnan(rate) and (rate >= 1 or rate ** (NEWTON_MAXITER - k) / (1 - rate) * dWNorm > tol):
            break
        W += dW
        Z = np.zeros((3, n))
        for i in range(3):
            for j in range(3):
                Z[i] += T[i, j] * W[j]
        if dWNorm == 0 or (not np.isnan(rate) and rate / (1 - rate) * dWNorm < tol):
            converged = True
            break
        dWNormOld = dWNorm
    return converged, k + 1, Z, rate


@numba.njit(types.int64(
    MODEL, SPARSE_MODEL, _vector, _vector, _vector, types.int64[::1], types.float64,   # model
    _vector, types.int64[::1], types.int64[::1], types.int64[::1], types.int64[::1],   # Jacobian pattern
    types.int64[::1],
    _vector, _vector, types.float64, types.float64,                                     # settings
    _vector, _vector, _vector, _vector, _matrix, _vector,                               # state
    _vector, _matrix,                                                                   # output
    _vector, _vector, _matrix, _matrix, types.float64[:, :, ::1],                       # step record
), cache=True, error_model="numpy")
def radauRun(f, jac, params, refX, refY, refStart, wBase,
             rotation, position, Mp, Mi, diagonal, q,
             rtol, atol, maxStep, tEnd,
             s, y, fy, J, Q, yOld,
             outTimes, outStates,
             stepT, stepTOld, stepY, stepYOld, stepQ):
    """Integrate ``dy/dt = f`` from ``s[TIME]`` towards ``tEnd``; returns a status.

    ``f`` is a compiled model (:data:`MODEL`), ``jac`` its sparse Jacobian
    (:data:`SPARSE_MODEL`); the right-hand side is ``wBase * f`` and its Jacobian
    ``wBase * (jac + rotation)``. The Jacobian is stored as the values of the CSC pattern
    ``Mp``, ``Mi``, which contains the diagonal (``diagonal[i]``: position of entry (i, i));
    ``position`` places the values of ``jac`` and ``rotation`` is already in the pattern.
    ``q`` is the column order of the LU factorization. ``s``, ``y``, ``fy`` (f at y), ``J``,
    ``Q`` and ``yOld`` (dense output of the last step) are the solver state, updated in place;
    the LU factors are not kept between calls (a call refactorizes once, from the same ``J``
    and step size). With ``s[RESTART]`` set, the call starts afresh as ``solve_ivp``
    does (f and J at the start, initial step, no history). Output samples
    ``outTimes[s[OUT_INDEX]:]`` reached are written to ``outStates``. Every step is recorded
    in ``stepT`` ... ``stepQ`` (``s[STEPS]`` of them). Returns :data:`FINISHED` at ``tEnd``,
    :data:`CONTINUE` when the record is full, or :data:`TOO_SMALL_STEP`.
    """
    n = y.size
    if s[RESTART] != 0:
        fy[:] = _rhs(f, s[TIME], y, params, refX, refY, refStart, wBase)
        J[:] = _jacobian(jac, s[TIME], y, params, refX, refY, refStart, wBase, rotation, position)
        s[NFEV] += 1
        s[NJEV] += 1
        if s[FIRST_STEP] > 0:
            s[H_ABS] = s[FIRST_STEP]
        else:  # select_initial_step(order=3)
            interval = abs(tEnd - s[TIME])
            if interval == 0.0:
                s[H_ABS] = 0.0
            else:
                scale = atol + np.abs(y) * rtol
                d0 = _norm(y / scale)
                d1 = _norm(fy / scale)
                h0 = 1e-6 if d0 < 1e-5 or d1 < 1e-5 else 0.01 * d0 / d1
                h0 = min(h0, interval)
                f1 = _rhs(f, s[TIME] + h0, y + h0 * fy, params, refX, refY, refStart, wBase)
                s[NFEV] += 1
                d2 = _norm((f1 - fy) / scale) / h0
                if d1 <= 1e-15 and d2 <= 1e-15:
                    h1 = max(1e-6, h0 * 1e-3)
                else:
                    h1 = (0.01 / max(d1, d2)) ** (1 / 4)
                s[H_ABS] = min(100 * h0, h1, interval, maxStep)
        s[H_ABS_OLD] = np.nan
        s[ERROR_NORM_OLD] = np.nan
        s[CURRENT_JAC] = 1
        s[HAVE_LU] = 0
        s[HAVE_SOL] = 0
        s[RESTART] = 0
    s[HAVE_LU] = 0
    Mr = np.empty(J.size)
    Mc = np.empty(J.size, np.complex128)
    luReal = (np.zeros(n + 1, np.int64), np.zeros(0, np.int64), np.zeros(0),
              np.zeros(n + 1, np.int64), np.zeros(0, np.int64), np.zeros(0), np.zeros(n, np.int64))
    luComplex = (np.zeros(n + 1, np.int64), np.zeros(0, np.int64), np.zeros(0, np.complex128),
                 np.zeros(n + 1, np.int64), np.zeros(0, np.int64), np.zeros(0, np.complex128),
                 np.zeros(n, np.int64))

    steps = 0
    status = CONTINUE
    while True:
        t = s[TIME]
        if t >= tEnd:
            status = FINISHED
            break
        if steps == stepT.size:
            break
        # ---- Radau._step_impl
        minStep = 10 * abs(np.nextafter(t, np.inf) - t)
        hStored = s[H_ABS]
        if hStored > maxStep:
            hAbs, hAbsOld, errorNormOld = maxStep, np.nan, np.nan
        elif hStored < minStep:
            hAbs, hAbsOld, errorNormOld = minStep, np.nan, np.nan
        else:
            hAbs, hAbsOld, errorNormOld = hStored, s[H_ABS_OLD], s[ERROR_NORM_OLD]
        currentJac = s[CURRENT_JAC] != 0
        haveLU = s[HAVE_LU] != 0
        rejected = False
        failed = False
        tNew = t
        h = hAbs
        nIter = 0
        rate = np.nan
        errorNorm = 0.0
        safety = 1.0
        Z = np.zeros((3, n))
        yNew = y.copy()
        while True:
            if hAbs < minStep:
                failed = True
                break
            h = hAbs
            tNew = t + h
            if tNew > tEnd:
                tNew = tEnd
            h = tNew - t
            hAbs = abs(h)
            Z0 = np.zeros((3, n))
            if s[HAVE_SOL] != 0:  # Z0 = sol(t + h * C).T - y with the last step's dense output
                hPrevious = t - s[T_OLD]
                for i in range(3):
                    x = (t + h * C[i] - s[T_OLD]) / hPrevious
                    x2 = x * x
                    x3 = x2 * x
                    for k in range(n):
                        Z0[i, k] = Q[k, 0] * x + Q[k, 1] * x2 + Q[k, 2] * x3 + yOld[k] - y[k]
            scale = atol + np.abs(y) * rtol
            converged = False
            while not converged:
                if not haveLU:
                    for p in range(J.size):
                        Mr[p] = -J[p]
                        Mc[p] = -J[p]
                    for i in range(n):
                        Mr[diagonal[i]] += MU_REAL / h
                        Mc[diagonal[i]] += MU_COMPLEX / h
                    luReal = _luFactor(Mp, Mi, Mr, q, PIVOT_TOLERANCE)
                    luComplex = _luFactor(Mp, Mi, Mc, q, PIVOT_TOLERANCE)
                    s[NLU] += 2
                    haveLU = True
                converged, nIter, Z, rate = _collocation(
                    f, params, refX, refY, refStart, wBase, t, y, h, Z0, scale, s[NEWTON_TOL],
                    luReal, luComplex, q)
                s[NFEV] += 3 * nIter
                if not converged:
                    if currentJac:
                        break
                    J[:] = _jacobian(jac, t, y, params, refX, refY, refStart, wBase, rotation, position)
                    s[NJEV] += 1
                    currentJac = True
                    haveLU = False
            if not converged:
                hAbs *= 0.5
                haveLU = False
                continue
            yNew = y + Z[2]
            ZE = (E[0] * Z[0] + E[1] * Z[1] + E[2] * Z[2]) / h
            error = _luSolve(luReal, q, fy + ZE)
            scale = atol + np.maximum(np.abs(y), np.abs(yNew)) * rtol
            errorNorm = _norm(error / scale)
            safety = 0.9 * (2 * NEWTON_MAXITER + 1) / (2 * NEWTON_MAXITER + nIter)
            if rejected and errorNorm > 1:
                error = _luSolve(luReal, q, _rhs(f, t, y + error, params, refX, refY, refStart, wBase) + ZE)
                s[NFEV] += 1
                errorNorm = _norm(error / scale)
            if errorNorm > 1:
                factor = _predictFactor(hAbs, hAbsOld, errorNorm, errorNormOld)
                hAbs *= max(MIN_FACTOR, safety * factor)
                haveLU = False
                rejected = True
            else:
                break
        if failed:
            status = TOO_SMALL_STEP
            break
        recomputeJac = nIter > 2 and rate > 1e-3
        factor = _predictFactor(hAbs, hAbsOld, errorNorm, errorNormOld)
        factor = min(MAX_FACTOR, safety * factor)
        if not recomputeJac and factor < 1.2:
            factor = 1.0
        else:
            haveLU = False
        fNew = _rhs(f, tNew, yNew, params, refX, refY, refStart, wBase)
        s[NFEV] += 1
        if recomputeJac:
            J[:] = _jacobian(jac, tNew, yNew, params, refX, refY, refStart, wBase, rotation, position)
            s[NJEV] += 1
            currentJac = True
        else:
            currentJac = False
        s[H_ABS_OLD] = hStored
        s[ERROR_NORM_OLD] = errorNorm
        s[H_ABS] = hAbs * factor
        yOld[:] = y
        y[:] = yNew
        fy[:] = fNew
        s[T_OLD] = t
        s[TIME] = tNew
        s[CURRENT_JAC] = 1 if currentJac else 0
        s[HAVE_LU] = 1 if haveLU else 0
        s[HAVE_SOL] = 1
        for k in range(n):  # Q = Z.T @ P
            for j in range(3):
                Q[k, j] = Z[0, k] * P[0, j] + Z[1, k] * P[1, j] + Z[2, k] * P[2, j]
        # ---- dense output at the output times of this step, and the step record
        index = int(s[OUT_INDEX])
        while index < outTimes.size and outTimes[index] <= tNew:
            x = (outTimes[index] - t) / (tNew - t)
            x2 = x * x
            x3 = x2 * x
            for k in range(n):
                outStates[index, k] = Q[k, 0] * x + Q[k, 1] * x2 + Q[k, 2] * x3 + yOld[k]
            index += 1
        s[OUT_INDEX] = index
        stepT[steps] = tNew
        stepTOld[steps] = t
        stepY[steps] = y
        stepYOld[steps] = yOld
        stepQ[steps] = Q
        steps += 1
    s[STEPS] = steps
    return status
