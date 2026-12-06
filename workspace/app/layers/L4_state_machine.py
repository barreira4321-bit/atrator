"""Camada L4: State machine da ficha de qualificação."""
from sqlalchemy.orm import Session
from app.models.ficha import Ficha
import uuid


class FichaStateMachine:
    """Gerencia o estado da ficha de qualificação."""
    
    def __init__(self, db: Session):
        """Inicializa a state machine.
        
        Args:
            db: Sessão SQLAlchemy do Postgres.
        """
        self.db = db
    
    def processar(self, session_id: uuid.UUID, slots: dict) -> dict:
        """Processa slots e atualiza a ficha.
        
        Args:
            session_id: ID da sessão.
            slots: Slots extraídos pela L3.
        
        Returns:
            dict: ficha_atualizada, proxima_pergunta, etapa.
        """
        # Busca ou cria ficha
        ficha = self.db.query(Ficha).filter(Ficha.sessao_id == session_id).first()
        
        if not ficha:
            ficha = Ficha(sessao_id=session_id)
            self.db.add(ficha)
        
        # Atualiza campos não-nulos
        if slots.get("idade"):
            ficha.idade = slots["idade"]
        if slots.get("bairro"):
            ficha.bairro = slots["bairro"]
        if slots.get("uf"):
            ficha.uf = slots["uf"]
        if slots.get("operadora"):
            ficha.operadora_desejada = slots["operadora"]
        
        self.db.commit()
        self.db.refresh(ficha)
        
        # Define próxima pergunta
        proxima_pergunta = self._definir_proxima_pergunta(ficha)
        
        # Define etapa
        if proxima_pergunta is None:
            ficha.etapa = "PRONTO_PARA_COTAR"
            self.db.commit()
        
        return {
            "ficha_atualizada": {
                "idade": ficha.idade,
                "bairro": ficha.bairro,
                "uf": ficha.uf,
                "operadora_desejada": ficha.operadora_desejada,
                "etapa": ficha.etapa,
            },
            "proxima_pergunta": proxima_pergunta,
            "etapa": ficha.etapa,
        }
    
    def _definir_proxima_pergunta(self, ficha: Ficha) -> str | None:
        """Define a próxima pergunta baseado no que falta.
        
        Args:
            ficha: Ficha atual.
        
        Returns:
            str | None: Próxima pergunta ou None se ficha completa.
        """
        if not ficha.idade:
            return "Qual sua idade?"
        if not ficha.bairro:
            return "Qual seu bairro?"
        if not ficha.operadora_desejada:
            return "Qual operadora você prefere?"
        
        return None