# Laboratorio 1 · Usuarios en DynamoDB con AgentCore, paso a paso por consola

Región: **Europe (Ireland), eu-west-1**. Material actualizado el 21/09/2026.

Construiremos un agente que crea, consulta, lista y elimina **usuarios ficticios**. El docente deja preparada la base; cada alumno configura su propio Gateway, Harness, memoria y versiones desde la interfaz.

## 0. Base preparada por el docente

Desde `Clase 8/agentcore`, una sola vez para el aula:

```bash
LAB_NAME=aula LAB_MODE=support AWS_REGION=eu-west-1 bash scripts/deploy.sh
```

Este modo crea **una tabla DynamoDB, exactamente dos Lambdas, sus roles y políticas, el rol de Gateway y el rol de Harness**. No crea Gateway, Harness ni Memory: esas piezas las construyen los alumnos. Las pruebas automáticas crean y eliminan sus propios registros ficticios.

Abre **CloudFormation → PontiaClase8-aula → Outputs** o consulta el [inventario de la base](agentcore/VALIDACION.md). Reparte estas salidas:

| Salida | Para qué se usa |
|---|---|
| `UsersTableName` | Inspeccionar registros en DynamoDB |
| `ReadFunctionArn` | Target de lectura del Gateway |
| `WriteFunctionArn` | Target de escritura del Gateway |
| `GatewayRoleArn` | Rol existente al crear el Gateway |
| `HarnessRoleArn` | Rol existente al crear el Harness |
| `GatewayNamePrefix` | Prefijo sugerido del nombre del Gateway |
| `HarnessNamePrefix` | Prefijo sugerido del nombre del Harness |
| `MemoryNamePrefix` | Prefijo sugerido del nombre de Memory |
| `StudentPassRolesPolicyArn` | Política de PassRole preparada para el administrador del aula |

Para la base `aula`, los roles tienen nombres explícitos, sin sufijos aleatorios:

| Nombre del rol | Uso |
|---|---|
| `pontia-lab1-aula-gateway` | Seleccionar al crear el Gateway |
| `pontia-lab1-aula-harness` | Seleccionar al crear el Harness |
| `pontia-lab1-aula-lambda-lectura` | Ejecución de la Lambda de consulta/listado |
| `pontia-lab1-aula-lambda-escritura` | Ejecución de la Lambda de creación/borrado |

Con otro `LAB_NAME`, el segmento `aula` cambia por ese nombre (los guiones bajos se convierten en guiones).

Las funciones también tienen nombres explícitos: **`pontia-lab1-aula-usuarios-lectura`** y **`pontia-lab1-aula-usuarios-escritura`**. Son las que se seleccionan como targets `read` y `write` en los pasos 4 y 6.

Los roles de servicio están listos. La identidad con la que entra el alumno necesita además permisos de consola para crear/editar/probar Harness, Gateway, targets y Memory, consultar los roles y pasar los dos roles preparados. La política `StudentPassRolesPolicyArn` concede **solo PassRole** y no se adjunta automáticamente a usuarios, roles SSO ni permission sets. El administrador la incorpora si su permiso de laboratorio no lo incluye ya. No hace falta dar a los alumnos permisos de escritura directa en DynamoDB para usar el agente.

**Nombres de ejemplo para Ana**, con la base `aula`:

| Elemento | Nombre |
|---|---|
| Gateway | `pontia8-aula-ana` |
| Harness | `pontia8_aula_ana` |
| Memory | `pontia8_aula_ana_memory` |
| Actor de conversación | `ana_demo` |
| Partición de datos: `alumnoId` | `ana` |
| Usuario ficticio: `usuarioId` | `u001` |

Cada alumno sustituye `ana` por su identificador. Los prefijos son sugerencias para organizar el ejercicio. Ni la trust policy ni los permisos de Gateway/Memory del Harness exigen esos nombres. El acceso se limita a Gateways y memorias de la cuenta y región del aula.

## 1. Entender el recorrido y los permisos

```mermaid
flowchart LR
    P[Playground del alumno] --> H[Harness del alumno]
    H --> B[Modelo Nova Micro]
    H <--> M[Memory del alumno]
    H --> G[Gateway del alumno]
    G --> R[Lambda lectura]
    G --> W[Lambda escritura]
    R --> D[(DynamoDB compartida)]
    W --> D
```

| Rol | Permisos relevantes |
|---|---|
| Lambda lectura | `dynamodb:GetItem` y `dynamodb:Query` sobre la tabla |
| Lambda escritura | `dynamodb:PutItem` y `dynamodb:DeleteItem` sobre la tabla |
| Gateway | `lambda:InvokeFunction` sobre las dos Lambdas |
| Harness | Modelo, Gateways y memorias de la cuenta y región del aula; logs y servicios del runtime |
| Identidad del alumno | Configurar recursos y pasar los roles; no es el rol de ejecución del agente |

