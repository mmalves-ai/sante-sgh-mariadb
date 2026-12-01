// R2-1 e R2-7 da revisão L' (G3), provados por comportamento (R''-4): o título migrado sem credor ligado tem o credor
// nulo (o código da origem nunca vira id), e nenhum caminho de quitação o paga: remessa (exigirCredorLigadoDasParcelas)
// e compensação do adiantamento (credorRecusadoNaCompensacao). Sem banco: a consulta é falsa e só devolve as linhas.
import { ErroOperacao } from '@sgh/nucleo';
import { describe, expect, it } from 'vitest';
import { credorRecusadoNaCompensacao, exigirCredorLigadoDasParcelas } from './credor-ligado-propria.js';
import { credorLigadoDe } from './porta-propria.js';
import { montarRemessaPix } from './pagamento-eletronico-propria.js';

const SEM = { empresa_fornecedora_id: null, profissional_id: null, colaborador_id: null };

function txFalsa(linhas: Record<string, unknown>[]) {
  const consultas: { sql: string; params: unknown[] }[] = [];
  return {
    consultas,
    tx: {
      consultar: async (sql: string, params: unknown[]) => {
        consultas.push({ sql, params });
        return linhas;
      },
    } as unknown as Parameters<typeof exigirCredorLigadoDasParcelas>[0],
  };
}
const codigo = async (p: Promise<unknown>) => {
  try {
    await p;
  } catch (e) {
    if (e instanceof ErroOperacao) return String(e.problema['codigo'] ?? e.problema.type ?? '');
    throw e;
  }
  return 'ok';
};

describe('credorLigadoDe (R2-1)', () => {
  it('liga o fornecedor, o profissional ou o colaborador, nessa ordem', () => {
    expect(credorLigadoDe({ ...SEM, empresa_fornecedora_id: 7 })).toBe(7);
    expect(credorLigadoDe({ ...SEM, profissional_id: '9' })).toBe(9);
    expect(credorLigadoDe({ ...SEM, colaborador_id: 4 })).toBe(4);
  });
  it('no migrado sem par seguro é nulo, e o código da origem nunca vira id', () => {
    expect(credorLigadoDe({ ...SEM, credor_informado: '123' })).toBeNull();
    expect(credorLigadoDe({})).toBeNull();
  });
});

describe('exigirCredorLigadoDasParcelas (R2-7, remessa CNAB)', () => {
  it('sem parcelas não consulta', async () => {
    const f = txFalsa([]);
    expect(await codigo(exigirCredorLigadoDasParcelas(f.tx, []))).toBe('ok');
    expect(f.consultas).toHaveLength(0);
  });
  it('parcelas com credor ligado passam, e a consulta vai uma vez por parcela distinta', async () => {
    const f = txFalsa([
      { id: 1, ...SEM, empresa_fornecedora_id: 3 },
      { id: 2, ...SEM, colaborador_id: 5 },
    ]);
    expect(await codigo(exigirCredorLigadoDasParcelas(f.tx, [1, 2, 1]))).toBe('ok');
    expect(f.consultas[0]?.params).toEqual([1, 2]);
  });
  it('a parcela do título migrado sem credor ligado recusa com credor-nao-informado e o código da origem', async () => {
    const f = txFalsa([
      { id: 1, ...SEM, profissional_id: 3 },
      { id: 2, ...SEM, credor_informado: 'F-77' },
    ]);
    expect(await codigo(exigirCredorLigadoDasParcelas(f.tx, [1, 2]))).toBe('credor-nao-informado');
    const erro = await exigirCredorLigadoDasParcelas(f.tx, [1, 2]).catch((e: unknown) => e);
    expect(JSON.stringify((erro as ErroOperacao).problema)).toContain('F-77');
  });
});

describe('credorRecusadoNaCompensacao (R2-7, compensarAdiantamento)', () => {
  it('adiantamento e título com credor ligado: compensa', () => {
    expect(
      credorRecusadoNaCompensacao({ ...SEM, profissional_id: 2 }, { ...SEM, profissional_id: 2 }),
    ).toBeNull();
  });
  it('adiantamento migrado sem credor ligado: recusa', () => {
    expect(
      credorRecusadoNaCompensacao({ ...SEM, credor_informado: 'A1' }, { ...SEM, empresa_fornecedora_id: 1 })
        ?.codigo,
    ).toBe('credor-nao-informado');
  });
  it('título migrado sem credor ligado: recusa', () => {
    const r = credorRecusadoNaCompensacao(
      { ...SEM, empresa_fornecedora_id: 1 },
      { ...SEM, credor_informado: 'T9' },
    );
    expect(r?.codigo).toBe('credor-nao-informado');
    expect(r?.mensagem).toContain('T9');
  });
  it('o colaborador do adiantamento não conta (o adiantamento é de fornecedor ou profissional)', () => {
    expect(
      credorRecusadoNaCompensacao({ ...SEM, colaborador_id: 8 }, { ...SEM, colaborador_id: 8 })?.codigo,
    ).toBe('credor-nao-informado');
  });
});

// R''-7: no Pix, a parcela do título migrado sem credor ligado recusa com a regra dela ('credor-nao-informado', ligar o
// credor), e não como "outro tipo de credor"; o colaborador ligado continua fora do Pix pela regra própria.
describe("montarRemessaPix: o migrado sem credor ligado (R2-7, R''-7)", () => {
  const leitor = (linhas: Record<string, unknown>[]) =>
    ({
      uma: async () => ({
        id: 1,
        numero_agencia: '1',
        numero_conta: '2',
        sequencia_remessa: 0,
        codigo_compensacao: '001',
      }),
      consultar: async () => linhas,
    }) as unknown as Parameters<typeof montarRemessaPix>[0];
  const aberta = { saldo: 10, situacao: 'aberta', vencimento: '2026-12-01', em_remessa: 0 };
  it('migrado sem credor ligado: credor-nao-informado com o código da origem', async () => {
    const l = leitor([{ id: 3, ...aberta, ...SEM, credor_informado: 'F-77' }]);
    const erro = await montarRemessaPix(l, 1, 1, [3], '2026-12-01').catch((e: unknown) => e);
    expect((erro as ErroOperacao).problema['codigo'] ?? (erro as ErroOperacao).problema.type).toContain(
      'credor-nao-informado',
    );
    expect(JSON.stringify((erro as ErroOperacao).problema)).toContain('F-77');
  });
  it('colaborador ligado: a regra do Pix (só fornecedor e profissional)', async () => {
    const l = leitor([{ id: 3, ...aberta, ...SEM, colaborador_id: 4 }]);
    expect(await codigo(montarRemessaPix(l, 1, 1, [3], '2026-12-01'))).toBe('credor-sem-cadastro-bancario');
  });
});
