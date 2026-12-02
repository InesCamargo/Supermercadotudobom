"""API do Supermercado Tudo Bom.

Para rodar:
    uvicorn api:app --reload

Documentação automática em http://localhost:8000/docs
"""

import random
import secrets
import sqlite3
import time
from datetime import date, datetime, timedelta
from hashlib import pbkdf2_hmac, sha256
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, field_validator

CAMINHO_BANCO = Path(__file__).parent / "tudobom.db"

app = FastAPI(title="API Supermercado Tudo Bom", version="1.0.0")

# Libera o frontend (Vite) para chamar a API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def conectar():
    conexao = sqlite3.connect(CAMINHO_BANCO)
    conexao.row_factory = sqlite3.Row
    conexao.execute("PRAGMA foreign_keys = ON")
    return conexao


def gerar_hash_senha(senha: str) -> str:
    salt = secrets.token_hex(16)
    derivado = pbkdf2_hmac("sha256", senha.encode(), salt.encode(), 600_000)
    return f"pbkdf2_sha256${salt}${derivado.hex()}"


def conferir_senha(senha: str, hash_salvo: str | None) -> bool:
    if not hash_salvo:
        return False
    partes = hash_salvo.split("$")
    if len(partes) == 3 and partes[0] == "pbkdf2_sha256":
        derivado = pbkdf2_hmac("sha256", senha.encode(), partes[1].encode(), 600_000)
        return secrets.compare_digest(derivado.hex(), partes[2])
    return secrets.compare_digest(sha256(senha.encode()).hexdigest(), hash_salvo)


# ---------- Modelos (validação dos dados de entrada) ----------

class ClienteEntrada(BaseModel):
    nome: str = Field(min_length=1)
    endereco: str | None = None
    cpf: str | None = None
    telefone: str | None = None
    email: str | None = None


class ProdutoEntrada(BaseModel):
    nome: str = Field(min_length=1)
    preco: float = Field(ge=0)
    estoque: int = Field(ge=0, default=0)


class FuncionarioEntrada(BaseModel):
    nome: str = Field(min_length=1)
    email: str = Field(min_length=3)
    senha: str = Field(min_length=4)
    cargo: Literal["admin", "gerente", "caixa"]
    endereco: str | None = None
    cpf: str | None = None
    telefone: str | None = None


class FuncionarioAtualizacao(BaseModel):
    nome: str = Field(min_length=1)
    email: str = Field(min_length=3)
    senha: str | None = Field(default=None, min_length=4)
    cargo: Literal["admin", "gerente", "caixa"]
    ativo: bool
    endereco: str | None = None
    cpf: str | None = None
    telefone: str | None = None


class ItemVendaEntrada(BaseModel):
    produto_id: int
    quantidade: int = Field(ge=1)


class VendaEntrada(BaseModel):
    itens: list[ItemVendaEntrada] = Field(min_length=1)
    cliente_id: int | None = None
    funcionario_id: int | None = None
    forma_pagamento: Literal["dinheiro", "cartao_supermercado"] = "dinheiro"
    senha_cartao: str | None = None
    desconto: float = Field(ge=0, default=0)


class SenhaCartaoEntrada(BaseModel):
    senha: str = Field(
        description="A senha deve ter pelo menos 8 caracteres, incluindo letras e números."
    )

    @field_validator("senha")
    @classmethod
    def validar_senha(cls, senha: str) -> str:
        if (
            len(senha) < 8
            or not any(caractere.isalpha() for caractere in senha)
            or not any(caractere.isdecimal() for caractere in senha)
        ):
            raise ValueError(
                "A senha deve ter pelo menos 8 caracteres, incluindo letras e números."
            )
        return senha


class CartaoEntrada(SenhaCartaoEntrada):
    limite_credito: float = Field(gt=0)


class RedefinirSenhaCartaoEntrada(SenhaCartaoEntrada):
    email_autorizador: str
    senha_autorizador: str


class LoginEntrada(BaseModel):
    email: str
    senha: str


# ---------- Rotas: Login ----------

autenticacao_bearer = HTTPBearer(auto_error=False)
sessoes = {}
trava_sessoes = Lock()


def autenticar_funcionario(conexao, dados: LoginEntrada):
    funcionario = conexao.execute(
        """SELECT id, nome, email, cargo, senha_hash FROM funcionarios
           WHERE email = ? AND ativo = 1""",
        (dados.email,),
    ).fetchone()
    if funcionario is None or not conferir_senha(dados.senha, funcionario["senha_hash"]):
        raise HTTPException(status_code=401, detail="E-mail ou senha inválidos")
    return funcionario


def exigir_admin(
    credenciais: HTTPAuthorizationCredentials | None = Depends(autenticacao_bearer),
):
    if credenciais is None:
        raise HTTPException(status_code=401, detail="Faça login como administrador")
    with trava_sessoes:
        sessao = sessoes.get(credenciais.credentials)
        if sessao is not None and sessao[1] <= time.monotonic():
            del sessoes[credenciais.credentials]
            sessao = None
    if sessao is None:
        raise HTTPException(status_code=401, detail="Sessão inválida ou expirada")
    with conectar() as conexao:
        funcionario = conexao.execute(
            "SELECT id, cargo FROM funcionarios WHERE id = ? AND ativo = 1",
            (sessao[0],),
        ).fetchone()
    if funcionario is None or funcionario["cargo"] != "admin":
        raise HTTPException(status_code=403, detail="Acesso restrito ao administrador")
    return funcionario["id"]


@app.post("/login")
def login(dados: LoginEntrada):
    with conectar() as conexao:
        funcionario = autenticar_funcionario(conexao, dados)
        if not funcionario["senha_hash"].startswith("pbkdf2_sha256$"):
            conexao.execute(
                "UPDATE funcionarios SET senha_hash = ? WHERE id = ?",
                (gerar_hash_senha(dados.senha), funcionario["id"]),
            )
    token = secrets.token_urlsafe(32)
    with trava_sessoes:
        agora = time.monotonic()
        expiradas = [chave for chave, sessao in sessoes.items() if sessao[1] <= agora]
        for chave in expiradas:
            del sessoes[chave]
        sessoes[token] = (funcionario["id"], agora + 8 * 60 * 60)
    return {
        "id": funcionario["id"],
        "nome": funcionario["nome"],
        "email": funcionario["email"],
        "cargo": funcionario["cargo"],
        "token": token,
    }


@app.post("/logout")
def logout(credenciais: HTTPAuthorizationCredentials | None = Depends(autenticacao_bearer)):
    if credenciais is None:
        raise HTTPException(status_code=401, detail="Faça login")
    with trava_sessoes:
        sessoes.pop(credenciais.credentials, None)
    return {"detail": "Sessão encerrada"}


# ---------- Rotas: Clientes ----------

CAMPOS_CLIENTE_COM_PONTOS = """c.*, COALESCE(p.saldo_pontos, 0) AS saldo_pontos,
    COALESCE(p.nivel_cliente, 'Bronze') AS nivel_cliente"""


def calcular_nivel(saldo):
    # Bronze até 99, Prata de 100 a 499, Ouro a partir de 500 pontos
    if saldo >= 500:
        return "Ouro"
    if saldo >= 100:
        return "Prata"
    return "Bronze"


@app.get("/clientes")
def listar_clientes():
    with conectar() as conexao:
        linhas = conexao.execute(
            f"""SELECT {CAMPOS_CLIENTE_COM_PONTOS}
                FROM clientes c
                LEFT JOIN programa_pontos p ON p.cliente_id = c.id
                ORDER BY c.nome"""
        ).fetchall()
    return [dict(linha) for linha in linhas]


@app.get("/clientes/{cliente_id}")
def buscar_cliente(cliente_id: int):
    with conectar() as conexao:
        linha = conexao.execute(
            f"""SELECT {CAMPOS_CLIENTE_COM_PONTOS}
                FROM clientes c
                LEFT JOIN programa_pontos p ON p.cliente_id = c.id
                WHERE c.id = ?""",
            (cliente_id,),
        ).fetchone()
    if linha is None:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")
    return dict(linha)


@app.get("/clientes/{cliente_id}/pontos")
def extrato_pontos(cliente_id: int):
    with conectar() as conexao:
        cliente = conexao.execute(
            f"""SELECT {CAMPOS_CLIENTE_COM_PONTOS}
                FROM clientes c
                LEFT JOIN programa_pontos p ON p.cliente_id = c.id
                WHERE c.id = ?""",
            (cliente_id,),
        ).fetchone()
        if cliente is None:
            raise HTTPException(status_code=404, detail="Cliente não encontrado")
        movimentacoes = conexao.execute(
            """SELECT id, venda_id, tipo, pontos, data_movimentacao, descricao
               FROM movimentacoes_pontos
               WHERE cliente_id = ?
               ORDER BY data_movimentacao DESC""",
            (cliente_id,),
        ).fetchall()
    return {
        "cliente_id": cliente_id,
        "nome": cliente["nome"],
        "saldo_pontos": cliente["saldo_pontos"],
        "nivel_cliente": cliente["nivel_cliente"],
        "movimentacoes": [dict(linha) for linha in movimentacoes],
    }


@app.post("/clientes", status_code=201)
def criar_cliente(cliente: ClienteEntrada):
    try:
        with conectar() as conexao:
            cursor = conexao.execute(
                """INSERT INTO clientes (nome, endereco, cpf, telefone, email)
                   VALUES (?, ?, ?, ?, ?)""",
                (cliente.nome, cliente.endereco, cliente.cpf,
                 cliente.telefone, cliente.email),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="CPF ou e-mail já cadastrado")
    return {
        "id": cursor.lastrowid,
        **cliente.model_dump(),
        "saldo_pontos": 0,
        "nivel_cliente": "Bronze",
    }


@app.put("/clientes/{cliente_id}")
def atualizar_cliente(cliente_id: int, cliente: ClienteEntrada):
    try:
        with conectar() as conexao:
            cursor = conexao.execute(
                """UPDATE clientes
                   SET nome = ?, endereco = ?, cpf = ?, telefone = ?, email = ?
                   WHERE id = ?""",
                (cliente.nome, cliente.endereco, cliente.cpf,
                 cliente.telefone, cliente.email, cliente_id),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="CPF ou e-mail já cadastrado")
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")
    return {"id": cliente_id, **cliente.model_dump()}


@app.delete("/clientes/{cliente_id}", status_code=204)
def excluir_cliente(cliente_id: int):
    try:
        with conectar() as conexao:
            cursor = conexao.execute("DELETE FROM clientes WHERE id = ?", (cliente_id,))
    except sqlite3.IntegrityError as erro:
        if str(erro) != "FOREIGN KEY constraint failed":
            raise
        raise HTTPException(
            status_code=409,
            detail="Não é possível excluir um cliente com cartão, vendas ou pontos vinculados.",
        ) from erro
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")


# ---------- Rotas: Produtos ----------

@app.get("/produtos")
def listar_produtos():
    with conectar() as conexao:
        linhas = conexao.execute("SELECT * FROM produtos ORDER BY nome").fetchall()
    return [dict(linha) for linha in linhas]


@app.get("/produtos/{produto_id}")
def buscar_produto(produto_id: int):
    with conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM produtos WHERE id = ?", (produto_id,)
        ).fetchone()
    if linha is None:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    return dict(linha)


@app.post("/produtos", status_code=201)
def criar_produto(produto: ProdutoEntrada):
    with conectar() as conexao:
        cursor = conexao.execute(
            "INSERT INTO produtos (nome, preco, estoque) VALUES (?, ?, ?)",
            (produto.nome, produto.preco, produto.estoque),
        )
    return {"id": cursor.lastrowid, **produto.model_dump()}


