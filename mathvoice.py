"""
mathvoice: make ElevenLabs read math out loud the way a teacher would.

Text-to-speech voices are great at prose but stumble on math. Given
"$\\frac{1}{2}x^2$" they read the raw symbols, and given "x^2 + y^2"
they often say "x caret two". mathvoice turns LaTeX math into the words a
person would actually say ("one half x squared"), then sends the result to
the ElevenLabs text-to-speech API.

Usage:
    python mathvoice.py notes.md --dry-run          # print the spoken script
    python mathvoice.py notes.md -o notes.mp3       # make audio (needs API key)
    python mathvoice.py --say "$\\int_0^1 x^2 \\, dx$" --dry-run

Set ELEVENLABS_API_KEY in your environment before generating audio.
Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------

GREEK = {
    "alpha": "alpha", "beta": "beta", "gamma": "gamma", "delta": "delta",
    "epsilon": "epsilon", "varepsilon": "epsilon", "zeta": "zeta", "eta": "eta",
    "theta": "theta", "vartheta": "theta", "iota": "iota", "kappa": "kappa",
    "lambda": "lambda", "mu": "mu", "nu": "nu", "xi": "xi", "pi": "pi",
    "rho": "rho", "sigma": "sigma", "tau": "tau", "upsilon": "upsilon",
    "phi": "phi", "varphi": "phi", "chi": "chi", "psi": "psi", "omega": "omega",
    "Gamma": "capital gamma", "Delta": "capital delta", "Theta": "capital theta",
    "Lambda": "capital lambda", "Xi": "capital xi", "Pi": "capital pi",
    "Sigma": "capital sigma", "Phi": "capital phi", "Psi": "capital psi",
    "Omega": "capital omega",
}

SYMBOLS = {
    "+": "plus", "-": "minus", "=": "equals", "<": "is less than",
    ">": "is greater than", "/": "over", "!": "factorial", ",": ",",
    "cdot": "times", "times": "times", "div": "divided by", "pm": "plus or minus",
    "mp": "minus or plus", "le": "is less than or equal to",
    "leq": "is less than or equal to", "ge": "is greater than or equal to",
    "geq": "is greater than or equal to", "neq": "is not equal to",
    "ne": "is not equal to", "approx": "is approximately", "sim": "is distributed as",
    "equiv": "is equivalent to", "propto": "is proportional to",
    "infty": "infinity", "to": "goes to", "rightarrow": "goes to",
    "implies": "implies", "Rightarrow": "implies", "iff": "if and only if",
    "in": "in", "notin": "is not in", "subset": "is a subset of",
    "subseteq": "is a subset of", "cup": "union", "cap": "intersect",
    "forall": "for all", "exists": "there exists", "partial": "partial",
    "nabla": "the gradient of", "ldots": "and so on", "cdots": "and so on",
    "dots": "and so on", "circ": "composed with", "mid": "such that",
    "prime": "prime", "degree": "degrees", "emptyset": "the empty set",
}

FUNCTIONS = {
    "sin": "sine", "cos": "cosine", "tan": "tangent", "sec": "secant",
    "csc": "cosecant", "cot": "cotangent", "arcsin": "arc sine",
    "arccos": "arc cosine", "arctan": "arc tangent", "sinh": "hyperbolic sine",
    "cosh": "hyperbolic cosine", "tanh": "hyperbolic tangent", "log": "log",
    "ln": "natural log", "exp": "exp", "det": "the determinant",
    "max": "the max", "min": "the min", "sup": "the supremum", "inf": "the infimum",
}

BIG_OPERATORS = {
    "sum": "the sum", "prod": "the product", "int": "the integral",
    "iint": "the double integral", "oint": "the contour integral",
    "lim": "the limit", "bigcup": "the union", "bigcap": "the intersection",
}

BLACKBOARD = {
    "E": "the expected value of", "P": "the probability of", "R": "R",
    "N": "N", "Z": "Z", "Q": "Q", "C": "C", "V": "the variance of",
}

FUNCTION_LETTERS = set("fghFGHuvpqwy")

# Commands that only change spacing or sizing: drop them.
IGNORED = {
    "left", "right", "big", "Big", "bigg", "Bigg", ",", ";", ":", "!", "quad",
    "qquad", "displaystyle", "limits", "nolimits", " ",
}

# Font commands: read the argument as-is.
FONT_WRAPPERS = {"mathbf", "mathrm", "mathit", "boldsymbol", "mathcal", "mathbb", "operatorname", "mathsf"}

SMALL_NUMBERS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
DENOMINATORS = {
    2: ("half", "halves"), 3: ("third", "thirds"), 4: ("fourth", "fourths"),
    5: ("fifth", "fifths"), 6: ("sixth", "sixths"), 7: ("seventh", "sevenths"),
    8: ("eighth", "eighths"), 9: ("ninth", "ninths"), 10: ("tenth", "tenths"),
}
ORDINAL_SUFFIX = {1: "st", 2: "nd", 3: "rd"}


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        return f"{n}th"
    return f"{n}{ORDINAL_SUFFIX.get(n % 10, 'th')}"


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

TOKEN_RE = re.compile(
    r"\\[a-zA-Z]+"        # commands like \frac
    r"|\\."               # escaped single chars like \, or \{
    r"|\d+(?:\.\d+)?"     # numbers
    r"|[a-zA-Z]"          # single letters (variables)
    r"|\S"                # any other single symbol
)


def tokenize(latex: str) -> list[str]:
    return TOKEN_RE.findall(latex)


# ---------------------------------------------------------------------------
# Parser: LaTeX tokens -> spoken English
# ---------------------------------------------------------------------------

class MathReader:
    """Recursive-descent reader that turns LaTeX math tokens into speech."""

    def __init__(self, latex: str):
        self.tokens = tokenize(latex)
        self.pos = 0
        self.calling = False  # True right after f, g, f' ... so "(x)" reads "of x"

    # --- token helpers -----------------------------------------------------
    def peek(self, offset: int = 0) -> str | None:
        i = self.pos + offset
        return self.tokens[i] if i < len(self.tokens) else None

    def take(self) -> str | None:
        tok = self.peek()
        self.pos += 1
        return tok

    def raw_group(self) -> str:
        """Return the raw text of the next {...} group (for \\text etc.)."""
        if self.peek() != "{":
            return self.take() or ""
        self.take()
        depth, parts = 1, []
        while self.peek() is not None:
            tok = self.take()
            if tok == "{":
                depth += 1
            elif tok == "}":
                depth -= 1
                if depth == 0:
                    break
            parts.append(tok)
        text = ""
        for tok in parts:
            # keep spacing between words inside \text{...}
            text += (" " if text and tok[0].isalnum() and text[-1].isalnum() and len(tok) > 1 else "") + tok
        return text

    def group(self) -> str:
        """Read one argument: a {...} group or a single atom."""
        if self.peek() == "{":
            self.take()
            out = self.sequence(stop="}")
            self.take()  # consume "}"
            return out
        return self.atom(allow_postfix=False)

    # --- grammar -----------------------------------------------------------
    def read(self) -> str:
        return tidy(self.sequence(stop=None))

    def sequence(self, stop: str | None) -> str:
        words: list[str] = []
        while self.peek() is not None and self.peek() != stop:
            if stop is None and self.peek() == "}":  # stray brace
                self.take()
                continue
            start = self.pos
            prev = self.tokens[start - 1] if start > 0 else None
            self.calling = self.peek() == "(" and prev is not None and (prev in FUNCTION_LETTERS or prev == "'")
            piece = self.atom(first=not words)
            if piece:
                words.append(piece)
            if self.pos == start:  # safety: never loop forever
                self.take()
        return " ".join(words)

    def atom(self, allow_postfix: bool = True, first: bool = False) -> str:
        tok = self.take()
        if tok is None:
            return ""

        if tok.startswith("\\"):
            name = tok[1:]
            if name in IGNORED:
                return ""
            if name == "frac" or name in ("dfrac", "tfrac"):
                base = self.fraction()
            elif name == "sqrt":
                base = self.root()
            elif name in BIG_OPERATORS:
                return self.big_operator(name)
            elif name in FUNCTIONS:
                base = FUNCTIONS[name]
                base = self.postfix(base) if allow_postfix else base
                return f"{base} of"
            elif name in ("text", "textrm", "mbox"):
                base = self.raw_group()
            elif name == "mathbb" and self.peek(0) == "{" and self.peek(1) in BLACKBOARD and self.peek(2) == "}":
                self.take(); letter = self.take(); self.take()
                spoken = BLACKBOARD[letter]
                if spoken.endswith(" of") and self.peek() in ("[", "("):
                    closer = "]" if self.peek() == "[" else ")"
                    self.take()
                    inner = self.sequence(stop=closer)
                    self.take()
                    base = f"{spoken} {inner}"
                else:
                    base = spoken
            elif name in FONT_WRAPPERS:
                base = self.group()
            elif name in GREEK:
                base = GREEK[name]
            elif name == "partial":
                base = "partial"
            elif name in SYMBOLS:
                return SYMBOLS[name]
            elif name in ("{", "}"):
                base = ""
            elif name == "binom":
                n, k = self.group(), self.group()
                base = f"{n} choose {k}"
            elif name in ("hat", "bar", "tilde", "vec", "dot", "overline"):
                inner = self.group()
                accent = {"hat": "hat", "bar": "bar", "overline": "bar", "tilde": "tilde",
                          "vec": "vector", "dot": "dot"}[name]
                base = f"{inner} {accent}" if name != "vec" else f"vector {inner}"
            else:
                base = name  # unknown command: say its name
        elif tok == "(" or tok == "[":
            calling = self.calling
            prev = self.tokens[self.pos - 2] if self.pos >= 2 else None
            closer = ")" if tok == "(" else "]"
            inner = self.sequence(stop=closer)
            self.take()
            compound = any(w in inner.split() for w in ("plus", "minus", "times", "over", "or"))
            if not calling and prev is not None and prev.isalpha() and len(prev) == 1 and "," in inner:
                calling = True  # V(S, t): several arguments means a function
            if calling:
                base = f"of the quantity {inner}," if compound else f"of {inner}"
            elif compound:
                times = "times " if prev is not None and (prev[0].isalnum() or prev == ")") else ""
                base = f"{times}the quantity {inner},"
            else:
                base = inner
        elif tok == "|":
            inner = self.sequence(stop="|")
            self.take()
            base = f"the absolute value of {inner},"
        elif tok == "{":
            inner = self.sequence(stop="}")
            self.take()
            base = inner
        elif tok == "-" and first:
            return "negative"
        elif tok in SYMBOLS:
            return SYMBOLS[tok]
        elif tok == "'":
            base = "prime"
        else:
            base = tok  # number or variable

        return self.postfix(base) if allow_postfix else base

    def postfix(self, base: str) -> str:
        """Handle subscripts, superscripts and primes after an atom."""
        while self.peek() in ("_", "^", "'"):
            op = self.take()
            if op == "'":
                base += " prime"
            elif op == "_":
                base += f" sub {self.group()}"
            else:
                base += " " + self.power(self.group())
        return base

    @staticmethod
    def power(exp: str) -> str:
        exp = exp.strip()
        if exp == "2":
            return "squared"
        if exp == "3":
            return "cubed"
        if exp == "T":
            return "transpose"
        if exp in ("negative 1", "minus 1"):
            return "inverse"
        if exp in ("prime", "prime prime"):
            return exp
        if exp.isdigit():
            return f"to the {ordinal(int(exp))}"
        if len(exp.split()) == 1:
            return f"to the {exp}"
        if not any(w in exp.split() for w in ("plus", "minus", "times", "over", "equals")):
            return f"to the {exp},"
        return f"to the power of {exp},"

    def fraction(self) -> str:
        num, den = self.group().strip(), self.group().strip()
        derivative = self.derivative(num, den)
        if derivative:
            return derivative
        if num.isdigit() and den.isdigit() and int(den) in DENOMINATORS and 0 < int(num) <= 10:
            n = int(num)
            word = DENOMINATORS[int(den)][0 if n == 1 else 1]
            return f"{SMALL_NUMBERS[n]} {word}"
        if len(num.split()) == 1 and len(den.split()) == 1:
            return f"{num} over {den}"
        return f"the fraction {num}, over {den},"

    @staticmethod
    def derivative(num: str, den: str) -> str | None:
        """Read dy/dx and partial u / partial t as derivatives."""
        n, d = num.split(), den.split()
        if not n or not d or n[0] not in ("d", "partial") or n[0] != d[0]:
            return None
        kind = "partial derivative" if n[0] == "partial" else "derivative"
        order = ""
        if len(n) >= 2 and n[1] in ("squared", "cubed") or (len(n) >= 3 and n[1] == "to"):
            order = {"squared": "second ", "cubed": "third "}.get(n[1], "")
            n = [n[0]] + n[2:] if n[1] in ("squared", "cubed") else n
        var = " ".join(d[1:]).replace(" squared", "").replace(" cubed", "")
        if len(n) == 1:
            return f"the {order}{kind} with respect to {var} of"
        return f"the {order}{kind} of {' '.join(n[1:])} with respect to {var},"

    def root(self) -> str:
        index = None
        if self.peek() == "[":
            self.take()
            index = self.sequence(stop="]").strip()
            self.take()
        inner = self.group()
        name = {None: "square root", "2": "square root", "3": "cube root"}.get(
            index, f"{ordinal(int(index))} root" if index and index.isdigit() else f"{index} root"
        )
        return f"the {name} of {inner}" + ("," if len(inner.split()) > 1 else "")

    def big_operator(self, name: str) -> str:
        lower = upper = None
        while self.peek() in ("_", "^"):
            if self.take() == "_":
                lower = self.group()
            else:
                upper = self.group()
        spoken = BIG_OPERATORS[name]
        if name == "lim":
            if lower:
                lower = lower.replace("goes to", "approaches")
                return f"{spoken} as {lower} of"
            return f"{spoken} of"
        if lower and upper:
            return f"{spoken} from {lower} to {upper} of"
        if lower:
            return f"{spoken} over {lower} of"
        return f"{spoken} of"


def tidy(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+,", ",", text)
    text = re.sub(r",+", ",", text)
    text = re.sub(r",\s*$", "", text.strip())
    # "d x" at the end of an integral reads better as "d x" than "dx"; keep it.
    return text.strip()


def speak_math(latex: str) -> str:
    """Convert one LaTeX math expression into spoken English."""
    return MathReader(latex).read()


# ---------------------------------------------------------------------------
# Documents: find math inside Markdown / plain text
# ---------------------------------------------------------------------------

MATH_RE = re.compile(
    r"\$\$(?P<d1>.+?)\$\$"            # $$ display $$
    r"|\\\[(?P<d2>.+?)\\\]"          # \[ display \]
    r"|\\\((?P<i1>.+?)\\\)"          # \( inline \)
    r"|(?<![\\$])\$(?P<i2>[^$\n]+?)\$",  # $ inline $
    re.DOTALL,
)

BREAK = '<break time="0.4s" />'


def to_script(text: str, breaks: bool = True) -> str:
    """Turn a document with LaTeX math into a script ready for TTS."""

    def replace(m: re.Match) -> str:
        display = m.group("d1") is not None or m.group("d2") is not None
        latex = m.group("d1") or m.group("d2") or m.group("i1") or m.group("i2")
        spoken = speak_math(latex)
        if display and breaks:
            return f" {BREAK} {spoken}. {BREAK} "
        return spoken

    script = MATH_RE.sub(replace, text)
    script = strip_markdown(script)
    return re.sub(r"[ \t]+", " ", script).strip()


def strip_markdown(text: str) -> str:
    text = re.sub(r"^#{1,6}\s*(.+)$", r"\1.", text, flags=re.MULTILINE)  # headings
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)                          # bold
    text = re.sub(r"(?<!\w)\*(.+?)\*(?!\w)", r"\1", text)                 # italics
    text = re.sub(r"`([^`]+)`", r"\1", text)                              # code
    text = re.sub(r"^\s*[-*]\s+", "", text, flags=re.MULTILINE)           # bullets
    text = re.sub(r"\.\.+", ".", text)
    return text


def chunk(script: str, limit: int = 2500) -> list[str]:
    """Split a long script into pieces under the API's per-request limit."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", script) if p.strip()]
    chunks, current = [], ""
    for p in paragraphs:
        while len(p) > limit:  # very long paragraph: split on sentences
            cut = p.rfind(". ", 0, limit)
            cut = cut + 1 if cut > 0 else limit
            pieces = [p[:cut].strip(), p[cut:].strip()]
            if current:
                chunks.append(current)
                current = ""
            chunks.append(pieces[0])
            p = pieces[1]
        if len(current) + len(p) + 2 > limit and current:
            chunks.append(current)
            current = p
        else:
            current = f"{current}\n\n{p}" if current else p
    if current:
        chunks.append(current)
    return chunks


