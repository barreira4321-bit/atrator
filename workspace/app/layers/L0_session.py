"""Camada L0: Gerenciamento de sessões (Redis + Postgres)."""
import json
import uuid
from datetime import datetime

import redis
from sqlalchemy.orm import Session

from app.models.session import Session as SessionModel


def criar_sessao(
    redis_client: redis.Redis,
    usuario_id: str,
    db: Session,
) -> dict:
    session_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    sessao = {
        "session_id": session_id,
        "usuario_id": usuario_id,
        "created_at": now,
        "last_active_at": now,
    }

    # Redis: cache com TTL 30 min
    redis_client.setex(f"sessao:{session_id}", 1800, json.dumps(sessao))

    # Postgres: registro persistente (necessário para FK das fichas)
    registro = SessionModel(
        id=uuid.UUID(session_id),
        usuario_id=usuario_id,
        status="ATIVA",
    )
    db.add(registro)
    db.commit()

    return sessao


def buscar_sessao(redis_client: redis.Redis, session_id: str) -> dict | None:
    dados = redis_client.get(f"sessao:{session_id}")
    if dados is None:
        return None
    sessao = json.loads(dados)
    sessao["last_active_at"] = datetime.utcnow().isoformat()
    redis_client.setex(f"sessao:{session_id}", 1800, json.dumps(sessao))
    return sessao