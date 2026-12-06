import sqlite3

caminho_db = r'C:\atrator\tabelas\atrator.db'

try:
    conn = sqlite3.connect(caminho_db)
    cursor = conn.cursor()

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tabelas = cursor.fetchall()

    print(f"=== BANCO ATRATOR: {len(tabelas)} tabelas encontradas ===\n")

    for tabela in tabelas:
        nome = tabela[0]
        cursor.execute(f"SELECT sql FROM sqlite_master WHERE type='table' AND name='{nome}';")
        schema = cursor.fetchone()
        if schema:
            print(f"--- {nome} ---")
            print(schema[0])
            print()

    print("\n=== RESUMO DE COLUNAS ===\n")
    for tabela in tabelas:
        nome = tabela[0]
        cursor.execute(f"PRAGMA table_info({nome});")
        colunas = cursor.fetchall()
        print(f"Tabela: {nome}")
        for col in colunas:
            print(f"   - {col[1]} ({col[2]})")
        print()

    conn.close()
except Exception as e:
    print(f"Erro: {e}")