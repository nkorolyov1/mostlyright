"""Exercises whose result is known, for the page "Check an answer": (kind, boxes, result)."""

D, A, Q, E, N = "derivative", "antiderivative", "equation", "equal", "number"


def _two(function: str, answer: str, variable: str = "x", letters: str = "") -> dict[str, str]:
    return {"function": function, "answer": answer, "variable": variable, "letters": letters}


def _solved(equation: str, answer: str, variable: str = "x", letters: str = "") -> dict[str, str]:
    return {"equation": equation, "answer": answer, "variable": variable, "letters": letters}


def _pair(first: str, second: str, letters: str = "x") -> dict[str, str]:
    return {"first": first, "second": second, "letters": letters}


def _numbers(first: str, second: str) -> dict[str, str]:
    return {"first": first, "second": second}


KNOWN = [
    # A derivative: right answers in several forms, and the usual slips.
    (D, _two("x^2*sin(x)", "2x*sin(x) + x^2*cos(x)"), "none"),
    (D, _two("x^2*sin(x)", "2x*cos(x)"), "differs"),
    (D, _two("x^2*sin(x)", "x*(2 sin(x) + x cos(x))"), "none"),
    (D, _two("ln(x)/2", "1/(2x)"), "none"),
    (D, _two("f(x) = e^(2x)", "f'(x) = 2e^(2x)"), "none"),
    (D, _two("e^(2x)", "e^(2x)"), "differs"),
    (D, _two("x^3/3", "x^2"), "none"),
    (D, _two("x^3/3", "0.333x^2"), "differs"),
    (D, _two("x^3/3", "x^2 + 0.0001"), "differs"),
    (D, _two("t^2 e^(-t)", "(2t - t^2) e^(-t)"), "unread"),
    (D, _two("t^2 e^(-t)", "(2t - t^2) e^(-t)", "t"), "none"),
    (D, _two("a x^2 + b x", "2 a x + b", "x", "a, b"), "none"),
    (D, _two("a x^2 + b x", "2 a x", "x", "a, b"), "differs"),
    (D, _two("\\frac{\\sin x}{x}", "\\frac{x\\cos x - \\sin x}{x^2}"), "none"),
    (D, _two("sqrt(x)", "1/(2 sqrt(x))"), "none"),
    (D, _two("sqrt(x)", "1/sqrt(x)"), "differs"),
    (D, _two("abs(x)", "x/abs(x)"), "none"),
    (D, _two("|x|", "x/|x|"), "none"),
    (D, _two("x^x", "x^x (ln(x) + 1)"), "none"),
    (D, _two("x^x", "x x^(x-1)"), "differs"),
    (D, _two("arcsin(x)", "1/sqrt(1 - x^2)"), "none"),
    (D, _two("arctan(x)", "1/(1 + x^2)"), "none"),
    (D, _two("ln(x)", "1/x"), "none"),
    (D, _two("log10(x)", "1/(x ln(10))"), "none"),
    (D, _two("log10(x)", "1/x"), "differs"),
    (D, _two("log2(x)", "1/(x ln(2))"), "none"),
    (D, _two("tan(x)", "sec(x)^2"), "none"),
    (D, _two("tan(x)", "1 + tan(x)^2"), "none"),
    (D, _two("tan(x)", "1/cos(x)"), "differs"),
    (D, _two("e^x", "e^x"), "none"),
    (D, _two("e^x", "x e^(x-1)"), "differs"),
    (D, _two("sin(x)^2", "sin(2x)"), "none"),
    (D, _two("sin^2(x)", "2 sin(x) cos(x)"), "none"),
    (D, _two("sin(x)^2", "2 sin(x)"), "differs"),
    (D, _two("1/x", "-1/x^2"), "none"),
    (D, _two("1/x", "1/x^2"), "differs"),
    (D, _two("1/x", "ln(x)"), "differs"),
    (D, _two("cbrt(x)", "1/(3 cbrt(x)^2)"), "none"),
    (D, _two("sech(x)", "-sech(x) tanh(x)"), "none"),
    (D, _two("sinh(x)", "cosh(x)"), "none"),
    (D, _two("cosh(x)", "-sinh(x)"), "differs"),
    (D, _two("arcsec(x)", "1/(abs(x) sqrt(x^2 - 1))"), "none"),
    (D, _two("5", "0"), "none"),
    (D, _two("pi x", "pi"), "none"),
    (D, _two("x!", "1"), "unread"),
    (D, _two("arccot(x)", "-1/(1+x^2)"), "unread"),
    (D, _two("x^2", "2x", "xy"), "unread"),
    (D, _two("x^2", "2x", "e"), "unread"),
    (D, _two("x^2 = 4", "2x"), "unread"),
    (D, _two("sqrt(x - 1000)", "1/(2 sqrt(x - 1000))"), "cannot"),
    (D, _two("", "2x"), "empty"),
    (D, _two("x^2", ""), "empty"),
    # An antiderivative: with a constant or without, and another one that is as right.
    (A, _two("1/(x^2 + 1)", "arctan(x) + C"), "none"),
    (A, _two("1/x", "ln(x) + C"), "none"),
    (A, _two("1/x", "ln|x| + C"), "none"),
    (A, _two("x e^x", "x e^x - e^x"), "none"),
    (A, _two("x e^x", "x e^x + e^x"), "differs"),
    (A, _two("cos(x)", "sin(x)"), "none"),
    (A, _two("cos(x)", "-sin(x)"), "differs"),
    (A, _two("2x", "x^2 + 5"), "none"),
    (A, _two("2x", "x^2 + C"), "none"),
    (A, _two("2x", "2"), "differs"),
    (A, _two("sec(x)^2", "tan(x) + C"), "none"),
    (A, _two("1/sqrt(1 - x^2)", "arcsin(x)"), "none"),
    (A, _two("1/sqrt(1 - x^2)", "-arccos(x)"), "none"),
    (A, _two("x^2", "x^3/3 + k"), "none"),
    (A, _two("x^2", "x^3"), "differs"),
    # A solution of an equation.
    (Q, _solved("x^2 - 5x + 6 = 0", "2, 3"), "none"),
    (Q, _solved("x^2 - 5x + 6 = 0", "x = 2 or x = 4"), "differs"),
    (Q, _solved("x^2 - 5x + 6 = 0", "4"), "differs"),
    (Q, _solved("x^2 = 2", "1.414"), "differs"),
    (Q, _solved("x^2 = 2", "sqrt(2)"), "none"),
    (Q, _solved("x^2 = 2", "±sqrt(2)"), "none"),
    (Q, _solved("a x + b = 0", "-b/a", "x", "a b"), "none"),
    (Q, _solved("a x + b = 0", "b/a", "x", "a b"), "differs"),
    (Q, _solved("x^2 - x - 1 = 0", "(1 ± sqrt(5))/2"), "none"),
    (Q, _solved("e^x = 5", "ln(5)"), "none"),
    (Q, _solved("e^x = 5", "1.609"), "differs"),
    (Q, _solved("sin(x) = 0", "pi"), "none"),
    # Where the terms of a side cancel, a right value fits, and one that is slightly off does not.
    (Q, _solved("e^(2x) - 5e^x + 6 = 0", "ln(2), ln(3)"), "none"),
    (Q, _solved("0 = e^(2x) - 5e^x + 6", "ln(2)"), "none"),
    (Q, _solved("e^(2x) - 5e^x + 6 = 0", "0.6931"), "differs"),
    (Q, _solved("e^(2x) - 5e^x + 6 = 0", "0.6931471806"), "differs"),
    (Q, _solved("100x^2 - 700 = 0", "±sqrt(7)"), "none"),
    (Q, _solved("100x^2 - 700 = 0", "2.6457513"), "differs"),
    (Q, _solved("x^2 - 2 = 0", "1.41421356237"), "differs"),
    (Q, _solved("sin(100 pi x) = 0", "7"), "none"),
    (Q, _solved("sin(100 pi x) = 0", "7.000000001"), "differs"),
    (Q, _solved("a x^2 + b x + c = 0", "(-b + sqrt(b^2 - 4ac))/(2a)", "x", "a b c"), "none"),
    # Here the page cannot tell: x is far smaller than the rounding of the side.
    (Q, _solved("1e20 + x - 1e20 = 0", "1000"), "cannot"),
    (Q, _solved("e^x - e^x = 0", "5"), "cannot"),
    # A value that is too small for the computer is not 0, and nothing more is known of it.
    (Q, _solved("e^x = 0", "-100"), "differs"),
    (Q, _solved("e^x = 0", "-1000"), "cannot"),
    (Q, _solved("10^(-300) x - 3*10^(-300) = 0", "3"), "none"),
    (Q, _solved("10^(-300) x - 3*10^(-300) = 0", "3.000001"), "differs"),
    (N, _numbers("e^(-1000)", "0"), "cannot"),
    (N, _numbers("e^(-1000)", "e^(-2000)"), "cannot"),
    (E, _pair("e^(-x^2 - 1000)", "2e^(-x^2 - 1000)"), "cannot"),
    (D, _two("e^(-x^2)", "-2x e^(-x^2)"), "none"),
    (Q, _solved("2t + 1 = 7", "3", "t"), "none"),
    (Q, _solved("x^2 - 5x + 6", "2"), "unread"),
    (Q, _solved("x^2 = 4", "x"), "unread"),
    (Q, _solved("1/x = 0", "0"), "cannot"),
    # Two expressions.
    (E, _pair("sin(2x)", "2 sin(x) cos(x)"), "none"),
    (E, _pair("sin(pi x)", "0"), "differs"),
    (E, _pair("sqrt(x^2)", "x"), "differs"),
    (E, _pair("sqrt(x^2)", "abs(x)"), "none"),
    (E, _pair("ln(x^2)", "2 ln(x)"), "none"),
    (E, _pair("(x+y)^2", "x^2 + 2xy + y^2", "x y"), "none"),
    (E, _pair("(x+y)^2", "x^2 + y^2", "x y"), "differs"),
    (E, _pair("sin(x)^2 + cos(x)^2", "1"), "none"),
    (E, _pair("(x^2 - 1)/(x - 1)", "x + 1"), "none"),
    (E, _pair("1/(1 + x)", "1 - x"), "differs"),
    (E, _pair("e^(ln(x))", "x"), "none"),
    (E, _pair("x", "x + 0.000000001"), "differs"),
    (E, _pair("cosh(x)^2 - sinh(x)^2", "1"), "none"),
    (E, _pair("x^2", "2x"), "differs"),
    (E, _pair("x", "y"), "unread"),
    # Two numbers, also with units.
    (N, _numbers("sin(pi)", "0"), "none"),
    (N, _numbers("1/3", "0.333"), "differs"),
    (N, _numbers("sqrt(8)", "2 sqrt(2)"), "none"),
    (N, _numbers("0.1 + 0.2", "0.3"), "none"),
    (N, _numbers("2^10", "1024"), "none"),
    (N, _numbers("2^10", "1000"), "differs"),
    (N, _numbers("1e-20", "0"), "differs"),
    (N, _numbers("2e3", "2000"), "none"),
    (N, _numbers("2e3 + 1", "2001"), "none"),
    (N, _numbers("1.5e-3", "0.0015"), "none"),
    (E, _pair("1/2x", "x/2"), "none"),
    (E, _pair("log(x)", "ln(x)"), "none"),
    (D, _two("ln(x)/2", "1/2x"), "none"),
    # An exponent without brackets has two readings: e^2x is e^(2x) or e^2 times x.
    (D, _two("e^(2x)", "2e^2x"), "none"),
    (N, _numbers("3.14", "pi"), "differs"),
    (N, _numbers("123456789012345", "123456789012346"), "differs"),
    (N, _numbers("123456789012345", "123456789012345"), "none"),
    (N, _numbers("2^64", "18446744073709551615"), "cannot"),
    (N, _numbers("9.00000000000001", "9.00000000000002"), "cannot"),
    (N, _numbers("72 km/h", "20 m/s"), "none"),
    (N, _numbers("60 km/h", "16.7 m/s"), "differs"),
    (N, _numbers("1 atm", "760 Torr"), "none"),
    (N, _numbers("1 atm", "760 mmHg"), "differs"),
    (N, _numbers("1 atm", "101325 Pa"), "none"),
    (N, _numbers("25 °C", "298.15 K"), "none"),
    (N, _numbers("1.2 kPa", "1200 Pa"), "none"),
    (N, _numbers("1 kWh", "3.6 MJ"), "none"),
    (N, _numbers("5 m", "500 cm"), "none"),
    (N, _numbers("5 m", "501 cm"), "differs"),
    (N, _numbers("5 m", "5 s"), "differs"),
    (N, _numbers("5", "5 m"), "differs"),
    (N, _numbers("9.00000000000001 m", "9.00000000000002 m"), "cannot"),
    (N, _numbers("1,234.5", "1234.5"), "none"),
    (N, _numbers("", "1"), "empty"),
    (N, _numbers("x", "1"), "unread"),
    # An odd root of a negative number, and a power with an odd bottom.
    (N, _numbers("(-8)^(1/3)", "-2"), "none"),
    (N, _numbers("\\sqrt[3]{-8}", "-2"), "none"),
    (N, _numbers("(-8)^(2/3)", "4"), "none"),
    (N, _numbers("(-8)^(1/3)", "2"), "differs"),
    (N, _numbers("(-8)^(1/2)", "2"), "cannot"),
    (E, _pair("x^(1/3)", "cbrt(x)"), "none"),
    (D, _two("x^(1/3)", "1/(3x^(2/3))"), "none"),
    (D, _two("x^(2/3)", "2/(3x^(1/3))"), "none"),
    (D, _two("x^(2/3)", "2/(3|x|^(1/3))"), "differs"),
    # A root with its index, and with a power after its name.
    (N, _numbers("root(8, 3)", "2"), "none"),
    (N, _numbers("root^2(8, 3)", "4"), "none"),
    (N, _numbers("root^2(8, 3)", "2"), "differs"),
    (E, _pair("root^2(x, 3)", "x^(2/3)"), "none"),
    (E, _pair("root^2(x, 3)", "x^(1/3)"), "differs"),
    # log2 and log10 before a bracket, and any other base after a low line.
    (N, _numbers("log2(8)", "3"), "none"),
    (N, _numbers("log10(1000)", "3"), "none"),
    (N, _numbers("log_3(9)", "2"), "none"),
    (E, _pair("log2(x)", "ln(x)/ln(2)"), "none"),
    # A space between a whole number and a fraction, and between groups of figures.
    (N, _numbers("2 1/3", "7/3"), "none"),
    (N, _numbers("1 250", "1250"), "none"),
    (N, _numbers("2 3", "6"), "unread"),
    (E, _pair("x2", "2x"), "unread"),
    (Q, _solved("x^2 - 5x + 6 = 0", "2 3"), "unread"),
]

