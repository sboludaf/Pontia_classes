# Laboratorio 1: RAG con Bedrock Knowledge Bases (AWS CDK)

## 📋 Qué vas a hacer

Vas a desplegar una web que responde preguntas sobre un PDF. Primero subes el archivo; después esperas a que Bedrock lo indexe; por último, compruebas que la respuesta cita el documento correcto.

> **Antes de empezar:** usa solo tu cuenta de prácticas y documentos ficticios, sin datos personales ni material privado. La web de este ejercicio se abre sin login hasta la hora que configures. OpenSearch Serverless puede seguir generando coste aunque la web deje de aceptar peticiones: **haz la limpieza del último paso**.

## 🏗️ Qué se despliega

| Stack | ¿Para qué sirve? |
| --- | --- |
| `storage` | S3 guarda los PDF. DynamoDB registra documentos y consultas. |
| `kb` | Bedrock Knowledge Bases lee S3, Titan Text Embeddings V2 genera los vectores y OpenSearch Serverless los indexa. |
| `lambdas` | Una función sube el PDF e inicia la ingesta. Otra consulta la base y guarda la respuesta. |
| `api` | API Gateway conecta la web con las funciones. |
| `frontend` | S3 privado guarda la web. CloudFront la publica por HTTPS. |

```text
PDF → Web → API Gateway → Lambda → S3 → Bedrock Knowledge Bases → OpenSearch
Pregunta → Web → API Gateway → Lambda → Bedrock (recupera y genera) → respuesta y cita
```

Reserva unos **20–30 minutos** para el despliegue. OpenSearch y CloudFront pueden tardar más que el resto.

---

## 📚 Despliegue paso a paso

### Paso 1. Abre la carpeta del laboratorio

**Si usas CloudShell (no necesitas instalar Docker en tu ordenador):** entra en la cuenta de prácticas, selecciona **Irlanda (eu-west-1)** y abre **CloudShell**. Primero prepara la carpeta temporal y comprueba la cuenta:

```bash
export AWS_DEFAULT_REGION=eu-west-1
aws sts get-caller-identity --query '{Cuenta:Account,Rol:Arn}' --output table
export LAB_WORKDIR="$(mktemp -d /tmp/pontia-clase6.XXXXXX)"
mkdir -p "$LAB_WORKDIR/tmp"
export TMPDIR="$LAB_WORKDIR/tmp"
export npm_config_cache="$LAB_WORKDIR/npm"
export JSII_RUNTIME_PACKAGE_CACHE=disabled
export LAB_PYTHON=python3
```

Si la cuenta no coincide con la asignada, detente. Después, elige **una** de estas dos formas de descargar el código.

**Desde S3 (cuenta de clase IA0526).** Si estás en IA0526 y tu rol puede leer el bucket privado, copia el bloque tal cual. La ruta se calcula con el ID de tu sesión de AWS:

```bash
LAB_ACCOUNT="$(aws sts get-caller-identity --query Account --output text)" &&
  LAB_S3_URI="s3://pontia-ia0526-labs-${LAB_ACCOUNT}-euw1/clase-06/pontia-clase6-lab1-30bbc04.zip" &&
  aws s3 cp "$LAB_S3_URI" "$LAB_WORKDIR/laboratorio.zip" --region eu-west-1 --only-show-errors &&
  unzip -q "$LAB_WORKDIR/laboratorio.zip" -d "$LAB_WORKDIR" &&
  cd "$LAB_WORKDIR/clase6_lab1"
```

El ZIP lleva el código y el PDF de ejemplo. No lleva credenciales, dependencias instaladas ni `cdk.out`. Si estás en otra cuenta, usa GitHub directamente. Si S3 devuelve `AccessDenied`, usa también la alternativa de GitHub. No cambies los permisos del bucket.

**Desde GitHub, si no tienes acceso al ZIP:**

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/sboludaf/Pontia_classes.git "$LAB_WORKDIR/repo" &&
  git -C "$LAB_WORKDIR/repo" sparse-checkout set 'Clase 6' &&
  cd "$LAB_WORKDIR/repo/Clase 6/clase6_lab1"
