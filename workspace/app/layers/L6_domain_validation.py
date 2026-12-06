import asyncio
import logging
import re
import time
from typing import Any, Optional

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import MetaData, Table, Column, Integer, String, select, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.exc import OperationalError

# --- Logging Estruturado (JSON) ---
logger = logging.getLogger("atrator.l6")
# Em produção, configure structlog ou um JSONFormatter. Aqui usamos logging padrão para o exemplo.

# --- Pydantic Models ---
class FieldValidation(BaseModel):
    valid: bool
    value: Any = None
    error: Optional[str] = None
    metadata: dict = Field(default_factory=dict)

class DomainValidationReport(BaseModel):
    faixa_etaria: Optional[FieldValidation] = None
    operadora: Optional[FieldValidation] = None
    cep: Optional[FieldValidation] = None
    bairro_na_rede: Optional[FieldValidation] = None

    @property
    def all_valid(self) -> bool:
        """Retorna True apenas se todos os campos presentes no relatório forem válidos."""
        return all(f.valid for f in [self.faixa_etaria, self.operadora, self.cep, self.bairro_na_rede] if f is not None)

# --- SQLAlchemy Core (Mechanical Sympathy: sem overhead de ORM) ---
metadata = MetaData()

# Mapeamento das tabelas necessárias (Schema projection)
t_precos = Table('precos', metadata, 
    Column('id', Integer), Column('plano_id', Integer), 
    Column('faixa_min', Integer), Column('faixa_max', Integer), Column('faixa_etaria', String))

t_operadoras = Table('operadoras', metadata, 
    Column('id', Integer), Column('nome', String))

t_planos = Table('planos', metadata, 
    Column('id', Integer), Column('operadora_id', Integer))

t_rede_credenciada = Table('rede_credenciada', metadata, 
    Column('id', Integer), Column('plano_id', Integer), Column('bairro', String))

# Tabela local de CEPs (Opcional, fallback para ViaCEP se não existir)
t_ceps = Table('ceps', metadata, 
    Column('cep', String), Column('bairro', String), Column('cidade', String))

# Engine SQLite Async (aiosqlite)
# check_same_thread=False é necessário para SQLite em contextos assíncronos/multithread
SQLITE_URL = "sqlite+aiosqlite:///data/atrator.db"
engine = create_async_engine(SQLITE_URL, connect_args={"check_same_thread": False})

# --- Circuit Breaker (Simples e Eficaz) ---
class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3, recovery_timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failures = 0
        self.opened_at = 0.0

    def is_open(self) -> bool:
        if self.failures >= self.failure_threshold:
            if (time.time() - self.opened_at) < self.recovery_timeout:
                return True
            # Meio-aberto: reset para tentar novamente
            self.failures = 0
        return False

    def record_failure(self):
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.opened_at = time.time()

    def record_success(self):
        self.failures = 0

via_cep_cb = CircuitBreaker()

# --- Funções de Validação de Domínio ---

async def _validate_age(age_str: str, session: AsyncSession) -> FieldValidation:
    try:
        age = int(age_str)
    except ValueError:
        return FieldValidation(valid=False, error="Idade não é um inteiro válido.")

    # Query determinística: busca a faixa onde a idade se encaixa
    stmt = select(t_precos.c.faixa_etaria, t_precos.c.faixa_min, t_precos.c.faixa_max).where(
        (t_precos.c.faixa_min <= age) & (t_precos.c.faixa_max >= age)
    ).limit(1)
    
    result = await session.execute(stmt)
    row = result.first()
    
    if row:
        return FieldValidation(
            valid=True, 
            value=row.faixa_etaria, 
            metadata={"faixa_min": row.faixa_min, "faixa_max": row.faixa_max}
        )
    return FieldValidation(valid=False, error="Idade fora das faixas comercializadas.")

async def _validate_operator(operator_raw: str, session: AsyncSession) -> FieldValidation:
    # Normalização básica para busca (case-insensitive)
    operator_clean = operator_raw.strip().title()
    
    stmt = select(t_operadoras.c.id, t_operadoras.c.nome).where(
        t_operadoras.c.nome == operator_clean
    ).limit(1)
    
    result = await session.execute(stmt)
    row = result.first()
    
    if row:
        return FieldValidation(valid=True, value=row.nome, metadata={"operadora_id": row.id})
    return FieldValidation(valid=False, error=f"Operadora '{operator_clean}' não encontrada.")

