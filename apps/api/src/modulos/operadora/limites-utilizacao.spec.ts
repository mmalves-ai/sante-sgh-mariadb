// P10-08 (08-SGO L98): a parte pura da porta do limite de utilização (linha do banco no formato do domínio, o que não se
// apura e a junção da avaliação) e os esquemas das rotas. O efeito no banco está em limites-utilizacao-propria.int.spec.ts.
import { describe, expect, it } from 'vitest';
import {
  apurarLimites,
  consumoRegistradoDaLinha,
  type LimiteLido,
  limiteDaLinha,
  motivoNaoApurado,
  resultadoDoRepetido,
} from './limites-utilizacao-propria.js';
import { esquemaConsumo, esquemaEvento, esquemaLimite } from './limites-utilizacao.controller.js';

const limite = (x: Partial<LimiteLido>): LimiteLido => ({
  id: 1,
  versao: 1,
  abrangencia: 'procedimento',
  procedimento: 10,
  grupo: null,
  especialidade: null,
  grupoCarencia: null,
  plano: null,
  contrato: null,
  prestador: null,
  tipo: 'quantidade',
  quantidadeMaxima: 2,
  valorMaximo: null,
  periodoQuantidade: 1,
  periodoUnidade: 'mes',
  consideraMesAtendimento: true,
  reiniciaAniversarioContrato: false,
  consideraPrestador: false,
  acaoExcedente: 'bloquear',
  inicio: '2026-01-01',
  fim: null,
  nivelAcumulo: null,
  nivelAcumuloDescricao: null,
  alvoDescricao: 'CONSULTA SINTETICA',
  vigente: true,
  ...x,
});
const janela = { inicio: '2026-03-01', fim: '2026-03-31' };

