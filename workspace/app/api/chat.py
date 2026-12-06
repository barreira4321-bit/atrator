# app/api/chat.py (versão corrigida)

from app.layers.l3_extraction import L3SlotExtractor
from app.layers.l2_pii_validation import L2PIIValidator
from app.layers.l4_state_machine import L4StateMachine
from app.core.redis_client import RedisClient  # ou onde quer que esteja sua L0

# Inicialização das camadas
l3_extractor = L3SlotExtractor()
l2_validator = L2PIIValidator()
l4_state_machine = L4StateMachine()
redis_client = RedisClient()  # Ajuste conforme sua implementação L0

async def get_session(session_id: str) -> dict:
    """Recupera o contexto da sessão do Redis (L0)"""
    session_data = await redis_client.get(f"session:{session_id}")
    if session_data is None:
        return {"session_id": session_id, "slots": {}, "pii_validation_errors": {}}
    return session_data

async def process_chat_message(session_id: str, user_message: str):
    # L0: Sessão
    session_context = await get_session(session_id)
    
    # L1: PII Mascaramento (para logs/LLM)
    # ... seu código L1 aqui ...
    
    # L3: Extração de Slots
    extracted_slots = await l3_extractor.extract(user_message)
    
    # L2: Validação de PII
    pii_report = l2_validator.validate(extracted_slots)
    
    # Enriquece os slots com valores normalizados
    clean_slots = {}
    for field, validation in pii_report.fields.items():
        if validation.valid and validation.normalized:
            clean_slots[field] = validation.normalized
        else:
            # Mantém o raw para L4/L8 saberem que precisam perguntar de novo
            clean_slots[field] = extracted_slots.get(field)
    
    # Adiciona erros de validação ao contexto
    session_context["pii_validation_errors"] = {
        k: v.error for k, v in pii_report.fields.items() if not v.valid
    }
    session_context["slots"] = clean_slots
    
    # L4: State Machine
    next_state, response_msg = l4_state_machine.transition(session_context, clean_slots)
    
    # Salva contexto atualizado na sessão
    await redis_client.set(f"session:{session_id}", session_context)
    
    return response_msg