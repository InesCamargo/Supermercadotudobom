# 🛒 Supermercado Tudo Bom

> **Sistema web de gestão de supermercado**  
> Projeto acadêmico Full Stack desenvolvido com Python, React e Vite.

O **Supermercado Tudo Bom** permite organizar clientes, produtos, cartões,
vendas e pontos de fidelidade em uma aplicação web. O frontend se comunica com
uma API Python, que valida as operações e armazena os dados em um banco SQLite.

## ✨ Funcionalidades

- Cadastro e consulta de clientes e produtos.
- Controle de estoque durante as vendas.
- Pagamento em dinheiro ou com cartão do supermercado.
- Validação de senha e limite disponível do cartão.
- Redefinição da senha do cartão autorizada por gerente ou administrador.
- Finalização da venda após a redefinição da senha.
- Histórico e estorno de vendas.
- Programa de pontos, níveis e consulta de saldo.
- Cadastro, consulta, edição e desativação de funcionários na área Admin. A
  desativação preserva o histórico e o cadastro pode ser reativado pela edição.
- Na área **Admin**, edição e exclusão de clientes e produtos, além de atalhos
  para cadastrar e consultar registros e estornar vendas. Clientes ou produtos
  vinculados a registros históricos não podem ser excluídos.

## 🧰 Tecnologias

| Camada | Tecnologias |
| --- | --- |
| Frontend | React, JavaScript, CSS |
| Servidor de desenvolvimento do frontend | Vite |
| Backend e API | Python, FastAPI, Uvicorn |
| Banco de dados | SQLite |
| Testes | `unittest` |

## 📋 Requisitos

- Python 3.10 ou superior.
- Node.js e npm.

## 🚀 Como executar

> **Importante:** execute os comandos da API na pasta raiz do projeto — a pasta
> que contém `api.py`, `banco.py` e `tudobom.db`. Não execute esses comandos
> dentro de `frontend` ou `Supermercadotudobom`.

### 1. Preparar e iniciar a API

Abra um terminal na raiz do projeto:

```powershell
python -m pip install fastapi uvicorn
python banco.py
python -m uvicorn api:app --reload
```

O primeiro comando instala as dependências do servidor. `banco.py` prepara as
tabelas do SQLite. O último comando inicia a API em:

- API: [http://localhost:8000](http://localhost:8000)
- Documentação interativa: [http://localhost:8000/docs](http://localhost:8000/docs)

Mantenha esse terminal aberto enquanto estiver usando o sistema.

### 2. Iniciar o frontend

Abra **outro terminal** na raiz do projeto e execute:

```powershell
cd frontend
npm install
npm run dev
```

Abra no navegador o endereço apresentado pelo Vite. Normalmente é
[http://localhost:5173](http://localhost:5173).

## 🧪 Testes

Na raiz do projeto, execute os testes automatizados da API:

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

Para gerar a versão de produção do frontend:

```powershell
cd frontend
npm run build
```

## 🗂️ Estrutura do projeto

```text
TUDOBOM/
├── api.py                     # API e regras de negócio
├── banco.py                   # Criação e atualização das tabelas
├── tudobom.db                 # Banco de dados SQLite
├── frontend/
│   ├── package.json           # Dependências e comandos do React/Vite
│   └── src/                   # Interface da aplicação
├── tests/                     # Testes automatizados da API
└── Supermercadotudobom/
    └── README.md              # Documentação do projeto
```

## 🔐 Observação sobre segurança

Este projeto foi desenvolvido para fins acadêmicos e uso local. Embora algumas
ações exijam autenticação e as senhas sejam armazenadas com hash, nem todas as
rotas possuem controle de acesso e a comunicação local utiliza HTTP. Não exponha
a aplicação à internet nem utilize dados ou senhas reais sem implementar as
proteções necessárias para produção.
