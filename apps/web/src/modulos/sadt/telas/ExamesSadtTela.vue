<script setup lang="ts">
// Lançamento e solicitação de exames (ficha do M26, seção 7): `/sadt/exames`. Os pedidos do prontuário a receber e os
// exames do dia por setor (e os dos setores sem tela própria, em "Outros setores"), com as contagens por situação; receber os selecionados no setor do pedido (o exame pelo id e
// pela versão lida); o exame com laudo (imagem, gráfico, endoscopia) ganha "Registrar a realização", que o leva à fila
// do laudo depois de confirmados o paciente e o exame. O lançamento direto no setor foi aposentado: o exame lançado no setor é um pedido em `/sadt/pedido`, que grava
// pelo serviço do pedido com a restrição clínica do exame (05-SADT linha 5), os limites e a cobrança na conta.
import { SanteBotao, SanteDialogo, SanteSelecao } from '@sgh/ui';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, ref } from 'vue';
import { RouterLink } from 'vue-router';
import { useI18n } from 'vue-i18n';
import { listarExamesSadt, novaChave, realizarExames, receberPedidos } from '../api-sadt.js';
import AvisoSadt from '../componentes/AvisoSadt.vue';
import ErroSadt from '../componentes/ErroSadt.vue';
import PacienteSadt from '../componentes/PacienteSadt.vue';
import { pode as podePermissao } from '../../../casca/sessao/pode.js';
import { hojeLocal, quando, usarSadt } from '../usar-sadt.js';

const { t } = useI18n();
const cliente = useQueryClient();
const setor = ref('laboratorio');
const data = ref(hojeLocal());
const situacao = ref('todos');
const termo = ref('');
const buscado = ref('');
// "Outros setores" é só da lista: o apoio e o estado da gravação são por setor do diagnóstico.
const { pode, motivoSetor } = usarSadt(computed(() => (setor.value === 'outros' ? '' : setor.value)));
const lista = useQuery({
  queryKey: computed(() => ['sadt', 'exames', setor.value, data.value, situacao.value, buscado.value]),
  queryFn: () =>
    listarExamesSadt({
      setor: setor.value,
      data: data.value,
      situacao: situacao.value,
      termo: buscado.value || null,
    }),
});
const setores = computed(() =>
  (['laboratorio', 'imagem', 'metodosGraficos', 'endoscopia', 'outros'] as const).map((s) => ({
    valor: s,
    rotulo: t(`sadt.setores.${s}`),
  })),
);
const situacoes = computed(() =>
  (['todos', 'aReceber', 'recebidos', 'aDigitar', 'aLiberar', 'liberados', 'aEmitir'] as const).map((s) => ({
    valor: s,
    rotulo: t(`sadt.situacoes.${s}`),
  })),
);
const selecionados = ref<number[]>([]);
const podeReceber = computed(() => pode(setor.value, 'sadt.receberSolicitacao'));
/** O lançamento no setor é o pedido de exames (`/sadt/pedido`): o atalho aparece para quem abre o pedido. */
const podeLancar = podePermissao('sadt.requisicao.criar');
/** A API diz, pelo tipo do setor, se o exame aceita a realização (o laboratório segue pela coleta e pelo resultado). */
const podeRealizar = podePermissao('sadt.lancamento.lancar');
type Exame = Awaited<ReturnType<typeof listarExamesSadt>>['itens'][number];
const aRealizar = (e: Exame) =>
  podeRealizar &&
  e.admiteRealizacao === true &&
  !e.realizadoEm &&
  ['solicitado', 'coletado', 'recebido', 'emAnalise', 'digitado'].includes(e.estado);
const avisos = ref<readonly string[]>([]);
const ocupado = ref(false);
const erro = ref<unknown>(null);
const mensagem = ref<string | null>(null);

function alternar(id: number) {
  selecionados.value = selecionados.value.includes(id)
    ? selecionados.value.filter((x) => x !== id)
    : [...selecionados.value, id];
}