@app.put("/produtos/{produto_id}")
def atualizar_produto(produto_id: int, produto: ProdutoEntrada):
    with conectar() as conexao:
        cursor = conexao.execute(
            "UPDATE produtos SET nome = ?, preco = ?, estoque = ? WHERE id = ?",
            (produto.nome, produto.preco, produto.estoque, produto_id),
        )
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    return {"id": produto_id, **produto.model_dump()}


@app.delete("/produtos/{produto_id}", status_code=204)
def excluir_produto(produto_id: int):
    try:
        with conectar() as conexao:
            cursor = conexao.execute("DELETE FROM produtos WHERE id = ?", (produto_id,))
    except sqlite3.IntegrityError as erro:
        if str(erro) != "FOREIGN KEY constraint failed":
            raise
        raise HTTPException(
            status_code=409,
            detail="Não é possível excluir um produto vinculado a vendas.",
        ) from erro
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Produto não encontrado")


# ---------- Rotas: Funcionários ----------

CAMPOS_FUNCIONARIO = "id, nome, endereco, cpf, telefone, email, cargo, ativo"


@app.get("/funcionarios", dependencies=[Depends(exigir_admin)])
def listar_funcionarios():
    with conectar() as conexao:
        linhas = conexao.execute(
            f"SELECT {CAMPOS_FUNCIONARIO} FROM funcionarios ORDER BY nome"
        ).fetchall()
    return [dict(linha) for linha in linhas]


@app.get("/funcionarios/{funcionario_id}", dependencies=[Depends(exigir_admin)])
def buscar_funcionario(funcionario_id: int):
    with conectar() as conexao:
        linha = conexao.execute(
            f"SELECT {CAMPOS_FUNCIONARIO} FROM funcionarios WHERE id = ?",
            (funcionario_id,),
        ).fetchone()
    if linha is None:
        raise HTTPException(status_code=404, detail="Funcionário não encontrado")
    return dict(linha)


