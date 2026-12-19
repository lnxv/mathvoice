"""Tests for mathvoice. Run with: python -m unittest test_mathvoice.py"""

import unittest

from mathvoice import chunk, speak_math, to_script


class TestSpeakMath(unittest.TestCase):
    def check(self, latex, expected):
        self.assertEqual(speak_math(latex), expected)

    def test_powers(self):
        self.check(r"x^2 + y^2 = r^2", "x squared plus y squared equals r squared")
        self.check(r"x^3", "x cubed")
        self.check(r"x^{10}", "x to the 10th")
        self.check(r"A^{-1}", "A inverse")
        self.check(r"A^T", "A transpose")

    def test_simple_fractions(self):
        self.check(r"\frac{1}{2}", "one half")
        self.check(r"\frac{3}{4}", "three fourths")
        self.check(r"\frac{a}{b}", "a over b")
        self.check(r"\frac{a+b}{c}", "the fraction a plus b, over c")

    def test_quadratic_formula(self):
        self.check(
            r"x = \frac{-b \pm \sqrt{b^2-4ac}}{2a}",
            "x equals the fraction negative b plus or minus the square root of b squared minus 4 a c, over 2 a",
        )

    def test_calculus(self):
        self.check(r"\int_0^1 x^2 \, dx", "the integral from 0 to 1 of x squared d x")
        self.check(r"\lim_{x \to 0} \frac{\sin x}{x} = 1",
                   "the limit as x approaches 0 of the fraction sine of x, over x, equals 1")
        self.check(r"\sum_{i=1}^{n} i", "the sum from i equals 1 to n of i")

    def test_derivatives(self):
        self.check(r"\frac{dy}{dx}", "the derivative of y with respect to x")
        self.check(r"\frac{\partial u}{\partial t}", "the partial derivative of u with respect to t")
        self.check(r"\frac{\partial^2 u}{\partial x^2}", "the second partial derivative of u with respect to x")
        self.check(r"\frac{d}{dx} \sin x", "the derivative with respect to x of sine of x")

    def test_functions_and_grouping(self):
        self.check(r"f(x) = x^2", "f of x equals x squared")
        self.check(r"f'(x)", "f prime of x")
        self.check(r"g(x+1)", "g of the quantity x plus 1")
        self.check(r"2(x+3)", "2 times the quantity x plus 3")
        self.check(r"(a+b)^2", "the quantity a plus b, squared")

    def test_probability(self):
        self.check(r"\mathbb{E}[X_t]", "the expected value of X sub t")
        self.check(r"\mathbb{P}(A)", "the probability of A")

    def test_greek_and_roots(self):
        self.check(r"e^{i\pi} + 1 = 0", "e to the i pi, plus 1 equals 0")
        self.check(r"\sqrt[3]{8} = 2", "the cube root of 8 equals 2")
        self.check(r"|x - 3| < \epsilon", "the absolute value of x minus 3, is less than epsilon")

    def test_black_scholes(self):
        out = speak_math(r"\frac{\partial V}{\partial t} + \frac{1}{2}\sigma^2 S^2 \frac{\partial^2 V}{\partial S^2}")
        self.assertIn("one half sigma squared S squared", out)
        self.assertIn("second partial derivative of V with respect to S", out)

    def test_unknown_input_never_crashes(self):
        for junk in [r"\frac{", r"}}}", r"x^", r"\unknowncmd{x}", r"(((", ""]:
            speak_math(junk)  # should not raise


class TestDocuments(unittest.TestCase):
    def test_inline_and_display(self):
        script = to_script(r"The area is $\pi r^2$. Also $$E = mc^2$$")
        self.assertIn("The area is pi r squared.", script)
        self.assertIn("E equals m c squared", script)
        self.assertIn("<break", script)

    def test_no_breaks(self):
        self.assertNotIn("<break", to_script(r"$$x^2$$", breaks=False))

    def test_dollar_amounts_inside_text(self):
        # an escaped dollar sign is not math
        self.assertIn(r"\$5", to_script(r"It costs \$5 today."))

    def test_markdown_cleanup(self):
        self.assertEqual(to_script("# Title\n**bold** and `code`"), "Title.\nbold and code")

    def test_chunking(self):
        text = "\n\n".join(["word " * 200] * 10)
        pieces = chunk(text, limit=2500)
        self.assertTrue(all(len(p) <= 2500 for p in pieces))
        self.assertGreater(len(pieces), 1)


if __name__ == "__main__":
    unittest.main()
