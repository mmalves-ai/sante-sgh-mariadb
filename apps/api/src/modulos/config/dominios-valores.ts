// Valores que o banco aceita numa coluna de texto (regra CHECK `coluna IN (...)`) → lista de escolha da tela, com o
// rótulo em português. Sem isto o campo é texto livre: a pessoa não sabe o que digitar e o banco recusa a gravação.
// Puro: a fonte lê as regras do information_schema.

export interface ValorAceito {
  readonly valor: string;
  readonly rotulo: string;
}

const LISTA = /^(?:`(\w+)` is null or )?`(\w+)` in \(((?:'[^']*',?)+)\)$/i;

/** A coluna e os valores da regra, ou null quando a regra não é uma lista de textos de uma coluna só. */
export function listaDaRegra(regra: string): { coluna: string; valores: string[] } | null {
  const m = LISTA.exec(regra.trim());
  if (!m || (m[1] !== undefined && m[1] !== m[2])) return null;
  return { coluna: m[2]!, valores: [...m[3]!.matchAll(/'([^']*)'/g)].map((x) => x[1]!) };
}

/** Expressões que não saem da troca palavra a palavra. */
const EXPRESSOES: Readonly<Record<string, string>> = {
  ad_rb: 'AD-RB',
  ad_rt: 'AD-RT',
  ad_rv: 'AD-RV',
  ad_rc: 'AD-RC',
  ad_ra: 'AD-RA',
  ann_arbor: 'Ann Arbor',
  ansi_378: 'ANSI 378',
  bowie_dick: 'Bowie-Dick',
  cades: 'CAdES',
  credito_a_vista: 'Crédito à vista',
  criticidade_area: 'Criticidade da área',
  crianca_colo: 'Criança de colo',
  email: 'E-mail',
  hl7_fhir: 'HL7 FHIR',
  hl7_v2: 'HL7 v2',
  hl7v2: 'HL7 v2',
  hospital_dia: 'Hospital-dia',
  idoso_80: 'Idoso com 80 anos ou mais',
  iso_19794_2: 'ISO 19794-2',
  jades: 'JAdES',
  pades: 'PAdES',
  pai_mae: 'Pai ou mãe',
  pe_diabetico: 'Pé diabético',
  protocolo_londres: 'Protocolo de Londres',
  rep_a: 'REP-A',
  rep_c: 'REP-C',
  rep_p: 'REP-P',
  semi_intensiva: 'Semi-intensiva',
  sp_sadt: 'SP/SADT',
  whatsapp: 'WhatsApp',
  xades: 'XAdES',
};

const SIGLAS = new Set(
  (
    'a1 a3 a4 aih ansi apac astm bpa caps cep cfop ciha cnes cnpj cns cofins cpf dicom fhir figo hsm ibge inss iso iss n95 opme pis raas rh rn sadt sms sus ' +
    'ted tiss tnm tuss uf uti'
  ).split(' '),
);

/** Palavras acentuadas que as terminações de `acentuar` não cobrem. */
const ACENTUADAS = new Map(
  (
    'acréscimo aerossóis água alérgica alimentícia análise anestésica anestésico antineoplásico antropométrico ' +
    'área automático auxílio bactéria balcão bariátrica básica berço biológica biológico característica caráter ' +
    'cirúrgica cirúrgico clínica clínico cobrança código cônjuge contábil contêiner contínua contínuo convênio ' +
    'crédito criança critério crítica crítico débito décimo denúncia depósito diabético diagnóstico dialítico ' +
    'diária dióxido domínio elétrica eletrônica eletrônico empréstimo espontânea estádio estatística etária ' +
    'exercício família farmácia férias física físico fórmula gás gotículas gráfica gráfico gravíssima ' +
    'hematológica ícone imóvel imunológica incluído índice início intercâmbio intermediária íris jurídica láctea ' +
    'lâmina lançado lançamento legítimo líquida líquido mãe máquina máximo mecânica média médica médico médio mês ' +
    'metástase método mudança múltipla neurológica nitrogênio número óbito obrigatória obstétrica obstétrico ' +
    'odontológica odontológico operatória orçamentária orçamento órgão óxido oxigênio patológica patrimônio ' +
    'pediátrica pediátrico periódico período polícia política poupança previdenciária princípio prognóstico ' +
    'própria próprio prótese psiquiátrica pública público químico rápido respiratória saída saúde segurança ' +
    'semicrítica semilíquida serviço síndrome sócio súmula superfície técnica técnico temporária terapêutica ' +
    'alérgeno anatômico anônimo após bibliográfica contém espécie históricos horária reforço único várias automática balanço biométrica cálculo catálogo compõe concessionária ' +
    'confiança crachá crônico diálise doença econômica empregatício endereço extensões força gênero ' +
    'geográfica hídrico histórico intérprete lança licença mantém máscara máxima máximas mídia mínima mínimo ' +
    'mnemônico módulo móvel múltiplos município oftalmológico parâmetro parâmetros pendências pré prévia ' +
    'primária proteína química raça retém rótulo sábado símbolo sinônimo sintético sítio sódio sólido ' +
    'semissólido terça vínculo ' +
    'título trânsito úlcera única útil vácuo vírus'
  )
    .split(' ')
    .map((p) => [semAcento(p), p]),
);

function semAcento(p: string): string {
  return p.normalize('NFD').replace(/[̀-ͯ]/g, '');
}

function acentuar(p: string): string {
  if (SIGLAS.has(p)) return p.toUpperCase();
  const exata = ACENTUADAS.get(p);
  if (exata) return exata;
  if (p === 'ao') return p;
  return p
    .replace(/cao$/, 'ção')
    .replace(/coes$/, 'ções')
    .replace(/ao$/, 'ão')
    .replace(/encia$/, 'ência')
    .replace(/ancia$/, 'ância')
    .replace(/orio$/, 'ório')
    .replace(/ario$/, 'ário')
    .replace(/avel$/, 'ável')
    .replace(/ivel$/, 'ível');
}

/** Rótulo do valor gravado: `nao_critica` → "Não crítica". Código sem letra minúscula (A, 01, +) fica como está. */
export function rotuloDoValor(valor: string): string {
  if (!/^[a-z]/.test(valor)) return valor;
  const pronto = EXPRESSOES[valor];
  if (pronto) return pronto;
  const t = valor
    .replace(/^(pre|pos)_/, (_m, x: string) => (x === 'pre' ? 'pré-' : 'pós-'))
    .split('_')
    .map((p) => (/^pr[ée]-|^p[óo]s-/.test(p) ? p.slice(0, 4) + acentuar(p.slice(4)) : acentuar(p)))
    .join(' ');
  return t.charAt(0).toUpperCase() + t.slice(1);
}

export const valoresAceitos = (valores: readonly string[]): ValorAceito[] =>
  valores.map((valor) => ({ valor, rotulo: rotuloDoValor(valor) }));
