# Validación del laboratorio de usuarios · 21/09/2026

Cuenta de prácticas `789748176455`, región `eu-west-1`. Las credenciales se usan en el entorno de los procesos y no se guardan en el proyecto.

## Laboratorio 1: base del aula

Stack: `PontiaClase8-aula`, desplegado y probado. **No contiene Gateway, Harness ni Memory.** Cada alumno los crea en clase.

| Recurso/salida | Valor |
|---|---|
| `UsersTableName` | `PontiaClase8-aula-UsersTable9725E9C8-1R29PSHLOPBY0` |
| `ReadFunctionArn` | `arn:aws:lambda:eu-west-1:789748176455:function:pontia-lab1-aula-usuarios-lectura` |
| `WriteFunctionArn` | `arn:aws:lambda:eu-west-1:789748176455:function:pontia-lab1-aula-usuarios-escritura` |
| `GatewayRoleArn` | `arn:aws:iam::789748176455:role/pontia-lab1-aula-gateway` |
| `HarnessRoleArn` | `arn:aws:iam::789748176455:role/pontia-lab1-aula-harness` |
| `StudentPassRolesPolicyArn` | `arn:aws:iam::789748176455:policy/PontiaClase8-aula-StudentPassRoles746EE441-3og3GTkYwftQ` |
| `HarnessNamePrefix` | `pontia8_aula_` |
| `GatewayNamePrefix` | `pontia8-aula-` |
| `MemoryNamePrefix` | `pontia8_aula_` |

Roles Lambda de la base: `pontia-lab1-aula-lambda-lectura` y `pontia-lab1-aula-lambda-escritura`. Los cuatro roles de la base usan nombres explícitos sin sufijo aleatorio.

Las policies de ejecución están asociadas a sus roles. La política adicional de PassRole está creada pero no adjunta automáticamente a las identidades de alumnos: su administrador debe incorporarla si los permisos actuales no incluyen ese acceso.

## Laboratorio 2: despliegue completo independiente

Stack `PontiaClase8-usuarios-cdk`, desplegado por el one-shot y probado.

| Recurso | Valor |
|---|---|
| `HarnessId` | `pontia8_usuarios_cdk-Bw5wJCe78j` |
| `GatewayArn` | `arn:aws:bedrock-agentcore:eu-west-1:789748176455:gateway/pontia8-usuarios-cdk-43yu9mcaup` |
| `MemoryId` | `pontia8_usuarios_cdk_memory-fcT1Ie4xPX` |
| `UsersTableName` | `PontiaClase8-usuarios-cdk-UsersTable9725E9C8-1L1WL5Z2K27E1` |
| `EndpointName` | `clase` |
| `HarnessVersion` | `2` |

La tabla y las Lambdas son propias de este stack; no usa la tabla del aula.

## Retirada de la demo anterior

`PontiaClase8-docente` ya no existe en CloudFormation. Se eliminaron su Harness, endpoint, Gateway/targets, Memory, Lambdas de hora/clima, roles y logs declarados. También se eliminaron los dos grupos de logs residuales del runtime `harness_pontia8_docente-R80xXgE1Va` (DEFAULT y clase). CDKToolkit y assets compartidos se conservan. No se modificaron otros agentes preexistentes.

## Pruebas

| Prueba | Resultado |
|---|---|
| TypeScript | Correcto |
| Tests locales | 5 correctos: validación, paginación/claves, escrituras condicionadas y dos modos de infraestructura |
| Base real del aula | Creación, duplicado sin sobrescritura, get/list, separación de claves, eliminación y ausencia comprobados |
| Frontera del modo support | Una tabla y dos Lambdas; cero Gateway, targets, Memory, Harness y endpoints |
| Agente del laboratorio 2 | Crea, consulta y elimina mediante tools; cambios contrastados con lecturas independientes de DynamoDB |
| Memoria a largo plazo (v2) | Preferencia Markdown extraída y recuperada en otra sesión, sin llamadas a tools; namespace de otro actor vacío |
| Memoria de sesión | Recupera un código aleatorio enviado en otro turno |
| Permisos de las Lambdas | Lectura GetItem/Query; escritura PutItem/DeleteItem, limitados a su tabla |

La prueba de memoria exige que la preferencia aparezca en la respuesta final (excluyendo bloques de razonamiento) y que no se invoquen herramientas para responder una pregunta sobre formato. Las pruebas de creación, consulta y borrado también se repitieron sobre la versión 2.