describe('limite de utilização: parte pura da porta', () => {
  it('lê a linha do banco no formato do domínio', () => {
    const l = limiteDaLinha({
      id: 4,
      versao: 2,
      abrangencia: 'grupo_procedimento',
      item_faturavel_id: null,
      grupo_procedimento_operadora_id: 7,
      especialidade_medica_id: null,
      grupo_prazo_carencia_id: null,
      produto_plano_id: 3,
      contrato_plano_id: null,
      prestador_rede_id: null,
      nivel_acumulo_limite_id: null,
      tipo_limite: 'valor',
      quantidade_maxima: null,
      valor_maximo: '500.00',
      periodo_quantidade: 12,
      periodo_unidade: 'mes',
      considera_prestador: 0,
      considera_mes_atendimento: 1,
      reinicia_aniversario_contrato: 0,
      acao_excedente: 'auditar',
      vigencia_inicio: '2026-01-01',
      vigencia_fim: null,
      alvo_descricao: 'GRUPO SINTETICO',
      vigente: 1,
    });
    expect(l).toMatchObject({
      id: 4,
      abrangencia: 'grupo_procedimento',
      grupo: 7,
      plano: 3,
      tipo: 'valor',
      valorMaximo: 500,
      periodoQuantidade: 12,
      consideraMesAtendimento: true,
      consideraPrestador: false,
      acaoExcedente: 'auditar',
      inicio: '2026-01-01',
      fim: null,
      vigente: true,
    });
  });

  it('não apura o nível acima do beneficiário nem o limite por prestador sem prestador', () => {
    expect(motivoNaoApurado({ nivelAcumulo: null, consideraPrestador: false }, null)).toBeNull();
    expect(motivoNaoApurado({ nivelAcumulo: 2, consideraPrestador: false }, 5)).toBe('nivel-acumulo');
    expect(motivoNaoApurado({ nivelAcumulo: null, consideraPrestador: true }, null)).toBe(
      'prestador-ausente',
    );
    expect(motivoNaoApurado({ nivelAcumulo: null, consideraPrestador: true }, 5)).toBeNull();
  });

  it('junta a avaliação: bloqueio pelo apurável; o não apurável não bloqueia nem inventa consumo', () => {
    const a = limite({ id: 1 });
    const b = limite({ id: 2, nivelAcumulo: 9, quantidadeMaxima: 1 });
    const janelas = new Map([
      [1, janela],
      [2, janela],
    ]);
    const dentro = apurarLimites([a, b], janelas, new Map([[1, { quantidade: 1, valor: 0 }]]), null, {
      quantidade: 1,
      valor: 0,
    });
    expect(dentro.permitido).toBe(true);
    expect(dentro.limites.map((x) => [x.limite, x.situacao, x.motivoNaoApurado])).toEqual([
      [1, 'dentro', null],
      [2, 'nao_apurado', 'nivel-acumulo'],
    ]);
    const passa = apurarLimites([a, b], janelas, new Map([[1, { quantidade: 2, valor: 0 }]]), null, {
      quantidade: 1,
      valor: 0,
    });
    expect(passa.permitido).toBe(false);
    expect(passa.acao).toBe('bloquear');
    expect(passa.limites[0]?.avaliacao?.excedente).toBe(1);
  });

  it('o excedente com alerta segue e vem marcado', () => {
    const r = apurarLimites(
      [limite({ acaoExcedente: 'alertar' })],
      new Map([[1, janela]]),
      new Map([[1, { quantidade: 2, valor: 0 }]]),
      null,
      { quantidade: 1, valor: 0 },
    );
    expect(r).toMatchObject({ permitido: true, acao: 'alertar' });
    expect(r.limites[0]).toMatchObject({ situacao: 'excedido', acao: 'alertar' });
  });

  it('o evento repetido devolve o registrado (ação mais forte, janela da data registrada), sem avaliação nova', () => {
    const linha = {
      beneficiario_plano_id: 5,
      limite_utilizacao_periodo_id: 1,
      data_evento: '2026-03-10',
      quantidade: '2.0000',
      valor: '0.00',
      guia_conta_recebida_id: 7,
      pedido_autorizacao_plano_id: null,
      situacao: 'excedido',
      acao_excedente: 'auditar',
    };
    const reg = consumoRegistradoDaLinha(linha);
    expect(reg).toEqual({
      limite: 1,
      data: '2026-03-10',
      quantidade: 2,
      valor: 0,
      guiaContaRecebida: 7,
      pedidoAutorizacao: null,
      situacao: 'excedido',
      acaoExcedente: 'auditar',
    });
    const r = resultadoDoRepetido(
      [reg, { ...reg, limite: 2, situacao: 'dentro', acaoExcedente: null }],
      new Map([
        [1, limite({ acaoExcedente: 'auditar' })],
        [2, limite({ id: 2 })],
      ]),
      { inicio: '2025-01-01', fim: null },
      null,
    );
    expect(r).toMatchObject({ permitido: true, acao: 'auditar', repetido: true });
    expect(r.limites[0]).toMatchObject({
      limite: 1,
      situacao: 'excedido',
      acao: 'auditar',
      janela,
      avaliacao: null,
    });
    expect(r.limites[1]).toMatchObject({ limite: 2, situacao: 'dentro', acao: null, motivoNaoApurado: null });
  });

  it('esquemas das rotas: limite, evento e consumo', () => {
    const ok = esquemaLimite.safeParse({
      abrangencia: 'procedimento',
      procedimento: 10,
      tipo: 'quantidade',
      quantidadeMaxima: 2,
      periodoQuantidade: 1,
      periodoUnidade: 'mes',
      acaoExcedente: 'bloquear',
      inicio: '2026-01-01',
    });
    expect(ok.success).toBe(true);
    expect(esquemaLimite.safeParse({ abrangencia: 'qualquer' }).success).toBe(false);
    expect(
      esquemaEvento.safeParse({ beneficiario: 1, data: '2026-03-10', quantidade: 1, valor: 0 }).success,
    ).toBe(true);
    expect(
      esquemaEvento.safeParse({ beneficiario: 1, data: '2026-03-10', quantidade: -1, valor: 0 }).success,
    ).toBe(false);
    expect(
      esquemaConsumo.safeParse({ beneficiario: 1, data: '2026-03-10', quantidade: 1, valor: 0 }).success,
    ).toBe(false);
  });
});
