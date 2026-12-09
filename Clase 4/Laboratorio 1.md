# Laboratorio 1: Lambda y DynamoDB

## Paso 1 – Ir a DynamoDB

1. En la consola de AWS, busca `DynamoDB` en la barra de búsqueda superior.
2. Ve al dashboard de DynamoDB.
3. En el panel izquierdo, selecciona **Tables**.

> **👉 Explicación:** DynamoDB es una base de datos NoSQL completamente administrada por AWS. Es ideal para aplicaciones que requieren acceso rápido a datos con baja latencia.

---

## Paso 2 – Crear una tabla sencilla

1. En el dashboard de DynamoDB, haz clic en **Create table**.
2. En el formulario:
   - **Table name:** `NOMBREALUMNO-notes` (reemplaza `NOMBREALUMNO` con tu nombre o apellido)
   - **Partition key:** `id` (tipo String)
   - **Sort key:** (dejar vacío)
3. En **Billing settings**:
   - Selecciona **On-demand** (pago por uso, ideal para laboratorios)
4. Haz clic en **Create table**.
5. Espera a que el estado cambie a **Active** (puede tardar unos segundos).

> **👉 Resultado:** La tabla DynamoDB ha sido creada con `id` como clave primaria.

---

## Paso 3 – Crear una Policy que permita escribir en DynamoDB

1. En la consola de AWS, busca `IAM` en la barra de búsqueda superior.
2. Ve a **Policies** en el panel izquierdo.
3. Haz clic en **Create policy**.
4. Selecciona **JSON** como editor.
5. Reemplaza el contenido con la siguiente política (reemplaza `NOMBREALUMNO-notes` con el nombre de tu tabla):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "dynamodb:PutItem",
        "dynamodb:GetItem",
        "dynamodb:UpdateItem",
        "dynamodb:DeleteItem",
        "dynamodb:Scan",
        "dynamodb:Query"
      ],
      "Resource": "arn:aws:dynamodb:*:*:table/NOMBREALUMNO-notes"
    }
  ]
}
```

> **👉 Explicación de las acciones:**
> - `PutItem`: Insertar un nuevo elemento.
> - `GetItem`: Obtener un elemento por clave.
> - `UpdateItem`: Actualizar un elemento existente.
> - `DeleteItem`: Eliminar un elemento.
> - `Scan`: Leer todos los elementos (usado por la Lambda Reader).
> - `Query`: Consultar elementos por clave de partición.

6. Haz clic en **Next**.
7. En **Policy name**, introduce: `NOMBREALUMNO-DynamoDBPolicy`
8. Haz clic en **Create policy**.

> **👉 Resultado:** La política ha sido creada y está lista para ser asignada a un rol.

---

## Paso 4 – Crear el Role de la Lambda

1. En el dashboard de IAM, ve a **Roles** en el panel izquierdo.
2. Haz clic en **Create role**.
3. En **Select trusted entity**:
   - Selecciona **AWS service**.
   - Busca y selecciona **Lambda**.
   - Haz clic en **Next**.
4. En **Add permissions**:
   - Busca la política que creaste: `NOMBREALUMNO-DynamoDBPolicy`.
   - Selecciónala y añade `AWSLambdaBasicExecutionRole` para escribir los logs en CloudWatch.
   - Haz clic en **Next**.
5. En **Name, review, and create**:
   - **Role name:** `NOMBREALUMNO-LambdaRole`
6. Haz clic en **Create role**.

> **👉 Resultado:** El rol de Lambda ha sido creado con permisos para acceder a DynamoDB.

---

## Paso 5 – Crear Lambda Writer

### 5.1 – Crear la función Lambda

1. En la consola de AWS, busca `Lambda` en la barra de búsqueda superior.
2. Ve a **Event Functions**.
3. Haz clic en **Create Event Function**.
4. En el formulario:
   - **Function name:** `NOMBREALUMNO-Write`
   - **Runtime:** Python 3.12
   - **Execution role:** Selecciona **Use an existing role** → `NOMBREALUMNO-LambdaRole`
5. Haz clic en **Create Event Function**.

### 5.2 – Añadir el código

1. En el editor de código, reemplaza el contenido con:

```python
import base64
import binascii
import json
import os
import time
import uuid
from decimal import Decimal

import boto3

table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def response(status, data):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(data, ensure_ascii=False),
    }


