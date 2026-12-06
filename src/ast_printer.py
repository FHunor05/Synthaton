from typing import List, Tuple
from src.ast_nodes import (
    ASTNode,
    ProgramNode,
    PatternDefNode,
    TrackNode,
    RepeatNode,
    TransposeNode,
    TempoNode,
    PlayPatternNode,
    ChordNode,
    RestNode,
    NoteNode,
)


def _node_label(node: ASTNode) -> str:
    if isinstance(node, ProgramNode):
        return f"Program (tempo={node.tempo}, output='{node.output_file}')"
    if isinstance(node, PatternDefNode):
        return f"Pattern '{node.name}'"
    if isinstance(node, TrackNode):
        return f"Track '{node.name}' (wave={node.waveform}, env={node.envelope})"
    if isinstance(node, RepeatNode):
        return f"Repeat x{node.count}"
    if isinstance(node, TransposeNode):
        sign = "+" if node.semitones >= 0 else ""
        return f"Transpose {sign}{node.semitones}"
    if isinstance(node, TempoNode):
        return f"Tempo {node.bpm} BPM"
    if isinstance(node, PlayPatternNode):
        return f"Play '{node.pattern_name}'"
    if isinstance(node, NoteNode):
        dot = "." if node.dotted else ""
        vol = f", vol={node.volume}" if node.volume is not None else ""
        return f"Note {node.pitch}:{node.duration}{dot}{vol}"
    if isinstance(node, RestNode):
        dot = "." if node.dotted else ""
        return f"Rest:{node.duration}{dot}"
    if isinstance(node, ChordNode):
        dot = "." if node.dotted else ""
        vol = f", vol={node.volume}" if node.volume is not None else ""
        return f"Chord [{', '.join(node.pitches)}]:{node.duration}{dot}{vol}"
    return type(node).__name__


def _children(node: ASTNode) -> List[ASTNode]:
    if isinstance(node, ProgramNode):
        return list(node.patterns) + list(node.tracks)
    if isinstance(node, (PatternDefNode, TrackNode, RepeatNode, TransposeNode)):
        return list(node.body)
    return []


def format_ast(node: ASTNode, prefix: str = "", is_last: bool = True, is_root: bool = True) -> str:
    """Format the AST as a readable indented tree for CLI output."""
    lines: List[str] = []
    connector = "" if is_root else ("└── " if is_last else "├── ")
    lines.append(f"{prefix}{connector}{_node_label(node)}")

    kids = _children(node)
    child_prefix = "" if is_root else (prefix + ("    " if is_last else "│   "))
    for i, child in enumerate(kids):
        lines.append(format_ast(child, child_prefix, i == len(kids) - 1, is_root=False))
    return "\n".join(lines)


def export_dot(root: ProgramNode, filepath: str) -> None:
    """Export the AST to Graphviz DOT format for visualization."""
    nodes: List[Tuple[int, str]] = []
    edges: List[Tuple[int, int]] = []
    counter = 0

    def visit(node: ASTNode) -> int:
        nonlocal counter
        my_id = counter
        counter += 1
        label = _node_label(node).replace('"', '\\"')
        nodes.append((my_id, label))
        for child in _children(node):
            child_id = visit(child)
            edges.append((my_id, child_id))
        return my_id

    visit(root)

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("digraph SynthatonAST {\n")
        f.write('  node [shape=box, style="rounded,filled", fillcolor="#eef4ff", fontname="Consolas"];\n')
        for nid, label in nodes:
            f.write(f'  n{nid} [label="{label}"];\n')
        for src_id, dst_id in edges:
            f.write(f"  n{src_id} -> n{dst_id};\n")
        f.write("}\n")