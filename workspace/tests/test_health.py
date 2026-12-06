"""Testes da API básica do Atrator."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_retorna_ok() -> None:
    """O endpoint /health deve responder 200 com status ok."""
    resposta = client.get("/health")
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}