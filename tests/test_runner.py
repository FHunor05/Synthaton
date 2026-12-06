import argparse
import glob
import os
import sys
import tempfile
import time
import wave

# Ensure project root is on sys.path when invoked as `python tests/test_runner.py`
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.lexer import tokenize, LexerError
from src.parser import Parser, ParserError
from src.semantic import SemanticAnalyzer, SemanticError
from src.synthesizer import Synthesizer


EXPECTED_INVALID_ERRORS = {
    "err_01.syn": LexerError,
    "err_02.syn": LexerError,
    "err_03.syn": LexerError,
    "err_04.syn": ParserError,
    "err_05.syn": ParserError,
    "err_06.syn": ParserError,
    "err_07.syn": ParserError,
    "err_08.syn": ParserError,
    "err_09.syn": ParserError,
    "err_10.syn": ParserError,
    "err_11.syn": SemanticError,
    "err_12.syn": SemanticError,
    "err_13.syn": SemanticError,
    "err_14.syn": SemanticError,
    "err_15.syn": SemanticError,
}


def run_valid_tests(fast_mode: bool = False) -> tuple[int, int]:
    valid_dir = os.path.join(PROJECT_ROOT, "tests", "valid")
    files = sorted(glob.glob(os.path.join(valid_dir, "*.syn")))
    passed = 0

    print("=== Running Valid Tests ===")
    if not files:
        print(f"  [WARN] No .syn files found in {valid_dir}")
        return 0, 0

    with tempfile.TemporaryDirectory() as tmpdir:
        for filepath in files:
            name = os.path.basename(filepath)
            start = time.perf_counter()
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    source = f.read()

                tokens = tokenize(source)
                ast = Parser(tokens).parse()
                SemanticAnalyzer(ast).analyze()

                if not fast_mode:
                    wav_out = os.path.join(tmpdir, f"{os.path.splitext(name)[0]}.wav")
                    Synthesizer(ast).render(wav_out)
                    with wave.open(wav_out, "rb") as wf:
                        frames = wf.getnframes()
                        rate = wf.getframerate()
                    if frames <= 0:
                        raise AssertionError("Generated WAV contains 0 audio frames.")
                    dur = frames / rate
                    detail = f"WAV ok ({dur:.1f}s)"
                else:
                    detail = "AST + semantic ok"

                elapsed = time.perf_counter() - start
                print(f"  [PASS] {name:<14} | {detail:<20} ({elapsed:.2f}s)")
                passed += 1
            except Exception as exc:
                print(f"  [FAIL] {name:<14} | Unexpected {type(exc).__name__}: {exc}")

    return passed, len(files)


def run_invalid_tests() -> tuple[int, int]:
    invalid_dir = os.path.join(PROJECT_ROOT, "tests", "invalid")
    files = sorted(glob.glob(os.path.join(invalid_dir, "*.syn")))
    passed = 0

    print("\n=== Running Invalid Tests ===")
    if not files:
        print(f"  [WARN] No .syn files found in {invalid_dir}")
        return 0, 0

    for filepath in files:
        name = os.path.basename(filepath)
        expected_cls = EXPECTED_INVALID_ERRORS.get(
            name, (LexerError, ParserError, SemanticError)
        )
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                source = f.read()

            tokens = tokenize(source)
            ast = Parser(tokens).parse()
            SemanticAnalyzer(ast).analyze()

            print(
                f"  [FAIL] {name:<14} | Expected {expected_cls.__name__}, "
                f"but compilation succeeded!"
            )
        except Exception as exc:
            if isinstance(exc, expected_cls):
                print(f"  [PASS] {name:<14} | Caught {type(exc).__name__}: {exc}")
                passed += 1
            else:
                print(
                    f"  [FAIL] {name:<14} | Expected {expected_cls.__name__}, "
                    f"got {type(exc).__name__}: {exc}"
                )

    return passed, len(files)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Synthaton v2.0 automated test suite."
    )
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Skip WAV synthesis on valid tests (validate lexer, parser, and semantics only).",
    )
    args = parser.parse_args()

    v_pass, v_total = run_valid_tests(fast_mode=args.fast)
    i_pass, i_total = run_invalid_tests()

    total_pass = v_pass + i_pass
    total_tests = v_total + i_total
    print(f"\n=== Test Summary: {total_pass}/{total_tests} passed ===")
    sys.exit(0 if total_tests > 0 and total_pass == total_tests else 1)


if __name__ == "__main__":
    main()