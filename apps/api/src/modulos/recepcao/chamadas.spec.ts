// M19: central de chamadas dos painéis (regra 7): a chamada desta instância entra na hora; a feita em outra instância
// (outro processo da API sobre o mesmo banco) entra pelo retrato das senhas do dia na leitura do painel; nada se
// repete; o painel filtra pela recepção e pelos locais do dispositivo. Porta em memória compartilhada pelas duas.
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it } from 'vitest';
import { desligarMapaEstabelecimentos, ligarMapaEstabelecimentos } from '../cadastro/contexto-nucleo.js';
import { CentralChamadas, chaveDaChamada } from './chamadas.js';
import { PortaRecepcaoMemoria } from './porta-memoria.js';
import type { PortaRecepcao } from './porta.js';
import type { ContextoGravacao, SenhaRecepcao } from './tipos.js';
import { VigiaSenhasPorSelo, vigiaSenhasDoMotor } from './vigia-senhas.js';

const pasta = mkdtempSync(join(tmpdir(), 'sgh-m19-chamadas-'));
afterAll(() => rmSync(pasta, { recursive: true, force: true }));

const ctx = (chave: string): ContextoGravacao => ({
  login: 'GUICHE.CINCO',
  correlacao: 't',
  chaveIdempotencia: chave,
});

