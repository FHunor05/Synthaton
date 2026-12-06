import argparse
import os
import sys

# Allow running both via `python -m src.main` and `python src/main.py`
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.lexer import tokenize, LexerError
from src.parser import Parser, ParserError
from src.semantic import SemanticAnalyzer, SemanticError
from src.synthesizer import Synthesizer
from src.ast_printer import format_ast, export_dot


def play_wav(filepath: str) -> None:
    """Play a WAV file on Windows using the built-in winsound module."""
    try:
        import winsound
        print(f"Playing '{filepath}'...")
        winsound.PlaySound(filepath, winsound.SND_FILENAME)
    except ImportError:
        print("Audio playback via --play is only supported natively on Windows.")


def compile_file(
    source_path: str,
    show_ast: bool = False,
    dot_path: str | None = None,
    play: bool = False,
) -> str:
    with open(source_path, "r", encoding="utf-8") as f:
        source_code = f.read()

    # 1. Lexical analysis
    tokens = tokenize(source_code)

    # 2. Syntax analysis -> AST
    parser = Parser(tokens)
    ast = parser.parse()

    if show_ast:
        print("\n=== Abstract Syntax Tree (AST) ===")
        print(format_ast(ast))
        print("==================================\n")

    if dot_path:
        export_dot(ast, dot_path)
        print(f"AST exported to Graphviz DOT: '{dot_path}'")

    # 3. Semantic analysis
    analyzer = SemanticAnalyzer(ast)
    analyzer.analyze()

    # 4. Audio synthesis -> WAV output
    synth = Synthesizer(ast)
    out_file = synth.render()
    print(f"Compilation successful! Generated WAV: '{out_file}'")

    if play:
        play_wav(out_file)

    return out_file


def main() -> None:
    arg_parser = argparse.ArgumentParser(
        description="Synthaton - Custom Musical DSL Compiler & Synthesizer"
    )
    arg_parser.add_argument("source", help="Path to the .syn source file")
    arg_parser.add_argument("--ast", action="store_true", help="Print the AST to the console")
    arg_parser.add_argument("--dot", metavar="FILE", help="Export the AST to a Graphviz .dot file")
    arg_parser.add_argument("--play", action="store_true", help="Play the generated WAV file (Windows)")

    args = arg_parser.parse_args()

    try:
        compile_file(args.source, show_ast=args.ast, dot_path=args.dot, play=args.play)
    except FileNotFoundError:
        print(f"[IO Error] Source file not found: '{args.source}'", file=sys.stderr)
        sys.exit(1)
    except (LexerError, ParserError, SemanticError) as err:
        print(err, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()