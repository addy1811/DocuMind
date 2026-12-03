"""Plain fact lookups must go to the cheap model; real reasoning questions must not."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.router import classify  # noqa: E402

CH = [{"text": "x", "page": 1, "chunk_idx": 0, "distance": 0.2}]


def test_number_lookups_are_simple():
    for q in ["How much rain has to fall in an hour for it to be called a cloud burst?",
              "How many members can the national authority have?",
              "What sea temperature do cyclones need before they can start forming?"]:
        assert classify(q, CH) == "simple", q


def test_reasoning_questions_stay_complex():
    for q in ["Compare floods and earthquakes",
              "What is the difference between a flood and a flash flood?",
              "How does climate change adaptation differ from mitigation?",
              "Why can building embankments along a river end up making floods worse?",
              "Explain how cyclones form",
              "Summarize the preparedness chapter",
              "How much damage was caused and how many people were affected? Why?"]:
        assert classify(q, CH) == "complex", q