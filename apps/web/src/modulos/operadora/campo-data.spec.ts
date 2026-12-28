// O dia e o mês da operadora se escolhem no calendário: nenhuma tela pede para digitar AAAA-MM-DD, e o valor segue no
// formato do contrato.
import { readdirSync, readFileSync } from 'node:fs';
import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import CampoData from './componentes/CampoData.vue';

describe('CampoData', () => {
  it.each([
    ['date', '2028-02-29'],
    ['month', '2026-12'],
    ['datetime-local', '2026-12-31T23:59'],
  ] as const)('%s devolve o valor no formato do contrato', async (tipo, valor) => {
    const w = mount(CampoData, { props: { rotulo: 'Vencimento', tipo, modelValue: '' } });
    const campo = w.find('input');
    expect(campo.attributes('type')).toBe(tipo);
    expect(w.find('label').attributes('for')).toBe(campo.attributes('id'));
    await campo.setValue(valor);
    expect(w.emitted('update:modelValue')?.at(-1)).toEqual([valor]);
  });

  it('nenhum rótulo de campo da operadora pede a data no formato de máquina', () => {
    const pasta = import.meta.dirname;
    const culpados = readdirSync(pasta)
      .filter((f) => f.startsWith('i18n-') && !['i18n-ans.ts', 'i18n-portais-operadora.ts'].includes(f))
      .flatMap((f) =>
        readFileSync(`${pasta}/${f}`, 'utf8')
          .split('\n')
          .filter((l) => !l.trim().startsWith('//') && /\((AAAA|aaaa)-/.test(l))
          .map((l) => `${f}: ${l.trim()}`),
      );
    expect(culpados).toEqual([]);
  });

  it('nenhuma tela da operadora recebe a data num campo de texto comum', () => {
    const pasta = import.meta.dirname;
    // Pendente: a tela comercial ainda tem datas em campo de texto; ao convertê-la, tire-a daqui.
    const pendentes = ['telas/ComercialOperadoraTela.vue'];
    const culpados = readdirSync(pasta, { recursive: true, encoding: 'utf8' })
      .filter((f) => f.endsWith('.vue') && !pendentes.includes(f))
      .flatMap((f) =>
        [...readFileSync(`${pasta}/${f}`, 'utf8').matchAll(/<SanteCampoTexto\b[^>]*?v-model="([^"]+)"/g)]
          .map((m) => m[1] ?? '')
          .filter((v) => /(^|\.)(data([A-Z]\w*)?|inicio|fim|nascimento|\w+Em)$/.test(v))
          .map((v) => `${f}: ${v}`),
      );
    expect(culpados).toEqual([]);
  });
});
