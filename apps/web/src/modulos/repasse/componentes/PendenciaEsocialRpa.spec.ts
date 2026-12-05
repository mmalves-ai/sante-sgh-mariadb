// @vitest-environment jsdom
// P10-resto P02: a lista dos RPAs mostra a pendência do RPA no eSocial (o pagamento desfeito depois do S-1210) com o
// que fazer; sem pendência, nada aparece; o código desconhecido aparece como veio. Dados sintéticos.
import { criarI18n } from '@sgh/ui';
import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import PendenciaEsocialRpa from './PendenciaEsocialRpa.vue';

const i18n = () => criarI18n(mensagensWeb as unknown as Record<string, unknown>);
const montar = (pendencia: string | null | undefined) =>
  mount(PendenciaEsocialRpa, { props: { rpa: 7, pendencia }, global: { plugins: [i18n()] } });

describe('PendenciaEsocialRpa', () => {
  it('retificar: manda retificar ou excluir o S-1210 (S-3000)', () => {
    const w = montar('retificar_s1210');
    const el = w.find('[data-testid="rp-pendencia-esocial-7"]');
    expect(el.attributes('role')).toBe('status');
    expect(el.text()).toContain('Retifique-o com a nova data');
    expect(el.text()).toContain('S-3000');
  });
  it('descartar: manda descartar o S-1210 gerado', () => {
    expect(montar('descartar_s1210').text()).toContain('Descarte-o na fila do eSocial');
  });
  it('aguardando a exclusão: o S-3000 gerado espera o aceite', () => {
    expect(montar('aguardando_exclusao').text()).toBe('Aguardando o aceite da exclusão no eSocial');
  });
  it('enviar: o S-1210 anterior foi excluído e o pagamento novo pede um S-1210 novo', () => {
    const t = montar('enviar_s1210').text();
    expect(t).toContain('Gere e envie um S-1210 novo');
    expect(t).not.toContain('enviar_s1210');
  });
  it('sem pendência: nada aparece', () => {
    expect(montar(null).find('[data-testid="rp-pendencia-esocial-7"]').exists()).toBe(false);
    expect(montar(undefined).html()).not.toContain('Pendência');
  });
  it('código desconhecido aparece como veio', () => {
    expect(montar('outra_coisa').text()).toBe('Pendência no eSocial: outra_coisa.');
  });
});