```

Comprueba que estás en la carpeta correcta y que hay espacio para Docker:

```bash
df -h "$HOME" /tmp /var/lib/docker
ls cdk.json cdk_app.py requirements.txt
```

> **✅ Resultado:** ves los tres archivos y tienes espacio libre en `/tmp` y en `/var/lib/docker`. CloudShell tiene [1 GB de almacenamiento persistente en `$HOME`](https://docs.aws.amazon.com/cloudshell/latest/userguide/vm-specs.html). Por eso el código, el entorno Python, la caché y `cdk.out` se quedan en `/tmp`, que es temporal. El ajuste de JSII evita que CDK intente usar una caché que CloudShell puede rechazar por los permisos de su directorio padre.

Mantén abierta esa sesión hasta terminar. Si la sesión se pierde, comprueba los stacks en CloudFormation antes de volver a desplegar. Si Docker da `no space left on device` o no está operativo, avisa al docente antes de repetir el despliegue.

**Si usas tu terminal local:** desde la raíz de tu copia del repositorio:

```bash
export LAB_PYTHON=python3.12
cd 'Clase 6/clase6_lab1'
ls cdk.json cdk_app.py requirements.txt
```

> **✅ Resultado:** ves los tres archivos. Si no aparecen, no ejecutes CDK todavía.

### Paso 2. Comprueba qué cuenta vas a usar

En **CloudShell**, CDK usa la cuenta y el rol con los que abriste la consola. En **local**, usa las credenciales de esa terminal: por ejemplo, el perfil indicado por el docente mediante `AWS_PROFILE`. Entrar en AWS desde el navegador no cambia la sesión de tu terminal local. No pegues credenciales ni uses la cuenta de administración de la organización.

```bash
export AWS_DEFAULT_REGION=eu-west-1
aws sts get-caller-identity --query '{Cuenta:Account,Rol:Arn}' --output table
```

> **✅ Resultado:** la cuenta coincide con la asignada para tu laboratorio. Si no coincide o la sesión ha caducado, detente y cambia de cuenta.

No escribas el ID de la cuenta en `cdk.json` ni en `cdk deploy`. En esta guía solo se pasa explícitamente a `cdk bootstrap` cuando es la primera vez en esa cuenta y región. Mantén el mismo perfil al desplegar y al limpiar.

### Paso 3. Prepara Python, Node y Docker

Los comandos siguientes son para Bash. Si tu terminal usa otro intérprete, abre Bash antes de copiarlos.

```bash
"$LAB_PYTHON" --version
node --version
npm --version
docker info
```

Si alguno falla, prepara esa dependencia. Para que Docker funcione en local, abre Docker Desktop o arranca tu entorno de contenedores antes de ejecutar CDK. Después:

```bash
"$LAB_PYTHON" -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npx --yes --package aws-cdk@2.1149.0 cdk --version
```

> **✅ Resultado:** la CLI muestra la versión **2.1149.0**. En local se usa Python 3.12. En CloudShell usa el `python3` preinstalado (3.13 en el entorno probado). Las dependencias fijadas son `aws-cdk-lib==2.279.0` y `cdklabs.generative-ai-cdk-constructs==0.1.323`.

### Paso 4. Comprueba el bootstrap de CDK

```bash
aws cloudformation describe-stacks --stack-name CDKToolkit \
  --query 'Stacks[0].StackStatus' --output text
```

Si el stack existe y está en `CREATE_COMPLETE` o `UPDATE_COMPLETE`, **no hagas bootstrap otra vez**. Si AWS indica que no existe y el docente ha autorizado prepararlo en esa cuenta:

```bash
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
npx --yes --package aws-cdk@2.1149.0 cdk bootstrap "aws://${ACCOUNT_ID}/eu-west-1"
```

> **✅ Resultado:** aparece `CDKToolkit` en CloudFormation. Si aparece «Access denied», pide al docente que lo revise; no cambies tu rol ni despliegues en otra cuenta.

### Paso 5. Pon nombre a tu laboratorio y sintetiza

Usa el **identificador único que te ha asignado el docente**, de 2 a 8 letras minúsculas o números. No uses tu nombre completo. Los laboratorios `rag-lab-example` y `rag-lab-cloudshell` están reservados para el docente.

En la misma terminal Bash donde activaste el entorno virtual, pega el bloque y escribe tu identificador cuando lo pida:

```bash
unset LAB LAB_ACCOUNT
CDK=(npx --yes --package aws-cdk@2.1149.0 cdk)

lab_cdk() {
  local actual
  if ! [[ ${LAB:-} =~ ^rag-lab-a[a-z0-9]{2,8}$ ]] || [[ ${LAB:-} == rag-lab-aexample ]]; then
    printf '%s\n' 'No hay un nombre de alumno válido. Vuelve al paso 5.' >&2
    return 1
  fi
  actual=$(aws sts get-caller-identity --query Account --output text) || return 1
  if [[ $actual != "${LAB_ACCOUNT:-}" ]]; then
    printf '%s\n' 'Ha cambiado la cuenta de AWS. No continúes hasta volver a la cuenta de prácticas.' >&2
    return 1
  fi
  "${CDK[@]}" "$@"
}

if ! read -r -p 'Identificador de alumno asignado: ' ALUMNO ||
   ! [[ $ALUMNO =~ ^[a-z0-9]{2,8}$ ]] || [[ $ALUMNO == example ]]; then
  printf '%s\n' 'Identificador vacío, no válido o reservado. Repite el paso 5.' >&2