@app.post("/funcionarios", status_code=201, dependencies=[Depends(exigir_admin)])
def criar_funcionario(funcionario: FuncionarioEntrada):
    senha_hash = gerar_hash_senha(funcionario.senha)
    try:
        with conectar() as conexao:
            cursor = conexao.execute(
                """INSERT INTO funcionarios
                   (nome, endereco, cpf, telefone, email, senha_hash, cargo)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (funcionario.nome, funcionario.endereco, funcionario.cpf,
                 funcionario.telefone, funcionario.email, senha_hash,
                 funcionario.cargo),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="CPF ou e-mail já cadastrado")
    dados = funcionario.model_dump(exclude={"senha"})
    return {"id": cursor.lastrowid, **dados}


@app.put("/funcionarios/{funcionario_id}", dependencies=[Depends(exigir_admin)])
def atualizar_funcionario(funcionario_id: int, funcionario: FuncionarioAtualizacao):
    senha_hash = gerar_hash_senha(funcionario.senha) if funcionario.senha is not None else None
    try:
        with conectar() as conexao:
            cursor = conexao.execute(
                """UPDATE funcionarios
                   SET nome = ?, endereco = ?, cpf = ?, telefone = ?, email = ?,
                       cargo = ?, ativo = ?, senha_hash = COALESCE(?, senha_hash)
                   WHERE id = ?""",
                (funcionario.nome, funcionario.endereco, funcionario.cpf,
                 funcionario.telefone, funcionario.email, funcionario.cargo,
                 funcionario.ativo, senha_hash, funcionario_id),
            )
    except sqlite3.IntegrityError as erro:
        if "UNIQUE constraint failed" not in str(erro):
            raise
        raise HTTPException(status_code=409, detail="CPF ou e-mail já cadastrado") from erro
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Funcionário não encontrado")
    return {"id": funcionario_id, **funcionario.model_dump(exclude={"senha"})}


@app.delete("/funcionarios/{funcionario_id}", status_code=204, dependencies=[Depends(exigir_admin)])
def excluir_funcionario(funcionario_id: int):
    # Desativa em vez de apagar, para preservar o histórico de vendas
    with conectar() as conexao:
        cursor = conexao.execute(
            "UPDATE funcionarios SET ativo = 0 WHERE id = ?", (funcionario_id,)
        )
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Funcionário não encontrado")


# ---------- Rotas: Cartão do supermercado ----------

@app.get("/cartoes")
def listar_cartoes():
    with conectar() as conexao:
        linhas = conexao.execute(
            """SELECT c.id, c.cliente_id, cl.nome AS cliente, c.numero_cartao,
                      c.limite_credito, c.limite_disponivel, c.data_emissao,
                      c.data_validade, c.status
               FROM cartoes_credito c
               JOIN clientes cl ON cl.id = c.cliente_id
               ORDER BY cl.nome"""
        ).fetchall()
    return [dict(linha) for linha in linhas]


@app.post("/clientes/{cliente_id}/cartao", status_code=201)
def criar_cartao(cliente_id: int, cartao: CartaoEntrada):
    with conectar() as conexao:
        cliente = conexao.execute(
            "SELECT id FROM clientes WHERE id = ?", (cliente_id,)
        ).fetchone()
        if cliente is None:
            raise HTTPException(status_code=404, detail="Cliente não encontrado")

        existente = conexao.execute(
            "SELECT id FROM cartoes_credito WHERE cliente_id = ? AND status = 'Ativo'",
            (cliente_id,),
        ).fetchone()
        if existente is not None:
            raise HTTPException(
                status_code=409, detail="Este cliente já possui um cartão ativo"
            )

        numero_cartao = "5067" + "".join(
            str(random.randint(0, 9)) for _ in range(12)
        )
        hoje = date.today()
        cursor = conexao.execute(
            """INSERT INTO cartoes_credito
               (cliente_id, numero_cartao, senha_hash, limite_credito,
                limite_disponivel, data_emissao, data_validade)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (cliente_id, numero_cartao,
             gerar_hash_senha(cartao.senha), cartao.limite_credito,
             cartao.limite_credito, hoje.isoformat(),
             (hoje + timedelta(days=5 * 365)).isoformat()),
        )

    return {
        "id": cursor.lastrowid,
        "cliente_id": cliente_id,
        "numero_cartao": numero_cartao,
        "limite_credito": cartao.limite_credito,
        "limite_disponivel": cartao.limite_credito,
    }


