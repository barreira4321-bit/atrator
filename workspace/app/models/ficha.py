"""Modelo de ficha de lead/qualificação."""
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Ficha(Base):
    __tablename__ = "fichas"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    sessao_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sessions.id"), index=True
    )
    nome: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    cpf: Mapped[Optional[str]] = mapped_column(String(18), index=True, nullable=True)
    telefone: Mapped[Optional[str]] = mapped_column(String(32), index=True, nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    idade: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    uf: Mapped[Optional[str]] = mapped_column(String(2), nullable=True)
    cidade: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    bairro: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    operadora_desejada: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    tipo_plano: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    planos_cotados: Mapped[Any] = mapped_column(JSON, default=list)
    etapa: Mapped[str] = mapped_column(String(32), default="INICIO")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )