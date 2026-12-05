<script setup lang="ts">
// Limite de utilização por período (P10-08, 08-SGO L98, C2-116): o limite do produto ou do contrato por procedimento,
// grupo, especialidade ou grupo de carência, em quantidade ou valor, a janela (dias, meses, anos ou a vigência do
// contrato; pelo mês civil ou pelo aniversário do contrato) e o que fazer com o excedente (bloquear, alertar, auditar).
// O limite nunca é apagado: encerra-se pela vigência. Embaixo, o saldo do beneficiário na data: a janela, o consumido e
// o que resta (sem presumir: o limite somado acima do beneficiário aparece como não apurado). Validação na hora (a
// mesma do domínio; o servidor confere de novo); gravar só com operadora.beneficiario.editar.
import { problemasDoLimite, type RegraLimiteUtilizacao } from '@sgh/dominio-operadora';
import { SanteAlerta, SanteBotao, SanteCampoTexto, SanteData, SanteSelecao } from '@sgh/ui';
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { mensagemDoErro } from '../../../casca/erros/problem-details.js';
import { pode } from '../../../casca/sessao/pode.js';
import { lerTelaCobranca } from '../api-cobranca.js';
import {
  ABRANGENCIAS,
  type Abrangencia,
  type Acao,
  ACOES,
  encerrarLimite,
  incluirLimite,
  type Limite,
  lerLimites,
  lerOpcoesLimite,
  lerSaldoLimites,
  type Opcao,
  type OpcoesLimite,
  type SaldoLimite,
  type Unidade,
  UNIDADES,
} from '../api-limites-utilizacao.js';
import { lerBeneficiariosOperadora } from '../api-operadora.js';
import { hoje } from '../componentes/f1/comum.js';
import { buscarProcedimentos as lerProcedimentosCoparticipacao } from '../api-regras-coparticipacao.js';
import { mensagensLimitesUtilizacao } from '../i18n-limites-utilizacao.js';

const { t } = useI18n({ useScope: 'local', messages: { 'pt-BR': mensagensLimitesUtilizacao } });
const f_ = (s: string) => t(`faltas.${s}`);

const podeGravar = computed(() => pode('operadora.beneficiario.editar'));
const erro = ref<string | null>(null);
const aviso = ref<string | null>(null);
const operadoras = ref<{ valor: number | null; rotulo: string }[]>([]);
const operadora = ref<number | null>(null);
const opcoes = ref<OpcoesLimite>({
  produtos: [],
  contratos: [],
  prestadores: [],
  grupos: [],
  especialidades: [],
  gruposCarencia: [],
});
const escopo = ref<'produto' | 'contrato' | null>('produto');
const alvo = ref<number | null>(null);
const limites = ref<Limite[]>([]);

const moeda = (v: number | null) =>
  v === null ? '—' : v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const dataBr = (v: string | null) => (v ? v.split('-').reverse().join('/') : '—');
const numeroBr = (v: string): number | null => {
  const s = v.trim().replace(/\./g, '').replace(',', '.');
  return s === '' || Number.isNaN(Number(s)) ? null : Number(s);
};
const lista = (xs: Opcao[], vazio: string) => [
  { valor: null as number | null, rotulo: vazio },
  ...xs.map((o) => ({ valor: o.id as number | null, rotulo: o.rotulo })),
];

async function tentar<T>(fn: () => Promise<T>, ok?: string): Promise<T | null> {
  erro.value = null;
  aviso.value = null;
  try {
    const r = await fn();
    if (ok) aviso.value = ok;
    return r;
  } catch (e) {
    // A recusa de negócio mostra o motivo que a regra do domínio escreveu (detail), não só o título genérico.
    erro.value = mensagemDoErro(e).motivo ?? (e instanceof Error ? e.message : String(e));
    return null;
  }
}

