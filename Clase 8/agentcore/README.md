# Pontia · Usuarios con AgentCore y DynamoDB

[Laboratorio 1: consola](../Laboratorio%201.md) · [Laboratorio 2: CDK](../Laboratorio%202%20-%20CDK.md) · [Despliegues y pruebas](VALIDACION.md).

## Base compartida para el laboratorio 1

```bash
LAB_NAME=aula LAB_MODE=support AWS_REGION=eu-west-1 bash scripts/deploy.sh
```

Crea una tabla DynamoDB, dos Lambdas, logs, cuatro roles de servicio y sus policies. **No crea Gateway, Memory ni Harness.** Cada alumno los configura por interfaz con los roles existentes y el nombre que elijan. Los prefijos de las salidas de CloudFormation son sugerencias; el rol del Harness permite invocar Gateways y usar Memory de la cuenta y región sin restricciones de nombre. Las funciones se llaman `pontia-lab1-<LAB_NAME>-usuarios-lectura` y `pontia-lab1-<LAB_NAME>-usuarios-escritura`. Los roles usan nombres `pontia-lab1-<LAB_NAME>-gateway`, `-harness`, `-lambda-lectura` y `-lambda-escritura`, sin sufijos aleatorios (los guiones bajos de LAB_NAME se convierten en guiones). La política de PassRole se entrega sin adjuntarla automáticamente a identidades.

## Laboratorio 2 completo

```bash
LAB_NAME=usuarios_cdk LAB_MODE=full AWS_REGION=eu-west-1 bash scripts/deploy.sh
```

Crea todo, incluida otra tabla independiente, Gateway con dos targets, Memory, Harness y endpoint `clase`. Necesita Node.js >=22, AWS CLI v2 y credenciales vigentes. Cada nombre identifica un stack distinto; no alternes modos sobre el mismo nombre.

## Modelo de datos y herramientas

| Elemento | Función |
|---|---|
| PK `alumnoId`, SK `usuarioId` | Un registro ficticio por alumno y usuario |
| `read___read_users` | `get` o `list`; lista páginas de 20 con cursor `afterUserId` |
| `write___write_users` | `create` o `delete`; escrituras condicionadas |
| Campos de creación | `nombre`, `email` @example.com; `createdAt` lo genera la Lambda |

Lectura solo tiene GetItem/Query; escritura solo PutItem/DeleteItem sobre su tabla. Las Lambdas usan el SDK v3 del runtime Node.js 22. Errores de negocio vuelven como `ok=false`; errores de servicio se propagan. La separación por alumnoId organiza los ejercicios, no autentica al usuario.

## Pruebas

```bash
npm ci
npm run check
npm test
npm run synth
LAB_NAME=aula npm run smoke:base
LAB_NAME=usuarios_cdk npm run smoke
LAB_NAME=usuarios_cdk npm run memory-demo
LAB_NAME=usuarios_cdk npm run invoke -- 'Lista los usuarios de alumnoId ana.'
```

`smoke:base` prueba Lambdas contra DynamoDB real. `smoke` añade creación/lectura/borrado mediante Harness y memoria de sesión, contrastando las escrituras con lecturas independientes. Usan IDs de prueba únicos y limpian sus registros. `memory-demo` prueba extracción asíncrona y recuperación de preferencias en una sesión nueva.

Los tests locales comprueban validación, condiciones de escritura, claves y paginación. Las pruebas de infraestructura comprueban la frontera entre los modos y los permisos de cada Lambda.

## Configuración

- Nova Micro, perfil europeo `eu.amazon.nova-micro-v1:0`.
- Salida máxima 1024 tokens; 6 iteraciones, 4096 tokens totales y 120 segundos por invocación.
- Solo tools del Gateway `pontia` permitidas; sin shell, Browser ni Code Interpreter.
- Memory: preferencias, hechos y resúmenes, con namespaces por actor/sesión y retención de eventos de 7 días.
- DynamoDB contiene el estado de usuarios; Memory contiene conversaciones y preferencias. Un rollback del Harness no revierte la tabla.
- `LAB_PROMPT_SUFFIX` permite demostrar versiones; `LAB_TARGET_VERSION` fija la versión de `clase`.
- Tabla y Memory son desechables (`DESTROY`). Nunca usar datos reales en este laboratorio.
- Las credenciales no forman parte del código.

## Limpieza

```bash
LAB_NAME=usuarios_cdk LAB_MODE=full npx cdk destroy
# Después de eliminar los recursos manuales de todos los alumnos:
LAB_NAME=aula LAB_MODE=support npx cdk destroy
```

CDKToolkit y assets compartidos permanecen. Revisa por separado logs de runtime creados por el servicio. El material antiguo de hora/clima queda únicamente en el histórico de la clase.
