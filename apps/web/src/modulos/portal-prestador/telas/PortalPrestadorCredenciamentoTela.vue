<script setup lang="ts">
// P10 (08-SGO L113, F7): "Pedir credenciamento" (`/prestador/credenciamento?estabelecimento=...`), tela pública de quem
// ainda não é da rede. Fora da casca e da sessão: o catálogo (tipos de prestador, conselhos, UF e especialidades) vem
// do servidor; a validação na hora é a do domínio (`problemasDoCredenciamentoPublico`), conferida de novo no servidor;
// painel de confirmação antes do envio. O pedido entra na fila da operadora como 'recebido' e não cria acesso. A
// resposta é a mesma exista ou não o documento na rede; o limite de taxa (429) aparece como "muitas tentativas".
// Na confirmação o formulário fica travado (fieldset desabilitado; mudança nos dados sai da confirmação) e o pedido
// leva uma chave de idempotência gerada ao entrar na confirmação, reaproveitada em nova tentativa e trocada só quando
// os dados mudam (`chaveParaOsDados`).
import {
  type ApoioCredenciamento,
  MAX_ESPECIALIDADES_CREDENCIAMENTO,
  problemasDoCredenciamentoPublico,
} from '@sgh/dominio-operadora';
import { SanteAlerta, SanteBotao, SanteCampoTexto, SanteSelecao } from '@sgh/ui';
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute } from 'vue-router';
import { mensagemDoErro } from '../../../casca/erros/problem-details.js';
import { estabelecimentoPadrao } from '../../sadt/api-portal.js';
import {
  apoioCredenciamentoPublico,
  type CredenciamentoPublicoEnvio,
  pedirCredenciamentoPublico,
} from '../api-portal-prestador.js';
import { type ChaveDoPedido, chaveParaOsDados } from '../chave-credenciamento.js';
import { mensagensCredenciamentoPortalPrestador } from '../i18n-credenciamento.js';

const { t } = useI18n({
  useScope: 'local',
  messages: { 'pt-BR': mensagensCredenciamentoPortalPrestador },
});
const { t: tg } = useI18n({ useScope: 'global' });
const textoDoErro = (e: unknown) => mensagemDoErro(e).motivo ?? tg(mensagemDoErro(e).titulo);

const rota = useRoute();
const hospital = ref(typeof rota.query['estabelecimento'] === 'string' ? rota.query['estabelecimento'] : '');
const apoio = ref<ApoioCredenciamento | null>(null);
const falha = ref<string | null>(null);
const recebido = ref<string | null>(null);
const confirmando = ref(false);
const ocupado = ref(false);
const tentou = ref(false);
const novaEspecialidade = ref<number | null>(null);

const f = reactive({
  pessoa: null as 'fisica' | 'juridica' | null,
  nome: '',
  nomeFantasia: '',
  documento: '',
  tipoPrestador: null as number | null,
  classe: null as number | null,
  numero: '',
  uf: null as number | null,
  especialidades: [] as number[],
  cnes: '',
  telefone: '',
  email: '',
  cep: '',
});

const digitos = (v: string) => v.replace(/\D/g, '');
const vazio = (v: string) => (v.trim() ? v.trim() : null);

const envio = computed<CredenciamentoPublicoEnvio | null>(() =>
  f.pessoa === null
    ? null
    : {
        pessoa: f.pessoa,
        nome: f.nome.trim(),
        nomeFantasia: vazio(f.nomeFantasia),
        cpf: f.pessoa === 'fisica' ? vazio(digitos(f.documento)) : null,
        cnpj: f.pessoa === 'juridica' ? vazio(digitos(f.documento)) : null,
        tipoPrestador: f.tipoPrestador,
        conselho: { classe: f.classe, numero: vazio(f.numero), uf: f.uf },
        especialidades: [...f.especialidades],
        cnes: vazio(digitos(f.cnes)),
        telefone: vazio(f.telefone),
        email: f.email.trim(),
        cep: vazio(digitos(f.cep)),
      },
);

const problemas = computed<string[]>(() => {
  const e = envio.value;
  if (!e || !apoio.value) return [];
  return [
    ...new Set(
      problemasDoCredenciamentoPublico(
        { ...e, email: e.email || null, banco: { banco: null, agencia: null, conta: null }, detalhes: null },
        apoio.value,
      ).map((p) => p.codigo),
    ),
  ];
});
const textoProblema = (c: string) =>
  c in mensagensCredenciamentoPortalPrestador.problemas ? t(`problemas.${c}`) : c;