void tentar(async () => {
  const c = await lerTelaCobranca();
  operadoras.value = c.operadoras.map((o) => ({
    valor: o.id,
    rotulo: `${o.razaoSocial} (${o.registroAns})`,
  }));
  if (c.operadoras.length === 1) operadora.value = c.operadoras[0]!.id;
});
watch(operadora, async (op) => {
  limites.value = [];
  alvo.value = null;
  if (op) opcoes.value = (await tentar(() => lerOpcoesLimite(op))) ?? opcoes.value;
});
watch(escopo, () => {
  alvo.value = null;
  limites.value = [];
});
const alvos = computed(() =>
  lista(escopo.value === 'contrato' ? opcoes.value.contratos : opcoes.value.produtos, t('escolha')),
);
async function carregar() {
  if (!operadora.value || !alvo.value) return;
  const a =
    escopo.value === 'contrato'
      ? { produto: null, contrato: alvo.value }
      : { produto: alvo.value, contrato: null };
  limites.value = (await tentar(() => lerLimites(operadora.value!, a))) ?? [];
}
watch(alvo, () => void carregar());

const descricaoLimite = (l: Limite) =>
  l.tipo === 'valor' ? moeda(l.valorMaximo) : t('quantidadeDe', { q: l.quantidadeMaxima ?? 0 });
const descricaoJanela = (l: Limite) =>
  (l.periodoUnidade === 'vigencia_contrato'
    ? t('unidades.vigencia_contrato')
    : t('janelaDe', { n: l.periodoQuantidade, unidade: t(`unidades.${l.periodoUnidade}`) })) +
  (l.consideraMesAtendimento ? t('mesCivil') : '') +
  (l.reiniciaAniversarioContrato ? t('aniversario') : '') +
  (l.consideraPrestador ? t('porPrestador') : '') +
  (l.nivelAcumuloDescricao ? t('nivel', { nivel: l.nivelAcumuloDescricao }) : '');

// ---------------------------------------------------------------- novo limite ------------------------------------
// Os combos obrigatórios começam vazios ("Escolha"): nada é presumido; o vazio bloqueia o salvar.
const comEscolha = <T extends string>(xs: readonly T[], rotulo: (v: T) => string) => [
  { valor: null as T | null, rotulo: t('escolha') },
  ...xs.map((valor) => ({ valor: valor as T | null, rotulo: rotulo(valor) })),
];
const ABRANG = computed(() => comEscolha(ABRANGENCIAS, (v) => t(`abrangencias.${v}`)));
const UNID = computed(() => comEscolha(UNIDADES, (v) => t(`unidades.${v}`)));
const ACAO = computed(() => comEscolha(ACOES, (v) => t(`acoesExcedente.${v}`)));
const TIPOS = computed(() => comEscolha(['quantidade', 'valor'] as const, (v) => t(`tipos.${v}`)));
const novo = ref({
  abrangencia: null as Abrangencia | null,
  procedimento: null as number | null,
  buscaProcedimento: '',
  grupo: null as number | null,
  especialidade: null as number | null,
  grupoCarencia: null as number | null,
  prestador: null as number | null,
  tipo: null as 'quantidade' | 'valor' | null,
  maximo: '',
  periodoQuantidade: '1',
  periodoUnidade: null as Unidade | null,
  consideraMes: true,
  reiniciaAniversario: false,
  consideraPrestador: false,
  acao: null as Acao | null,
  inicio: '' as string | null,
  fim: '' as string | null,
});
const precisa = computed(() => {
  const a = novo.value.abrangencia;
  return {
    procedimento: a === 'procedimento' || a === 'especialidade_procedimento',
    grupo: a === 'grupo_procedimento',
    especialidade: a === 'especialidade' || a === 'especialidade_procedimento',
    grupoCarencia: a === 'grupo_carencia',
  };
});
const procedimentoId = computed(() => novo.value.procedimento);
const procedimentos = ref<{ valor: number | null; rotulo: string }[]>([]);
async function buscarProcedimentos() {
  const b = novo.value.buscaProcedimento.trim();
  if (b.length < 2) return;
  const r = await tentar(() => lerProcedimentosCoparticipacao(b));
  procedimentos.value = lista(r ?? [], t('escolha'));
}

/**
 * O cadastro do formulário no formato do domínio. O combo ainda vazio segue nulo (a regra do domínio o recusa pelo
 * código): nada é preenchido por conta própria.
 */
