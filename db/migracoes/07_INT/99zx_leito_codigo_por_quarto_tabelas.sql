-- Recusas da cauda (rodada G, G2, ensaio 7): o leito é identificado dentro do quarto. Prática de mercado: o leito tem
-- o código no quarto (enfermaria 101, leitos A e B; enfermaria 102, leitos A e B). A unicidade só pela unidade recusava
-- leitos reais de quartos diferentes com o mesmo código (origem: 109 leitos, 103 pares bloco + leito e 109 trios
-- bloco + quarto + leito). Vale para o leito novo e para o migrado (nada relaxa só para um deles): dois leitos no
-- mesmo quarto continuam com código único. Idempotente e válida em qualquer ordem (ADR 0002): a chave nova entra com
-- IF NOT EXISTS antes de a antiga sair com IF EXISTS.
ALTER TABLE leito_hospitalar
  ADD UNIQUE KEY IF NOT EXISTS uq_leito_hospitalar_unidade_quarto_codigo (unidade_internacao_id, acomodacao_id, codigo);
ALTER TABLE leito_hospitalar
  DROP INDEX IF EXISTS uq_leito_hospitalar_unidade_codigo;
