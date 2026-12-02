import { useEffect, useRef, useState } from "react";
import avatarAdalto from "./assets/images/Adalto.jpg";

const API_URL = "http://localhost:8000";

const formatarPreco = (valor) =>
  valor.toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });

const FORMAS_PAGAMENTO = {
  dinheiro: "Dinheiro",
  cartao_supermercado: "Cartão do Supermercado",
};

const PERMISSOES_POR_CARGO = {
  admin: [
    "Gerenciar funcionários",
    "Autorizar redefinição de senha de cartão",
    "Ver dados completos dos cartões",
    "Estornar vendas",
    "Cadastrar produtos e clientes",
    "Registrar vendas",
  ],
  gerente: [
    "Autorizar redefinição de senha de cartão",
    "Estornar vendas",
    "Cadastrar produtos e clientes",
    "Registrar vendas",
  ],
  caixa: ["Registrar vendas"],
};

function senhaCartaoValida(senha) {
  return (
    typeof senha === "string" &&
    Array.from(senha).length >= 8 &&
    /\p{L}/u.test(senha) &&
    /\p{Nd}/u.test(senha)
  );
}

async function requisitar(caminho, opcoes) {
  const resposta = await fetch(`${API_URL}${caminho}`, opcoes);
  if (!resposta.ok) {
    const corpo = await resposta.json().catch(() => null);
    const detalhe =
      typeof corpo?.detail === "string"
        ? corpo.detail
        : `Erro ${resposta.status} na API.`;
    throw new Error(detalhe);
  }
  if (resposta.status === 204) return null;
  return resposta.json();
}

