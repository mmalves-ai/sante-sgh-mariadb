// Os códigos nativos que a API procura pelo nome ao gravar (atendimento, estoque, conta e operadora) existem no cliente só com as
// migrações. Faltando um deles, o cliente novo recusa a operação inteira ("não está no catálogo deste cliente") e
// nenhuma tela diz que código cadastrar. Só leitura.
import {
  CANAIS_MARCACAO,
  MOTIVOS_BLOQUEIO,
  MOTIVOS_CANCELAMENTO,
  RESULTADOS_CONFIRMACAO,
} from '@sgh/contratos';
import { NucleoProprio } from '@sgh/nucleo';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { GRAUS_PARENTESCO_RESPONSAVEL } from './atendimento/parentesco-responsavel.js';
import { TIPO_MOVIMENTO } from './suprimentos/porta-propria.js';

const CLIENTE = process.env['SGH_CLIENTE_TESTE']?.trim() || 'f22_o1';
const SEM_BANCO = process.env['SGH_NUCLEO_SEM_BANCO'] === '1';

const NATIVOS: readonly (readonly [string, readonly string[]])[] = [
  ['tipo_termo_lgpd', ['cadastro_paciente', 'portal_paciente']],
  ['motivo_cancelamento_operacao', MOTIVOS_CANCELAMENTO.map((m) => m.codigo)],
  ['canal_marcacao', CANAIS_MARCACAO.map((c) => c.codigo)],
  ['motivo_bloqueio_agenda', MOTIVOS_BLOQUEIO.map((m) => m.codigo)],
  ['situacao_confirmacao', RESULTADOS_CONFIRMACAO.map((r) => r.codigo)],
  ['categoria_atendimento', ['consulta', 'pa', 'exame', 'requisicaoLab']],
  ['grau_parentesco_dependente', GRAUS_PARENTESCO_RESPONSAVEL],
  [
    'desfecho_internacao',
    [
      'alta_melhorado',
      'alta_curado',
      'alta_a_pedido',
      'alta_administrativa',
      'transferencia',
      'evasao',
      'obito',
      'permanencia',
    ],
  ],
  ['tipo_movimento_estoque', Object.values(TIPO_MOVIMENTO)],
  ['tipo_entrada_estoque', ['compra', 'doacao']],
  ['motivo_ajuste_estoque', ['inventario']],
  ['origem_lancamento', ['estoque']],
  ['tipo_guia_plano', ['consulta', 'sp_sadt', 'internacao', 'resumo_internacao', 'honorario']],
  ['tipo_lancamento_fatura', ['franquia']],
];

describe.skipIf(SEM_BANCO)('códigos nativos do cliente (MariaDB)', () => {
  let nucleo: NucleoProprio;
  beforeAll(() => {
    nucleo = new NucleoProprio();
  });
  afterAll(() => nucleo?.encerrar());

  it.each(NATIVOS)('%s tem os códigos que a API procura', async (tabela, codigos) => {
    const achados = await nucleo.lerSomente({ cliente: CLIENTE, correlacao: 'nativos' }, (l) =>
      l.consultar<{ codigo: string }>(
        `SELECT codigo FROM ${tabela} WHERE codigo IN (${codigos.map(() => '?').join(', ')})`,
        [...codigos],
        { teto: 100 },
      ),
    );
    // Sem distinção de maiúsculas, como a busca da API no banco (o código tem unicidade nessa mesma comparação).
    const chaves = (l: readonly string[]) => l.map((x) => x.toLowerCase()).sort();
    expect(chaves(achados.map((x) => x.codigo))).toEqual(chaves(codigos));
  });
});
