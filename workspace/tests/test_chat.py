"""Smoke test do /chat (requer a stack completa: app importável + DB up).

Rode com o ambiente de dev no ar (docker compose up postgres redis).
"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").status_code == 200


def test_chat_primeira_mensagem():
    """Reproduz exatamente o payload que dava 500 na screenshot."""
    r = client.post("/chat", json={
        "mensagem": "Tenho 35 anos e moro no Brooklin, quero cotar um plano",
        "usuario_id": "user123",
    })
    assert r.status_code == 200, r.text  # r.text mostra o traceback se DEBUG=True
    body = r.json()
    assert body["session_id"]
    assert isinstance(body["resposta"], str) and body["resposta"]
    assert body["ficha_atualizada"]["idade"] == 35


def test_chat_sem_intencao_no_slots():
    """Mensagem ambígua: o extractor pode não devolver 'intenção' — não pode 500."""
    r = client.post("/chat", json={
        "mensagem": "hm, deixa eu pensar",
        "usuario_id": "user-teste-ambigo",
    })
    assert r.status_code == 200, r.text