# ---------------------------------------------------------------------------
# ElevenLabs API
# ---------------------------------------------------------------------------

API_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
DEFAULT_VOICE = "21m00Tcm4TlvDq8ikWAM"  # "Rachel", one of the premade voices
DEFAULT_MODEL = "eleven_multilingual_v2"


def synthesize(text: str, api_key: str, voice_id: str = DEFAULT_VOICE,
               model_id: str = DEFAULT_MODEL, previous_text: str | None = None,
               next_text: str | None = None) -> bytes:
    """Call ElevenLabs text-to-speech and return MP3 bytes."""
    body = {"text": text, "model_id": model_id}
    if previous_text:
        body["previous_text"] = previous_text[-500:]
    if next_text:
        body["next_text"] = next_text[:500]
    req = urllib.request.Request(
        API_URL.format(voice_id=voice_id),
        data=json.dumps(body).encode(),
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        raise SystemExit(f"ElevenLabs API error {e.code}: {detail}") from None


def narrate(script: str, out_path: str, api_key: str, voice_id: str, model_id: str) -> None:
    pieces = chunk(script)
    with open(out_path, "wb") as f:
        for i, piece in enumerate(pieces):
            print(f"  generating part {i + 1}/{len(pieces)} ({len(piece)} chars)", file=sys.stderr)
            f.write(synthesize(
                piece, api_key, voice_id, model_id,
                previous_text=pieces[i - 1] if i > 0 else None,
                next_text=pieces[i + 1] if i + 1 < len(pieces) else None,
            ))
    print(f"saved {out_path}", file=sys.stderr)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Read math out loud with ElevenLabs.")
    p.add_argument("file", nargs="?", help="Markdown or text file with LaTeX math")
    p.add_argument("--say", help="convert this text instead of a file")
    p.add_argument("-o", "--out", default="out.mp3", help="output MP3 path")
    p.add_argument("--dry-run", action="store_true", help="print the spoken script, no API call")
    p.add_argument("--no-breaks", action="store_true", help="don't insert pauses around display math")
    p.add_argument("--voice", default=os.environ.get("ELEVENLABS_VOICE_ID", DEFAULT_VOICE))
    p.add_argument("--model", default=DEFAULT_MODEL)
    args = p.parse_args(argv)

    if args.say is not None:
        text = args.say
    elif args.file:
        with open(args.file, encoding="utf-8") as f:
            text = f.read()
    else:
        p.error("give a file or --say")

    script = to_script(text, breaks=not args.no_breaks)
    if args.dry_run:
        print(script)
        return

    api_key = os.environ.get("ELEVENLABS_API_KEY")
    if not api_key:
        raise SystemExit("Set ELEVENLABS_API_KEY first (or use --dry-run).")
    narrate(script, args.out, api_key, args.voice, args.model)


if __name__ == "__main__":
    main()
