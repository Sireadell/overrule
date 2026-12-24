"""The book reader and the checks that need no AI. Small made-up pages, no book files needed."""
import pytest
from lxml import etree

from scan import checks, extract


def xml(s):
    return etree.fromstring(s)


def chain(s):
    return checks.check_chain(checks.solution_rows(xml(s))[0])


def solve(s):
    return checks.check_solve(checks.solution_rows(xml(s))[0])


def read(monkeypatch, body):
    monkeypatch.setattr(extract, "files", lambda book: [("page.ptx", xml("<section>%s</section>" % body))])
    return extract.items("orcca")


# ---------- checks without AI ----------
def test_right_steps_pass_and_a_wrong_step_is_flagged():
    assert chain(r"<me>2+3 = 5 = 10-5</me>") == (2, [])
    n, bad = chain(r"<me>2+3 = 6</me>")
    assert n == 1 and len(bad) == 1


def test_a_rounded_decimal_is_not_a_mistake():
    n, bad = chain(r"<me>\frac{1000}{62.4\cdot 4} \approx 4.006</me>")
    assert n == 1 and not bad


def test_one_step_in_the_last_decimal_is_allowed():
    """Some books cut digits off instead of rounding, so we allow it. The price: this check alone does not flag the
    APEX 4.1 ft slip (4.006 is right). engine.check does, see the apex-plate sample."""
    slip = r"<me>\frac{1000}{62.4\cdot 4} = %s</me>"
    assert not chain(slip % "4.1")[1]
    assert chain(slip % "4.2")[1]


def test_equal_expressions_with_a_letter():
    assert chain(r"<me>(x+1)^2 = x^2+2x+1 = x(x+2)+1</me>")[1] == []
    assert chain(r"<me>(x+1)^2 = x^2+2x+1 = x^2+2x+2</me>")[1]


def test_solution_is_put_back_into_the_equation():
    good = r"<md><mrow>16x-2(3x-1) \amp = 7</mrow><mrow>x \amp = \frac{1}{2}</mrow></md>"
    assert solve(good)[0] == 1 and not solve(good)[1]
    assert solve(good.replace(r"\frac{1}{2}", r"\frac{2}{5}"))[1]


def table(point):
    row = "<row><cell><m>%s</m></cell><cell><m>%s</m></cell><cell><m>%s</m></cell></row>"
    return xml("<tabular>" + row % ("x", "y=-3x^2", r"\text{Point}") + row % ("-1", "-3", point) + row % ("1", "-3", "(1,-3)") + "</tabular>")


def test_known_orcca_point_is_flagged():
    assert checks.check_table(table("(-1,-3)"))[1] == []
    bad = checks.check_table(table("(-1,3)"))[1]
    assert [b["kind"] for b in bad] == ["point"]


# ---------- reader ----------
def test_keeps_shared_instructions_and_units(monkeypatch):
    got, seen, _ = read(monkeypatch, """<exercisegroup><introduction><p>Evaluate at <m>x=2</m>.</p></introduction>
      <exercise><statement><p>A tank holds <quantity><mag>5</mag><unit base="foot" exp="3"/></quantity> times <m>x</m>.</p></statement>
      <answer><p><m>10</m></p></answer></exercise></exercisegroup>""")
    assert seen == 1 and len(got) == 1
    assert got[0]["context"] == "Evaluate at $x=2$."
    assert "5 ft^3" in got[0]["question"] and got[0]["key"] == "$10$"


def test_keeps_earlier_parts(monkeypatch):
    got, _, _ = read(monkeypatch, """<exercise><introduction><p>Let <m>f(x)=x^2</m>.</p></introduction>
      <task><statement><p>Find <m>f(3)</m>.</p></statement><answer><p><m>9</m></p></answer></task>
      <task><statement><p>Double it.</p></statement><answer><p><m>18</m></p></answer></task></exercise>""")
    assert len(got) == 2
    assert "f(x)=x^2" in got[1]["context"] and "Find $f(3)$" in got[1]["context"]


@pytest.mark.parametrize("statement,answer,why", [
    ("<p>Find the area.</p><image/>", "<p><m>4</m></p>", "needs a figure or table"),
    ("<p>Sketch the curve <m>y=x</m>.</p>", "<p><m>4</m></p>", "asks for a drawing, a proof or an explanation"),
    ("<p>Use the previous exercise.</p>", "<p><m>4</m></p>", "points to another part of the book"),
    (r"<p>Find <m>\madeup{3}</m>.</p>", "<p><m>4</m></p>", "maths shorthand we do not translate"),
])
def test_leaves_out_and_counts(monkeypatch, statement, answer, why):
    got, _, left = read(monkeypatch, "<exercise><statement>%s</statement><answer>%s</answer></exercise>" % (statement, answer))
    assert got == [] and left[why] == 1


def test_typed_keys_are_read_as_text():
    keys = extract.typed('$a = Compute("3/4"); $b = Fraction(5,6); $c = $a + 1; $d = NumberWithUnits(4,"ft"); $e = 1; $e = 2;')
    assert keys == {"$a": "3/4", "$b": "5/6", "$c": None, "$d": "4 ft", "$e": None}


def test_changing_numbers_are_left_out():
    w = xml('<webwork><pg-code>$a = random(1,9,1);</pg-code><statement><p>x</p></statement></webwork>')
    with pytest.raises(extract.Skip):
        extract.webwork(w)
