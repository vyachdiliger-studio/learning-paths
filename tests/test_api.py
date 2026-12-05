"""The REST API end to end, with the LLM replaced by a fake."""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from learning_paths.api.deps import get_llm
from learning_paths.config import Settings
from learning_paths.llm.client import LLMAPIError, LLMError, LLMTimeoutError
from learning_paths.main import create_app

from .conftest import FakeLLM

RAG, LANGCHAIN, OPENAI_API, PYTHON, FASTAPI, LAMBDA, DOCKER, AWS = (
    1319,
    612,
    558,
    75,
    430,
    95,
    13,
    17,
)
RAG_GOAL = {"kind": "project", "text": "Build a RAG chatbot over our internal docs on AWS"}
RAG_REPLY = json.dumps(
    {
        "skills": [
            {"skill_id": skill_id, "required_level": level, "why": "needed"}
            for skill_id, level in [
                (RAG, 4),
                (LANGCHAIN, 3),
                (OPENAI_API, 3),
                (PYTHON, 4),
                (FASTAPI, 3),
                (LAMBDA, 2),
                (DOCKER, 3),
            ]
        ]
    }
)


@pytest.fixture
def llm() -> FakeLLM:
    return FakeLLM(RAG_REPLY)


@pytest.fixture
def client(settings: Settings, llm: FakeLLM) -> Iterator[TestClient]:
    app = create_app(settings)
    app.dependency_overrides[get_llm] = lambda: llm
    with TestClient(app) as client:
        yield client


def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json()


def ids(items: list[dict[str, Any]]) -> list[int]:
    return [item["id"] for item in items]


def step_ids(path: dict[str, Any]) -> list[int]:
    return [step["skill"]["id"] for step in path["steps"]]


@pytest.fixture
def user_id(client: TestClient) -> int:
    user = ok(client.post("/users", json={"name": "Ada"}), 201)
    ok(client.put(f"/users/{user['id']}/skills/{PYTHON}", json={"level": 3, "years": 2}))
    ok(client.put(f"/users/{user['id']}/skills/{DOCKER}", json={"level": 2, "years": 1}))
    return int(user["id"])


def test_the_whole_story(client: TestClient, user_id: int) -> None:
    base = f"/users/{user_id}"

    goal = ok(client.put(f"{base}/goal", json=RAG_GOAL))
    assert (goal["goal"]["source"], goal["goal"]["reason"]) == ("llm", None)
    assert ids(goal["path_diff"]["added"]) == [
        RAG,
        PYTHON,
        LANGCHAIN,
        OPENAI_API,
        FASTAPI,
        AWS,
        LAMBDA,
        DOCKER,
    ]

    gap = ok(client.get(f"{base}/gap"))["items"]
    assert {(i["skill"]["id"], i["kind"]) for i in gap} >= {
        (PYTHON, "below_level"),
        (RAG, "missing"),
    }

    path = ok(client.get(f"{base}/path"))
    assert step_ids(path) == [RAG, PYTHON, LANGCHAIN, OPENAI_API, FASTAPI, AWS, LAMBDA, DOCKER]
    aws = path["steps"][5]
    assert (aws["target_level"], aws["prerequisite_for"]["id"]) == (2, LAMBDA)

    edited = ok(client.delete(f"{base}/gap/skills/{OPENAI_API}"))
    assert ids(edited["path_diff"]["removed"]) == [OPENAI_API]
    assert edited["path_diff"]["added"] == edited["path_diff"]["reordered"] == []
    assert OPENAI_API not in [i["skill"]["id"] for i in edited["gap"]["items"]]

    done = ok(client.post(f"{base}/path/steps/{RAG}/complete"))
    assert done["completed"]["status"] == "done"
    assert done["next"]["skill"]["id"] == PYTHON
    ok(client.post(f"{base}/path/steps/{PYTHON}/complete"))
    assert ok(client.get(f"{base}/path/next"))["skill"]["id"] == LANGCHAIN

    profile = {s["skill"]["id"]: s["level"] for s in ok(client.get(base))["skills"]}
    assert profile[PYTHON] == 4  # raised to the step's target

    regoal = ok(client.put(f"{base}/goal", json=RAG_GOAL))
    assert ids(regoal["path_diff"]["kept_done"]) == [RAG, PYTHON]
    assert regoal["path_diff"]["added"] == regoal["path_diff"]["removed"] == []
    excluded = {r["skill"]["id"] for r in regoal["goal"]["requirements"] if r["excluded"]}
    assert excluded == {OPENAI_API}  # the gap edit survived re-mapping

    path = ok(client.get(f"{base}/path"))
    assert (path["done"], path["total"]) == (2, 7)
    assert [s["status"] for s in path["steps"][:2]] == ["done", "done"]


