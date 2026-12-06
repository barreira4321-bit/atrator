"""Testes da camada L4 (state machine da ficha)."""
from unittest.mock import MagicMock, patch
import uuid

from app.layers.L4_state_machine import FichaStateMachine


def test_processar_atualiza_ficha() -> None:
    """Deve atualizar a ficha com slots extraídos."""
    mock_db = MagicMock()
    mock_ficha = MagicMock()
    mock_ficha.idade = None
    mock_ficha.bairro = None
    mock_ficha.uf = None
    mock_ficha.operadora_desejada = None
    mock_ficha.etapa = "INICIO"
    
    mock_db.query.return_value.filter.return_value.first.return_value = mock_ficha
    
    state_machine = FichaStateMachine(mock_db)
    session_id = uuid.uuid4()
    slots = {"idade": 35, "bairro": "Brooklin", "uf": "SP", "operadora": None}
    
    resultado = state_machine.processar(session_id, slots)
    
    assert mock_ficha.idade == 35
    assert mock_ficha.bairro == "Brooklin"
    assert mock_ficha.uf == "SP"
    assert resultado["proxima_pergunta"] == "Qual operadora você prefere?"


def test_ficha_completa_retorna_pronto_para_cotar() -> None:
    """Deve retornar etapa PRONTO_PARA_COTAR quando ficha está completa."""
    mock_db = MagicMock()
    mock_ficha = MagicMock()
    mock_ficha.idade = 35
    mock_ficha.bairro = "Brooklin"
    mock_ficha.uf = "SP"
    mock_ficha.operadora_desejada = "Unimed"
    mock_ficha.etapa = "INICIO"
    
    mock_db.query.return_value.filter.return_value.first.return_value = mock_ficha
    
    state_machine = FichaStateMachine(mock_db)
    session_id = uuid.uuid4()
    slots = {"idade": None, "bairro": None, "uf": None, "operadora": None}
    
    resultado = state_machine.processar(session_id, slots)
    
    assert mock_ficha.etapa == "PRONTO_PARA_COTAR"
    assert resultado["proxima_pergunta"] is None