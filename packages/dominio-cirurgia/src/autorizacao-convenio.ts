// F7 (04-CC linha 102): autorização prévia da cirurgia eletiva junto à operadora, por etapas, e a trava da confirmação.
// Padrão TISS/ANS: a cirurgia eletiva de convênio só é confirmada (e só entra no bloco) com a guia autorizada e a
// senha da operadora; a urgência e a emergência seguem sem senha, com a exceção registrada (justificativa) e a
// comunicação à operadora depois. Regras puras, sem banco: a gravação reconfere sob a transação.

/** Etapas da autorização vistas pelo agendamento cirúrgico (derivadas da guia ligada; nada é gravado em duplicidade). */
export const ETAPAS_AUTORIZACAO_CIRURGIA = [
  'sem_guia',
  'guia_em_preparo',
  'pronta_envio',
  'aguardando_operadora',
  'pendente_documentacao',
  'autorizada',
  'autorizada_parcial',
  'negada',
  'nao_exigida',
  'cobertura_nao_informada',
] as const;
export type EtapaAutorizacaoCirurgia = (typeof ETAPAS_AUTORIZACAO_CIRURGIA)[number];

/** A guia de solicitação ligada ao agendamento: a situação do pedido à operadora e a senha da última resposta. */
export interface GuiaDaCirurgia {
  situacao: string;
  senha: string | null;
}

export interface SituacaoAutorizacaoCirurgia {
  /** Nula só no agendamento migrado sem o convênio na origem (decisão 72): a cobertura não foi informada, e nada
   * pode presumir que a autorização é dispensada. */
  tipoCobertura: 'convenio' | 'particular' | 'sus' | string | null;
  /** Natureza do caráter da cirurgia (eletiva, urgencia, emergencia, acidente, outro). */
  natureza: string;
  /** Senha já gravada no agendamento (digitada ou trazida pela resposta da operadora). */
  senha: string | null;
  /** A guia ligada mais recente não cancelada (ou null). */
  guia: GuiaDaCirurgia | null;
  /** A exceção de urgência já registrada no agendamento (justificativa para a comunicação posterior). */
  posteriorRegistrado?: boolean;
  /**
   * A conferência da autorização parcial já registrada no agendamento: alguém conferiu que a cirurgia segue só com os
   * procedimentos que a operadora autorizou (ou que a complementação foi pedida) e assinou a justificativa.
   */
  parcialConferida?: boolean;
}

/** A operadora autorizou só parte da guia ligada (há senha, mas nem todo procedimento pedido foi autorizado). */
export function autorizacaoParcial(s: Pick<SituacaoAutorizacaoCirurgia, 'tipoCobertura' | 'guia'>): boolean {
  return (
    s.tipoCobertura === 'convenio' && s.guia?.situacao === 'autorizada_parcial' && preenchido(s.guia.senha)
  );
}

/**
 * Registrar a conferência da autorização parcial: só na cirurgia de convênio cuja guia vigente foi autorizada em parte,
 * ainda não conferida, com justificativa de 10 a 500 letras (o que segue autorizado e o que foi retirado ou complementado).
 */
export function conferirConferenciaParcial(
  s: SituacaoAutorizacaoCirurgia,
  justificativa: string,
): { campo: string; mensagem: string }[] {
  const p: { campo: string; mensagem: string }[] = [];
  if (!autorizacaoParcial(s))
    p.push({ campo: 'agendamento', mensagem: 'A guia da cirurgia não foi autorizada em parte.' });
  else if (s.parcialConferida)
    p.push({ campo: 'agendamento', mensagem: 'A conferência da autorização parcial já está registrada.' });
  const j = justificativa.trim().length;
  if (j < 10 || j > 500)
    p.push({
      campo: 'justificativa',
      mensagem:
        'Descreva a conferência: o que a operadora autorizou e o que muda na cirurgia (10 a 500 letras).',
    });
  return p;
}

/**
 * Registrar a exceção de urgência (cirurgia sem senha, guia comunicada depois): só para caráter de urgência,
 * emergência ou acidente, na cirurgia de convênio ainda sem senha, com justificativa de 10 a 500 letras.
 */
export function conferirExcecaoUrgencia(
  s: SituacaoAutorizacaoCirurgia,
  justificativa: string,
): { campo: string; mensagem: string }[] {
  const p: { campo: string; mensagem: string }[] = [];
  if (!s.tipoCobertura)
    p.push({
      campo: 'agendamento',
      mensagem: 'Informe a cobertura da cirurgia (convênio, particular ou SUS) antes.',
    });
  else if (s.tipoCobertura !== 'convenio')
    p.push({ campo: 'agendamento', mensagem: 'Só a cirurgia de convênio pede autorização à operadora.' });
  else if (senhaDaCirurgia(s) !== null)
    p.push({ campo: 'agendamento', mensagem: 'A cirurgia já tem a senha da operadora.' });
  if (!naturezaDeUrgencia(s.natureza))
    p.push({
      campo: 'agendamento',
      mensagem: 'A exceção vale só para urgência, emergência ou acidente; a eletiva aguarda a senha.',
    });
  const j = justificativa.trim().length;
  if (j < 10 || j > 500)
    p.push({ campo: 'justificativa', mensagem: 'Justifique a urgência (10 a 500 letras).' });
  return p;
}

/** A natureza que dispensa a senha antes do ato (comunicação posterior à operadora). */
export function naturezaDeUrgencia(natureza: string): boolean {
  return natureza === 'urgencia' || natureza === 'emergencia' || natureza === 'acidente';
}

