// Quem vê a tela no menu lê o que ela pede ao abrir (matriz de 28/12/2026, 11 perfis): leituras de apoio cuja permissão
// é a de outra tela aceitam também a da tela que as usa, e o canal de avisos da farmácia existe no banco próprio.
import 'reflect-metadata';
import { describe, expect, it } from 'vitest';
import { PaController } from '../modulos/atendimento/pa.controller.js';
import { AVISOS_FARMACIA } from '../modulos/farmacia/public-api.js';
import { moduloFarmacia } from '../modulos/farmacia/modulo.js';
import { PortaFarmaciaMemoria } from '../modulos/farmacia/porta-memoria.js';
import { NutricaoController } from '../modulos/nutricao/nutricao.controller.js';
import { GestaoQualidadeController } from '../modulos/qualidade/gestao.controller.js';
import { CHAVE_PERMISSAO_OU } from './decoradores.js';

const ou = (c: { prototype: object }, metodo: string): string[] =>
  Reflect.getMetadata(CHAVE_PERMISSAO_OU, (c.prototype as Record<string, object>)[metodo]!) ?? [];

describe('leituras de apoio das telas do menu', () => {
  it('a fila da classificação e o relógio de protocolos escutam o quadro do pronto atendimento', () => {
    expect(ou(PaController, 'eventos')).toEqual([
      'recepcao.classificacao.ler',
      'recepcao.protocoloPaciente.ler',
    ]);
  });
  it('a triagem nutricional lê as unidades do mapa; a ouvidoria lê os setores da área', () => {
    expect(ou(NutricaoController, 'opcoesMapa')).toEqual(['pep.nutricao.ler']);
    expect(ou(GestaoQualidadeController, 'setoresDaGestao')).toEqual(['qualidade.ouvidoria.ler']);
  });
  it('o módulo da farmácia oferece os avisos ao vivo (sem eles o canal responde 503)', async () => {
    const m = await moduloFarmacia({ env: {}, configuracao: {}, nucleo: null } as never, {
      porta: new PortaFarmaciaMemoria(),
      configuracao: null,
    });
    const p = m.providers!.find((x) => (x as { provide?: unknown }).provide === AVISOS_FARMACIA);
    expect(p).toMatchObject({ useValue: expect.objectContaining({ abrirCanal: expect.any(Function) }) });
  });
});
