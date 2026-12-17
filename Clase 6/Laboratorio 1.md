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

### Paso 1. Elige desde dónde vas a ejecutar los comandos

Elige **una sola ruta**. Las tres usan **Python 3.12** y, después, los mismos pasos 2–10. Los recursos se crean en AWS también si trabajas desde tu ordenador.

#### Opción A. Tu ordenador (Mac, Linux o Windows con WSL 2)

1. Ten instalados **Git**, **AWS CLI v2**, **Node.js 22** (incluye npm), **Python 3.12** y **Docker**. En Mac, abre Docker Desktop o arranca el motor que ya uses. En Linux, Docker debe estar arrancado y accesible desde tu usuario. Si usas Ubuntu 24.04 y falta el soporte para entornos virtuales, instala el paquete `python3.12-venv`. En Windows, usa la terminal Linux de WSL 2, habilita la integración de Docker Desktop con tu distribución y guarda el proyecto en tu carpeta Linux, no en `/mnt/c`.
2. En Mac, Linux o WSL 2, abre **Bash** para pegar los bloques de esta guía. Usa esa misma terminal hasta terminar:

```bash
bash
```

3. Comprueba las herramientas y el espacio:

```bash
git --version &&
aws --version &&
node --version &&
npm --version &&
python3.12 --version &&
docker info --format 'Docker activo ({{.OSType}}/{{.Architecture}})' &&
df -h "$HOME" &&
docker system df
```

> **✅ Resultado:** ves las versiones y `Docker activo`. Deja varios GB libres para las imágenes y temporales de compilación. Docker Desktop usa un disco virtual con su propio límite: revisa también **Settings → Resources** si se queda sin espacio aunque al equipo le sobre disco.

Si Docker muestra `arm64` o `aarch64` (por ejemplo, un Mac con Apple Silicon), usa la imagen de compilación x86-64 para que el paquete de OpenSearch coincida con la arquitectura de la Lambda. Hazlo en la misma terminal:

```bash
export DOCKER_DEFAULT_PLATFORM=linux/amd64
```

Si tu motor no ejecuta imágenes AMD64, activa la emulación en el propio motor antes de pasar al paso 5. Con Colima, monta la carpeta de trabajo de tu usuario con permiso de escritura si la personalizaste.

