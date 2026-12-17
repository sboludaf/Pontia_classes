"""
Upload Handler Lambda
Procesa la subida de documentos PDF y los indexa en Bedrock Knowledge Base
"""

import json
import boto3
import os
from datetime import datetime
import uuid
from decimal import Decimal
import base64

s3_client = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")
bedrock_agent_client = boto3.client("bedrock-agent")

DOCUMENTS_BUCKET = os.environ["DOCUMENTS_BUCKET"]
DOCUMENTS_TABLE = os.environ["DOCUMENTS_TABLE"]
KNOWLEDGE_BASE_ID = os.environ["KNOWLEDGE_BASE_ID"]
DATA_SOURCE_ID = os.environ["DATA_SOURCE_ID"]

documents_table = dynamodb.Table(DOCUMENTS_TABLE)


def lambda_handler(event, context):
    """
    Maneja la subida de documentos PDF

    Flujo:
    1. Recibe PDF desde API
    2. Guarda en S3
    3. Registra en DynamoDB
    4. Dispara sincronizacion (ingestion job) de Bedrock Knowledge Base
    """

    print("Upload request received")

    try:
        # ==================== PARSE REQUEST ====================
        if event.get("httpMethod") == "OPTIONS":
            print("Manejando request OPTIONS")
            response = {
                "statusCode": 200,
                "headers": {
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Headers": "Content-Type,Authorization,X-Amz-Date,X-Amz-Security-Token,filename",
                    "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
                },
                "body": "",
            }
            return response

        if event.get("httpMethod") == "GET":
            # Listar documentos
            return list_documents()

        if event.get("httpMethod") != "POST":
            return error_response(400, "Método no permitido")

        # ==================== EXTRAER DATOS ====================
        body = event.get("body", "")
        headers = {str(k).lower(): v for k, v in (event.get("headers") or {}).items()}
        query_params = event.get("queryStringParameters") or {}
        filename = headers.get("filename") or query_params.get("filename") or "document.pdf"
        filename = str(filename).replace(chr(92), "/").rsplit("/", 1)[-1].strip()
        if not filename.lower().endswith(".pdf") or len(filename) > 160:
            return error_response(400, "Usa un nombre de archivo .pdf de hasta 160 caracteres.")

        # API Gateway codifica como base64 el binario que entrega a Lambda.
        content_type = (headers.get("content-type") or "").lower().split(";", 1)[0].strip()
        if content_type != "application/pdf" or not event.get("isBase64Encoded", False):
            return error_response(400, "Envía el PDF como binario con Content-Type: application/pdf.")
        try:
            file_content_bytes = base64.b64decode(body, validate=True)
        except (ValueError, TypeError):
            return error_response(400, "No se pudo decodificar el PDF.")
        if not file_content_bytes.startswith(b"%PDF-"):
            return error_response(400, "La demo admite únicamente PDF.")
        # Dejar margen para el crecimiento de base64 y los metadatos de la petición.
        if len(file_content_bytes) > 4 * 1024 * 1024:
            return error_response(400, "El PDF supera los 4 MiB de la demo.")

        # ==================== GENERAR DOCUMENT ID ====================
        document_id = f"doc-{str(uuid.uuid4())[:8]}"

        # ==================== GUARDAR EN S3 ====================
        # Guardar directamente en documents/ para que Bedrock KB lo indexe
        s3_key = f"documents/{document_id}-{filename}"

        try:
            s3_client.put_object(
                Bucket=DOCUMENTS_BUCKET,
                Key=s3_key,
                Body=file_content_bytes,
                ContentType=content_type,
            )
            print(f"Documento guardado en S3: {document_id}")
        except Exception as e:
            print(f"Error al guardar en S3: {type(e).__name__}")
            return error_response(500, "Error al guardar el documento en S3.")

        # ==================== REGISTRAR EN DYNAMODB ====================
        try:
            documents_table.put_item(
                Item={
                    "document_id": document_id,
                    "filename": filename,
                    "upload_date": datetime.utcnow().isoformat(),
                    "s3_path": f"s3://{DOCUMENTS_BUCKET}/{s3_key}",
                    "status": "processing",
                    "kb_status": "pending",
                    "metadata": {
                        "size_bytes": len(file_content_bytes),
                        "upload_timestamp": datetime.utcnow().isoformat(),
                    },
                }
            )
            print(f"Documento registrado en DynamoDB: {document_id}")
        except Exception as e:
            print(f"Error al registrar en DynamoDB: {type(e).__name__}")
            return error_response(500, "Error al registrar el documento en DynamoDB.")

        # ==================== DISPARAR SINCRONIZACION DE BEDROCK KB ====================
        sync_execution_id = None
        try:
            sync_response = bedrock_agent_client.start_ingestion_job(
                knowledgeBaseId=KNOWLEDGE_BASE_ID,
                dataSourceId=DATA_SOURCE_ID,
            )
            sync_execution_id = sync_response["ingestionJob"]["ingestionJobId"]
            print(f"Ingestion job de Bedrock KB iniciado: {sync_execution_id}")

        except Exception as e:
            print(f"No se pudo iniciar la ingesta: {type(e).__name__}")

        if sync_execution_id:
            try:
                documents_table.update_item(
                    Key={"document_id": document_id},
                    UpdateExpression="SET kb_status = :syncing, kb_sync_id = :sync_id",
                    ExpressionAttributeValues={
                        ":syncing": "syncing",
                        ":sync_id": sync_execution_id,
                    },
                )
            except Exception as e:
                print(f"No se pudo actualizar el estado de la ingesta: {type(e).__name__}")

        # ==================== RESPUESTA ====================
        return success_response(
            201,
            {
                "message": (
                    "PDF subido. La sincronización se ha iniciado. Espera a que termine antes de consultar."
                    if sync_execution_id else
                    "PDF subido, pero no se pudo iniciar la sincronización. "
                    "Revisa el historial de la fuente en Bedrock y ejecuta Sync si no hay una ingesta activa. "
                    "No vuelvas a subir el PDF."
                ),
                "document_id": document_id,
                "filename": filename,
                "status": "processing",
                "ingestion_job_id": sync_execution_id,
                "kb_status": "syncing" if sync_execution_id else "pending",
            },
        )

    except Exception as e:
        print(f"Error no controlado: {type(e).__name__}")
        return error_response(500, "Error interno.")


def decimal_to_obj(obj):
    """Convierte Decimal a tipos nativos de Python para JSON serialization"""
    if isinstance(obj, list):
        return [decimal_to_obj(i) for i in obj]
    elif isinstance(obj, dict):
        return {k: decimal_to_obj(v) for k, v in obj.items()}
    elif isinstance(obj, Decimal):
        if obj % 1 == 0:
            return int(obj)
        else:
            return float(obj)
    else:
        return obj


def list_documents():
    """Lista todos los documentos"""
    try:
        response = documents_table.scan()
        items = response.get("Items", [])

        # Convertir Decimal a tipos nativos
        items = decimal_to_obj(items)

        return success_response(200, {"documents": items, "count": len(items)})
    except Exception as e:
        print("Error al listar documentos.")
        return error_response(500, "Error al listar documentos.")


def success_response(status_code, body):
    """Retorna respuesta exitosa"""
    response = {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,Authorization,X-Amz-Date,X-Amz-Security-Token,filename",
            "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
        },
        "body": json.dumps(body),
    }
    return response


def error_response(status_code, message):
    """Retorna respuesta de error"""
    response = {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,Authorization,X-Amz-Date,X-Amz-Security-Token,filename",
            "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
        },
        "body": json.dumps({"error": message}),
    }
    return response
