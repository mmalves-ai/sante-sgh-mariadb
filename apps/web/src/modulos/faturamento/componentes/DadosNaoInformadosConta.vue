<script setup lang="ts">
// "Dados não informados" da conta (R''-4, G3): a trava 'conta-sem-dado-informado' do fechamento manda aqui. Mostra só
// os campos que faltam (competência e/ou início) e grava pela rota da API, que nunca sobrescreve o que a conta já tem.
import { useQueryClient } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { pode } from '../../../casca/sessao/pode.js';
import { type DadoNaoInformadoConta, informarDadosNaoInformados } from '../api-dado-informado-conta.js';
import ErroFaturamento from './ErroFaturamento.vue';

const props = defineProps<{ contaId: number; faltam: readonly DadoNaoInformadoConta[] }>();
const emit = defineEmits<{ informado: [] }>();
const { t } = useI18n();
const qc = useQueryClient();
const podeInformar = computed(() => pode('faturamento.item.lancar'));
const competencia = ref('');
const inicio = ref('');
const invalido = ref<string | null>(null);
const gravando = ref(false);
const erro = ref<unknown>(null);
const pede = (d: DadoNaoInformadoConta) => props.faltam.includes(d);

async function confirmar(): Promise<void> {
  const comp = pede('competencia') ? competencia.value.trim() || null : null;
  const ini = pede('inicio') ? inicio.value.trim() || null : null;
  invalido.value = null;
  if (comp === null && ini === null) invalido.value = t('dadosNaoInformados.obrigatorio');
  else if (comp !== null && !/^\d{4}-(0[1-9]|1[0-2])$/.test(comp))
    invalido.value = t('dadosNaoInformados.formatoCompetencia');
  if (invalido.value) return;
  gravando.value = true;
  erro.value = null;
  try {
    await informarDadosNaoInformados(props.contaId, { competencia: comp, inicio: ini });
    await qc.invalidateQueries({ queryKey: ['faturamento'] });
    emit('informado');
  } catch (e) {
    erro.value = e;
  } finally {
    gravando.value = false;
  }
}
</script>

<template>
  <form
    class="formulario"
    aria-labelledby="cta-dados-titulo"
    data-testid="cta-dados-nao-informados"
    @submit.prevent="confirmar"
  >
    <h2 id="cta-dados-titulo">{{ t('dadosNaoInformados.titulo') }}</h2>
    <p>{{ t('dadosNaoInformados.aviso') }}</p>
    <label v-if="pede('competencia')">
      {{ t('dadosNaoInformados.competencia') }}
      <input v-model="competencia" type="month" data-testid="cta-dados-competencia" />
    </label>
    <label v-if="pede('inicio')">
      {{ t('dadosNaoInformados.inicio') }}
      <input v-model="inicio" type="datetime-local" data-testid="cta-dados-inicio" />
    </label>
    <p v-if="invalido" role="alert" data-testid="cta-dados-erro">{{ invalido }}</p>
    <ErroFaturamento v-if="erro" :erro="erro" />
    <div v-if="podeInformar" class="filtros">
      <button type="submit" :disabled="gravando" data-testid="cta-dados-informar">
        {{ t('dadosNaoInformados.informar') }}
      </button>
    </div>
  </form>
</template>
