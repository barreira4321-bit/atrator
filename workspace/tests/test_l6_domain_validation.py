import pytest
import pytest_asyncio
import httpx
import time
from unittest.mock import patch, AsyncMock

# Importa a metadata e funções da L6
from app.layers.l6_domain_validation import (
    metadata, engine, run_l6, DomainValidationReport, 
    via_cep_cb, _validate_age, _validate_operator, _validate_cep, _validate_neighborhood
)
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

# URL de teste em memória
TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

@pytest_asyncio.fixture(scope="function")
async def db_session():
    # Cria engine temporária em memória
    test_engine = create_async_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    
    # Cria tabelas
    async with test_engine.begin() as conn:
        await conn.run_sync(metadata.create_all)
        
    # Popula com dados de seed (simplificado para o teste)
    async with AsyncSession(test_engine) as session:
        await session.execute(text("INSERT INTO operadoras (id, nome) VALUES (1, 'Amil'), (2, 'Unimed')"))
        await session.execute(text("INSERT INTO planos (id, operadora_id, nome) VALUES (1, 1, 'Amil Básico'), (2, 2, 'Unimed Fácil')"))
        await session.execute(text("INSERT INTO precos (plano_id, faixa_etaria, faixa_min, faixa_max, valor) VALUES (1, '34-38', 34, 38, 500.0), (1, '59+', 59, 120, 900.0)"))
        await session.execute(text("INSERT INTO rede_credenciada (plano_id, tipo, nome, bairro, cidade) VALUES (1, 'Hosp', 'Hosp BV', 'Bela Vista', 'São Paulo'), (1, 'Hosp', 'Hosp Pinheiros', 'Pinheiros', 'São Paulo')"))
        await session.execute(text("INSERT INTO ceps (cep, bairro, cidade) VALUES ('01310100', 'Bela Vista', 'São Paulo')"))
        await session.commit()
        yield session
        
    await test_engine.dispose()

@pytest.fixture(autouse=True)
def reset_circuit_breaker():
    """Garante estado limpo do CB entre testes"""
    via_cep_cb.failures = 0
    via_cep_cb.opened_at = 0.0
    yield

# --- Testes de Faixa Etária ---
@pytest.mark.asyncio
async def test_validate_age_valid(db_session):
    res = await _validate_age("35", db_session)
    assert res.valid is True
    assert res.value == "34-38"
    assert res.metadata["faixa_min"] == 34

@pytest.mark.asyncio
async def test_validate_age_invalid(db_session):
    res = await _validate_age("120", db_session)
    assert res.valid is False
    assert "fora das faixas" in res.error

# --- Testes de Operadora ---
@pytest.mark.asyncio
async def test_validate_operator_valid(db_session):
    res = await _validate_operator("amil", db_session) # Testa normalização (.title())
    assert res.valid is True
    assert res.metadata["operadora_id"] == 1

@pytest.mark.asyncio
async def test_validate_operator_invalid(db_session):
    res = await _validate_operator("Operadora Fantasma", db_session)
    assert res.valid is False

# --- Testes de CEP e Circuit Breaker ---
@pytest.mark.asyncio
async def test_validate_cep_local(db_session):
    res = await _validate_cep("01310-100", db_session)
    assert res.valid is True
    assert res.metadata["source"] == "local"
    assert res.metadata["bairro"] == "Bela Vista"

@pytest.mark.asyncio
async def test_validate_cep_invalid_format(db_session):
    res = await _validate_cep("123", db_session)
    assert res.valid is False
    assert "Formato" in res.error

@pytest.mark.asyncio
async def test_validate_cep_viacep_success(db_session):
    # Mock do httpx para simular sucesso externo
    mock_response = httpx.Response(200, json={"bairro": "Jardins", "localidade": "São Paulo"})
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=mock_response):
        res = await _validate_cep("01415001", db_session) # CEP não está no seed local
        assert res.valid is True
        assert res.metadata["source"] == "viacep"

@pytest.mark.asyncio
async def test_circuit_breaker_logic():
    cb = via_cep_cb
    assert cb.is_open() is False
    
    # Simula 3 falhas
    cb.record_failure()
    cb.record_failure()
    assert cb.is_open() is False # Ainda não abriu (threshold é 3)
    
    cb.record_failure()
    assert cb.is_open() is True # Abriu
    
    # Simula passagem do tempo (60s)
    with patch("time.time", return_value=time.time() + 65):
        assert cb.is_open() is False # Meio-aberto, pronto para tentar
        
    # Sucesso reseta
    cb.record_success()
    assert cb.failures == 0

# --- Testes de Bairro na Rede ---
@pytest.mark.asyncio
async def test_validate_neighborhood_valid(db_session):
    res = await _validate_neighborhood("Bela Vista", 1, db_session)
    assert res.valid is True

@pytest.mark.asyncio
async def test_validate_neighborhood_invalid_with_alternatives(db_session):
    res = await _validate_neighborhood("Vila Madalena", 1, db_session)
    assert res.valid is False
    assert "bairros_alternativos" in res.metadata
    assert "Pinheiros" in res.metadata["bairros_alternativos"]

# --- Teste do Orquestrador L6 ---
@pytest.mark.asyncio
async def test_l6_all_valid_true(db_session):
    slots = {"idade": "35", "operadora": "Amil", "cep": "01310-100", "bairro": "Bela Vista"}
    report = await run_l6(slots, trace_id="test-123")
    assert report.all_valid is True
    assert report.operadora.metadata["operadora_id"] == 1

@pytest.mark.asyncio
async def test_l6_all_valid_false(db_session):
    slots = {"idade": "35", "operadora": "Amil", "cep": "01310-100", "bairro": "Vila Madalena"}
    report = await run_l6(slots, trace_id="test-124")
    assert report.all_valid is False
    assert report.bairro_na_rede.valid is False
    # Garante que não quebrou o fluxo (non-blocking)
    assert report.faixa_etaria.valid is True 