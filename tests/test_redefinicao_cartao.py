import json
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import uvicorn

import api


class ConexaoTeste(sqlite3.Connection):
    def __exit__(self, tipo, valor, traceback):
        try:
            return super().__exit__(tipo, valor, traceback)
        finally:
            self.close()


class RedefinicaoCartaoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        cls.banco_anterior = api.CAMINHO_BANCO
        cls.conectar_anterior = api.conectar
        api.CAMINHO_BANCO = Path(cls.pasta.name) / "tudobom.db"
        def conectar_teste():
            conexao = sqlite3.connect(api.CAMINHO_BANCO, factory=ConexaoTeste)
            conexao.row_factory = sqlite3.Row
            conexao.execute("PRAGMA foreign_keys = ON")
            return conexao
        api.conectar = conectar_teste
        subprocess.run(
            [sys.executable, str(Path(api.__file__).parent / "banco.py")],
            cwd=cls.pasta.name,
            check=True,
            capture_output=True,
        )
        with closing(sqlite3.connect(api.CAMINHO_BANCO)) as conexao, conexao:
            conexao.execute("INSERT INTO clientes (id, nome) VALUES (1, 'Cliente')")
            conexao.execute(
                "INSERT INTO produtos (id, nome, preco, estoque) VALUES (1, 'Produto', 10, 5)"
            )
            for id_, cargo in enumerate(("admin", "gerente", "caixa"), 1):
                conexao.execute(
                    """INSERT INTO funcionarios (id, nome, email, senha_hash, cargo)
                       VALUES (?, ?, ?, ?, ?)""",
                    (id_, cargo, f"{cargo}@teste.local", sha256(b"senha-antiga").hexdigest(), cargo),
                )
            conexao.execute(
                """INSERT INTO cartoes_credito
                   (cliente_id, numero_cartao, senha_hash, limite_credito,
                    limite_disponivel, data_emissao, data_validade)
                   VALUES (1, '1', ?, 100, 100, '2026-01-01', '2030-01-01')""",
                (sha256(b"1234").hexdigest(),),
            )
        cls.socket = socket.socket()
        cls.socket.bind(("127.0.0.1", 0))
        cls.socket.listen()
        cls.url = f"http://127.0.0.1:{cls.socket.getsockname()[1]}"
        cls.server = uvicorn.Server(uvicorn.Config(api.app, log_level="error"))
        cls.thread = threading.Thread(
            target=cls.server.run, kwargs={"sockets": [cls.socket]}, daemon=True
        )
        cls.thread.start()
        for _ in range(100):
            if cls.server.started:
                break
            time.sleep(0.05)
        if not cls.server.started:
            raise RuntimeError("Servidor de teste não iniciou")

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=10)
        cls.socket.close()
        api.CAMINHO_BANCO = cls.banco_anterior
        api.conectar = cls.conectar_anterior
        api.sessoes.clear()
        cls.pasta.cleanup()

    def requisitar(self, caminho, dados=None, token=None, metodo=None):
        headers = {}
        if dados is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        requisicao = Request(
            self.url + caminho,
            data=json.dumps(dados).encode() if dados is not None else None,
            headers=headers,
            method=metodo,
        )
        try:
            with urlopen(requisicao, timeout=10) as resposta:
                corpo = resposta.read()
                return resposta.status, json.loads(corpo) if corpo else None
        except HTTPError as erro:
            with erro:
                return erro.code, json.loads(erro.read())

    def test_autorizacao_redefinicao_e_pagamento(self):
        criar = {"nome": "Outro", "email": "outro@teste.local", "senha": "1234", "cargo": "gerente"}
        self.assertEqual(self.requisitar("/funcionarios", criar)[0], 401)
        self.assertEqual(self.requisitar("/funcionarios/1", metodo="DELETE")[0], 401)

        def login(cargo):
            status, resposta = self.requisitar(
                "/login", {"email": f"{cargo}@teste.local", "senha": "senha-antiga"}
            )
            self.assertEqual(status, 200)
            return resposta["token"]

        caixa = login("caixa")
        self.assertEqual(self.requisitar("/funcionarios", criar, caixa)[0], 403)
        admin = login("admin")
        self.assertEqual(self.requisitar("/funcionarios", token=admin)[0], 200)
        self.assertEqual(self.requisitar("/funcionarios", criar, admin)[0], 201)
        self.assertEqual(self.requisitar("/logout", {}, admin)[0], 200)
        self.assertEqual(self.requisitar("/funcionarios", token=admin)[0], 401)

        dados = {
            "email_autorizador": "gerente@teste.local",
            "senha_autorizador": "senha-antiga",
            "senha": "nova1234",
        }
        caminho = "/clientes/1/cartao/redefinir-senha"
        self.assertEqual(self.requisitar(caminho, {**dados, "senha_autorizador": "errada"})[0], 401)
        self.assertEqual(self.requisitar(caminho, {**dados, "email_autorizador": "caixa@teste.local"})[0], 403)
        self.assertEqual(self.requisitar(caminho, {**dados, "senha": "12345678"})[0], 422)
        self.assertEqual(self.requisitar("/clientes/999/cartao/redefinir-senha", dados)[0], 404)
        with closing(sqlite3.connect(api.CAMINHO_BANCO)) as conexao, conexao:
            conexao.execute("UPDATE funcionarios SET ativo = 0 WHERE cargo = 'gerente'")
        self.assertEqual(self.requisitar(caminho, dados)[0], 401)
        with closing(sqlite3.connect(api.CAMINHO_BANCO)) as conexao, conexao:
            conexao.execute("UPDATE funcionarios SET ativo = 1 WHERE cargo = 'gerente'")
        self.assertEqual(self.requisitar(caminho, dados)[0], 200)

        venda = {
            "itens": [{"produto_id": 1, "quantidade": 1}],
            "cliente_id": 1,
            "forma_pagamento": "cartao_supermercado",
            "senha_cartao": "1234",
        }
        status, resposta = self.requisitar("/vendas", venda)
        self.assertEqual(status, 401)
        self.assertEqual(resposta["detail"], "Senha Incorreta")
        status, resposta = self.requisitar("/vendas", {**venda, "senha_cartao": "nova1234"})
        self.assertEqual(status, 201)
        self.assertEqual(resposta["valor_total"], 10)
        with closing(sqlite3.connect(api.CAMINHO_BANCO)) as conexao, conexao:
            hash_salvo, limite = conexao.execute(
                "SELECT senha_hash, limite_disponivel FROM cartoes_credito WHERE cliente_id = 1"
            ).fetchone()
            self.assertTrue(hash_salvo.startswith("pbkdf2_sha256$"))
            self.assertEqual(limite, 90)
            self.assertEqual(conexao.execute("SELECT COUNT(*) FROM vendas").fetchone()[0], 1)

        self.assertEqual(self.requisitar(caminho, {**dados, "email_autorizador": "admin@teste.local"})[0], 200)

    def test_exclusao_de_cadastros_com_e_sem_vinculos(self):
        cliente = {"nome": "Cliente sem vínculo"}
        produto = {"nome": "Produto sem vínculo", "preco": 3, "estoque": 2}
        status, cliente_criado = self.requisitar("/clientes", cliente)
        self.assertEqual(status, 201)
        status, produto_criado = self.requisitar("/produtos", produto)
        self.assertEqual(status, 201)
        self.assertEqual(
            self.requisitar(f"/clientes/{cliente_criado['id']}", metodo="DELETE")[0], 204
        )
        self.assertEqual(
            self.requisitar(f"/produtos/{produto_criado['id']}", metodo="DELETE")[0], 204
        )

        status, resposta = self.requisitar("/clientes/1", metodo="DELETE")
        self.assertEqual(status, 409)
        self.assertIn("vinculados", resposta["detail"])
        with closing(sqlite3.connect(api.CAMINHO_BANCO)) as conexao, conexao:
            conexao.execute(
                """INSERT INTO vendas
                   (id, data_venda, subtotal, valor_total, forma_pagamento)
                   VALUES (999, '2026-01-01', 10, 10, 'dinheiro')"""
            )
            conexao.execute(
                """INSERT INTO itens_venda
                   (venda_id, produto_id, quantidade, preco_unitario, subtotal)
                   VALUES (999, 1, 1, 10, 10)"""
            )
        status, resposta = self.requisitar("/produtos/1", metodo="DELETE")
        self.assertEqual(status, 409)
        self.assertIn("vinculado", resposta["detail"])

    def test_atualizacao_e_desativacao_de_funcionario(self):
        _, resposta = self.requisitar(
            "/login", {"email": "admin@teste.local", "senha": "senha-antiga"}
        )
        admin = resposta["token"]
        _, resposta = self.requisitar(
            "/login", {"email": "caixa@teste.local", "senha": "senha-antiga"}
        )
        caixa = resposta["token"]
        dados_criacao = {
            "nome": "Funcionário teste",
            "email": "edicao@teste.local",
            "senha": "senha-original",
            "cargo": "caixa",
            "cpf": "987",
        }
        status, criado = self.requisitar("/funcionarios", dados_criacao, admin)
        self.assertEqual(status, 201)
        caminho = f"/funcionarios/{criado['id']}"
        dados = {
            "nome": "Funcionário atualizado",
            "email": dados_criacao["email"],
            "cargo": "gerente",
            "cpf": "987",
            "ativo": True,
        }
        self.assertEqual(self.requisitar(caminho, dados, metodo="PUT")[0], 401)
        self.assertEqual(self.requisitar(caminho, dados, caixa, metodo="PUT")[0], 403)
        self.assertEqual(self.requisitar("/funcionarios/9999", dados, admin, metodo="PUT")[0], 404)
        self.assertEqual(
            self.requisitar(caminho, {**dados, "email": "admin@teste.local"}, admin, metodo="PUT")[0],
            409,
        )
        status, atualizado = self.requisitar(caminho, dados, admin, metodo="PUT")
        self.assertEqual(status, 200)
        self.assertEqual(atualizado["cargo"], "gerente")
        self.assertNotIn("senha", atualizado)
        self.assertNotIn("senha_hash", atualizado)
        self.assertEqual(
            self.requisitar("/login", {"email": dados["email"], "senha": "senha-original"})[0],
            200,
        )
        self.assertEqual(
            self.requisitar(caminho, {**dados, "senha": "123"}, admin, metodo="PUT")[0], 422
        )
        self.assertEqual(
            self.requisitar(caminho, {**dados, "senha": "senha-nova"}, admin, metodo="PUT")[0],
            200,
        )
        self.assertEqual(
            self.requisitar("/login", {"email": dados["email"], "senha": "senha-original"})[0],
            401,
        )
        self.assertEqual(
            self.requisitar("/login", {"email": dados["email"], "senha": "senha-nova"})[0],
            200,
        )
        self.assertEqual(self.requisitar(caminho, token=admin, metodo="DELETE")[0], 204)
        self.assertEqual(
            self.requisitar("/login", {"email": dados["email"], "senha": "senha-nova"})[0],
            401,
        )
        self.assertEqual(self.requisitar(caminho, dados, admin, metodo="PUT")[0], 200)
        self.assertEqual(
            self.requisitar("/login", {"email": dados["email"], "senha": "senha-nova"})[0],
            200,
        )