const opcoesPessoa = computed(() =>
  (['fisica', 'juridica'] as const).map((x) => ({ valor: x, rotulo: t(`pessoas.${x}`) })),
);
const opcoesTipo = computed(() =>
  (apoio.value?.tiposPrestador ?? [])
    .filter((x) => f.pessoa === null || x.natureza === 'qualquer' || x.natureza === f.pessoa)
    .map((x) => ({ valor: x.id, rotulo: x.descricao })),
);
const opcoesConselho = computed(() =>
  (apoio.value?.conselhos ?? []).map((x) => ({ valor: x.id, rotulo: `${x.sigla} — ${x.descricao}` })),
);
const opcoesUf = computed(() => (apoio.value?.ufs ?? []).map((x) => ({ valor: x.id, rotulo: x.sigla })));
const opcoesEspecialidade = computed(() =>
  (apoio.value?.especialidades ?? [])
    .filter((x) => !f.especialidades.includes(x.id))
    .filter((x) => f.classe === null || x.conselho === null || x.conselho === f.classe)
    .map((x) => ({ valor: x.id, rotulo: x.descricao })),
);
const nomeEspecialidade = (id: number) =>
  apoio.value?.especialidades.find((x) => x.id === id)?.descricao ?? String(id);

function adicionarEspecialidade(): void {
  const id = novaEspecialidade.value;
  if (id === null || f.especialidades.includes(id)) return;
  if (f.especialidades.length >= MAX_ESPECIALIDADES_CREDENCIAMENTO) return;
  f.especialidades.push(id);
  novaEspecialidade.value = null;
}
function removerEspecialidade(id: number): void {
  f.especialidades = f.especialidades.filter((x) => x !== id);
}

onMounted(async () => {
  try {
    if (!hospital.value)
      hospital.value =
        (await estabelecimentoPadrao().catch(() => ({ estabelecimento: null }))).estabelecimento ?? '';
    if (!hospital.value) {
      falha.value = t('semEstabelecimento');
      return;
    }
    apoio.value = await apoioCredenciamentoPublico(hospital.value);
  } catch (e) {
    falha.value = textoDoErro(e);
  }
});

// A chave do pedido: nasce ao entrar na confirmação, vale enquanto os dados forem os mesmos.
const assinatura = computed(() => JSON.stringify(envio.value));
const chave = ref<ChaveDoPedido | null>(null);
watch(assinatura, () => {
  // Qualquer mudança nos dados sai da confirmação: o que se confirma é sempre o que se envia.
  if (confirmando.value) confirmando.value = false;
});

function revisar(): void {
  tentou.value = true;
  falha.value = null;
  if (envio.value && problemas.value.length === 0) {
    chave.value = chaveParaOsDados(chave.value, assinatura.value);
    confirmando.value = true;
  }
}

async function enviar(): Promise<void> {
  const e = envio.value;
  if (!e || problemas.value.length || ocupado.value || !confirmando.value) return;
  const c = chaveParaOsDados(chave.value, assinatura.value);
  chave.value = c;
  ocupado.value = true;
  falha.value = null;
  try {
    recebido.value = (await pedirCredenciamentoPublico(hospital.value, e, c.chave)).mensagem;
    confirmando.value = false;
  } catch (x) {
    // Continua na confirmação: "Confirmar" de novo reenvia com a mesma chave.
    falha.value = textoDoErro(x);
  } finally {
    ocupado.value = false;
  }
}
</script>

