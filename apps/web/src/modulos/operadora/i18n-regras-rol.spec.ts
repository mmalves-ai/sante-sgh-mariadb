// 08-SGO L103 (P10): os textos da tela das regras do rol e das alçadas cobrem todo código de problema do domínio e os
// tipos e sexos do contrato da API.
import {
  problemasDaLigacaoAlcada,
  problemasDaRegraRol,
  problemasDoCadastroDaAlcada,
  SEXOS_REGRA_ROL,
  TIPOS_AUTORIZADOR as TIPOS_DOMINIO,
} from '@sgh/dominio-operadora';
import { describe, expect, it } from 'vitest';
import { SEXOS_ROL, TIPOS_AUTORIZADOR } from './api-regras-rol';
import { mensagensRegrasRol as m } from './i18n-regras-rol';

describe('textos das regras do rol e das alçadas', () => {
  it('cobrem os códigos de problema do domínio', () => {
    const codigos = [
      ...problemasDaRegraRol({
        procedimento: 0,
        exigeAutorizacao: false,
        exigeAuditoria: false,
        exigePericia: false,
        exigeJunta: true,
        nivelAutorizacao: 0,
        sexoPermitido: 'x' as never,
        idadeMinima: 200,
        idadeMaxima: 10,
        quantidadeMaximaSolicitacao: 0,
        quantidadeMaximaDia: 9,
        quantidadeMaximaMes: 3,
        quantidadeMaximaAno: null,
        intervaloMinimoDias: 0,
        inicio: 'x',
        fim: null,
      }),
      ...problemasDoCadastroDaAlcada(
        {
          usuario: 0,
          nivel: 5,
          tipoAutorizador: 'x' as never,
          superior: 1,
          valorLimite: -1,
          autorizaGuia: false,
          autorizaProcedimento: false,
          autorizaProrrogacao: false,
          negaItem: false,
          inicio: '2026-02-01',
          fim: '2026-01-01',
        },
        1,
      ),
      ...problemasDaLigacaoAlcada({
        categoriaAuditor: 'enfermeiro',
        alcada: { tipoAutorizador: 'medico', valorLimite: 10, ativo: false, inicio: '2026-01-01', fim: null },
        limiteDoAuditor: 20,
        hoje: '2026-06-01',
      }),
    ].map((p) => p.codigo);
    for (const c of codigos) expect(m.problemas, c).toHaveProperty(c);
    expect(new Set(codigos).size).toBe(Object.keys(m.problemas).length);
  });
  it('seguem as listas do domínio', () => {
    expect([...SEXOS_ROL]).toEqual([...SEXOS_REGRA_ROL]);
    expect([...TIPOS_AUTORIZADOR]).toEqual([...TIPOS_DOMINIO]);
    for (const t of TIPOS_AUTORIZADOR) expect(m.tipos[t].length).toBeGreaterThan(3);
  });
});
