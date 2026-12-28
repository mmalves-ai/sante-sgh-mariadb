// M61: as conferências ao ligar, as mesmas da tela de chaves e do comando liberacao:ligar-tudo.
import { describe, expect, it } from 'vitest';
import {
  conferirFonteUnicaDeCor,
  conferirLigarEmProducao,
  conferirPrerequisitosDeLigar,
  conferirRegrasDeLigar,
  justificativaComAlerta,
} from './conferencias-ligar.js';

const semAvaliador = { criterioSetor: null, regraFarmacia: null, regraEntradaUtf8: null };

describe('conferências ao ligar', () => {
  it('produção: operação só liberada no catálogo; e a autorização do dono', () => {
    const base = { ambiente: 'producao', estadoEfetivo: () => 'verde', referenciaAutorizacao: 'linha' };
    expect(conferirLigarEmProducao({ ...base, tipo: 'operacao' })?.problema).toBe('operacao-bloqueada');
    expect(conferirLigarEmProducao({ ...base, tipo: 'recurso' })).toBeNull();
    expect(conferirLigarEmProducao({ ...base, tipo: 'recurso', referenciaAutorizacao: null })?.status).toBe(
      400,
    );
    expect(
      conferirLigarEmProducao({ ...base, ambiente: 'dev', tipo: 'operacao', referenciaAutorizacao: null }),
    ).toBeNull();
  });
  it('farmácia: alerta confirmável; UTF-8: impede; os dois em todo ambiente', async () => {
    const nomes = () => [];
    const farm = await conferirRegrasDeLigar({
      ambiente: 'dev',
      tipo: 'recurso',
      chave: 'suprimentos.dispensacao',
      nomesOperacoes: nomes,
      avaliadores: semAvaliador,
    });
    expect(farm).toMatchObject({ codigo: 'farmacia-sem-prescricao', confirmavel: true });
    const semLeitura = await conferirRegrasDeLigar({
      ambiente: 'dev',
      tipo: 'recurso',
      chave: 'entrada.utf8',
      nomesOperacoes: nomes,
      avaliadores: semAvaliador,
    });
    expect(semLeitura?.codigo).toBe('entrada-utf8-sem-conversao');
    expect(semLeitura?.confirmavel).toBeUndefined();
    const utf8 = await conferirRegrasDeLigar({
      ambiente: 'dev',
      tipo: 'recurso',
      chave: 'entrada.utf8',
      nomesOperacoes: nomes,
      avaliadores: { ...semAvaliador, regraEntradaUtf8: async () => null },
    });
    expect(utf8).toBeNull();
  });
  it('critério do setor só fora de dev/ci', async () => {
    const p = {
      tipo: 'recurso' as const,
      chave: 'pep.prescricao.cpoe',
      nomesOperacoes: () => [],
      avaliadores: semAvaliador,
    };
    expect(await conferirRegrasDeLigar({ ...p, ambiente: 'dev' })).toBeNull();
    const alerta = await conferirRegrasDeLigar({ ...p, ambiente: 'producao' });
    expect(alerta?.codigo).toMatch(/^criterio-onda/);
    expect(alerta?.confirmavel).toBe(true);
    expect(
      await conferirRegrasDeLigar({
        ...p,
        ambiente: 'producao',
        avaliadores: { ...semAvaliador, criterioSetor: async () => null },
      }),
    ).toBeNull();
  });
  it('produção: a chave da farmácia que também é do setor traz os dois alertas, na tela e no registro', async () => {
    const p = {
      ambiente: 'producao',
      tipo: 'operacao' as const,
      chave: 'suprimentos.dispensarHorario',
      nomesOperacoes: () => ['suprimentos.dispensarHorario'],
    };
    const avaliadores = {
      ...semAvaliador,
      regraFarmacia: async () => 'Sem prescrição em uso.',
      criterioSetor: async () => 'Setor sem treinamento.',
    };
    const r = await conferirRegrasDeLigar({ ...p, avaliadores });
    expect(r).toMatchObject({
      codigo: 'farmacia-sem-prescricao',
      confirmavel: true,
      motivo: 'Sem prescrição em uso. Setor sem treinamento.',
    });
    // Mesmo com textos longos, os dois alertas ficam no registro.
    const j = justificativaComAlerta('a'.repeat(200), 'b'.repeat(100), [
      `Farmácia ${'x'.repeat(300)}`,
      `Setor ${'y'.repeat(300)}`,
    ]);
    expect(j.length).toBeLessThanOrEqual(500);
    expect(j).toContain('Farmácia');
    expect(j).toContain('Setor');
    // Farmácia em ordem: sobra só o do setor; setor em ordem: só o da farmácia.
    const so = async (x: object) =>
      (await conferirRegrasDeLigar({ ...p, avaliadores: { ...avaliadores, ...x } }))?.motivo;
    expect(await so({ regraFarmacia: async () => null })).toBe('Setor sem treinamento.');
    expect(await so({ criterioSetor: async () => null })).toBe('Sem prescrição em uso.');
  });
  it('o motivo da confirmação e o alerta vão juntos na justificativa, no tamanho do lote', () => {
    const j = justificativaComAlerta('Hospital novo', 'A equipe já foi treinada', 'Sem prescrição em uso.');
    expect(j).toBe(
      'Hospital novo | Ligada com alerta confirmado: A equipe já foi treinada | Alerta: Sem prescrição em uso.',
    );
    expect(justificativaComAlerta('a'.repeat(200), 'b'.repeat(200), 'c'.repeat(400))).toHaveLength(500);
  });
  it('pré-requisito pendente recusa', () => {
    const agora = new Date('2026-10-30T12:00:00Z');
    expect(conferirPrerequisitosDeLigar('sessoes', [], agora)?.codigo).toBe('prerequisito-pendente');
    expect(
      conferirPrerequisitosDeLigar(
        'sessoes',
        [{ tipo: 'aprovacao', situacao: 'dispensado', validade: null }],
        agora,
      ),
    ).toBeNull();
  });
  it('fonte única de cor: a própria desliga a externa; a externa é recusada onde a própria está', () => {
    const externa = {
      tipo: 'recurso' as const,
      chave: 'integracao.classificacaoExterna',
      escopo: 'hospital' as const,
      valor: '*',
      ligada: true,
    };
    const propria = { ...externa, chave: 'pa.classificacao' };
    const pedido = { escopo: 'hospital' as const, valores: ['*'] };
    expect(conferirFonteUnicaDeCor([externa], { ...pedido, chave: 'pa.classificacao' })).toEqual({
      recusa: null,
      desligarExterna: true,
    });
    expect(conferirFonteUnicaDeCor([propria], { ...pedido, chave: externa.chave }).recusa?.codigo).toBe(
      'fonte-de-cor-unica',
    );
  });
});
