// Cadastros de estrutura que o hospital novo monta antes do primeiro atendimento: bloco, unidade de internação, centro
// de custo e setor de diagnóstico. Usam o mesmo mecanismo das tabelas auxiliares (lista, inclusão, alteração,
// inativação, trilha e trava de versão), mas não têm a forma genérica (código e descrição): aqui ficam as colunas que
// vão à tela, os rótulos, os valores aceitos e as regras de cada um. Puro: sem banco nem I/O (a fonte executa).
import type { SubitemDominio } from '@sgh/contratos';

export interface CampoEstrutura {
  readonly rotulo: string;
  readonly valores?: readonly { readonly valor: string; readonly rotulo: string }[];
  readonly naLista?: boolean;
  readonly minimo?: number;
  readonly maximo?: number;
}

/** Par de campos em ordem (o fim nunca antes do início); vazio não limita. */
export interface FaixaEstrutura {
  readonly inicio: string;
  readonly fim: string;
  readonly codigo: string;
  readonly mensagem: string;
}

/** O que impede a inativação: a consulta recebe o id do registro e devolve linha quando há impedimento. */
export interface ImpedimentoInativacao {
  readonly sql: string;
  readonly codigo: string;
  readonly mensagem: string;
}

export interface CadastroEstrutura {
  readonly modulo: string;
  readonly recurso: string;
  readonly rotulo: { readonly singular: string; readonly plural: string };
  readonly subitem: SubitemDominio;
  /** Só as colunas daqui vão à tela, nesta ordem (as outras ficam com o padrão do banco ou com a tela dona). */
  readonly campos: Readonly<Record<string, CampoEstrutura>>;
  readonly faixas?: readonly FaixaEstrutura[];
  readonly impedimentos?: readonly ImpedimentoInativacao[];
  /** A tabela guarda quando e por quem o registro foi desativado. */
  readonly registraDesativacao?: boolean;
  /** Marcas (sim ou não) que o tipo do registro define: a coluna da marca e os tipos em que ela é sim. */
  readonly marcas?: Readonly<Record<string, readonly string[]>>;
}

const op = (valor: string, rotulo: string) => ({ valor, rotulo });

