<script setup lang="ts">
// Pendências de cadastro da migração (`/cadastros/pacientes/pendencias-migracao`): a lista paginada no servidor dos
// pacientes que a carga apontou (CNS inválido primeiro), com o filtro por regra e o atalho para a ficha. Corrigido o
// cadastro, a pendência sai da lista na próxima leitura (a API confere o próprio cadastro). Quem tem
// cadastro.pendenciaMigracao.tratar marca "não se aplica" com motivo obrigatório (diálogo); a lista é relida.
import {
  type PaginaPendenciasCadastro,
  REGRAS_PENDENCIA_CADASTRO,
  type RegraPendenciaCadastro,
} from '@sgh/contratos';
import { SanteSelecao } from '@sgh/ui';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import MensagemErro from '../../../casca/MensagemErro.vue';
import { pode } from '../../../casca/sessao/pode.js';
import { lerPendenciasMigracao, marcarNaoSeAplica } from '../api-pendencias-migracao.js';

const { t } = useI18n();
const TAMANHO = 50;
const regra = ref<RegraPendenciaCadastro>('cns_invalido');
const regraTexto = computed({
  get: () => regra.value,
  set: (v: string) => {
    if ((REGRAS_PENDENCIA_CADASTRO as readonly string[]).includes(v))
      regra.value = v as RegraPendenciaCadastro;
  },
});
const opcoesRegra = computed(() =>
  REGRAS_PENDENCIA_CADASTRO.map((r) => ({
    valor: r,
    rotulo: dados.value
      ? `${t(`pendenciasMigracao.regras.${r}`)} (${dados.value.porRegra[r] ?? 0})`
      : t(`pendenciasMigracao.regras.${r}`),
  })),
);
const pagina = ref(1);
const dados = ref<PaginaPendenciasCadastro | null>(null);
const erro = ref<unknown>(null);
const paginas = computed(() => Math.max(1, Math.ceil((dados.value?.total ?? 0) / TAMANHO)));
const quando = (v: string | null) => (v ? v.slice(0, 10).split('-').reverse().join('/') : '');

// Pedido em voo: só a resposta do último vale (trocas seguidas de regra ou de página não mostram a lista velha).
let pedido = 0;
async function carregar(): Promise<void> {
  const meu = ++pedido;
  erro.value = null;
  try {
    const r = await lerPendenciasMigracao(regra.value, pagina.value, TAMANHO);
    if (meu !== pedido) return;
    // Depois de tratar a última da página, ela pode ficar além do fim: volta para a última página que existe.
    const ultima = Math.max(1, Math.ceil(r.total / TAMANHO));
    if (r.itens.length === 0 && pagina.value > ultima) {
      pagina.value = ultima;
      return;
    }
    dados.value = r;
  } catch (e) {
    if (meu === pedido) erro.value = e;
  }
}
const podeTratar = computed(() => pode('cadastro.pendenciaMigracao.tratar'));
const marcando = ref<{ id: number; nome: string } | null>(null);
const motivo = ref('');
const motivoInvalido = ref(false);
const gravando = ref(false);

function abrirNaoSeAplica(id: number, nome: string): void {
  marcando.value = { id, nome };
  motivo.value = '';
  motivoInvalido.value = false;
}

async function confirmarNaoSeAplica(): Promise<void> {
  if (!marcando.value) return;
  if (motivo.value.trim().length < 3) {
    motivoInvalido.value = true;
    return;
  }
  gravando.value = true;
  erro.value = null;
  try {
    await marcarNaoSeAplica(marcando.value.id, motivo.value.trim());
    marcando.value = null;
    await carregar();
  } catch (e) {
    erro.value = e;
  } finally {
    gravando.value = false;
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
    <SanteSelecao
      v-model="regraTexto"
      :rotulo="t('pendenciasMigracao.regra')"
      :opcoes="opcoesRegra"
      data-testid="pendencias-regra"
    />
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
          <tr v-for="p in dados.itens" :key="p.id" data-testid="pendencia-linha">
            <td>{{ p.nome }}</td>
            <td>{{ p.prontuario ?? '' }}</td>
            <td>{{ quando(p.apontadaEm) }}</td>
            <td>
              <RouterLink :to="`/cadastros/pacientes/${p.pacienteId}`" data-testid="pendencia-corrigir">
                {{ t('pendenciasMigracao.corrigir') }}
              </RouterLink>
              <button
                v-if="podeTratar"
                type="button"
                data-testid="pendencia-nao-se-aplica"
                @click="abrirNaoSeAplica(p.id, p.nome)"
              >
                {{ t('pendenciasMigracao.naoSeAplica') }}
              </button>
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
    <form
      v-if="marcando"
      class="formulario"
      role="dialog"
      aria-labelledby="pm-nao-se-aplica-titulo"
      data-testid="pendencia-nao-se-aplica-dialogo"
      @submit.prevent="confirmarNaoSeAplica"
    >
      <h2 id="pm-nao-se-aplica-titulo">
        {{ t('pendenciasMigracao.naoSeAplicaTitulo', { nome: marcando.nome }) }}
      </h2>
      <p>{{ t('pendenciasMigracao.naoSeAplicaExplicacao') }}</p>
      <label>
        {{ t('pendenciasMigracao.motivo') }}
        <textarea
          v-model="motivo"
          maxlength="500"
          :aria-invalid="motivoInvalido"
          data-testid="pendencia-motivo"
        ></textarea>
      </label>
      <p v-if="motivoInvalido" role="alert" data-testid="pendencia-motivo-erro">
        {{ t('pendenciasMigracao.motivoObrigatorio') }}
      </p>
      <div class="filtros">
        <button type="submit" :disabled="gravando" data-testid="pendencia-confirmar">
          {{ t('pendenciasMigracao.confirmar') }}
        </button>
        <button type="button" data-testid="pendencia-cancelar" @click="marcando = null">
          {{ t('pendenciasMigracao.cancelar') }}
        </button>
      </div>
    </form>
  </section>
</template>
