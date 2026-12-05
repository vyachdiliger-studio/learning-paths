from fastapi.testclient import TestClient

from learning_paths.config import Settings
from learning_paths.main import create_app


def test_starts_up_and_answers_health(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")

        assert client.app.state.graph[430].name == "FastAPI"  # type: ignore[attr-defined]

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