export const CADASTROS_ESTRUTURA: Readonly<Record<string, CadastroEstrutura>> = {
  bloco_internacao: {
    modulo: 'organizacao',
    recurso: 'bloco',
    rotulo: { singular: 'Bloco de internação', plural: 'Blocos de internação' },
    subitem: 'estruturaLeitos',
    campos: {
      codigo: { rotulo: 'Código' },
      nome: { rotulo: 'Nome', naLista: true },
      quantidade_andares: { rotulo: 'Quantidade de andares', naLista: true, maximo: 200 },
      ordem_exibicao: { rotulo: 'Ordem no mapa de leitos' },
    },
    impedimentos: [
      {
        sql: `SELECT 1 AS ok FROM acomodacao WHERE bloco_internacao_id = ? AND ativo AND excluido_em IS NULL LIMIT 1`,
        codigo: 'bloco-com-acomodacoes',
        mensagem: 'O bloco tem acomodações ativas: inative-as antes.',
      },
      {
        sql: `SELECT 1 AS ok FROM unidade_internacao WHERE bloco_internacao_id = ? AND ativo AND excluido_em IS NULL LIMIT 1`,
        codigo: 'bloco-com-unidades',
        mensagem: 'O bloco tem unidades de internação ativas: inative-as antes ou mude o bloco delas.',
      },
    ],
  },
  unidade_internacao: {
    modulo: 'organizacao',
    recurso: 'unidadeInternacao',
    rotulo: { singular: 'Unidade de internação', plural: 'Unidades de internação' },
    subitem: 'estruturaLeitos',
    campos: {
      codigo: { rotulo: 'Código' },
      descricao: { rotulo: 'Nome', naLista: true },
      tipo: {
        rotulo: 'Tipo',
        naLista: true,
        valores: [
          op('enfermaria', 'Enfermaria'),
          op('apartamento', 'Apartamento'),
          op('uti_adulto', 'UTI adulto'),
          op('uti_pediatrica', 'UTI pediátrica'),
          op('uti_neonatal', 'UTI neonatal'),
          op('semi_intensiva', 'Semi-intensiva'),
          op('hospital_dia', 'Hospital-dia'),
          op('maternidade', 'Maternidade'),
          op('observacao', 'Observação'),
          op('isolamento', 'Isolamento'),
          op('outro', 'Outro'),
        ],
      },
      unidade_assistencial_id: { rotulo: 'Unidade de atendimento' },
      bloco_internacao_id: { rotulo: 'Bloco', naLista: true },
      clinica_assistencial_id: { rotulo: 'Clínica' },
      centro_custo_id: { rotulo: 'Centro de custo' },
      setor_funcional_id: { rotulo: 'Setor' },
      localizacao: { rotulo: 'Localização' },
      sexo_aceito: {
        rotulo: 'Sexo atendido',
        valores: [op('ambos', 'Ambos'), op('feminino', 'Feminino'), op('masculino', 'Masculino')],
      },
      idade_minima_anos: { rotulo: 'Idade mínima (anos)', maximo: 150 },
      idade_maxima_anos: { rotulo: 'Idade máxima (anos)', maximo: 150 },
      intensiva: { rotulo: 'É terapia intensiva (UTI)' },
      semi_intensiva: { rotulo: 'É semi-intensiva' },
      hospital_dia: { rotulo: 'É hospital-dia' },
      permite_recem_nascido: { rotulo: 'Recebe recém-nascido' },
      programa_alta: { rotulo: 'Usa a previsão de alta' },
      permite_transferencia_leito_vago: { rotulo: 'Permite transferir para leito vago' },
      usa_codigo_barras: { rotulo: 'Confere por código de barras à beira do leito' },
    },
    faixas: [
      {
        inicio: 'idade_minima_anos',
        fim: 'idade_maxima_anos',
        codigo: 'idade-invertida',
        mensagem: 'A idade máxima é menor que a idade mínima.',
      },
    ],
    impedimentos: [
      {
        sql: `SELECT 1 AS ok FROM leito_hospitalar WHERE unidade_internacao_id = ? AND ativo AND excluido_em IS NULL LIMIT 1`,
        codigo: 'unidade-com-leitos',
        mensagem: 'A unidade tem leitos ativos: inative-os antes.',
      },
      {
        sql: `SELECT 1 AS ok FROM acomodacao WHERE unidade_internacao_id = ? AND ativo AND excluido_em IS NULL LIMIT 1`,
        codigo: 'unidade-com-acomodacoes',
        mensagem: 'A unidade tem acomodações ativas: inative-as antes.',
      },
    ],
    // O tipo já diz se a unidade é intensiva, semi-intensiva ou hospital-dia: a marca segue o tipo (marcasDoTipo).
    marcas: {
      intensiva: ['uti_adulto', 'uti_pediatrica', 'uti_neonatal'],
      semi_intensiva: ['semi_intensiva'],
      hospital_dia: ['hospital_dia'],
    },
  },
  centro_custo: {
    modulo: 'organizacao',
    recurso: 'centroCusto',
    rotulo: { singular: 'Centro de custo', plural: 'Centros de custo' },
    subitem: 'estruturaCentrosCusto',
    // A classificação do custeio tem tela e versão próprias em Custos: não entra aqui.
    campos: {
      codigo: { rotulo: 'Código' },
      nome: { rotulo: 'Nome', naLista: true },
      sigla: { rotulo: 'Sigla', naLista: true },
      centro_custo_pai_id: { rotulo: 'Centro de custo superior', naLista: true },
      analitico: { rotulo: 'Aceita lançamento' },
      setor_funcional_id: { rotulo: 'Setor' },
      vigencia_inicio: { rotulo: 'Início da vigência' },
      vigencia_fim: { rotulo: 'Fim da vigência' },
      codigo_externo: { rotulo: 'Código em sistema externo' },
      observacao: { rotulo: 'Observação' },
    },
    faixas: [
      {
        inicio: 'vigencia_inicio',
        fim: 'vigencia_fim',
        codigo: 'vigencia-invertida',
        mensagem: 'O fim da vigência é anterior ao início.',
      },
    ],
    impedimentos: [
      {
        sql: `SELECT 1 AS ok FROM centro_custo WHERE centro_custo_pai_id = ? AND ativo AND excluido_em IS NULL LIMIT 1`,
        codigo: 'centro-com-subordinados',
        mensagem: 'Há centros de custo ativos ligados a este: inative-os antes ou mude o superior deles.',
      },
    ],
  },
  setor_diagnostico: {
    modulo: 'sadt',
    recurso: 'setorDiagnostico',
    rotulo: { singular: 'Setor de diagnóstico', plural: 'Setores de diagnóstico' },
    subitem: 'setoresSadt',
    // Cabeçalho e rodapé do laudo são da tela de impressão dos laudos; o canal de aviso ao paciente, da liberação.
    campos: {
      codigo: { rotulo: 'Código' },
      nome: { rotulo: 'Nome', naLista: true },
      tipo: {
        rotulo: 'Tipo',
        naLista: true,
        valores: [
          op('laboratorio', 'Laboratório'),
          op('imagem', 'Imagem'),
          op('metodos_graficos', 'Métodos gráficos'),
          op('endoscopia', 'Endoscopia'),
          op('hemodinamica', 'Hemodinâmica'),
          op('anatomia_patologica', 'Anatomia patológica'),
          op('agencia_transfusional', 'Agência transfusional'),
          op('medicina_nuclear', 'Medicina nuclear'),
          op('outro', 'Outro'),
        ],
      },
      unidade_assistencial_id: { rotulo: 'Unidade de atendimento' },
      email: { rotulo: 'E-mail do setor' },
      numeracao_automatica: { rotulo: 'Numera os pedidos automaticamente' },
      imprime_remessa_amostra: { rotulo: 'Imprime a remessa de amostras' },
      usa_laboratorio_apoio: { rotulo: 'Usa laboratório de apoio' },
    },
    registraDesativacao: true,
  },
};

