// Tempo real do mapa e da higienização (M21; ficha, seção 10): o canal de eventos assina o canal "leitos" do vigia do
// M16 (o mesmo que vê a admissão gravada pelo outro sistema em 1 a 2 s); o primeiro ouvinte liga, o último desliga, e
// a gravação do novo avisa todos. Reconectar é assinar de novo: a versão segue e a tela relê tudo (nada se perde).
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Module } from '@nestjs/common';
import { afterEach, describe, expect, it } from 'vitest';
import { Test } from '@nestjs/testing';
import { ArmazemMemoria } from '../../sessao/armazem.js';
import { FonteInternacaoMemoria } from '../internacao/fonte-memoria.js';
import { ModuloVigiaInternacao } from '../internacao/modulo.js';
import { MOTOR_VIGIA, MotorVigia } from '../internacao/vigia.js';
import type { ContextoModulo } from '../registro.js';
import { provedorAvisosAdt } from './modulo.js';
import { AVISOS_ADT } from './simbolos.js';
import { alvoDoProcesso, AvisosAtendimento } from '../atendimento/avisos.js';

describe('avisos do mapa de leitos', () => {
  it('assina o canal "leitos" do vigia, avisa a mudança vista pelo vigia e a gravação; reconexão segue a versão', () => {
    const assinados: string[] = [];
    const alvos: unknown[] = [];
    let disparar: () => void = () => undefined;
    let cancelados = 0;
    const vigia = {
      assinar: (alvo: unknown, canal: string, f: () => void) => {
        assinados.push(canal);
        alvos.push(alvo);
        disparar = f;
        return () => void cancelados++;
      },
    };
    const avisos = new AvisosAtendimento(vigia as never, 'leitos', alvoDoProcesso());
    const vistos: number[] = [];
    const sair = avisos.assinar('pc', (v) => vistos.push(v));
    expect(assinados).toEqual(['leitos']);
    disparar(); // o vigia viu a admissão gravada pelo outro sistema
    avisos.avisar('pc'); // a gravação do novo
    sair();
    expect(cancelados).toBe(1);
    const sair2 = avisos.assinar('pc', (v) => vistos.push(v)); // reconexão
    avisos.avisar('pc');
    sair2();
    expect(vistos).toEqual([1, 2, 3]);
    expect(assinados).toEqual(['leitos', 'leitos']);
    // O vigia recusa o canal sem estabelecimento: o alvo leva sempre o id (o mesmo na reconexão).
    expect(alvos).toEqual([
      { cliente: '', estabelecimento: 1 },
      { cliente: '', estabelecimento: 1 },
    ]);
  });

  it('estabelecimento sem id no mapa: não assina o vigia nem quebra o canal; as gravações deste processo avisam', () => {
    let assinaturas = 0;
    const vigia = {
      assinar: () => {
        assinaturas++;
        throw new Error('vigia: o canal exige o estabelecimento.');
      },
    };
    const avisos = new AvisosAtendimento(vigia as never, 'leitos', () => ({
      cliente: 'x',
      estabelecimento: null,
    }));
    const vistos: number[] = [];
    const sair = avisos.assinar('pc', (v) => vistos.push(v));
    avisos.avisar('pc');
    sair();
    expect(assinaturas).toBe(0);
    expect(vistos).toEqual([1]);
  });
});

// A montagem (AVISOS_ADT): o provedor recebe o vigia global da internação (MOTOR_VIGIA, exportado pelo
// ModuloVigiaInternacao) e, sem banco (fontes sintéticas do E2E), escuta um estabelecimento com id; a internação gravada
// por fora (o arquivo do outro sistema) muda o selo do canal e chega como aviso.
@Module({})
class ModuloAvisosAdtTeste {}

const pastas: string[] = [];
afterEach(() => {
  for (const p of pastas.splice(0)) rmSync(p, { recursive: true, force: true });
});

describe('AVISOS_ADT na montagem dos módulos', () => {
  it('recebe o MOTOR_VIGIA global e avisa a internação gravada por fora no fluxo sintético', async () => {
    const pasta = mkdtempSync(join(tmpdir(), 'avisos-adt-'));
    pastas.push(pasta);
    const arquivo = join(pasta, 'por-fora.json');
    const fonte = new FonteInternacaoMemoria({ arquivoPorFora: arquivo });
    const vigia = new MotorVigia({
      lerCanal: (alvo, canal, marca) => fonte.canal(alvo, canal, marca),
      armazem: new ArmazemMemoria(),
      tipoArmazem: 'memoria',
      intervaloMs: 60_000,
    });
    const ctx = { nucleo: null, env: { AMBIENTE: 'ci' } } as unknown as ContextoModulo;
    const app = await Test.createTestingModule({
      imports: [
        {
          module: ModuloVigiaInternacao,
          global: true,
          providers: [{ provide: MOTOR_VIGIA, useValue: vigia }],
          exports: [MOTOR_VIGIA],
        },
        { module: ModuloAvisosAdtTeste, providers: [provedorAvisosAdt(ctx)] },
      ],
    }).compile();
    try {
      const avisos = app.get<AvisosAtendimento>(AVISOS_ADT);
      const vistos: number[] = [];
      const sair = avisos.assinar('pc', (v) => vistos.push(v));
      const alvo = { cliente: '', estabelecimento: 1 };
      await vigia.cicloAgora(alvo, 'leitos'); // linha de base do selo
      const antes = vistos.length;
      await vigia.cicloAgora(alvo, 'leitos');
      expect(vistos.length).toBe(antes); // sem mudança, sem aviso
      writeFileSync(
        arquivo,
        JSON.stringify({
          reg: 990_021,
          bloco: '1',
          acomodacao: 'APT1',
          leito: '1',
          iniciais: 'S.S.',
          sexo: 'F',
        }),
      );
      await vigia.cicloAgora(alvo, 'leitos');
      expect(vistos.length).toBe(antes + 1);
      sair();
    } finally {
      vigia.parar();
      await app.close();
    }
  });
});
