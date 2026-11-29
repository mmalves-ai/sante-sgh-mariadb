<script setup lang="ts">
// Caráter do atendimento da conta (decisão 72): o atendimento migrado sem caráter não monta a guia TISS. Mostra o aviso
// "não informado (migração)" e, para quem lança na conta, o diálogo para escolher o caráter da terminologia TISS e
// confirmar. Informado, o aviso some (a API nunca troca um caráter já gravado). Falha na leitura aparece (não some calada).
import { SanteAlerta, SanteSelecao } from '@sgh/ui';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { pode } from '../../../casca/sessao/pode.js';
import { informarCaraterAtendimento, lerCaraterAtendimento } from '../api-carater-atendimento.js';
import ErroFaturamento from './ErroFaturamento.vue';

const props = defineProps<{ contaId: number }>();
const { t } = useI18n();
const qc = useQueryClient();
const chave = computed(() => ['faturamento', 'conta', props.contaId, 'carater-atendimento']);
const q = useQuery({ queryKey: chave, queryFn: () => lerCaraterAtendimento(props.contaId) });
const podeInformar = computed(() => pode('faturamento.item.lancar'));
const aberto = ref(false);
const codigo = ref('');
const invalido = ref(false);
const gravando = ref(false);
const erro = ref<unknown>(null);
const informado = ref(false);
const opcoes = computed(() => [
  { valor: '', rotulo: t('caraterAtendimento.escolha') },
  ...(q.data.value?.opcoes ?? []).map((o) => ({ valor: o.codigo, rotulo: `${o.codigo} - ${o.descricao}` })),
]);

function abrir(): void {
  codigo.value = '';
  invalido.value = false;
  erro.value = null;
  aberto.value = true;
}

async function confirmar(): Promise<void> {
  invalido.value = !codigo.value;
  if (invalido.value) return;
  gravando.value = true;
  erro.value = null;
  try {
    await informarCaraterAtendimento(props.contaId, codigo.value);
    aberto.value = false;
    informado.value = true;
    await qc.invalidateQueries({ queryKey: ['faturamento'] });
  } catch (e) {
    erro.value = e;
  } finally {
    gravando.value = false;
  }
}
</script>

<template>
  <div v-if="q.data.value && !q.data.value.carater" class="carater-conta" data-testid="cta-carater-aviso">
    <SanteAlerta variante="aviso" :texto="t('caraterAtendimento.aviso')" />
    <p>{{ t('caraterAtendimento.explicacao') }}</p>
    <div v-if="podeInformar && !aberto">
      <button type="button" data-testid="cta-carater-informar" @click="abrir">
        {{ t('caraterAtendimento.informar') }}
      </button>
    </div>
    <form
      v-if="aberto"
      class="formulario"
      role="dialog"
      aria-labelledby="cta-carater-titulo"
      data-testid="cta-carater-dialogo"
      @submit.prevent="confirmar"
    >
      <h2 id="cta-carater-titulo">{{ t('caraterAtendimento.titulo') }}</h2>
      <p>{{ t('caraterAtendimento.explicacaoDialogo') }}</p>
      <SanteSelecao
        v-model="codigo"
        :rotulo="t('caraterAtendimento.carater')"
        :opcoes="opcoes"
        obrigatorio
        data-testid="cta-carater-escolha"
      />
      <p v-if="invalido" role="alert" data-testid="cta-carater-erro">
        {{ t('caraterAtendimento.obrigatorio') }}
      </p>
      <ErroFaturamento v-if="erro" :erro="erro" />
      <div class="filtros">
        <button type="submit" :disabled="gravando" data-testid="cta-carater-confirmar">
          {{ t('caraterAtendimento.confirmar') }}
        </button>
        <button type="button" data-testid="cta-carater-cancelar" @click="aberto = false">
          {{ t('caraterAtendimento.cancelar') }}
        </button>
      </div>
    </form>
  </div>
  <ErroFaturamento v-else-if="q.isError.value" :erro="q.error.value" data-testid="cta-carater-falha" />
  <p v-else-if="informado" role="status" data-testid="cta-carater-informado">
    {{ t('caraterAtendimento.informado') }}
  </p>
</template>

<style scoped>
.carater-conta {
  display: flex;
  flex-direction: column;
  gap: var(--sgh-espaco-1);
}
.carater-conta p {
  margin: 0;
}
</style>
