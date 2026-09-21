# Clase 8 · Agentes con Amazon Bedrock AgentCore

Actualización: 21 de septiembre de 2026. Caso práctico: crear, consultar, listar y eliminar usuarios ficticios en DynamoDB mediante Harness, Gateway y dos Lambdas.

1. [Laboratorio 1: construcción y explicación desde la consola](Laboratorio%201.md).
2. [Laboratorio 2: el mismo agente con CDK en un solo comando](Laboratorio%202%20-%20CDK.md).
3. [Proyecto ejecutable](agentcore/README.md).
4. [Registro de validación](agentcore/VALIDACION.md).

La guía de consola es el material vigente para impartir esta práctica. La presentación `Clase 8 - Machine Learning II.pptx`, los ZIP y los esquemas de `clase8_lab1/` pertenecen al material anterior y no describen este despliegue. El [laboratorio original](historico/Laboratorio%201%20-%20Agents%20Classic.md) queda conservado como referencia histórica.

## Propuesta de clase (110 minutos)

| Tiempo | Actividad | Concepto que debe quedar claro |
|---|---|---|
| 0–10 min | Arquitectura y cambio respecto a Classic | Modelo, agente y entorno de ejecución son piezas distintas |
| 10–25 min | Harness y primer diálogo | System prompt, modelo y límites |
| 25–50 min | Gateway, lectura, creación y borrado | Esquema, argumentos, ejecución de tool y respuesta |
| 50–70 min | Memoria de sesión y entre sesiones | `sessionId`, `actorId`, extracción asíncrona y namespaces |
| 70–85 min | Versiones, endpoint y rollback | Configuración inmutable frente a referencia estable |
| 85–105 min | CDK one-shot y pruebas | Declarar infraestructura, revisar diferencias y reproducir |
| 105–110 min | Limpieza y preguntas | Qué se factura y qué elimina el laboratorio |

## Arquitectura

```mermaid
flowchart LR
    U[Alumno / Playground] --> H[AgentCore Harness]
    H --> B[Amazon Bedrock · Nova Micro]
    H <--> M[AgentCore Memory]
    H --> G[AgentCore Gateway · IAM · MCP]
    G --> T[Lambda · lectura]
    G --> W[Lambda · escritura]
    T --> D[(DynamoDB · usuarios)]
    W --> D
    E[Endpoint clase] --> V[Versión del Harness]
    V --> H
```

En el laboratorio 1 se entrega una base compartida de DynamoDB, Lambdas y roles: los alumnos crean Gateway, Harness y Memory por consola. En el laboratorio 2, CDK despliega un entorno completo e independiente.

El Harness gestiona el bucle de decisión y llamadas a herramientas. Gateway publica las funciones Lambda como herramientas MCP. Memory almacena eventos y extrae recuerdos. El endpoint selecciona la versión de configuración que se invoca.

AWS mantiene Agents Classic para clientes existentes, pero lo cerró a nuevos clientes el 30 de julio de 2026. El servicio Amazon Bedrock y sus modelos siguen disponibles. [Anuncio oficial](https://docs.aws.amazon.com/bedrock/latest/userguide/agents-classic-maintenance-mode.html).
