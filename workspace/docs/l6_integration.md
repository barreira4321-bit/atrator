# Integração da Camada L6: Validação de Domínio

## 1. Visão Geral e Ordem de Execução
A camada L6 atua como o **gate de realidade do negócio**. Ela valida se os dados extraídos e normalizados pelas camadas anteriores possuem correspondência real no domínio (tabelas de preços, operadoras e rede).

**Fluxo no `chat.py`:**
`L0 (Sessão)` → `L1 (PII Mask)` → `L2 (PII Val)` → `L3 (Slot Extraction)` → `L4 (State Machine)` → `L5 (SQL Grounding)` → **`L6 (Domain Validation)`** → `LLM Response Generation`

## 2. Como o `chat.py` chama a L6
A chamada deve ser feita após a L5 consolidar os slots, passando o dicionário de slots e o `trace_id` da sessão para auditoria.
