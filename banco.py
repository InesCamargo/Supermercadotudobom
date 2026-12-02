import sqlite3

conexao = sqlite3.connect("tudobom.db")

conexao.execute("""
    CREATE TABLE IF NOT EXISTS clientes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        endereco TEXT,
        cpf TEXT UNIQUE,
        telefone TEXT,
        email TEXT UNIQUE
        
    )
""")

conexao.execute("""
    CREATE TABLE IF NOT EXISTS produtos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        preco REAL NOT NULL,
        estoque INTEGER NOT NULL DEFAULT 0
    )
""")

conexao.execute("""
    CREATE TABLE IF NOT EXISTS funcionarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        endereco TEXT,
        cpf TEXT UNIQUE,
        telefone TEXT,
        email TEXT NOT NULL UNIQUE,
        senha_hash TEXT NOT NULL,
        cargo TEXT NOT NULL CHECK (cargo IN ('admin', 'gerente', 'caixa')),
        ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1))
    )
""")
conexao.execute("""
    CREATE TABLE IF NOT EXISTS vendas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cliente_id INTEGER,
        funcionario_id INTEGER,
        data_venda DATETIME NOT NULL,
        subtotal DECIMAL(10,2) NOT NULL,
        desconto DECIMAL(10,2) DEFAULT 0,
        valor_total DECIMAL(10,2) NOT NULL,
        forma_pagamento TEXT NOT NULL,
        pontos_gerados INTEGER DEFAULT 0,
        cartao_supermercado BOOLEAN DEFAULT 0,
        status TEXT DEFAULT 'Concluída',
        FOREIGN KEY(cliente_id) REFERENCES clientes(id),
        FOREIGN KEY(funcionario_id) REFERENCES funcionarios(id)
    )
""")
conexao.execute("""
    CREATE TABLE IF NOT EXISTS itens_venda (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        venda_id INTEGER NOT NULL,
        produto_id INTEGER NOT NULL,
        quantidade INTEGER NOT NULL,
        preco_unitario DECIMAL(10,2) NOT NULL,
        subtotal DECIMAL(10,2) NOT NULL,
        FOREIGN KEY (venda_id) REFERENCES vendas(id),
        FOREIGN KEY (produto_id) REFERENCES produtos(id)
    )
""")
conexao.execute("""
    CREATE TABLE IF NOT EXISTS movimentacoes_cartao (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cartao_id INTEGER NOT NULL,
        venda_id INTEGER NOT NULL,
        valor DECIMAL(10,2) NOT NULL,
        data_movimentacao DATETIME NOT NULL,
        descricao TEXT,
        FOREIGN KEY (cartao_id) REFERENCES cartoes_credito(id),
        FOREIGN KEY (venda_id) REFERENCES vendas(id)
    )
""")
conexao.execute("""
    CREATE TABLE IF NOT EXISTS faturas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cartao_id INTEGER NOT NULL,
        data_fechamento DATE NOT NULL,
        data_vencimento DATE NOT NULL,
        valor_total DECIMAL(10,2) DEFAULT 0,
        status TEXT DEFAULT 'Aberta',
        FOREIGN KEY (cartao_id) REFERENCES cartoes_credito(id)
    )
""")
conexao.execute("""
    CREATE TABLE IF NOT EXISTS cartoes_credito (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cliente_id INTEGER NOT NULL,
        numero_cartao TEXT UNIQUE NOT NULL,
        senha_hash TEXT,
        limite_credito DECIMAL(10,2) NOT NULL,
        limite_disponivel DECIMAL(10,2) NOT NULL,
        data_emissao DATE NOT NULL,
        data_validade DATE NOT NULL,
        status TEXT DEFAULT 'Ativo',
        FOREIGN KEY (cliente_id) REFERENCES clientes(id)
    )
""")
conexao.execute("""
    CREATE TABLE IF NOT EXISTS movimentacoes_pontos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cliente_id INTEGER NOT NULL,
        venda_id INTEGER,
        tipo TEXT NOT NULL,
        pontos INTEGER NOT NULL,
        data_movimentacao DATETIME NOT NULL,
        descricao TEXT,
        FOREIGN KEY (cliente_id) REFERENCES clientes(id),
        FOREIGN KEY (venda_id) REFERENCES vendas(id)
    )
""")
conexao.execute("""
    CREATE TABLE IF NOT EXISTS programa_pontos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cliente_id INTEGER NOT NULL UNIQUE,
        saldo_pontos INTEGER DEFAULT 0,
        nivel_cliente TEXT DEFAULT 'Bronze',
        FOREIGN KEY (cliente_id) REFERENCES clientes(id)
    )
""")
conexao.execute("""
    CREATE TABLE IF NOT EXISTS recompensas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        descricao TEXT,
        pontos_necessarios INTEGER NOT NULL,
        ativo BOOLEAN DEFAULT 1
    )
""")

# Migração: adiciona colunas que faltam em bancos criados por versões antigas deste script
def garantir_coluna(tabela, coluna, definicao):
    colunas = [linha[1] for linha in conexao.execute(f"PRAGMA table_info({tabela})")]
    if coluna not in colunas:
        conexao.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {definicao}")

for tabela in ("clientes", "funcionarios"):
    garantir_coluna(tabela, "endereco", "TEXT")
    garantir_coluna(tabela, "cpf", "TEXT")
    garantir_coluna(tabela, "telefone", "TEXT")

garantir_coluna("vendas", "funcionario_id", "INTEGER")
garantir_coluna("vendas", "subtotal", "DECIMAL(10,2)")
garantir_coluna("vendas", "desconto", "DECIMAL(10,2) DEFAULT 0")
garantir_coluna("cartoes_credito", "senha_hash", "TEXT")

# UNIQUE não pode ser adicionado via ALTER TABLE, então usamos índices únicos
conexao.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_clientes_cpf ON clientes(cpf)")
conexao.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_funcionarios_cpf ON funcionarios(cpf)")

conexao.commit()
conexao.close()

print("Banco e tabelas prontos!")