Los registros temporales de las pruebas de datos se limpian al terminar. La separación por alumnoId es lógica, no una frontera de autorización entre alumnos.

## Alcance

La guía del laboratorio 1 explica creación manual por alumno; su base se despliega sin anticipar esos recursos. El laboratorio 2 despliega un entorno independiente completo. El PPTX antiguo y los ZIP se conservan como material histórico; el material vigente son las guías y el código.

## Repetir

Desde esta carpeta y con credenciales vigentes:

```bash
npm run check
npm test
LAB_NAME=aula npm run smoke:base
LAB_NAME=usuarios_cdk npm run smoke
LAB_NAME=usuarios_cdk npm run memory-demo
```

## Despliegue solicitado: sboludaf-cdk

Stack `PontiaClase8-sboludaf-cdk`, región `eu-west-1`, desplegado completo.

Comando: `LAB_NAME=sboludaf_cdk LAB_MODE=full AWS_REGION=eu-west-1 bash scripts/deploy.sh`. El nombre interno usa guiones bajos para respetar el formato de Harness; el stack usa guiones.

| Recurso | Valor |
|---|---|
| `HarnessId` | `pontia8_sboludaf_cdk-yX6OBwLZ1V` |
| `GatewayArn` | `arn:aws:bedrock-agentcore:eu-west-1:789748176455:gateway/pontia8-sboludaf-cdk-iog0zbzv4x` |
| `MemoryId` | `pontia8_sboludaf_cdk_memory-Nc0tNgGs6G` |
| `UsersTableName` | `PontiaClase8-sboludaf-cdk-UsersTable9725E9C8-10QHMKRZJRVS6` |
| `EndpointName` | `clase` |
| `HarnessVersion` | `1` |

Pruebas correctas: cinco tests locales; creación, duplicado, consulta, listado y borrado mediante Lambda; creación, consulta y borrado mediante el agente contrastados con DynamoDB; memoria de sesión. Los usuarios de prueba se eliminaron.

## Corrección de permisos para Gateways manuales sin prefijo

Se diagnosticó el 403 del Gateway `gateway-alumno-d0l9z0yrqf`: la política del rol `pontia-lab1-aula-harness` autorizaba únicamente `gateway/pontia8-aula-*`. La simulación IAM devolvía `implicitDeny`. La autenticación manual era correcta: Gateway `AWS_IAM`, conexión del Harness `outboundAuth.awsIam` y target Lambda con `GATEWAY_IAM_ROLE`.

Se redesplegó `PontiaClase8-aula` con permisos a `gateway/*` y `memory/*` dentro de la cuenta `789748176455` y región `eu-west-1`. Las trust policies de Gateway y Harness conservan solo la condición de cuenta, sin SourceArn. La simulación posterior devuelve `allowed`.

Prueba real sobre `pontia8_aula_alumno-alq8YK8X7k`, endpoint `DEFAULT`, sesión nueva: ejecutó `read___read_users` a través del Gateway manual y devolvió `{"ok":true,"users":[],"nextUserId":null}` para `alumnoId=diagnostico_roles`, sin error 403. No se modificó la configuración manual ni se escribieron registros en DynamoDB. El Gateway tenía únicamente el target `read` durante la prueba.

## Observabilidad del Harness manual

Se encontraron logs normales y métricas del runtime, pero Transaction Search estaba en estado `PENDING`. Tras pasar a `ACTIVE`, se verificaron spans reales de dos sesiones en el grupo compartido `aws/spans`, stream `default`, con servicio `harness_pontia8_aula_alumno.DEFAULT`. La sesión `249434e9-16d9-4e7c-b704-77521120de0c` contiene llamadas Nova Micro, `mcp tools/call read___read_users`, ejecución de la tool y operaciones de Memory.

También se corrigió una carencia del rol base: `logs:PutResourcePolicy` para los grupos de runtime de AgentCore, necesario para el destino de spans por agente. Se redesplegó `PontiaClase8-aula`. Para el grupo manual ya existente se añadió una política de recurso autorizando a X-Ray a entregar spans, restringida a cuenta y región. Esa política del grupo manual no pertenece al stack base. Durante la comprobación las trazas efectivas seguían llegando a `aws/spans`, no al stream `spans` del grupo individual. No se cambió el porcentaje de indexación configurado en la cuenta (1%).
