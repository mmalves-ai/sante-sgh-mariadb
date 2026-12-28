// Avisos que a abertura do atendimento e a internação devolvem junto com o registro feito: a entrada nunca espera o
// cadastro, então o que ficou por resolver (conta não aberta, menor sem responsável, profissional fora do convênio)
// precisa aparecer para quem está no balcão.
const CAMPOS = ['alertaContaMotivo', 'alertaRepresentacaoMotivo', 'alertaMotivo'] as const;

export function avisosDaEntrada(resultado: Readonly<Record<string, unknown>>): string[] {
  const avisos: string[] = [];
  for (const c of CAMPOS) {
    const m = resultado[c];
    if (typeof m !== 'string' || !m.trim()) continue;
    avisos.push(
      c === 'alertaContaMotivo'
        ? `A conta do paciente não foi aberta. ${m.trim()} Avise o faturamento.`
        : m.trim(),
    );
  }
  return avisos;
}
