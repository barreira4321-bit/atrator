#!/usr/bin/env python3
"""
Extrator de dados de planos de saúde — Simulador Online → SQLite
Versão 3.0 — Pipeline direto, sem Postgres intermediário.

Mudanças vs v2:
- Persistência: psycopg2/Postgres → sqlite3 direto
- Rede credenciada: parser corrigido extrai cidade e zona das tags <strong>
- Preços: faixa_etaria parseada → faixa_min/faixa_max (INTEGER)
- Schema: espelha db.py do Kalashnikov
- Modo: apaga e recria tabelas de produto a cada execução

Autor: Caeiro
Data: Março 2026

Referências:
1. sqlite3 (Python oficial) — https://docs.python.org/3/library/sqlite3.html
2. sqlite3 executemany   — https://docs.python.org/3/library/sqlite3.html#sqlite3.Cursor.executemany
3. BeautifulSoup .children — https://www.crummy.com/software/BeautifulSoup/bs4/doc/#going-down
4. BeautifulSoup NavigableString — https://www.crummy.com/software/BeautifulSoup/bs4/doc/#navigablestring
5. requests Session — https://docs.python-requests.org/en/latest/user/advanced/#session-objects
6. re module — https://docs.python.org/3/library/re.html
"""

from __future__ import annotations

import os
import re
import sqlite3
import sys
import time
import json
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    import requests
    from bs4 import BeautifulSoup, NavigableString, Tag
except ImportError:
    print(
        "ERRO: dependências faltando.\n"
        "Instale com: pip install requests beautifulsoup4\n"
        "Ref: https://docs.python-requests.org/en/latest/user/install/\n"
        "     https://www.crummy.com/software/BeautifulSoup/bs4/doc/#installing-beautiful-soup"
    )
    sys.exit(1)


# =============================================================================
# CONFIGURAÇÃO — EDITAR AQUI
# =============================================================================

CONFIG = {
    # Credenciais do Simulador Online
    "SIMULADOR_USUARIO": "14355237761",
    "SIMULADOR_SENHA": "Crec@1955",

    # SQLite (destino direto)
    "SQLITE_PATH": "./tabelas/atrator.db",

    # Configurações de extração
    "REGIAO": "2",  # 2 = Rio de Janeiro
    "TIPO_TABELA": "3",  # 3 = PME/Empresarial
    "TIPO_PLANO": "1",  # 1 = Saúde
    "DELAY_ENTRE_REQUESTS": 2,
    "SALVAR_HTML_DEBUG": True,
    "HTML_DEBUG_DIR": "html_debug",
    "MODO_TESTE": False,
    "MAX_PLANOS_TESTE": 3,
}

# URLs
BASE_URL = "https://app.simuladoronline.com"
LOGIN_URL = f"{BASE_URL}/login_check"
TABELA_URL = f"{BASE_URL}/tabela/"
OPES_URL = f"{BASE_URL}/tabela/opes"


# =============================================================================
# ESTRUTURAS DE DADOS
# =============================================================================


@dataclass
class PlanoLista:
    """Plano como aparece na listagem (pode conter múltiplos IDs)."""
    codigos: str
    nome_grupo: str
    operadora: str
    modalidade: Optional[str] = None
    logo_url: Optional[str] = None
    data_atualizacao: Optional[str] = None


@dataclass
class PlanoExtraido:
    """Plano individual extraído do HTML da tabela."""
    codigo: str
    nome: str
    operadora: str
    linha: Optional[str] = None
    coparticipacao: Optional[str] = None
    acomodacao: Optional[str] = None
    modalidade: Optional[str] = None
    abrangencia: Optional[str] = None


@dataclass
class Preco:
    faixa_etaria: str
    valor: Decimal
    faixa_vidas: Optional[str] = None
    acomodacao: Optional[str] = None


@dataclass
class Carencia:
    procedimento: str
    dias: Optional[int]
    observacao: Optional[str] = None
    faixa_vidas: Optional[str] = None


@dataclass
class RedeCredenciada:
    tipo: str
    nome: str
    endereco: Optional[str] = None
    bairro: Optional[str] = None  # Armazena zona (Zona Sul, Outras Regiões, etc.)
    cidade: Optional[str] = None


# =============================================================================
# PARSE DE FAIXA ETÁRIA
# =============================================================================
# Padrões reais do Simulador:
#   "0 a 18 anos"  → faixa_min=0,  faixa_max=18
#   "19 a 23 anos" → faixa_min=19, faixa_max=23
#   "+ de 59 anos"  → faixa_min=59, faixa_max=999
#
# Ref: https://docs.python.org/3/library/re.html

_RE_FAIXA_RANGE = re.compile(r"(\d+)\s*a\s*(\d+)")
_RE_FAIXA_MAIS = re.compile(r"\+\s*de\s*(\d+)")


def parse_faixa_etaria(faixa: str) -> Tuple[Optional[int], Optional[int]]:
    """Converte texto de faixa etária em (faixa_min, faixa_max)."""
    if not faixa:
        return None, None
    match = _RE_FAIXA_RANGE.search(faixa)
    if match:
        return int(match.group(1)), int(match.group(2))
    match = _RE_FAIXA_MAIS.search(faixa)
    if match:
        return int(match.group(1)), 999
    return None, None


