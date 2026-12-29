// O texto da recusa de um contrato que não escreveu o seu: sem isto, a tela mostra a frase da biblioteca, em inglês
// ("Invalid input: expected number, received undefined"). Quem escreve mensagem no esquema não muda.
import { z } from 'zod';

type Falha = Parameters<NonNullable<NonNullable<Parameters<typeof z.config>[0]>['localeError']>>[0];

const FORMATOS: Record<string, string> = {
  email: 'O e-mail não é válido.',
  url: 'O endereço (URL) não é válido.',
  date: 'A data não é válida.',
  datetime: 'A data e a hora não são válidas.',
  time: 'A hora não é válida.',
};
const TIPOS: Record<string, string> = {
  number: 'Digite um número.',
  int: 'Digite um número inteiro.',
  array: 'Informe ao menos um item da lista.',
  boolean: 'Escolha sim ou não.',
  date: 'Informe uma data válida.',
};

/** A frase padrão de cada recusa, em português e sem termo técnico. */
export function mensagemPadrao(f: Falha): string {
  const vazio = f.input === undefined || f.input === null || f.input === '';
  switch (f.code) {
    case 'invalid_type':
      return vazio
        ? 'Preencha o campo obrigatório.'
        : (TIPOS[f.expected] ?? 'O valor informado não é válido.');
    case 'invalid_value':
    case 'invalid_union':
      return vazio ? 'Preencha o campo obrigatório.' : 'Escolha uma das opções disponíveis.';
    case 'too_small':
      if (f.origin === 'string')
        return Number(f.minimum) <= 1
          ? 'Preencha o campo obrigatório.'
          : `Digite ao menos ${f.minimum} caracteres.`;
      if (f.origin === 'array' || f.origin === 'set')
        return Number(f.minimum) <= 1 ? 'Informe ao menos um item.' : `Informe ao menos ${f.minimum} itens.`;
      if (f.origin === 'date') return 'A data é anterior à permitida.';
      return `O valor deve ser ${f.inclusive === false ? 'maior que' : 'no mínimo'} ${f.minimum}.`;
    case 'too_big':
      if (f.origin === 'string') return `Use no máximo ${f.maximum} caracteres.`;
      if (f.origin === 'array' || f.origin === 'set') return `Informe no máximo ${f.maximum} itens.`;
      if (f.origin === 'date') return 'A data é posterior à permitida.';
      return `O valor deve ser ${f.inclusive === false ? 'menor que' : 'no máximo'} ${f.maximum}.`;
    case 'invalid_format':
      return FORMATOS[f.format] ?? 'O formato informado não é válido.';
    case 'not_multiple_of':
      return `O valor deve ser múltiplo de ${f.divisor}.`;
    case 'unrecognized_keys':
      return 'O pedido trouxe um campo que não existe aqui.';
    default:
      return 'O valor informado não é válido.';
  }
}

/** Liga as frases padrão no processo (a API e a web chamam uma vez, na partida). */
export function ligarMensagensPadrao(): void {
  z.config({ localeError: mensagemPadrao });
}
