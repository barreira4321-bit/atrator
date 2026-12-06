"""Modelo de handoff (transferência para humano).

Registra pedidos de transferência de atendimento da máquina para um
humano, com motivo e status de atendimento.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Handoff(Base):
    """Tabela de handoffs (sessão -> atendente humano).

    Atributos:
        id: Identificador único (UUID) do handoff.
        sessao_id: FK para a sessão que originou a transferência.
        ficha_id: FK para a ficha associada (contexto do lead).
        motivo: Motivo da transferência (ex.: "cliente_solicitou_humano").
        status: Estado do handoff (ex.: PENDENTE, ACEITO, RECUSADO).
        created_at: Momento da criação do registro.
    """

    __tablename__ = "handoffs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    sessao_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sessions.id"), index=True
    )
    ficha_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fichas.id"), index=True
    )
    motivo: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32), default="PENDENTE")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )