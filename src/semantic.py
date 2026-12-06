from typing import Dict, List, Set
from src.ast_nodes import (
    ProgramNode,
    PatternDefNode,
    RepeatNode,
    TransposeNode,
    TempoNode,
    PlayPatternNode,
    ChordNode,
    NoteNode,
    TrackItem,
)

NOTE_SEMITONES = {
    "C": 0, "C#": 1, "Db": 1,
    "D": 2, "D#": 3, "Eb": 3,
    "E": 4,
    "F": 5, "F#": 6, "Gb": 6,
    "G": 7, "G#": 8, "Ab": 8,
    "A": 9, "A#": 10, "Bb": 10,
    "B": 11,
}


def pitch_to_midi(pitch: str) -> int:
    """Convert pitch string (e.g., 'C4', 'A#3') to MIDI note number."""
    note_part = pitch[:-1]
    octave = int(pitch[-1])
    return (octave + 1) * 12 + NOTE_SEMITONES[note_part]


class SemanticError(Exception):
    def __init__(self, message: str, line: int, col: int):
        super().__init__(f"[Semantic Error] Line {line}, Col {col}: {message}")
        self.line = line
        self.col = col


class SemanticAnalyzer:
    """Validates semantic constraints on the Synthaton AST before synthesis."""

    MIN_TEMPO = 20
    MAX_TEMPO = 300
    MIN_VOLUME = 0
    MAX_VOLUME = 100
    MIN_MIDI = 12   # C0
    MAX_MIDI = 119  # B8

    def __init__(self, program: ProgramNode):
        self.program = program
        self.patterns: Dict[str, PatternDefNode] = {}

    def analyze(self) -> None:
        self._check_global_config()
        self._register_patterns()
        self._check_pattern_cycles()
        for pattern in self.program.patterns:
            self._check_block(pattern.body, transpose_offset=0)
        for track in self.program.tracks:
            self._check_block(track.body, transpose_offset=0)

    def _check_global_config(self) -> None:
        if not (self.MIN_TEMPO <= self.program.tempo <= self.MAX_TEMPO):
            raise SemanticError(
                f"Tempo {self.program.tempo} BPM is out of valid range ({self.MIN_TEMPO}-{self.MAX_TEMPO}).",
                self.program.line,
                self.program.col,
            )
        if not self.program.output_file.strip():
            raise SemanticError(
                "Output filename cannot be empty.",
                self.program.line,
                self.program.col,
            )

    def _register_patterns(self) -> None:
        for pattern in self.program.patterns:
            if pattern.name in self.patterns:
                raise SemanticError(
                    f"Duplicate pattern definition: '{pattern.name}'.",
                    pattern.line,
                    pattern.col,
                )
            self.patterns[pattern.name] = pattern

    def _check_block(self, items: List[TrackItem], transpose_offset: int) -> None:
        for item in items:
            if isinstance(item, RepeatNode):
                if item.count <= 0:
                    raise SemanticError(
                        f"Repeat count must be greater than 0, got {item.count}.",
                        item.line,
                        item.col,
                    )
                self._check_block(item.body, transpose_offset)
            elif isinstance(item, TransposeNode):
                self._check_block(item.body, transpose_offset + item.semitones)
            elif isinstance(item, TempoNode):
                if not (self.MIN_TEMPO <= item.bpm <= self.MAX_TEMPO):
                    raise SemanticError(
                        f"In-track tempo {item.bpm} BPM is out of valid range ({self.MIN_TEMPO}-{self.MAX_TEMPO}).",
                        item.line,
                        item.col,
                    )
            elif isinstance(item, PlayPatternNode):
                if item.pattern_name not in self.patterns:
                    raise SemanticError(
                        f"Undefined pattern referenced: '{item.pattern_name}'.",
                        item.line,
                        item.col,
                    )
                # Re-validate pattern contents under the current transposition context
                if transpose_offset != 0:
                    self._check_block(self.patterns[item.pattern_name].body, transpose_offset)
            elif isinstance(item, NoteNode):
                self._check_volume(item.volume, item.line, item.col)
                self._check_pitch_range(item.pitch, transpose_offset, item.line, item.col)
            elif isinstance(item, ChordNode):
                self._check_volume(item.volume, item.line, item.col)
                for pitch in item.pitches:
                    self._check_pitch_range(pitch, transpose_offset, item.line, item.col)

    def _check_volume(self, volume: int | None, line: int, col: int) -> None:
        if volume is not None and not (self.MIN_VOLUME <= volume <= self.MAX_VOLUME):
            raise SemanticError(
                f"Volume {volume} is out of valid range ({self.MIN_VOLUME}-{self.MAX_VOLUME}).",
                line,
                col,
            )

    def _check_pitch_range(self, pitch: str, transpose_offset: int, line: int, col: int) -> None:
        midi = pitch_to_midi(pitch) + transpose_offset
        if not (self.MIN_MIDI <= midi <= self.MAX_MIDI):
            raise SemanticError(
                f"Transposed note '{pitch}' (offset {transpose_offset:+d}) falls outside valid range C0-B8.",
                line,
                col,
            )

    def _check_pattern_cycles(self) -> None:
        """Detect direct or indirect cyclic pattern invocations using DFS."""
        visiting: Set[str] = set()
        visited: Set[str] = set()

        def dfs(name: str, call_line: int, call_col: int) -> None:
            if name in visiting:
                raise SemanticError(
                    f"Cyclic pattern reference detected involving '{name}'.",
                    call_line,
                    call_col,
                )
            if name in visited or name not in self.patterns:
                return
            visiting.add(name)
            for ref_name, line, col in self._collect_pattern_calls(self.patterns[name].body):
                dfs(ref_name, line, col)
            visiting.remove(name)
            visited.add(name)

        for name, pat in self.patterns.items():
            dfs(name, pat.line, pat.col)

    def _collect_pattern_calls(self, items: List[TrackItem]) -> List[tuple]:
        calls = []
        for item in items:
            if isinstance(item, PlayPatternNode):
                calls.append((item.pattern_name, item.line, item.col))
            elif isinstance(item, (RepeatNode, TransposeNode)):
                calls.extend(self._collect_pattern_calls(item.body))
        return calls