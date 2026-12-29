// Cadastro do evento de repasse (o que se paga ou se desconta do médico: honorário, plantão, taxa), no banco do cliente.
// Toda regra, lançamento e apuração pede um evento: sem cadastro, o hospital novo não faz repasse nenhum.
// Contrato de efeito (evento-repasse-propria.int.spec.ts): `evento_repasse` do estabelecimento, com código único;
// alterar muda o nome e a situação (a natureza fica, porque os lançamentos já feitos dependem dela); nada é apagado.
import { z } from 'zod';
import {
  type ContextoPortaPropria,
  entradaValida,
  naoEncontrado,
  num,
  PortaEstabelecimentoPropria,
  recusaRegra,
} from '../../porta-estabelecimento-propria.js';

export const PORTA_EVENTO_REPASSE = Symbol('PORTA_EVENTO_REPASSE');
type Linha = Record<string, unknown>;

const nome = z.string().trim().min(3, 'Informe o nome (ao menos 3 letras).').max(150);
const esquemaIncluir = z
  .object({
    codigo: z.string().trim().min(1, 'Informe o código.').max(30),
    nome,
    natureza: z.enum(['rendimento', 'desconto']),
  })
  .strict();
const esquemaAlterar = z.object({ versao: z.number().int().positive(), nome, ativo: z.boolean() }).strict();

export class PortaEventoRepassePropria extends PortaEstabelecimentoPropria {
  constructor(nucleo: ConstructorParameters<typeof PortaEstabelecimentoPropria>[0], cliente: string) {
    super(nucleo, cliente, ['evento_repasse'], 'repasse.evento');
  }

  listar(c: ContextoPortaPropria) {
    return this.ler(c, 'lista', async (l, est) =>
      (
        await l.consultar<Linha>(
          `SELECT id, versao, codigo, nome, natureza, ativo FROM evento_repasse
            WHERE estabelecimento_id = ? ORDER BY ativo DESC, nome, id LIMIT 500`,
          [est.id],
        )
      ).map((x) => ({
        id: num(x['id']),
        versao: num(x['versao']),
        codigo: String(x['codigo']),
        nome: String(x['nome']),
        natureza: String(x['natureza']),
        ativo: Boolean(num(x['ativo'])),
      })),
    );
  }

  incluir(c: ContextoPortaPropria, entrada: unknown): Promise<{ id: number }> {
    const e = entradaValida(esquemaIncluir, entrada);
    return this.gravar(c, 'repasse.evento.incluir', ['evento_repasse'], async (tx, est) => {
      if (
        await tx.uma('SELECT id FROM evento_repasse WHERE estabelecimento_id = ? AND codigo = ?', [
          est.id,
          e.codigo,
        ])
      )
        throw recusaRegra('Evento recusado', [
          { campo: 'codigo', mensagem: 'Já existe um evento com este código.' },
        ]);
      const novo = await tx.incluir('evento_repasse', {
        estabelecimento_id: est.id,
        codigo: e.codigo,
        nome: e.nome,
        natureza: e.natureza,
        tipo_lancamento: e.natureza === 'desconto' ? 'debito' : 'credito',
        // Vale também para a produção que já existe quando o hospital começa a usar o repasse.
        vigencia_inicio: '2000-01-01',
        ativo: true,
      });
      return { tabela: 'evento_repasse', id: novo };
    });
  }

  alterar(c: ContextoPortaPropria, id: number, entrada: unknown): Promise<{ id: number }> {
    const e = entradaValida(esquemaAlterar, entrada);
    return this.gravar(c, 'repasse.evento.alterar', ['evento_repasse'], async (tx, est) => {
      if (
        !(await tx.uma('SELECT id FROM evento_repasse WHERE id = ? AND estabelecimento_id = ?', [id, est.id]))
      )
        throw naoEncontrado('Evento de repasse');
      await tx.alterar('evento_repasse', id, e.versao, { nome: e.nome, ativo: e.ativo });
      return { tabela: 'evento_repasse', id };
    });
  }
}
