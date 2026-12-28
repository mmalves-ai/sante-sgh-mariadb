// Direito na tela: todo botão que grava no diagnóstico e no arquivo do prontuário só aparece para quem tem a permissão
// que a rota da API exige. Sem isto, o botão aparecia para quem só consulta e o clique dava "Sem permissão".
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { mount } from '@vue/test-utils';
import { afterEach, describe, expect, it } from 'vitest';
import { definirSessaoDaTela } from '../../casca/sessao/pode.js';
import SoConsulta from './componentes/SoConsulta.vue';
import { rotuloCatalogo } from './rotulos-catalogo.js';

const BOTOES: readonly (readonly [string, RegExp, string])[] = [
  [
    'sadt/telas/LimitesExameTela.vue',
    /gravarCota|gravarIntervalo|gravarResultado|desativar\(/,
    'sadt.catalogo.editar',
  ],
  [
    'sadt/telas/EntregaCadastroTela.vue',
    /gravarPrazo|gravarRestricao|gravarPerfil|desativar\(|"editar\(/,
    'sadt.catalogo.editar',
  ],
  [
    'sadt/telas/AutoliberacaoTela.vue',
    /gravarRegra|gravarDelta|gravarInterferente|desativar\(/,
    'sadt.catalogo.editar',
  ],
  ['sadt/telas/AutoliberacaoTela.vue', /"liberar\(/, 'sadt.resultado.liberar'],
  ['sadt/telas/EscalaExecucaoTela.vue', /"encerrar\(|"gravar"|"limpar"/, 'sadt.catalogo.editar'],
  ['sadt/telas/PostosColetaTela.vue', /"gravar"|"limpar"|"editar\(|"situar\(/, 'sadt.catalogo.editar'],
  ['sadt/telas/RecoletasTela.vue', /"pedir"|"cancelar\(/, 'sadt.amostra.rejeitar'],
  ['sadt/telas/RecoletasTela.vue', /"aliquotar"/, 'sadt.amostra.receber'],
  ['sadt/telas/RecoletasTela.vue', /"reimprimir"|"coletar\(/, 'sadt.amostra.coletar'],
  ['sadt/telas/LaudoModelosTela.vue', /"novo"|modelo-salvar|"editar\(/, 'sadt.laudo.criar'],
  ['sadt/telas/OrcamentosTela.vue', /"gravar"/, 'sadt.orcamento.criar'],
  ['sadt/telas/OrcamentosTela.vue', /"converter\(|"verAtendimentos\(o\.id\)"/, 'sadt.orcamento.converter'],
  [
    'sadt/telas/BuscaAtivaTela.vue',
    /"abrirCasos"|"registrarContato"|"concluir"|"cancelar"/,
    'sadt.avisoCritico.comunicar',
  ],
  ['sadt/telas/PedidoExamesTela.vue', /"gravar"|"lancarPendentes"|"cancelar\(/, 'sadt.requisicao.criar'],
  [
    'sadt/telas/EntregaResultadosTela.vue',
    /"registrar"|entrega-cancelar-|entrega-confirmar-cancelamento/,
    'sadt.laudo.imprimir',
  ],
  [
    'sadt/componentes/LotesTrabalhoPainel.vue',
    /lote-abrir|lote-imprimir|lote-fechar/,
    'sadt.resultado.digitar',
  ],
  ['sadt/componentes/SorotecaPainel.vue', /"guardar"|"retirar"|"devolver"/, 'sadt.amostra.receber'],
  ['sadt/componentes/SorotecaPainel.vue', /soroteca-expurgar/, 'sadt.amostra.rejeitar'],
  [
    'sadt/componentes/SorotecaPainel.vue',
    /"desativar\(|equip-incluir|incluirSuporte"|"incluirRegra"/,
    'sadt.catalogo.editar',
  ],
  ['sadt/componentes/CadastroAnalitos.vue', /novo-analito|salvar-analito/, 'sadt.catalogo.editar'],
  [
    'sadt/componentes/LaudoEstruturadoCadastro.vue',
    /le-secao-incluir|le-alterar-|le-inativar-|le-faixa-|le-formula-gravar|le-medida-/,
    'sadt.catalogo.editar',
  ],
  [
    'sadt/componentes/ProcedimentosExame.vue',
    /"preencher\(p\)"|"novaVersao\(|"novo"|salvar-procedimento|"gravar\(/,
    'sadt.catalogo.editar',
  ],
  [
    'sadt/componentes/RespostasTextosExame.vue',
    /novo-grupo|gravar-grupo|mais-resposta|alterar-texto-|inativar-texto-|novo-texto|gravar-texto/,
    'sadt.catalogo.editar',
  ],
  [
    'sadt/telas/CatalogoExamesTela.vue',
    /"novoExame"|salvar-exame|"inativar\(|T\.incluir"|T\.novaFaixa"|T\.outraFaixa"|T\.maisVariavel"|T\.novaFormula"/,
    'sadt.catalogo.editar',
  ],
  [
    'same/telas/TramiteTela.vue',
    /tramite-gravar-conferencia|tramite-emitir|tramite-cancelar|sol-solicitar|sol-entregar|sol-nao-localizado|sol-cancelar|emp-emprestar|emp-cobrar|emp-devolver/,
    'same.movimento.criar',
  ],
  [
    'adt/telas/SameGuardaTela.vue',
    /guarda-movimentar|guarda-extravio|guarda-externa-gravar|guarda-abrir-botao|guarda-local-incluir/,
    'same.movimento.criar',
  ],
  ['adt/telas/SameGuardaTela.vue', /guarda-desfazer/, 'same.movimento.excluir'],
  [
    'integracoes/telas/InterfacesEquipamentoTela.vue',
    /interface-nova|interface-gravar|interface-editar-|depara-exame-incluir|depara-analito-incluir|alternarExame|alternarAnalito/,
    'sadt.catalogo.editar',
  ],
  ['integracoes/telas/InterfacesEquipamentoTela.vue', /mensagem-reprocessar-/, 'sadt.resultado.digitar'],
];

const botoesDe = (tela: string): string[] => {
  const s = readFileSync(resolve(process.cwd(), 'src/modulos', tela), 'utf8');
  return s.slice(s.indexOf('\n<template>')).match(/<SanteBotao\b(?:"[^"]*"|[^>"])*>/g) ?? [];
};

describe('botão de gravar pela permissão da API', () => {
  it.each(BOTOES)('%s %s', (tela, acao, permissao) => {
    const daAcao = botoesDe(tela).filter((b) => acao.test(b));
    expect(daAcao.length).toBeGreaterThan(0);
    for (const b of daAcao) expect(b).toContain(`podePermissao('${permissao}')`);
  });
});

describe('aviso de só consulta', () => {
  afterEach(() => definirSessaoDaTela(null));
  const montar = () => mount(SoConsulta, { props: { permissao: 'sadt.catalogo.editar' } });
  it('explica a quem não grava e some para quem grava', () => {
    definirSessaoDaTela({ permissoes: ['sadt.catalogo.ler'] } as never);
    expect(montar().text()).toContain('só consulta');
    definirSessaoDaTela({ permissoes: ['sadt.catalogo.ler', 'sadt.catalogo.editar'] } as never);
    expect(montar().text()).toBe('');
  });
});

describe('códigos do catálogo na tela', () => {
  it('saem com o nome que a pessoa lê, nunca o código', () => {
    expect(rotuloCatalogo('metodo_grafico')).toBe('Método gráfico');
    expect(rotuloCatalogo('valor_novo')).toBe('Valor novo');
  });
});
