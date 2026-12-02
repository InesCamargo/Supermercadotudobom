import sqlite3

conexao = sqlite3.connect("tudobom.db")

tabelas = conexao.execute("""
    SELECT name
    FROM sqlite_master
    WHERE type = 'table'
    ORDER BY name
""").fetchall()

print("Tabelas:", [tabela[0] for tabela in tabelas])

produtos = conexao.execute("""
    SELECT id, nome, preco, estoque
    FROM produtos
""").fetchall()

for id, nome, preco, estoque in produtos:
    print(f"{id}: {nome} | R$ {preco:.2f} | estoque: {estoque}")

conexao.close()