// O painel para familiares do centro cirúrgico na TV da espera: o módulo da recepção entrega o painel do bloco ao
// controlador do aparelho (sem ele, toda TV do bloco respondia "fora de serviço"). Dados SINTÉTICOS.
import type { FactoryProvider } from '@nestjs/common';
import { describe, expect, it } from 'vitest';
import { ArmazemMemoria } from '../../sessao/armazem.js';
import { PortaBlocoSeguroMemoria } from '../cirurgia/bloco-seguro-porta-memoria.js';
import { PORTA_BLOCO_SEGURO } from '../cirurgia/bloco-seguro-porta.js';
import { PortaCirurgiaMemoria } from '../cirurgia/porta-memoria.js';
import { PORTA_CIRURGIA } from '../cirurgia/porta.js';
import type { ContextoModulo } from '../registro.js';
import { modulo } from './modulo.js';
import { PAINEL_BLOCO_TV } from './simbolos.js';

describe('painel do bloco no aparelho de TV', () => {
  it('o módulo provê o painel pelas portas da cirurgia; sem elas, nenhum', async () => {
    const m = await modulo({
      nucleo: null,
      env: { AMBIENTE: 'ci', SESSAO_SINTETICA: 'sim', ACESSO_FONTE_DEV: 'sintetica' },
      configuracao: { rede: 'rede-teste', clientePadrao: null },
      armazem: new ArmazemMemoria(),
      trilha: { registrar: async () => undefined },
    } as unknown as ContextoModulo);
    const p = m.providers!.find((x) => (x as FactoryProvider).provide === PAINEL_BLOCO_TV) as FactoryProvider;
    expect(p).toBeDefined();
    expect(p.inject).toEqual([
      { token: PORTA_BLOCO_SEGURO, optional: true },
      { token: PORTA_CIRURGIA, optional: true },
    ]);
    expect(p.useFactory(null, null)).toBeNull();
    const cirurgia = new PortaCirurgiaMemoria(null, async () => []);
    const painel = p.useFactory(new PortaBlocoSeguroMemoria(cirurgia), cirurgia);
    const v = await painel.painel({ rede: 'rede-teste', hospital: 'aa' });
    expect(v.agora).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/);
    expect(Array.isArray(v.linhas)).toBe(true);
  });
});
