"""Does a printed answer mean the same as ours? No keys and no network needed."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.answers import D, E, U, compare, compare_ours  # noqa: E402


def P(*vals):
    """'name::value@unit' for each part."""
    out = []
    for v in vals:
        name, _, rest = v.rpartition("::")
        value, _, unit = rest.partition("@")
        out.append({"name": name, "value": value, "unit": unit})
    return out


CASES = [
("4.1 ft",P("1000/(62.4*4)@ft"),D),("4.01",P("1000/(62.4*4)@ft"),E),("4.1",P("4.01@ft"),D),("4.01 ft",P("4.0064"),E),
("$44.75\\sqrt{3}\\approx 75.78$ ft lb",P("175*sqrt(3)/4@ft lb"),D),("$43.75\\sqrt{3}\\approx 75.78$ ft lb",P("175*sqrt(3)/4@ft lb"),E),
("$\\sin(y) + \\cos(x) = 4$",P("Eq(sin(y)+cos(x),2)"),D),("$\\sin(y) + \\cos(x) = 2$",P("Eq(sin(y),2-cos(x))"),E),
("converges to $5/3$",P("4/3"),D),("converges to $4/3$",P("4/3"),E),("$13.58$ ft lb",P("200*sin(10*pi/180)/3@ft lb"),D),
("$2\\pi\\int_0^1 x\\sqrt{1+4x^2}\\, dx = \\pi/6(5\\sqrt{5}-1)$",P("pi/6*(5*sqrt(5)-1)"),E),
("area = $\\pi/(5n)$",P("pi/(4*n)"),D),("$\\divv \\vec F = 1+2y$ $\\curl\\vec F = 3$",P("div F::1+2*y","curl F::0"),D),
("$\\divv \\vec F = 2y-\\sin(z)$ $\\curl\\vec F = \\vec 0$",P("div F::2*y-sin(z)","curl F::(0,0,0)"),U),
("$\\la4,-4 \\ra$",P("(4,-4)"),E),("Both the line integral and double integral have value of $0$ .",P("0"),E),
("$\\oint_0^{2\\pi} \\big(10-4\\cos^2t-\\sin^2t\\big)\\sqrt{\\cos^2t+6\\sin^2t}\\, dt \\approx 74.986$",P("integrate((10-4*cos(t)**2-sin(t)**2)*sqrt(4*sin(t)**2+cos(t)**2),(t,0,2*pi))"),D),
("$\\displaystyle (y-3)e^y = -e^{-x} - \\frac{1}{3}e^{-3x} + C$",P("Eq((y-1)*exp(y),-exp(-x)-exp(-3*x)/3+C)"),D),
("$\\displaystyle (y-1)e^y = -e^{-x} - \\frac{1}{3}e^{-3x} + C$",P("Eq((y-1)*exp(y),-exp(-x)-exp(-3*x)/3+C)"),E),
("$y = \\displaystyle -\\frac{1}{2x} + Cx$",P("y::-1/(2*x)+C*x"),E),("$\\sinh^{-1} x +C=\\ln\\big(x+\\sqrt{x^2+1}\\big)+C$",P("log(x+sqrt(x**2+1))+C"),E),
("$y^2+2xe^x - 2e^x = 4$",P("Eq(y**2+2*x*exp(x)-2*exp(x),2)"),D),("$y^2+2xe^x - 2e^x = 2$",P("y::-sqrt(2+2*exp(x)-2*x*exp(x))"),U),
("$\\frac{1}{2}y^2 - \\ln(3+x^2) = 8$",P("y::-sqrt(16+2*log(1+x**2))"),D),
("$1, 1, 2, 3, 5$",P("(1,1,2,3,5)"),E),("x = 2 or x = -3",P("{2,-3}"),E),("x=2, x=-4",P("{2,-3}"),D),("$x = \\pm 2$",P("{-2,2}"),E),
("$36",P("34@dollars"),D),("$34",P("40*(1-15/100)"),E),("70 cm^2",P("35@cm^2"),D),("35 cm^2",P("35@cm^2"),E),("3x^2 - 4x",P("3*x**2-4"),D),
("50%",P("1/2"),E),("30^\\circ",P("pi/6"),E),("48 in",P("4@ft"),E),("48",P("4@ft"),U),("$a_n = (-1)^{n+1}\\frac{3}{2^{n-1}}$",P("a_n::3*(-1/2)**(n-1)"),E),
("$(2,5]$",P("Interval(2,5,True,False)"),E),("$2 < x \\le 5$",P("Interval(2,5,True,False)"),E),("$[2,5]$",P("Interval(2,5,True,False)"),D),
("approx. 577,000 J",P("577224@J"),E),("$x^4/2-x^2+2x-3/2$",P("x**4/2-x**2+2*x-3/2"),E),("$18x^2+42x-119$",P("18*x**2+42*x-117"),D),
("2x\\mathbf{i}+3\\mathbf{j}",P("(2*x,3)"),E),("$11/6$ . (One parametrization for $C$ is $\\vec r(t) = \\langle 3t,t\\rangle$ on $1\\leq t\\leq 1$ .)",P("11/6"),E),
("x^2/2",P("x**2/2+C"),U),("1/2x",P("1/(2*x)"),E),("DNE",P("DNE"),E),("diverges",P("converges"),D),("2 sin x cos x",P("sin(2*x)"),E),("4",P("7/2"),U),
("$y = \\displaystyle 120 - 3.69858e^{-\\frac{1}{4}t} + 43.69858e^{-0.0390169 t}$",P("y::60-3.69858*exp(-t/4)+43.69858*exp(-0.0390169*t)"),D),("(3, 4)",P("(3,5)"),D),("0.33",P("1/3"),E),("ln|x|+C",P("log(x)+C"),E),
    # units: a bare number is only excused when a real change of unit would explain it
    ("78", P("546@miles"), D), ("5 ft", P("4@ft"), D), ("70", P("35@cm^2"), D), ("0.0035", P("35@cm^2"), U),
]


@pytest.mark.parametrize("text,parts,want", CASES)
def test_compare(text, parts, want):
    assert compare(text, parts) == want


def test_many_right_answers_never_gives_different():
    assert compare("(3, 4)", P("(3,5)"), unique=False) == U


def test_solver_against_solver():
    assert compare_ours(P("sqrt(8)"), P("2*sqrt(2)")) == E
    assert compare_ours(P("7"), P("8")) == D
    assert compare_ours(P("y::asin(2-cos(x))"), P("y::asin(2-cos(x))")) == E


def test_unreadable_text_is_unknown():
    for t in ("", "see figure", "?!", "$\\frac{1}{$", "x" * 5000):
        assert compare(t, P("4")) == U


@pytest.mark.parametrize("text, parts, want", [
    ("5000", P("5@thousand dollars"), U), ("7", P("5"), D),  # a scale word is never read as a different amount
    ("25 students", P("25@students"), E), ("24 students", P("25@students"), D), ("25 students", P("25"), U), ("2 weeks", P("14@days"), E),
    ("$\\{x \\mid x > 2\\}$", P("Interval(2, oo, True, True)"), E), ("$\\{x \\mid x > 3\\}$", P("Interval(2, oo, True, True)"), D),
    ("{x: x < 2}", P("Interval(-oo, 2, True, True)"), U),
    ("$x^2 + C$", P("x**2 + C"), E), ("$x^3$", P("x**2 + C"), D),
])
def test_version_4_reading(text, parts, want):
    assert compare(text, parts) == want
