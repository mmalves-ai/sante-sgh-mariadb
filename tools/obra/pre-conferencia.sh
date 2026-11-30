#!/usr/bin/env bash
# Pré-conferência L0 (conector/sante_conector/pre_conferencia.py): a "cebola" de restrições da cauda num rascunho
# descartável. Só contagens. Uso (com o lock pesado e 15 GiB livres):
#   flock -o sante-sgh-dados/obra/pesado.lock tools/obra/pre-conferencia.sh --ref ensaio_pc8 --rascunho l0pc \
#     --limite 50000 --saida /saida/pre-conferencia [--so T1,T2]
# A saída /saida é CONECTOR_SAIDA_DIR (padrão sante-sgh-dados/obra/recusas/f3). Senhas nunca impressas.
set -euo pipefail
AQUI=$(cd "$(dirname "$0")/../../conector" && pwd)
RAIZ=$(cd "$AQUI/.." && pwd)
ENV_PRINCIPAL=${ENV_PRINCIPAL:-/home/mmalves/workspace/redesante/sante-sgh/.env}
DADOS=/home/mmalves/workspace/redesante/sante-sgh-dados
SAIDA=${CONECTOR_SAIDA_DIR:-$DADOS/obra/recusas/f3}
FICHA=$(sha256sum "$AQUI/Dockerfile" | cut -c1-16)
IMG=sante-sgh-conector:dev-$FICHA
docker image inspect "$IMG" >/dev/null 2>&1 || docker build -q --label "sante.dockerfile=$FICHA" -t "$IMG" "$AQUI" >/dev/null
CONECTOR_MARIADB_SENHA=${CONECTOR_MARIADB_SENHA:-$(grep '^MARIADB_SENHA=' "$ENV_PRINCIPAL" | cut -d= -f2-)}
SIM=$DADOS/segredos/fb-prontocardio.env
FB_SIM_LEITOR_USUARIO=$(grep '^FB_SIM_LEITOR_USUARIO=' "$SIM" | cut -d= -f2-)
FB_SIM_LEITOR_SENHA=$(grep '^FB_SIM_LEITOR_SENHA=' "$SIM" | cut -d= -f2-)
export CONECTOR_MARIADB_SENHA FB_SIM_LEITOR_USUARIO FB_SIM_LEITOR_SENHA
exec docker run --rm --name sante-sgh-preconf --user 0:0 --network sante-sgh-conector-int \
  -v "$SAIDA:/saida" -v "$AQUI/sante_conector:/app/sante_conector:ro" -v "$AQUI/mapa:/app/mapa:ro" \
  -v "$RAIZ/db/migracoes:/app/db/migracoes:ro" \
  -e CONECTOR_MARIADB_SENHA -e FB_SIM_LEITOR_USUARIO -e FB_SIM_LEITOR_SENHA \
  -e CONECTOR_GRAVADORES=1 -e CONECTOR_MAX_PARALELO=1 -e CONECTOR_FAIXA=0 -e CONECTOR_REPROCESSAR_RECUSADAS=1 \
  --entrypoint python3 "$IMG" -s -m sante_conector.pre_conferencia "$@"
