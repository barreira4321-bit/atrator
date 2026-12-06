import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch
import logging

from app.layers.l6_domain_validation import run_l6, engine, metadata
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

@pytest_asyncio.fixture(scope="module")
async def integration_db():
    test_engine = create_async_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    async with test_engine.begin() as conn:
        await conn.run_sync(metadata.create_all)
    async with AsyncSession(test_engine) as session:
        await session.execute(text("INSERT INTO operadoras (id, nome) VALUES (1, 'Amil')"))
        await session.execute(text("INSERT INTO planos (id, operadora_id, nome) VALUES (1, 1, 'Amil Básico')"))
        await session.execute(text("INSERT INTO precos (plano_id, faixa_etaria, faixa_min, faixa_max, valor) VALUES (1, '34-38', 34, 38, 500.0)"))
        await session.execute(text("INSERT INTO rede_credenciada (plano_id, tipo, nome, bairro, cidade) VALUES (1, 'Hosp', 'Hosp BV', 'Bela Vista', 'São Paulo')"))
        await session.commit()
    yield test_engine
    await test_engine.dispose()

@pytest.mark.asyncio
async def test_integration_l0_to_l6_happy_path(integration_db, caplog):
    """Simula o fluxo de dados chegando da L5 para a L6"""
    caplog.set_level(logging.INFO)
    
    # Mock das camadas anteriores (L0-L5)
    mock_redis_session = {"trace_id": "int-test-999", "user_id": "u123"}
    mock_l5_output = {
        "slots": {
            "idade": "36",
            "operadora": "Amil",
            "cep": "01310-100",
            "bairro": "Bela Vista"
        }
    }
    
    # Executa L6
    report = await run_l6(mock_l5_output["slots"], trace_id=mock_redis_session["trace_id"])
    
    # Asserts de Integração
    assert report.all_valid is True
    assert report.operadora.value == "Amil"
    assert report.operadora.metadata["operadora_id"] == 1
    
    # Verifica se o trace_id fluíu para os logs estruturados
    log_records = [rec.message for rec in caplog.records if "int-test-999" in str(rec.__dict__.get("extra", {}))]
    assert any("L6_START" in msg for msg in log_records)
    assert any("L6_END" in msg for msg in log_records)

@pytest.mark.asyncio
async def test_integration_l0_to_l6_partial_failure(integration_db, caplog):
    """Garante que falha em um campo não quebra a validação dos outros (Non-blocking)"""
    caplog.set_level(logging.INFO)
    
    mock_l5_output = {
        "slots": {
            "idade": "36",
            "operadora": "Amil",
            "cep": "00000-000", # CEP Inválido
            "bairro": "Bela Vista"
        }
    }
    
    report = await run_l6(mock_l5_output["slots"], trace_id="int-test-fail")
    
    assert report.all_valid is False
    assert report.cep.valid is False
    assert report.faixa_etaria.valid is True # L6 continuou processando
    assert report.operadora.valid is True    # L6 continuou processando