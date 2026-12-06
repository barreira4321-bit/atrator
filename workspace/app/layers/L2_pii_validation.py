"""
L2 - PII Validation Layer
Doutrina: Determinístico-primeiro, mechanical sympathy.
Validação matemática e estrutural de PII. Non-blocking (retorna relatório).
"""
import re
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field

# --- Modelos de Resposta (Schema) ---

class FieldValidation(BaseModel):
    valid: bool
    error: Optional[str] = None
    normalized: Optional[str] = None # Valor limpo para uso nas camadas seguintes

class PIIValidationReport(BaseModel):
    fields: Dict[str, FieldValidation] = Field(default_factory=dict)
    
    @property
    def all_valid(self) -> bool:
        return all(f.valid for f in self.fields.values())

# --- Funções Puras de Validação (Core Engine) ---

def _validate_cpf(raw_cpf: str) -> tuple[bool, Optional[str], str]:
    cpf = re.sub(r'\D', '', raw_cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False, "Formato inválido ou dígitos repetidos", cpf
    
    # Cálculo do 1º dígito verificador
    sum_1 = sum(int(cpf[i]) * (10 - i) for i in range(9))
    d1 = 0 if (sum_1 % 11) < 2 else 11 - (sum_1 % 11)
    if int(cpf[9]) != d1:
        return False, "Dígito verificador 1 inválido", cpf
        
    # Cálculo do 2º dígito verificador
    sum_2 = sum(int(cpf[i]) * (11 - i) for i in range(10))
    d2 = 0 if (sum_2 % 11) < 2 else 11 - (sum_2 % 11)
    if int(cpf[10]) != d2:
        return False, "Dígito verificador 2 inválido", cpf
        
    return True, None, cpf

def _validate_phone(raw_phone: str) -> tuple[bool, Optional[str], str]:
    digits = re.sub(r'\D', '', raw_phone)
    if len(digits) not in (10, 11):
        return False, f"Comprimento inválido (esperado 10 ou 11, recebido {len(digits)})", digits
    if len(digits) == 11 and digits[2] != '9':
        return False, "Celular de 11 dígitos deve iniciar com 9", digits
    return True, None, digits

def _validate_age(raw_age: Any) -> tuple[bool, Optional[str], Optional[str]]:
    try:
        # Tenta converter para int (aceita "35" ou 35)
        age_int = int(raw_age)
        if 0 <= age_int <= 120:
            return True, None, str(age_int)
        return False, f"Idade fora do range permitido (0-120): {age_int}", str(age_int)
    except (ValueError, TypeError):
        # Se for texto como "trinta e cinco", a L2 falha deterministicamente 
        # e delega a normalização para a L8 (SLM fallback)
        return False, "Idade não é um valor numérico válido", None

def _validate_email(raw_email: str) -> tuple[bool, Optional[str], str]:
    # Regex estrito e determinístico. Sem DNS lookup (custo/latência).
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    email_lower = raw_email.strip().lower()
    if re.match(pattern, email_lower):
        return True, None, email_lower
    return False, "Formato de email inválido", email_lower

# --- Orquestrador da Camada ---

class L2PIIValidator:
    """
    Orquestrador da L2. Recebe slots extraídos e retorna relatório de validação.
    """
    VALIDATORS = {
        'cpf': _validate_cpf,
        'telefone': _validate_phone,
        'phone': _validate_phone, # alias
        'idade': _validate_age,
        'age': _validate_age,     # alias
        'email': _validate_email,
    }

    def validate(self, extracted_slots: Dict[str, Any]) -> PIIValidationReport:
        report_fields = {}
        
        for field_name, validator_func in self.VALIDATORS.items():
            # Evita processar aliases duplicados se ambos vierem no dict
            if field_name in extracted_slots and field_name not in report_fields:
                raw_value = extracted_slots[field_name]
                is_valid, error, normalized = validator_func(raw_value)
                report_fields[field_name] = FieldValidation(
                    valid=is_valid, 
                    error=error, 
                    normalized=normalized
                )
                
        return PIIValidationReport(fields=report_fields)