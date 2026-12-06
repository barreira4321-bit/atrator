"""Modelos ORM do Atrator (SQLAlchemy 2.0).

Exporta todos os modelos para facilitar imports e o ``Base.metadata.create_all``.
"""

from app.models.auditoria import Auditoria
from app.models.ficha import Ficha
from app.models.handoff import Handoff
from app.models.session import Session

__all__ = ["Auditoria", "Ficha", "Handoff", "Session"]