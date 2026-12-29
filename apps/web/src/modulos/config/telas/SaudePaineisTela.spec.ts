// @vitest-environment jsdom
// Atalhos dos painéis de saúde (M09): a tela aponta para os painéis certos do Grafana e as duas rotas exigem
// sistema.saude.ler (sem a permissão, "sem permissão").
import { criarI18n } from '@sgh/ui';
import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import { createMemoryHistory } from 'vue-router';
import { mensagensWeb } from '../../../i18n/pt-BR.js';
import { criarRoteador } from '../../../roteador.js';
import SaudePaineisTela from './SaudePaineisTela.vue';

const i18n = () => criarI18n(mensagensWeb as unknown as Record<string, unknown>);

const sessao = (permissoes: string[]) => async () => ({
  usuario: { id: 's', nome: 'S' },
  rede: null,
  estabelecimentos: [],
  estabelecimentoAtivo: null,
  permissoes,
  sintetica: true,
  bloqueioInatividadeSegundos: 0,
});

// favorito gravado com o endereço de antes continua abrindo a tela viva
const ENDERECO_ANTIGO = '/administracao/coexistencia';

describe('painéis de saúde (M09)', () => {
  it('os painéis "Técnico" e "Jornadas", sem vazar a página de origem', () => {
    const sistema = mount(SaudePaineisTela, { global: { plugins: [i18n()], stubs: { AbasSaude: true } } });
    expect(sistema.findAll('a').map((a) => a.attributes('href'))).toEqual([
      'http://127.0.0.1:3330/d/sgh-tecnico',
      'http://127.0.0.1:3330/d/sgh-jornadas',
    ]);
    for (const a of sistema.findAll('a')) expect(a.attributes('rel')).toContain('noopener');
  });

  it.each([
    ['/administracao/saude', 'config.saude-sistema', '/administracao/saude'],
    [`${ENDERECO_ANTIGO}/saude`, 'config.saude-sistema', '/administracao/saude'],
    [`${ENDERECO_ANTIGO}/matriz`, 'config.saude-sistema', '/administracao/saude'],
    [`${ENDERECO_ANTIGO}/conexoes`, 'config.conexoes', '/administracao/saude/conexoes'],
  ])('%s abre a tela viva, só com a permissão dela', async (caminho, nome, destino) => {
    const abrir = async (permissoes: string[]) => {
      const r = criarRoteador(sessao(permissoes), {
        historico: createMemoryHistory(),
        desenvolvimento: true,
      });
      await r.push(caminho);
      return r.currentRoute.value;
    };
    expect((await abrir(['acesso.inicio.ler'])).name).toBe('sem-permissao');
    const com = await abrir(['acesso.inicio.ler', 'sistema.saude.ler', 'config.conexao.ler']);
    expect([com.name, com.path]).toEqual([nome, destino]);
  });
});
