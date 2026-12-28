// A regra de horário escolhida pelo serviço da prescrição: hospital sem regra nenhuma (24 horas a partir da hora, com os
// horários gerais e a renovação emendada na vigente) e hospital com regra só para outra unidade (falta cadastro).
import { describe, expect, it } from 'vitest';
import type { ContextoPrescricao, PortaPrescricao } from './prescricao-porta.js';
import { ServicoPrescricao } from './prescricao-servico.js';
import type { AtendimentoDaPrescricao, RegraHorarioLida } from './tipos-pep.js';

const C = {} as ContextoPrescricao;
const INTERNADO: AtendimentoDaPrescricao = {
  id: 1,
  numero: 1,
  paciente: 1,
  tipo: 'I',
  aberto: true,
  bloco: '3',
  unidade: 19,
  convenio: null,
};
const GERAIS = new Map([[3, ['0600', '1400', '2200']]]);
const regra = (id: number, x: Partial<RegraHorarioLida> = {}): RegraHorarioLida => ({
  id,
  tipoAtendimento: 'I',
  horarioInicial: '0700',
  considerar: 0,
  padrao: false,
  grade: GERAIS,
  ...x,
});
const servico = (
  regras: RegraHorarioLida[],
  porUnidade: Map<number, number[]> = new Map(),
  prescricoes: { inicio: string; fim: string; suspensaoEm: string | null }[] = [],
) =>
  new ServicoPrescricao({
    regras: async () => ({ regras, porBloco: new Map(), porUnidade, gerais: GERAIS }),
    prescricoes: async () => prescricoes,
  } as unknown as PortaPrescricao);

describe('vigência da prescrição pelo serviço', () => {
  it('hospital sem regra: usa os horários gerais e o seguinte emenda no fim da vigente', async () => {
    const vigente = { inicio: '2026-06-20T10:00', fim: '2026-06-21T09:59', suspensaoEm: null };
    const v = await servico([], new Map(), [vigente]).vigencias(C, INTERNADO, '2026-06-21T08:00:00');
    expect(v.grade.get(3)).toEqual(['0600', '1400', '2200']);
    expect(v.seguinte).toEqual({ inicio: '2026-06-21T10:00', fim: '2026-06-22T09:59' });
    // A suspensa não segura o período.
    const s = await servico([], new Map(), [{ ...vigente, suspensaoEm: '2026-06-21T07:00' }]).vigencias(
      C,
      INTERNADO,
      '2026-06-21T08:00:00',
    );
    expect(s.seguinte.inicio).toBe('2026-06-22T08:00');
  });
  it('hospital com regra só para outra unidade: recusa e orienta o cadastro', async () => {
    await expect(
      servico([regra(5)], new Map([[20, [5]]])).vigencias(C, INTERNADO, '2026-06-21T08:00:00'),
    ).rejects.toThrow('Sem regra de horário de medicação');
  });
  it('unidade com regra de outro tipo de atendimento e a de internação: vale a de internação', async () => {
    const v = await servico(
      [regra(5, { tipoAtendimento: 'E' }), regra(6), regra(7, { padrao: true })],
      new Map([[19, [5, 6]]]),
    ).vigencias(C, INTERNADO, '2026-06-21T08:00:00');
    expect(v.regra.id).toBe(6);
  });
});
