# Laboratorio 2 · Gestión de usuarios con CDK en un solo comando

## Objetivo

Reproducir el estado final del laboratorio 1 de forma automática: **tabla DynamoDB propia, dos Lambdas (lectura y escritura), roles y policies, Gateway con dos targets, Memory, Harness y endpoint `clase`**. El stack es independiente de la base compartida del aula.

## 1. Preparación

Necesitas Node.js >=22, npm, AWS CLI v2 con comandos Harness, credenciales de prácticas y región `eu-west-1`.

Desde la raíz del repositorio:

```bash
cd 'Clase 8/agentcore'
```

Usa credenciales temporales en el entorno o un perfil SSO; no las guardes en el proyecto. Cada alumno elige un `LAB_NAME` distinto, por ejemplo `ana_cdk`. No reutilices `aula`, que identifica la infraestructura compartida del laboratorio 1.

## 2. One-shot

```bash
LAB_NAME=ana_cdk LAB_MODE=full AWS_REGION=eu-west-1 bash scripts/deploy.sh
```

El comando comprueba identidad/modelo, instala las versiones del lockfile, valida código y tests, sintetiza CloudFormation, prepara CDK Bootstrap, muestra el diff, despliega y ejecuta las pruebas reales. Aplica los roles IAM de la plantilla sin una segunda pregunta interactiva (`--require-approval never`); úsalo en la cuenta de prácticas autorizada.

Espera al resultado de las pruebas, no solo a `CREATE_COMPLETE`. Se comprueban las dos Lambdas, duplicados y borrados, llamadas a ambas tools desde Harness, el estado persistido de DynamoDB y memoria de conversación. Los registros de prueba se eliminan al terminar.

**Resultado:** stack `PontiaClase8-ana-cdk`, Harness `pontia8_ana_cdk`, endpoint `clase` y archivo local `outputs-ana_cdk.json`. Si las credenciales expiran, renueva el acceso y repite con el mismo nombre y modo.

## 3. Relacionar código e interfaz

| Recurso | Código |
|---|---|
| Tabla con `alumnoId` y `usuarioId` | `UsersTable` en `lib/stack.ts` |
| Lambda lectura: get/list | `functions/read-users/index.mjs` |
| Lambda escritura: create/delete | `functions/write-users/index.mjs` |
| Esquemas MCP | `schemas/read-users.json` y `schemas/write-users.json` |
| Gateway, targets y roles | `Gateway`, `ReadTarget`, `WriteTarget` |
| Memoria y estrategias | `Memory` |
| Modelo, prompt, tools y límites | `CfnHarness` y `system-prompt.txt` |
| Endpoint y versión | `CfnHarnessEndpoint` |

Abre **CloudFormation → Resources** para localizar cada componente. Cada stack tiene su propia tabla; `alumnoId` sigue permitiendo explicar las claves compuestas. La separación por este argumento no sustituye autorización de usuarios.

Las Lambdas usan AWS SDK v3 disponible en el runtime Node.js 22 de Lambda. Los tests locales usan las dependencias fijadas del proyecto. No hacen peticiones a APIs meteorológicas ni requieren API keys.

## 4. Invocar y observar los datos

```bash
export LAB_NAME=ana_cdk
export AWS_REGION=eu-west-1
export ACTOR_ID=ana_demo
export SESSION_ID="$(node -p 'crypto.randomUUID()')"
npm run invoke -- 'Crea el usuario u001 de alumnoId ana, nombre Ana Ejemplo, email ana@example.com.'
npm run invoke -- 'Consulta el usuario u001 de alumnoId ana en DynamoDB.'
npm run invoke -- 'Lista los usuarios de alumnoId ana.'
npm run invoke -- 'Elimina el usuario u001 de alumnoId ana.'
npm run invoke -- 'Consulta otra vez u001 de alumnoId ana.'
```

Comprueba que la última consulta devuelve ausencia aunque el nombre continúe en el historial. Solo DynamoDB determina el estado actual del registro. Las operaciones create/delete son condicionadas y no sobrescriben duplicados ni simulan borrados exitosos sobre registros inexistentes.

El script imprime nombres de herramientas observadas en el stream. Mantén `SESSION_ID` para continuar el chat y genera otro UUID para una sesión nueva. `ACTOR_ID` permite recuperar preferencias extraídas de ese interlocutor.

## 5. Memoria

```bash
npm run invoke -- 'Prefiero que listes los usuarios en una tabla Markdown y respondas en español. Recuerda esta preferencia.'
npm run invoke -- '¿Qué formato prefiero?'
```

Para demostrar largo plazo, espera un registro extraído en Memory y cambia de sesión conservando el actor. Puedes ejecutar la prueba automatizada:

```bash
npm run memory-demo
```

La prueba comprueba eventos, espera hasta 5 minutos por la extracción de una preferencia de formato, abre otra sesión y comprueba que el namespace de otro actor está vacío. No equivale a demostrar aislamiento de autorización entre usuarios.

## 6. Versiones y rollback

1. Anota la versión del Harness.
2. Añade al prompt: `Termina cada respuesta con: Práctica Pontia completada.`
3. Ejecuta con el mismo `LAB_NAME`:

```bash
npm run check
npx cdk diff
npx cdk deploy --require-approval never
```

4. Se publica otra versión y `clase` pasa a ella. Prueba en una sesión nueva.
5. Para fijar una versión anterior, sustituye `1` por la versión real que quieras servir:

```bash
LAB_TARGET_VERSION=1 npx cdk diff
LAB_TARGET_VERSION=1 npx cdk deploy --require-approval never
```

Prueba con `ENDPOINT=clase` y un UUID nuevo. Para volver a la versión administrada por el stack, elimina `LAB_TARGET_VERSION` y despliega de nuevo. `DEFAULT` sigue la última versión.

El rollback cambia la configuración del agente; no recupera registros eliminados ni revierte código Lambda o targets referenciados. Para experimentar sin editar el prompt existe también `LAB_PROMPT_SUFFIX`.

## 7. Limpieza

```bash
LAB_NAME=ana_cdk LAB_MODE=full AWS_REGION=eu-west-1 npx cdk destroy
```

Elimina Harness, endpoint, Memory con sus recuerdos, Gateway/targets, Lambdas, roles, políticas y tabla **con sus datos**. La política `DESTROY` es deliberada para datos ficticios de laboratorio.

Los recursos de `PontiaClase8-aula` son independientes. CDK Bootstrap/assets son compartidos y permanecen. Revisa los grupos de logs creados automáticamente por Runtime y elimina solo los del agente de esta práctica si ya no se necesitan.

## Problemas habituales

| Síntoma | Comprobación |
|---|---|
| ExpiredToken/SSO caducado | Renovar acceso y repetir |
| AccessDenied al crear | Permisos del alumno, CloudFormation e `iam:PassRole` |
| Error de modelo | Perfil Nova Micro europeo y permisos del Harness |
| Tool no disponible | Target Ready, esquema y Allowed tools |
| INVALID_INPUT / INVALID_USER | IDs, action, campos obligatorios y correo @example.com |
| ALREADY_EXISTS | Escoger otro usuarioId o eliminar expresamente el anterior |
| NOT_FOUND | Comprobar tanto alumnoId como usuarioId |
| No recuerda entre sesiones | Mismo actor, sesión diferente y extracción terminada |
| Stack falla | CloudFormation Events, primer evento de error |

El perfil `eu.` puede procesar inferencia en varias regiones europeas. Se usa DynamoDB en `eu-west-1`.