def test_raising_a_skill_removes_its_step(client: TestClient, user_id: int) -> None:
    ok(client.put(f"/users/{user_id}/goal", json=RAG_GOAL))

    change = ok(client.put(f"/users/{user_id}/skills/{DOCKER}", json={"level": 3, "years": 2}))

    assert ids(change["path_diff"]["removed"]) == [DOCKER]


def test_adding_a_skill_to_the_gap_adds_a_step(client: TestClient, user_id: int) -> None:
    ok(client.put(f"/users/{user_id}/goal", json=RAG_GOAL))

    change = ok(client.post(f"/users/{user_id}/gap/skills", json={"skill_id": 19}))

    assert ids(change["path_diff"]["added"]) == [19]
    assert change["gap"]["items"][-1]["skill"]["name"] == "Redis"


@pytest.mark.parametrize(
    ("error", "reason"), [(LLMTimeoutError(), "llm_timeout"), ("not json", "llm_invalid_json")]
)
def test_an_llm_failure_answers_from_the_fallback(
    client: TestClient, user_id: int, llm: FakeLLM, error: LLMError | str, reason: str
) -> None:
    llm.reply = error

    goal = ok(
        client.put(f"/users/{user_id}/goal", json={"kind": "role", "text": "DevOps engineer"})
    )

    assert (goal["goal"]["source"], goal["goal"]["reason"]) == ("fallback", reason)
    assert goal["goal"]["template_id"] == "devops"
    assert goal["path_diff"]["added"]


def test_a_template_goal_skips_the_llm(client: TestClient, user_id: int, llm: FakeLLM) -> None:
    body = {"kind": "role", "text": "Python backend", "template_id": "python-backend"}

    goal = ok(client.put(f"/users/{user_id}/goal", json=body))["goal"]

    assert (goal["source"], goal["template_id"]) == ("template", "python-backend")
    assert llm.prompts == []


def test_catalog_lists_skills_and_templates(client: TestClient) -> None:
    skills = ok(client.get("/skills"))
    assert len(skills) == 100
    assert next(s for s in skills if s["id"] == 177)["is_category"] is True
    assert "python-backend" in [t["id"] for t in ok(client.get("/templates"))]


@pytest.mark.parametrize(
    ("method", "url", "body", "status"),
    [
        ("get", "/users/999", None, 404),
        ("put", "/users/{u}/skills/99999", {"level": 3}, 404),
        ("put", "/users/{u}/skills/75", {"level": 6}, 422),
        ("delete", "/users/{u}/skills/19", None, 404),
        ("get", "/users/{u}/goal", None, 404),
        ("post", "/users/{u}/gap/skills", {"skill_id": 19}, 409),
        ("put", "/users/{u}/goal", {"kind": "role", "text": "x", "template_id": None}, 422),
        ("put", "/users/{u}/goal", {"kind": "role", "text": "abc", "template_id": "nope"}, 422),
        ("post", "/users/{u}/path/steps/19/complete", None, 404),
    ],
)
def test_bad_requests_get_clear_errors(
    client: TestClient, user_id: int, method: str, url: str, body: Any, status: int
) -> None:
    response = client.request(method.upper(), url.format(u=user_id), json=body)

    assert response.status_code == status, response.text


def test_a_category_cannot_be_added_to_the_gap(client: TestClient, user_id: int) -> None:
    ok(client.put(f"/users/{user_id}/goal", json=RAG_GOAL))

    response = client.post(f"/users/{user_id}/gap/skills", json={"skill_id": 177})

    assert response.status_code == 422
    assert "category" in response.json()["detail"]


def test_completing_twice_changes_nothing(client: TestClient, user_id: int) -> None:
    ok(client.put(f"/users/{user_id}/goal", json=RAG_GOAL))
    first = ok(client.post(f"/users/{user_id}/path/steps/{RAG}/complete"))

    again = ok(client.post(f"/users/{user_id}/path/steps/{RAG}/complete"))

    assert again["completed"] == first["completed"]
    assert all(not v for v in again["path_diff"].values())


def question(text: str = "How would you stream a large file through a RAG pipeline?") -> str:
    return json.dumps({"question": text})


def grade(verdict: str, feedback: str = "Names the retriever but not the chunking.") -> str:
    return json.dumps({"verdict": verdict, "feedback": feedback})


def start_check(client: TestClient, user_id: int, skill_id: int = RAG) -> dict[str, Any]:
    return ok(client.post(f"/users/{user_id}/path/steps/{skill_id}/check"), 201)


def answer(
    client: TestClient, user_id: int, check_id: int, text: str = "an answer", skill_id: int = RAG
) -> dict[str, Any]:
    url = f"/users/{user_id}/path/steps/{skill_id}/check/{check_id}/answer"
    return ok(client.post(url, json={"answer": text}))


