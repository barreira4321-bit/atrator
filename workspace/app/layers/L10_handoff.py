"""Camada L10: Handoff para atendente humano."""
import uuid
from sqlalchemy.orm import Session
from app.models.handoff import Handoff
from app.models.ficha import Ficha


class HandoffManager:
    """Gerencia handoffs para atendente humano."""
    
    def __init__(self, db: Session):
        """Inicializa o gerenciador de handoff.
        
        Args:
            db: Sessão SQLAlchemy do Postgres.
        """
        self.db = db
    
    def criar_handoff(
        self,
        session_id: uuid.UUID,
        ficha_id: uuid.UUID,
        motivo: str,
        payload: dict | None = None,
    ) -> dict:
        """Cria ou retorna handoff existente.
        
        Args:
            session_id: ID da sessão.
            ficha_id: ID da ficha.
            motivo: Motivo do handoff.
            payload: Dados adicionais (resumo da ficha, fatos consultados).
        
        Returns:
            dict: handoff_id, mensagem_para_usuario.
        """
        # Idempotência: verifica se já existe handoff pendente
        handoff_existente = (
            self.db.query(Handoff)
            .filter(
                Handoff.sessao_id == session_id,
                Handoff.status == "PENDENTE",
            )
            .first()
        )
        
        if handoff_existente:
            return {
                "handoff_id": str(handoff_existente.id),
                "mensagem_para_usuario": "Você já foi encaminhado para um atendente humano. Aguarde, por favor.",
            }
        
        # Cria novo handoff
        handoff = Handoff(
            sessao_id=session_id,
            ficha_id=ficha_id,
            motivo=motivo,
            status="PENDENTE",
        )
        
        self.db.add(handoff)
        self.db.commit()
        self.db.refresh(handoff)
        
        return {
            "handoff_id": str(handoff.id),
            "mensagem_para_usuario": "Vou te encaminhar para um consultor humano com essa comparação já organizada.",
        }