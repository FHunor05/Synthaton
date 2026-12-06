from dataclasses import dataclass, field
from typing import List, Optional, Union


@dataclass
class ASTNode:
    line: int
    col: int


@dataclass
class NoteNode(ASTNode):
    pitch: str               # e.g., "C4", "F#4", "Bb3"
    duration: str            # e.g., "quarter", "half"
    dotted: bool = False
    volume: Optional[int] = None


@dataclass
class RestNode(ASTNode):
    duration: str
    dotted: bool = False


@dataclass
class ChordNode(ASTNode):
    pitches: List[str]
    duration: str
    dotted: bool = False
    volume: Optional[int] = None


@dataclass
class PlayPatternNode(ASTNode):
    pattern_name: str


@dataclass
class TempoNode(ASTNode):
    bpm: int


@dataclass
class RepeatNode(ASTNode):
    count: int
    body: List["TrackItem"]


@dataclass
class TransposeNode(ASTNode):
    semitones: int
    body: List["TrackItem"]


TrackItem = Union[
    NoteNode,
    RestNode,
    ChordNode,
    PlayPatternNode,
    TempoNode,
    RepeatNode,
    TransposeNode,
]


@dataclass
class PatternDefNode(ASTNode):
    name: str
    body: List[TrackItem]


@dataclass
class TrackNode(ASTNode):
    name: str
    waveform: str            # default: "sine"
    envelope: str            # default: "organ"
    body: List[TrackItem]


@dataclass
class ProgramNode(ASTNode):
    tempo: int = 120
    output_file: str = "output/output.wav"
    patterns: List[PatternDefNode] = field(default_factory=list)
    tracks: List[TrackNode] = field(default_factory=list)