<template>
  <main
    class="portal-prestador"
    aria-labelledby="pp-cred-titulo"
    data-testid="portal-prestador-credenciamento"
  >
    <p class="marca">{{ t('marca') }}</p>
    <h1 id="pp-cred-titulo">{{ t('titulo') }}</h1>
    <p>{{ t('explicacao') }}</p>

    <SanteAlerta v-if="falha" :texto="falha" variante="alerta" anunciar data-testid="pp-cred-falha" />
    <p v-if="recebido" role="status" data-testid="pp-cred-recebido">{{ recebido }}</p>

    <form v-else-if="apoio" class="formulario" novalidate @submit.prevent="revisar">
      <fieldset class="campos" :disabled="confirmando" data-testid="pp-cred-campos">
        <SanteSelecao
          v-model="f.pessoa"
          :rotulo="t('pessoa')"
          :opcoes="opcoesPessoa"
          obrigatorio
          :desabilitado="confirmando"
          data-testid="pp-cred-pessoa"
        />
        <template v-if="f.pessoa">
          <SanteCampoTexto id="pp-cred-nome" v-model="f.nome" :rotulo="t('nome')" :max-bytes="150" />
          <SanteCampoTexto
            v-if="f.pessoa === 'juridica'"
            id="pp-cred-fantasia"
            v-model="f.nomeFantasia"
            :rotulo="t('nomeFantasia')"
            :max-bytes="150"
          />
          <SanteCampoTexto
            id="pp-cred-documento"
            v-model="f.documento"
            :rotulo="f.pessoa === 'fisica' ? t('cpf') : t('cnpj')"
            :max-bytes="18"
          />
          <SanteSelecao
            v-model="f.tipoPrestador"
            :rotulo="t('tipoPrestador')"
            :opcoes="opcoesTipo"
            obrigatorio
            :desabilitado="confirmando"
            data-testid="pp-cred-tipo"
          />
          <SanteSelecao
            v-model="f.classe"
            :rotulo="t('conselho')"
            :opcoes="opcoesConselho"
            :obrigatorio="f.pessoa === 'fisica'"
            :desabilitado="confirmando"
            data-testid="pp-cred-conselho"
          />
          <SanteCampoTexto
            id="pp-cred-numero-conselho"
            v-model="f.numero"
            :rotulo="t('numeroConselho')"
            :max-bytes="20"
          />
          <SanteSelecao
            v-model="f.uf"
            :rotulo="t('uf')"
            :opcoes="opcoesUf"
            :obrigatorio="f.pessoa === 'fisica'"
            :desabilitado="confirmando"
            data-testid="pp-cred-uf"
          />
          <fieldset class="especialidades">
            <legend>{{ t('especialidadesEscolhidas') }}</legend>
            <ul v-if="f.especialidades.length" data-testid="pp-cred-especialidades">
              <li v-for="id in f.especialidades" :key="id">
                {{ nomeEspecialidade(id) }}
                <SanteBotao
                  variante="texto"
                  :rotulo="t('remover', { nome: nomeEspecialidade(id) })"
                  :desabilitado="confirmando"
                  @acionar="removerEspecialidade(id)"
                />
              </li>
            </ul>
            <p v-else class="secundario">{{ t('nenhumaEspecialidade') }}</p>
            <SanteSelecao
              v-model="novaEspecialidade"
              :rotulo="t('especialidade')"
              :opcoes="opcoesEspecialidade"
              :desabilitado="confirmando || f.especialidades.length >= MAX_ESPECIALIDADES_CREDENCIAMENTO"
              data-testid="pp-cred-especialidade"
            />
            <SanteBotao
              variante="secundario"
              :rotulo="t('adicionar')"
              :desabilitado="confirmando || novaEspecialidade === null"
              data-testid="pp-cred-adicionar"
              @acionar="adicionarEspecialidade"
            />
          </fieldset>
          <SanteCampoTexto id="pp-cred-cnes" v-model="f.cnes" :rotulo="t('cnes')" :max-bytes="7" />
          <SanteCampoTexto id="pp-cred-email" v-model="f.email" :rotulo="t('email')" :max-bytes="254" />
          <SanteCampoTexto
            id="pp-cred-telefone"
            v-model="f.telefone"
            :rotulo="t('telefone')"
            :max-bytes="20"
          />
          <SanteCampoTexto id="pp-cred-cep" v-model="f.cep" :rotulo="t('cep')" :max-bytes="9" />
        </template>
      </fieldset>

      <ul v-if="tentou && problemas.length" class="problemas" role="alert" data-testid="pp-cred-problemas">
        <li v-for="p in problemas" :key="p">{{ textoProblema(p) }}</li>
      </ul>

      <SanteAlerta
        v-if="confirmando"
        :texto="t('confirmacao')"
        variante="info"
        data-testid="pp-cred-confirmacao"
      />
      <div class="acoes">
        <template v-if="confirmando">
          <SanteBotao
            variante="secundario"
            :rotulo="t('voltar')"
            :desabilitado="ocupado"
            @acionar="confirmando = false"
          />
          <SanteBotao
            :rotulo="ocupado ? t('enviando') : t('confirmar')"
            :desabilitado="ocupado"
            data-testid="pp-cred-enviar"
            @acionar="enviar"
          />
        </template>
        <SanteBotao
          v-else
          tipo="submit"
          :rotulo="t('revisar')"
          :desabilitado="f.pessoa === null"
          data-testid="pp-cred-revisar"
        />
      </div>
    </form>
  </main>
</template>

<style scoped>
.portal-prestador {
  margin: var(--sgh-espaco-4) auto;
  padding: var(--sgh-espaco-3);
  max-width: 36rem;
  display: grid;
  gap: var(--sgh-espaco-3);
}
.marca {
  font-weight: 600;
}
.formulario,
.campos,
.especialidades {
  display: grid;
  gap: var(--sgh-espaco-3);
}
.campos {
  margin: 0;
  padding: 0;
  border: 0;
  min-width: 0;
}
.especialidades ul {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: var(--sgh-espaco-1);
}
.especialidades li {
  display: flex;
  align-items: center;
  gap: var(--sgh-espaco-2);
}
.acoes {
  display: flex;
  gap: var(--sgh-espaco-2);
}
.secundario {
  color: var(--sgh-texto-secundario);
}
</style>