const receber = () =>
  gravar(() => {
    const itens = (lista.data.value?.itens ?? []).filter((x) => selecionados.value.includes(x.id));
    return receberPedidos(
      // Contrato novo: o exame pelo id e pela versão lida; o setor executante é o do pedido.
      { exames: itens.map((x) => ({ id: x.id, versao: x.versao })) },
      novaChave('receber'),
    );
  });
const aConfirmar = ref<Exame | null>(null);
const confirmando = computed({
  get: () => aConfirmar.value !== null,
  set: (v) => {
    if (!v) aConfirmar.value = null;
  },
});
function confirmarRealizacao(): void {
  const e = aConfirmar.value;
  aConfirmar.value = null;
  if (e) void realizar(e);
}
const realizar = (e: Exame) =>
  gravar(() => realizarExames({ exames: [{ id: e.id, versao: e.versao }] }, novaChave('realizar')));

async function gravar(acao: () => ReturnType<typeof receberPedidos>): Promise<void> {
  erro.value = null;
  mensagem.value = null;
  avisos.value = [];
  ocupado.value = true;
  try {
    const r = await acao();
    mensagem.value = r.mensagem;
    avisos.value = r.avisos;
    selecionados.value = [];
    await cliente.invalidateQueries({ queryKey: ['sadt'] });
  } catch (x) {
    erro.value = x;
  } finally {
    ocupado.value = false;
  }
}
</script>