Las Lambdas usan sus roles de ejecución, sin claves en el código. Gateway las invoca usando IAM. Los roles Gateway y Harness confían en AgentCore con la condición de cuenta `aws:SourceAccount`, sin restricciones de nombre/ARN en su trust policy.

La tabla tiene clave de partición `alumnoId` y clave de ordenación `usuarioId`. Ana y Luis pueden crear `u001` sin colisionar. **Es separación lógica para una clase de confianza, no aislamiento de seguridad:** quien pueda llamar las tools puede indicar otro `alumnoId`. `actorId` y el prompt tampoco autentican alumnos. Para un sistema multiusuario real, el backend debe vincular la partición a una identidad autenticada.

## 2. Inspeccionar la base sin construirla de nuevo

1. Abre **DynamoDB → Tables → tabla indicada → Explore table items**. Observa las dos claves; estará vacía si aún no se han creado usuarios.
2. Abre las dos funciones en **Lambda**. En **Configuration → Environment variables**, observa `USERS_TABLE`.
3. En **Permissions**, compara sus roles. Lectura no puede escribir y escritura no puede consultar/listar.
4. Revisa [lectura](agentcore/functions/read-users/index.mjs) y [escritura](agentcore/functions/write-users/index.mjs). La segunda función resuelve dos operaciones: `create` y `delete`. Por tanto hay **dos Lambdas y dos tools**, no una Lambda por cada verbo.
5. Explica las escrituras condicionadas: un duplicado devuelve `ALREADY_EXISTS` sin sobrescribir; borrar un ausente devuelve `NOT_FOUND`.

La lista devuelve hasta 20 registros por página. `nextUserId` permite pedir la siguiente usando `afterUserId`. No se recorre toda la tabla mediante Scan.

## 3. Crear el Harness sin herramientas

1. En **Amazon Bedrock AgentCore → Build → Harness**, abre el desplegable **Quick create → Advanced create Harness**.
2. Nombre: `pontia8_aula_ana`.
3. Elige el rol existente que corresponde a `HarnessRoleArn`.
4. Modelo: proveedor **Amazon Bedrock**, API **Converse**, perfil `eu.amazon.nova-micro-v1:0` (Nova Micro). Si hay selector regional, usa el perfil europeo.
5. Configura temperatura `0.1` y máximo de salida `1024` tokens.
6. Instrucciones iniciales:

```text
Eres un asistente de prácticas de Pontia. Gestionarás usuarios ficticios.
Responde en español. Si no tienes acceso a la base de datos, explica esa limitación.
No inventes registros ni afirmes haber creado o eliminado usuarios.
```

7. Deja Memory desactivada y sin Gateway conectado.
8. En **Advanced configurations → Allowed tools**, introduce `@*/read___read_users`. Todavía no coincide con ninguna tool. El filtro evita habilitar las herramientas integradas de shell y archivos.
9. Límites: 6 iteraciones, 4096 tokens totales y 120 segundos.
10. Crea, espera **Ready**, abre el playground y pregunta: `Consulta el usuario u001 de alumnoId ana`.

**Resultado esperado:** reconoce que no puede acceder a DynamoDB. Una respuesta convincente no demuestra acceso a datos.

## 4. Crear el Gateway del alumno y su target de lectura

1. En **Build → Gateways**, crea un Gateway llamado `pontia8-aula-ana`.
2. Protocolo **MCP**, autenticación de entrada **AWS IAM**.
3. Selecciona el rol existente `GatewayRoleArn`. No crees un rol nuevo: el rol preparado ya puede invocar ambas Lambdas.
4. Crea un target de tipo **Lambda**, nombre exacto `read`.
5. Selecciona la función de `ReadFunctionArn`.
6. Usa credenciales salientes mediante **IAM role** del Gateway.
7. En el esquema de herramientas, usa la opción inline y pega el contenido completo de [schemas/read-users.json](agentcore/schemas/read-users.json). Es un array de definiciones de tools, **no OpenAPI ni el esquema antiguo de Agents Classic**.
8. Espera **Ready** tanto en Gateway como en target.

Explica el esquema: `action` indica `get` o `list`; `alumnoId` es obligatorio; `usuarioId` se necesita para `get`. La Lambda vuelve a validar los argumentos aunque el modelo los haya generado.

## 5. Conectar lectura al Harness

