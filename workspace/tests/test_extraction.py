"""Testes da camada L3 (extração de slots)."""
from app.layers.L3_extraction import Intencao, SlotExtractor


def test_extrair_idade_e_bairro() -> None:
    """Deve extrair idade e bairro da mensagem."""
    extractor = SlotExtractor()
    slots = extractor.extrair("Tenho 35 anos e moro no Brooklin")
    
    assert slots["idade"] == 35
    assert slots["bairro"] == "Brooklin"


def test_extrair_intencao_cotacao() -> None:
    """Deve detectar intenção de cotação."""
    extractor = SlotExtractor()
    slots = extractor.extrair("Qual o preço do plano?")
    
    assert slots["intenção"] == Intencao.COTACAO


def test_extrair_intencao_contratacao() -> None:
    """Deve detectar intenção de contratação."""
    extractor = SlotExtractor()
    slots = extractor.extrair("Quero contratar esse plano")
    
    assert slots["intenção"] == Intencao.CONTRATACAO


def test_extrair_uf() -> None:
    """Deve extrair UF da mensagem."""
    extractor = SlotExtractor()
    slots = extractor.extrair("Moro em SP")
    
    assert slots["uf"] == "SP"