<template>
  <section class="tela-agenda" aria-labelledby="sadt-exames-titulo" data-testid="tela-sadt-exames">
    <h1 id="sadt-exames-titulo">{{ t('sadt.exames.titulo') }}</h1>
    <p>{{ t('sadt.exames.texto') }}</p>
    <AvisoSadt :motivo="motivoSetor" />
    <div class="filtros">
      <SanteSelecao v-model="setor" :rotulo="t('sadt.setor')" :opcoes="setores" data-testid="sadt-setor" />
      <span class="campo">
        <label for="sadt-data">{{ t('sadt.data') }}</label>
        <input id="sadt-data" v-model="data" type="date" data-testid="sadt-data" />
      </span>
      <SanteSelecao
        v-model="situacao"
        :rotulo="t('sadt.situacao')"
        :opcoes="situacoes"
        data-testid="sadt-situacao"
      />
      <span class="campo">
        <label for="sadt-termo">{{ t('sadt.termo') }}</label>
        <input
          id="sadt-termo"
          v-model="termo"
          type="search"
          data-testid="sadt-termo"
          @keyup.enter="buscado = termo"
        />
      </span>
      <SanteBotao variante="secundario" :rotulo="t('sadt.buscar')" @acionar="buscado = termo" />
    </div>
    <p v-if="setor === 'outros'" class="secundario">{{ t('sadt.exames.outrosTexto') }}</p>
    <ErroSadt v-if="lista.isError.value" :erro="lista.error.value" />
    <p v-else-if="!lista.data.value" role="status">{{ t('sadt.carregando') }}</p>
    <template v-else>
      <p class="secundario" data-testid="sadt-contagens">
        {{
          t('sadt.contagens', {
            aReceber: lista.data.value.contagens['aReceber'] ?? 0,
            aDigitar: lista.data.value.contagens['aDigitar'] ?? 0,
            aLiberar: lista.data.value.contagens['aLiberar'] ?? 0,
            liberados: lista.data.value.contagens['liberados'] ?? 0,
            suspensos: lista.data.value.contagens['suspensos'] ?? 0,
          })
        }}
      </p>
      <p v-if="lista.data.value.cortada" role="status">{{ t('sadt.cortada') }}</p>
      <p v-if="lista.data.value.itens.length === 0">{{ t('sadt.nenhum') }}</p>
      <table v-else class="tabela" data-testid="tabela-sadt-exames">
        <caption>
          {{
            t('sadt.exames.titulo')
          }}
        </caption>
        <thead>
          <tr>
            <th scope="col">
              <span class="sgh-visualmente-oculto">{{ t('sadt.acoes') }}</span>
            </th>
            <th scope="col">{{ t('sadt.paciente') }}</th>
            <th scope="col">{{ t('sadt.exame') }}</th>
            <th scope="col">{{ t('sadt.situacao') }}</th>
            <th scope="col">{{ t('sadt.solicitante') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="e in lista.data.value.itens" :key="e.id" :data-testid="`sadt-exame-${e.id}`">
            <td>
              <input
                v-if="podeReceber && (e.estado === 'solicitado' || e.estado === 'coletado')"
                type="checkbox"
                :checked="selecionados.includes(e.id)"
                :aria-label="t('sadt.exames.selecionar', { exame: e.exame.nome })"
                :data-testid="`sadt-selecionar-${e.id}`"
                @change="alternar(e.id)"
              />
            </td>
            <td><PacienteSadt :paciente="e.paciente" /></td>
            <td>
              {{ e.exame.nome }}
              <strong v-if="e.urgente"> · {{ t('sadt.urgente') }}</strong>
              <span v-if="e.setor === 'outros' && e.setorNome" class="secundario"> · {{ e.setorNome }}</span>
              <span class="secundario">
                · {{ t(`sadt.origens.${e.origem}`) }} · {{ quando(e.pedidoEm) }}</span
              >
            </td>
            <td :data-testid="`sadt-estado-${e.id}`">
              {{ e.estadoRotulo }}<strong v-if="e.critico"> · {{ t('sadt.critico') }}</strong>
              <span v-if="e.realizadoEm" class="secundario">
                · {{ t('sadt.exames.realizadoEm', { quando: quando(e.realizadoEm) }) }}</span
              >
              <SanteBotao
                v-if="aRealizar(e)"
                variante="secundario"
                :rotulo="t('sadt.exames.realizar')"
                :aria-label="t('sadt.exames.realizarDe', { exame: e.exame.nome })"
                :desabilitado="ocupado"
                :data-testid="`sadt-realizar-${e.id}`"
                @acionar="aConfirmar = e"
              />
            </td>
            <td>{{ e.solicitante || '—' }}</td>
          </tr>
        </tbody>
      </table>
      <div v-if="podeReceber" class="painel">
        <p>{{ t('sadt.exames.selecionados', { n: selecionados.length }) }}</p>
        <div class="filtros">
          <SanteBotao
            :rotulo="t('sadt.exames.receber')"
            :desabilitado="ocupado || selecionados.length === 0"
            data-testid="sadt-receber"
            @acionar="receber"
          />
        </div>
      </div>
    </template>

    <section v-if="podeLancar" class="painel" aria-labelledby="sadt-lancar-titulo">
      <h2 id="sadt-lancar-titulo">{{ t('sadt.exames.lancar') }}</h2>
      <p>{{ t('sadt.exames.lancarNoPedido') }}</p>
      <RouterLink :to="{ name: 'sadt.pedido' }" data-testid="sadt-lancar-pedido">{{
        t('sadt.exames.abrirPedido')
      }}</RouterLink>
    </section>
    <p v-if="mensagem" role="status" data-testid="sadt-mensagem">{{ mensagem }}</p>
    <p v-for="a in avisos" :key="a" role="status">{{ a }}</p>
    <ErroSadt v-if="erro" :erro="erro" />

    <SanteDialogo v-model:visivel="confirmando" :titulo="t('sadt.exames.confirmarRealizacao')">
      <div v-if="aConfirmar" data-testid="sadt-confirmar-realizacao">
        <p><PacienteSadt :paciente="aConfirmar.paciente" /></p>
        <p>
          <strong>{{ aConfirmar.exame.nome }}</strong>
        </p>
        <p>{{ t('sadt.exames.confirmarTexto') }}</p>
      </div>
      <template #rodape>
        <SanteBotao
          variante="secundario"
          :rotulo="t('sadt.exames.voltar')"
          data-testid="sadt-realizacao-voltar"
          @acionar="aConfirmar = null"
        />
        <SanteBotao
          :rotulo="t('sadt.exames.confirmar')"
          data-testid="sadt-realizacao-confirmar"
          @acionar="confirmarRealizacao"
        />
      </template>
    </SanteDialogo>
  </section>
</template>

<style src="../../agenda/componentes/estilo-agenda.css"></style>
