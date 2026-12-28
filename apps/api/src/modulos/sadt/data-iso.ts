// A data AAAA-MM-DD que existe no calendário: 29/02 de ano comum é recusada como dado inválido (400) na entrada, em vez
// de chegar ao banco e voltar como erro inesperado (500).
import { z } from 'zod';

export const dataIsoReal = z
  .string()
  .regex(/^\d{4}-\d{2}-\d{2}$/)
  .refine((d) => {
    const x = new Date(`${d}T00:00:00Z`);
    return !Number.isNaN(x.getTime()) && x.toISOString().slice(0, 10) === d;
  }, 'Data inválida.');
