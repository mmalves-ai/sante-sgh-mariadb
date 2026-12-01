// L'4a (G2 e G3, precedente da decisão 80): o título e o adiantamento migrados sem credor ligado (código da origem sem
// par seguro no cadastro) entram, mostram o código informado e só não são pagos até o hospital ligar o credor.
import { describe, expect, it } from 'vitest';
import { conferirCredorParaPagar, credorNaoInformado } from './index.js';

describe('credor não informado no migrado', () => {
  it('credor ligado (fornecedor, profissional ou colaborador) paga normalmente', () => {
    expect(conferirCredorParaPagar({ fornecedor: 7, profissional: null })).toBeNull();
    expect(conferirCredorParaPagar({ fornecedor: null, profissional: 3 })).toBeNull();
    expect(conferirCredorParaPagar({ fornecedor: null, profissional: null, colaborador: 9 })).toBeNull();
  });

  it('sem nenhum credor ligado recusa o pagamento com o código que a origem informou', () => {
    const r = conferirCredorParaPagar({
      fornecedor: null,
      profissional: null,
      colaborador: null,
      informado: ' 4321 ',
    });
    expect(r?.codigo).toBe('credor-nao-informado');
    expect(r?.mensagem).toContain('4321');
    expect(r?.campos).toEqual(['credor']);
  });

  it('sem código informado a recusa continua visível', () => {
    expect(conferirCredorParaPagar({ fornecedor: null, profissional: null })?.codigo).toBe(
      'credor-nao-informado',
    );
    expect(credorNaoInformado({ fornecedor: null, profissional: null })).toBe(true);
    expect(credorNaoInformado({ fornecedor: 1, profissional: null })).toBe(false);
  });
});
