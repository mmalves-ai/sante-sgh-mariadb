// Avisos das filas da farmácia: a prescrição gravada ou suspensa no prontuário não passa pelo canal da farmácia, então a
// fila relê a cada 30 s também com o canal aberto; o aviso do canal e a reconexão releem na hora.
import { mount } from '@vue/test-utils';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { defineComponent, h } from 'vue';
import { RELEITURA_FILA_MS, usarAvisosFarmacia } from './usar-farmacia.js';

class FonteFalsa {
  static ultima: FonteFalsa | null = null;
  private readonly ouvintes = new Map<string, (() => void)[]>();
  constructor(readonly url: string) {
    FonteFalsa.ultima = this;
  }
  addEventListener(tipo: string, f: () => void) {
    this.ouvintes.set(tipo, [...(this.ouvintes.get(tipo) ?? []), f]);
  }
  emitir(tipo: string) {
    for (const f of this.ouvintes.get(tipo) ?? []) f();
  }
  close() {}
}
beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});
const montar = (aoMudar: () => void) =>
  mount(
    defineComponent({
      setup() {
        usarAvisosFarmacia('/canal', aoMudar);
        return () => h('div');
      },
    }),
  );

it('com o canal aberto a fila segue relendo a cada 30 s; aviso e reconexão releem na hora; ao sair, para', () => {
  vi.stubGlobal('EventSource', FonteFalsa);
  const aoMudar = vi.fn();
  const w = montar(aoMudar);
  const f = FonteFalsa.ultima!;
  f.emitir('open');
  expect(aoMudar).not.toHaveBeenCalled();
  vi.advanceTimersByTime(RELEITURA_FILA_MS);
  expect(aoMudar).toHaveBeenCalledTimes(1);
  f.emitir('mudanca');
  expect(aoMudar).toHaveBeenCalledTimes(2);
  f.emitir('error');
  vi.advanceTimersByTime(RELEITURA_FILA_MS);
  expect(aoMudar).toHaveBeenCalledTimes(3);
  f.emitir('open');
  expect(aoMudar).toHaveBeenCalledTimes(4);
  w.unmount();
  vi.advanceTimersByTime(RELEITURA_FILA_MS * 3);
  expect(aoMudar).toHaveBeenCalledTimes(4);
});

it('sem EventSource no navegador, relê a cada 30 s', () => {
  vi.stubGlobal('EventSource', undefined);
  const aoMudar = vi.fn();
  const w = montar(aoMudar);
  vi.advanceTimersByTime(RELEITURA_FILA_MS * 2);
  expect(aoMudar).toHaveBeenCalledTimes(2);
  w.unmount();
});
