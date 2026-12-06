# Synthaton v2.0

**Synthaton** is a custom Domain-Specific Language (DSL), compiler frontend, and AST-walking audio synthesis interpreter written in **pure Python 3** with **zero external dependencies**. It parses human-readable musical scores (`.syn`) into a typed Abstract Syntax Tree (AST), performs context-sensitive semantic verification, and renders multi-track **44.1 kHz, 16-bit PCM `.wav`** audio directly from the AST using a custom Digital Signal Processing (DSP) engine.

---

## Table of Contents

1. [Features & Highlights](#features--highlights)
2. [Architecture & Compilation Pipeline](#architecture--compilation-pipeline)
3. [Language Specification & EBNF Grammar](#language-specification--ebnf-grammar)
4. [Quick Start & CLI Usage](#quick-start--cli-usage)
5. [DSP & Audio Synthesis Engine](#dsp--audio-synthesis-engine)
6. [Project Structure](#project-structure)
7. [Test Suite & Verification (25 Automated Tests)](#test-suite--verification-25-automated-tests)
8. [Showcase Compositions (`examples/`)](#showcase-compositions-examples)
9. [Engineering Challenges & Solutions](#engineering-challenges--solutions)

---

## Features & Highlights

* **Zero External Dependencies:** Built exclusively on the Python standard library (`re`, `math`, `wave`, `array`, `random`, `argparse`, `dataclasses`).
* **Hand-Written LL(1) Frontend:** Custom regex-based lexer with exact line/column error diagnostics and a single-lookahead recursive descent parser implementing a formal 18-rule EBNF grammar (`docs/grammar.ebnf`).
* **AST Inspection & Visualization:** Supports both console tree printing (`--ast`) and Graphviz DOT graph export (`--dot`).
* **Context-Sensitive Semantic Analysis:** Validates tempo bounds (`20–300 BPM`), volume bounds (`0–100`), pattern declarations, indirect cyclic pattern recursion (via DFS), and cumulative `transpose` MIDI pitch ranges (`C0`–`B8`).
* **Multi-Track AST-Walking Interpreter & DSP Backend:** Renders synchronized multi-track compositions supporting dynamic in-track tempo changes, nested `repeat` and `transpose` blocks, chords, dotted rhythms, band-limited bowed string synthesis (`wave: strings`), ADSR envelopes, low-pass filtering, and Schroeder concert-hall reverb.

---

## Architecture & Compilation Pipeline

Synthaton follows a classic 4-phase compiler/interpreter architecture with clean separation between frontend analysis and backend execution:

```text
  [.syn Source Code]
          │
          ▼
  ┌─────────────────────────┐
  │ 1. Lexical Analyzer     │  src/lexer.py      → Token stream (LexerError)
  └───────────┬─────────────┘
              ▼
  ┌─────────────────────────┐
  │ 2. LL(1) Parser         │  src/parser.py     → Typed AST (ParserError)
  └───────────┬─────────────┘  src/ast_nodes.py    (--ast / --dot visualization)
              ▼
  ┌─────────────────────────┐
  │ 3. Semantic Analyzer    │  src/semantic.py   → Validated AST (SemanticError)
  └───────────┬─────────────┘
              ▼
  ┌─────────────────────────┐
  │ 4. AST-Walking          │  src/synthesizer.py → Multi-track DSP synthesis
  │    Interpreter / DSP    │                       & 16-bit PCM .wav output
  └─────────────────────────┘
```

### Phase Breakdown

| Phase | Module | Role & Mechanism |
| :--- | :--- | :--- |
| **1. Lexical Analysis** | `src/lexer.py` | Scans source text via a prioritized `MASTER_REGEX`, skips whitespace and `//` single-line comments, tracks exact `(line, col)` positions, separates `NOTE` literals and `KEYWORDS` from `IDENT` tokens, and raises `LexerError` on illegal characters or unterminated strings. |
| **2. Syntactic Analysis** | `src/parser.py`, `src/ast_nodes.py` | Hand-written **LL(1) recursive descent parser** with 1-to-1 correspondence to `docs/grammar.ebnf`. Uses single-token lookahead (`peek()`) without backtracking to construct immutable `@dataclass` AST nodes. Raises `ParserError` with expected vs. actual token diagnostics. |
| **3. Semantic Analysis** | `src/semantic.py` | Enforces context-sensitive rules beyond CFG expressiveness: tempo range (`20–300 BPM`), volume range (`0–100`), duplicate/undefined pattern detection, **DFS cycle detection** for direct and indirect pattern recursion (`alpha → beta → alpha`), and cumulative pitch bounds (`C0`–`B8`) across nested `transpose` blocks. |
| **4. Interpretation & Synthesis** | `src/synthesizer.py` | **Tree-walking interpreter / audio backend.** Traverses the validated AST (`_render_items()`), maintains execution state (`state["bpm"]`, lexical `transpose_offset`), expands `repeat` loops and `play` pattern invocations, synthesizes waveforms/envelopes, mixes tracks, applies Schroeder reverb + soft limiting, and exports `.wav`. |

---

## Language Specification & EBNF Grammar

The formal language specification is defined in `docs/grammar.ebnf`. It satisfies all core formal-language structural categories:

* **Sequence:** Mandatory top-level ordering (`config_stmt*` → `pattern_def*` → `track_def+`) and ordered statement execution inside blocks.
* **Alternation (Choice):** Waveform selection (`sine | square | saw | triangle | strings | noise`), envelope selection (`organ | pluck | pad`), duration keywords, and 7 distinct `track_item` statement types.
* **Repetition:** Grammar-level repetition (`{ ... }`), multi-note chord lists (`[C4, E4, G4]`), and runtime `repeat N { ... }` blocks.
* **Optional Elements:** Optional global `tempo` (default `120`) and `output` path, optional `wave:` (default `sine`) and `env:` (default `organ`) track attributes, optional dotted duration modifier (`.`), and optional note/chord volume `(0–100)`.
* **Composite & Nested Structures:** Arbitrary nesting of `repeat` and `transpose` blocks inside `track` and `pattern` bodies.

### Core Syntax Example

```text
// Multi-track Synthaton example demonstrating patterns, chords, and nested blocks
tempo 120;
output "output/demo.wav";

pattern arpeggio {
    C4:eighth(85); E4:eighth(85); G4:eighth(90); C5:eighth(95);
}

track "Strings Lead" wave: strings env: organ {
    play arpeggio;
    transpose +12 {
        repeat 2 {
            play arpeggio;
        }
    }
    chord [C4, E4, G4, C5]:whole(100);
}

track "Bass Foundation" wave: saw env: pluck {
    C2:half(80); G2:half(80);
    repeat 2 {
        C2:quarter(82); G2:quarter(78);
    }
    chord [C2, G2, C3]:whole(90);
}
```

### Why the Grammar is LL(1)

* **Zero Left Recursion:** Iterative constructs are expressed using EBNF repetition (`{ ... }`) rather than left-recursive rules.
* **Disjoint `FIRST` Sets:** Every alternation branch begins with a unique lookahead token. For example, `parse_track_item()` deterministically dispatches across all 7 statement types (`REPEAT`, `TRANSPOSE`, `TEMPO`, `PLAY`, `CHORD`, `REST`, `NOTE`) using a single `peek()` call.

---

## Quick Start & CLI Usage

### Prerequisites

* **Python 3.10+** (no `pip install` required).
* *(Optional)* **Graphviz** (`dot`) if you want to render exported `.dot` AST files into PNG/SVG images.

### Running Synthaton

```bash
# Compile a .syn score to a .wav file
python src/main.py examples/tetris.syn

# Compile and immediately play the generated .wav file
python src/main.py examples/tetris.syn --play

# Print the console AST tree alongside compilation
python src/main.py tests/valid/test_09.syn --ast

# Export the AST to Graphviz DOT format
python src/main.py tests/valid/test_09.syn --dot docs/ast_imperial.dot
dot -Tpng docs/ast_imperial.dot -o docs/ast_imperial.png
```

---

## DSP & Audio Synthesis Engine

All audio generation in `src/synthesizer.py` is computed mathematically from scratch at `44,100 Hz`:

| Waveform | Character & Implementation | Low-Pass Cutoff |
| :--- | :--- | :--- |
| `sine` | Pure fundamental with subtle 2nd harmonic warmth (default) | None |
| `triangle` | Soft hollow tone suitable for woodwinds, piano, and mellow harmonies | `3800 Hz` |
| `square` | Classic 8-bit / chiptune lead sound | `1500 Hz` |
| `saw` | Rich harmonic spectrum suited for brass leads and synth bass | `2000 Hz` |
| `strings` | **Band-limited Helmholtz wavetable** shaped with acoustic violin/cello body formants (`~320 Hz`, `~980 Hz`, `~2400 Hz`) + **3-voice detuned ensemble** (`±5.5 cents`) | `4200 Hz` |
| `noise` | Deterministic PRNG white noise for snare, hi-hat, and timpani percussion | `3000 Hz` |

* **Envelopes (`env:`):** `organ` (clean sustain / bowed *détaché* on strings), `pluck` (exponential decay / *spiccato* on strings), and `pad` (cosine S-curve swell / *legato* strings).
* **Post-Processing:** Natural vibrato on sustained notes, per-track 1-pole IIR warmth low-pass filter, **Schroeder concert-hall reverb** (4 parallel comb filters + 2 cascaded all-pass diffusers), and `tanh` soft-clipping normalization to prevent digital clipping.

---

## Project Structure

```text
Synthaton/
├── README.md                        # Project documentation (v2.0)
├── docs/
│   └── grammar.ebnf                 # Formal EBNF specification (18 rules)
├── src/
│   ├── __init__.py
│   ├── main.py                      # CLI entry point (--ast, --dot, --play)
│   ├── lexer.py                     # Regex tokenizer + line/col diagnostics
│   ├── ast_nodes.py                 # Typed AST dataclass definitions
│   ├── parser.py                    # Hand-written LL(1) recursive descent parser
│   ├── ast_printer.py               # Console tree & Graphviz DOT exporter
│   ├── semantic.py                  # Semantic validator (ranges, DFS cycles, MIDI bounds)
│   └── synthesizer.py               # AST-walking interpreter & pure-Python DSP backend
├── tests/
│   ├── test_runner.py               # Automated test suite (--fast and full WAV modes)
│   ├── valid/                       # 10 valid end-to-end musical test cases
│   │   ├── test_01.syn ... test_10.syn
│   └── invalid/                     # 15 negative test cases (Lexical, Syntax, Semantic)
│       ├── err_01.syn  ... err_15.syn
├── examples/                        # Full-length sheet-music showcase compositions
│   ├── tetris.syn
│   ├── One_winged_angel_FF7.syn
│   ├── let_the_battle_begin_FF7.syn
│   ├── toxic.syn
│   └── strings_test.syn
└── output/                          # Generated .wav audio outputs
```

---

## Test Suite & Verification (25 Automated Tests)

The automated test runner (`tests/test_runner.py`) validates **10 valid multi-track compositions** and **15 invalid inputs** covering all three error layers (3 lexical, 7 syntactic, 5 semantic).

```bash
# Fast validation (lexer + parser + semantic analysis across all 25 tests, <1s)
python tests/test_runner.py --fast

# Full end-to-end validation (includes rendering and verifying all valid .wav files)
python tests/test_runner.py
```

### Valid Test Cases (`tests/valid/`)

| Test File | Composition / Coverage Focus | Key Language Features Exercised | Expected Result | Actual Result |
| :--- | :--- | :--- | :--- | :--- |
| `test_01.syn` | *Game of Thrones* Theme | Multi-track strings/cello, patterns, dotted rhythms, chords | Valid AST & non-empty `.wav` | `PASS` |
| `test_02.syn` | Complex Multi-Track Score #2 | Nested `repeat`, patterns, multi-track sync, envelopes | Valid AST & non-empty `.wav` | `PASS` |
| `test_03.syn` | Complex Multi-Track Score #3 | Multi-waveform mixing, volume dynamics, chords | Valid AST & non-empty `.wav` | `PASS` |
| `test_04.syn` | Lady Gaga – *Bad Romance* (42 bars, Gm) | 5 synchronized tracks, `transpose ±12/-24`, syncopated patterns | Valid AST & `test_04_bad_romance.wav` | `PASS` |
| `test_05.syn` | Toby Fox – *MEGALOVANIA* Full (73 bars, Dm) | 4 tracks, 16th-note runs, block chords, dynamic build-ups | Valid AST & `megalovania_full.wav` | `PASS` |
| `test_06.syn` | Beethoven – *Moonlight Sonata, 3rd Mvt* (C#m) | Fast 168 BPM 16th-note arpeggios, sforzando chords, LH ostinato | Valid AST & `test_06_moonlight_3rd.wav` | `PASS` |
| `test_07.syn` | Complex Multi-Track Score #7 | Tempo changes, pattern reuse, multi-track harmonization | Valid AST & non-empty `.wav` | `PASS` |
| `test_08.syn` | Complex Multi-Track Score #8 | Bowed strings, nested `repeat`/`transpose`, accidentals | Valid AST & non-empty `.wav` | `PASS` |
| `test_09.syn` | John Williams – *The Imperial March* (Gm) | Full A+B1+B2 theme, dotted martial rhythms, `noise` snare | Valid AST & `test_09_imperial_march.wav` | `PASS` |
| `test_10.syn` | John Williams – *Duel of the Fates* (A–H, Am) | 4-voice sheet transcription, mid-track `tempo 65 → 130`, `strings`, `transpose -12` | Valid AST & `test_10_duel_of_fates.wav` | `PASS` |

### Invalid Test Cases (`tests/invalid/`)

| Test File | Error Layer | Injected Fault | Expected Error | Actual Result |
| :--- | :--- | :--- | :--- | :--- |
| `err_01.syn` | Lexical | Illegal character `@` inside track body | `LexerError` | `PASS` |
| `err_02.syn` | Lexical | Unterminated string literal in `output` path | `LexerError` | `PASS` |
| `err_03.syn` | Lexical | Invalid `#` comment syntax instead of `//` | `LexerError` | `PASS` |
| `err_04.syn` | Syntactic | Missing semicolon `;` after note statement | `ParserError` | `PASS` |
| `err_05.syn` | Syntactic | Unknown waveform identifier (`wave: flute`) | `ParserError` | `PASS` |
| `err_06.syn` | Syntactic | Program missing mandatory `track` block | `ParserError` | `PASS` |
| `err_07.syn` | Syntactic | Unclosed nested `repeat` block (missing `}`) | `ParserError` | `PASS` |
| `err_08.syn` | Syntactic | Empty chord pitch list (`chord []:half`) | `ParserError` | `PASS` |
| `err_09.syn` | Syntactic | Invalid duration keyword (`C4:third`) | `ParserError` | `PASS` |
| `err_10.syn` | Syntactic | Global `tempo` declared after `track` (sequence violation) | `ParserError` | `PASS` |
| `err_11.syn` | Semantic | In-track `tempo 450` outside `[20, 300]` BPM | `SemanticError` | `PASS` |
| `err_12.syn` | Semantic | `play nonexistent_motif` referencing undefined pattern | `SemanticError` | `PASS` |
| `err_13.syn` | Semantic | Indirect cyclic pattern recursion (`alpha → beta → alpha`) | `SemanticError` | `PASS` |
| `err_14.syn` | Semantic | Note volume `(150)` exceeding `[0, 100]` | `SemanticError` | `PASS` |
| `err_15.syn` | Semantic | `transpose +24` pushing `G7` above `B8` upper bound | `SemanticError` | `PASS` |

---

## Showcase Compositions (`examples/`)

In addition to the test suite, the `examples/` directory includes full-length transcriptions demonstrating the expressiveness of Synthaton:

* **`examples/tetris.syn`** — *Korobeiniki* (Tetris Theme A) with classic chiptune harmony and a Level-Up tempo jump (`144 → 172 BPM`).
* **`examples/One_winged_angel_FF7.syn`** — Complete 7-page, 123-bar transcription of Nobuo Uematsu's *One-Winged Angel*, featuring `4/4`, `7/8`, and `6/8` meter changes and `Em ↔ Dm` modulations.
* **`examples/let_the_battle_begin_FF7.syn`** — Complete 3-page transcription of *Let the Battles Begin!* at `178 BPM` (`Fm ↔ Cm`).
* **`examples/toxic.syn`** — Full 6-page, 114-bar pop arrangement of *Toxic* (`144 BPM`, C minor) with high `8va` string hooks and syncopated bass.
* **`examples/strings_test.syn`** — Short acoustic test showcasing the band-limited `wave: strings` ensemble engine.

---

## Engineering Challenges & Solutions

1. **Token Ambiguity (`NOTE` vs. `IDENT` & `KEYWORDS`):**
   * *Challenge:* Musical pitches like `A4`, `Bb3`, or `C#5` look syntactically similar to pattern identifiers.
   * *Solution:* Ordered `NOTE` ahead of `IDENT` in `MASTER_REGEX` with strict pitch/accidental/octave matching (`[A-G][#b]?[0-8]\b`), and resolved reserved words via a `KEYWORDS` lookup table.
2. **Preventing Infinite Pattern Recursion:**
   * *Challenge:* Patterns can invoke other patterns via `play`, which could cause stack overflows during audio synthesis if cyclic (`A → B → A`).
   * *Solution:* Implemented a 3-color Depth-First Search (DFS) cycle detector in `src/semantic.py` before synthesis ever runs, reporting the exact recursion path.
3. **Cumulative Transposition Bounds:**
   * *Challenge:* Individual notes may be valid in isolation, but nested `transpose` blocks (or transposed `play` calls) can push pitches outside the playable `C0`–`B8` MIDI range.
   * *Solution:* Propagated the cumulative `transpose_offset` recursively during semantic analysis, rejecting out-of-range pitches at compile time rather than crashing at synthesis time.
4. **Clean Bowed String Emulation in Pure Python:**
   * *Challenge:* Raw sawtooth waves introduce harsh digital aliasing and sound overly synthetic for orchestral scores.
   * *Solution:* Built a cached, band-limited Helmholtz wavetable generator shaped with violin/cello acoustic body formants, combined with 3-voice ensemble detuning and all-pass Schroeder reverb — achieving warm orchestral output with zero external libraries.