/**
 * As marcas que o tipo define. Na inclusão (sem `atual`), a que a pessoa não respondeu. Na alteração, só quando o tipo
 * muda: a marca que seguia o tipo antigo passa a seguir o novo; a que a pessoa mudou agora, ou que já era diferente
 * do tipo, fica como ela decidiu.
 */
export function marcasDoTipo(
  c: CadastroEstrutura,
  valores: Readonly<Record<string, unknown>>,
  atual: Readonly<Record<string, unknown>> | null,
): Record<string, boolean> {
  const sim = (v: unknown) => v === true || Number(v) === 1;
  const r: Record<string, boolean> = {};
  const tipo = String(valores['tipo'] ?? '');
  if (atual && (!tipo || tipo === String(atual['tipo']))) return r;
  for (const [marca, tipos] of Object.entries(c.marcas ?? {})) {
    const veio = valores[marca];
    if (!atual) {
      if (veio === undefined || veio === null) r[marca] = tipos.includes(tipo);
      continue;
    }
    const antes = sim(atual[marca]);
    const mudouAgora = veio !== undefined && veio !== null && sim(veio) !== antes;
    if (!mudouAgora && antes === tipos.includes(String(atual['tipo']))) r[marca] = tipos.includes(tipo);
  }
  return r;
}

/** A primeira faixa invertida nos valores (os gravados com os novos por cima), ou null. */
export function faixaInvertida(
  c: CadastroEstrutura,
  valores: Readonly<Record<string, unknown>>,
): FaixaEstrutura | null {
  const ordem = (v: unknown) =>
    v instanceof Date
      ? `${v.getFullYear()}-${String(v.getMonth() + 1).padStart(2, '0')}-${String(v.getDate()).padStart(2, '0')}`
      : v;
  for (const f of c.faixas ?? []) {
    const a = ordem(valores[f.inicio]);
    const b = ordem(valores[f.fim]);
    if (a === null || a === undefined || b === null || b === undefined) continue;
    const invertida =
      typeof a === 'string' && a.includes('-')
        ? String(b).slice(0, 10) < a.slice(0, 10)
        : Number(b) < Number(a);
    if (invertida) return f;
  }
  return null;
}