async def _validate_cep(cep_raw: str, session: AsyncSession) -> FieldValidation:
    # 1. Validação de formato (Regex)
    cep_clean = cep_raw.replace("-", "").strip()
    if not re.match(r"^\d{8}$", cep_clean):
        return FieldValidation(valid=False, error="Formato de CEP inválido.")

    # 2. Tentativa local (SQLite) - Mechanical sympathy: mais rápido, sem rede
    try:
        stmt = select(t_ceps.c.bairro, t_ceps.c.cidade).where(t_ceps.c.cep == cep_clean).limit(1)
        result = await session.execute(stmt)
        row = result.first()
        if row:
            return FieldValidation(valid=True, value=cep_raw, metadata={"bairro": row.bairro, "cidade": row.cidade, "source": "local"})
    except OperationalError:
        # Tabela 'ceps' não existe no schema atual, seguimos para o fallback
        pass

    # 3. Fallback Externo (ViaCEP) com Circuit Breaker e Timeout
    if via_cep_cb.is_open():
        return FieldValidation(valid=False, error="API ViaCEP indisponível (Circuit Breaker aberto).", metadata={"source": "circuit_breaker"})

    try:
        async with httpx.AsyncClient(timeout=0.5) as client:
            resp = await client.get(f"https://viacep.com.br/ws/{cep_clean}/json/")
            if resp.status_code == 200:
                data = resp.json()
                if "erro" not in data:
                    via_cep_cb.record_success()
                    return FieldValidation(
                        valid=True, 
                        value=cep_raw, 
                        metadata={"bairro": data.get("bairro"), "cidade": data.get("localidade"), "source": "viacep"}
                    )
    except httpx.RequestError:
        via_cep_cb.record_failure()
        
    return FieldValidation(valid=False, error="CEP não encontrado na base local nem na API externa.")

async def _validate_neighborhood(bairro_raw: str, operadora_id: int, session: AsyncSession) -> FieldValidation:
    bairro_clean = bairro_raw.strip().title()
    
    # Cruza rede_credenciada com planos para filtrar apenas pela operadora validada
    stmt = select(t_rede_credenciada.c.bairro).join(
        t_planos, t_rede_credenciada.c.plano_id == t_planos.c.id
    ).where(
        t_planos.c.operadora_id == operadora_id
    ).distinct()
    
    result = await session.execute(stmt)
    bairros_validos = [row.bairro for row in result.all() if row.bairro]
    
    if bairro_clean in bairros_validos:
        return FieldValidation(valid=True, value=bairro_clean, metadata={"bairros_na_rede": bairros_validos})
    
    # Non-blocking: retorna a lista de bairros válidos para a L4 poder sugerir ao usuário
    return FieldValidation(
        valid=False, 
        error=f"Bairro '{bairro_clean}' não possui rede credenciada para esta operadora.", 
        metadata={"bairros_alternativos": bairros_validos[:5]} # Limita para não poluir o contexto da L4/LLM
    )

# --- Orquestrador da L6 ---
async def run_l6(slots: dict, trace_id: str) -> DomainValidationReport:
    """
    Executa a validação de domínio (L6).
    Non-blocking: captura exceções inesperadas e as transforma em FieldValidation inválidas.
    """
    logger.info("L6_START", extra={"trace_id": trace_id, "slots": slots})
    report = DomainValidationReport()
    
    async with AsyncSession(engine) as session:
        try:
            # 1. Faixa Etária
            if "idade" in slots and slots["idade"]:
                report.faixa_etaria = await _validate_age(slots["idade"], session)
            
            # 2. Operadora
            operadora_id = None
            if "operadora" in slots and slots["operadora"]:
                op_val = await _validate_operator(slots["operadora"], session)
                report.operadora = op_val
                if op_val.valid:
                    operadora_id = op_val.metadata.get("operadora_id")
            
            # 3. CEP
            if "cep" in slots and slots["cep"]:
                report.cep = await _validate_cep(slots["cep"], session)
            
            # 4. Bairro na Rede (Depende da operadora ser válida)
            if "bairro" in slots and slots["bairro"] and operadora_id:
                report.bairro_na_rede = await _validate_neighborhood(slots["bairro"], operadora_id, session)
            elif "bairro" in slots and slots["bairro"] and not operadora_id:
                report.bairro_na_rede = FieldValidation(valid=False, error="Validação de bairro pulada: operadora inválida ou não informada.")

        except Exception as e:
            logger.error("L6_UNEXPECTED_ERROR", extra={"trace_id": trace_id, "error": str(e)})
            # Fallback de segurança para não quebrar o fluxo (L4/L5)
            report = DomainValidationReport(
                faixa_etaria=FieldValidation(valid=False, error="Erro interno na validação de idade."),
                operadora=FieldValidation(valid=False, error="Erro interno na validação de operadora."),
                cep=FieldValidation(valid=False, error="Erro interno na validação de CEP."),
                bairro_na_rede=FieldValidation(valid=False, error="Erro interno na validação de bairro.")
            )

    logger.info("L6_END", extra={"trace_id": trace_id, "all_valid": report.all_valid})
    return report