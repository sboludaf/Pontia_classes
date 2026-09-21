#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export AWS_REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-eu-west-1}}"
export LAB_NAME="${LAB_NAME:-usuarios_cdk}"
export AWS_PAGER=""
if [[ ! "$LAB_NAME" =~ ^[a-z][a-z0-9_]{0,19}$ ]]; then
  echo 'LAB_NAME debe comenzar por letra minúscula, contener a-z, 0-9 o _, y tener como máximo 20 caracteres.' >&2
  exit 1
fi
if [[ "$AWS_REGION" != 'eu-west-1' ]]; then
  echo 'Este laboratorio se ha preparado para eu-west-1 y el perfil de inferencia europeo.' >&2
  exit 1
fi
command -v aws >/dev/null
command -v node >/dev/null
node -e 'if(Number(process.versions.node.split(".")[0])<22) throw Error("Se necesita Node.js >=22")'
account=$(aws sts get-caller-identity --query Account --output text)
export CDK_DEFAULT_ACCOUNT="$account"
echo "Cuenta: $account; región: $AWS_REGION; laboratorio: $LAB_NAME; modo: ${LAB_MODE:-full}"
aws bedrock get-inference-profile --inference-profile-identifier eu.amazon.nova-micro-v1:0 --query status --output text
aws bedrock-agentcore-control list-harnesses --max-results 1 --query 'length(harnesses)' --output text >/dev/null
npm ci
npm run check
npm test
npx cdk synth --strict --quiet
# Bootstrap es infraestructura compartida; no se elimina al destruir el laboratorio.
npx cdk bootstrap "aws://$account/$AWS_REGION"
npx cdk diff --no-change-set
npx cdk deploy --require-approval never --outputs-file "outputs-${LAB_NAME}.json"
if [[ "${LAB_MODE:-full}" != 'support' ]]; then
  npm run smoke
else
  npm run smoke:base
  echo "Base preparada. Consulta outputs-${LAB_NAME}.json para crear Gateway, Memory y Harness por consola."
fi