def test_a_check_asks_then_a_weak_answer_keeps_the_step_open(
    client: TestClient, user_id: int, llm: FakeLLM
) -> None:
    ok(client.put(f"/users/{user_id}/goal", json=RAG_GOAL))
    llm.queue += [question(), grade("not_yet")]

    check = start_check(client, user_id)
    assert (check["source"], check["reason"], check["target_level"]) == ("llm", None, 4)
    assert "Skill: RAG" in llm.prompts[-1]

    result = answer(client, user_id, check["check_id"], "I would use AI.")
    assert (result["verdict"], result["source"]) == ("not_yet", "llm")
    assert result["feedback"] == "Names the retriever but not the chunking."
    assert result["completed"] is None
    assert "<answer>\nI would use AI.\n</answer>" in llm.prompts[-1]
    assert ok(client.get(f"/users/{user_id}/path/next"))["skill"]["id"] == RAG


def test_a_good_answer_completes_the_step_like_manual_completion(
    client: TestClient, user_id: int, llm: FakeLLM
) -> None:
    ok(client.put(f"/users/{user_id}/goal", json=RAG_GOAL))
    llm.queue += [question(), grade("not_yet"), grade("pass", "Covers chunking and retrieval.")]
    check = start_check(client, user_id)
    answer(client, user_id, check["check_id"], "weak")

    result = answer(client, user_id, check["check_id"], "a good one")

    assert (result["verdict"], result["feedback"]) == ("pass", "Covers chunking and retrieval.")
    assert result["completed"]["status"] == "done"
    assert result["completed"]["completed_via"] == "check"
    assert result["next"]["skill"]["id"] == PYTHON
    assert ids(result["path_diff"]["kept_done"]) == [RAG]
    profile = {s["skill"]["id"]: s["level"] for s in ok(client.get(f"/users/{user_id}"))["skills"]}
    assert profile[RAG] == 4


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (LLMTimeoutError(), "llm_timeout"),
        (LLMAPIError("status 500"), "llm_api_error"),
        ("not json", "llm_invalid_json"),
        (json.dumps({"question": "?"}), "llm_schema_mismatch"),
    ],
)
def test_a_failed_question_falls_back_to_the_generic_one(
    client: TestClient, user_id: int, llm: FakeLLM, reply: str | LLMError, reason: str
) -> None:
    ok(client.put(f"/users/{user_id}/goal", json=RAG_GOAL))
    llm.queue.append(reply)

    check = start_check(client, user_id)

    assert check["question"] == "Describe a task you solved with RAG and the approach you took."
    assert (check["source"], check["reason"]) == ("fallback", reason)


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (LLMTimeoutError(), "llm_timeout"),
        (LLMAPIError("status 500"), "llm_api_error"),
        ("not json", "llm_invalid_json"),
        (grade("maybe"), "llm_schema_mismatch"),
    ],
)
def test_a_failed_grade_gives_no_verdict_and_points_to_manual_completion(
    client: TestClient, user_id: int, llm: FakeLLM, reply: str | LLMError, reason: str
) -> None:
    ok(client.put(f"/users/{user_id}/goal", json=RAG_GOAL))
    llm.queue += [question(), reply]
    check = start_check(client, user_id)

    result = answer(client, user_id, check["check_id"])

    assert (result["verdict"], result["feedback"]) == (None, None)
    assert (result["source"], result["reason"]) == ("fallback", reason)
    assert f"/users/{user_id}/path/steps/{RAG}/complete" in result["message"]
    assert result["completed"] is None
    assert ok(client.get(f"/users/{user_id}/path/next"))["skill"]["id"] == RAG
    manual = ok(client.post(f"/users/{user_id}/path/steps/{RAG}/complete"))
    assert manual["completed"]["completed_via"] == "manual"


def test_check_errors(client: TestClient, user_id: int, llm: FakeLLM) -> None:
    base = f"/users/{user_id}/path/steps"
    assert client.post(f"{base}/{RAG}/check").status_code == 404  # no goal, no path yet
    ok(client.put(f"/users/{user_id}/goal", json=RAG_GOAL))
    llm.queue += [question(), question()]
    check = start_check(client, user_id)
    other = start_check(client, user_id, PYTHON)

    wrong_step = client.post(f"{base}/{RAG}/check/{other['check_id']}/answer", json={"answer": "x"})
    empty = client.post(f"{base}/{RAG}/check/{check['check_id']}/answer", json={"answer": ""})
    ok(client.post(f"{base}/{RAG}/complete"))
    after_done = client.post(f"{base}/{RAG}/check")

    assert (wrong_step.status_code, empty.status_code, after_done.status_code) == (404, 422, 409)