1. Edita el Harness → **Tools - optional → Gateways → Select gateway**.
2. Selecciona `pontia8-aula-ana` y expande su configuración. En **Outbound Auth configurations**, usa **IAM role**.
3. Conserva el filtro `@*/read___read_users`. Gateway publica el nombre `read___read_users`: target + tres guiones bajos + nombre de tool.
4. Añade al prompt:

```text
Usa read_users para consultar o listar usuarios de DynamoDB.
Todas las operaciones requieren alumnoId. Pregúntalo si falta.
No afirmes que un usuario existe sin consultar la base. No puedes escribir todavía.
```

5. Guarda, espera **Ready**, abre una sesión nueva y pregunta: `Lista los usuarios de alumnoId ana`.
6. Expande **Agent trace**. Comprueba `action: list`, `alumnoId: ana` y el resultado de la tool.
7. Pide crear un usuario: todavía no tiene la herramienta de escritura.

## 6. Añadir escritura: crear y eliminar

1. Vuelve al Gateway y añade un segundo target Lambda llamado exactamente `write`.
2. Selecciona `WriteFunctionArn`, usa el rol IAM del Gateway y pega [schemas/write-users.json](agentcore/schemas/write-users.json).
3. Espera **Ready**. Revisa que hay dos targets.
4. Edita el Harness y añade en **Allowed tools** `@*/write___write_users`, conservando el filtro de lectura.
5. Sustituye las instrucciones por [system-prompt.txt](agentcore/system-prompt.txt).
6. Guarda, espera **Ready** y abre una sesión nueva.

Ejecuta en orden, cambiando `ana` por tu identificador:

| Petición | Resultado que debes comprobar |
|---|---|
| Crea el usuario u001 de alumnoId ana, nombre Ana Ejemplo, email ana@example.com | `write_users`, `create`, `ok=true`; aparece en DynamoDB |
| Consulta el usuario u001 de alumnoId ana | `read_users`, `get`; devuelve el registro persistido |
| Lista los usuarios de alumnoId ana | `read_users`, `list`; contiene u001 |
| Crea otra vez u001 de alumnoId ana, nombre Otro Ejemplo, email otro@example.com | `ALREADY_EXISTS`; sigue guardado Ana Ejemplo |
| Elimina el usuario u001 de alumnoId ana | `write_users`, `delete`, `ok=true` |
| Consulta u001 de alumnoId ana | `NOT_FOUND`; no lo reconstruye desde la conversación |
| Elimina otra vez u001 de alumnoId ana | `NOT_FOUND`, sin fingir un segundo borrado |
| Crea un usuario | Pide los datos que faltan |

Si el agente decide comprobar primero el duplicado y evita llamar a escritura, explica esa decisión; la condición de DynamoDB sigue siendo quien evita sobrescrituras ante concurrencia. Para probar el error directamente, usa **Lambda → Test** en escritura:

```json
{"action":"create","alumnoId":"ana","usuarioId":"u001","nombre":"Ana Ejemplo","email":"ana@example.com"}
```

Usa exclusivamente nombres ficticios y correos `@example.com`. No existe operación `update`. Comprueba **datos y llamadas**, no solo el texto de la respuesta. `Succeeded` en la invocación puede contener un resultado de negocio `ok=false`.

## 7. Crear y conectar Memory

1. En **Build → Memory**, crea `pontia8_aula_ana_memory`, con retención de eventos de 7 días.
2. Añade las estrategias integradas de preferencias, semántica y resúmenes:

| Estrategia | Nombre | Namespace |
|---|---|---|
| User preference | `Preferences` | `/preferences/{actorId}/` |
| Semantic | `Facts` | `/facts/{actorId}/` |
| Summarization | `Summaries` | `/summaries/{actorId}/{sessionId}/` |

3. Espera que esté lista. Si la consola solicita un rol para extracción, usa la opción de rol de servicio predeterminado de Memory disponible para la cuenta; no reutilices el rol Lambda.
4. Edita Harness → **Memory - optional → Enable Memory → Use existing Memory resource** y selecciona la creada.
5. Guarda y espera **Ready**.

**DynamoDB** almacena usuarios y su estado actual. **Memory** almacena eventos y recuerdos de conversaciones. Borrar un usuario de DynamoDB no borra una conversación ni sus recuerdos; recordar un nombre no demuestra que su registro siga existiendo.

## 8. Comprobar memoria de sesión y entre sesiones

