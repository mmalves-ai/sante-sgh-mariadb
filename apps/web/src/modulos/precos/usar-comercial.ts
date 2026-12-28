// Partes comuns das telas de cadastro comercial: textos locais, listas de opções e a gravação com a mensagem ou o erro.
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { dataBr } from '../cadastro/formato.js';
import { gravarComercial } from './api-comercial.js';
import { mensagensComercial } from './i18n-comercial.js';

export function usarComercial(reler: () => Promise<unknown>) {
  const { t } = useI18n({
    useScope: 'local',
    inheritLocale: true,
    messages: { 'pt-BR': { comercial: mensagensComercial } },
  });
  const tc = (k: string, p: Record<string, unknown> = {}) => t(`comercial.${k}`, p);
  const erro = ref<unknown>(null);
  const mensagem = ref<string | null>(null);
  const ocupado = ref(false);
  /** Grava, avisa e relê; no erro, guarda-o para a tela e devolve null (no conflito, relê a versão atual). */
  async function gravar(
    metodo: 'POST' | 'PUT',
    caminho: string,
    corpo: Record<string, unknown>,
  ): Promise<number | null> {
    erro.value = null;
    mensagem.value = null;
    ocupado.value = true;
    try {
      const { id } = await gravarComercial(metodo, caminho, corpo);
      mensagem.value = tc('gravado');
      await reler();
      return id;
    } catch (e) {
      erro.value = e;
      if ((e as { status?: number }).status === 409) await reler().catch(() => undefined);
      return null;
    } finally {
      ocupado.value = false;
    }
  }
  const opcoes = (chave: string, valores: readonly string[]) =>
    valores.map((v) => ({ valor: v, rotulo: tc(`${chave}.${v}`) }));
  const periodo = (inicio: string, fim: string | null) =>
    `${dataBr(inicio)} a ${fim ? dataBr(fim) : tc('semFim')}`;
  return { tc, erro, mensagem, ocupado, gravar, opcoes, periodo };
}