INVERSE = "{0}^(-1) may mean the inverse function or 1/{0}."
BASE = "log{0} may mean the logarithm to base {0}, or log and then the number {0}."
LOG = "log may mean ln or log10."
#: Texts with two readings that give different results: what the page says of the reading, or
#: nothing where a bracket or the sign * tells the two apart.
TWO_READINGS = [
    (E, _pair("e^2x", "e^(2x)"), ""),
    (E, _pair("e^2x", "e^2*x"), ""),
    (E, _pair("2^3x", "8^x"), ""),
    (E, _pair("x^2y", "x^(2y)", "x y"), ""),
    (D, _two("e^2x", "2e^2x"), ""),
    (D, _two("(2x^2 - 11)e^(2x)", "4x e^2x + 2(2x^2 - 11)e^2x"), ""),
    (A, _two("e^(2x)", "e^2x/2 + C"), ""),
    (Q, _solved("e^2x = 5", "ln(5)/2"), ""),
    (E, _pair("\\tan^{-1}(x)", "arctan(x)"), INVERSE.format("tan")),
    (E, _pair("tan^-1 x", "1/tan(x)"), INVERSE.format("tan")),
    (E, _pair("sin⁻¹(x)", "arcsin(x)"), INVERSE.format("sin")),
    (E, _pair("sinh^(-1)(x)", "arcsinh(x)"), INVERSE.format("sinh")),
    (D, _two("sin^-1 x", "1/sqrt(1 - x^2)"), INVERSE.format("sin")),
    (A, _two("1/(x^2 + 1)", "\\tan^{-1}(x) + C"), INVERSE.format("tan")),
    (Q, _solved("tan(x) = 2", "tan^-1(2)"), INVERSE.format("tan")),
    (N, _numbers("\\sin^{-1}(1)", "pi/2"), INVERSE.format("sin")),
    (N, _numbers("log3(9)", "2"), BASE.format("3")),
    (N, _numbers("log3(9)", "9 ln(3)"), BASE.format("3")),
    (N, _numbers("log12(144)", "2"), BASE.format("12")),
    (E, _pair("log7(x)", "ln(x)/ln(7)"), BASE.format("7")),
    (Q, _solved("4*3^x = 45", "log3(45/4)"), BASE.format("3")),
    (E, _pair("1/2x", "x/2"), ""),
    (Q, _solved("log(x) = 2", "100"), LOG),
    (D, _two("x log(x)", "log(x) + 1"), LOG),
    # Here the two texts agree only when log means log10 in the first and ln in the second.
    (D, _two("log(x)", "1/(x log(10))"), LOG),
    # 2e-1 is 0.2.  Few would mean 2e - 1, but here that alone brings the two together.
    (N, _numbers("2e-1", "2*e-1"), ""),
    (N, _numbers("-2e-1", "-2*e-1"), ""),
    (Q, _solved("ln((x+1)/2) = 1", "2e-1"), ""),
    (Q, _solved("ln((x+1)/2) = 1", "5, 2e-1"), ""),
    # In a longer text neither of the two is unusual.
    (E, _pair("x+2e-1", "x + 2*e - 1"), ""),
    (E, _pair("x+2e-1", "x + 0.2"), ""),
    (E, _pair("x+2e-7", "x + 2*10^(-7)"), ""),
]

