"""Smoke test against the real LLM. Excluded by default; run with `uv run pytest -m live -s`."""

import os

import pytest

from learning_paths.categories import load_category_ids
from learning_paths.config import Settings
from learning_paths.goal_mapping import map_goal
from learning_paths.graph import SkillGraph
from learning_paths.llm.factory import make_llm
from learning_paths.models import CheckVerdict, GoalKind, Source
from learning_paths.step_check import ask_question, grade_answer
from learning_paths.templates import load_templates

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not os.environ.get("OPENROUTER_API_KEY"), reason="OPENROUTER_API_KEY not set"
    ),
]

GOALS = [
    (GoalKind.ROLE, "Become a Python backend developer building REST APIs with FastAPI"),
    (GoalKind.PROJECT, "Build a RAG chatbot over our internal docs and deploy it on AWS"),
]


@pytest.mark.parametrize(("kind", "text"), GOALS)
def test_real_llm_maps_the_goal_to_graph_skills(
    graph: SkillGraph, kind: GoalKind, text: str
) -> None:
    llm = make_llm(Settings(llm_provider="openrouter"))
    assert llm is not None

    categories = load_category_ids()
    mapping = map_goal(
        kind, text, graph=graph, categories=categories, templates=load_templates(), llm=llm
    )

    print(f"\n[{kind}] {text}\n  source={mapping.source} reason={mapping.reason}")
    for r in mapping.requirements:
        name = graph[r.skill_id].name
        print(f"  {r.skill_id:>5}  {name:<20} level {r.required_level}  {r.rationale}")
    assert mapping.source is Source.LLM, f"fell back: {mapping.reason}"
    assert mapping.requirements
    assert all(r.skill_id in graph for r in mapping.requirements)
    assert not any(r.skill_id in categories for r in mapping.requirements)


# The question for grading is fixed, so the good answer can really be good: the generated
# question differs from run to run.
GRADED_QUESTION = (
    "How would you count errors per hour in a 10 GB log file with Python, "
    "without loading the whole file into memory?"
)
GOOD_ANSWER = (
    "Open the file and iterate over it line by line: the file object is a lazy iterator, so only "
    "one line is in memory at a time. For each line containing ERROR, parse the timestamp with "
    "datetime.strptime (or slice the fixed-width prefix, which is faster), truncate it to the hour "
    "with replace(minute=0, second=0, microsecond=0), and increment a collections.Counter keyed "
    "by that hour. Open with an explicit encoding and errors='replace' so one bad byte doesn't "
    "stop the run. If it's too slow, split the file into byte ranges and count them in a "
    "multiprocessing pool, then sum the Counters."
)
WEAK_ANSWER = "I would use Python to read the file and count the errors, maybe with pandas."


def test_real_llm_asks_and_grades_a_python_step() -> None:
    llm = make_llm(Settings(llm_provider="openrouter"))
    assert llm is not None

    question = ask_question("Python", None, 3, llm)
    print(f"\n[question, Python level 3] source={question.source} reason={question.reason}")
    print(f"  {question.text}")
    assert question.source is Source.LLM, f"fell back: {question.reason}"

    print(f"\n[graded against] {GRADED_QUESTION}")
    verdicts = {}
    for label, answer in [("weak", WEAK_ANSWER), ("good", GOOD_ANSWER)]:
        grade = grade_answer("Python", 3, GRADED_QUESTION, answer, llm)
        print(f"  {label}: verdict={grade.verdict} source={grade.source} reason={grade.reason}")
        print(f"        {grade.feedback}")
        assert grade.source is Source.LLM, f"fell back: {grade.reason}"
        verdicts[label] = grade.verdict
    assert verdicts == {"weak": CheckVerdict.NOT_YET, "good": CheckVerdict.PASS}
