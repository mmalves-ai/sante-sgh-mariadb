// W0-10 (M2): a cópia do prontuário pedida pelo portal leva o texto dos registros pelo leitor do PEP, no contexto do
// estabelecimento da sessão do titular (a ligação refeita na montagem por módulos, F2.2 onda 5b).
import { describe, expect, it } from 'vitest';
import { comoTextoFormatado } from '../pep/prontuario-porta-propria.js';
import type { PortaProntuario } from '../pep/porta.js';
import { geradorPdfAssinado, leitorProntuarioCopia, TETO_REGISTROS_COPIA } from './ligacoes.js';
import type { ContextoPortal, ContextoPortalNucleo, PortaPortalPaciente } from './porta.js';

const NUCLEO = {
  cliente: 'rede-x',
  estabelecimento: { id: 7 },
  usuario: null,
  correlacao: 'portal-paciente',
  rede: 'rede-x',
  hospital: 'H1',
} as unknown as ContextoPortalNucleo;

function montar(registros: unknown[], truncado = false) {
  const chamadas: { contexto: unknown; paciente: number; teto: number }[] = [];
  const porta = {
    contexto: async (c: ContextoPortal) => {
      expect(c).toEqual({ rede: 'rede-x', hospital: 'H1' });
      return NUCLEO;
    },
  } as unknown as PortaPortalPaciente;
  const prontuario = {
    textos: async (contexto: unknown, paciente: number, _f: unknown, teto: number) => {
      chamadas.push({ contexto, paciente, teto });
      return { registros, truncado };
    },
  } as unknown as PortaProntuario;
  return { ler: leitorProntuarioCopia(porta, prontuario), chamadas };
}

describe('W0-10 (M2): texto do prontuário na cópia do portal', () => {
  it('lê os registros do titular no estabelecimento da sessão e põe o texto na seção da cópia', async () => {
    const m = montar([
      {
        id: 2,
        dataHora: '2026-10-02T09:30:00',
        modelo: 'EVOLUCAO',
        cbo: null,
        rtf: comoTextoFormatado('Paciente estável, sem queixas.'),
      },
      { id: 1, dataHora: '2026-10-01T08:00:00', modelo: null, cbo: null, rtf: null },
    ]);
    const secoes = await m.ler({ rede: 'rede-x', hospital: 'H1' }, 1001);
    expect(m.chamadas).toEqual([{ contexto: NUCLEO, paciente: 1001, teto: TETO_REGISTROS_COPIA }]);
    expect(secoes).toHaveLength(1);
    expect(secoes[0]!.titulo).toBe('Registros do prontuário');
    expect(secoes[0]!.linhas).toHaveLength(2);
    expect(secoes[0]!.linhas[0]).toMatch(/^2026-10-02 09:30 · EVOLUCAO: /);
    expect(secoes[0]!.linhas[0]).toContain('Paciente estável, sem queixas.');
    expect(secoes[0]!.linhas[1]).toBe('2026-10-01 08:00 · Registro: ');
  });

  it('sem registros, diz que não há; acima do teto, avisa que os mais antigos ficam para outra cópia', async () => {
    expect(await montar([]).ler({ rede: 'rede-x', hospital: 'H1' }, 5)).toEqual([
      { titulo: 'Registros do prontuário', linhas: ['Nenhum registro.'] },
    ]);
    const [s] = await montar(
      [{ id: 3, dataHora: null, modelo: 'X', cbo: null, rtf: comoTextoFormatado('a') }],
      true,
    ).ler({ rede: 'rede-x', hospital: 'H1' }, 5);
    expect(s!.linhas.at(-1)).toBe(
      `(os registros mais antigos ficam para outra cópia: teto de ${TETO_REGISTROS_COPIA} por cópia)`,
    );
  });

  it('texto formatado ilegível não derruba a cópia', async () => {
    const [s] = await montar([
      { id: 4, dataHora: '2026-10-03T10:00:00', modelo: 'X', cbo: null, rtf: '{\\rtf1 {\\' },
    ]).ler({ rede: 'rede-x', hospital: 'H1' }, 5);
    expect(s!.linhas).toHaveLength(1);
    expect(s!.linhas[0]).toMatch(/^2026-10-03 10:00 · X: /);
  });
});

describe('W0-10: PDF assinado do portal pela emissão do módulo de assinatura', () => {
  it('com a emissão presente, o gerador é ligado e gera o PDF da assinatura no contexto do portal', async () => {
    const chamadas: { c: unknown; assinatura: number }[] = [];
    const pdf = new Uint8Array([0x25, 0x50, 0x44, 0x46]);
    const gerar = geradorPdfAssinado({
      gerarPdfAssinado: async (c, assinatura) => {
        chamadas.push({ c, assinatura });
        return pdf;
      },
    });
    expect(gerar).not.toBeNull();
    expect(await gerar!({ rede: 'rede-x', hospital: 'H1' }, 42)).toBe(pdf);
    expect(chamadas).toEqual([{ c: { rede: 'rede-x', hospital: 'H1' }, assinatura: 42 }]);
  });

  it('sem a emissão, fica nulo (o portal segue sem o PDF, sem erro)', () => {
    expect(geradorPdfAssinado(null)).toBeNull();
  });
});
