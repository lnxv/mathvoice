# mathvoice

**Make ElevenLabs read math out loud the way a teacher would.**

Text-to-speech is great at prose, but math notes are full of LaTeX like `\frac{\partial^2 V}{\partial S^2}`, and a voice model has to guess what those symbols mean. mathvoice converts LaTeX math into the words a person would actually say, then sends the script to the [ElevenLabs text-to-speech API](https://elevenlabs.io/docs/api-reference/text-to-speech).

| LaTeX | What mathvoice sends to the voice |
|---|---|
| `\frac{1}{2}x^2` | one half x squared |
| `x = \frac{-b \pm \sqrt{b^2-4ac}}{2a}` | x equals the fraction negative b plus or minus the square root of b squared minus 4 a c, over 2 a |
| `\int_0^1 x^2 \, dx` | the integral from 0 to 1 of x squared d x |
| `\lim_{x \to 0} \frac{\sin x}{x} = 1` | the limit as x approaches 0 of the fraction sine of x, over x, equals 1 |
| `\frac{\partial^2 u}{\partial x^2}` | the second partial derivative of u with respect to x |
| `\mathbb{E}[X_t]` | the expected value of X sub t |
| `(a+b)^2` | the quantity a plus b, squared |

## Why

I teach math to kids through my nonprofit, Path to Pi, and I do research on neural PDE solvers, so most of what I read and write is full of equations. I wanted to listen to my notes and papers, and I wanted a way to turn lessons into audio for students. Voice models handle the words fine; the math is the part that breaks. Spoken math has real rules (a fraction needs to be bracketed out loud with "the fraction ... over ...", `(a+b)^2` needs "the quantity", `dy/dx` is "the derivative of y with respect to x"), and that is what this project encodes.

## Usage

```bash
# see the spoken script without calling the API
python mathvoice.py example.md --dry-run

# make an MP3 (needs an ElevenLabs API key)
export ELEVENLABS_API_KEY=your_key_here
python mathvoice.py example.md -o example.mp3

# one-off expression
python mathvoice.py --say '$\int_0^1 x^2 \, dx$' --dry-run
```

Options: `--voice` (voice ID), `--model` (default `eleven_multilingual_v2`), `--no-breaks` (skip the short pauses inserted around display equations).

No dependencies beyond the Python standard library (3.9+).

## Example

Input: [`example.md`](example.md), a short page on the Black-Scholes equation. Spoken script:

```
The Black-Scholes equation.

The price V of S, t of an option on a stock with price S satisfies

the partial derivative of V with respect to t, plus one half sigma squared S squared the second partial derivative of V with respect to S, plus r S the partial derivative of V with respect to S, minus r V equals 0

where sigma is the volatility and r is the risk-free rate.

Geometric Brownian motion.

The stock follows d S sub t equals mu S sub t d t plus sigma S sub t d W sub t, so its expected value grows like the expected value of S sub t equals S sub 0 e to the mu t.

A classic.

The quadratic formula says x equals the fraction negative b plus or minus the square root of b squared minus 4 a c, over 2 a, and the sum from i equals 1 to n of i equals the fraction n times the quantity n plus 1, over 2.
```

## How it works

1. **Find the math.** A regex pulls out `$...$`, `$$...$$`, `\(...\)` and `\[...\]`.
2. **Tokenize and parse.** A small recursive-descent parser walks the LaTeX tokens and builds the spoken form. It knows about fractions (simple ones like 3/4 become "three fourths"), roots, powers (squared, cubed, inverse, transpose), sub/superscripts, sums, integrals and limits with bounds, derivatives and partial derivatives, function calls (`f(x)` is "f of x", but `2(x+3)` is "2 times the quantity x plus 3"), Greek letters, and expectation/probability.
3. **Clean up the text.** Markdown formatting is stripped and display equations get short `<break>` pauses so the listener can keep up.
4. **Narrate.** Long documents are split into chunks under the per-request limit. Each request passes `previous_text` / `next_text` so the voice keeps a natural flow across chunks, and the MP3 parts are written into one file.

## Tests

```bash
python -m unittest test_mathvoice.py
```

15 tests cover powers, fractions, calculus, derivatives, function calls vs. grouping, probability notation, the Black-Scholes PDE, document handling, chunking, and malformed input.

## Limitations / next steps

- The tests cover the math-to-speech conversion and chunking. The audio step calls the ElevenLabs API exactly as documented, but I have not run it end to end yet because it needs an API key.

- Matrices (`\begin{pmatrix}`) and multi-line `align` environments are not handled yet.
- Some notation is ambiguous out loud (is `f(x+1)` a function call or a product?). mathvoice treats `f, g, h, u, v, p, q, w, y` followed by `(` as functions.
- Next: an option to use ElevenLabs pronunciation dictionaries for symbols, and a side-by-side mode that reads the equation first and then explains it.

## Author

Arav Rawat · [github.com/lnxv](https://github.com/lnxv)

I built this with help from AI coding tools.
