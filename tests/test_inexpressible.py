from fractions import Fraction

import music21 as m21
import pytest

import musicdiff
from musicdiff import DetailLevel, M21Utils
from musicdiff.annotation import AnnNote


def _xml(ticks, written_type=''):
    return f'''<score-partwise version="4.0">
  <part-list><score-part id="P1"><part-name>Test</part-name></score-part></part-list>
  <part id="P1"><measure number="1">
    <attributes><divisions>5040</divisions></attributes>
    <note><pitch><step>C</step><octave>4</octave></pitch>
      <duration>{ticks}</duration>{written_type}</note>
  </measure></part>
</score-partwise>'''


@pytest.mark.parametrize('detail', [DetailLevel.Default, DetailLevel.Default | DetailLevel.Voicing])
def test_missing_written_type(tmp_path, capsys, detail):
    a = tmp_path / 'a.musicxml'
    b = tmp_path / 'b.musicxml'
    a.write_text(_xml(1))
    assert musicdiff.diff(a, a, visualize_diffs=False, detail=detail) == 0

    # A different tick count alone is no evidence of a different printed head.
    b.write_text(_xml(2))
    assert musicdiff.diff(a, b, visualize_diffs=False, detail=detail) == 0
    b.write_text(_xml(1, '<type>quarter</type>'))
    assert musicdiff.diff(a, b, visualize_diffs=False, detail=detail, print_text_output=True) == 2
    output = capsys.readouterr().out
    assert '1/5040' in output and 'head=unknown' in output

    # When supplied, the written type wins even if the intended duration differs.
    a.write_text(_xml(5040, '<type>quarter</type>'))
    assert musicdiff.diff(a, b, visualize_diffs=False, detail=detail) == 0


@pytest.mark.parametrize('length', [Fraction(1, 5040), 128])
def test_no_inferred_flags(length):
    note = m21.note.Note(quarterLength=length)
    rest = m21.note.Rest(quarterLength=length)
    for detail in (DetailLevel.Default, DetailLevel.NotesAndRests):
        assert M21Utils.get_enhance_beamings([note, rest], detail) == [[], []]
    for event in (note, rest):
        annotation = AnnNote(event, 0., [], [], [])
        assert isinstance(annotation.note_head, (int, Fraction))
        assert 'head=unknown' in annotation.readable_str('head')
        assert 'inexpressible' in M21Utils.generalNote_to_string(event)
        assert M21Utils.generalNote_info(event)['noteHead'] == 'inexpressible'
        assert event.duration.type == 'inexpressible'
        assert event.duration.quarterLength == length


def test_explicit_beams_and_numeric_types():
    notes = [m21.note.Note(quarterLength=Fraction(1, 5040)) for _ in range(2)]
    notes[0].beams.append('start')
    notes[1].beams.append('stop')
    assert M21Utils.get_enhance_beamings(notes, DetailLevel.Default) == [['start'], ['stop']]
    assert M21Utils.get_enhance_beamings(notes, DetailLevel.NotesAndRests) == [[], []]
    assert M21Utils.get_type_nums(notes) == [-1.0, -1.0]
    assert M21Utils.get_type_num(m21.duration.Duration(0)) == 0
    assert M21Utils.get_type_num(m21.duration.Duration(2.5)) == 2
    assert M21Utils.get_type_num(m21.duration.Duration('2048th')) == 2048
    assert M21Utils.get_type_num(m21.duration.Duration('duplex-maxima')) == 1 / 16


def _unison(ticks):
    bar = m21.stream.Measure(number=1)
    for duration in ticks:
        voice = m21.stream.Voice()
        voice.insert(0, m21.note.Note('C4', quarterLength=Fraction(duration, 5040)))
        bar.insert(0, voice)
    return m21.stream.Score([m21.stream.Part([bar])])


@pytest.mark.parametrize('left, right, edits', [
    ([1, 2], [2, 1], 0),
    ([1, 5040], [5040, 1], 0),
    ([1, 5040], [5040, 10080], 2),
    ([1, 5040], [2520, 10080], 3),
    ([1, 5040, 5040], [5040, 10080, 20160], 4),
])
def test_unisons_ignore_voice_order(left, right, edits):
    for a in (left, left[::-1]):
        for b in (right, right[::-1]):
            assert musicdiff.diff(_unison(a), _unison(b), visualize_diffs=False) == edits
            assert musicdiff.diff(_unison(b), _unison(a), visualize_diffs=False) == edits


def test_unison_reserves_written_duration_despite_accidental():
    left = _unison([1, 5040])
    right = _unison([5040, 10080])
    quarter = right.recurse().notes[0]
    quarter.pitch.name = 'C#'
    quarter.pitch.accidental.displayStatus = True
    # One accidental and one head substitution.
    assert musicdiff.diff(left, right, visualize_diffs=False) == 3
    assert musicdiff.diff(right, left, visualize_diffs=False) == 3


def test_unison_keeps_identical_pitch_when_a_voice_is_missing(capsys):
    left = _unison([1, 1])
    right = _unison([1])
    first = left.recurse().notes[0]
    first.pitch.name = 'C#'
    first.pitch.accidental.displayStatus = True
    musicdiff.diff(left, right, visualize_diffs=False, print_text_output=True)
    output = capsys.readouterr().out
    assert 'sharp' in output and 'Note:accid' not in output
