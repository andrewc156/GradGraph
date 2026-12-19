"""The subset of the OR-Tools Python model API used by GradGraph, on CP-SAT protobufs."""

import sys
from dataclasses import dataclass
from operator import index

if sys.platform == "emscripten":
    from ortools.sat import CpModelProto, CpSolverResponse, SatParameters
else:
    from ortools.sat.cp_model_pb2 import CpModelProto, CpSolverResponse
    from ortools.sat.sat_parameters_pb2 import SatParameters

UNKNOWN, MODEL_INVALID, FEASIBLE, INFEASIBLE, OPTIMAL = range(5)
MIN = -(1 << 63)
MAX = (1 << 63) - 1


@dataclass(slots=True)
class Bounds:
    expr: "LinearExpr"
    lower: int
    upper: int

    def __bool__(self):
        raise TypeError("A constraint must be added to a model")


@dataclass(eq=False, slots=True)
class LinearExpr:
    terms: dict[int, int]
    offset: int

    def __add__(self, other):
        if not isinstance(other, LinearExpr):
            return LinearExpr(self.terms, self.offset + index(other))
        terms = self.terms.copy()
        for i, k in other.terms.items():
            terms[i] = terms.get(i, 0) + k
            if not terms[i]:
                del terms[i]
        return LinearExpr(terms, self.offset + other.offset)

    __radd__ = __add__

    def __mul__(self, other):
        factor = index(other)
        return LinearExpr(
            {i: k * factor for i, k in self.terms.items()} if factor else {},
            self.offset * factor,
        )

    __rmul__ = __mul__

    def __neg__(self):
        return self * -1

    def __sub__(self, other):
        return self + -other

    def __rsub__(self, other):
        return -self + other

    def __eq__(self, other):
        return Bounds(self - other, 0, 0)

    def __le__(self, other):
        return Bounds(self - other, MIN, 0)

    def __lt__(self, other):
        return Bounds(self - other, MIN, -1)

    def __ge__(self, other):
        return Bounds(self - other, 0, MAX)

    def __gt__(self, other):
        return Bounds(self - other, 1, MAX)

    def __bool__(self):
        raise TypeError("Evaluate this expression with the solver")

    @staticmethod
    def weighted_sum(expressions, weights):
        return sum(x * k for x, k in zip(expressions, weights, strict=True))


class IntVar(LinearExpr):
    __slots__ = ("index",)
    __hash__ = object.__hash__

    def __init__(self, literal):
        self.index = literal
        if literal < 0:
            super().__init__({-1 - literal: -1}, 1)
        else:
            super().__init__({literal: 1}, 0)

    def __invert__(self):
        return IntVar(-1 - self.index)


def _expr(value):
    return value if isinstance(value, LinearExpr) else LinearExpr({}, index(value))


def _write(target, expression, sign=1):
    variables = sorted(expression.terms)
    target.vars.extend(variables)
    target.coeffs.extend(sign * expression.terms[i] for i in variables)


class Constraint:
    def __init__(self, proto):
        self.proto = proto

    def only_enforce_if(self, flags):
        values = [flags] if isinstance(flags, IntVar) else flags
        self.proto.enforcement_literal.extend(v.index for v in values)
        return self


class CpModel:
    def __init__(self):
        self.proto = CpModelProto()
        self.constants = {}

    def clone(self):
        copy = CpModel()
        copy.proto.CopyFrom(self.proto)
        copy.constants = self.constants.copy()
        return copy

    def new_int_var(self, low, high, name):
        var = IntVar(len(self.proto.variables))
        self.proto.variables.add(name=name, domain=[low, high])
        return var

    def new_bool_var(self, name):
        return self.new_int_var(0, 1, name)

    def new_constant(self, value):
        if value not in self.constants:
            self.constants[value] = self.new_int_var(value, value, "")
        return self.constants[value]

    def add(self, condition):
        if isinstance(condition, bool):
            row = self.proto.constraints.add()
            row.bool_or.SetInParent()
            if condition:
                row.bool_or.literals.append(self.new_constant(1).index)
            return Constraint(row)
        return self.add_linear_constraint(condition.expr, condition.lower, condition.upper)

    def add_linear_constraint(self, value, low, high):
        expr = _expr(value)
        row = self.proto.constraints.add()
        _write(row.linear, expr)
        row.linear.domain.extend(
            [
                MIN if low == MIN else low - expr.offset,
                MAX if high == MAX else high - expr.offset,
            ]
        )
        return Constraint(row)

    def add_at_most_one(self, *variables):
        values = (
            variables[0]
            if len(variables) == 1 and not isinstance(variables[0], IntVar)
            else variables
        )
        row = self.proto.constraints.add()
        row.at_most_one.literals.extend(v.index for v in values)
        return Constraint(row)

    def add_exactly_one(self, values):
        row = self.proto.constraints.add()
        row.exactly_one.literals.extend(v.index for v in values)
        return Constraint(row)

    def _extreme(self, target, values, sign):
        def write_expression(out, value):
            expr = _expr(value)
            _write(out, expr, sign)
            out.offset = sign * expr.offset

        row = self.proto.constraints.add()
        write_expression(row.lin_max.target, target)
        for value in values:
            write_expression(row.lin_max.exprs.add(), value)
        return Constraint(row)

    def add_max_equality(self, target, values):
        return self._extreme(target, values, 1)

    def add_min_equality(self, target, values):
        return self._extreme(target, values, -1)

    def add_assumption(self, flag):
        self.proto.assumptions.append(flag.index)

    def add_hint(self, var, value):
        self.proto.solution_hint.vars.append(var.index)
        self.proto.solution_hint.values.append(value)

    def clear_hints(self):
        self.proto.ClearField("solution_hint")

    def clear_objective(self):
        self.proto.ClearField("objective")

    def _objective(self, value, sign):
        self.clear_objective()
        expr = _expr(value)
        obj = self.proto.objective
        _write(obj, expr, sign)
        obj.offset = sign * expr.offset
        obj.scaling_factor = sign

    def minimize(self, value):
        self._objective(value, 1)

    def maximize(self, value):
        self._objective(value, -1)


class CpSolver:
    def __init__(self):
        self.parameters = SatParameters()

    def solve(self, model):
        from gradgraph_wasm import solve_proto

        raw = solve_proto(model.proto.SerializeToString(), self.parameters.SerializeToString())
        self.response = CpSolverResponse.FromString(bytes(raw.to_py()))
        return self.response.status

    @property
    def best_objective_bound(self):
        return self.response.best_objective_bound

    def sufficient_assumptions_for_infeasibility(self):
        return list(self.response.sufficient_assumptions_for_infeasibility)

    def value(self, value):
        expr = _expr(value)
        solution = self.response.solution
        return expr.offset + sum(solution[i] * k for i, k in expr.terms.items())

    def boolean_value(self, value):
        return bool(self.value(value))
