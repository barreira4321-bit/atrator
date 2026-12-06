"""Modelo de auditoria com cadeia de hash.

Registra a entrada e saída de cada camada processada na sessão, encadeadas
por ``hash_chain`` para garantir integridade/tamper-evidence do histórico.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Auditoria(Base):
    """Tabela de auditoria (log imutável por camada).

    Atributos:
        id: Identificador único (UUID) do registro.
        sessao_id: FK para a sessão auditada.
        camada: Nome da camada processada (ex.: INTENCAO, COTACAO).
        entrada: Payload de entrada da camada (JSON).
        saida: Payload de saída da camada (JSON).
        hash_chain: Hash deste elo encadeado ao hash anterior.
        created_at: Momento do registro.
    """

    __tablename__ = "auditoria"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    sessao_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sessions.id"), index=True
    )
    camada: Mapped[str] = mapped_column(String(64))
    entrada: Mapped[Any] = mapped_column(JSON)
    saida: Mapped[Any] = mapped_column(JSON)
    hash_chain: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )