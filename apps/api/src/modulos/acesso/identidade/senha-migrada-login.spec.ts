// Senha migrada no login (dono, 07/12/2026): a credencial embrulhada (argon2id do SHA-1 da origem) confere pela
// fórmula da origem, só a conta ativa entra, a fórmula fixada no ambiente restringe e o aviso leva só o nome da
// fórmula. Porta de teste em memória; senhas e sais sintéticos, argon2id barato.
import { cifrarSenha, type FormulaSenhaMigrada, resumoDaOrigem } from '@sgh/dominio-acesso';
import { describe, expect, it } from 'vitest';
import { type PortaIdentidade, ServicoIdentidade } from './servico-identidade.js';
import type { ContaIdentidade } from './tipos-identidade.js';

const BARATO = { memoria: 8_192, passes: 1, paralelismo: 1 };
const SAL = 'SALSINTETICO0000001';

const conta = (login: string, o: Partial<ContaIdentidade> = {}): ContaIdentidade => ({
  login,
  id: 500,
  nomeExibicao: login,
  ativo: true,
  bloqueado: false,
  grupo: null,
  senhaPresente: false,
  criptografada: false,
  comSalt: false,
  senhaAlteradaEm: null,
  redefinicaoObrigatoria: false,
  senhaMigrada: true,
  ...o,
});

async function montar(
  o: { formulas?: readonly FormulaSenhaMigrada[]; conta?: Partial<ContaIdentidade> } = {},
) {
  const embrulho = await cifrarSenha(resumoDaOrigem('Antiga#1', SAL, 'sha1-sal-senha') as string, BARATO);
  const lidos: string[] = [];
  const porta = {
    prontas: async () => true,
    conta: async (_h: string, login: string) => (login === 'SINT.MIG' ? conta(login, o.conta) : null),
    autenticarMigrada: async (
      _h: string,
      login: string,
      _id: number,
      senha: string,
      conferir: (s: string, sal: string | null, e: string | null) => Promise<string | null>,
    ) => {
      lidos.push(login);
      return { formula: await conferir(senha, SAL, embrulho) };
    },
  } as unknown as PortaIdentidade;
  const avisos: { m: string; c: Record<string, unknown> }[] = [];
  const s = new ServicoIdentidade({
    porta,
    chave: null,
    emissor: 'Produto sintético',
    argon2: BARATO,
    aviso: (m, c) => avisos.push({ m, c }),
    ...(o.formulas ? { formulasSenhaMigrada: o.formulas } : {}),
  });
  return { s, avisos, lidos };
}

describe('senha migrada no login', () => {
  it('confere pela fórmula da origem e devolve migrada-ok com só o nome da fórmula', async () => {
    const { s, avisos } = await montar();
    expect(await s.autenticar('pc', 'SINT.MIG', 'Antiga#1')).toMatchObject({
      tipo: 'migrada-ok',
      formula: 'sha1-sal-senha',
      conta: { login: 'SINT.MIG', id: 500 },
    });
    expect(avisos).toEqual([
      { m: 'senha migrada conferida', c: { hospital: 'pc', formula: 'sha1-sal-senha' } },
    ]);
    expect(JSON.stringify(avisos)).not.toMatch(/Antiga|argon2id|SALSINT/);
  });

  it('senha errada: forte-invalida (sem cair no legado)', async () => {
    const { s } = await montar();
    expect(await s.autenticar('pc', 'SINT.MIG', 'Errada#1')).toEqual({ tipo: 'forte-invalida' });
  });

  it('conta bloqueada ou inativa: recusa sem ler a credencial', async () => {
    for (const c of [{ bloqueado: true }, { ativo: false }]) {
      const { s, lidos } = await montar({ conta: c });
      expect(await s.autenticar('pc', 'SINT.MIG', 'Antiga#1')).toEqual({ tipo: 'forte-invalida' });
      expect(lidos).toEqual([]);
    }
  });

  it('fórmula fixada no ambiente: só ela confere', async () => {
    const outra = await montar({ formulas: ['sha1-senha-sal'] });
    expect(await outra.s.autenticar('pc', 'SINT.MIG', 'Antiga#1')).toEqual({ tipo: 'forte-invalida' });
    const certa = await montar({ formulas: ['sha1-sal-senha'] });
    expect(await certa.s.autenticar('pc', 'SINT.MIG', 'Antiga#1')).toMatchObject({ tipo: 'migrada-ok' });
  });
});
