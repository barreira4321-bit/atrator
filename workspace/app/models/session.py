"""Modelo de sessão de atendimento.

Representa uma conversa/sessão de um usuário com o Atrator, controlando
tempo de atividade e ciclo de vida (status).
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Session(Base):
    """Tabela de sessões de atendimento.

    Atributos:
        id: Identificador único (UUID) da sessão.
        usuario_id: Identificador externo do usuário (ex.: ID do WhatsApp).
        started_at: Momento de abertura da sessão.
        last_active_at: Momento da última interação na sessão.
        status: Estado da sessão (ex.: ATIVA, ENCERRADA).
    """

    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    usuario_id: Mapped[str] = mapped_column(String(128), index=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_active_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    status: Mapped[str] = mapped_column(String(32), default="ATIVA")