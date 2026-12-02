import unittest

from pydantic import ValidationError

from api import CartaoEntrada, VendaEntrada


class SenhaCartaoTest(unittest.TestCase):
    def test_senha_nova_exige_oito_caracteres_letras_e_numeros(self):
        for senha in ("abc1234", "abcdefgh", "12345678", "!!!!!!!!"):
            with self.subTest(senha=senha), self.assertRaises(ValidationError):
                CartaoEntrada(limite_credito=100, senha=senha)

        for senha in ("abcde123", "ábcde123", "abcde12!"):
            with self.subTest(senha=senha):
                self.assertEqual(CartaoEntrada(limite_credito=100, senha=senha).senha, senha)

    def test_venda_aceita_senha_antiga(self):
        venda = VendaEntrada(
            itens=[{"produto_id": 1, "quantidade": 1}],
            forma_pagamento="cartao_supermercado",
            senha_cartao="1234",
        )
        self.assertEqual(venda.senha_cartao, "1234")


if __name__ == "__main__":
    unittest.main()
