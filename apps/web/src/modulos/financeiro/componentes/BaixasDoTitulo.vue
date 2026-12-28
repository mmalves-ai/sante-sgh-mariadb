<script setup lang="ts">
// Baixas do título (07-FIN): o que já foi pago ou recebido, com o estorno da baixa lançada por engano. No título a
// receber sem recebimento, o cancelamento, que libera a conta do paciente para correção. Sempre com o motivo escrito.
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import ErroFaturamento from '../../faturamento/componentes/ErroFaturamento.vue';
import MensagemFaturamento from '../../faturamento/componentes/MensagemFaturamento.vue';
import { cancelarTituloReceber, estornarBaixa, type LadoDoTitulo, lerBaixas } from '../api-estornos.js';
import { novaChave } from '../api-financeiro.js';
import { data, reais, usarFinanceiro } from '../usar-financeiro.js';

const props = defineProps<{ lado: LadoDoTitulo; titulo: number; cancelavel?: boolean }>();
const emit = defineEmits<{ mudou: []; cancelado: [mensagem: string] }>();
const { t } = useI18n();
const qc = useQueryClient();
const { tem } = usarFinanceiro();
const podeEstornar = computed(() =>
  tem(props.lado === 'pagar' ? 'financeiro.tituloPagar.baixar' : 'financeiro.tituloReceber.baixarManual'),
);
const podeCancelar = computed(
  () => props.lado === 'receber' && props.cancelavel === true && tem('financeiro.tituloReceber.criar'),
);
const baixas = useQuery({
  queryKey: computed(() => ['financeiro', 'baixas', props.lado, props.titulo]),
  queryFn: () => lerBaixas(props.lado, props.titulo),
});
/** O que está para ser desfeito: uma baixa ou, no título a receber, o título inteiro. */
const alvo = ref<{ tipo: 'baixa'; id: number; valor: number } | { tipo: 'titulo' } | null>(null);
const motivo = ref('');
const erro = ref<unknown>(null);
const mensagem = ref<string | null>(null);
const gravando = ref(false);
function escolher(a: typeof alvo.value) {
  alvo.value = a;
  motivo.value = '';
  erro.value = null;
  mensagem.value = null;
}
async function confirmar() {
  const a = alvo.value;
  if (!a) return;
  erro.value = null;
  gravando.value = true;
  try {
    const r =
      a.tipo === 'baixa'
        ? await estornarBaixa(props.lado, a.id, motivo.value, novaChave('estornar-baixa'))
        : await cancelarTituloReceber(props.titulo, motivo.value, novaChave('cancelar-titulo'));
    alvo.value = null;
    mensagem.value = r.mensagem;
    // O título cancelado sai das leituras: quem mostra a tela guarda a mensagem antes de as consultas se refazerem.
    if (a.tipo === 'titulo') emit('cancelado', r.mensagem);
    else emit('mudou');
    await qc.invalidateQueries({ queryKey: ['financeiro'] });
  } catch (e) {
    erro.value = e;
  } finally {
    gravando.value = false;
  }
}
</script>

<template>
  <section :data-testid="`bdt-${lado}`">
    <h2>{{ t(`financeiro.baixa.feitas.${lado}`) }}</h2>
    <ErroFaturamento v-if="baixas.error.value" :erro="baixas.error.value" />
    <table v-else-if="baixas.data.value?.length" class="tabela" data-testid="bdt-lista">
      <thead>
        <tr>
          <th scope="col">{{ t('financeiro.baixa.feitas.data') }}</th>
          <th scope="col">{{ t('financeiro.valor') }}</th>
          <th scope="col">{{ t('financeiro.baixa.feitas.quem') }}</th>
          <th scope="col">{{ t('financeiro.situacao') }}</th>
          <th scope="col">{{ t('financeiro.baixa.feitas.acao') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="b in baixas.data.value" :key="b.id" :data-testid="`bdt-${b.id}`">
          <td>{{ data(b.data) }}</td>
          <td>{{ reais(b.valor) }}</td>
          <td>{{ b.usuario || '—' }}</td>
          <td>
            {{ t(`financeiro.baixa.feitas.situacoes.${b.situacao}`)
            }}<template v-if="b.motivoEstorno">: {{ b.motivoEstorno }}</template>
          </td>
          <td>
            <button
              v-if="b.estornavel && podeEstornar"
              type="button"
              :data-testid="`bdt-estornar-${b.id}`"
              @click="escolher({ tipo: 'baixa', id: b.id, valor: b.valor })"
            >
              {{ t('financeiro.baixa.feitas.estornar') }}
            </button>
          </td>
        </tr>
      </tbody>
    </table>
    <p v-else-if="baixas.data.value">{{ t('financeiro.baixa.feitas.nenhuma') }}</p>
    <button
      v-if="podeCancelar"
      type="button"
      data-testid="bdt-cancelar-titulo"
      @click="escolher({ tipo: 'titulo' })"
    >
      {{ t('financeiro.baixa.feitas.cancelarTitulo') }}
    </button>
    <form v-if="alvo" class="filtros" data-testid="bdt-confirmar" @submit.prevent="confirmar">
      <p>
        {{
          alvo.tipo === 'baixa'
            ? t('financeiro.baixa.feitas.explicaEstorno', { valor: reais(alvo.valor) })
            : t('financeiro.baixa.feitas.explicaCancelamento')
        }}
      </p>
      <span class="campo">
        <label for="bdt-motivo">{{ t('financeiro.motivo') }}</label>
        <input
          id="bdt-motivo"
          v-model="motivo"
          minlength="5"
          maxlength="300"
          required
          data-testid="bdt-motivo"
        />
      </span>
      <button type="submit" :disabled="gravando" data-testid="bdt-gravar">
        {{
          alvo.tipo === 'baixa'
            ? t('financeiro.baixa.feitas.confirmarEstorno')
            : t('financeiro.baixa.feitas.confirmarCancelamento')
        }}
      </button>
      <button type="button" data-testid="bdt-desistir" @click="escolher(null)">
        {{ t('financeiro.baixa.feitas.desistir') }}
      </button>
    </form>
    <ErroFaturamento v-if="erro" :erro="erro" />
    <MensagemFaturamento :texto="mensagem" testid="bdt-mensagem" />
  </section>
</template>
