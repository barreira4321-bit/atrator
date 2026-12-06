"""Testes da camada L5 (SQL Grounding)."""
from unittest.mock import MagicMock, patch

from app.layers.L5_sql_grounding import SQLGrounding


def test_buscar_preco_usa_bind_parameters() -> None:
    """Deve usar parâmetros bind, não interpolação."""
    with patch("app.layers.L5_sql_grounding.sqlite3.connect") as mock_connect:
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.execute.return_value = mock_cursor
        mock_cursor.fetchone.return_value = {"faixa_etaria": "30-34", "valor": 150.0}
        mock_connect.return_value = mock_conn
        
        grounding = SQLGrounding("/fake/path.db")
        resultado = grounding.buscar_preco(plano_id=1, idade=32)
        
        # Verifica que execute foi chamado com parâmetros bind (tupla)
        mock_conn.execute.assert_called_once()
        args = mock_conn.execute.call_args[0]
        assert args[1] == (1, 32, 32)  # plano_id, idade, idade
        assert resultado == {"faixa_etaria": "30-34", "valor": 150.0}


def test_buscar_rede_limite_50() -> None:
    """Deve retornar no máximo 50 resultados."""
    with patch("app.layers.L5_sql_grounding.sqlite3.connect") as mock_connect:
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        # Simula 50 resultados
        mock_cursor.fetchall.return_value = [
            {"nome": f"Clínica {i}", "tipo": "clínica", "endereco": f"Rua {i}"}
            for i in range(50)
        ]
        mock_conn.execute.return_value = mock_cursor
        mock_connect.return_value = mock_conn
        
        grounding = SQLGrounding("/fake/path.db")
        resultado = grounding.buscar_rede_por_bairro(plano_id=1, bairro="Centro")
        
        assert len(resultado) == 50
        # Verifica que a query tem LIMIT 50
        query = mock_conn.execute.call_args[0][0]
        assert "LIMIT 50" in query