1. En el playground, abre **Configs → Memory → Actor ID** y establece `ana_demo` antes de enviar mensajes.
2. Di: `Prefiero que presentes los usuarios en una tabla Markdown y que respondas en español. Recuerda esta preferencia.`
3. En la misma sesión pregunta: `¿Qué formato prefiero?`.
4. Explica que esta respuesta solo demuestra contexto de conversación.
5. Comprueba en Memory que existe un registro extraído de preferencias. La extracción es asíncrona; continúa con versiones mientras esperas si es necesario.
6. Pulsa **New session**, comprueba que cambia **Session ID**, conserva **Actor ID = ana_demo** antes del primer mensaje y pregunta otra vez por el formato.
7. Contrasta la respuesta con el registro extraído. Repite con un actor distinto y una sesión nueva.

`actorId` identifica al interlocutor; `alumnoId` elige la partición de DynamoDB; `usuarioId` identifica un registro de ejemplo. Son conceptos distintos. Los 7 días son retención de eventos sin procesar, no una garantía de caducidad de todos los recuerdos extraídos.

## 9. Versiones, endpoints y rollback

1. En **Harness → Versions**, revisa las versiones generadas al guardar modelo, prompt, tools y memoria.
2. En **Endpoints**, crea `clase` apuntando a la versión probada.
3. En el playground selecciona **Endpoint → clase**.
4. Edita el prompt persistente y añade `Termina cada respuesta con: Práctica Pontia completada.` Guarda y espera la nueva versión.
5. Compara una sesión nueva en `DEFAULT` y otra en `clase`. `DEFAULT` sigue la última versión; `clase` conserva la seleccionada hasta que lo muevas.
6. Mueve `clase` a la nueva versión y prueba. Devuélvelo a la anterior y verifica que desaparece la frase.

| Cambio | Qué cambia |
|---|---|
| Guardar configuración del Harness | Publica una versión |
| Override en playground/invocación | Solo esa ejecución; no publica versión |
| Actualizar un endpoint | La versión servida por ese nombre |
| Nueva sesión | La conversación |

**Versión del modelo** y **versión del Harness** son diferentes. Una versión del Harness no congela el código Lambda, los targets del Gateway ni el contenido de DynamoDB/Memory. Un rollback de agente **no recupera usuarios eliminados**.

## 10. Otras opciones y evaluación

Muestra las opciones de Tools sin activarlas: Gateway, Browser, Code Interpreter, Remote MCP server y Custom functions. Las Skills aportan instrucciones y archivos y son distintas del esquema de una tool.

Para ver sesiones y trazas en CloudWatch, el docente debe habilitar **Transaction Search** en `eu-west-1` y esperar a que su estado sea `ACTIVE`. Es una configuración de cuenta/región, independiente del stack. Harness ya incorpora instrumentación. Su rol necesita `logs:PutResourcePolicy` para que X-Ray entregue spans al grupo del agente; la base incluye ese permiso. Busca el runtime `harness_<nombre del Harness>` en **CloudWatch → GenAI Observability → Bedrock AgentCore**, selecciona el endpoint y un intervalo que incluya las invocaciones posteriores a la activación. Los logs normales pueden aparecer antes que las sesiones/trazas. Busca las trazas tanto en `aws/spans` (stream `default`) como en el stream `spans` del grupo del agente, según su destino efectivo; en el Harness manual validado llegan a `aws/spans`.

Revisa límites de ejecución, truncado del contexto y observabilidad. En **Agent trace** muestra input/output de lectura y escritura; ante errores usa **Lambda → Monitor → View CloudWatch logs**. Evita registrar datos reales de alumnos en las pruebas.

Para completar el laboratorio, cada alumno debe demostrar creación, consulta, listado y borrado; explicar los cuatro roles; diferenciar DynamoDB de Memory; recuperar una preferencia en otra sesión y mover un endpoint entre versiones.

## 11. Limpieza

Cada alumno elimina sus endpoints, Harness, targets/Gateway y Memory creados manualmente, además de sus registros de ejemplo si la base se conservará. Revisa los logs de su runtime.

Cuando todos terminen, el docente destruye la base:

```bash
LAB_NAME=aula LAB_MODE=support AWS_REGION=eu-west-1 npx cdk destroy
```

Este comando elimina la tabla con sus registros y las dos Lambdas/roles de la base. No elimina recursos creados manualmente fuera del stack. No destruyas la base mientras otros alumnos la usan. `CDKToolkit` es compartido.

Continúa con el [laboratorio 2: despliegue completo por CDK](Laboratorio%202%20-%20CDK.md).

## Referencias

- [Harness](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness.html)
- [Targets Lambda y esquemas inline](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-add-target-lambda.html)
- [Herramientas de Harness](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-tools.html)
- [Memoria](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/harness-memory.html)
- [CDK DynamoDB](https://docs.aws.amazon.com/cdk/api/v2/docs/aws-cdk-lib.aws_dynamodb-readme.html)
