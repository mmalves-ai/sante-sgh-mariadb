<script setup lang="ts">
// Pendências de cadastro da migração (`/cadastros/pacientes/pendencias-migracao`): a lista paginada no servidor dos
// pacientes que a carga apontou (CNS inválido primeiro), com o filtro por regra e o atalho para a ficha. Corrigido o
// cadastro, a pendência sai da lista na próxima leitura (a API confere o próprio cadastro).
import {
  type PaginaPendenciasCadastro,
  REGRAS_PENDENCIA_CADASTRO,
  type RegraPendenciaCadastro,
} from '@sgh/contratos';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import MensagemErro from '../../../casca/MensagemErro.vue';
import { lerPendenciasMigracao } from '../api-pendencias-migracao.js';

const { t } = useI18n();
const TAMANHO = 50;
const regra = ref<RegraPendenciaCadastro>('cns_invalido');
const pagina = ref(1);
const dados = ref<PaginaPendenciasCadastro | null>(null);
const erro = ref<unknown>(null);
const paginas = computed(() => Math.max(1, Math.ceil((dados.value?.total ?? 0) / TAMANHO)));
const quando = (v: string | null) => (v ? v.slice(0, 10).split('-').reverse().join('/') : '');

async function carregar(): Promise<void> {
  erro.value = null;
  try {
    dados.value = await lerPendenciasMigracao(regra.value, pagina.value, TAMANHO);
  } catch (e) {
    erro.value = e;
  }
}
watch(regra, () => {
  pagina.value = 1;
});
watch([regra, pagina], carregar, { immediate: true });
</script>

<template>
  <section class="tela" data-testid="tela-pendencias-migracao">
    <h1>{{ t('pendenciasMigracao.titulo') }}</h1>
    <p>{{ t('pendenciasMigracao.explicacao') }}</p>
    <MensagemErro v-if="erro" :erro="erro" />
    <label>
      {{ t('pendenciasMigracao.regra') }}
      <select v-model="regra" data-testid="pendencias-regra">
        <option v-for="r in REGRAS_PENDENCIA_CADASTRO" :key="r" :value="r">
          {{ t(`pendenciasMigracao.regras.${r}`) }}
          <template v-if="dados">({{ dados.porRegra[r] ?? 0 }})</template>
        </option>
      </select>
    </label>
    <template v-if="dados">
      <p data-testid="pendencias-total">{{ t('pendenciasMigracao.total', { n: dados.total }) }}</p>
      <p v-if="dados.itens.length === 0" data-testid="pendencias-vazia">
        {{ t('pendenciasMigracao.nenhuma') }}
      </p>
      <table v-else data-testid="pendencias-lista">
        <thead>
          <tr>
            <th scope="col">{{ t('pendenciasMigracao.paciente') }}</th>
            <th scope="col">{{ t('pendenciasMigracao.prontuario') }}</th>
            <th scope="col">{{ t('pendenciasMigracao.apontadaEm') }}</th>
            <th scope="col">
              <span class="sr-only">{{ t('pendenciasMigracao.corrigir') }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in dados.itens" :key="p.pacienteId" data-testid="pendencia-linha">
            <td>{{ p.nome }}</td>
            <td>{{ p.prontuario ?? '' }}</td>
            <td>{{ quando(p.apontadaEm) }}</td>
            <td>
              <RouterLink :to="`/cadastros/pacientes/${p.pacienteId}`" data-testid="pendencia-corrigir">
                {{ t('pendenciasMigracao.corrigir') }}
              </RouterLink>
            </td>
          </tr>
        </tbody>
      </table>
      <nav v-if="paginas > 1" class="paginacao">
        <button type="button" :disabled="pagina <= 1" data-testid="pendencias-anterior" @click="pagina -= 1">
          {{ t('pendenciasMigracao.anterior') }}
        </button>
        <span>{{ t('pendenciasMigracao.pagina', { p: pagina, t: paginas }) }}</span>
        <button
          type="button"
          :disabled="pagina >= paginas"
          data-testid="pendencias-proxima"
          @click="pagina += 1"
        >
          {{ t('pendenciasMigracao.proxima') }}
        </button>
      </nav>
    </template>
  </section>
</template>
