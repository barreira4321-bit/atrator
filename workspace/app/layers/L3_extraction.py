"""Camada L3: Extração de slots via regex e NER."""
import re
from enum import Enum


class Intencao(str, Enum):
    """Enum de intenções do usuário."""
    COTACAO = "cotacao"
    REDE = "rede"
    DUVIDA_CONCEITUAL = "duvida_conceitual"
    COMPARACAO = "comparacao"
    CONTRATACAO = "contratacao"
    OFF_TOPIC = "off_topic"


# Regex patterns
PADRAO_IDADE = re.compile(r"\b(\d{2,3})\s*(?:anos?)?\b")
PADRAO_UF = re.compile(r"\b([A-Z]{2})\b")
PADRAO_BAIRRO = re.compile(
    r"(?:moro\s+(?:em|no|na)|resido\s+(?:em|no|na)|no\s+bairro|bairro)"
    r"\s+([A-Za-zÀ-ÿ]+(?:\s+[A-Za-zÀ-ÿ]+)?)",
    re.IGNORECASE,
)

# Palavras-chave para intenção
PALAVRAS_COTACAO = re.compile(r"(?:preço|valor|custo|quanto|cotação|cotar)", re.IGNORECASE)
PALAVRAS_REDE = re.compile(r"(?:rede|hospital|clínica|médico|atendimento)", re.IGNORECASE)
PALAVRAS_DUVIDA = re.compile(r"(?:como\s+funciona|o\s+que\s+é|coparticipação|carência)", re.IGNORECASE)
PALAVRAS_COMPARACAO = re.compile(r"(?:comparar|diferença|versus|vs)", re.IGNORECASE)
PALAVRAS_CONTRATACAO = re.compile(r"(?:contratar|fechar|assinar|quero\s+esse)", re.IGNORECASE)


class SlotExtractor:
    """Extrai slots e intenção da mensagem do usuário."""
    
    def __init__(self):
        """Inicializa o extrator com spaCy (se disponível)."""
        self.nlp = None
        try:
            import spacy
            self.nlp = spacy.load("pt_core_news_sm")
        except (ImportError, OSError):
            # spaCy não instalado ou modelo não baixado
            pass
    
    def extrair(self, mensagem: str) -> dict:
        """Extrai slots e intenção da mensagem.
        
        Args:
            mensagem: Texto da mensagem do usuário.
        
        Returns:
            dict: Slots extraídos (idade, uf, cidade, bairro, operadora, tipo_plano, intenção).
        """
        slots = {
            "idade": None,
            "uf": None,
            "cidade": None,
            "bairro": None,
            "operadora": None,
            "tipo_plano": None,
            "intenção": Intencao.OFF_TOPIC,
        }
        
        # Regex: idade
        match_idade = PADRAO_IDADE.search(mensagem)
        if match_idade:
            idade = int(match_idade.group(1))
            if 0 < idade < 120:
                slots["idade"] = idade
        
        # Regex: UF
        match_uf = PADRAO_UF.search(mensagem)
        if match_uf:
            slots["uf"] = match_uf.group(1)
        
        # Regex: bairro
        match_bairro = PADRAO_BAIRRO.search(mensagem)
        if match_bairro:
            slots["bairro"] = match_bairro.group(1).strip()
        
        # NER com spaCy (se disponível)
        if self.nlp:
            doc = self.nlp(mensagem)
            for ent in doc.ents:
                if ent.label_ == "LOC" and not slots["bairro"]:
                    slots["bairro"] = ent.text
                elif ent.label_ == "ORG" and not slots["operadora"]:
                    slots["operadora"] = ent.text
        
        # Detectar intenção
        slots["intenção"] = self._detectar_intencao(mensagem)
        
        return slots
    
    def _detectar_intencao(self, mensagem: str) -> Intencao:
        """Detecta a intenção do usuário por palavras-chave.
        
        Args:
            mensagem: Texto da mensagem.
        
        Returns:
            Intencao: Intenção detectada.
        """
        if PALAVRAS_CONTRATACAO.search(mensagem):
            return Intencao.CONTRATACAO
        if PALAVRAS_COMPARACAO.search(mensagem):
            return Intencao.COMPARACAO
        if PALAVRAS_COTACAO.search(mensagem):
            return Intencao.COTACAO
        if PALAVRAS_REDE.search(mensagem):
            return Intencao.REDE
        if PALAVRAS_DUVIDA.search(mensagem):
            return Intencao.DUVIDA_CONCEITUAL
        
        return Intencao.OFF_TOPIC