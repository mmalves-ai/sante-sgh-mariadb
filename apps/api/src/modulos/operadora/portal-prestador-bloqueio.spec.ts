// O bloqueio do portal do prestador por tentativas vai ao banco em UTC, como os outros instantes da conta: gravado na
// hora do hospital, o instante já nascia passado.
import { describe, expect, it } from 'vitest';
import { ServicoPortalPrestador } from './portal-prestador-servico.js';

type Args = ConstructorParameters<typeof ServicoPortalPrestador>;

function montar(conta: Record<string, unknown>, agoraDaPorta = '2026-10-26T13:00:00') {
  const tentativas: Record<string, unknown>[] = [];
  const porta = {
    acessoParaEntrada: async () => ({ id: 7, login: 'a@b.c', prestador: 1, senhaResumo: null, ...conta }),
    relogio: async () => ({ hoje: '2026-10-26', agora: agoraDaPorta }),
    gravar: async (_c: unknown, _t: unknown, fn: (g: unknown) => Promise<unknown>) =>
      fn({
        tentativaPortal: async (t: Record<string, unknown>) => {
          tentativas.push(t);
          return { id: 7, alteradas: 1 };
        },
        ativarAcesso: async () => ({ id: 7 }),
      }),
  };
  const servico = new ServicoPortalPrestador(
    porta as unknown as Args[0],
    {} as Args[1],
    { exigir: async () => undefined } as unknown as Args[2],
    'rede-teste',
    Buffer.alloc(32, 1),
    'produto-teste',
    () => new Date('2026-10-26T13:00:00Z'),
  );
  return { servico, tentativas };
}
const ENTRADA = { login: 'a@b.c', senha: 'errada', codigo: '000000' };

describe('ServicoPortalPrestador: relógio do bloqueio e da ativação', () => {
  it('às 10 h de Brasília (13 h UTC) o bloqueio vai até 13h15 UTC', async () => {
    const { servico, tentativas } = montar({ situacao: 'ativo', bloqueadoAte: null });
    await expect(servico.entrar('1', ENTRADA, '10.1.0.1')).rejects.toThrow();
    expect(tentativas).toEqual([
      expect.objectContaining({ agora: '2026-10-26T13:00:00', bloqueioAte: '2026-10-26T13:15:00' }),
    ]);
  });

  it('o código de ativação vencido há minutos é recusado; o que ainda vale, aceito', async () => {
    const ativar = (validade: string) =>
      montar({ situacao: 'pendente', ativacaoValidaAte: validade }).servico.ativar(
        '1',
        { login: 'a@b.c', senha: 'Senha#Nova2026', codigo: 'codigo' } as never,
        '10.1.0.2',
      );
    await expect(ativar('2026-10-26T12:30:00')).rejects.toThrow();
    expect((await ativar('2026-10-26T13:30:00')).otpauth).toContain('otpauth://');
  });
});
