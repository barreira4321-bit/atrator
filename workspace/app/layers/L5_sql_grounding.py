"""Camada L5: Grounding em SQL (SQLite read-only)."""
import sqlite3
from app.core.config import settings


def _escape_like(value: str) -> str:
    """Escapa caracteres especiais do LIKE (% e _).
    
    Args:
        value: String a ser escapada.
    
    Returns:
        str: String com % e _ escapados.
    """
    return value.replace("%", "\\%").replace("_", "\\_")


class SQLGrounding:
    """Classe para consultas SQL no banco de planos de saúde (read-only)."""
    
    def __init__(self, db_path: str | None = None):
        """Inicializa a conexão com o SQLite.
        
        Args:
            db_path: Caminho para o banco SQLite. Usa settings se não fornecido.
        """
        self.db_path = db_path or settings.SQLITE_DB_PATH
    
    def _get_connection(self) -> sqlite3.Connection:
        """Cria uma conexão read-only com timeout.
        
        Returns:
            sqlite3.Connection: Conexão SQLite configurada.
        """
        conn = sqlite3.connect(
            f"file:{self.db_path}?mode=ro",
            uri=True,
            timeout=2,
        )
        conn.row_factory = sqlite3.Row
        return conn
    
    def buscar_preco(self, plano_id: int, idade: int) -> dict | None:
        """Busca o preço de um plano para uma faixa etária.
        
        Args:
            plano_id: ID do plano.
            idade: Idade do prospect.
        
        Returns:
            dict | None: Dados do preço (faixa_etaria, valor) ou None.
        """
        conn = self._get_connection()
        try:
            cursor = conn.execute(
                """
                SELECT faixa_etaria, valor
                FROM precos
                WHERE plano_id = ?
                  AND faixa_min <= ?
                  AND faixa_max >= ?
                LIMIT 1
                """,
                (plano_id, idade, idade),
            )
            row = cursor.fetchone()
            
            if row is None:
                return None
            
            return {
                "faixa_etaria": row["faixa_etaria"],
                "valor": row["valor"],
            }
        finally:
            conn.close()
    
    def buscar_carencia(self, plano_id: int, procedimento: str) -> dict | None:
        """Busca a carência de um procedimento para um plano.
        
        Args:
            plano_id: ID do plano.
            procedimento: Nome do procedimento (busca parcial com LIKE).
        
        Returns:
            dict | None: Dados da carência (procedimento, dias) ou None.
        """
        conn = self._get_connection()
        try:
            # Escapa wildcards e adiciona % para busca parcial
            procedimento_escaped = f"%{_escape_like(procedimento)}%"
            
            cursor = conn.execute(
                """
                SELECT procedimento, dias
                FROM carencias
                WHERE plano_id = ?
                  AND procedimento LIKE ? ESCAPE '\\'
                LIMIT 1
                """,
                (plano_id, procedimento_escaped),
            )
            row = cursor.fetchone()
            
            if row is None:
                return None
            
            return {
                "procedimento": row["procedimento"],
                "dias": row["dias"],
            }
        finally:
            conn.close()
    
    def buscar_rede_por_bairro(self, plano_id: int, bairro: str) -> list[dict]:
        """Busca rede credenciada em um bairro específico.
        
        Args:
            plano_id: ID do plano.
            bairro: Nome do bairro (busca parcial com LIKE).
        
        Returns:
            list[dict]: Lista de estabelecimentos (nome, tipo, endereco).
        """
        conn = self._get_connection()
        try:
            bairro_escaped = f"%{_escape_like(bairro)}%"
            
            cursor = conn.execute(
                """
                SELECT nome, tipo, endereco
                FROM rede_credenciada
                WHERE plano_id = ?
                  AND bairro LIKE ? ESCAPE '\\'
                LIMIT 50
                """,
                (plano_id, bairro_escaped),
            )
            
            return [
                {
                    "nome": row["nome"],
                    "tipo": row["tipo"],
                    "endereco": row["endereco"],
                }
                for row in cursor.fetchall()
            ]
        finally:
            conn.close()