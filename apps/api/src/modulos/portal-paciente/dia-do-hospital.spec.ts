// Das 21 h às 24 h o dia em UTC já é o seguinte: o período pedido pela tela é o do hospital, e o que aconteceu à noite
// entra no próprio dia (o relatório de acessos do titular, os pagamentos da tesouraria e a massa do RH em memória).
import { afterEach, describe, expect, it, vi } from 'vitest';
import { RhMemoria } from '../acesso/rh-memoria.js';
import { PortaSuprimentosMemoria } from '../suprimentos/porta-memoria.js';
import { PortaAgendaOnlineMemoria } from './agenda/porta-memoria.js';
import { PortaPortalMemoria } from './porta-memoria.js';

/** 28/12/2026, 22h30 em São Paulo. */
const NOITE = new Date('2026-12-29T01:30:00Z');
const c = {
  rede: 'r',
  hospital: 'pc',
  cliente: 'r',
  estabelecimento: null,
  usuario: null,
  correlacao: 't',
};

describe('o dia do hospital à noite, nas portas em memória', () => {
  afterEach(() => vi.useRealTimers());

  it('relatório de acessos: a leitura das 22h30 é do dia 28', async () => {
    const porta = new PortaPortalMemoria(null, () => NOITE);
    porta.registrarLeitura(c, {
      em: NOITE.toISOString(),
      usuario: 'SINT',
      evento: 'portal.documento.visto',
      idAlvo: null,
      paciente: 4242,
    });
    const ler = async (dia: string) =>
      (await porta.leituras(c, 4242, ['portal.documento.visto'], dia, dia)).itens.length;
    expect([await ler('2026-12-28'), await ler('2026-12-29')]).toEqual([1, 0]);
  });

  it('tesouraria: o pagamento das 22h30 é do dia 28, com o fuso escrito no instante', async () => {
    const porta = new PortaAgendaOnlineMemoria(() => NOITE);
    await porta.gravar(
      c,
      async (g) => {
        await g.iniciarPagamento({
          conta: 1,
          paciente: 4242,
          tipo: 'consulta',
          marcacao: 7,
          valor: 150,
          forma: 'pix',
          conector: 'simulado',
          transacao: 'SIM-NOITE',
          expiraEm: new Date(NOITE.getTime() + 1_800_000),
          pixCopiaECola: null,
          enderecoCartao: null,
        });
        await g.confirmarPagamento({
          transacao: 'SIM-NOITE',
          resultado: 'aprovado',
          comprovante: 'SIM',
          por: 'retorno',
        });
      },
      null,
    );
    const doDia = await porta.tesouraria(c, '2026-12-28', '2026-12-28');
    expect(doDia.map((x) => x.pagamento.confirmadoEm)).toEqual(['2026-12-29T01:30:00.000Z']);
    expect(await porta.tesouraria(c, '2026-12-29', '2026-12-29')).toEqual([]);
  });

  it('RH e estoque: a massa e o movimento da noite são do dia 28', async () => {
    vi.useFakeTimers({ now: NOITE, toFake: ['Date'] });
    expect(new RhMemoria(true).dados().mudancas[0]!.vigencia).toBe('2026-12-28');
    const estoque = new PortaSuprimentosMemoria() as unknown as { competencia(): { hoje: string } };
    expect(estoque.competencia().hoje).toBe('2026-12-28');
  });
});
