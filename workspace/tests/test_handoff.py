"""Testes da camada L10 (handoff)."""
from unittest.mock import MagicMock
import uuid

from app.layers.L10_handoff import HandoffManager


def test_criar_handoff() -> None:
    """Deve criar handoff e retornar ID."""
    mock_db = MagicMock()
    mock_db.query.return_value.filter.return_value.first.return_value = None
    
    handoff_manager = HandoffManager(mock_db)
    session_id = uuid.uuid4()
    ficha_id = uuid.uuid4()
    
    resultado = handoff_manager.criar_handoff(
        session_id=session_id,
        ficha_id=ficha_id,
        motivo="teste",
    )
    
    assert "handoff_id" in resultado
    assert "mensagem_para_usuario" in resultado
    mock_db.add.assert_called_once()


def test_idempotencia_handoff() -> None:
    """Deve retornar handoff existente se já houver um pendente."""
    mock_db = MagicMock()
    mock_handoff_existente = MagicMock()
    mock_handoff_existente.id = uuid.uuid4()
    mock_db.query.return_value.filter.return_value.first.return_value = mock_handoff_existente
    
    handoff_manager = HandoffManager(mock_db)
    session_id = uuid.uuid4()
    ficha_id = uuid.uuid4()
    
    resultado = handoff_manager.criar_handoff(
        session_id=session_id,
        ficha_id=ficha_id,
        motivo="teste",
    )
    
    assert str(mock_handoff_existente.id) in resultado["handoff_id"]
    mock_db.add.assert_not_called()