describe('central de chamadas', () => {
  it('a chamada de outra instância aparece no retrato; a desta, na hora; sem repetir', async () => {
    const porta = new PortaRecepcaoMemoria(
      { estado: () => 'verde' },
      { agora: () => new Date('2026-10-21T11:30:00Z') },
    );
    const c = { rede: 'r', hospital: 'aa' };
    let agora = 1_000_000;
    const esta = new CentralChamadas(porta, 'r', null, () => agora);
    const outra = new CentralChamadas(porta, 'r', null, () => agora);
    const avisos: number[] = [];
    const cancelar = esta.assinar('aa', (v) => avisos.push(v));
    // Primeiro retrato (nada é anunciado no primeiro).
    expect((await esta.chamadas('aa', { recepcao: 2, locais: [] })).chamadas).toEqual([]);
    await porta.executar(
      c,
      'recepcao.abrirGuiche',
      { recepcao: 2, local: 2, guiche: 5 },
      ctx('chave-teste-abrir-0001'),
    );
    // A outra instância chama: esta vê a chamada na releitura seguinte (origem "outro").
    const r1 = await porta.executar(
      c,
      'recepcao.chamarSenha',
      { recepcao: 2, local: 2, guiche: 5, geradores: [23, 24] },
      ctx('chave-teste-chamar-0001'),
    );
    const s1 = await porta.senha(c, Number(r1.resultado['senha']));
    if (!s1) throw new Error('senha não relida');
    await outra.registrarDoNovo('aa', s1);
    agora += 5_000;
    const depois = await esta.chamadas('aa', { recepcao: 2, locais: [] });
    expect(depois.chamadas).toHaveLength(1);
    expect(depois.chamadas[0]).toMatchObject({ origem: 'outro', guiche: 5, local: 2, recepcao: 2 });
    expect(avisos.length).toBeGreaterThan(0);
    // A desta instância entra na hora (a senha relida depois do COMMIT) e não se repete na releitura.
    const r2 = await porta.executar(
      c,
      'recepcao.chamarSenha',
      { recepcao: 2, local: 2, guiche: 5, geradores: [23, 24] },
      ctx('chave-teste-chamar-0002'),
    );
    const s2 = await porta.senha(c, Number(r2.resultado['senha']));
    if (!s2) throw new Error('senha não relida');
    await esta.registrarDoNovo('aa', s2);
    agora += 5_000;
    const todas = await esta.chamadas('aa', { recepcao: 2, locais: [] });
    expect(todas.chamadas.map((x) => x.origem)).toEqual(['novo', 'outro']);
    expect(todas.chamadas[0]?.chave).toBe(chaveDaChamada(s2));
    // O painel de outra recepção ou de outro local não as vê.
    expect((await esta.chamadas('aa', { recepcao: 10, locais: [] })).chamadas).toEqual([]);
    expect((await esta.chamadas('aa', { recepcao: 2, locais: [12] })).chamadas).toEqual([]);
    cancelar();
    esta.parar();
    outra.parar();
  });

  it('sem vigia, o painel refaz o retrato na leitura', async () => {
    const porta = new PortaRecepcaoMemoria({ estado: () => 'verde' });
    let agora = 1_000_000;
    const central = new CentralChamadas(porta, 'r', null, () => agora);
    expect((await central.chamadas('bb', { recepcao: null, locais: [] })).chamadas).toEqual([]);
    agora += 5_000;
    expect((await central.chamadas('bb', { recepcao: null, locais: [] })).atualizadoEm).toBe(
      new Date(agora).toISOString(),
    );
    expect(central.versao('bb')).toBe(0);
  });

  it('a chamada gravada por fora chega pelo vigia das senhas, sem o painel reler; uma vez só', async () => {
    const porFora = join(pasta, 'por-fora.json');
    const porta = new PortaRecepcaoMemoria(
      { estado: () => 'verde' },
      { arquivoPorFora: porFora, agora: () => new Date('2026-10-21T11:30:00Z') },
    );
    const vigia = new VigiaSenhasPorSelo((h) => porta.seloSenhas({ rede: 'r', hospital: h }), 60_000);
    let agora = 1_000_000;
    const central = new CentralChamadas(porta, 'r', vigia, () => agora);
    const avisos: number[] = [];
    const cancelar = central.assinar('aa', (v) => avisos.push(v));
    expect((await central.chamadas('aa', { recepcao: 2, locais: [] })).chamadas).toEqual([]);
    vigia.ciclo('aa');
    await new Promise((r) => setTimeout(r, 10));
    expect(avisos).toEqual([]);
    // O outro sistema chama a mais antiga no guichê 7 (fora desta instância: nada passa pela central).
    writeFileSync(porFora, JSON.stringify({ chamadas: [{ id: 'fora-1', guiche: 7, local: 2 }] }));
    vigia.ciclo('aa');
    await new Promise((r) => setTimeout(r, 10));
    expect(avisos).toHaveLength(1);
    agora += 500; // dentro da janela: a lista vem do aviso do vigia, não da releitura do painel
    const depois = await central.chamadas('aa', { recepcao: 2, locais: [] });
    expect(depois.chamadas).toHaveLength(1);
    expect(depois.chamadas[0]).toMatchObject({ origem: 'outro', guiche: 7, local: 2, recepcao: 2 });
    const deFora = await porta.senha({ rede: 'r', hospital: 'aa' }, depois.chamadas[0]?.senha ?? 0);
    expect(deFora?.primeiraChamadaEm).toBeTruthy();
    // O mesmo arquivo de novo: nada se repete.
    vigia.ciclo('aa');
    await new Promise((r) => setTimeout(r, 10));
    expect(avisos).toHaveLength(1);
    expect((await central.chamadas('aa', { recepcao: 2, locais: [] })).chamadas).toHaveLength(1);
    cancelar();
  });

  describe('retrato velho (a TV ficou desligada)', () => {
    const senha = (id: number, situacao: string): SenhaRecepcao =>
      ({
        id,
        texto: `MC ${id}`,
        recepcao: 2,
        guiche: 5,
        situacao,
        chamadasNoFluxo: 0,
        prioritaria: false,
        localChamada: 2,
        ultimoLocalChamada: null,
      }) as unknown as SenhaRecepcao;
    const montar = (comVigia: boolean) => {
      const m = {
        senhas: [] as SenhaRecepcao[],
        agora: Date.parse('2026-12-27T20:00:00Z'),
        avisar: () => {},
      };
      const porta = {
        senhasDoDia: async () => ({ senhas: m.senhas }),
        guichesEmUso: async () => [],
      } as unknown as PortaRecepcao;
      const vigia = {
        assinar: (_h: string, _c: 'senhas', o: () => void) => {
          m.avisar = o;
          return () => (m.avisar = () => {});
        },
      };
      const central = new CentralChamadas(porta, 'r', comVigia ? vigia : null, () => m.agora);
      const ler = async () =>
        (await central.chamadas('aa', { recepcao: 2, locais: [] })).chamadas.map((c) => c.senha);
      return { m, central, ler };
    };
    const respiro = () => new Promise((r) => setTimeout(r, 5));

    it.each([false, true])(
      'as chamadas da manhã não saem como novas quando a TV religa (vigia: %s)',
      async (comVigia) => {
        const { m, central, ler } = montar(comVigia);
        const desligar = central.assinar('aa', () => undefined);
        expect(await ler()).toEqual([]);
        desligar();
        m.agora = Date.parse('2026-12-28T13:00:00Z');
        m.senhas = [senha(101, 'atendida'), senha(102, 'chamada'), senha(103, 'suspensa')];
        // Religa: o canal abre antes ou depois da primeira leitura, tanto faz.
        central.assinar('aa', () => undefined);
        expect(await ler()).toEqual([]);
        // A partir daqui o retrato está em dia: a chamada seguinte sai.
        m.agora += 10_000;
        m.senhas = [...m.senhas, senha(104, 'chamada')];
        m.avisar();
        await respiro();
        expect(await ler()).toEqual([104]);
      },
    );

    it('o canal que cai e volta logo não perde a chamada do intervalo, mesmo após horas sem mudança', async () => {
      const { m, central, ler } = montar(true);
      const desligar = central.assinar('aa', () => undefined);
      expect(await ler()).toEqual([]);
      m.agora += 3 * 3_600_000;
      desligar();
      m.agora += 3_000;
      m.senhas = [senha(201, 'chamada')];
      central.assinar('aa', () => undefined);
      await respiro();
      expect(await ler()).toEqual([201]);
    });

    it('a chamada feita enquanto o canal liga não se perde', async () => {
      let senhas: unknown[] = [];
      const porta = {
        senhasDoDia: async () => ({ senhas }),
        guichesEmUso: async () => [],
      } as unknown as ConstructorParameters<typeof CentralChamadas>[0];
      // O vigia toma o ponto de partida ao ligar: a senha chamada até ali já faz parte dele e não gera aviso.
      const vigia = {
        assinar: () => {
          senhas = [senha(501, 'chamada')];
          return () => undefined;
        },
      };
      const central = new CentralChamadas(porta, 'r', vigia, () => 1_000_000);
      const ler = async () =>
        (await central.chamadas('aa', { recepcao: null, locais: [] })).chamadas.map((c) => c.senha);
      expect(await ler()).toEqual([]);
      central.assinar('aa', () => undefined);
      await respiro();
      expect(await ler()).toEqual([501]);
    });

    it('na virada do dia, a chamada da véspera sai do painel', async () => {
      const { m, central, ler } = montar(true);
      central.assinar('aa', () => undefined);
      expect(await ler()).toEqual([]);
      m.senhas = [senha(401, 'chamada')];
      m.avisar();
      await respiro();
      expect(await ler()).toEqual([401]);
      m.agora += 24 * 3_600_000;
      m.senhas = [senha(402, 'chamada')];
      m.avisar();
      await respiro();
      expect(await ler()).toEqual([402]);
    });

    it('com o vigia ligado, a primeira chamada depois de horas paradas é anunciada', async () => {
      const { m, central, ler } = montar(true);
      central.assinar('aa', () => undefined);
      expect(await ler()).toEqual([]);
      m.agora += 12 * 3_600_000;
      m.senhas = [senha(301, 'chamada')];
      m.avisar();
      await respiro();
      expect(await ler()).toEqual([301]);
    });
  });

  it('na porta própria, a central assina o canal "senhas" do vigia global', async () => {
    desligarMapaEstabelecimentos();
    await ligarMapaEstabelecimentos('cliente_teste', {
      lerSomente: async (_c, fn) =>
        fn({ consultar: async () => [{ id: 7, codigo: 'aa' }] } as unknown as Parameters<typeof fn>[0]),
    });
    try {
      const assinados: string[] = [];
      const alvos: unknown[] = [];
      let ouvinte: (() => void) | null = null;
      const aviso = vigiaSenhasDoMotor({
        assinar: (alvo, canal, o) => {
          assinados.push(canal);
          alvos.push(alvo);
          ouvinte = () => o({ versao: 1 } as never);
          return () => assinados.push(`fim:${canal}`);
        },
      });
      let vezes = 0;
      const cancelar = aviso.assinar('aa', 'senhas', () => vezes++);
      (ouvinte as (() => void) | null)?.();
      cancelar?.();
      expect(assinados).toEqual(['senhas', 'fim:senhas']);
      expect(alvos).toEqual([{ cliente: 'cliente_teste', estabelecimento: 7 }]);
      expect(vezes).toBe(1);
    } finally {
      desligarMapaEstabelecimentos();
    }
  });

  it('estabelecimento sem id (mapa não carregado): não assina o vigia e não lança no canal já aberto', () => {
    desligarMapaEstabelecimentos();
    const assinados: string[] = [];
    const aviso = vigiaSenhasDoMotor({
      assinar: (_alvo, canal) => {
        assinados.push(canal);
        throw new Error('vigia: o canal exige o estabelecimento.');
      },
    });
    // Sem o que cancelar, a central sabe que não há vigia e relê de tempos em tempos.
    expect(aviso.assinar('aa', 'senhas', () => undefined)).toBeNull();
    expect(assinados).toEqual([]);
  });
});