def lambda_handler(event, context):
    # La Function URL envía un evento HTTP v2; la consola puede invocar con JSON directo.
    http = event.get("requestContext", {}).get("http")
    if http is not None and http.get("method") != "POST":
        return response(405, {"error": "Usa POST."})

    try:
        if http is not None:
            body = event.get("body")
            if not isinstance(body, str):
                raise ValueError("Se necesita un cuerpo JSON.")
            if event.get("isBase64Encoded"):
                body = base64.b64decode(body, validate=True).decode("utf-8")
            payload = json.loads(body, parse_float=Decimal)
        else:
            payload = event
        if not isinstance(payload, dict):
            raise ValueError("Se esperaba un objeto JSON.")
        name, note = payload.get("name"), payload.get("note")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            raise ValueError("El nombre debe tener entre 1 y 100 caracteres.")
        if not isinstance(note, str) or not 1 <= len(note.strip()) <= 2000:
            raise ValueError("La observación debe tener entre 1 y 2000 caracteres.")
        item = {
            "id": str(uuid.uuid4()),
            "name": name.strip(),
            "note": note.strip(),
            "created_at": int(time.time()),
        }
        if "grade" in payload:
            grade = payload["grade"]
            if type(grade) not in (int, float, Decimal):
                raise ValueError("La calificación debe ser un número entre 0 y 10.")
            grade = Decimal(str(grade))
            if not grade.is_finite() or not 0 <= grade <= 10:
                raise ValueError("La calificación debe ser un número entre 0 y 10.")
            # Máximo dos decimales para mantener la precisión esperada en el laboratorio.
            grade = grade.quantize(Decimal("0.01"))
            item["grade"] = grade
    except (ValueError, binascii.Error) as error:
        return response(400, {"error": str(error)})

    table.put_item(Item=item)
    return response(201, {"status": "ok", "id": item["id"]})
```

2. Haz clic en **Deploy**.

### 5.3 – Configurar variable de entorno

1. Ve a la pestaña **Configuration** → **Environment variables**.
2. Haz clic en **Edit**.
3. Haz clic en **Add environment variable**:
   - **Key:** `TABLE_NAME`
   - **Value:** `NOMBREALUMNO-notes` (nombre de tu tabla DynamoDB)
4. Haz clic en **Save**.

> **👉 Resultado:** La Lambda Writer está lista para escribir notas en DynamoDB.

### 5.4 – Crear Function URL

1. Ve a la pestaña **Configuration** → **Function URL**.
2. Haz clic en **Create function URL**.
3. En el formulario:
   - **Auth type:** `NONE` (sin autenticación, para laboratorio)
   - **Cors:** Habilita CORS
4. En **CORS configuration**:
   - **Allowed origins:** el origen de tu frontend (consulta el Lab 2); para curl no se necesita CORS.
   - **Allowed methods:** `POST`
   - **Allowed headers:** `Content-Type`
   - **Max age:** `300` (para poder comprobar cambios de CORS durante la clase).
5. Haz clic en **Save**.
6. Copia la **Function URL** y guárdala (la necesitarás para probar).

> **👉 Resultado:** La Lambda Writer tiene una URL pública con CORS habilitado.

---

## Paso 6 – Crear Lambda Reader

### 6.1 – Crear la función Lambda

1. En **Lambda → Event Functions**, haz clic en **Create Event Function**.
2. En el formulario:
   - **Function name:** `NOMBREALUMNO-Read`
   - **Runtime:** Python 3.12
   - **Execution role:** Selecciona **Use an existing role** → `NOMBREALUMNO-LambdaRole`
3. Haz clic en **Create Event Function**.

### 6.2 – Añadir el código

1. En el editor de código, reemplaza el contenido con:

```python
import json
import os
from decimal import Decimal

import boto3

table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def encode(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    raise TypeError(f"Tipo no admitido: {type(value).__name__}")


def response(status, data):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(data, default=encode, ensure_ascii=False),
    }


def lambda_handler(event, context):
    http = event.get("requestContext", {}).get("http")
    if http is not None and http.get("method") != "GET":
        return response(405, {"error": "Usa GET."})
    params = (event.get("queryStringParameters") or {}) if http is not None else event
    raw_limit = params.get("limit", 20)
    try:
        if type(raw_limit) not in (str, int):
            raise ValueError()
        limit = int(raw_limit)
        if not 1 <= limit <= 50:
            raise ValueError()
    except ValueError:
        return response(400, {"error": "limit debe ser un entero de 1 a 50."})

    page = table.scan(Limit=limit)
    return response(200, {"count": page.get("Count", 0), "items": page.get("Items", [])})