const regra = computed(() => {
  const x = novo.value;
  const p = precisa.value;
  const vol = x.abrangencia === 'volume_total';
  const max = numeroBr(x.maximo);
  const per = x.periodoQuantidade.trim();
  return {
    abrangencia: x.abrangencia,
    procedimento: p.procedimento || vol ? procedimentoId.value : null,
    grupo: p.grupo || vol ? x.grupo : null,
    especialidade: p.especialidade || vol ? x.especialidade : null,
    grupoCarencia: p.grupoCarencia || vol ? x.grupoCarencia : null,
    plano: escopo.value === 'produto' ? alvo.value : null,
    contrato: escopo.value === 'contrato' ? alvo.value : null,
    prestador: x.prestador,
    tipo: x.tipo,
    quantidadeMaxima: x.tipo === 'quantidade' ? max : null,
    valorMaximo: x.tipo === 'valor' ? max : null,
    periodoQuantidade: /^\d{1,3}$/.test(per) ? Number(per) : Number.NaN,
    periodoUnidade: x.periodoUnidade,
    consideraMesAtendimento: x.consideraMes,
    reiniciaAniversarioContrato: x.reiniciaAniversario,
    acaoExcedente: x.acao,
    inicio: x.inicio ?? '',
    fim: x.fim || null,
  };
});
/** O código do domínio (limite-sem-alvo) vira a chave do texto (semAlvo). */
const chaveDoProblema = (c: string) =>
  c.replace(/^limite-/, '').replace(/-(.)/g, (_, l: string) => l.toUpperCase());

/** O que falta ou está errado, na hora: o alvo da tela (produto ou contrato) e a regra problemasDoLimite do domínio. */
const falta = computed(() => {
  const f: string[] = [];
  if (!alvo.value) f.push(f_(escopo.value === 'contrato' ? 'contrato' : 'produto'));
  // O domínio confere cada valor em tempo de execução; o nulo do combo vazio sai como problema, não como padrão.
  for (const c of problemasDoLimite(regra.value as unknown as RegraLimiteUtilizacao)) {
    const texto = f_(chaveDoProblema(c));
    if (!f.includes(texto)) f.push(texto);
  }
  return f;
});
async function salvar() {
  if (falta.value.length > 0) {
    erro.value = t('falta', { itens: falta.value.join('; ') });
    return;
  }
  const x = regra.value;
  const r = await tentar(
    () =>
      incluirLimite(operadora.value!, {
        abrangencia: x.abrangencia!,
        procedimento: x.procedimento,
        grupo: x.grupo,
        especialidade: x.especialidade,
        grupoCarencia: x.grupoCarencia,
        produto: x.plano,
        contrato: x.contrato,
        prestador: x.prestador,
        tipo: x.tipo!,
        quantidadeMaxima: x.quantidadeMaxima,
        valorMaximo: x.valorMaximo,
        periodoQuantidade: x.periodoQuantidade,
        periodoUnidade: x.periodoUnidade!,
        consideraMesAtendimento: x.consideraMesAtendimento,
        reiniciaAniversarioContrato: x.reiniciaAniversarioContrato,
        consideraPrestador: novo.value.consideraPrestador,
        acaoExcedente: x.acaoExcedente!,
        inicio: x.inicio,
        fim: x.fim,
      }),
    t('cadastrado'),
  );
  if (r) {
    novo.value = { ...novo.value, maximo: '' };
    await carregar();
    aviso.value = t('cadastrado');
  }
}

// ---------------------------------------------------------------- encerrar ---------------------------------------
const encerrando = ref<Limite | null>(null);
const fimEncerrar = ref<string | null>('');
const fimValido = computed(() => /^\d{4}-\d{2}-\d{2}$/.test(fimEncerrar.value ?? ''));
async function confirmarEncerrar() {
  const l = encerrando.value;
  if (!l || !fimValido.value) return;
  const g = await tentar(
    () => encerrarLimite(l.id, { versao: l.versao, fim: fimEncerrar.value! }),
    t('encerrado'),
  );
  if (g) {
    encerrando.value = null;
    fimEncerrar.value = '';
    await carregar();
    aviso.value = t('encerrado');
  }
}

