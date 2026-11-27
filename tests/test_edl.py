import pytest
from app.edl import EditDecisionList, Segment, Caption

def test_valid_edl():
    e = EditDecisionList(project_id="p1", segments=[Segment(source_start=0, source_end=5)],
                         captions=[Caption(start=0.5, end=2.0, text="שלום עולם")])
    assert e.expected_duration == 5.0

def test_reject_bad_segment():
    with pytest.raises(Exception):
        EditDecisionList(project_id="p1", segments=[Segment(source_start=5, source_end=2)])

def test_reject_bad_caption_range():
    with pytest.raises(Exception):
        EditDecisionList(project_id="p1", segments=[Segment(source_start=0, source_end=5)],
                         captions=[Caption(start=3, end=1, text="x")])
