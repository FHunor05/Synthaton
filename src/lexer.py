import re
from dataclasses import dataclass
from typing import List


class LexerError(Exception):
    def __init__(self, message: str, line: int, col: int):
        super().__init__(f"[Lexical Error] Line {line}, Col {col}: {message}")
        self.line = line
        self.col = col


@dataclass
class Token:
    type: str
    value: str
    line: int
    col: int

    def __repr__(self) -> str:
        return f"Token({self.type}, {self.value!r}, {self.line}:{self.col})"


KEYWORDS = {
    "tempo": "TEMPO",
    "output": "OUTPUT",
    "pattern": "PATTERN",
    "track": "TRACK",
    "wave": "WAVE",
    "env": "ENV",
    "sine": "WAVEFORM",
    "square": "WAVEFORM",
    "saw": "WAVEFORM",
    "triangle": "WAVEFORM",
    "noise": "WAVEFORM",
    "organ": "ENVELOPE",
    "pluck": "ENVELOPE",
    "pad": "ENVELOPE",
    "repeat": "REPEAT",
    "transpose": "TRANSPOSE",
    "play": "PLAY",
    "chord": "CHORD",
    "rest": "REST",
    "whole": "DURATION",
    "half": "DURATION",
    "quarter": "DURATION",
    "eighth": "DURATION",
    "sixteenth": "DURATION",
    "strings": "WAVEFORM",
}

TOKEN_SPECIFICATION = [
    ("COMMENT",   r"//[^\n]*"),
    ("NEWLINE",   r"\n"),
    ("SKIP",      r"[ \t\r]+"),
    ("STRING",    r'"[^"\n]*"'),
    ("NOTE",      r"\b[A-Ga-g][#b]?[0-8]\b"),
    ("INTEGER",   r"\b\d+\b"),
    ("IDENT",     r"\b[A-Za-z_][A-Za-z0-9_]*\b"),
    ("LBRACE",    r"\{"),
    ("RBRACE",    r"\}"),
    ("LBRACKET",  r"\["),
    ("RBRACKET",  r"\]"),
    ("LPAREN",    r"\("),
    ("RPAREN",    r"\)"),
    ("COLON",     r":"),
    ("SEMICOLON", r";"),
    ("COMMA",     r","),
    ("DOT",       r"\."),
    ("PLUS",      r"\+"),
    ("MINUS",     r"-"),
    ("MISMATCH",  r"."),
]

MASTER_REGEX = re.compile(
    "|".join(f"(?P<{name}>{pattern})" for name, pattern in TOKEN_SPECIFICATION)
)


def tokenize(code: str) -> List[Token]:
    """Tokenize Synthaton source code into a list of Tokens with line/column tracking."""
    tokens: List[Token] = []
    line = 1
    line_start = 0

    for match in MASTER_REGEX.finditer(code):
        kind = match.lastgroup
        value = match.group()
        col = match.start() - line_start + 1

        if kind == "NEWLINE":
            line += 1
            line_start = match.end()
        elif kind in ("SKIP", "COMMENT"):
            continue
        elif kind == "STRING":
            tokens.append(Token("STRING", value[1:-1], line, col))
        elif kind == "NOTE":
            normalized = value[0].upper() + value[1:]
            tokens.append(Token("NOTE", normalized, line, col))
        elif kind == "IDENT":
            token_type = KEYWORDS.get(value, "IDENT")
            tokens.append(Token(token_type, value, line, col))
        elif kind == "MISMATCH":
            raise LexerError(f"Unexpected character: {value!r}", line, col)
        else:
            tokens.append(Token(kind, value, line, col))

    tokens.append(Token("EOF", "", line, len(code) - line_start + 1))
    return tokens