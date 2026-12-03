// Gravação comum do fato contábil (C2-093): as regras do domínio chegam injetadas; o valor zero não grava; o mesmo
// efeito vivo é repetição; o crédito de glosa revertida do repasse (lançamento positivo, sem estorno) publica o fato
// `repasse` com o valor absoluto e o desconto publica `descontoRepasse`. Transação falsa, nenhum banco.
import { describe, expect, it, vi } from 'vitest';
import type { TxOperacao } from '@sgh/nucleo';
import { gravarFatosDoRepasse } from './fato-repasse.js';
import {
  gravarFatosPublicados,
  type PedidoFatoPublicado,
  type RegrasPublicacaoFato,
} from './publicacao-fato.js';

type Linha = Record<string, unknown>;

function txFalsa(opcoes: { repasse?: Linha[]; jaPublicado?: boolean } = {}) {
  const incluidos: { tabela: string; valores: Linha }[] = [];
  const tx = {
    async uma(sql: string): Promise<Linha | null> {
      if (sql.includes('FROM evento_contabil')) return { id: 7 };
      if (sql.includes('FROM fato_contabil f')) return opcoes.jaPublicado ? { id: 1, estornos: 0 } : null;
      return null;
    },
    async consultar(sql: string): Promise<Linha[]> {
      if (sql.includes('FROM lancamento_repasse l')) return opcoes.repasse ?? [];
      return [];
    },
    async incluir(tabela: string, valores: Linha): Promise<number> {
      incluidos.push({ tabela, valores });
      return 100 + incluidos.length;
    },
  } as unknown as TxOperacao;
  return { tx, incluidos };
}

const regras = (): RegrasPublicacaoFato & { chamadas: PedidoFatoPublicado[] } => {
  const chamadas: PedidoFatoPublicado[] = [];
  return {
    chamadas,
    fatoParaPublicar: (f) => {
      chamadas.push(f);
      if (f.valorCentavos === 0) return null;
      return {
        tipo: f.tipo,
        entidade: f.entidade,
        entidadeId: f.entidadeId,
        data: f.data,
        competencia: `${f.data.slice(0, 7)}-01`,
        valor: (f.valorCentavos / 100).toFixed(2),
        centroCusto: f.centroCusto,
        documento: f.documento,
        campos: f.campos,
        conteudo: `${f.tipo}|${f.valorCentavos}`,
      };
    },
    estornosDosFatos: vi.fn(() => []),
  };
};

const pedido = (valorCentavos: number): PedidoFatoPublicado => ({
  tipo: 'repasse',
  entidade: 'lancamento_repasse',
  entidadeId: 3,
  data: '2026-10-15',
  valorCentavos,
  centroCusto: null,
  documento: 'repasse lançamento 3',
  campos: {},
});

describe('gravarFatosPublicados (regras injetadas)', () => {
  it('grava o fato pendente pela regra injetada; o valor zero não grava', async () => {
    const r = regras();
    const { tx, incluidos } = txFalsa();
    const res = await gravarFatosPublicados(r, tx, 2, [pedido(1234), pedido(0)]);
    expect(r.chamadas).toHaveLength(2);
    expect(res).toEqual({ gravados: [101], repetidos: 0, semEfeito: 1 });
    expect(incluidos[0]?.tabela).toBe('fato_contabil');
    expect(incluidos[0]?.valores).toMatchObject({
      estabelecimento_id: 2,
      evento_contabil_id: 7,
      valor: '12.34',
      competencia: '2026-10-01',
      situacao: 'pendente',
      estorno: false,
    });
  });

  it('o mesmo efeito vivo é repetição (nada gravado)', async () => {
    const { tx, incluidos } = txFalsa({ jaPublicado: true });
    const res = await gravarFatosPublicados(regras(), tx, 2, [pedido(500)]);
    expect(res).toEqual({ gravados: [], repetidos: 1, semEfeito: 0 });
    expect(incluidos).toHaveLength(0);
  });
});

describe('gravarFatosDoRepasse (crédito da glosa revertida, também pelo worker)', () => {
  it('o crédito publica `repasse` e o desconto `descontoRepasse`, pelo valor absoluto', async () => {
    const r = regras();
    const { tx, incluidos } = txFalsa({
      repasse: [
        {
          id: 3,
          valor: '80.00',
          data_lancamento: '2026-10-15',
          tipo_lancamento: 'ajuste',
          tipo_favorecido: 'profissional',
          evento_repasse_id: 9,
          original: null,
          natureza: 'credito',
        },
        {
          id: 4,
          valor: '30.00',
          data_lancamento: '2026-10-16',
          tipo_lancamento: 'ajuste',
          tipo_favorecido: 'profissional',
          evento_repasse_id: 10,
          original: null,
          natureza: 'desconto',
        },
      ],
    });
    await gravarFatosDoRepasse(r, tx, 2, [3, 4]);
    expect(r.chamadas.map((c) => [c.tipo, c.valorCentavos, c.entidadeId])).toEqual([
      ['repasse', 8000, 3],
      ['descontoRepasse', 3000, 4],
    ]);
    expect(incluidos.filter((i) => i.tabela === 'fato_contabil')).toHaveLength(2);
  });

  it('sem lançamento, nada lido nem gravado', async () => {
    const { tx, incluidos } = txFalsa();
    await gravarFatosDoRepasse(regras(), tx, 2, []);
    expect(incluidos).toHaveLength(0);
  });
});