elif LAB_ACCOUNT=$(aws sts get-caller-identity --query Account --output text); then
  LAB="rag-lab-a${ALUMNO}"
  DEMO_MINUTES=180   # Ajusta al tiempo de tu práctica (1–480 minutos).
  DEMO_EXPIRES_AT=$(python -c 'import sys,time; print(int(time.time()) + int(sys.argv[1])*60)' "$DEMO_MINUTES")
  CONTEXTO=(-c "lab_name=$LAB" -c region=eu-west-1 -c upload_frontend=true \
    -c public_demo=true -c "demo_expires_at=$DEMO_EXPIRES_AT")
  lab_cdk synth "${CONTEXTO[@]}" --output "cdk.out/$LAB" --quiet &&
    lab_cdk ls --app "cdk.out/$LAB"
fi
```

> **✅ Resultado:** si te asignaron `07`, salen cinco stacks bajo `rag-lab-a07-`: `storage`, `kb`, `lambdas`, `api` y `frontend`. `synth` no crea recursos en AWS. No cambies de cuenta ni de nombre entre pasos. Conserva `cdk.out/$LAB` para el despliegue y la limpieza.

La caducidad se fija en este momento. Asegúrate de que cubre tanto el despliegue como la prueba. El modo sin login es explícito y solo se utiliza en la demo de clase.

### Paso 6. Despliega un stack cada vez

Ejecuta cada bloque por separado. Cuando CDK te pida aprobación para los cambios de permisos, revisa que sea tu cuenta y tu laboratorio antes de aceptar. Si un bloque falla, no continúes con el siguiente.

#### 6.1. Almacenamiento

```bash
lab_cdk deploy --app "cdk.out/$LAB" --exclusively "${LAB}-storage"
```

> **✅ Resultado:** se crean el bucket de documentos y las dos tablas de DynamoDB.

#### 6.2. Base de conocimiento

```bash
lab_cdk deploy --app "cdk.out/$LAB" --exclusively "${LAB}-kb"
```

> **✅ Resultado:** CloudFormation muestra `KnowledgeBaseId` y `DataSourceId`. La colección de OpenSearch y el índice pueden tardar varios minutos en crearse.

#### 6.3. Funciones Lambda

```bash
lab_cdk deploy --app "cdk.out/$LAB" --exclusively "${LAB}-lambdas"
```

> **✅ Resultado:** aparecen las funciones de subida y consulta.

#### 6.4. API Gateway

```bash
lab_cdk deploy --app "cdk.out/$LAB" --exclusively "${LAB}-api"
```

> **✅ Resultado:** el stack termina correctamente y muestra `ApiEndpoint`. **Espera antes de publicar la web:** el frontend usa los datos de este stack.

#### 6.5. Frontend

```bash
lab_cdk deploy --app "cdk.out/$LAB" --exclusively "${LAB}-frontend"
```

> **✅ Resultado:** después del despliegue de CloudFront aparece `FrontendUrl`. Ábrela en el navegador; deberías ver **RAG Lab**, con las secciones de subida de PDF y chat.

Si perdiste la URL, recupérala desde **CloudFormation → tu stack frontend → Outputs → FrontendUrl**. No uses la URL del bucket S3: el bucket no es público.

### Paso 7. Sube un PDF y espera a que se indexe

1. En la web, elige `data/pontia-example-vx17.pdf` de la carpeta del laboratorio. El fichero de ejemplo no incluye datos reales.
2. Pulsa **Subir Documento** una sola vez. Si varios alumnos usan la misma web del docente, que suba el PDF solo una persona.
3. En AWS abre **Bedrock → Knowledge bases**, busca la base por el `KnowledgeBaseId` del paso 6.2 y entra en su **Data source → Sync history**.
4. Espera al estado **Complete** y comprueba que no hay documentos fallidos.

> **✅ Resultado:** ves el PDF en la web y la sincronización ha terminado sin errores. «Subido» o `processing` no significa «indexado». La comprobación de indexación se hace en Bedrock, no por el texto de la lista de documentos.

Bedrock admite una sola ingesta activa por base de conocimiento y por origen de datos. Si al terminar no aparece un archivo que ya subiste, revisa primero el nombre del archivo y el origen de datos. Si hace falta, inicia **Sync** una vez y espera; no vuelvas a cargar el mismo PDF por cada intento. [Cuotas de Bedrock](https://docs.aws.amazon.com/general/latest/gr/bedrock.html).

### Paso 8. Pregunta y comprueba la cita

Si Bedrock marca **Complete** pero la consulta todavía no cita el PDF, espera unos minutos y repite solo la pregunta. Con OpenSearch Serverless, los vectores recién indexados pueden tardar en estar disponibles. No vuelvas a subir el PDF por ese motivo. [Guía de Bedrock sobre la sincronización](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-data-source-sync-ingest.html).

1. Escribe: **«¿Cada cuántos días se revisa VX-17? Responde en español y cita el documento»**.
2. Pulsa **Enviar**. La respuesta debe decir **37 días** y citar el PDF que acabas de subir. Abre el PDF y comprueba el dato.
3. Pregunta: **«¿Cuál es el precio de VX-17? Si el PDF no lo indica, di que no consta»**. El precio no aparece. Si la respuesta da una cifra, el ejercicio no queda validado.

> **✅ Resultado:** una respuesta respaldada por una cita y otra que reconoce que falta el dato. Que haya una cita no significa que el texto citado respalde cualquier afirmación.

### Paso 9. Mira las piezas en AWS

- **CloudFormation → Outputs:** identifica los nombres y los enlaces de tus recursos.
- **S3 → Bucket de documentos → `documents/`:** está el PDF original.
- **Bedrock → Sync history:** está el trabajo de indexación. En la consulta, Bedrock usa el perfil europeo de **Amazon Nova 2 Lite** para generar la respuesta.
- **DynamoDB → Explore items:** la tabla de documentos guarda el fichero y el identificador de ingesta; la tabla de consultas guarda pregunta, respuesta y citas. Su clave es `query_id` + `timestamp`.
- **CloudWatch → Log groups:** revisa los grupos de tus funciones `-upload` y `-query` si la web da error. No compartas logs que contengan información sensible.

### Paso 10. Borra tu laboratorio

Comprueba de nuevo la cuenta y el nombre del prefijo antes de destruir recursos. Usa la **misma terminal y el mismo `cdk.out/$LAB`** del paso 5. Si un stack no llegó a crearse, omite ese nombre y borra los que sí existen, en este orden:

```bash
aws sts get-caller-identity --query Account --output text
printf '%s\n' "$LAB"
lab_cdk destroy --app "cdk.out/$LAB" --exclusively "${LAB}-frontend"
lab_cdk destroy --app "cdk.out/$LAB" --exclusively "${LAB}-api"
lab_cdk destroy --app "cdk.out/$LAB" --exclusively "${LAB}-lambdas"
lab_cdk destroy --app "cdk.out/$LAB" --exclusively "${LAB}-kb"
lab_cdk destroy --app "cdk.out/$LAB" --exclusively "${LAB}-storage"
```

> **✅ Resultado:** CloudFormation no muestra stacks activos con el prefijo de tu laboratorio. En **OpenSearch Service → Serverless → Collections**, comprueba que la colección de tu stack `-kb` se eliminó. Si algo sigue activo o falla el borrado, avisa al docente. No borres `CDKToolkit` ni los stacks de otras personas.

---

## 🔧 Si algo falla

| Lo que ves | Qué comprobar |
| --- | --- |
| `Cloud assembly schema version mismatch` | Confirma que el entorno virtual está activado y usa la CLI fijada con `npx`, no una versión global vieja de `cdk`. |
| Fallo al empaquetar el índice de OpenSearch en Docker | Comprueba `docker info`. En macOS con Colima puede hacer falta un `TMPDIR` dentro de una carpeta compartida con Docker; para empaquetar para x86, usa `DOCKER_DEFAULT_PLATFORM=linux/amd64` si tu motor lo admite. Repite el paso 5. |
| Falta el parámetro `/cdk-bootstrap/hnb659fds/version` | Revisa que estás en la cuenta y región correctas; consulta el paso 4. |
| CloudFormation indica que falta un `export` | Comprueba que acabó el stack anterior. Si estás actualizando un stack, no sintetices un árbol reducido con `-c stack=…`: conserva los cinco stacks en el ensamblado. |
| La web devuelve 403 al abrirse | Espera a que el stack de frontend termine y abre su salida `FrontendUrl`, no la URL de S3. |
| HTTP 429 | Espera unos segundos y vuelve a intentar. En la demo compartida, no enviéis varias peticiones a la vez. El límite de tráfico no es un tope de factura. |
| La web dice que la demo ha terminado | Ha pasado la hora configurada. Si vais a seguir, vuelve a sintetizar con una nueva hora y actualiza el stack de Lambdas usando el ensamblado completo. Si ya no vas a usarla, borra el laboratorio. |
| Bedrock no responde o indica un error de modelo | Revisa primero `Sync history`. Luego confirma con el docente que la cuenta puede usar Titan Text Embeddings V2 y el perfil `eu.amazon.nova-2-lite-v1:0`. La respuesta debe citar el PDF, no mostrar solo que existe. |

## 🎓 Resultado final

Has desplegado la cadena completa con CDK y distinguido tres cosas: **archivo subido**, **archivo indexado** y **respuesta respaldada por una fuente**. El ejercicio termina cuando has comprobado ambas preguntas y retirado tus recursos.
