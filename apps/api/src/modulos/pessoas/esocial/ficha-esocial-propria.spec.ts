// A gravação da ficha do eSocial do vínculo no banco próprio (ficha-esocial-propria.ts), sem banco: o contrato de efeito
// (ficha nova só sem ficha, troca só com a versão lida, o texto cifrado gravado como chegou, nada gravado na recusa).
import { ErroOperacao, type TxOperacao } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import { gravarFichaEsocial, TABELA_FICHA_ESOCIAL } from './ficha-esocial-propria.js';

type Gravacao = { op: 'incluir' | 'alterar'; tabela: string; id?: number; versao?: number; valores: unknown };

/** Transação falsa: cada consulta devolve a próxima resposta da fila; as gravações ficam registradas. */
function txFalsa(respostas: Record<string, unknown>[][]) {
  const fila = [...respostas];
  const gravadas: Gravacao[] = [];
  const proxima = async () => fila.shift() ?? [];
  const tx = {
    consultar: proxima,
    consultarParaAtualizar: proxima,
    uma: async () => (await proxima())[0] ?? null,
    incluir: async (tabela: string, valores: unknown) => {
      gravadas.push({ op: 'incluir', tabela, valores });
      return 41;
    },
    alterar: async (tabela: string, id: number, versao: number, valores: unknown) => {
      gravadas.push({ op: 'alterar', tabela, id, versao, valores });
      return versao + 1;
    },
  } as unknown as TxOperacao;
  return { tx, gravadas };
}

const codigo = async (p: Promise<unknown>) => {
  try {
    await p;
    return 'ok';
  } catch (e) {
    return e instanceof ErroOperacao ? String(e.problema.codigo) : String(e);
  }
};

const VINCULO = [{ id: 9 }];
const USUARIO = [{ id: 5 }];
const x = { vinculo: 9, dadosCifrados: 'cifra', versao: null as number | null, por: 'dp' };

describe('ficha do eSocial do vínculo no banco próprio', () => {
  it('ficha nova: grava o texto cifrado no vínculo do estabelecimento da sessão, versão 1', async () => {
    const { tx, gravadas } = txFalsa([VINCULO, USUARIO, []]);
    expect(await gravarFichaEsocial(tx, 3, x)).toEqual({ id: 41, versao: 1 });
    expect(gravadas).toEqual([
      {
        op: 'incluir',
        tabela: TABELA_FICHA_ESOCIAL,
        valores: { estabelecimento_id: 3, vinculo_trabalho_id: 9, dados_cifrados: 'cifra' },
      },
    ]);
  });

  it('troca só com a versão lida: altera a mesma linha e devolve a versão nova', async () => {
    const { tx, gravadas } = txFalsa([VINCULO, USUARIO, [{ id: 41, estabelecimento_id: 3, versao: 2 }]]);
    expect(await gravarFichaEsocial(tx, 3, { ...x, dadosCifrados: 'cifra-2', versao: 2 })).toEqual({
      id: 41,
      versao: 3,
    });
    expect(gravadas).toEqual([
      {
        op: 'alterar',
        tabela: TABELA_FICHA_ESOCIAL,
        id: 41,
        versao: 2,
        valores: { dados_cifrados: 'cifra-2' },
      },
    ]);
  });

  it('recusa sem gravar: vazia, vínculo de fora, nova com ficha existente, versão velha, ficha de outro estabelecimento', async () => {
    const casos: [Record<string, unknown>[][], typeof x, string][] = [
      [[], { ...x, dadosCifrados: '' }, 'ficha-vazia'],
      [[[]], x, 'vinculo-inexistente'],
      [[VINCULO, USUARIO, [{ id: 41, estabelecimento_id: 3, versao: 1 }]], x, 'desatualizado'],
      [
        [VINCULO, USUARIO, [{ id: 41, estabelecimento_id: 3, versao: 4 }]],
        { ...x, versao: 3 },
        'desatualizado',
      ],
      [[VINCULO, USUARIO, []], { ...x, versao: 1 }, 'desatualizado'],
      [
        [VINCULO, USUARIO, [{ id: 41, estabelecimento_id: 8, versao: 1 }]],
        { ...x, versao: 1 },
        'desatualizado',
      ],
    ];
    for (const [respostas, entrada, esperado] of casos) {
      const { tx, gravadas } = txFalsa(respostas);
      expect(await codigo(gravarFichaEsocial(tx, 3, entrada))).toBe(esperado);
      expect(gravadas).toEqual([]);
    }
  });
});