@app.post("/clientes/{cliente_id}/cartao/redefinir-senha")
def redefinir_senha_cartao(cliente_id: int, dados: RedefinirSenhaCartaoEntrada):
    with conectar() as conexao:
        autorizador = autenticar_funcionario(
            conexao,
            LoginEntrada(email=dados.email_autorizador, senha=dados.senha_autorizador),
        )
        if autorizador["cargo"] not in ("gerente", "admin"):
            raise HTTPException(status_code=403, detail="Somente gerente ou administrador pode autorizar")
        if not autorizador["senha_hash"].startswith("pbkdf2_sha256$"):
            conexao.execute(
                "UPDATE funcionarios SET senha_hash = ? WHERE id = ?",
                (gerar_hash_senha(dados.senha_autorizador), autorizador["id"]),
            )
        cursor = conexao.execute(
            """UPDATE cartoes_credito SET senha_hash = ?
               WHERE cliente_id = ? AND status = 'Ativo'""",
            (gerar_hash_senha(dados.senha), cliente_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Cliente não possui cartão ativo")
    return {"detail": "Senha do cartão redefinida"}


# ---------- Rotas: Cliente do mês ----------

@app.get("/cliente-do-mes")
def cliente_do_mes():
    inicio_mes = date.today().replace(day=1).isoformat()
    with conectar() as conexao:
        # Zoeira oficial: se o Adalto comprou neste mês, ele é SEMPRE o cliente do mês
        adalto = conexao.execute(
            """SELECT c.id, c.nome, COUNT(v.id) AS compras,
                      ROUND(SUM(v.valor_total), 2) AS total_gasto
               FROM clientes c
               JOIN vendas v ON v.cliente_id = c.id
               WHERE c.nome LIKE '%adalto%' AND v.data_venda >= ?
                 AND v.status != 'Estornada'
               GROUP BY c.id
               LIMIT 1""",
            (inicio_mes,),
        ).fetchone()
        if adalto is not None:
            return {
                **dict(adalto),
                "avatar": "adalto",
                "motivo": "Fez sua primeira compra e já virou lenda do supermercado! 👑",
            }

        linha = conexao.execute(
            """SELECT c.id, c.nome, COUNT(v.id) AS compras,
                      ROUND(SUM(v.valor_total), 2) AS total_gasto
               FROM clientes c
               JOIN vendas v ON v.cliente_id = c.id
               WHERE v.data_venda >= ? AND v.status != 'Estornada'
               GROUP BY c.id
               ORDER BY total_gasto DESC
               LIMIT 1""",
            (inicio_mes,),
        ).fetchone()
    if linha is None:
        return None
    return {
        **dict(linha),
        "avatar": None,
        "motivo": "Maior valor em compras no mês",
    }


# ---------- Rotas: Vendas ----------

def buscar_itens_da_venda(conexao, venda_id):
    linhas = conexao.execute(
        """SELECT i.produto_id, p.nome AS produto, i.quantidade,
                  i.preco_unitario, i.subtotal
           FROM itens_venda i
           JOIN produtos p ON p.id = i.produto_id
           WHERE i.venda_id = ?""",
        (venda_id,),
    ).fetchall()
    return [dict(linha) for linha in linhas]


@app.get("/vendas")
def listar_vendas():
    with conectar() as conexao:
        vendas = [
            dict(linha)
            for linha in conexao.execute(
                """SELECT v.*, c.nome AS cliente
                   FROM vendas v
                   LEFT JOIN clientes c ON c.id = v.cliente_id
                   ORDER BY v.data_venda DESC"""
            )
        ]
        for venda in vendas:
            venda["itens"] = buscar_itens_da_venda(conexao, venda["id"])
    return vendas


@app.get("/vendas/{venda_id}")
def buscar_venda(venda_id: int):
    with conectar() as conexao:
        linha = conexao.execute(
            "SELECT * FROM vendas WHERE id = ?", (venda_id,)
        ).fetchone()
        if linha is None:
            raise HTTPException(status_code=404, detail="Venda não encontrada")
        venda = dict(linha)
        venda["itens"] = buscar_itens_da_venda(conexao, venda_id)
    return venda


@app.post("/vendas", status_code=201)
def registrar_venda(venda: VendaEntrada):
    # Soma quantidades caso o mesmo produto apareça mais de uma vez
    quantidades: dict[int, int] = {}
    for item in venda.itens:
        quantidades[item.produto_id] = (
            quantidades.get(item.produto_id, 0) + item.quantidade
        )

    with conectar() as conexao:
        itens_validados = []
        subtotal = 0.0
        for produto_id, quantidade in quantidades.items():
            produto = conexao.execute(
                "SELECT * FROM produtos WHERE id = ?", (produto_id,)
            ).fetchone()
            if produto is None:
                raise HTTPException(
                    status_code=404, detail=f"Produto {produto_id} não encontrado"
                )
            if quantidade > produto["estoque"]:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Estoque insuficiente de {produto['nome']}: "
                        f"restam {produto['estoque']} unidade(s)"
                    ),
                )
            subtotal_item = round(produto["preco"] * quantidade, 2)
            subtotal += subtotal_item
            itens_validados.append((produto, quantidade, subtotal_item))

        subtotal = round(subtotal, 2)
        valor_total = round(subtotal - venda.desconto, 2)
        if valor_total < 0:
            raise HTTPException(status_code=400, detail="Desconto maior que o subtotal")

        # Pagamento com o cartão do supermercado: valida o cartão e o limite
        cartao = None
        if venda.forma_pagamento == "cartao_supermercado":
            if venda.cliente_id is None:
                raise HTTPException(
                    status_code=400,
                    detail="Informe o cliente para pagar com o cartão do supermercado",
                )
            cartao = conexao.execute(
                "SELECT * FROM cartoes_credito WHERE cliente_id = ? AND status = 'Ativo'",
                (venda.cliente_id,),
            ).fetchone()
            if cartao is None:
                raise HTTPException(
                    status_code=400,
                    detail="Este cliente não possui cartão do supermercado ativo",
                )
            if not venda.senha_cartao:
                raise HTTPException(
                    status_code=400, detail="Informe a senha do cartão"
                )
            if not conferir_senha(venda.senha_cartao, cartao["senha_hash"]):
                raise HTTPException(status_code=401, detail="Senha Incorreta")
            if valor_total > cartao["limite_disponivel"]:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Limite insuficiente no cartão: disponível "
                        f"R$ {cartao['limite_disponivel']:.2f}"
                    ),
                )

        pontos = int(valor_total)  # 1 ponto por real gasto
        cursor = conexao.execute(
            """INSERT INTO vendas
               (cliente_id, funcionario_id, data_venda, subtotal, desconto,
                valor_total, forma_pagamento, pontos_gerados, cartao_supermercado)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (venda.cliente_id, venda.funcionario_id, datetime.now().isoformat(),
             subtotal, venda.desconto, valor_total, venda.forma_pagamento, pontos,
             1 if cartao is not None else 0),
        )
        venda_id = cursor.lastrowid

        limite_restante = None
        if cartao is not None:
            limite_restante = round(cartao["limite_disponivel"] - valor_total, 2)
            conexao.execute(
                "UPDATE cartoes_credito SET limite_disponivel = ? WHERE id = ?",
                (limite_restante, cartao["id"]),
            )
            conexao.execute(
                """INSERT INTO movimentacoes_cartao
                   (cartao_id, venda_id, valor, data_movimentacao, descricao)
                   VALUES (?, ?, ?, ?, ?)""",
                (cartao["id"], venda_id, valor_total,
                 datetime.now().isoformat(), f"Compra no supermercado — venda {venda_id}"),
            )

        # Credita os pontos do programa de fidelidade
        saldo_pontos = None
        nivel_cliente = None
        if venda.cliente_id is not None and pontos > 0:
            conexao.execute(
                """INSERT INTO programa_pontos (cliente_id, saldo_pontos)
                   VALUES (?, ?)
                   ON CONFLICT(cliente_id)
                   DO UPDATE SET saldo_pontos = saldo_pontos + excluded.saldo_pontos""",
                (venda.cliente_id, pontos),
            )
            saldo_pontos = conexao.execute(
                "SELECT saldo_pontos FROM programa_pontos WHERE cliente_id = ?",
                (venda.cliente_id,),
            ).fetchone()["saldo_pontos"]
            nivel_cliente = calcular_nivel(saldo_pontos)
            conexao.execute(
                "UPDATE programa_pontos SET nivel_cliente = ? WHERE cliente_id = ?",
                (nivel_cliente, venda.cliente_id),
            )
            conexao.execute(
                """INSERT INTO movimentacoes_pontos
                   (cliente_id, venda_id, tipo, pontos, data_movimentacao, descricao)
                   VALUES (?, ?, 'credito', ?, ?, ?)""",
                (venda.cliente_id, venda_id, pontos, datetime.now().isoformat(),
                 f"Pontos da venda {venda_id}"),
            )

        for produto, quantidade, subtotal_item in itens_validados:
            conexao.execute(
                """INSERT INTO itens_venda
                   (venda_id, produto_id, quantidade, preco_unitario, subtotal)
                   VALUES (?, ?, ?, ?, ?)""",
                (venda_id, produto["id"], quantidade, produto["preco"], subtotal_item),
            )
            conexao.execute(
                "UPDATE produtos SET estoque = estoque - ? WHERE id = ?",
                (quantidade, produto["id"]),
            )

    return {
        "id": venda_id,
        "itens": [
            {
                "produto_id": produto["id"],
                "produto": produto["nome"],
                "quantidade": quantidade,
                "preco_unitario": produto["preco"],
                "subtotal": subtotal_item,
            }
            for produto, quantidade, subtotal_item in itens_validados
        ],
        "subtotal": subtotal,
        "desconto": venda.desconto,
        "valor_total": valor_total,
        "forma_pagamento": venda.forma_pagamento,
        "limite_restante": limite_restante,
        "pontos_gerados": pontos,
        "saldo_pontos": saldo_pontos,
        "nivel_cliente": nivel_cliente,
    }


@app.post("/vendas/{venda_id}/estorno")
def estornar_venda(venda_id: int):
    with conectar() as conexao:
        venda = conexao.execute(
            "SELECT * FROM vendas WHERE id = ?", (venda_id,)
        ).fetchone()
        if venda is None:
            raise HTTPException(status_code=404, detail="Venda não encontrada")
        if venda["status"] == "Estornada":
            raise HTTPException(status_code=409, detail="Esta venda já foi estornada")

        agora = datetime.now().isoformat()

        # Devolve os produtos ao estoque
        itens = conexao.execute(
            "SELECT * FROM itens_venda WHERE venda_id = ?", (venda_id,)
        ).fetchall()
        for item in itens:
            conexao.execute(
                "UPDATE produtos SET estoque = estoque + ? WHERE id = ?",
                (item["quantidade"], item["produto_id"]),
            )

        # Devolve o valor ao limite do cartão do supermercado
        if venda["cartao_supermercado"]:
            movimentacao = conexao.execute(
                "SELECT cartao_id FROM movimentacoes_cartao WHERE venda_id = ? LIMIT 1",
                (venda_id,),
            ).fetchone()
            if movimentacao is not None:
                conexao.execute(
                    """UPDATE cartoes_credito
                       SET limite_disponivel = ROUND(limite_disponivel + ?, 2)
                       WHERE id = ?""",
                    (venda["valor_total"], movimentacao["cartao_id"]),
                )
                conexao.execute(
                    """INSERT INTO movimentacoes_cartao
                       (cartao_id, venda_id, valor, data_movimentacao, descricao)
                       VALUES (?, ?, ?, ?, ?)""",
                    (movimentacao["cartao_id"], venda_id, -venda["valor_total"],
                     agora, f"Estorno da venda {venda_id}"),
                )

        # Remove os pontos gerados pela venda
        if venda["cliente_id"] is not None and venda["pontos_gerados"] > 0:
            saldo_atual = conexao.execute(
                "SELECT saldo_pontos FROM programa_pontos WHERE cliente_id = ?",
                (venda["cliente_id"],),
            ).fetchone()
            if saldo_atual is not None:
                novo_saldo = max(0, saldo_atual["saldo_pontos"] - venda["pontos_gerados"])
                conexao.execute(
                    """UPDATE programa_pontos
                       SET saldo_pontos = ?, nivel_cliente = ?
                       WHERE cliente_id = ?""",
                    (novo_saldo, calcular_nivel(novo_saldo), venda["cliente_id"]),
                )
                conexao.execute(
                    """INSERT INTO movimentacoes_pontos
                       (cliente_id, venda_id, tipo, pontos, data_movimentacao, descricao)
                       VALUES (?, ?, 'estorno', ?, ?, ?)""",
                    (venda["cliente_id"], venda_id, -venda["pontos_gerados"],
                     agora, f"Estorno da venda {venda_id}"),
                )

        conexao.execute(
            "UPDATE vendas SET status = 'Estornada' WHERE id = ?", (venda_id,)
        )

    return {
        "id": venda_id,
        "status": "Estornada",
        "valor_estornado": venda["valor_total"],
    }
