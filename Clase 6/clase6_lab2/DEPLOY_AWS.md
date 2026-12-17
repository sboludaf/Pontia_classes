# Despliegue AWS con CDK

Este laboratorio aprovisiona una **VPC** (el equivalente de una VNet en AWS), un
ALB público, dos servicios ECS Fargate, imágenes en ECR y PostgreSQL 16 en RDS.

```text
Internet -> ALB público :80 -> /api/*, /health -> backend ECS :8000
                            -> resto           -> frontend ECS/Nginx :80
                                                        |
                                    backend -- IAM/TLS --> RDS PostgreSQL :5432

VPC (2 zonas): 2 subredes públicas (ALB + tareas ECS)
               2 subredes aisladas (solo RDS, sin salida a internet)
```

Las tareas ECS reciben IP pública para descargar imágenes de ECR, consultar
servicios AWS y enviar logs sin pagar un NAT Gateway. Los security groups del
frontend y backend **solo admiten tráfico entrante del ALB**; el de RDS admite
el backend y el job efímero de bootstrap, nada más.
La base de datos no recibe IP pública. La web llama a `/api/` en el mismo
origen: el ALB dirige esas rutas directamente al backend, mientras que Compose
local mantiene su proxy Nginx habitual.

El backend **no recibe contraseña de base de datos**. Su rol de tarea ECS
autoriza `rds-db:connect` exclusivamente como `lottery_app`; cada nueva conexión
firma un token IAM de 15 minutos y verifica el certificado TLS de RDS. Un job
Fargate efímero, ejecutado por CloudFormation antes de actualizar el servicio,
crea ese usuario PostgreSQL y sus permisos. Solo ese job obtiene la contraseña
maestra desde Secrets Manager. RDS conserva un secreto de administración,
pero la API no puede leerlo.

## Requisitos

- Docker en ejecución, Python 3.12+, Node.js y AWS CDK CLI v2 (`npm install -g aws-cdk`).
- AWS CLI configurada con una cuenta/región y permisos para bootstrap,
  CloudFormation, VPC, ECS, ECR, ALB, RDS, Secrets Manager, IAM y CloudWatch.
- Elegir una región con RDS PostgreSQL 16 e instancia `db.t4g.small`
  disponible; los ejemplos usan `eu-west-1`.

Desde `Clase 6/clase6_lab2`:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-cdk.txt
export AWS_PROFILE=tu-perfil
export AWS_DEFAULT_REGION=eu-west-1

aws sts get-caller-identity
cdk bootstrap "aws://$(aws sts get-caller-identity --query Account --output text)/$AWS_DEFAULT_REGION"
cdk synth
cdk deploy LotteryLab
```

`cdk deploy` construye las dos imágenes Docker y las publica automáticamente
como *image assets* en el repositorio **ECR del bootstrap de CDK**; no requiere
crear repositorios ECR propios ni ejecutar `docker push`. La salida `FrontendUrl`
abre la web y `ApiUrl` prueba la API; `/health` responde si el backend puede
conectar con PostgreSQL. RDS puede tardar varios minutos en aprovisionarse.
Cambios en el código de las imágenes se publican con otro `cdk deploy`.
CDK compila las imágenes para `linux/amd64` y configura Fargate en `X86_64`,
incluso si el ordenador de despliegue es un Mac con Apple Silicon.

El secreto maestro se genera en Secrets Manager y se entrega exclusivamente al
job de bootstrap, no a la tarea de la API ni a `cdk.json`/`.env`. El backend
utiliza `PG_AUTH_MODE=iam`, `PGUSER=lottery_app`, `PGSSLMODE=verify-full` y la
CA oficial de RDS incluida en la imagen. `docker compose` local mantiene el
modo `password` de manera independiente.
`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` y `DB_SSLMODE` son
opciones locales de Compose: en AWS se configuran sus equivalentes `PG*` en
la tarea ECS, sin inyectar `PGPASSWORD` al backend.
`BACKEND_HOST`/`BACKEND_PORT` solo se usan en Compose; en AWS el ALB encamina
`/api/*` al backend sin depender del DNS del contenedor.

## Límites y costes

**Es una demo pública por HTTP y sin autenticación.** Cualquiera con la URL
puede ver, modificar o borrar los mismos datos. Antes de utilizar datos reales,
añade HTTPS (dominio + certificado ACM), autenticación/autorización, aislamiento
de usuarios y migraciones versionadas; no expongas esta demo como aplicación
de producción.

ALB, Fargate, RDS, IPv4 públicas, logs, secretos, almacenamiento y snapshots
pueden generar cargos incluso con una sola tarea por servicio. IAM DB auth
necesita memoria adicional: la instancia usa `db.t4g.small` en vez de
`db.t4g.micro`, con un coste mayor. La actualización de clase puede reiniciar
RDS durante varios minutos. La instancia
RDS es de una AZ (sin alta disponibilidad Multi-AZ). No hay NAT Gateway.
Las copias automáticas de RDS duran 7 días y la eliminación del stack deja
una snapshot final para no perder datos accidentalmente.

Para retirar los servicios cuando ya no los necesites:

```sh
cdk destroy LotteryLab
```

La snapshot final y los recursos compartidos del bootstrap pueden seguir
generando costes; revisa su conservación/eliminación por separado en AWS.
El despliegue CDK no altera el entorno de `docker compose` local.

## Comprobaciones locales

```sh
python -m unittest -v test_cdk test_iam_bootstrap
docker build --platform linux/amd64 --build-arg NGINX_CONFIG=aws.conf.template -t lottery-frontend frontend
docker build --platform linux/amd64 -t lottery-backend backend
docker run --rm --platform linux/amd64 lottery-frontend nginx -t
docker run --rm --platform linux/amd64 lottery-backend python -m unittest discover -s tests -v
```
