// Tempo real da fila da recepção, da fila do consultório e do quadro do PA: o provedor AVISOS_ATENDIMENTO escuta o canal
// "senhas" do vigia global. A senha chamada em outro terminal ou outra instância chega como aviso; antes o provedor
// nascia sem vigia e a lista ficava parada até a releitura de segurança (dados sintéticos).
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { desligarMapaEstabelecimentos, ligarMapaEstabelecimentos } from '../cadastro/contexto-nucleo.js';
import type { MotorVigia } from '../internacao/public-api.js';
import { lembrarRecepcaoMemoria, PortaRecepcaoMemoria } from '../recepcao/porta-memoria.js';
import type { ContextoModulo } from '../registro.js';
import type { AvisosAtendimento } from './avisos.js';
import { provedorAvisosAtendimento } from './modulo.js';

const montar = (ctx: unknown, motor: unknown) =>
  provedorAvisosAtendimento(ctx as ContextoModulo).useFactory(motor as MotorVigia) as AvisosAtendimento;

afterEach(() => {
  vi.useRealTimers();
  desligarMapaEstabelecimentos();
});

describe('AVISOS_ATENDIMENTO na montagem do módulo', () => {
  it('com o banco, assina o canal "senhas" do estabelecimento e repassa a mudança', async () => {
    await ligarMapaEstabelecimentos('cliente_teste', {
      lerSomente: async (_c, fn) =>
        fn({ consultar: async () => [{ id: 7, codigo: 'aa' }] } as unknown as Parameters<typeof fn>[0]),
    });
    const assinados: unknown[] = [];
    let disparar: () => void = () => undefined;
    const avisos = montar(
      { nucleo: {}, env: {}, configuracao: { rede: 'r' } },
      {
        assinar: (alvo: unknown, canal: string, f: () => void) => {
          assinados.push(alvo, canal);
          disparar = f;
          return () => assinados.push('fim');
        },
      },
    );
    const vistos: number[] = [];
    const sair = avisos.assinar('aa', (v) => vistos.push(v));
    disparar();
    sair();
    expect(vistos).toEqual([1]);
    expect(assinados).toEqual([{ cliente: 'cliente_teste', estabelecimento: 7 }, 'senhas', 'fim']);
  });

  it('nas fontes sintéticas, a senha chamada por fora chega em um ciclo do vigia', () => {
    vi.useFakeTimers();
    const pasta = mkdtempSync(join(tmpdir(), 'avisos-senhas-'));
    try {
      const arquivo = join(pasta, 'por-fora.json');
      lembrarRecepcaoMemoria(
        new PortaRecepcaoMemoria({ estado: () => 'verde' }, { arquivoPorFora: arquivo }),
      );
      const avisos = montar(
        {
          nucleo: null,
          env: {
            AMBIENTE: 'ci',
            ACESSO_FONTE_DEV: 'sintetica',
            SESSAO_SINTETICA: 'sim',
            VIGIA_MUDANCAS_MS: '1000',
          },
          configuracao: { rede: 'r' },
        },
        null,
      );
      const vistos: number[] = [];
      const sair = avisos.assinar('pc', (v) => vistos.push(v));
      vi.advanceTimersByTime(1_000);
      expect(vistos).toEqual([]);
      writeFileSync(arquivo, JSON.stringify({ chamadas: [{ id: 'x1', guiche: 2 }] }));
      vi.advanceTimersByTime(1_000);
      expect(vistos).toEqual([1]);
      sair();
    } finally {
      rmSync(pasta, { recursive: true, force: true });
    }
  });
});
