"""Camada L1: Mascaramento de dados pessoais sensíveis (PII)."""
import re


# Padrões regex para detecção de PII
PADRAO_CPF = re.compile(r"\b(\d{3}\.\d{3}\.\d{3}-\d{2})\b")
PADRAO_TELEFONE = re.compile(r"(\(\d{2}\)\s?\d{4,5}-\d{4})")
PADRAO_EMAIL = re.compile(r"\b([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b")


def mascarar_pii(texto: str) -> tuple[str, dict]:
    """Mascara dados pessoais sensíveis no texto.
    
    Args:
        texto: Texto de entrada que pode conter PII.
    
    Returns:
        tuple[str, dict]: (texto_mascarado, dicionario_com_tokens_encontrados)
    
    Exemplo:
        >>> mascarar_pii("Meu CPF é 123.456.789-00")
        ("Meu CPF é [CPF]", {"cpf": "123.456.789-00"})
    """
    tokens = {}
    texto_mascarado = texto
    
    # Mascara CPF
    for match in PADRAO_CPF.finditer(texto):
        cpf = match.group(1)
        tokens["cpf"] = cpf
        texto_mascarado = texto_mascarado.replace(cpf, "[CPF]")
    
    # Mascara telefone
    for match in PADRAO_TELEFONE.finditer(texto):
        telefone = match.group(1)
        tokens["telefone"] = telefone
        texto_mascarado = texto_mascarado.replace(telefone, "[TEL]")
    
    # Mascara e-mail
    for match in PADRAO_EMAIL.finditer(texto):
        email = match.group(1)
        tokens["email"] = email
        texto_mascarado = texto_mascarado.replace(email, "[EMAIL]")
    
    return texto_mascarado, tokens