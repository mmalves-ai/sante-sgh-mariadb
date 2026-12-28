// O pedido de aprovação da alçada pede o direito de quem executa o documento (quem só consulta a conta não abre
// pedido), e a decisão leva os documentos que a sessão executa, calculados no servidor e nunca lidos do corpo.
import { criarAbility, regrasDeAcesso } from '@sgh/dominio-acesso';
import { describe, expect, it, vi } from 'vitest';
import type { RequisicaoAutorizada } from '../../autorizacao/guarda.js';
import {
  ParametrosFaturamentoController,
  type ServicoParametrosFaturamento,
} from './parametros-faturamento.controller.js';

vi.mock('../precos/base.js', async (original) => ({
  ...(await original<object>()),
  contextoOperacao: () => ({}),
}));

const req = (...permissoes: string[]) =>
  ({ sgh: { ability: criarAbility(regrasDeAcesso(permissoes, null)) } }) as unknown as RequisicaoAutorizada;
const pedido = { documento: 'fat_cancelamento_conta', referencia: 1, valor: 10, motivo: 'motivo' };

function montar() {
  const servico = {
    pedirAlcada: vi.fn().mockResolvedValue({ pedido: 1 }),
    decidirAlcada: vi.fn().mockResolvedValue({ pedido: 1 }),
  };
  const controle = new ParametrosFaturamentoController(servico as unknown as ServicoParametrosFaturamento);
  return { servico, controle };
}

describe('alçada do faturamento: direito de pedir e de recusar', () => {
  it('quem só consulta a conta recebe 403 e nada chega à gravação', () => {
    const { servico, controle } = montar();
    let status = 0;
    try {
      void controle.pedir(pedido, req('faturamento.conta.ler'));
    } catch (e) {
      status = (e as { getStatus(): number }).getStatus();
    }
    expect(status).toBe(403);
    expect(servico.pedirAlcada).not.toHaveBeenCalled();
  });

  it('quem executa o documento pede; o direito de outro documento não serve', async () => {
    const { servico, controle } = montar();
    await controle.pedir(pedido, req('faturamento.conta.ler', 'faturamento.conta.fechar'));
    expect(servico.pedirAlcada).toHaveBeenCalledOnce();
    expect(() => controle.pedir(pedido, req('faturamento.conta.ler', 'faturamento.glosa.decidir'))).toThrow();
  });

  it('a decisão leva só os documentos da sessão, mesmo que o corpo informe outros', async () => {
    const { servico, controle } = montar();
    await controle.decidir(
      '7',
      { aprovar: false, motivo: 'não', documentosPermitidos: ['fat_cancelamento_conta'] },
      req('faturamento.conta.ler', 'faturamento.glosa.decidir'),
    );
    expect(servico.decidirAlcada.mock.calls[0]![1]).toMatchObject({
      pedido: 7,
      documentosPermitidos: ['fat_aceite_glosa'],
    });
  });
});
