"""The REST API end to end, with the LLM replaced by a fake."""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from learning_paths.api.deps import get_llm
from learning_paths.config import Settings
from learning_paths.llm.client import LLMError, LLMTimeoutError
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