#: Texts with two readings that give the same result: one way of writing means the same in
#: both texts, and some readings are far from what anybody would mean.
SAME_IN_BOTH = [
    (E, _pair("1/2x", "1/2x"), "none"),
    (E, _pair("e^2x", "e^2x"), "none"),
    (E, _pair("x^2y", "x^2*y", "x y"), "none"),
    (E, _pair("tan^{-1}(x)", "tan^{-1}(x)"), "none"),
    (E, _pair("log3(x) + 1", "1 + log3(x)"), "none"),
    (E, _pair("log(x^2)", "2 log(x)"), "none"),
    (Q, _solved("log(x) + log(2) = log(10)", "5"), "none"),
    (Q, _solved("log(x) + log(2) = log(10)", "6"), "differs"),
    (E, _pair("e^2x", "x + 1"), "differs"),
    (E, _pair("tan^{-1}(x)", "x"), "differs"),
    (N, _numbers("log3(9)", "5"), "differs"),
    (N, _numbers("2e-1", "0.2"), "none"),
    (N, _numbers("-2e-1", "-0.2"), "none"),
    (N, _numbers("(2E-1)", "1/5"), "none"),
    (N, _numbers("2e-1", "2e-1"), "none"),
    (N, _numbers("2e3", "2000"), "none"),
    (N, _numbers("1.000000e+00", "1"), "none"),
    (N, _numbers("2e-1", "5"), "differs"),
    (Q, _solved("5x = 1", "2e-1"), "none"),
    (Q, _solved("x^2 = 0.04", "2e-1, -2e-1"), "none"),
    (D, _two("0.2x", "2e-1"), "none"),
]

