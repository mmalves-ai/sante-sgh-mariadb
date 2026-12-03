// C1-113 (02-AGE linha 44): a recusa do homônimo na marcação de exame sem prontuário, no formato do servidor
// (api/agenda/pre-cadastro-marcacao.ts), passa pelo esquema do Problem Details e chega à tela com o código e o
// candidato; o aviso `sp-homonimo` mostra o texto que o E2E c1-113-exame-sem-prontuario.spec.ts espera.
// A resposta de 25/11 (lote 1) usava `dependentes` fora do contrato: o esquema a recusava e a tela não abria o aviso.
import { describe, expect, it } from 'vitest';
import { createI18n } from 'vue-i18n';
import { erroDaResposta } from '../../casca/erros/problem-details.js';
import { candidatosDaRecusa, codigoDaRecusa } from './api-exames.js';
import { mensagensExames } from './i18n.js';

const CORPO_SERVIDOR = {
  type: 'https://sgh.local/problemas/paciente-possivelmente-cadastrado',
  title: 'Operação recusada',
  status: 409,
  detail: 'Já existe paciente com este nome e nascimento.',
  codigo: 'paciente-possivelmente-cadastrado',
  campos: ['nome'],
  dependentes: [{ rotulo: 'paciente', quantidade: 1, amostra: ['1003'], origem: 'logica' }],
};

const resposta = (corpo: unknown): Response =>
  new Response(JSON.stringify(corpo), { status: 409, headers: { 'content-type': 'application/json' } });

const t = createI18n({ legacy: false, locale: 'pt-BR', messages: { 'pt-BR': { exames: mensagensExames } } })
  .global.t;

describe('C1-113 recusa do homônimo na marcação de exame sem prontuário', () => {
  it('o corpo do servidor passa pelo esquema e entrega código e candidato pelo id', async () => {
    const e = await erroDaResposta(resposta(CORPO_SERVIDOR));
    expect(e.problema).not.toBeNull();
    expect(codigoDaRecusa(e)).toBe('paciente-possivelmente-cadastrado');
    expect(candidatosDaRecusa(e)).toEqual([1003]);
  });

  it('o aviso mostra a quantidade de candidatos no texto que o E2E confere', async () => {
    const e = await erroDaResposta(resposta(CORPO_SERVIDOR));
    expect(t('exames.marcar.homonimo', { n: candidatosDaRecusa(e).length })).toContain(
      'Já existe paciente com este nome e nascimento (1)',
    );
  });

  it('o formato antigo (amostra numérica, sem origem) é recusado pelo esquema e não abre o aviso', async () => {
    const antigo = {
      ...CORPO_SERVIDOR,
      dependentes: [{ rotulo: 'paciente', quantidade: 1, amostra: [1003] }],
      total: 1,
    };
    const e = await erroDaResposta(resposta(antigo));
    expect(e.problema).toBeNull();
    expect(candidatosDaRecusa(e)).toEqual([]);
  });
});