function App() {
  const [tela, setTela] = useState("dashboard");
  const [clientes, setClientes] = useState([]);
  const [produtos, setProdutos] = useState([]);
  const [cartoes, setCartoes] = useState([]);
  const [carrinho, setCarrinho] = useState([]);
  const [vendas, setVendas] = useState([]);
  const [clienteVenda, setClienteVenda] = useState("");
  const [formaPagamento, setFormaPagamento] = useState("dinheiro");
  const [senhaCartao, setSenhaCartao] = useState("");
  const campoSenhaCartao = useRef(null);
  const [redefinindoSenha, setRedefinindoSenha] = useState(false);
  const [redefinicaoPendente, setRedefinicaoPendente] = useState(false);
  const [clienteDoMes, setClienteDoMes] = useState(null);
  const [clientePontos, setClientePontos] = useState("");
  const [extratoPontos, setExtratoPontos] = useState(null);
  const [usuarioLogado, setUsuarioLogado] = useState(null);
  const [funcionarios, setFuncionarios] = useState([]);
  const [funcionarioEdicao, setFuncionarioEdicao] = useState(null);
  const [clienteEdicao, setClienteEdicao] = useState(null);
  const [produtoEdicao, setProdutoEdicao] = useState(null);
  const [operacaoAdminPendente, setOperacaoAdminPendente] = useState(false);
  const [mensagem, setMensagem] = useState("");

  useEffect(() => {
    async function carregarDados() {
      try {
        const [clientesApi, produtosApi, cartoesApi, clienteDoMesApi, vendasApi] =
          await Promise.all([
            requisitar("/clientes"),
            requisitar("/produtos"),
            requisitar("/cartoes"),
            requisitar("/cliente-do-mes"),
            requisitar("/vendas"),
          ]);
        setClientes(clientesApi);
        setProdutos(produtosApi);
        setCartoes(cartoesApi);
        setClienteDoMes(clienteDoMesApi);
        setVendas(vendasApi);
      } catch {
        setMensagem(
          "Não consegui conectar na API. Ela está rodando em http://localhost:8000?"
        );
      }
    }
    carregarDados();
  }, []);

  const estoqueBaixo = produtos.filter((produto) => produto.estoque <= 5);
  const totalCarrinho = carrinho.reduce(
    (soma, item) => soma + item.preco * item.quantidade,
    0
  );

  function navegar(novaTela) {
    setMensagem("");
    setTela(novaTela);
  }

  async function cadastrarCliente(evento) {
    evento.preventDefault();

    const formulario = evento.currentTarget;
    const dados = new FormData(formulario);
    const nome = dados.get("nome").trim();

    if (!nome) {
      setMensagem("Informe o nome do cliente.");
      return;
    }

    try {
      const novoCliente = await requisitar("/clientes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          nome,
          telefone: dados.get("telefone").trim() || null,
          email: dados.get("email").trim() || null,
        }),
      });

      setClientes((anteriores) => [...anteriores, novoCliente]);
      formulario.reset();
      setMensagem("Cliente salvo no banco!");
    } catch (erro) {
      setMensagem(erro.message);
    }
  }

  async function cadastrarProduto(evento) {
    evento.preventDefault();

    const formulario = evento.currentTarget;
    const dados = new FormData(formulario);
    const nome = dados.get("nome").trim();
    const preco = Number(dados.get("preco"));
    const estoque = Number(dados.get("estoque"));

    if (!nome || !Number.isFinite(preco) || preco < 0 || !Number.isInteger(estoque) || estoque < 0) {
      setMensagem("Confira os dados do produto.");
      return;
    }

    try {
      const novoProduto = await requisitar("/produtos", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ nome, preco, estoque }),
      });

      setProdutos((anteriores) => [...anteriores, novoProduto]);
      formulario.reset();
      setMensagem("Produto salvo no banco!");
    } catch (erro) {
      setMensagem(erro.message);
    }
  }

  function adicionarAoCarrinho(evento) {
    evento.preventDefault();

    const formulario = evento.currentTarget;
    const dados = new FormData(formulario);
    const produtoId = Number(dados.get("produto"));
    const quantidade = Number(dados.get("quantidade"));
    const produto = produtos.find((item) => item.id === produtoId);

    if (!produto || !Number.isInteger(quantidade) || quantidade < 1) {
      setMensagem("Selecione um produto e informe uma quantidade válida.");
      return;
    }

    const itemNoCarrinho = carrinho.find((item) => item.produto_id === produtoId);
    const quantidadeTotal = (itemNoCarrinho?.quantidade ?? 0) + quantidade;

    if (quantidadeTotal > produto.estoque) {
      setMensagem(
        `Estoque insuficiente de ${produto.nome}: restam ${produto.estoque} unidade(s).`
      );
      return;
    }

    setCarrinho((anteriores) =>
      itemNoCarrinho
        ? anteriores.map((item) =>
            item.produto_id === produtoId
              ? { ...item, quantidade: quantidadeTotal }
              : item
          )
        : [
            ...anteriores,
            {
              produto_id: produtoId,
              nome: produto.nome,
              preco: produto.preco,
              quantidade,
            },
          ]
    );

    formulario.reset();
    setMensagem("");
  }

  function removerDoCarrinho(produtoId) {
    setCarrinho((anteriores) =>
      anteriores.filter((item) => item.produto_id !== produtoId)
    );
  }

  async function criarCartao(evento) {
    evento.preventDefault();

    const formulario = evento.currentTarget;
    const dados = new FormData(formulario);
    const clienteId = Number(dados.get("cliente"));
    const limite = Number(dados.get("limite"));
    const senha = dados.get("senha");

    if (!clienteId || !Number.isFinite(limite) || limite <= 0) {
      setMensagem("Selecione um cliente e informe um limite válido.");
      return;
    }

    if (!senhaCartaoValida(senha)) {
      setMensagem("A senha deve ter pelo menos 8 caracteres, incluindo letras e números.");
      return;
    }

    try {
      await requisitar(`/clientes/${clienteId}/cartao`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ limite_credito: limite, senha }),
      });

      setCartoes(await requisitar("/cartoes"));
      formulario.reset();
      setMensagem("Cartão do supermercado criado!");
    } catch (erro) {
      setMensagem(erro.message);
    }
  }

  async function redefinirSenhaCartao(evento) {
    evento.preventDefault();
    const formulario = evento.currentTarget;
    const dados = new FormData(formulario);
    const senha = dados.get("nova_senha");

    if (!senhaCartaoValida(senha)) {
      setMensagem("A senha deve ter pelo menos 8 caracteres, incluindo letras e números.");
      return;
    }
    if (senha !== dados.get("confirmacao_senha")) {
      setMensagem("As senhas do cartão não coincidem.");
      return;
    }

    setRedefinicaoPendente(true);
    try {
      await requisitar(`/clientes/${clienteVenda}/cartao/redefinir-senha`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email_autorizador: dados.get("email_autorizador").trim(),
          senha_autorizador: dados.get("senha_autorizador"),
          senha,
        }),
      });
      formulario.reset();
      setSenhaCartao(senha);
      setRedefinindoSenha(false);
      setMensagem("Senha redefinida com sucesso. Finalizando a compra...");
      campoSenhaCartao.current?.focus();
      await finalizarVenda(senha);
    } catch (erro) {
      formulario.elements.senha_autorizador.value = "";
      setMensagem(erro.message);
    } finally {
      setRedefinicaoPendente(false);
    }
  }

  async function finalizarVenda(senhaPagamento = senhaCartao) {
    if (carrinho.length === 0) {
      setMensagem("Adicione pelo menos um produto à venda.");
      return;
    }

    if (formaPagamento === "cartao_supermercado" && !clienteVenda) {
      setMensagem("Selecione o cliente para pagar com o cartão do supermercado.");
      return;
    }

    if (formaPagamento === "cartao_supermercado" && senhaPagamento.length < 4) {
      setMensagem("Informe a senha do cartão (mínimo 4 caracteres).");
      return;
    }

    try {
      const venda = await requisitar("/vendas", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          itens: carrinho.map(({ produto_id, quantidade }) => ({
            produto_id,
            quantidade,
          })),
          cliente_id: clienteVenda ? Number(clienteVenda) : null,
          forma_pagamento: formaPagamento,
          senha_cartao: senhaPagamento || null,
        }),
      });

      // Recarrega os produtos para refletir a baixa de estoque feita pela API
      setProdutos(await requisitar("/produtos"));
      setVendas(await requisitar("/vendas"));
      if (formaPagamento === "cartao_supermercado") {
        setCartoes(await requisitar("/cartoes"));
      }
      if (clienteVenda) {
        // Atualiza o saldo de pontos do cliente e o cliente do mês
        setClientes(await requisitar("/clientes"));
        setClienteDoMes(await requisitar("/cliente-do-mes"));
      }
      setCarrinho([]);
      setClienteVenda("");
      setFormaPagamento("dinheiro");
      setSenhaCartao("");
      setRedefinindoSenha(false);

      let texto = `Compra efetuada com sucesso! Total: ${formatarPreco(venda.valor_total)} em ${FORMAS_PAGAMENTO[venda.forma_pagamento]} (${venda.pontos_gerados} ponto(s)).`;
      if (venda.limite_restante != null) {
        texto += ` Limite restante no cartão: ${formatarPreco(venda.limite_restante)}.`;
      }
      if (venda.saldo_pontos != null) {
        texto += ` O cliente agora tem ${venda.saldo_pontos} ponto(s) — nível ${venda.nivel_cliente}.`;
      }
      setMensagem(texto);
    } catch (erro) {
      setMensagem(
        ["Senha Incorreta", "Senha do cartão incorreta"].includes(erro.message)
          ? 'Senha Incorreta. Se necessário, clique em "Cliente esqueceu a senha" para redefini-la.'
          : erro.message
      );
    }
  }

  async function verExtratoPontos(evento) {
    const valor = evento.target.value;
    setClientePontos(valor);

    if (!valor) {
      setExtratoPontos(null);
      return;
    }

    try {
      setExtratoPontos(await requisitar(`/clientes/${valor}/pontos`));
    } catch (erro) {
      setMensagem(erro.message);
    }
  }

  async function fazerLogin(evento) {
    evento.preventDefault();

    const dados = new FormData(evento.currentTarget);
    try {
      const usuario = await requisitar("/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: dados.get("email").trim(),
          senha: dados.get("senha"),
        }),
      });

      if (usuario.cargo === "admin") {
        setFuncionarios(await requisitar("/funcionarios", {
          headers: { Authorization: `Bearer ${usuario.token}` },
        }));
      }
      setUsuarioLogado(usuario);
      setMensagem(`Bem-vindo(a), ${usuario.nome}!`);
    } catch (erro) {
      setMensagem(erro.message);
    }
  }

  async function sair() {
    try {
      await requisitar("/logout", {
        method: "POST",
        headers: { Authorization: `Bearer ${usuarioLogado.token}` },
      });
      setUsuarioLogado(null);
      setFuncionarios([]);
      setFuncionarioEdicao(null);
      setClienteEdicao(null);
      setProdutoEdicao(null);
      setMensagem("Sessão encerrada.");
    } catch (erro) {
      setMensagem(erro.message);
    }
  }

  async function cadastrarFuncionario(evento) {
    evento.preventDefault();

    const formulario = evento.currentTarget;
    const dados = new FormData(formulario);

    try {
      const funcionario = await requisitar("/funcionarios", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${usuarioLogado.token}`,
        },
        body: JSON.stringify({
          nome: dados.get("nome").trim(),
          email: dados.get("email").trim(),
          senha: dados.get("senha"),
          cargo: dados.get("cargo"),
        }),
      });

      setFuncionarios((anteriores) => [...anteriores, { ...funcionario, ativo: 1 }]);
      formulario.reset();
      setMensagem("Funcionário cadastrado!");
    } catch (erro) {
      setMensagem(erro.message);
    }
  }

  async function atualizarFuncionario(evento) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const nome = dados.get("nome").trim();
    const email = dados.get("email").trim();
    if (!nome || !email) {
      setMensagem("Informe o nome e o e-mail do funcionário.");
      return;
    }

    setOperacaoAdminPendente(true);
    try {
      const atualizado = await requisitar(`/funcionarios/${funcionarioEdicao.id}`, {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${usuarioLogado.token}`,
        },
        body: JSON.stringify({
          nome,
          email,
          cargo: dados.get("cargo"),
          ativo: dados.get("ativo") === "ativo",
          endereco: dados.get("endereco").trim() || null,
          cpf: dados.get("cpf").trim() || null,
          telefone: dados.get("telefone").trim() || null,
          senha: dados.get("senha") || null,
        }),
      });
      setFuncionarios((anteriores) =>
        anteriores.map((funcionario) =>
          funcionario.id === atualizado.id ? atualizado : funcionario
        )
      );
      setFuncionarioEdicao(null);
      if (atualizado.id === usuarioLogado.id) {
        if (!atualizado.ativo) {
          setUsuarioLogado(null);
          setFuncionarios([]);
          setMensagem("Funcionário atualizado e sessão encerrada porque o usuário foi desativado.");
          return;
        }
        setUsuarioLogado((usuario) => ({
          ...usuario,
          nome: atualizado.nome,
          email: atualizado.email,
          cargo: atualizado.cargo,
        }));
      }
      setMensagem("Funcionário atualizado com sucesso!");
    } catch (erro) {
      setMensagem(erro.message);
    } finally {
      setOperacaoAdminPendente(false);
    }
  }

  async function desativarFuncionario(funcionario) {
    if (!window.confirm(`Deseja desativar o funcionário ${funcionario.nome}?`)) return;
    setOperacaoAdminPendente(true);
    try {
      await requisitar(`/funcionarios/${funcionario.id}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${usuarioLogado.token}` },
      });
      setFuncionarioEdicao(null);
      if (funcionario.id === usuarioLogado.id) {
        setUsuarioLogado(null);
        setFuncionarios([]);
        setMensagem("Funcionário desativado e sessão encerrada.");
      } else {
        setFuncionarios((anteriores) =>
          anteriores.map((item) => item.id === funcionario.id ? { ...item, ativo: 0 } : item)
        );
        setMensagem("Funcionário desativado com sucesso!");
      }
    } catch (erro) {
      setMensagem(erro.message);
    } finally {
      setOperacaoAdminPendente(false);
    }
  }

  async function atualizarCliente(evento) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const nome = dados.get("nome").trim();
    if (!nome) {
      setMensagem("Informe o nome do cliente.");
      return;
    }

    setOperacaoAdminPendente(true);
    try {
      const atualizado = await requisitar(`/clientes/${clienteEdicao.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          nome,
          endereco: dados.get("endereco").trim() || null,
          cpf: dados.get("cpf").trim() || null,
          telefone: dados.get("telefone").trim() || null,
          email: dados.get("email").trim() || null,
        }),
      });
      setClientes((anteriores) =>
        anteriores.map((cliente) =>
          cliente.id === atualizado.id ? { ...cliente, ...atualizado } : cliente
        )
      );
      setVendas((anteriores) =>
        anteriores.map((venda) =>
          venda.cliente_id === atualizado.id ? { ...venda, cliente: atualizado.nome } : venda
        )
      );
      setCartoes((anteriores) =>
        anteriores.map((cartao) =>
          cartao.cliente_id === atualizado.id ? { ...cartao, cliente: atualizado.nome } : cartao
        )
      );
      setClienteEdicao(null);
      setMensagem("Cliente atualizado com sucesso!");
    } catch (erro) {
      setMensagem(erro.message);
    } finally {
      setOperacaoAdminPendente(false);
    }
  }

  async function atualizarProduto(evento) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const nome = dados.get("nome").trim();
    const preco = Number(dados.get("preco"));
    const estoque = Number(dados.get("estoque"));
    if (!nome || !Number.isFinite(preco) || preco < 0 || !Number.isInteger(estoque) || estoque < 0) {
      setMensagem("Confira os dados do produto.");
      return;
    }

    setOperacaoAdminPendente(true);
    try {
      const atualizado = await requisitar(`/produtos/${produtoEdicao.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ nome, preco, estoque }),
      });
      setProdutos((anteriores) =>
        anteriores.map((produto) => produto.id === atualizado.id ? atualizado : produto)
      );
      setCarrinho((anteriores) =>
        anteriores.map((item) =>
          item.produto_id === atualizado.id
            ? { ...item, nome: atualizado.nome, preco: atualizado.preco }
            : item
        )
      );
      setVendas((anteriores) =>
        anteriores.map((venda) => ({
          ...venda,
          itens: venda.itens.map((item) =>
            item.produto_id === atualizado.id ? { ...item, produto: atualizado.nome } : item
          ),
        }))
      );
      setProdutoEdicao(null);
      setMensagem("Produto atualizado com sucesso!");
    } catch (erro) {
      setMensagem(erro.message);
    } finally {
      setOperacaoAdminPendente(false);
    }
  }

  async function excluirCadastro(tipo, registro) {
    if (!window.confirm(`Deseja excluir ${tipo === "clientes" ? "o cliente" : "o produto"} ${registro.nome}?`)) {
      return;
    }
    setOperacaoAdminPendente(true);
    try {
      await requisitar(`/${tipo}/${registro.id}`, { method: "DELETE" });
      if (tipo === "clientes") {
        setClientes((anteriores) => anteriores.filter((cliente) => cliente.id !== registro.id));
        if (clienteEdicao?.id === registro.id) setClienteEdicao(null);
        if (Number(clienteVenda) === registro.id) setClienteVenda("");
        if (Number(clientePontos) === registro.id) {
          setClientePontos("");
          setExtratoPontos(null);
        }
      } else {
        setProdutos((anteriores) => anteriores.filter((produto) => produto.id !== registro.id));
        setCarrinho((anteriores) => anteriores.filter((item) => item.produto_id !== registro.id));
        if (produtoEdicao?.id === registro.id) setProdutoEdicao(null);
      }
      setMensagem(`${tipo === "clientes" ? "Cliente" : "Produto"} excluído com sucesso!`);
    } catch (erro) {
      setMensagem(erro.message);
    } finally {
      setOperacaoAdminPendente(false);
    }
  }

  async function estornarVenda(vendaId) {
    try {
      const estorno = await requisitar(`/vendas/${vendaId}/estorno`, {
        method: "POST",
      });

      // Recarrega tudo que o estorno pode ter mexido
      const [vendasApi, produtosApi, clientesApi, cartoesApi, clienteDoMesApi] =
        await Promise.all([
          requisitar("/vendas"),
          requisitar("/produtos"),
          requisitar("/clientes"),
          requisitar("/cartoes"),
          requisitar("/cliente-do-mes"),
        ]);
      setVendas(vendasApi);
      setProdutos(produtosApi);
      setClientes(clientesApi);
      setCartoes(cartoesApi);
      setClienteDoMes(clienteDoMesApi);

      setMensagem(
        `Venda #${vendaId} estornada (${formatarPreco(estorno.valor_estornado)}): estoque devolvido, pontos removidos e cartão reembolsado.`
      );
    } catch (erro) {
      setMensagem(erro.message);
    }
  }

  return (
    <div className="app">
      <header>
        <h1>🛒 Supermercado Tudo Bom</h1>
        <nav aria-label="Menu principal">
          <button type="button" onClick={() => navegar("dashboard")}>Dashboard</button>
          <button type="button" onClick={() => navegar("clientes")}>Clientes</button>
          <button type="button" onClick={() => navegar("produtos")}>Produtos</button>
          <button type="button" onClick={() => navegar("vendas")}>Vendas</button>
          <button type="button" onClick={() => navegar("historico")}>Histórico</button>
          <button type="button" onClick={() => navegar("pontos")}>Pontos</button>
          <button type="button" onClick={() => navegar("admin")}>Admin</button>
        </nav>
      </header>

      <main>
        {mensagem && tela !== "vendas" && (
          <p className="mensagem" role="status">{mensagem}</p>
        )}

        {tela === "dashboard" && (
          <section>
            <h2>Dashboard</h2>
            <div className="cartoes">
              <article>
                <h3>Total de clientes</h3>
                <p>{clientes.length}</p>
              </article>
              <article>
                <h3>Total de produtos</h3>
                <p>{produtos.length}</p>
              </article>
              <article>
                <h3>Estoque baixo</h3>
                <p>{estoqueBaixo.length} produto(s) com até 5 unidades</p>
                {estoqueBaixo.map((produto) => (
                  <p key={produto.id}>
                    {produto.nome}: {produto.estoque} unidade(s)
                  </p>
                ))}
              </article>
              <article>
                <h3>🏆 CLIENTE DO MÊS</h3>
                {clienteDoMes ? (
                  <>
                    {clienteDoMes.avatar === "adalto" && (
                      <img
                        src={avatarAdalto}
                        alt={`Avatar de ${clienteDoMes.nome}`}
                        width="140"
                        style={{ borderRadius: "50%" }}
                      />
                    )}
                    <p><strong>{clienteDoMes.nome}</strong></p>
                    <p>
                      {clienteDoMes.compras} compra(s) —{" "}
                      {formatarPreco(clienteDoMes.total_gasto)}
                    </p>
                    <p>{clienteDoMes.motivo}</p>
                  </>
                ) : (
                  <p>Nenhuma compra com cliente identificado este mês.</p>
                )}
              </article>
            </div>
          </section>
        )}

        {tela === "clientes" && (
          <section>
            <h2>Clientes</h2>
            <h3>Cadastrar cliente</h3>
            <form onSubmit={cadastrarCliente}>
              <label>
                Nome
                <input name="nome" required />
              </label>
              <label>
                Telefone
                <input name="telefone" type="tel" />
              </label>
              <label>
                E-mail
                <input name="email" type="email" />
              </label>
              <button type="submit">Cadastrar</button>
            </form>

            <h3>Lista de clientes</h3>
            {clientes.length === 0 ? (
              <p>Nenhum cliente cadastrado.</p>
            ) : (
              <ul>
                {clientes.map((cliente) => (
                  <li key={cliente.id}>
                    {cliente.nome} — {cliente.telefone || "Sem telefone"} —{" "}
                    {cliente.email || "Sem e-mail"} — ⭐{" "}
                    {cliente.saldo_pontos ?? 0} ponto(s) (
                    {cliente.nivel_cliente ?? "Bronze"})
                  </li>
                ))}
              </ul>
            )}

            <h3>Cartão do supermercado</h3>
            {clientes.length === 0 ? (
              <p>Cadastre um cliente para criar um cartão.</p>
            ) : (
              <form onSubmit={criarCartao}>
                <label>
                  Cliente
                  <select name="cliente" defaultValue="" required>
                    <option value="" disabled>Selecione um cliente</option>
                    {clientes.map((cliente) => (
                      <option key={cliente.id} value={cliente.id}>
                        {cliente.nome}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Limite (R$)
                  <input name="limite" type="number" min="1" step="0.01" required />
                </label>
                <label>
                  Senha do cartão (o cliente cria na hora)
                  <input
                    name="senha"
                    type="password"
                    minLength="8"
                    aria-describedby="requisitos-senha-cartao"
                    autoComplete="new-password"
                    required
                  />
                </label>
                <p id="requisitos-senha-cartao">
                  A senha deve ter pelo menos 8 caracteres, incluindo letras e números.
                </p>
                <button type="submit">Criar cartão</button>
              </form>
            )}
            {cartoes.length > 0 && (
              <ul>
                {cartoes.map((cartao) => (
                  <li key={cartao.id}>
                    {cartao.cliente} — •••• {cartao.numero_cartao.slice(-4)} —{" "}
                    disponível {formatarPreco(cartao.limite_disponivel)} de{" "}
                    {formatarPreco(cartao.limite_credito)}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {tela === "produtos" && (
          <section>
            <h2>Produtos</h2>
            <h3>Cadastrar produto</h3>
            <form onSubmit={cadastrarProduto}>
              <label>
                Nome
                <input name="nome" required />
              </label>
              <label>
                Preço
                <input name="preco" type="number" min="0" step="0.01" required />
              </label>
              <label>
                Estoque
                <input name="estoque" type="number" min="0" step="1" required />
              </label>
              <button type="submit">Cadastrar</button>
            </form>

            <h3>Lista de produtos</h3>
            {produtos.length === 0 ? (
              <p>Nenhum produto cadastrado.</p>
            ) : (
              <ul>
                {produtos.map((produto) => (
                  <li key={produto.id}>
                    {produto.nome} — {formatarPreco(produto.preco)} — Estoque:{" "}
                    {produto.estoque}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {tela === "vendas" && (
          <section>
            <h2>Registrar venda</h2>
            {mensagem && <p className="mensagem" role="status">{mensagem}</p>}
            {produtos.length === 0 ? (
              <p>Cadastre um produto antes de registrar uma venda.</p>
            ) : (
              <>
                <h3>Adicionar produto à venda</h3>
                <form onSubmit={adicionarAoCarrinho}>
                  <label>
                    Produto
                    <select name="produto" defaultValue="" required>
                      <option value="" disabled>Selecione um produto</option>
                      {produtos.map((produto) => (
                        <option key={produto.id} value={produto.id}>
                          {produto.nome} — {formatarPreco(produto.preco)} —{" "}
                          {produto.estoque} em estoque
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Quantidade
                    <input name="quantidade" type="number" min="1" step="1" required />
                  </label>
                  <button type="submit">Adicionar à venda</button>
                </form>

                <h3>Itens da venda</h3>
                {carrinho.length === 0 ? (
                  <p>Nenhum item adicionado ainda.</p>
                ) : (
                  <>
                    <ul>
                      {carrinho.map((item) => (
                        <li key={item.produto_id}>
                          {item.nome} — {item.quantidade} x {formatarPreco(item.preco)}{" "}
                          = {formatarPreco(item.preco * item.quantidade)}{" "}
                          <button
                            type="button"
                            onClick={() => removerDoCarrinho(item.produto_id)}
                          >
                            Remover
                          </button>
                        </li>
                      ))}
                    </ul>
                    <p>
                      <strong>Total da venda: {formatarPreco(totalCarrinho)}</strong>
                    </p>
                    <label>
                      Cliente
                      <select
                        value={clienteVenda}
                        disabled={redefinicaoPendente}
                        onChange={(evento) => {
                          setClienteVenda(evento.target.value);
                          setSenhaCartao("");
                          setRedefinindoSenha(false);
                        }}
                      >
                        <option value="">Sem cliente</option>
                        {clientes.map((cliente) => (
                          <option key={cliente.id} value={cliente.id}>
                            {cliente.nome}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Forma de pagamento
                      <select
                        value={formaPagamento}
                        disabled={redefinicaoPendente}
                        onChange={(evento) => {
                          setFormaPagamento(evento.target.value);
                          setSenhaCartao("");
                          setRedefinindoSenha(false);
                        }}
                      >
                        <option value="dinheiro">Dinheiro</option>
                        <option value="cartao_supermercado">
                          Cartão do Supermercado
                        </option>
                      </select>
                    </label>
                    {formaPagamento === "cartao_supermercado" && (
                      <>
                        <label>
                          Senha do cartão
                          <input
                            type="password"
                            ref={campoSenhaCartao}
                            value={senhaCartao}
                            onChange={(evento) => setSenhaCartao(evento.target.value)}
                            minLength="4"
                            autoComplete="off"
                            required
                          />
                        </label>
                        <button
                          type="button"
                          disabled={!clienteVenda || redefinicaoPendente}
                          onClick={() => setRedefinindoSenha(!redefinindoSenha)}
                        >
                          Cliente esqueceu a senha
                        </button>
                        {redefinindoSenha && (
                          <form onSubmit={redefinirSenhaCartao}>
                            <h3>Redefinir senha do cartão</h3>
                            <p>O gerente ou administrador deve autorizar com seu e-mail e senha.</p>
                            <label>
                              E-mail do autorizador
                              <input name="email_autorizador" type="email" required />
                            </label>
                            <label>
                              Senha do autorizador
                              <input name="senha_autorizador" type="password" autoComplete="off" required />
                            </label>
                            <label>
                              Nova senha do cartão
                              <input name="nova_senha" type="password" minLength="8" autoComplete="new-password" required />
                            </label>
                            <p>A senha deve ter pelo menos 8 caracteres, incluindo letras e números.</p>
                            <label>
                              Confirmar nova senha do cartão
                              <input name="confirmacao_senha" type="password" minLength="8" autoComplete="new-password" required />
                            </label>
                            <button type="submit" disabled={redefinicaoPendente}>Redefinir senha</button>
                          </form>
                        )}
                      </>
                    )}
                    <button type="button" onClick={() => finalizarVenda()} disabled={redefinicaoPendente}>
                      Finalizar venda
                    </button>
                  </>
                )}
              </>
            )}
          </section>
        )}
        {tela === "historico" && (
          <section>
            <h2>Histórico de vendas</h2>
            {vendas.length === 0 ? (
              <p>Nenhuma venda registrada.</p>
            ) : (
              <ul>
                {vendas.map((venda) => (
                  <li key={venda.id}>
                    <p>
                      <strong>Venda #{venda.id}</strong> —{" "}
                      {new Date(venda.data_venda).toLocaleString("pt-BR")} —{" "}
                      {venda.cliente || "Sem cliente"} —{" "}
                      {FORMAS_PAGAMENTO[venda.forma_pagamento] || venda.forma_pagamento}{" "}
                      — <strong>{formatarPreco(venda.valor_total)}</strong> —{" "}
                      {venda.status}{" "}
                      {venda.status !== "Estornada" && (
                        <button
                          type="button"
                          onClick={() => estornarVenda(venda.id)}
                        >
                          Estornar
                        </button>
                      )}
                    </p>
                    {venda.itens.length > 0 && (
                      <ul>
                        {venda.itens.map((item) => (
                          <li key={item.produto_id}>
                            {item.produto} — {item.quantidade} x{" "}
                            {formatarPreco(item.preco_unitario)} ={" "}
                            {formatarPreco(item.subtotal)}
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
        {tela === "pontos" && (
          <section>
            <h2>Programa de pontos</h2>

            <h3>Ranking de clientes</h3>
            {clientes.length === 0 ? (
              <p>Nenhum cliente cadastrado.</p>
            ) : (
              <ol>
                {[...clientes]
                  .sort((a, b) => (b.saldo_pontos ?? 0) - (a.saldo_pontos ?? 0))
                  .map((cliente) => (
                    <li key={cliente.id}>
                      {cliente.nome} — ⭐ {cliente.saldo_pontos ?? 0} ponto(s) —{" "}
                      nível {cliente.nivel_cliente ?? "Bronze"}
                    </li>
                  ))}
              </ol>
            )}

            <h3>Extrato por cliente</h3>
            <label>
              Cliente
              <select value={clientePontos} onChange={verExtratoPontos}>
                <option value="">Selecione um cliente</option>
                {clientes.map((cliente) => (
                  <option key={cliente.id} value={cliente.id}>
                    {cliente.nome}
                  </option>
                ))}
              </select>
            </label>
            {extratoPontos && (
              <>
                <p>
                  <strong>{extratoPontos.nome}</strong> — ⭐{" "}
                  {extratoPontos.saldo_pontos} ponto(s) — nível{" "}
                  {extratoPontos.nivel_cliente}
                </p>
                {extratoPontos.movimentacoes.length === 0 ? (
                  <p>Nenhuma movimentação de pontos ainda.</p>
                ) : (
                  <ul>
                    {extratoPontos.movimentacoes.map((mov) => (
                      <li key={mov.id}>
                        {new Date(mov.data_movimentacao).toLocaleString("pt-BR")}{" "}
                        — {mov.tipo} —{" "}
                        {mov.pontos > 0 ? `+${mov.pontos}` : mov.pontos} ponto(s)
                        — {mov.descricao}
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </section>
        )}
        {tela === "admin" && (
          <section>
            <h2>Administração</h2>
            {!usuarioLogado ? (
              <>
                <p>Área restrita: faça login com seu usuário de funcionário.</p>
                <form onSubmit={fazerLogin}>
                  <label>
                    E-mail
                    <input name="email" type="email" required />
                  </label>
                  <label>
                    Senha
                    <input name="senha" type="password" required />
                  </label>
                  <button type="submit">Entrar</button>
                </form>
              </>
            ) : usuarioLogado.cargo !== "admin" ? (
              <>
                <p>
                  Acesso restrito ao administrador. Você está logado(a) como{" "}
                  <strong>{usuarioLogado.nome}</strong> ({usuarioLogado.cargo}).
                </p>
                <p>Suas permissões: {PERMISSOES_POR_CARGO[usuarioLogado.cargo].join(", ")}.</p>
                <button type="button" onClick={sair}>Sair</button>
              </>
            ) : (
              <>
                <p>
                  Logado(a) como <strong>{usuarioLogado.nome}</strong> (admin){" "}
                  <button type="button" onClick={sair}>Sair</button>
                </p>

                <h3>Gerenciar clientes</h3>
                <button type="button" onClick={() => navegar("clientes")}>Cadastrar cliente</button>
                {clientes.length === 0 ? (
                  <p>Nenhum cliente cadastrado.</p>
                ) : (
                  <ul>
                    {clientes.map((cliente) => (
                      <li key={cliente.id}>
                        {cliente.nome}{" "}
                        <button type="button" disabled={operacaoAdminPendente}
                          aria-label={`Editar cliente ${cliente.nome}`}
                          onClick={() => { setClienteEdicao(cliente); setMensagem(""); }}>
                          Editar
                        </button>{" "}
                        <button type="button" disabled={operacaoAdminPendente}
                          aria-label={`Excluir cliente ${cliente.nome}`}
                          onClick={() => excluirCadastro("clientes", cliente)}>
                          Excluir
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                {clienteEdicao && (
                  <form key={clienteEdicao.id} onSubmit={atualizarCliente}>
                    <h4>Editar cliente: {clienteEdicao.nome}</h4>
                    <label>Nome<input name="nome" defaultValue={clienteEdicao.nome} required /></label>
                    <label>Endereço<input name="endereco" defaultValue={clienteEdicao.endereco || ""} /></label>
                    <label>CPF<input name="cpf" defaultValue={clienteEdicao.cpf || ""} /></label>
                    <label>Telefone<input name="telefone" type="tel" defaultValue={clienteEdicao.telefone || ""} /></label>
                    <label>E-mail<input name="email" type="email" defaultValue={clienteEdicao.email || ""} /></label>
                    <button type="submit" disabled={operacaoAdminPendente}>Salvar cliente</button>
                    <button type="button" disabled={operacaoAdminPendente}
                      onClick={() => setClienteEdicao(null)}>Cancelar edição</button>
                  </form>
                )}

                <h3>Gerenciar produtos</h3>
                <button type="button" onClick={() => navegar("produtos")}>Cadastrar produto</button>
                {produtos.length === 0 ? (
                  <p>Nenhum produto cadastrado.</p>
                ) : (
                  <ul>
                    {produtos.map((produto) => (
                      <li key={produto.id}>
                        {produto.nome} — {formatarPreco(produto.preco)} — estoque: {produto.estoque}{" "}
                        <button type="button" disabled={operacaoAdminPendente}
                          aria-label={`Editar produto ${produto.nome}`}
                          onClick={() => { setProdutoEdicao(produto); setMensagem(""); }}>
                          Editar
                        </button>{" "}
                        <button type="button" disabled={operacaoAdminPendente}
                          aria-label={`Excluir produto ${produto.nome}`}
                          onClick={() => excluirCadastro("produtos", produto)}>
                          Excluir
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                {produtoEdicao && (
                  <form key={produtoEdicao.id} onSubmit={atualizarProduto}>
                    <h4>Editar produto: {produtoEdicao.nome}</h4>
                    <label>Nome<input name="nome" defaultValue={produtoEdicao.nome} required /></label>
                    <label>Preço<input name="preco" type="number" min="0" step="0.01" defaultValue={produtoEdicao.preco} required /></label>
                    <label>Estoque<input name="estoque" type="number" min="0" step="1" defaultValue={produtoEdicao.estoque} required /></label>
                    <button type="submit" disabled={operacaoAdminPendente}>Salvar produto</button>
                    <button type="button" disabled={operacaoAdminPendente}
                      onClick={() => setProdutoEdicao(null)}>Cancelar edição</button>
                  </form>
                )}

                <h3>Gerenciar vendas</h3>
                <p>As vendas finalizadas não são editadas nem excluídas; use o estorno para preservar o histórico.</p>
                <button type="button" onClick={() => navegar("vendas")}>Registrar venda</button>{" "}
                <button type="button" onClick={() => navegar("historico")}>Consultar e estornar vendas</button>

                <h3>Cadastrar funcionário</h3>
                <form onSubmit={cadastrarFuncionario}>
                  <label>
                    Nome
                    <input name="nome" required />
                  </label>
                  <label>
                    E-mail
                    <input name="email" type="email" required />
                  </label>
                  <label>
                    Senha
                    <input name="senha" type="password" minLength="4" required />
                  </label>
                  <label>
                    Cargo
                    <select name="cargo" defaultValue="caixa" required>
                      <option value="admin">Admin</option>
                      <option value="gerente">Gerente</option>
                      <option value="caixa">Caixa</option>
                    </select>
                  </label>
                  <button type="submit">Cadastrar</button>
                </form>

                <h3>Funcionários e permissões</h3>
                {funcionarios.length === 0 ? (
                  <p>Nenhum funcionário cadastrado.</p>
                ) : (
                  <ul>
                    {funcionarios.map((funcionario) => (
                      <li key={funcionario.id}>
                        <strong>{funcionario.nome}</strong> — {funcionario.email}{" "}
                        — cargo: {funcionario.cargo} —{" "}
                        {funcionario.ativo ? "ativo" : "inativo"}
                        <br />
                        Permissões:{" "}
                        {PERMISSOES_POR_CARGO[funcionario.cargo].join(", ")}
                        <br />
                        <button type="button" disabled={operacaoAdminPendente}
                          aria-label={`Editar funcionário ${funcionario.nome}`}
                          onClick={() => { setFuncionarioEdicao(funcionario); setMensagem(""); }}>
                          Editar
                        </button>{" "}
                        {Boolean(funcionario.ativo) && (
                          <button type="button" disabled={operacaoAdminPendente}
                            aria-label={`Desativar funcionário ${funcionario.nome}`}
                            onClick={() => desativarFuncionario(funcionario)}>
                            Desativar
                          </button>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
                {funcionarioEdicao && (
                  <form key={funcionarioEdicao.id} onSubmit={atualizarFuncionario}>
                    <h4>Editar funcionário: {funcionarioEdicao.nome}</h4>
                    <label>Nome<input name="nome" defaultValue={funcionarioEdicao.nome} required /></label>
                    <label>E-mail<input name="email" type="email" defaultValue={funcionarioEdicao.email} required /></label>
                    <label>Endereço<input name="endereco" defaultValue={funcionarioEdicao.endereco || ""} /></label>
                    <label>CPF<input name="cpf" defaultValue={funcionarioEdicao.cpf || ""} /></label>
                    <label>Telefone<input name="telefone" type="tel" defaultValue={funcionarioEdicao.telefone || ""} /></label>
                    <label>Cargo
                      <select name="cargo" defaultValue={funcionarioEdicao.cargo}>
                        <option value="admin">Admin</option>
                        <option value="gerente">Gerente</option>
                        <option value="caixa">Caixa</option>
                      </select>
                    </label>
                    <label>Status
                      <select name="ativo" defaultValue={funcionarioEdicao.ativo ? "ativo" : "inativo"}>
                        <option value="ativo">Ativo</option>
                        <option value="inativo">Inativo</option>
                      </select>
                    </label>
                    <label>Nova senha (opcional)
                      <input name="senha" type="password" minLength="4" autoComplete="new-password" />
                    </label>
                    <button type="submit" disabled={operacaoAdminPendente}>Salvar funcionário</button>
                    <button type="button" disabled={operacaoAdminPendente}
                      onClick={() => setFuncionarioEdicao(null)}>Cancelar edição</button>
                  </form>
                )}

                <h3>Cartões dos clientes (dados completos)</h3>
                <p>
                  Por segurança, senhas nunca são exibidas — ficam guardadas
                  como hash irreversível no banco.
                </p>
                {cartoes.length === 0 ? (
                  <p>Nenhum cartão emitido.</p>
                ) : (
                  <ul>
                    {cartoes.map((cartao) => (
                      <li key={cartao.id}>
                        <strong>{cartao.cliente}</strong> — nº{" "}
                        {cartao.numero_cartao} — limite{" "}
                        {formatarPreco(cartao.limite_credito)} — disponível{" "}
                        {formatarPreco(cartao.limite_disponivel)} — emissão{" "}
                        {cartao.data_emissao} — validade {cartao.data_validade}{" "}
                        — {cartao.status}
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </section>
        )}
      </main>
    </div>
  );
}

export default App;