4. Identifícate con **tu propio acceso** a la cuenta de prácticas. Si usáis [AWS IAM Identity Center (SSO)](https://docs.aws.amazon.com/es_es/cli/latest/userguide/cli-configure-sso.html), ejecuta esto **solo la primera vez**. La CLI te pedirá la URL y región del portal SSO que os dio el docente, la cuenta de prácticas y el rol autorizado. El perfil local se llamará `pontia-lab`:

```bash
aws configure sso --profile pontia-lab
```

5. Inicia sesión y selecciona el perfil para los comandos siguientes. Si el docente os ha dado otro perfil autorizado, usa su nombre en vez de `pontia-lab`. No uses claves de otro alumno ni pegues secretos en el repositorio.

```bash
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
export AWS_PROFILE=pontia-lab
aws sso login --profile "$AWS_PROFILE" &&
export LAB_WORKDIR="$HOME/pontia-clase6" &&
export LAB_PYTHON=python3.12
```

Si tu perfil usa otro método autorizado en vez de SSO, omite solo el comando `aws sso login`; conserva las dos últimas líneas como comandos independientes y comprueba la cuenta en el bloque común.

#### Opción B. CloudShell (opcional)

Entra en tu cuenta de prácticas, selecciona **Irlanda (eu-west-1)** y abre **CloudShell**. Usa la sesión de consola, sin configurar otro perfil. En CloudShell se ha observado un error `ENOSPC` (sin espacio) al descargar/descomprimir una imagen SAM en Docker, incluso usando `/tmp`. Si ocurre, sigue la **opción A** (o la **C** si te han asignado una EC2); mover el repositorio a `/tmp` no amplía el almacenamiento de Docker.

```bash
if ! command -v python3.12 >/dev/null 2>&1; then
  sudo dnf install -y python3.12
fi
python3.12 --version &&
export LAB_WORKDIR=/tmp/pontia-clase6 &&
export LAB_PYTHON=python3.12
```

Si el comando no muestra `Python 3.12.x` o falla la instalación, usa la opción A; no cambies el Python del sistema. Aquí usamos `/tmp` porque la carpeta personal de CloudShell tiene [1 GB de espacio persistente](https://docs.aws.amazon.com/cloudshell/latest/userguide/vm-specs.html). Docker ya está disponible. Conserva la sesión hasta terminar: los archivos de `/tmp` no son persistentes.

#### Opción C. EC2 de prácticas con Session Manager (solo si te han dado acceso)

Usa esta opción únicamente si el docente te ha asignado acceso personal a una EC2 preparada para el laboratorio. En la consola de AWS abre **Systems Manager → Session Manager → Start session**, selecciona tu instancia y abre Bash si la sesión no lo usa ya. No uséis una sesión o un usuario de sistema `ssm-user` compartido entre alumnos y docente: la caché de SSO queda en el directorio personal. No compartáis credenciales ni copiéis la caché.

Estos comandos son para la máquina de prácticas **Amazon Linux 2023 x86_64**. Si faltan Python 3.12 o Node.js 22 con npm y tienes permiso para instalar paquetes, ejecuta:

```bash
sudo dnf install -y python3.12 nodejs22 nodejs22-npm
```

Comprueba las versiones y que Docker está activo. No sustituyas `/usr/bin/python3`: [Amazon Linux lo usa para sus propias herramientas](https://docs.aws.amazon.com/linux/al2023/ug/python.html).

```bash
git --version &&
aws --version &&
node --version &&
npm --version &&
python3.12 --version &&
docker info --format 'Docker activo ({{.OSType}}/{{.Architecture}})' &&
df -h "$HOME" &&
docker system df
```

Si todavía no existe tu perfil autorizado `pontia-lab`, configúralo una sola vez con la URL y región de SSO, cuenta y rol que te haya indicado el docente:

```bash
aws configure sso --profile pontia-lab --use-device-code
```

Inicia sesión con **tu propio acceso**. Abre en tu navegador el enlace que muestra AWS CLI y autoriza el código tú mismo; no lo compartas. Estos comandos evitan que la CLI use el rol de la propia EC2 en lugar de tu perfil:

```bash
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SECURITY_TOKEN
export AWS_PROFILE=pontia-lab
export AWS_EC2_METADATA_DISABLED=true
aws sso login --profile "$AWS_PROFILE" --use-device-code &&
export LAB_WORKDIR="$HOME/pontia-clase6" &&
export LAB_PYTHON=python3.12
```

> **✅ Resultado:** SSO confirma la sesión. Pasa al bloque común y verifica la cuenta y el rol antes de desplegar.

#### Bloque común: comprueba la cuenta y baja el repositorio

```bash
export AWS_REGION=eu-west-1
export AWS_DEFAULT_REGION="$AWS_REGION"
aws sts get-caller-identity --query '{Cuenta:Account,Rol:Arn}' --output table
```

Confirma que la cuenta y el rol coinciden con los que te ha asignado el docente. Si no coinciden o el comando falla, **no sigas**. Si coinciden, pega este bloque. Clona el repositorio la primera vez y hace `git pull` si ya lo tienes:

```bash
mkdir -p "${LAB_WORKDIR:?Elige una opción del paso 1}/tmp"
export TMPDIR="$LAB_WORKDIR/tmp"
export npm_config_cache="$LAB_WORKDIR/npm"
export JSII_RUNTIME_PACKAGE_CACHE=disabled

if [ -d "$LAB_WORKDIR/Pontia_classes/.git" ]; then
  git -C "$LAB_WORKDIR/Pontia_classes" pull --ff-only
else
  git clone --depth 1 --filter=blob:none --sparse https://github.com/sboludaf/Pontia_classes.git "$LAB_WORKDIR/Pontia_classes" &&
  git -C "$LAB_WORKDIR/Pontia_classes" sparse-checkout set 'Clase 6'
fi
```

### Paso 2. Instala las dependencias en un entorno Python 3.12

Usa `.venv312`, aunque ya tengas una carpeta `.venv` de un intento anterior. No actives el entorno antiguo. Este bloque hace que tanto `python` como el `python3` de CDK se resuelvan dentro del entorno Python 3.12, sin tocar el Python del sistema.

```bash
cd "$LAB_WORKDIR/Pontia_classes/Clase 6/clase6_lab1" &&
"$LAB_PYTHON" -m venv .venv312 &&
source .venv312/bin/activate &&
python -c 'import sys; assert sys.version_info[:2] == (3, 12), sys.version' &&
python --version &&
python -m pip install -r requirements.txt &&
npm install --prefix "$LAB_WORKDIR/cdk-cli" aws-cdk@2.1149.0 &&
export PATH="$LAB_WORKDIR/cdk-cli/node_modules/.bin:$PATH" &&
cdk --version
```

> **✅ Resultado:** Python muestra **3.12.x** y CDK **2.1149.0**. Si más adelante ves `build-python3.13` en la salida de Docker, no cambies tu Python: esa imagen empaqueta el recurso auxiliar de OpenSearch, no ejecuta el CDK del alumno.

### Paso 3. Comprueba que la cuenta está preparada para CDK

```bash
aws cloudformation describe-stacks --stack-name CDKToolkit --query 'Stacks[0].StackStatus' --output text
```

Si ves `CREATE_COMPLETE` o `UPDATE_COMPLETE`, sigue. Si el stack no existe o sale `AccessDenied`, avisa al docente. No necesitas escribir ningún ID de cuenta.

### Paso 4. Ponle nombre a tu laboratorio

Escribe el identificador corto que te ha dado el docente, por ejemplo `07`. Solo se introduce una vez. Si compartís la misma cuenta AWS, cada alumno necesita un identificador distinto aunque cada uno ejecute los comandos desde su propio entorno.

```bash
unset LAB
if read -r -p "Tu identificador de alumno: " ALUMNO && [[ $ALUMNO =~ ^[a-z0-9]{2,8}$ ]]; then
  export LAB="rag-lab-${ALUMNO}"
  echo "Tu laboratorio: ${LAB}"
else
  echo "Usa de 2 a 8 minúsculas o números y repite este paso."
fi
```

### Paso 5. Despliega un stack cada vez

Primero prepara las plantillas una sola vez. Esto **no crea recursos en AWS**. CDK guarda las plantillas en su carpeta por defecto y `cdk_lab` las reutiliza en los pasos siguientes.

```bash
test -n "$LAB" &&
cdk synth --quiet \
  -c lab_name="$LAB" -c region="$AWS_DEFAULT_REGION" \
  -c upload_frontend=true -c public_demo=true \
  -c "demo_expires_at=$(($(date +%s) + 10800))" &&
cdk_lab() { test -n "$LAB" && cdk --app cdk.out "$@"; }
```

Ejecuta **un bloque cada vez** y espera a que termine antes de pasar al siguiente. En cada bloque añades un stack a los que ya has desplegado. Si CDK indica que los anteriores no tienen cambios, es correcto. Si un bloque falla, detente ahí.

#### 5.1. Storage

```bash
cdk_lab deploy "${LAB}-storage"
```

> **✅ Resultado:** se crean el bucket de documentos y las tablas de DynamoDB.

#### 5.2. Storage + Knowledge Base

```bash
cdk_lab deploy "${LAB}-storage" "${LAB}-kb"
```

> **✅ Resultado:** aparecen `KnowledgeBaseId` y `DataSourceId`. OpenSearch puede tardar varios minutos.

#### 5.3. Storage + Knowledge Base + Lambda

```bash
cdk_lab deploy "${LAB}-storage" "${LAB}-kb" "${LAB}-lambdas"
```

> **✅ Resultado:** aparecen las funciones de subida y consulta.

#### 5.4. Storage + Knowledge Base + Lambda + API

```bash
cdk_lab deploy "${LAB}-storage" "${LAB}-kb" "${LAB}-lambdas" "${LAB}-api"
```

> **✅ Resultado:** el stack de API muestra `ApiEndpoint`.

#### 5.5. Storage + Knowledge Base + Lambda + API + frontend

```bash
cdk_lab deploy "${LAB}-storage" "${LAB}-kb" "${LAB}-lambdas" "${LAB}-api" "${LAB}-frontend"
```

> **✅ Resultado:** CloudFront termina y el stack de frontend muestra `FrontendUrl`. La demo acepta consultas durante tres horas desde que preparaste las plantillas.

### Paso 6. Abre la web

Cuando termine el despliegue, abre la URL `FrontendUrl` que aparece en la terminal. También la encontrarás en **CloudFormation → tu stack `frontend` → Outputs**. Deberías ver **RAG Lab**, con las secciones para subir el PDF y hacer preguntas.

### Paso 7. Sube un PDF y espera a que se indexe

1. En la web, elige `data/pontia-example-vx17.pdf` de la carpeta del laboratorio. Si trabajas en local, la ruta parte de `~/pontia-clase6/Pontia_classes/Clase 6/clase6_lab1/`. Si trabajas desde CloudShell o EC2, [descarga el PDF de GitHub](https://github.com/sboludaf/Pontia_classes/blob/main/Clase%206/clase6_lab1/data/pontia-example-vx17.pdf) con **Download raw file** y selecciónalo desde tu ordenador. El fichero de ejemplo no incluye datos reales.
2. Pulsa **Subir Documento** una sola vez. Si varios alumnos usan la misma web del docente, que suba el PDF solo una persona.
3. En AWS abre **Bedrock → Knowledge bases**, busca la base por el `KnowledgeBaseId` que aparece en las salidas de tu stack `kb` y entra en su **Data source → Sync history**.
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

En la misma terminal, comprueba que sigues en tu cuenta de prácticas:

```bash
aws sts get-caller-identity --query Account --output text
echo "Laboratorio a borrar: ${LAB}"
```

Solo si coinciden tu cuenta y el nombre de tu laboratorio, ejecuta el borrado:

```bash
cdk_lab destroy "${LAB}-*"
```

El borrado reutiliza las plantillas del paso 5 aunque la demo ya haya caducado. Conserva la misma terminal, el mismo `LAB` y la carpeta `cdk.out` hasta confirmar que los recursos ya no existen. En local, renueva la sesión si caducó con `aws sso login --profile "$AWS_PROFILE"`; en EC2, añade `--use-device-code`. Si cambias de terminal, recupera las variables de tu opción del paso 1 y comprueba la cuenta. No vuelvas a descargar Git si ya tienes la carpeta: ejecuta el paso 2, introduce **el mismo** identificador en el paso 4 y define de nuevo la función sin sintetizar si conservas `cdk.out`:

```bash
cdk_lab() { test -n "$LAB" && cdk --app cdk.out "$@"; }
```

Si en CloudShell perdiste `/tmp`, recupera la carpeta desde Git y avisa al docente si no puedes borrar los stacks. No cambies el nombre para intentar limpiar un despliegue anterior.

> **✅ Resultado:** CloudFormation no muestra stacks activos con el prefijo de tu laboratorio. En **OpenSearch Service → Serverless → Collections**, comprueba que la colección de tu stack `-kb` se eliminó. Si algo sigue activo o falla el borrado, avisa al docente. No borres `CDKToolkit` ni los stacks de otras personas.

---

## 🔧 Si algo falla

| Lo que ves | Qué comprobar |
| --- | --- |
| `Cloud assembly schema version mismatch` | Ejecuta `cdk --version`. Si no indica la versión del paso 2, repite ese bloque en la misma terminal. |
| Docker da error o se queda sin espacio (`ENOSPC`) | En local, comprueba `docker info`, `df -h "$LAB_WORKDIR"` y `docker system df`; revisa el límite del disco virtual si usas Docker Desktop. Si estás en ARM, confirma que aplicaste el ajuste AMD64 del paso 1. En CloudShell, `df -h /tmp` no mide el espacio del motor de Docker: si falla la imagen SAM, usa la ruta local. No borres imágenes ni volúmenes de otros proyectos. |
| AWS devuelve credenciales caducadas o una cuenta distinta | En local o EC2, vuelve a iniciar sesión con tu perfil y repite la comprobación STS del paso 1. En CloudShell, abre la sesión desde la cuenta de prácticas correcta. |
| Falta el parámetro `/cdk-bootstrap/hnb659fds/version` | Revisa que estás en la cuenta y región correctas; consulta el paso 3. |
| CloudFormation indica que falta un `export` | Comprueba que todos los stacks previos terminaron sin errores. Si alguno falló, revisa su evento en CloudFormation antes de repetir el paso 5. |
| La web devuelve 403 al abrirse | Espera a que el stack de frontend termine y abre su salida `FrontendUrl`, no la URL de S3. |
| HTTP 429 | Espera unos segundos y vuelve a intentar. En la demo compartida, no enviéis varias peticiones a la vez. El límite de tráfico no es un tope de factura. |
| La web dice que la demo ha terminado | Ha pasado la hora configurada. Si necesitas seguir, vuelve a preparar las plantillas del paso 5 y repite el bloque 5.5. Si ya no vas a usarla, borra el laboratorio. |
| Bedrock no responde o indica un error de modelo | Revisa primero `Sync history`. Luego confirma con el docente que la cuenta puede usar Titan Text Embeddings V2 y el perfil `eu.amazon.nova-2-lite-v1:0`. La respuesta debe citar el PDF, no mostrar solo que existe. |

## 🎓 Resultado final

Has desplegado la cadena completa con CDK y distinguido tres cosas: **archivo subido**, **archivo indexado** y **respuesta respaldada por una fuente**. El ejercicio termina cuando has comprobado ambas preguntas y retirado tus recursos.
