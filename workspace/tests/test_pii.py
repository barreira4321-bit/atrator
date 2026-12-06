"""Testes da camada L1 (mascaramento PII)."""
from app.layers.L1_pii import mascarar_pii


def test_mascarar_cpf() -> None:
    """Deve mascarar CPF e retornar no dicionário."""
    texto = "Meu CPF é 123.456.789-00"
    texto_mascarado, tokens = mascarar_pii(texto)
    
    assert texto_mascarado == "Meu CPF é [CPF]"
    assert tokens == {"cpf": "123.456.789-00"}


def test_mascarar_sem_pii() -> None:
    """Deve retornar texto intacto e dicionário vazio."""
    texto = "sem dados sensíveis"
    texto_mascarado, tokens = mascarar_pii(texto)
    
    assert texto_mascarado == texto
    assert tokens == {}


def test_mascarar_telefone() -> None:
    """Deve mascarar telefone."""
    texto = "Ligue para (11) 98765-4321"
    texto_mascarado, tokens = mascarar_pii(texto)
    
    assert "[TEL]" in texto_mascarado
    assert "telefone" in tokens


def test_mascarar_email() -> None:
    """Deve mascarar e-mail."""
    texto = "Envie para teste@exemplo.com"
    texto_mascarado, tokens = mascarar_pii(texto)
    
    assert "[EMAIL]" in texto_mascarado
    assert "email" in tokens