#: Equations with two readings and with several values: the reading in which most of the values
#: fit, which the page shows, and what it finds for each value in that reading.
SEVERAL_VALUES = [
    (
        _solved("log5(x) + log5(x-4) = 1", "-1, 5"),
        "ln(x)/ln(5) + ln(x - 4)/ln(5) = 1",
        ["cannot", "none"],
    ),
    (_solved("e^2x - 3e^x + 2 = 0", "0, ln(2)"), "e^(2·x) - 3·e^x + 2 = 0", ["none", "none"]),
    (_solved("e^2x = 5", "7, ln(5)/2"), "e^(2·x) = 5", ["differs", "none"]),
    (_solved("tan^-1(x) = 1", "7, tan(1)"), "arctan(x) = 1", ["differs", "none"]),
    # Two of the three values fit in the other reading.
    (
        _solved("e^2x = 5", "5/e^2, ln(5)/2, 0.5 ln(5)"),
        "e^(2·x) = 5",
        ["differs", "none", "none"],
    ),
    # One value fits in each reading: the usual order of the readings decides.
    (_solved("e^2x = 5", "ln(5)/2, 5/e^2"), "e^2·x = 5", ["differs", "none"]),
    (_solved("log(x) = 2", "100, e^2"), "ln(x) = 2", ["differs", "none"]),
    (_solved("1/2x = 3", "1/6, 6"), "(1/2)·x = 3", ["differs", "none"]),
    (_solved("x = 1/2a", "1/(2a), a/2", "x", "a"), "x = (1/2)·a", ["differs", "none"]),
]