# =============================================================================
# PARSE DE REDE CREDENCIADA (v4 — corrigido)
# =============================================================================
# Estrutura do HTML do Simulador Online:
#   <strong>Cidade - Zona</strong><br/>
#   NOME_PRESTADOR - H/ HP/ M/<br/>
#
# Flags reais (da legenda do HTML):
#   PS=Pronto Socorro, PSI=PS Infantil, PA=Pronto Atendimento,
#   PSO=PS Ortopédico, H=Internação, HP=Internação Pediátrica, M=Maternidade
#
# Ref: https://www.crummy.com/software/BeautifulSoup/bs4/doc/#going-down

_RE_FLAGS = re.compile(
    r"\s+-\s+"
    r"(?:PSO|PSI|PS|PA|HP|H|M)\s*/?"
    r"(?:\s*(?:PSO|PSI|PS|PA|HP|H|M)\s*/?)*"
    r"(?:\s*-\s*INCLUSIVE:.*)?"
)

_RE_SUB_ESPECIALIDADE = re.compile(
    r"^(Hospital\s+Cirurgia|Hospital\s+Cardiol|"
    r"Pronto\s+Socorro|Pronto\s+Atendimento)",
    re.I,
)


def _eh_sub_especialidade(texto: str) -> bool:
    return bool(_RE_SUB_ESPECIALIDADE.match(texto.strip()))


def _limpar_nome_prestador(nome: str) -> str:
    nome = _RE_FLAGS.split(nome)[0].strip()
    nome = nome.rstrip(".").strip()
    return nome


def _parse_cidade_zona(texto: str) -> Tuple[Optional[str], Optional[str]]:
    partes = texto.split(" - ", 1)
    cidade = partes[0].strip()
    zona = partes[1].strip() if len(partes) > 1 else None
    return cidade, zona


# =============================================================================
# SCHEMA SQLite (espelhado do db.py do Kalashnikov)
# =============================================================================

SQLITE_SCHEMA_PRODUTO = """
CREATE TABLE IF NOT EXISTS operadoras (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT    NOT NULL UNIQUE,
    logo_url    TEXT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS planos (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    operadora_id     INTEGER,
    codigo_externo   TEXT    UNIQUE,
    nome             TEXT    NOT NULL,
    linha            TEXT,
    coparticipacao   TEXT,
    acomodacao       TEXT,
    modalidade       TEXT,
    abrangencia      TEXT,
    segmento         TEXT,
    data_atualizacao DATE,
    created_at       TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (operadora_id) REFERENCES operadoras(id)
);

CREATE TABLE IF NOT EXISTS precos (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    plano_id     INTEGER,
    faixa_etaria TEXT    NOT NULL,
    faixa_min    INTEGER,
    faixa_max    INTEGER,
    faixa_vidas  TEXT    NOT NULL DEFAULT '',
    valor        REAL,
    created_at   TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE(plano_id, faixa_etaria, faixa_vidas),
    FOREIGN KEY (plano_id) REFERENCES planos(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS carencias (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    plano_id      INTEGER,
    procedimento  TEXT    NOT NULL,
    faixa_vidas   TEXT,
    dias          INTEGER,
    observacao    TEXT,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (plano_id) REFERENCES planos(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS rede_credenciada (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    plano_id   INTEGER,
    tipo       TEXT,
    nome       TEXT    NOT NULL,
    endereco   TEXT,
    bairro     TEXT,
    cidade     TEXT,
    created_at TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (plano_id) REFERENCES planos(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS informacoes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    plano_id   INTEGER,
    tipo       TEXT    NOT NULL,
    conteudo   TEXT,
    created_at TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (plano_id) REFERENCES planos(id) ON DELETE CASCADE
);
"""