```

2. Haz clic en **Deploy**.

### 6.3 – Configurar variable de entorno

1. Ve a la pestaña **Configuration** → **Environment variables**.
2. Haz clic en **Edit**.
3. Haz clic en **Add environment variable**:
   - **Key:** `TABLE_NAME`
   - **Value:** `NOMBREALUMNO-notes` (nombre de tu tabla DynamoDB)
4. Haz clic en **Save**.

> **👉 Resultado:** La Lambda Reader está lista para leer notas de DynamoDB.

### 6.4 – Crear Function URL

1. Ve a la pestaña **Configuration** → **Function URL**.
2. Haz clic en **Create function URL**.
3. En el formulario:
   - **Auth type:** `NONE`
   - **Cors:** Habilita CORS
4. En **CORS configuration**:
   - **Allowed origins:** el origen de tu frontend (consulta el Lab 2); para curl no se necesita CORS.
   - **Allowed methods:** `GET`
   - **Allowed headers:** `Content-Type`
   - **Max age:** `300` (para poder comprobar cambios de CORS durante la clase).
5. Haz clic en **Save**.
6. Copia la **Function URL** y guárdala.

> **👉 Resultado:** La Lambda Reader tiene una URL pública con CORS habilitado.

---

## Paso 7 – Probar las Lambdas

### 7.1 – Probar Lambda Writer

1. Abre una terminal o usa una herramienta como Postman o curl.
2. Ejecuta:

```bash
curl -X POST https://TU-FUNCTION-URL-WRITER \
  -H "Content-Type: application/json" \
  -d '{"name":"Alumno de prueba","note":"Nota sintética","grade":8.5}'
```

Reemplaza `TU-FUNCTION-URL-WRITER` con la URL de la Lambda Writer.

> **✅ Resultado esperado:** Deberías recibir HTTP 201 y una respuesta como `{"status":"ok","id":"uuid-generado"}`.

### 7.2 – Probar Lambda Reader

1. Ejecuta:

```bash
curl 'https://TU-FUNCTION-URL-READER/?limit=10'
```

Reemplaza `TU-FUNCTION-URL-READER` con la URL de la Lambda Reader.

> **✅ Resultado esperado:** Deberías recibir una respuesta con el conteo de notas y la lista de elementos.

### 7.3 – Probar desde el navegador

1. Abre la consola del navegador (F12).
2. Ve a la pestaña **Console**.
3. Ejecuta:

```javascript
// Escribir una nota
fetch('https://TU-FUNCTION-URL-WRITER', {
  method: 'POST',
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({name: 'Bob', note: 'Nota desde el navegador'})
})
.then(r => r.json())
.then(d => console.log(d))

// Leer notas
fetch('https://TU-FUNCTION-URL-READER/?limit=20')
.then(r => r.json())
.then(d => console.log(d))
```

> **✅ Resultado esperado:** Las Lambdas funcionan correctamente desde el navegador.

---

## Paso 8 – Comprobar los datos y cerrar el laboratorio

- Registra tres notas ficticias: `grade: 8.5`, `grade: 0` y una sin el campo `grade`. La interfaz distingue «sin calificar» de cero.
- Conserva cada ID devuelto. Consulta por clave en DynamoDB y comprueba el nombre, la observación y la calificación. Si verificas inmediatamente por API, usa `GetItem` con lectura consistente. No uses un `Scan` corto para verificar que un ID nuevo se guardó.
- Con al menos tres elementos ya visibles, solicita `?limit=1` y `?limit=2` y comprueba el conteo. `Scan` no garantiza orden global y usa consistencia eventual por defecto.
- Para probar directamente en consola, usa `{"name":"Alumno de prueba","note":"Ejemplo","grade":8.5}` en Writer y `{"limit":2}` en Reader. Verás el sobre `statusCode`/`body` de la respuesta Lambda; por HTTP recibes el cuerpo JSON.
- Las Function URLs de este ejercicio son públicas. Usa una cuenta y datos de práctica, no datos reales; CORS no autentica. Verifica cuenta, región y prefijo antes de retirar solo los recursos propios al terminar: URLs/funciones, tabla, grupos de logs si existen y rol/política propios sin dependencias. Si continúas con el Lab 2, espera a terminar ambos.

Para comprobar el código de las guías sin servicios reales, desde la raíz del repo:

```bash
python3 "Clase 4/tests/test_lambda.py"
node "Clase 4/tests/frontend.test.cjs"
```

Las pruebas usan una tabla y respuestas simuladas. El paso con Function URLs reales sigue siendo una prueba aparte.

[Function URLs: formato de petición](https://docs.aws.amazon.com/lambda/latest/dg/urls-invocation.html) · [DynamoDB: Scan](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Scan.html)

## Resultado esperado

Al finalizar este laboratorio, cada alumno debe haber:

- ✅ Creado una tabla DynamoDB con `id` como clave primaria.
- ✅ Creado una policy IAM que permite acciones sobre DynamoDB.
- ✅ Creado un rol de Lambda con permisos a DynamoDB.
- ✅ Creado una Lambda Writer que inserta notas en DynamoDB.
- ✅ Creado una Lambda Reader que lee notas de DynamoDB.
- ✅ Configurado variables de entorno en ambas Lambdas.
- ✅ Creado Function URLs con CORS habilitado para ambas Lambdas.
- ✅ Probado las Lambdas desde curl y desde el navegador.
- ✅ Comprendido cómo Lambda y DynamoDB trabajan juntas.
- ✅ Aprendido a usar CORS para permitir acceso desde aplicaciones web.