// ---------------------------------------------------------------- saldo do beneficiário --------------------------
const busca = ref('');
const beneficiarios = ref<{ valor: number | null; rotulo: string }[]>([]);
const beneficiario = ref<number | null>(null);
const dataSaldo = ref<string | null>(hoje());
const saldo = ref<SaldoLimite[] | null>(null);
async function buscarBeneficiarios() {
  if (!operadora.value || busca.value.trim().length < 3) return;
  const r = await tentar(() =>
    lerBeneficiariosOperadora({ operadora: operadora.value, busca: busca.value.trim() }),
  );
  beneficiarios.value = [
    { valor: null, rotulo: t('escolha') },
    ...(r?.itens ?? []).map((b) => ({
      valor: b.id as number | null,
      rotulo: `${b.nome} (${b.contratoNumero})`,
    })),
  ];
}
async function verSaldo() {
  if (!beneficiario.value || !dataSaldo.value) return;
  saldo.value = await tentar(() => lerSaldoLimites(beneficiario.value!, dataSaldo.value!));
}
const valorSaldo = (s: SaldoLimite, v: number | null) =>
  v === null ? '—' : s.tipo === 'valor' ? moeda(v) : String(v);
</script>

<template>
  <section class="lim" aria-labelledby="lim-titulo" data-testid="tela-limites-utilizacao">
    <h1 id="lim-titulo">{{ t('titulo') }}</h1>
    <p class="lim__ajuda">{{ t('ajuda') }}</p>
    <RouterLink to="/operadora/coparticipacao-regras" data-testid="link-coparticipacao">{{
      t('voltar')
    }}</RouterLink>
    <SanteAlerta
      v-if="!podeGravar"
      :texto="t('somenteLeitura')"
      variante="info"
      data-testid="lim-somente-leitura"
    />
    <div class="lim__linha">
      <SanteSelecao
        id="lim-operadora"
        v-model="operadora"
        :rotulo="t('operadora')"
        :opcoes="operadoras"
        data-testid="lim-operadora"
      />
      <SanteSelecao
        id="lim-escopo"
        v-model="escopo"
        :rotulo="t('limiteDo')"
        :opcoes="[
          { valor: 'produto', rotulo: t('escopoProduto') },
          { valor: 'contrato', rotulo: t('escopoContrato') },
        ]"
        data-testid="lim-escopo"
      />
      <SanteSelecao
        id="lim-alvo"
        v-model="alvo"
        :rotulo="escopo === 'contrato' ? t('contrato') : t('produto')"
        :opcoes="alvos"
        data-testid="lim-alvo"
      />
    </div>
    <p v-if="erro" class="lim__erro" role="alert" data-testid="lim-erro">{{ erro }}</p>
    <p v-if="aviso" role="status" data-testid="lim-aviso">{{ aviso }}</p>

    <table v-if="limites.length" class="lim__tabela" data-testid="lim-limites">
      <thead>
        <tr>
          <th scope="col">{{ t('colunas.alvo') }}</th>
          <th scope="col">{{ t('colunas.limite') }}</th>
          <th scope="col">{{ t('colunas.janela') }}</th>
          <th scope="col">{{ t('colunas.excedente') }}</th>
          <th scope="col">{{ t('colunas.vigencia') }}</th>
          <th scope="col">
            <span class="sgh-visualmente-oculto">{{ t('colunas.acoes') }}</span>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="l in limites" :key="l.id" :data-testid="`lim-limite-${l.id}`">
          <td>
            {{ t(`abrangencias.${l.abrangencia}`) }}{{ l.alvoDescricao ? ` — ${l.alvoDescricao}` : '' }}
          </td>
          <td>{{ descricaoLimite(l) }}</td>
          <td>{{ descricaoJanela(l) }}</td>
          <td>{{ t(`acoesExcedente.${l.acaoExcedente}`) }}</td>
          <td>
            {{ t('periodo', { inicio: dataBr(l.inicio), fim: dataBr(l.fim) }) }}
            <strong v-if="l.vigente">{{ t('vigente') }}</strong>
          </td>
          <td>
            <SanteBotao
              v-if="podeGravar && l.vigente"
              :rotulo="t('encerrar')"
              variante="secundario"
              :data-testid="`lim-encerrar-${l.id}`"
              @acionar="encerrando = l"
            />
          </td>
        </tr>
      </tbody>
    </table>
    <p v-else-if="alvo" data-testid="lim-vazio">{{ t('vazio') }}</p>

    <div v-if="encerrando" class="lim__cartao" data-testid="lim-encerrar">
      <p>{{ t('encerrarTexto') }}</p>
      <SanteData v-model="fimEncerrar" :rotulo="t('ultimoDia')" editavel data-testid="lim-fim-encerrar" />
      <div class="lim__linha">
        <SanteBotao
          :rotulo="t('confirmarEncerrar')"
          :desabilitado="!fimValido"
          data-testid="lim-confirmar-encerrar"
          @acionar="confirmarEncerrar"
        />
        <SanteBotao :rotulo="t('cancelar')" variante="secundario" @acionar="encerrando = null" />
      </div>
    </div>

    <form v-if="podeGravar && alvo" class="lim__cartao" data-testid="lim-novo" @submit.prevent="salvar">
      <h2>{{ t('novo') }}</h2>
      <div class="lim__linha">
        <SanteSelecao
          id="lim-abrangencia"
          v-model="novo.abrangencia"
          :rotulo="t('abrangencia')"
          :opcoes="ABRANG"
          data-testid="lim-abrangencia"
        />
        <template v-if="precisa.procedimento || novo.abrangencia === 'volume_total'">
          <SanteCampoTexto
            id="lim-busca-procedimento"
            v-model="novo.buscaProcedimento"
            :max-bytes="60"
            :rotulo="t('buscaProcedimento')"
            data-testid="lim-busca-procedimento"
          />
          <SanteBotao
            :rotulo="t('buscar')"
            variante="secundario"
            data-testid="lim-buscar-procedimento"
            @acionar="buscarProcedimentos"
          />
          <SanteSelecao
            id="lim-procedimento"
            v-model="novo.procedimento"
            :rotulo="t('procedimento')"
            :opcoes="procedimentos"
            data-testid="lim-procedimento"
          />
        </template>
        <SanteSelecao
          v-if="precisa.grupo || novo.abrangencia === 'volume_total'"
          id="lim-grupo"
          v-model="novo.grupo"
          :rotulo="t('grupo')"
          :opcoes="lista(opcoes.grupos, t('escolha'))"
          data-testid="lim-grupo"
        />
        <SanteSelecao
          v-if="precisa.especialidade || novo.abrangencia === 'volume_total'"
          id="lim-especialidade"
          v-model="novo.especialidade"
          :rotulo="t('especialidade')"
          :opcoes="lista(opcoes.especialidades, t('escolha'))"
          data-testid="lim-especialidade"
        />
        <SanteSelecao
          v-if="precisa.grupoCarencia || novo.abrangencia === 'volume_total'"
          id="lim-grupo-carencia"
          v-model="novo.grupoCarencia"
          :rotulo="t('grupoCarencia')"
          :opcoes="lista(opcoes.gruposCarencia, t('escolha'))"
          data-testid="lim-grupo-carencia"
        />
        <SanteSelecao
          id="lim-prestador"
          v-model="novo.prestador"
          :rotulo="t('prestador')"
          :opcoes="lista(opcoes.prestadores, t('todos'))"
          data-testid="lim-prestador"
        />
      </div>
      <div class="lim__linha">
        <SanteSelecao
          id="lim-tipo"
          v-model="novo.tipo"
          :rotulo="t('tipo')"
          :opcoes="TIPOS"
          data-testid="lim-tipo"
        />
        <SanteCampoTexto
          id="lim-maximo"
          v-model="novo.maximo"
          :max-bytes="20"
          :rotulo="t('maximo')"
          data-testid="lim-maximo"
        />
        <SanteCampoTexto
          id="lim-periodo"
          v-model="novo.periodoQuantidade"
          :max-bytes="3"
          :rotulo="t('periodoQuantidade')"
          data-testid="lim-periodo"
        />
        <SanteSelecao
          id="lim-unidade"
          v-model="novo.periodoUnidade"
          :rotulo="t('periodoUnidade')"
          :opcoes="UNID"
          data-testid="lim-unidade"
        />
        <SanteSelecao
          id="lim-acao"
          v-model="novo.acao"
          :rotulo="t('acao')"
          :opcoes="ACAO"
          data-testid="lim-acao"
        />
      </div>
      <div class="lim__linha">
        <label class="lim__marca">
          <input v-model="novo.consideraMes" type="checkbox" data-testid="lim-mes-civil" />
          {{ t('consideraMes') }}
        </label>
        <label class="lim__marca">
          <input v-model="novo.reiniciaAniversario" type="checkbox" data-testid="lim-aniversario" />
          {{ t('reiniciaAniversario') }}
        </label>
        <label class="lim__marca">
          <input v-model="novo.consideraPrestador" type="checkbox" data-testid="lim-por-prestador" />
          {{ t('consideraPrestador') }}
        </label>
      </div>
      <div class="lim__linha">
        <SanteData v-model="novo.inicio" :rotulo="t('inicio')" editavel data-testid="lim-inicio" />
        <SanteData v-model="novo.fim" :rotulo="t('fim')" editavel data-testid="lim-fim" />
      </div>
      <p v-if="falta.length" class="lim__erro" data-testid="lim-falta">
        {{ t('falta', { itens: falta.join('; ') }) }}
      </p>
      <SanteBotao
        :rotulo="t('cadastrar')"
        tipo="submit"
        :desabilitado="falta.length > 0"
        data-testid="lim-salvar"
      />
    </form>

    <div v-if="operadora" class="lim__cartao" data-testid="lim-saldo">
      <h2>{{ t('saldoTitulo') }}</h2>
      <div class="lim__linha">
        <SanteCampoTexto
          id="lim-busca-benef"
          v-model="busca"
          :max-bytes="60"
          :rotulo="t('buscaBeneficiario')"
          data-testid="lim-busca-beneficiario"
        />
        <SanteBotao
          :rotulo="t('buscar')"
          variante="secundario"
          data-testid="lim-buscar-beneficiario"
          @acionar="buscarBeneficiarios"
        />
        <SanteSelecao
          id="lim-beneficiario"
          v-model="beneficiario"
          :rotulo="t('beneficiario')"
          :opcoes="beneficiarios"
          data-testid="lim-beneficiario"
        />
        <SanteData v-model="dataSaldo" :rotulo="t('dataSaldo')" editavel data-testid="lim-data-saldo" />
        <SanteBotao
          :rotulo="t('verSaldo')"
          :desabilitado="!beneficiario || !dataSaldo"
          data-testid="lim-ver-saldo"
          @acionar="verSaldo"
        />
      </div>
      <table v-if="saldo && saldo.length" class="lim__tabela" data-testid="lim-saldo-tabela">
        <thead>
          <tr>
            <th scope="col">{{ t('saldoColunas.limite') }}</th>
            <th scope="col">{{ t('saldoColunas.janela') }}</th>
            <th scope="col">{{ t('saldoColunas.maximo') }}</th>
            <th scope="col">{{ t('saldoColunas.consumido') }}</th>
            <th scope="col">{{ t('saldoColunas.restante') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in saldo" :key="s.limite" :data-testid="`lim-saldo-${s.limite}`">
            <td>{{ s.descricao }}</td>
            <td>{{ t('periodo', { inicio: dataBr(s.janela.inicio), fim: dataBr(s.janela.fim) }) }}</td>
            <td>{{ valorSaldo(s, s.maximo) }}</td>
            <td>
              {{ s.motivoNaoApurado ? t(`naoApurado.${s.motivoNaoApurado}`) : valorSaldo(s, s.consumido) }}
            </td>
            <td>{{ valorSaldo(s, s.restante) }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else-if="saldo" data-testid="lim-saldo-vazio">{{ t('saldoVazio') }}</p>
    </div>
  </section>
</template>

<style scoped>
.lim,
.lim__cartao {
  display: flex;
  flex-direction: column;
  gap: var(--sgh-espaco-2);
}
.lim__linha {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sgh-espaco-2);
  align-items: flex-end;
}
.lim__marca {
  display: flex;
  gap: var(--sgh-espaco-1);
  align-items: center;
}
.lim__ajuda {
  color: var(--sgh-texto-secundario);
}
.lim__erro {
  color: var(--sgh-alerta);
}
.lim__cartao {
  padding: var(--sgh-espaco-2);
  border: 1px solid var(--sgh-borda);
}
.lim__tabela {
  width: 100%;
  border-collapse: collapse;
}
.lim__tabela th,
.lim__tabela td {
  text-align: left;
  padding: var(--sgh-espaco-1);
  border-bottom: 1px solid var(--sgh-borda);
}
</style>
