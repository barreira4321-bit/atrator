"""Ponto de entrada da API do Atrator."""
import logging
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.chat import router as chat_router
from app.core.config import settings
from app.core.database import Base, engine

# Importa os modelos para registrá-los no metadata
from app.models import session, ficha, auditoria, handoff  # noqa: F401

logger = logging.getLogger("atrator")


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Atrator",
    description="Backend do Atrator: qualificação automatizada de leads.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(chat_router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Devolve o traceback no corpo da resposta (config.DEBUG) em vez de
    esconder tudo atrás do 'Internal Server Error' genérico do uvicorn."""
    logger.error("Erro não tratado em %s: %s", request.url, exc)
    body: dict = {"detail": "Internal Server Error"}
    if settings.DEBUG:
        body["traceback"] = traceback.format_exc()
    return JSONResponse(status_code=500, content=body)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}