SQLITE_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_planos_operadora     ON planos(operadora_id);
CREATE INDEX IF NOT EXISTS idx_planos_acomodacao    ON planos(acomodacao);
CREATE INDEX IF NOT EXISTS idx_precos_plano         ON precos(plano_id);
CREATE INDEX IF NOT EXISTS idx_precos_faixa         ON precos(faixa_etaria);
CREATE INDEX IF NOT EXISTS idx_precos_faixa_idade   ON precos(plano_id, faixa_min, faixa_max);
CREATE INDEX IF NOT EXISTS idx_carencias_plano      ON carencias(plano_id);
CREATE INDEX IF NOT EXISTS idx_carencias_proc       ON carencias(procedimento);
CREATE INDEX IF NOT EXISTS idx_rede_plano           ON rede_credenciada(plano_id);
CREATE INDEX IF NOT EXISTS idx_rede_cidade          ON rede_credenciada(cidade);
CREATE INDEX IF NOT EXISTS idx_rede_nome            ON rede_credenciada(nome);
CREATE INDEX IF NOT EXISTS idx_rede_tipo            ON rede_credenciada(tipo);
CREATE INDEX IF NOT EXISTS idx_info_plano           ON informacoes(plano_id);
CREATE INDEX IF NOT EXISTS idx_info_tipo            ON informacoes(tipo);
"""

TABELAS_PRODUTO = [
    "precos", "carencias", "rede_credenciada", "informacoes", "planos", "operadoras"
]


# =============================================================================
# CLASSE PRINCIPAL
# =============================================================================


class SimuladorExtractor:
    def __init__(self, config: dict):
        self.config = config
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        self.csrf_token = None
        self.db_conn: Optional[sqlite3.Connection] = None

    # =========================================================================
    # BANCO DE DADOS — SQLite
    # =========================================================================

    def conectar_db(self):
        """
        Conecta ao SQLite com PRAGMAs otimizados para carga em batch.
        Ref: https://docs.python.org/3/library/sqlite3.html
        Ref: https://www.sqlite.org/pragma.html
        """
        db_path = Path(self.config["SQLITE_PATH"])
        db_path.parent.mkdir(parents=True, exist_ok=True)

        self.db_conn = sqlite3.connect(str(db_path))
        self.db_conn.execute("PRAGMA journal_mode=WAL")
        self.db_conn.execute("PRAGMA synchronous=NORMAL")
        self.db_conn.execute("PRAGMA foreign_keys=ON")
        self.db_conn.execute("PRAGMA cache_size=-64000")
        print(f"✓ Conectado ao SQLite: {db_path}")

    def preparar_schema(self):
        """Apaga tabelas de produto e recria do zero."""
        print("  Limpando tabelas de produto...")
        for tabela in TABELAS_PRODUTO:
            self.db_conn.execute(f"DROP TABLE IF EXISTS {tabela}")
        self.db_conn.commit()

        print("  Criando schema...")
        self.db_conn.executescript(SQLITE_SCHEMA_PRODUTO)
        self.db_conn.commit()
        print("✓ Schema pronto")

    def criar_indexes(self):
        """Cria índices APÓS toda a carga (performance)."""
        self.db_conn.executescript(SQLITE_INDEXES)
        self.db_conn.commit()
        print("✓ Índices criados")

    def fechar_db(self):
        if self.db_conn:
            self.db_conn.close()

    # =========================================================================
    # LOGIN E NAVEGAÇÃO
    # =========================================================================

    def obter_csrf_token(self, html: str) -> Optional[str]:
        """Extrai token CSRF do HTML."""
        soup = BeautifulSoup(html, "html.parser")
        token_input = soup.find("input", {"name": re.compile(r"_token|csrf", re.I)})
        if token_input:
            return token_input.get("value")
        meta = soup.find("meta", {"name": "csrf-token"})
        if meta:
            return meta.get("content")
        return None

    def fazer_login(self) -> bool:
        """Realiza login no Simulador Online."""
        print("Fazendo login...")

        resp = self.session.get(f"{BASE_URL}/login")
        if resp.status_code != 200:
            print(f"✗ Erro ao acessar página de login: {resp.status_code}")
            return False

        self.csrf_token = self.obter_csrf_token(resp.text)
        if not self.csrf_token:
            print("✗ Não foi possível obter token CSRF")
            return False

        payload = {
            "login[usuario]": self.config["SIMULADOR_USUARIO"],
            "login[senha]": self.config["SIMULADOR_SENHA"],
            "login[_token]": self.csrf_token,
        }

        resp = self.session.post(LOGIN_URL, data=payload, allow_redirects=True)

        if "inicio" in resp.url or "Bem-vindo" in resp.text:
            print("✓ Login realizado com sucesso")
            self.csrf_token = self.obter_csrf_token(resp.text)
            return True
        else:
            print("✗ Falha no login")
            return False

    def listar_planos(self) -> List[PlanoLista]:
        """Lista todos os grupos de planos disponíveis."""
        print("Listando planos disponíveis...")

        resp = self.session.get(TABELA_URL)
        self.csrf_token = self.obter_csrf_token(resp.text)

        payload = {
            "tabela[tiposTabela][]": self.config["TIPO_TABELA"],
            "tabela[tiposPlano][]": self.config["TIPO_PLANO"],
            "tabela[filtros][abrangencia]": "",
            "tabela[filtros][tipoOperadora]": "",
            "tabela[filtros][segmento]": "",
            "tabela[filtros][fatormoder]": "",
            "tabela[info][]": ["6", "1", "2", "3", "4", "5"],
            "tabela[regiao]": self.config["REGIAO"],
            "tabela[adesao][opes]": "",
            "tabela[adesao][administradora]": "",
            "tabela[adesao][entidade]": "",
            "tabela[adesao][profissao]": "",
            "tabela[_token]": self.csrf_token,
        }

        resp = self.session.post(OPES_URL, data=payload)

        if resp.status_code != 200:
            print(f"✗ Erro ao listar planos: {resp.status_code}")
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        planos = []

        for label in soup.find_all("label", class_="beautyCheck"):
            input_elem = label.find("input", {"name": "tabela[tabelas][]"})
            if not input_elem:
                continue

            codigos = input_elem.get("value", "")

            text_div = label.find("div", class_="text")
            if not text_div:
                continue

            nome_completo = text_div.get_text(separator=" ", strip=True)
            nome_parts = nome_completo.split(" - ")
            operadora = nome_parts[0] if nome_parts else ""

            modalidade_elem = text_div.find("b", class_="fz-8")
            modalidade = modalidade_elem.get_text(strip=True) if modalidade_elem else ""

            data_elem = text_div.find("i", class_="fz-7")
            data_atualizacao = data_elem.get_text(strip=True) if data_elem else None

            logo_elem = label.find("b", class_="img")
            logo_url = None
            if logo_elem and logo_elem.get("style"):
                match = re.search(r"url\('([^']+)'\)", logo_elem.get("style"))
                if match:
                    logo_url = match.group(1)

            plano = PlanoLista(
                codigos=codigos,
                nome_grupo=nome_completo,
                operadora=operadora,
                modalidade=modalidade,
                logo_url=logo_url,
                data_atualizacao=data_atualizacao,
            )
            planos.append(plano)

        print(f"✓ Encontrados {len(planos)} grupos de planos")
        return planos

    def extrair_html(self, plano: PlanoLista) -> Optional[str]:
        """Faz requisição para gerar tabela de um plano."""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")

        resp = self.session.get(TABELA_URL)
        self.csrf_token = self.obter_csrf_token(resp.text)

        payload = {
            "tabela[tiposTabela][]": self.config["TIPO_TABELA"],
            "tabela[tiposPlano][]": self.config["TIPO_PLANO"],
            "tabela[filtros][abrangencia]": "",
            "tabela[filtros][tipoOperadora]": "",
            "tabela[filtros][segmento]": "",
            "tabela[filtros][fatormoder]": "",
            "tabela[info][]": ["6", "1", "2", "3", "4", "5"],
            "tabela[regiao]": self.config["REGIAO"],
            "tabela[adesao][opes]": "",
            "tabela[adesao][administradora]": "",
            "tabela[adesao][entidade]": "",
            "tabela[adesao][profissao]": "",
            "tabela[tabelas][]": plano.codigos,
            "tabela[_token]": self.csrf_token,
        }

        url = f"{TABELA_URL}?{timestamp}"
        resp = self.session.post(url, data=payload)

        if resp.status_code != 200:
            print(f"✗ Erro ao gerar tabela: {resp.status_code}")
            return None

        if self.config.get("SALVAR_HTML_DEBUG"):
            debug_dir = self.config.get("HTML_DEBUG_DIR", "html_debug")
            os.makedirs(debug_dir, exist_ok=True)
            codigo_safe = plano.codigos.replace(",", "_")[:50]
            filename = f"{debug_dir}/{timestamp}_{codigo_safe}.html"
            with open(filename, "w", encoding="utf-8") as f:
                f.write(resp.text)
            print(f"    [DEBUG] HTML salvo em {filename}")

        return resp.text

    # =========================================================================
    # PARSERS
    # =========================================================================

    def extrair_codigo_plano(self, nome_coluna: str) -> Optional[str]:
        """Extrai código do plano. Ex: 'EFETIVO IV (TRWE)' → 'TRWE'"""
        match = re.search(r"\(([A-Z0-9]+)\)", nome_coluna)
        if match:
            return match.group(1)
        return None

    def inferir_caracteristicas(self, nome: str, acomodacao: str = None) -> dict:
        """Infere características do plano a partir do nome."""
        caracteristicas = {
            "linha": None,
            "coparticipacao": None,
            "acomodacao": acomodacao,
            "abrangencia": None,
        }

        nome_upper = nome.upper()

        if "BRONZE" in nome_upper:
            caracteristicas["linha"] = "Bronze"
        elif "PRATA" in nome_upper:
            caracteristicas["linha"] = "Prata"
        elif "OURO" in nome_upper:
            caracteristicas["linha"] = "Ouro"
        elif "PLATINUM" in nome_upper:
            caracteristicas["linha"] = "Platinum"

        if "SEM COPART" in nome_upper:
            caracteristicas["coparticipacao"] = "Sem"
        elif "COPART" in nome_upper:
            if "30%" in nome:
                caracteristicas["coparticipacao"] = "30%"
            elif "PARCIAL" in nome_upper:
                caracteristicas["coparticipacao"] = "Parcial"
            else:
                caracteristicas["coparticipacao"] = "Com"

        if "NACIONAL" in nome_upper:
            caracteristicas["abrangencia"] = "Nacional"
        elif "REGIONAL" in nome_upper or "ESTADUAL" in nome_upper:
            caracteristicas["abrangencia"] = "Regional"

        return caracteristicas

    def parsear_tabelas_precos(
        self, soup: BeautifulSoup, plano_lista: PlanoLista
    ) -> Dict[str, List[Preco]]:
        """Parseia tabelas de preços. Retorna {codigo_plano: [precos]}."""
        precos_por_plano = {}

        acomodacao_atual = None
        faixa_vidas_atual = None

        for element in soup.descendants:
            if hasattr(element, "get_text"):
                text = element.get_text(strip=True)
                match_vidas = re.search(r"(\d+)\s*[àa]\s*(\d+)\s*vidas", text, re.I)
                if match_vidas:
                    faixa_vidas_atual = (
                        f"{match_vidas.group(1)} a {match_vidas.group(2)} vidas"
                    )

        for table in soup.find_all("table"):
            table_text = table.get_text()

            if "R$" not in table_text:
                continue

            rows = table.find_all("tr")
            if len(rows) < 2:
                continue

            first_row_text = rows[0].get_text(strip=True).upper()
            if "ENFERMARIA" in first_row_text:
                acomodacao_atual = "Enfermaria"
            elif "APARTAMENTO" in first_row_text or "QUARTO" in first_row_text:
                acomodacao_atual = "Apartamento"

            header_row = None
            header_idx = 0
            for idx, row in enumerate(rows):
                cells = row.find_all("td")
                cell_texts = [c.get_text(strip=True) for c in cells]
                if any("Faixa" in t or "Tipo" in t for t in cell_texts):
                    header_row = row
                    header_idx = idx
                    break

            if not header_row:
                continue

            header_cells = header_row.find_all("td")

            colunas = {}
            for col_idx, cell in enumerate(header_cells):
                nome_coluna = cell.get_text(strip=True)
                if nome_coluna in ["Faixa Etária", "Tipo", ""]:
                    continue

                codigo = self.extrair_codigo_plano(nome_coluna)
                if not codigo:
                    codigo = re.sub(r"[^A-Za-z0-9]", "_", nome_coluna)[:50]

                if codigo:
                    colunas[col_idx] = {
                        "codigo": codigo,
                        "nome": nome_coluna,
                        "acomodacao": acomodacao_atual,
                    }

            for row in rows[header_idx + 1 :]:
                cells = row.find_all("td")
                if len(cells) < 2:
                    continue

                faixa_etaria = cells[0].get_text(strip=True)
                if "anos" not in faixa_etaria.lower():
                    continue

                for col_idx, info in colunas.items():
                    if col_idx >= len(cells):
                        continue

                    valor_text = (
                        cells[col_idx]
                        .get_text(strip=True)
                        .replace("R$", "")
                        .replace(".", "")
                        .replace(",", ".")
                        .strip()
                    )

                    try:
                        valor = Decimal(valor_text)
                    except Exception:
                        continue

                    codigo = info["codigo"]
                    if codigo not in precos_por_plano:
                        precos_por_plano[codigo] = []

                    preco = Preco(
                        faixa_etaria=faixa_etaria,
                        valor=valor,
                        faixa_vidas=faixa_vidas_atual,
                        acomodacao=info["acomodacao"],
                    )
                    precos_por_plano[codigo].append(preco)

        return precos_por_plano

    def parsear_carencias(self, soup: BeautifulSoup) -> List[Carencia]:
        """Extrai carências das tabelas HTML."""
        carencias = []

        for table in soup.find_all("table"):
            text = table.get_text()
            if "CARÊNCIA" not in text.upper() and "Urgências" not in text:
                continue

            rows = table.find_all("tr")

            faixas_vidas = []
            if rows:
                header = rows[0].find_all("td")
                for cell in header[1:]:
                    txt = cell.get_text(strip=True)
                    match = re.search(r"(\d+)\s*[àa]\s*(\d+)\s*[Vv]idas", txt)
                    if match:
                        faixas_vidas.append(
                            f"{match.group(1)} a {match.group(2)} vidas"
                        )
                    else:
                        faixas_vidas.append(None)

            for row in rows[1:]:
                cells = row.find_all("td")
                if len(cells) < 2:
                    continue

                procedimento = cells[0].get_text(strip=True)
                if not procedimento or procedimento.upper() in [
                    "ITENS", "PROCEDIMENTOS", "GRUPOS", "",
                ]:
                    continue

                for idx, cell in enumerate(cells[1:]):
                    texto = cell.get_text(strip=True)
                    match = re.search(r"(\d+)\s*(dias?|horas?)", texto, re.I)
                    if match:
                        dias = int(match.group(1))
                        faixa = faixas_vidas[idx] if idx < len(faixas_vidas) else None

                        carencias.append(
                            Carencia(
                                procedimento=procedimento,
                                dias=dias,
                                observacao=texto if texto != f"{dias} dias" else None,
                                faixa_vidas=faixa,
                            )
                        )
                        break

        return carencias

    def parsear_rede(self, soup: BeautifulSoup) -> Dict[str, List[RedeCredenciada]]:
        """
        Extrai rede credenciada — v4 com cidade e zona.

        Estratégia: iterar pelos filhos de <div class="fz-7">,
        rastreando <strong> como headers de localização e NavigableString
        como nomes de prestadores.

        Ref: https://www.crummy.com/software/BeautifulSoup/bs4/doc/#going-down
        """
        rede_por_plano = {}

        for table in soup.find_all("table"):
            text = table.get_text()
            if not re.search(
                r"Hospitais\s*\(\d+\)|Laboratórios\s*\(\d+\)|Clin[íi]cas\s*\(\d+\)",
                text,
            ):
                continue

            rows = table.find_all("tr")
            plano_atual = None
            tipo_atual = None
            cidade_sticky = None
            zona_sticky = None

            for row in rows:
                cells = row.find_all("td")
                if not cells:
                    continue

                # Nome do plano — <span class="fz-11">AMIL BRONZE RJ</span>
                span = row.find("span", class_="fz-11")
                if span:
                    plano_nome = span.get_text(strip=True)
                    plano_nome = re.sub(r"\s*\(\+.*\)", "", plano_nome).strip()
                    plano_atual = re.sub(r"[^A-Za-z0-9]", "_", plano_nome)[:50]
                    if plano_atual not in rede_por_plano:
                        rede_por_plano[plano_atual] = []
                    cidade_sticky = None
                    zona_sticky = None
                    continue

                # Tipo: <strong>Hospitais</strong> (31)
                first_text = cells[0].get_text(strip=True)
                tipo_match = re.match(
                    r"(Hospitais|Laboratórios|Clin[íi]cas)\s*\(\d+\)", first_text
                )
                if tipo_match:
                    tipo_raw = tipo_match.group(1)
                    if tipo_raw.startswith("Clin"):
                        tipo_atual = "Clínica"
                    elif tipo_raw == "Hospitais":
                        tipo_atual = "Hospital"
                    elif tipo_raw == "Laboratórios":
                        tipo_atual = "Laboratório"
                    cidade_sticky = None
                    zona_sticky = None
                    continue

                if not plano_atual or not tipo_atual:
                    continue

                # Células com prestadores — <div class="fz-7">
                for cell in cells:
                    div = cell.find("div", class_="fz-7")
                    if not div:
                        continue

                    cidade_atual = cidade_sticky
                    zona_atual = zona_sticky

                    for child in div.children:
                        if isinstance(child, Tag):
                            if child.name == "strong":
                                header_text = child.get_text(strip=True)
                                cidade_atual, zona_atual = _parse_cidade_zona(
                                    header_text
                                )
                                cidade_sticky = cidade_atual
                                zona_sticky = zona_atual
                        elif isinstance(child, NavigableString):
                            texto = str(child).strip()
                            if not texto:
                                continue

                            for linha in texto.split("\n"):
                                linha = linha.strip()
                                if not linha:
                                    continue
                                if _eh_sub_especialidade(linha):
                                    continue

                                nome = _limpar_nome_prestador(linha)

                                if nome and len(nome) >= 3:
                                    rede_por_plano[plano_atual].append(
                                        RedeCredenciada(
                                            tipo=tipo_atual,
                                            nome=nome,
                                            cidade=cidade_atual,
                                            bairro=zona_atual,
                                        )
                                    )

        return rede_por_plano

    def parsear_informacoes(self, soup: BeautifulSoup) -> Dict[str, str]:
        """Extrai textos informativos (reembolso, regras, etc.)."""
        informacoes = {}

        for table in soup.find_all("table"):
            text = table.get_text(separator=" ", strip=True)

            if "REEMBOLSO" in text.upper():
                if "ESPECÍFICO" in text.upper():
                    informacoes["reembolso_especifico"] = text
                elif "COMPLETO" in text.upper():
                    informacoes["reembolso_completo"] = text
                else:
                    informacoes["reembolso"] = text
            elif "ATENÇÃO" in text.upper() and "REEMBOLSO" in text.upper():
                informacoes["regras_reembolso"] = text
            elif "DOCUMENTO" in text.upper() or "CONTRATAÇÃO" in text.upper():
                informacoes["documentos"] = text

        return informacoes

    # =========================================================================
    # PERSISTÊNCIA — SQLite
    # =========================================================================

    def salvar_operadora(self, nome: str, logo_url: Optional[str] = None) -> int:
        """
        Salva operadora com INSERT OR IGNORE + UPDATE.
        Retorna id.
        Ref: https://docs.python.org/3/library/sqlite3.html
        """
        cur = self.db_conn.execute(
            "INSERT OR IGNORE INTO operadoras (nome, logo_url) VALUES (?, ?)",
            (nome, logo_url),
        )

        if cur.lastrowid and cur.rowcount > 0:
            return cur.lastrowid

        # Já existia — buscar id e atualizar logo se necessário
        row = self.db_conn.execute(
            "SELECT id FROM operadoras WHERE nome = ?", (nome,)
        ).fetchone()
        if logo_url:
            self.db_conn.execute(
                "UPDATE operadoras SET logo_url = COALESCE(?, logo_url) WHERE nome = ?",
                (logo_url, nome),
            )
        return row[0]

    def salvar_plano(
        self,
        plano: PlanoExtraido,
        operadora_id: int,
        modalidade: str = None,
        data_atualizacao: str = None,
    ) -> int:
        """Salva plano. Retorna id."""
        data_conv = None
        if data_atualizacao:
            try:
                data_conv = datetime.strptime(data_atualizacao, "%d/%m/%Y").strftime(
                    "%Y-%m-%d"
                )
            except Exception:
                pass

        # Tentar inserir
        cur = self.db_conn.execute(
            "INSERT OR IGNORE INTO planos "
            "(operadora_id, codigo_externo, nome, linha, coparticipacao, "
            " acomodacao, modalidade, abrangencia, segmento, data_atualizacao) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                operadora_id, plano.codigo, plano.nome, plano.linha,
                plano.coparticipacao, plano.acomodacao, modalidade,
                plano.abrangencia, "PME/Empresarial", data_conv,
            ),
        )

        if cur.lastrowid and cur.rowcount > 0:
            return cur.lastrowid

        # Já existia — atualizar e buscar id
        self.db_conn.execute(
            "UPDATE planos SET nome=?, linha=?, coparticipacao=?, acomodacao=?, "
            "modalidade=?, abrangencia=?, data_atualizacao=? "
            "WHERE codigo_externo=?",
            (
                plano.nome, plano.linha, plano.coparticipacao, plano.acomodacao,
                modalidade, plano.abrangencia, data_conv, plano.codigo,
            ),
        )
        row = self.db_conn.execute(
            "SELECT id FROM planos WHERE codigo_externo = ?", (plano.codigo,)
        ).fetchone()
        return row[0]

    def salvar_precos(self, plano_id: int, precos: List[Preco]):
        """Salva preços com faixa_min/faixa_max parseados."""
        if not precos:
            return

        self.db_conn.execute("DELETE FROM precos WHERE plano_id = ?", (plano_id,))

        # Deduplicar por (faixa_etaria, faixa_vidas)
        precos_unicos = {}
        for p in precos:
            chave = (p.faixa_etaria, p.faixa_vidas)
            if chave not in precos_unicos:
                precos_unicos[chave] = p.valor

        values = []
        for (faixa, vidas), valor in precos_unicos.items():
            faixa_min, faixa_max = parse_faixa_etaria(faixa)
            values.append((
                plano_id, faixa, faixa_min, faixa_max,
                vidas or "", float(valor),
            ))

        if values:
            self.db_conn.executemany(
                "INSERT INTO precos "
                "(plano_id, faixa_etaria, faixa_min, faixa_max, faixa_vidas, valor) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                values,
            )

    def salvar_carencias(self, plano_id: int, carencias: List[Carencia]):
        """Salva carências do plano."""
        if not carencias:
            return

        self.db_conn.execute("DELETE FROM carencias WHERE plano_id = ?", (plano_id,))

        carencias_unicas = {}
        for c in carencias:
            chave = (c.procedimento, c.faixa_vidas)
            if chave not in carencias_unicas:
                carencias_unicas[chave] = (c.dias, c.observacao)

        values = [
            (plano_id, proc, fv, dias, obs)
            for (proc, fv), (dias, obs) in carencias_unicas.items()
        ]
        if values:
            self.db_conn.executemany(
                "INSERT INTO carencias "
                "(plano_id, procedimento, faixa_vidas, dias, observacao) "
                "VALUES (?, ?, ?, ?, ?)",
                values,
            )

    def salvar_rede(self, plano_id: int, rede: List[RedeCredenciada]):
        """Salva rede credenciada com cidade e zona."""
        if not rede:
            return

        self.db_conn.execute(
            "DELETE FROM rede_credenciada WHERE plano_id = ?", (plano_id,)
        )

        values = [
            (plano_id, r.tipo, r.nome, r.endereco, r.bairro, r.cidade)
            for r in rede
        ]
        if values:
            self.db_conn.executemany(
                "INSERT INTO rede_credenciada "
                "(plano_id, tipo, nome, endereco, bairro, cidade) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                values,
            )

    def salvar_informacoes(self, plano_id: int, informacoes: Dict[str, str]):
        """Salva informações textuais do plano."""
        if not informacoes:
            return

        self.db_conn.execute(
            "DELETE FROM informacoes WHERE plano_id = ?", (plano_id,)
        )

        for tipo, conteudo in informacoes.items():
            self.db_conn.execute(
                "INSERT INTO informacoes (plano_id, tipo, conteudo) VALUES (?, ?, ?)",
                (plano_id, tipo, conteudo),
            )

    # =========================================================================
    # PROCESSAMENTO
    # =========================================================================

    def processar_plano(self, plano_lista: PlanoLista):
        """Processa um grupo de planos (uma requisição)."""
        html = self.extrair_html(plano_lista)
        if not html:
            return 0

        soup = BeautifulSoup(html, "html.parser")

        precos_por_plano = self.parsear_tabelas_precos(soup, plano_lista)
        carencias = self.parsear_carencias(soup)
        rede_por_plano = self.parsear_rede(soup)
        informacoes = self.parsear_informacoes(soup)

        operadora_id = self.salvar_operadora(
            plano_lista.operadora, plano_lista.logo_url
        )

        planos_salvos = 0

        for codigo, precos in precos_por_plano.items():
            nome_plano = codigo
            acomodacao = None
            for p in precos:
                if p.acomodacao:
                    acomodacao = p.acomodacao
                    break

            for table in soup.find_all("table"):
                for cell in table.find_all("td"):
                    cell_text = cell.get_text(strip=True)
                    if f"({codigo})" in cell_text:
                        nome_plano = cell_text
                        break

            caract = self.inferir_caracteristicas(nome_plano, acomodacao)

            plano = PlanoExtraido(
                codigo=codigo,
                nome=nome_plano,
                operadora=plano_lista.operadora,
                linha=caract["linha"],
                coparticipacao=caract["coparticipacao"],
                acomodacao=caract["acomodacao"],
                abrangencia=caract["abrangencia"],
            )

            try:
                plano_id = self.salvar_plano(
                    plano, operadora_id,
                    plano_lista.modalidade,
                    plano_lista.data_atualizacao,
                )

                rede_plano = rede_por_plano.get(codigo, [])

                self.salvar_precos(plano_id, precos)
                self.salvar_carencias(plano_id, carencias)
                self.salvar_rede(plano_id, rede_plano)
                self.salvar_informacoes(plano_id, informacoes)

                planos_salvos += 1

            except Exception as e:
                print(f"    ✗ Erro salvando plano {codigo}: {e}")

        self.db_conn.commit()
        return planos_salvos

    # =========================================================================
    # EXECUÇÃO
    # =========================================================================

    def imprimir_estatisticas(self):
        """Mostra estatísticas do banco após extração."""
        print("\nEstatísticas:")
        for tabela in ["operadoras", "planos", "precos", "carencias",
                       "rede_credenciada", "informacoes"]:
            count = self.db_conn.execute(
                f"SELECT COUNT(*) FROM {tabela}"
            ).fetchone()[0]
            print(f"  {tabela:<20}: {count}")

        # Estatísticas extras da rede
        com_cidade = self.db_conn.execute(
            "SELECT COUNT(*) FROM rede_credenciada "
            "WHERE cidade IS NOT NULL AND trim(cidade) != ''"
        ).fetchone()[0]
        total_rede = self.db_conn.execute(
            "SELECT COUNT(*) FROM rede_credenciada"
        ).fetchone()[0]
        if total_rede > 0:
            pct = 100 * com_cidade / total_rede
            print(f"\n  Rede com cidade: {com_cidade}/{total_rede} ({pct:.1f}%)")

        # Cidades únicas
        cidades = self.db_conn.execute(
            "SELECT DISTINCT cidade FROM rede_credenciada "
            "WHERE cidade IS NOT NULL ORDER BY cidade"
        ).fetchall()
        if cidades:
            print(f"  Cidades únicas: {len(cidades)}")

        # Preços sem faixa parseada
        sem_faixa = self.db_conn.execute(
            "SELECT COUNT(*) FROM precos WHERE faixa_min IS NULL"
        ).fetchone()[0]
        if sem_faixa > 0:
            print(f"  ⚠ Preços sem faixa_min/faixa_max: {sem_faixa}")
        else:
            print("  ✓ Todos os preços com faixa_min/faixa_max")

        # Integrity check
        result = self.db_conn.execute("PRAGMA integrity_check").fetchone()[0]
        print(f"  integrity_check: {result}")

    def executar(self):
        """Executa extração completa."""
        print("=" * 60)
        print("EXTRATOR DE PLANOS DE SAÚDE — SIMULADOR ONLINE → SQLite v3.0")
        print("=" * 60)

        try:
            self.conectar_db()
            self.preparar_schema()

            if not self.fazer_login():
                return

            planos_lista = self.listar_planos()
            if not planos_lista:
                print("Nenhum plano encontrado")
                return

            if self.config.get("MODO_TESTE"):
                max_planos = self.config.get("MAX_PLANOS_TESTE", 3)
                planos_lista = planos_lista[:max_planos]
                print(
                    f"\n⚠ MODO TESTE ATIVO — Processando apenas {len(planos_lista)} grupos"
                )

            print(f"\nProcessando {len(planos_lista)} grupos de planos...")
            print("-" * 60)

            total_planos = 0

            for i, plano_lista in enumerate(planos_lista):
                print(f"\n[{i+1}/{len(planos_lista)}] {plano_lista.nome_grupo[:50]}...")

                planos_salvos = self.processar_plano(plano_lista)
                total_planos += planos_salvos

                print(f"    ✓ {planos_salvos} planos extraídos")

                if i < len(planos_lista) - 1:
                    time.sleep(self.config["DELAY_ENTRE_REQUESTS"])

            # Criar índices após toda a carga
            self.criar_indexes()

            print("\n" + "=" * 60)
            print("✓ EXTRAÇÃO CONCLUÍDA COM SUCESSO")
            print("=" * 60)

            self.imprimir_estatisticas()

        except Exception as e:
            print(f"\n✗ ERRO: {e}")
            import traceback
            traceback.print_exc()
        finally:
            self.fechar_db()


if __name__ == "__main__":
    extractor = SimuladorExtractor(CONFIG)
    extractor.executar()
