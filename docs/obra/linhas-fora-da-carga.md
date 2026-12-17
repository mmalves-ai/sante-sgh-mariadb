# Linhas da origem fora da carga: o que são e o dano de seguir sem elas

Base: ensaio do zero da ProntoCardio, cliente `ensaio_pc17`, execuções 114 → 115 → 116 (concluída em 17/12/2026 03h01).
Critério de conclusão: [`carga-unica.md`](carga-unica.md), "Ponto de conclusão" (dono, 17/12/2026). Só contagens.
Análise das provas: `docs/obra/fatias/x-provas/saida/` (4 analistas, cada um com verificação adversarial).

## Resumo

| Grupo | Linhas | Dano de seguir sem elas |
|---|---:|---|
| Filtradas com prova (regra do mapa) | 2.032.785 | nenhum: redundantes ou sem informação utilizável |
| Recusadas por regra nomeada | 815 | nenhum ou baixo (abaixo) |
| **Total fora, de 166,5 M lidas** | **2.033.600** (1,2%) | |
| Conferência por entidade | 1.699 entidades, **0 divergentes** | |

## 1. Filtradas com prova (2.032.785)

| Linhas | O que são | Dano |
|---:|---|---|
| 2.025.592 | Detalhe "por lote" dos movimentos de estoque de itens que não controlam lote. O movimento de estoque em si entrou; só não existe a linha de lote, porque o item não tem lote. | nenhum |
| 4.363 | Checagens de horário de administração geradas por protocolo sem paciente (modelo de protocolo, não administração real). | nenhum |
| 2.422 | De-para de conta externa sem conteúdo (linhas vazias). | nenhum |
| 297 | Assinaturas de laudo de exame cujo exame foi excluído na origem (149 + 148, duas tabelas de assinatura). | nenhum: o exame não existe |
| 102 | Procedimentos lançados em atendimento que não existe na origem (órfãos). | baixo: não há atendimento a que ligá-los |
| 9 | Avulsas: 3 doses além do número de doses, 1 movimento sem lote, 1 lote de quantidade zero, 1 fator de conversão zero, 1 fórmula sem expressão, 1 ponto fora da escala de enfermagem, 1 parâmetro sem conteúdo. | nenhum |

## 2. Recusadas (815)

| Linhas | O que são | Dano |
|---:|---|---|
| 709 | Linhas da tabela de preço de material e medicamento **sem preço** na origem. | nenhum: não há valor a cobrar |
| 71 | Itens de preço que já existem no catálogo licenciado padrão (espelho). | nenhum: redundantes |
| 8 | Mesmo código com dois preços diferentes na tabela de referência; um entrou. | baixo: conferir 8 preços |
| 8 | Linhas de contrato de cobrança bancária sem item a gravar. | nenhum |
| 7 | Vínculo especialidade × ocupação (CBO, Classificação Brasileira de Ocupações) com código que não existe no catálogo oficial. | baixo |
| 4 | Itens de prescrição de ventilação cuja prescrição não entrou (4 de 5.908). | baixo: histórico |
| 2 | Telefones de pessoa. | baixo |
| 6 | Avulsas de cadastro: 1 via de uso, 1 parâmetro, 1 lote, 1 movimento bancário, 1 lotação tributária e 1 cadastro de empregador da folha. | baixo |

Nenhuma dessas recusas pede deformar o banco: são linhas sem informação, redundantes ou com código inválido.

## 3. Provas de "não copiar" (25 com conferido = 0)

A tabela da origem não é copiada por desenho, e a prova confere se a informação está no destino. Resultado da análise:

| Prova | Situação | Dano |
|---|---|---|
| Atendimento × conta (ATCONTA) | **Defeito da prova.** Os 224.431 vínculos estão gravados. A prova não via as contas externas (entidade `conta_hospitalar#2`). Corrigida (cefc9211f). | nenhum |
| Índice de pessoas por documento (TBPESSOA) | **Defeito da prova.** Os 3.187 documentos estão no destino com o tipo certo. A prova exigia igualdade exata, e o destino tem mais pessoas que a origem. Corrigida: tipo de prova "cobertura" (cefc9211f). | nenhum |
| Inscrição no conselho do RPA (RPRPA_TBCBOPRO; RPA é o recibo de pagamento a autônomo) | **Defeito da prova** em 4.639 de 4.812, e **falta real** em 173: o produto não liga o RPA à inscrição do profissional, só ao profissional. | baixo: o profissional está certo |
| 19 listas fixas do sistema (dias, tipos, situações, finalidades) | **Defeito da prova.** O rótulo foi presumido e o real é outro. A informação está no destino. Corrigida (cefc9211f). | nenhum |
| Tipo do OID do certificado ICP-Brasil (TBTIPOOID) | **Parcial.** Os 85 OIDs entraram, mas 31 ficaram como "outro" (número e UF de registro no conselho, CPF, CNPJ), e o vínculo com o conselho ficou vazio. | **alto:** a assinatura digital não lê o número do conselho (CRM e equivalentes) do certificado. **Corrigido na carga (cefc9211f).** |
| Local de realização do procedimento SUS (TBLOCSUS) | **Falta real.** 2.052 relações procedimento × local não estão no destino: 2.002 "no próprio estabelecimento" e 50 em domicílio, via pública ou outro. | baixo a médio: só as 50 fora do estabelecimento importam para a produção SUS. Decidir o domínio. |
| Exigência de filiação na recepção (TBDIGITAR_FILIACAO) | Falha prevista. O valor em uso ("ambos") está certo; "só mãe" e "só pai" não são representáveis. | nenhum neste cliente |
| Disponibilidade do fornecedor (TBDISPON) | **Falta silenciosa.** "Não informada" virou "horário comercial" nos 2.336 fornecedores. | baixo: decidir o valor "não informada" |
| Controle do beneficiário da operadora (CDTPCTRCONTRAT) | Sem dado neste cliente (0 linhas consumidoras); a equivalência de domínio não está provada. | nenhum aqui; alto para operadora |

## Conclusão

- Nenhuma linha fora tem dano alto para a carga, **exceto o tipo do OID da ICP-Brasil**, que é correção do mapa da carga
  (de-para de 8 rótulos e o vínculo com o conselho). Corrigida na carga (cefc9211f) e medida no ensaio pc18.
- Itens de decisão de produto, sem reabrir ensaio:
  - local de realização SUS;
  - disponibilidade "não informada" do fornecedor;
  - inscrição do conselho no RPA;
  - filiação "só mãe" ou "só pai";
  - tipo de controle da operadora.