#: What the page says of a text that it does not read because it has no one meaning, and of
#: two numbers of which it can compute one.
SAID = [
    (
        E,
        _pair("cot^{-1}(x)", "x"),
        "The first expression has cot^(-1) in it, which may mean the inverse function or 1/cot. "
        "Write it in another way: the functions that this page reads are listed below.",
    ),
    (
        N,
        _numbers("1", "cot^{-1}(1)"),
        "The second number has cot^(-1) in it, which may mean the inverse function or 1/cot. "
        "Write it in another way: the functions that this page reads are listed below.",
    ),
    (
        E,
        _pair("x2", "2x"),
        "The first expression has a number directly after another number, a letter or a bracket. "
        "Write the sign * or ^ between them.",
    ),
    (
        Q,
        _solved("x^2 - 5x + 6 = 0", "2 3"),
        "The value has a number directly after another number, a letter or a bracket. Write the "
        "sign * or ^ between them. Separate several values with commas.",
    ),
    (
        E,
        _pair("log3 x sin^-1 2x cos x/2x^2x", "x"),
        "The first expression can be read in too many ways for this page. Write brackets and the "
        "sign * in it.",
    ),
    (
        N,
        _numbers("1/0", "1"),
        "The page finds a value for the second number (1) and none for the first number.",
    ),
    (
        N,
        _numbers("2", "sqrt(-4)"),
        "The page finds a value for the first number (2) and none for the second number.",
    ),
]