/** A senha que vale para o agendamento: a gravada nele ou a da guia autorizada ligada. */
export function senhaDaCirurgia(s: Pick<SituacaoAutorizacaoCirurgia, 'senha' | 'guia'>): string | null {
  if (preenchido(s.senha)) return s.senha.trim();
  if (s.guia && s.guia.situacao.startsWith('autorizada') && preenchido(s.guia.senha))
    return s.guia.senha.trim();
  return null;
}

function preenchido(s: string | null | undefined): s is string {
  return !!s && s.trim().length > 0;
}

/** A etapa em que a autorização da cirurgia está, para a agenda e a tela da autorização. */
export function etapaAutorizacaoCirurgia(s: SituacaoAutorizacaoCirurgia): EtapaAutorizacaoCirurgia {
  if (!s.tipoCobertura) return 'cobertura_nao_informada';
  if (s.tipoCobertura !== 'convenio') return 'nao_exigida';
  // A guia autorizada em parte vem antes da senha do agendamento: a senha da resposta parcial também vai a ele, e a
  // etapa não pode parecer autorização total.
  if (autorizacaoParcial(s)) return 'autorizada_parcial';
  if (preenchido(s.senha)) return 'autorizada';
  const g = s.guia;
  if (!g) return 'sem_guia';
  switch (g.situacao) {
    case 'rascunho':
      return 'guia_em_preparo';
    case 'pronta_envio':
      return 'pronta_envio';
    case 'enviada':
    case 'em_analise':
      return 'aguardando_operadora';
    case 'aguardando_documentacao':
    case 'erro_envio':
      return 'pendente_documentacao';
    case 'autorizada':
      return preenchido(g.senha) ? 'autorizada' : 'aguardando_operadora';
    case 'autorizada_parcial':
      return preenchido(g.senha) ? 'autorizada_parcial' : 'aguardando_operadora';
    case 'negada':
      return 'negada';
    default:
      return 'sem_guia';
  }
}

/** Situações do agendamento que exigem a senha na cirurgia eletiva de convênio: confirmada e dentro do bloco. */
export const SITUACOES_QUE_EXIGEM_SENHA = ['confirmado', 'no_bloco', 'em_andamento'] as const;

export type ConferenciaConfirmacao =
  | { ok: true; comunicarDepois: boolean }
  | {
      ok: false;
      codigo: 'autorizacao-pendente' | 'autorizacao-parcial' | 'justificativa-urgencia';
      mensagem: string;
    };

const TEXTO_ETAPA: Record<EtapaAutorizacaoCirurgia, string> = {
  sem_guia: 'não há guia de solicitação ligada à cirurgia',
  guia_em_preparo: 'a guia de solicitação está em preparo',
  pronta_envio: 'a guia está pronta, mas ainda não foi levada à operadora',
  aguardando_operadora: 'a guia aguarda a resposta da operadora',
  pendente_documentacao: 'a operadora pediu documentação ou o envio falhou',
  autorizada: 'autorizada',
  autorizada_parcial: 'autorizada em parte',
  negada: 'a operadora negou a guia',
  nao_exigida: 'não exigida',
  cobertura_nao_informada: 'a cobertura da cirurgia não foi informada',
};

/**
 * Pode a cirurgia ir à situação `nova`? A eletiva de convênio sem senha é recusada com a etapa em que está; a urgência
 * sem senha passa com a justificativa registrada (mínimo de 10 letras) e fica marcada para comunicar à operadora.
 */
export function conferirConfirmacaoCirurgia(
  s: SituacaoAutorizacaoCirurgia,
  nova: string,
  justificativa: string | null,
): ConferenciaConfirmacao {
  if (!(SITUACOES_QUE_EXIGEM_SENHA as readonly string[]).includes(nova))
    return { ok: true, comunicarDepois: false };
  if (!s.tipoCobertura)
    return {
      ok: false,
      codigo: 'autorizacao-pendente',
      mensagem:
        'A cobertura da cirurgia não foi informada (agendamento migrado): informe convênio, particular ou SUS antes de confirmar.',
    };
  if (s.tipoCobertura !== 'convenio') return { ok: true, comunicarDepois: false };
  // Autorizada em parte: a senha existe, mas a cirurgia só segue com a conferência registrada (o que foi autorizado e
  // o que foi retirado ou complementado), na eletiva e na urgência.
  if (autorizacaoParcial(s)) {
    if (s.parcialConferida) return { ok: true, comunicarDepois: false };
    return {
      ok: false,
      codigo: 'autorizacao-parcial',
      mensagem:
        'A operadora autorizou só parte da guia: registre a conferência da autorização parcial no painel da autorização antes de confirmar.',
    };
  }
  if (senhaDaCirurgia(s) !== null) return { ok: true, comunicarDepois: false };
  if (naturezaDeUrgencia(s.natureza)) {
    if (s.posteriorRegistrado) return { ok: true, comunicarDepois: false };
    if ((justificativa ?? '').trim().length < 10)
      return {
        ok: false,
        codigo: 'justificativa-urgencia',
        mensagem:
          'Cirurgia de urgência sem senha da operadora: registre a justificativa (mínimo de 10 letras); a guia é comunicada depois.',
      };
    return { ok: true, comunicarDepois: true };
  }
  return {
    ok: false,
    codigo: 'autorizacao-pendente',
    mensagem: `Cirurgia eletiva de convênio só é confirmada com a senha da operadora: ${TEXTO_ETAPA[etapaAutorizacaoCirurgia(s)]}.`,
  };
}
