import { describe, expect, it } from 'vitest';
import {
  type AlcadaCadastro,
  problemasDoCadastroDaAlcada,
  problemasDaLigacaoAlcada,
  problemasDaRegraRol,
  problemasDeSobreposicao,
  type RegraRolCadastro,
  vigenciasSobrepoem,
} from './cadastro-rol-alcada.js';

const regra: RegraRolCadastro = {
  procedimento: 10,
  exigeAutorizacao: true,
  exigeAuditoria: false,
  exigePericia: false,
  exigeJunta: false,
  nivelAutorizacao: null,
  sexoPermitido: null,
  idadeMinima: null,
  idadeMaxima: null,
  quantidadeMaximaSolicitacao: null,
  quantidadeMaximaDia: null,
  quantidadeMaximaMes: null,
  quantidadeMaximaAno: null,
  intervaloMinimoDias: null,
  inicio: '2026-01-01',
  fim: null,
};
const alcada: AlcadaCadastro = {
  usuario: 7,
  nivel: 2,
  tipoAutorizador: 'medico',
  superior: null,
  valorLimite: 1000,
  autorizaGuia: true,
  autorizaProcedimento: false,
  autorizaProrrogacao: false,
  negaItem: false,
  inicio: '2026-01-01',
  fim: null,
};
const codigos = (p: readonly { codigo: string }[]) => p.map((x) => x.codigo);

describe('regra de cobertura do rol', () => {
  it('aceita a regra mínima', () => expect(problemasDaRegraRol(regra)).toEqual([]));
  it('recusa faixa de idade invertida, sexo fora da lista e vigência invertida', () => {
    const p = problemasDaRegraRol({
      ...regra,
      idadeMinima: 40,
      idadeMaxima: 18,
      sexoPermitido: 'x' as never,
      fim: '2025-12-31',
    });
    expect(codigos(p)).toEqual(['sexo-invalido', 'idade-maxima-abaixo-da-minima', 'fim-antes-do-inicio']);
  });
  it('recusa limite do dia acima do do mês, quantidade zero e junta sem auditoria', () => {
    const p = problemasDaRegraRol({
      ...regra,
      quantidadeMaximaDia: 5,
      quantidadeMaximaMes: 3,
      quantidadeMaximaSolicitacao: 0,
      exigeJunta: true,
    });
    expect(codigos(p)).toEqual([
      'quantidade-invalida',
      'quantidade-periodo-incoerente',
      'junta-sem-auditoria',
    ]);
  });
});

describe('alçada do autorizador', () => {
  it('aceita a alçada válida', () => expect(problemasDoCadastroDaAlcada(alcada, 3)).toEqual([]));
  it('recusa alçada sem poder, nível fora de 1 a 99 e superior de nível menor', () => {
    const p = problemasDoCadastroDaAlcada({ ...alcada, nivel: 0, autorizaGuia: false }, 0);
    expect(codigos(p)).toEqual(['nivel-invalido', 'alcada-sem-poder', 'superior-de-nivel-menor']);
  });
});

describe('ligação da alçada ao auditor', () => {
  const base = {
    categoriaAuditor: 'medico' as const,
    alcada: {
      tipoAutorizador: 'medico' as const,
      valorLimite: 800,
      ativo: true,
      inicio: '2026-01-01',
      fim: null,
    },
    limiteDoAuditor: 500,
    hoje: '2026-06-01',
  };
  it('liga a alçada vigente da mesma categoria', () => expect(problemasDaLigacaoAlcada(base)).toEqual([]));
  it('recusa limite acima da alçada, outra categoria e alçada vencida', () => {
    const p = problemasDaLigacaoAlcada({
      ...base,
      categoriaAuditor: 'enfermeiro',
      alcada: { ...base.alcada, fim: '2026-03-31' },
      limiteDoAuditor: 900,
    });
    expect(codigos(p)).toEqual([
      'alcada-fora-da-vigencia',
      'alcada-de-outra-categoria',
      'limite-acima-da-alcada',
    ]);
  });
});

describe('sobreposição de vigência (regra do rol e alçada)', () => {
  it('fim aberto sobrepõe tudo o que vem depois; períodos colados no mesmo dia sobrepõem', () => {
    expect(vigenciasSobrepoem({ inicio: '2026-01-01', fim: null }, { inicio: '2030-01-01', fim: null })).toBe(
      true,
    );
    expect(
      vigenciasSobrepoem({ inicio: '2026-01-01', fim: '2026-03-31' }, { inicio: '2026-03-31', fim: null }),
    ).toBe(true);
  });
  it('período encerrado antes do início da nova não sobrepõe', () => {
    expect(
      vigenciasSobrepoem({ inicio: '2026-04-01', fim: null }, { inicio: '2026-01-01', fim: '2026-03-31' }),
    ).toBe(false);
    expect(
      vigenciasSobrepoem({ inicio: '2026-01-01', fim: '2026-02-28' }, { inicio: '2026-03-01', fim: null }),
    ).toBe(false);
  });
  it('devolve o código da recusa pelo tipo', () => {
    const v = [{ inicio: '2026-01-01', fim: null }];
    expect(problemasDeSobreposicao('regra', { inicio: '2026-05-01', fim: null }, v)).toEqual([
      { codigo: 'regra-sobreposta', campo: 'inicio' },
    ]);
    expect(problemasDeSobreposicao('alcada', { inicio: '2025-01-01', fim: '2025-12-31' }, v)).toEqual([]);
    expect(problemasDeSobreposicao('alcada', { inicio: '2025-06-01', fim: '2026-01-01' }, v)[0]?.codigo).toBe(
      'alcada-sobreposta',
    );
  });
});
