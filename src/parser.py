from typing import List, Optional, Tuple
from src.lexer import Token
from src.ast_nodes import (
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
    TrackItem,
)


class ParserError(Exception):
    def __init__(self, message: str, line: int, col: int):
        super().__init__(f"[Syntax Error] Line {line}, Col {col}: {message}")
        self.line = line
        self.col = col


class Parser:
    """Hand-written LL(1) recursive descent parser for Synthaton v2.0."""

    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> Token:
        return self.tokens[self.pos]

    def advance(self) -> Token:
        tok = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return tok

    def expect(self, token_type: str, expected_desc: Optional[str] = None) -> Token:
        tok = self.peek()
        if tok.type != token_type:
            desc = expected_desc or token_type
            raise ParserError(
                f"Expected {desc}, got '{tok.value or tok.type}'.",
                tok.line,
                tok.col,
            )
        return self.advance()

    # program = { config_stmt } , { pattern_def } , track_def , { track_def } ;
    def parse(self) -> ProgramNode:
        start_tok = self.peek()
        tempo = 120
        output_file = "output/output.wav"
        patterns: List[PatternDefNode] = []
        tracks: List[TrackNode] = []

        # 1. Optional global configuration statements
        while self.peek().type in ("TEMPO", "OUTPUT"):
            if self.peek().type == "TEMPO":
                tempo = self.parse_tempo_stmt().bpm
            else:
                output_file = self.parse_output_stmt()

        # 2. Optional pattern definitions
        while self.peek().type == "PATTERN":
            patterns.append(self.parse_pattern_def())

        # 3. Track definitions (at least one required)
        if self.peek().type != "TRACK":
            tok = self.peek()
            raise ParserError(
                "Program must contain at least one 'track' definition.",
                tok.line,
                tok.col,
            )

        while self.peek().type == "TRACK":
            tracks.append(self.parse_track_def())

        self.expect("EOF", "end of file")
        return ProgramNode(
            line=start_tok.line,
            col=start_tok.col,
            tempo=tempo,
            output_file=output_file,
            patterns=patterns,
            tracks=tracks,
        )

    # tempo_stmt = "tempo" , INTEGER , ";" ;
    def parse_tempo_stmt(self) -> TempoNode:
        start = self.expect("TEMPO", "'tempo'")
        val_tok = self.expect("INTEGER", "integer BPM value")
        self.expect("SEMICOLON", "';'")
        return TempoNode(line=start.line, col=start.col, bpm=int(val_tok.value))

    # output_stmt = "output" , STRING , ";" ;
    def parse_output_stmt(self) -> str:
        self.expect("OUTPUT", "'output'")
        str_tok = self.expect("STRING", "output filename string")
        self.expect("SEMICOLON", "';'")
        return str_tok.value

    # pattern_def = "pattern" , IDENT , "{" , { track_item } , "}" ;
    def parse_pattern_def(self) -> PatternDefNode:
        start = self.expect("PATTERN", "'pattern'")
        name_tok = self.expect("IDENT", "pattern identifier")
        self.expect("LBRACE", "'{'")
        body = self.parse_track_body()
        self.expect("RBRACE", "'}'")
        return PatternDefNode(line=start.line, col=start.col, name=name_tok.value, body=body)

    # track_def = "track" , STRING , [ "wave" , ":" , waveform ] , [ "env" , ":" , envelope ] , "{" , { track_item } , "}" ;
    def parse_track_def(self) -> TrackNode:
        start = self.expect("TRACK", "'track'")
        name_tok = self.expect("STRING", "track name string")

        waveform = "sine"
        if self.peek().type == "WAVE":
            self.advance()
            self.expect("COLON", "':'")
            wf_tok = self.expect("WAVEFORM", "waveform (sine/square/saw/triangle/strings/noise)")
            waveform = wf_tok.value

        envelope = "organ"
        if self.peek().type == "ENV":
            self.advance()
            self.expect("COLON", "':'")
            env_tok = self.expect("ENVELOPE", "envelope (organ/pluck/pad)")
            envelope = env_tok.value

        self.expect("LBRACE", "'{'")
        body = self.parse_track_body()
        self.expect("RBRACE", "'}'")
        return TrackNode(
            line=start.line,
            col=start.col,
            name=name_tok.value,
            waveform=waveform,
            envelope=envelope,
            body=body,
        )

    def parse_track_body(self) -> List[TrackItem]:
        items: List[TrackItem] = []
        while self.peek().type not in ("RBRACE", "EOF"):
            items.append(self.parse_track_item())
        return items

    # track_item = repeat_block | transpose_block | tempo_stmt | play_stmt | chord_stmt | rest_stmt | note_stmt ;
    def parse_track_item(self) -> TrackItem:
        tok = self.peek()
        if tok.type == "REPEAT":
            return self.parse_repeat_block()
        elif tok.type == "TRANSPOSE":
            return self.parse_transpose_block()
        elif tok.type == "TEMPO":
            return self.parse_tempo_stmt()
        elif tok.type == "PLAY":
            return self.parse_play_stmt()
        elif tok.type == "CHORD":
            return self.parse_chord_stmt()
        elif tok.type == "REST":
            return self.parse_rest_stmt()
        elif tok.type == "NOTE":
            return self.parse_note_stmt()
        else:
            raise ParserError(
                f"Unexpected token inside block: '{tok.value}' ({tok.type}).",
                tok.line,
                tok.col,
            )

    # repeat_block = "repeat" , INTEGER , "{" , { track_item } , "}" ;
    def parse_repeat_block(self) -> RepeatNode:
        start = self.expect("REPEAT", "'repeat'")
        count_tok = self.expect("INTEGER", "repeat count integer")
        self.expect("LBRACE", "'{'")
        body = self.parse_track_body()
        self.expect("RBRACE", "'}'")
        return RepeatNode(line=start.line, col=start.col, count=int(count_tok.value), body=body)

    # transpose_block = "transpose" , [ "+" | "-" ] , INTEGER , "{" , { track_item } , "}" ;
    def parse_transpose_block(self) -> TransposeNode:
        start = self.expect("TRANSPOSE", "'transpose'")
        sign = 1
        if self.peek().type == "PLUS":
            self.advance()
        elif self.peek().type == "MINUS":
            self.advance()
            sign = -1
        val_tok = self.expect("INTEGER", "semitone offset integer")
        self.expect("LBRACE", "'{'")
        body = self.parse_track_body()
        self.expect("RBRACE", "'}'")
        return TransposeNode(
            line=start.line,
            col=start.col,
            semitones=sign * int(val_tok.value),
            body=body,
        )

    # play_stmt = "play" , IDENT , ";" ;
    def parse_play_stmt(self) -> PlayPatternNode:
        start = self.expect("PLAY", "'play'")
        name_tok = self.expect("IDENT", "pattern name")
        self.expect("SEMICOLON", "';'")
        return PlayPatternNode(line=start.line, col=start.col, pattern_name=name_tok.value)

    # note_stmt = NOTE , ":" , duration_expr , [ volume ] , ";" ;
    def parse_note_stmt(self) -> NoteNode:
        note_tok = self.expect("NOTE", "musical note (e.g. C4)")
        self.expect("COLON", "':'")
        duration, dotted = self.parse_duration_expr()
        volume = self.parse_optional_volume()
        self.expect("SEMICOLON", "';'")
        return NoteNode(
            line=note_tok.line,
            col=note_tok.col,
            pitch=note_tok.value,
            duration=duration,
            dotted=dotted,
            volume=volume,
        )

    # rest_stmt = "rest" , ":" , duration_expr , ";" ;
    def parse_rest_stmt(self) -> RestNode:
        start = self.expect("REST", "'rest'")
        self.expect("COLON", "':'")
        duration, dotted = self.parse_duration_expr()
        self.expect("SEMICOLON", "';'")
        return RestNode(line=start.line, col=start.col, duration=duration, dotted=dotted)

    # chord_stmt = "chord" , "[" , NOTE , { "," , NOTE } , "]" , ":" , duration_expr , [ volume ] , ";" ;
    def parse_chord_stmt(self) -> ChordNode:
        start = self.expect("CHORD", "'chord'")
        self.expect("LBRACKET", "'['")
        pitches = [self.expect("NOTE", "note inside chord").value]
        while self.peek().type == "COMMA":
            self.advance()
            pitches.append(self.expect("NOTE", "note after comma").value)
        self.expect("RBRACKET", "']'")
        self.expect("COLON", "':'")
        duration, dotted = self.parse_duration_expr()
        volume = self.parse_optional_volume()
        self.expect("SEMICOLON", "';'")
        return ChordNode(
            line=start.line,
            col=start.col,
            pitches=pitches,
            duration=duration,
            dotted=dotted,
            volume=volume,
        )

    # duration_expr = duration , [ "." ] ;
    def parse_duration_expr(self) -> Tuple[str, bool]:
        dur_tok = self.expect("DURATION", "duration (whole/half/quarter/eighth/sixteenth)")
        dotted = False
        if self.peek().type == "DOT":
            self.advance()
            dotted = True
        return dur_tok.value, dotted

    # volume = "(" , INTEGER , ")" ;
    def parse_optional_volume(self) -> Optional[int]:
        if self.peek().type == "LPAREN":
            self.advance()
            vol_tok = self.expect("INTEGER", "volume level (0-100)")
            self.expect("RPAREN", "')'")
            return int(vol_tok.value)
        return None