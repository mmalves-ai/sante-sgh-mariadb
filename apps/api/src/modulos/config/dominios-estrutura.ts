// Cadastros de estrutura que o hospital novo monta antes do primeiro atendimento: bloco, unidade de internação, centro
// de custo, setor de diagnóstico, local e leito de observação, item prescritível e regra de horário da prescrição. Usam o mesmo mecanismo das tabelas auxiliares (lista, inclusão, alteração,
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
  /** Tabela sem código próprio: o número do registro o identifica na tela e na rota. */
  readonly semCodigo?: boolean;
  /** A coluna que nomeia o registro, quando não é nome nem descrição. */
  readonly colunaNome?: string;
  /** O que não pode ficar gravado: a consulta recebe o id já gravado e devolve linha quando a regra foi quebrada. */
  readonly conferencias?: readonly ImpedimentoInativacao[];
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
    conferencias: [
      {
        sql: `SELECT 1 AS ok FROM unidade_internacao u JOIN bloco_internacao b ON b.id = u.bloco_internacao_id
               WHERE u.id = ? AND u.ativo AND NOT b.ativo`,
        codigo: 'bloco-inativo',
        mensagem: 'O bloco desta unidade está inativo: reative o bloco antes ou escolha outro para ela.',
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
  item_prescritivel: {
    modulo: 'pep',
    recurso: 'itemPrescritivel',
    rotulo: { singular: 'Item prescritível', plural: 'Itens prescritíveis (medicamentos e cuidados)' },
    subitem: 'clinicos',
    // Vias, frequências aceitas, sinônimos e regras por setor ficam na tela dos complementos do item.
    campos: {
      codigo: { rotulo: 'Código' },
      descricao: { rotulo: 'Nome', naLista: true },
      tipo_item_prescricao_id: { rotulo: 'Tipo', naLista: true },
      cuidado_enfermagem_id: { rotulo: 'Cuidado de enfermagem (quando o tipo é cuidado)' },
      insumo_id: { rotulo: 'Produto do estoque' },
      principio_ativo_id: { rotulo: 'Princípio ativo' },
      exame_id: { rotulo: 'Exame' },
      unidade_prescricao_id: { rotulo: 'Unidade em que é prescrito', naLista: true },
      via_de_uso_id: { rotulo: 'Via padrão', naLista: true },
      frequencia_administracao_id: { rotulo: 'Frequência padrão' },
      dose_padrao: { rotulo: 'Dose padrão' },
      padronizado: { rotulo: 'Padronizado no hospital' },
      alta_vigilancia: { rotulo: 'Alta vigilância (medicamento potencialmente perigoso)' },
      dupla_checagem: { rotulo: 'Exige segunda conferência ao administrar' },
      controlado: { rotulo: 'Sujeito a controle especial' },
      antimicrobiano: { rotulo: 'Antimicrobiano (exige ficha)' },
      prescrito_por_enfermagem: { rotulo: 'O enfermeiro pode prescrever' },
      descricao_impressao: { rotulo: 'Nome impresso, quando diferente' },
      observacao: { rotulo: 'Observação' },
    },
    conferencias: [
      {
        sql: `SELECT 1 AS ok FROM item_prescritivel i JOIN tipo_item_prescricao t ON t.id = i.tipo_item_prescricao_id
               WHERE i.id = ? AND t.categoria = 'cuidado' AND i.cuidado_enfermagem_id IS NULL`,
        codigo: 'cuidado-sem-cadastro',
        mensagem: 'Escolha o cuidado de enfermagem: sem ele, o item do tipo cuidado não pode ser prescrito.',
      },
    ],
  },
  grade_horario_unidade: {
    modulo: 'pep',
    recurso: 'regraHorario',
    rotulo: { singular: 'Regra de horário da prescrição', plural: 'Regras de horário da prescrição' },
    subitem: 'clinicos',
    semCodigo: true,
    colunaNome: 'tipo_atendimento',
    // Os horários de cada número de doses ficam na tela de horários padrão; aqui, a quem a regra vale e o dia.
    campos: {
      tipo_atendimento: {
        rotulo: 'Tipo de atendimento',
        naLista: true,
        valores: [
          op('internacao', 'Internação'),
          op('urgencia', 'Urgência'),
          op('ambulatorio', 'Ambulatório'),
          op('hospital_dia', 'Hospital-dia'),
          op('domiciliar', 'Domiciliar'),
        ],
      },
      unidade_internacao_id: { rotulo: 'Unidade de internação (vazio: todas)', naLista: true },
      bloco_internacao_id: { rotulo: 'Bloco (vazio: todos)', naLista: true },
      setor_funcional_id: { rotulo: 'Setor (vazio: todos)' },
      hora_inicio_dia: { rotulo: 'Início do dia da prescrição', naLista: true },
      considera_vigencia: { rotulo: 'O dia da prescrição começa sempre nesse horário' },
      permite_liberar_fora_vigencia: { rotulo: 'Permite liberar fora da vigência' },
      padrao: { rotulo: 'É a regra do hospital inteiro para o tipo de atendimento', naLista: true },
      inicio_turno_manha: { rotulo: 'Início do turno da manhã' },
      inicio_turno_tarde: { rotulo: 'Início do turno da tarde' },
      inicio_turno_noite: { rotulo: 'Início do turno da noite' },
      tolerancia_atraso_minutos: { rotulo: 'Tolerância de atraso na checagem (minutos)', maximo: 1440 },
    },
    conferencias: [
      {
        sql: `SELECT 1 AS ok FROM grade_horario_unidade g JOIN grade_horario_unidade o
                 ON o.estabelecimento_id = g.estabelecimento_id AND o.tipo_atendimento = g.tipo_atendimento
                AND o.unidade_internacao_id <=> g.unidade_internacao_id
                AND o.bloco_internacao_id <=> g.bloco_internacao_id
                AND o.setor_funcional_id <=> g.setor_funcional_id
                AND o.unidade_assistencial_id <=> g.unidade_assistencial_id AND o.id <> g.id AND o.ativo
               WHERE g.id = ? AND g.ativo LIMIT 1`,
        codigo: 'regra-repetida',
        mensagem: 'Já existe uma regra de horário ativa para o mesmo tipo de atendimento e o mesmo local.',
      },
      {
        sql: `SELECT 1 AS ok FROM grade_horario_unidade g WHERE g.id = ? AND g.padrao
                 AND (g.unidade_internacao_id IS NOT NULL OR g.bloco_internacao_id IS NOT NULL
                      OR g.setor_funcional_id IS NOT NULL OR g.unidade_assistencial_id IS NOT NULL)`,
        codigo: 'padrao-com-local',
        mensagem: 'A regra do hospital inteiro não pode ter unidade, bloco nem setor.',
      },
    ],
  },
  local_observacao: {
    modulo: 'atendimento',
    recurso: 'localObservacao',
    rotulo: { singular: 'Local de observação', plural: 'Locais de observação' },
    subitem: 'estruturaLeitos',
    campos: {
      codigo: { rotulo: 'Código' },
      nome: { rotulo: 'Nome', naLista: true },
      setor_funcional_id: { rotulo: 'Setor', naLista: true },
      centro_custo_id: { rotulo: 'Centro de custo' },
    },
    impedimentos: [
      {
        sql: `SELECT 1 AS ok FROM leito_observacao WHERE local_observacao_id = ? AND ativo AND excluido_em IS NULL LIMIT 1`,
        codigo: 'local-com-leitos',
        mensagem: 'O local tem leitos de observação ativos: inative-os antes.',
      },
    ],
  },
  leito_observacao: {
    modulo: 'atendimento',
    recurso: 'leitoObservacao',
    rotulo: { singular: 'Leito de observação', plural: 'Leitos de observação' },
    subitem: 'estruturaLeitos',
    colunaNome: 'codigo',
    // O leito aparece na observação do pronto atendimento com o local e o tipo: os dois são obrigatórios.
    campos: {
      codigo: { rotulo: 'Código do leito' },
      local_observacao_id: { rotulo: 'Local de observação', naLista: true },
      tipo_leito_observacao_id: { rotulo: 'Tipo (leito, maca, poltrona)', naLista: true },
      descricao: { rotulo: 'Descrição', naLista: true },
      ordem_exibicao: { rotulo: 'Ordem na tela' },
    },
    conferencias: [
      {
        sql: `SELECT 1 AS ok FROM leito_observacao l JOIN local_observacao o ON o.id = l.local_observacao_id
               WHERE l.id = ? AND l.ativo AND NOT o.ativo`,
        codigo: 'local-inativo',
        mensagem: 'O local deste leito está inativo: reative o local antes ou escolha outro.',
      },
      {
        // A tela identifica o leito pelo código: repetido em outro local, a alteração não saberia qual é.
        sql: `SELECT 1 AS ok FROM leito_observacao l JOIN leito_observacao o
                 ON o.estabelecimento_id = l.estabelecimento_id AND o.codigo = l.codigo AND o.id <> l.id
                AND o.excluido_em IS NULL
               WHERE l.id = ? LIMIT 1`,
        codigo: 'leito-repetido',
        mensagem: 'Já existe um leito de observação com este código em outro local: use um código diferente.',
      },
    ],
    impedimentos: [
      {
        sql: `SELECT 1 AS ok FROM ocupacao_leito_observacao WHERE leito_vigente_id = ? AND excluido_em IS NULL LIMIT 1`,
        codigo: 'leito-ocupado',
        mensagem: 'O leito está com paciente em observação: dê a saída antes de inativar.',
      },
    ],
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
