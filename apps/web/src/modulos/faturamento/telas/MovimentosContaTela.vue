<script setup lang="ts">
import { SanteSelecao } from '@sgh/ui';
// Equipe, kits e transferência da conta (F3.7, 06-FAT linhas 14, 15 e 16): `/faturamento/contas/:id/movimentos`.
// Uma tela só por conta: a lista de itens com a equipe de cada um (editada no lugar, com o valor previsto do ato), o
// kit lançado de uma vez e os itens marcados na lista transferidos para outra conta do paciente. A validação do domínio
// roda enquanto se escolhe; o servidor confere de novo e as recusas aparecem com o texto dele.
import { calcularEquipeItem, validarEquipeItem, type FuncaoEquipe } from '@sgh/dominio-faturamento';
import { useQuery, useQueryClient } from '@tanstack/vue-query';
import { computed, reactive, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import {
  buscarProfissionais,
  gravarEquipe,
  type ItemConta,
  lancarKit,
  lerMovimentos,
  type ParticipantePedido,
  transferirItens,
} from '../api-movimentos.js';
import { pode } from '../../../casca/sessao/pode.js';
import ErroFaturamento from '../componentes/ErroFaturamento.vue';
import KitCadastro from '../componentes/KitCadastro.vue';
import TransferenciaContaPainel from '../componentes/TransferenciaContaPainel.vue';
import { rotuloCodigo } from '../usar-faturamento.js';

const props = defineProps<{ id: string }>();
const { t } = useI18n();
const conta = computed(() => Number(props.id));
const qc = useQueryClient();
const q = useQuery({
  queryKey: ['faturamento', 'movimentos', conta],
  queryFn: () => lerMovimentos(conta.value),
});
const erro = ref<unknown>(null);
const aviso = ref('');
const moeda = (v: number) => v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const chave = () => crypto.randomUUID();
async function rodar(fn: () => Promise<Record<string, unknown>>) {
  erro.value = null;
  aviso.value = '';
  try {
    const r = await fn();
    const semPreco = Number(r['semPreco'] ?? 0);
    aviso.value = semPreco > 0 ? t('movimentosConta.semPreco', { n: semPreco }) : t('movimentosConta.feito');
    await qc.invalidateQueries({ queryKey: ['faturamento', 'movimentos'] });
    return true;
  } catch (e) {
    erro.value = e;
    return false;
  }
}

// ── Equipe do item ──
const FORMAS = ['via_hospital', 'direto_fonte_pagadora', 'paciente', 'sem_cobranca'] as const;
const emEdicao = ref<ItemConta | null>(null);
const equipe = ref<ParticipantePedido[]>([]);
function editarEquipe(i: ItemConta) {
  emEdicao.value = i;
  // Recarrega o que está gravado (grau e percentual inclusive): salvar de novo não volta nada ao padrão em silêncio.
  equipe.value = i.equipe.map((p) => ({
    profissionalId: p.profissionalId,
    funcaoId: p.funcaoId,
    grauId: p.grauId,
    percentual: p.percentual,
    formaPagamento: p.formaPagamento,
  }));
  encontrados.value = i.equipe.map((p) => ({ id: p.profissionalId, nome: p.nome, inscricao: '' }));
}
// Profissional por nome ou número da inscrição no conselho (além dos sugeridos da conta).
const busca = ref('');
const encontrados = ref<{ id: number; nome: string; inscricao: string }[]>([]);
async function buscar() {
  if (busca.value.trim().length < 3) return;
  try {
    const r = await buscarProfissionais(busca.value.trim());
    const ja = new Set(encontrados.value.map((p) => p.id));
    encontrados.value = [...encontrados.value, ...r.filter((p) => !ja.has(p.id))];
    aviso.value = r.length ? '' : t('movimentosConta.nenhumProfissional');
  } catch (e) {
    erro.value = e;
  }
}
const opcoesProfissional = computed(() => {
  const m = new Map<number, string>();
  for (const p of q.data.value?.profissionais ?? []) m.set(p.id, p.nome);
  for (const p of encontrados.value) m.set(p.id, p.inscricao ? `${p.nome} · ${p.inscricao}` : p.nome);
  return [...m].map(([id, nome]) => ({ id, nome }));
});
const funcoesMapa = computed(
  () =>
    new Map<number, FuncaoEquipe>(
      (q.data.value?.funcoes ?? []).map((f) => [
        f.id,
        {
          id: f.id,
          tipo: f.tipo,
          ativo: f.ativo,
          percentual: f.percentual,
          grau: f.grau,
          ordemAuxiliar: f.ordemAuxiliar,
          ordemApresentacao: f.ordemApresentacao,
        },
      ]),
    ),
);
const informados = computed(() =>
  equipe.value
    .filter((p) => p.profissionalId > 0 && p.funcaoId > 0)
    .map((p) => ({
      profissional: p.profissionalId,
      funcao: p.funcaoId,
      grau: p.grauId ?? null,
      percentual: p.percentual ?? null,
      formaPagamento: (p.formaPagamento ?? 'via_hospital') as (typeof FORMAS)[number],
    })),
);
const errosEquipe = computed(() => validarEquipeItem(informados.value, funcoesMapa.value));
const previsto = computed(() =>
  emEdicao.value ? calcularEquipeItem(informados.value, funcoesMapa.value, emEdicao.value.honorario) : [],
);
const previstoDe = (p: ParticipantePedido) =>
  previsto.value.find((x) => x.profissional === p.profissionalId && x.funcao === p.funcaoId)?.valorAto ?? 0;
async function salvarEquipe() {
  const i = emEdicao.value;
  if (!i || Object.keys(errosEquipe.value).length) return;
  if (
    await rodar(() =>
      gravarEquipe(
        i.id,
        equipe.value.filter((p) => p.profissionalId > 0 && p.funcaoId > 0),
        chave(),
      ),
    )
  )
    emEdicao.value = null;
}

// ── Kit ──
const kit = reactive({ id: 0, vezes: 1 });
async function lancar() {
  if (
    kit.id > 0 &&
    kit.vezes > 0 &&
    (await rodar(() => lancarKit(conta.value, kit.id, kit.vezes, chave())))
  ) {
    kit.id = 0;
    kit.vezes = 1;
  }
}

// Cadastro do kit na mesma tela (quem pode editar as regras de cobrança): gravado, já aparece na lista para lançar.
const podeCadastrarKit = computed(() => pode('faturamento.regra.editar'));
async function kitGravado(codigo: string) {
  erro.value = null;
  aviso.value = t('movimentosConta.kitGravado', { codigo });
  await qc.invalidateQueries({ queryKey: ['faturamento', 'movimentos'] });
}

// ── Transferência ──
const marcados = ref<number[]>([]);
// Item sem preço no destino só vai com o aceite e a justificativa (o servidor confere a cobertura de cada item).
const transf = reactive({ destino: 0, motivo: '', aceitar: false, justificativa: '' });
const transferivel = (i: ItemConta) => i.situacao === 'lancado' || i.situacao === 'conferido';
const podeTransferir = computed(
  () =>
    transf.destino > 0 &&
    marcados.value.length > 0 &&
    transf.motivo.trim().length >= 5 &&
    (!transf.aceitar || transf.justificativa.trim().length >= 5),
);
async function transferir() {
  if (!podeTransferir.value) return;
  const corpo = {
    contaDestinoId: transf.destino,
    itens: [...marcados.value],
    motivo: transf.motivo.trim(),
    aceitarSemCobertura: transf.aceitar,
    justificativaCobertura: transf.aceitar ? transf.justificativa.trim() : null,
  };
  if (await rodar(() => transferirItens(conta.value, corpo, chave()))) {
    marcados.value = [];
    Object.assign(transf, { motivo: '', aceitar: false, justificativa: '' });
  }
}
</script>

<template>
  <section
    class="tela-agenda tela-faturamento"
    aria-labelledby="mov-titulo"
    data-testid="tela-movimentos-conta"
  >
    <h1 v-if="q.error.value || !q.data.value" id="mov-titulo">{{ t('movimentosConta.tituloGeral') }}</h1>
    <ErroFaturamento v-if="q.error.value" :erro="q.error.value" />
    <p v-else-if="!q.data.value" role="status">{{ t('movimentosConta.carregando') }}</p>
    <template v-else>
      <h1 id="mov-titulo">{{ t('movimentosConta.titulo', { numero: q.data.value.numero }) }}</h1>
      <p v-if="!q.data.value.editavel" role="note">{{ t('movimentosConta.fechada') }}</p>
      <ErroFaturamento v-if="erro" :erro="erro" />
      <p v-if="aviso" role="status" data-testid="mov-aviso">{{ aviso }}</p>

      <h2>{{ t('movimentosConta.itens') }}</h2>
      <table class="tabela" data-testid="mov-itens">
        <thead>
          <tr>
            <th scope="col">
              <span class="sr-only">{{ t('movimentosConta.transferir') }}</span>
            </th>
            <th scope="col">{{ t('movimentosConta.item') }}</th>
            <th scope="col">{{ t('movimentosConta.quantidade') }}</th>
            <th scope="col">{{ t('movimentosConta.valor') }}</th>
            <th scope="col">{{ t('movimentosConta.situacao') }}</th>
            <th scope="col">{{ t('movimentosConta.equipe') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="i in q.data.value.itens" :key="i.id" :data-testid="`mov-item-${i.sequencia}`">
            <td>
              <input
                v-if="q.data.value.editavel && transferivel(i)"
                v-model="marcados"
                type="checkbox"
                :value="i.id"
                :aria-label="`${t('movimentosConta.transferir')} ${i.codigo}`"
              />
            </td>
            <td>{{ i.codigo }} · {{ i.descricao }}</td>
            <td>{{ i.quantidade }}</td>
            <td>{{ moeda(i.valorTotal) }}</td>
            <td>{{ rotuloCodigo(i.situacao) }}</td>
            <td>
              <span v-if="!i.equipe.length" class="secundario">{{ t('movimentosConta.semEquipe') }}</span>
              <span v-for="p in i.equipe" :key="p.sequencia"
                >{{ p.sequencia }}. {{ p.nome }} ({{ moeda(p.valorAto) }})
              </span>
              <button
                v-if="q.data.value.editavel && transferivel(i)"
                type="button"
                :data-testid="`mov-equipe-${i.sequencia}`"
                @click="editarEquipe(i)"
              >
                {{ t('movimentosConta.editarEquipe') }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>

      <form v-if="emEdicao" class="filtros" data-testid="mov-form-equipe" @submit.prevent="salvarEquipe">
        <h2>{{ t('movimentosConta.equipeDe', { item: emEdicao.codigo }) }}</h2>
        <label>
          {{ t('movimentosConta.buscarProfissional') }}
          <input
            v-model="busca"
            type="search"
            minlength="3"
            data-testid="mov-busca-profissional"
            @keydown.enter.prevent="buscar"
          />
        </label>
        <button type="button" data-testid="mov-buscar" @click="buscar">
          {{ t('movimentosConta.buscar') }}
        </button>
        <fieldset v-for="(p, k) in equipe" :key="k" :data-testid="`mov-participante-${k}`">
          <SanteSelecao
            v-model="p.profissionalId"
            :rotulo="t('movimentosConta.profissional')"
            :opcoes="[
              { valor: 0, rotulo: t('movimentosConta.escolhaProfissional'), desabilitada: true },
              ...opcoesProfissional.map((o) => ({ valor: o.id, rotulo: o.nome })),
            ]"
            obrigatorio
            :data-testid="`mov-profissional-${k}`"
          />
          <SanteSelecao
            v-model="p.funcaoId"
            :rotulo="t('movimentosConta.funcao')"
            :opcoes="[...q.data.value.funcoes.map((f) => ({ valor: f.id, rotulo: f.descricao }))]"
            obrigatorio
          />
          <SanteSelecao
            :model-value="p.grauId ?? null"
            @update:model-value="(v) => (p.grauId = v)"
            :rotulo="t('movimentosConta.grau')"
            :opcoes="[
              { valor: null, rotulo: t('movimentosConta.grauDaFuncao') },
              ...q.data.value.graus.map((g) => ({ valor: g.id, rotulo: `${g.codigo} · ${g.descricao}` })),
            ]"
            :data-testid="`mov-grau-${k}`"
          />
          <label>
            {{ t('movimentosConta.percentual') }}
            <input
              :value="p.percentual ?? ''"
              type="number"
              min="0"
              max="100"
              step="0.01"
              :placeholder="t('movimentosConta.percentualDaFuncao')"
              :data-testid="`mov-percentual-${k}`"
              @input="
                p.percentual =
                  ($event.target as HTMLInputElement).value === ''
                    ? null
                    : Number(($event.target as HTMLInputElement).value)
              "
            />
          </label>
          <SanteSelecao
            :model-value="p.formaPagamento ?? 'via_hospital'"
            @update:model-value="(v) => (p.formaPagamento = v)"
            :rotulo="t('movimentosConta.formaPagamento')"
            :opcoes="[...FORMAS.map((x) => ({ valor: x, rotulo: t(`movimentosConta.formas.${x}`) }))]"
          />
          <span class="secundario">{{ t('movimentosConta.valorAto', { valor: moeda(previstoDe(p)) }) }}</span>
          <span
            v-if="
              errosEquipe[`participantes.${k}.funcao`] ||
              errosEquipe[`participantes.${k}.profissional`] ||
              errosEquipe[`participantes.${k}.percentual`]
            "
            role="alert"
            :data-testid="`mov-erro-${k}`"
          >
            {{
              errosEquipe[`participantes.${k}.funcao`] ??
              errosEquipe[`participantes.${k}.profissional`] ??
              errosEquipe[`participantes.${k}.percentual`]
            }}
          </span>
          <button type="button" @click="equipe.splice(k, 1)">{{ t('movimentosConta.retirar') }}</button>
        </fieldset>
        <button
          type="button"
          data-testid="mov-incluir"
          @click="
            equipe.push({
              profissionalId: 0,
              funcaoId: 0,
              grauId: null,
              percentual: null,
              formaPagamento: 'via_hospital',
            })
          "
        >
          {{ t('movimentosConta.incluir') }}
        </button>
        <button type="submit" :disabled="Object.keys(errosEquipe).length > 0" data-testid="mov-salvar-equipe">
          {{ t('movimentosConta.salvarEquipe') }}
        </button>
      </form>

      <template v-if="q.data.value.editavel">
        <h2>{{ t('movimentosConta.kit') }}</h2>
        <p v-if="!q.data.value.kits.length" class="secundario">{{ t('movimentosConta.semKit') }}</p>
        <form v-else class="filtros" data-testid="mov-form-kit" @submit.prevent="lancar">
          <SanteSelecao
            v-model="kit.id"
            :rotulo="t('movimentosConta.escolhaKit')"
            :opcoes="[
              ...q.data.value.kits.map((k) => ({
                valor: k.id,
                rotulo: `${k.codigo} · ${k.descricao} (${t(`movimentosConta.modo.${k.modo}`)})`,
              })),
            ]"
            obrigatorio
            data-testid="mov-kit"
          />
          <label>
            {{ t('movimentosConta.vezes') }}
            <input v-model.number="kit.vezes" type="number" min="1" step="1" required />
          </label>
          <button type="submit" :disabled="kit.id === 0" data-testid="mov-lancar-kit">
            {{ t('movimentosConta.lancarKit') }}
          </button>
        </form>

        <KitCadastro
          v-if="podeCadastrarKit"
          :fonte-pagadora-id="q.data.value.fontePagadoraId"
          :fonte="q.data.value.fonte"
          @gravado="kitGravado"
          @erro="(e) => (erro = e)"
        />

        <h2>{{ t('movimentosConta.transferir') }}</h2>
        <form class="filtros" data-testid="mov-form-transferir" @submit.prevent="transferir">
          <SanteSelecao
            v-model="transf.destino"
            :rotulo="t('movimentosConta.destino')"
            :opcoes="[
              { valor: 0, rotulo: t('movimentosConta.escolhaDestino'), desabilitada: true },
              ...q.data.value.destinos.map((d) => ({
                valor: d.id,
                rotulo: `${d.numero} · ${d.fonte}${d.outroEstabelecimento ? ` (${t('movimentosConta.outroEstab')})` : ''}`,
                desabilitada: !d.aberta,
              })),
            ]"
            obrigatorio
            data-testid="mov-destino"
          />
          <label>
            {{ t('movimentosConta.motivo') }}
            <input v-model="transf.motivo" minlength="5" maxlength="500" required data-testid="mov-motivo" />
          </label>
          <label>
            <input v-model="transf.aceitar" type="checkbox" data-testid="mov-aceitar-sem-cobertura" />
            {{ t('transferenciaConta.aceitar') }}
          </label>
          <label v-if="transf.aceitar">
            {{ t('transferenciaConta.justificativa') }}
            <input
              v-model="transf.justificativa"
              minlength="5"
              maxlength="400"
              required
              data-testid="mov-justificativa-cobertura"
            />
          </label>
          <p v-if="!marcados.length" class="secundario">{{ t('movimentosConta.marcarItens') }}</p>
          <button type="submit" :disabled="!podeTransferir" data-testid="mov-transferir">
            {{ t('movimentosConta.transferirAgora', { n: marcados.length }) }}
          </button>
        </form>
      </template>

      <TransferenciaContaPainel :conta-id="conta" />

      <template v-if="q.data.value.transferencias.length">
        <h2>{{ t('movimentosConta.historico') }}</h2>
        <ul data-testid="mov-historico">
          <li v-for="x in q.data.value.transferencias" :key="x.id">
            {{ x.numero }} · {{ x.em.slice(0, 16).replace('T', ' ') }} ·
            {{
              x.saiu
                ? t('movimentosConta.saiu', { conta: x.outraConta })
                : t('movimentosConta.entrou', { conta: x.outraConta })
            }}
            ({{ t(`movimentosConta.tipos.${x.tipo}`) }}) · {{ x.itens }} · {{ moeda(x.valorOrigem) }}
            {{ t('movimentosConta.seta') }} {{ moeda(x.valorDestino) }} ·
            {{ x.motivo }}
          </li>
        </ul>
      </template>
    </template>
  </section>
</template>

<style src="../../agenda/componentes/estilo-agenda.css"></style>

<style src="../estilo-faturamento.css"></style>
