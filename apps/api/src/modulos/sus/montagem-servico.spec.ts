// O serviço e a classificação do serviço automático do estabelecimento na montagem de ponta a ponta (F7, 06-SUS linha
// 61), com as regras em memória: a linha do BPA-I no BPA-Mag, o procedimento da APAC e a linha 03 do SISAIH01. Sem regra
// que alcance, os campos vão em branco (nada é presumido). Massa SINTÉTICA da porta em memória.
import type { RegrasDaCriticaSus } from '@sgh/dominio-faturamento';
import { describe, expect, it } from 'vitest';
import { CODIGOS_DA_MASSA as C, montarSaidasComServico } from './montagem-servico.spec-util.js';

const regra = (x: Partial<RegrasDaCriticaSus['servico'][number]> = {}) => ({
  id: 3,
  servicoClassificacao: 50,
  procedimento: null,
  grupo: 11,
  setor: null,
  local: null,
  urgencia: false,
  prioridade: 5,
  ativo: true,
  ...x,
});

const regras = (servico = [regra()]): RegrasDaCriticaSus => ({
  estabelecimento: 1,
  tipoPrestador: null,
  naturezaJuridica: null,
  prestador: [],
  servico,
  // O grupo 03 (procedimentos clínicos) alcança a consulta e a hemodiálise; o ECG (grupo 02) fica de fora.
  grupos: [{ id: 11, codigo: '03' }],
  instrumentos: {},
  codigosServico: {
    50: { servico: '135', classificacao: '001' },
    51: { servico: '126', classificacao: '002' },
  },
});

describe('montagem com o serviço e a classificação do serviço automático (06-SUS linha 61)', () => {
  it('BPA-I, APAC e SISAIH01 levam os códigos oficiais da regra que alcança; o de outro grupo vai em branco', async () => {
    const s = await montarSaidasComServico(regras());
    expect(s.bpaI).toContainEqual([C.consulta, '135', '001']);
    expect(s.apac).toEqual({ servico: '135', classificacao: '001' });
    expect(s.aih).toEqual([
      [C.consulta, '135', '001'],
      [C.ecg, '   ', '   '],
    ]);
  });

  it('sem regras do estabelecimento, nada é presumido: os campos vão em branco', async () => {
    const s = await montarSaidasComServico(undefined);
    expect(s.bpaI.length).toBeGreaterThan(0);
    expect(s.bpaI.every(([, sv, cl]) => sv === '   ' && cl === '   ')).toBe(true);
    expect(s.apac).toEqual({ servico: null, classificacao: null });
    expect(s.aih.every(([, sv, cl]) => sv === '   ' && cl === '   ')).toBe(true);
  });

  it('vale a regra de menor prioridade; a regra só de urgência alcança a AIH de caráter de urgência', async () => {
    const duas = regras([regra(), regra({ id: 4, servicoClassificacao: 51, prioridade: 2 })]);
    expect((await montarSaidasComServico(duas)).apac).toEqual({ servico: '126', classificacao: '002' });
    const urgente = regras([regra({ urgencia: true })]);
    expect((await montarSaidasComServico(urgente, C, '1')).aih[0]).toEqual([C.consulta, '   ', '   ']);
    expect((await montarSaidasComServico(urgente, C, '2')).aih[0]).toEqual([C.consulta, '135', '001']);
  });
});
