"""
Index Router Lambda
Enruta requests a los handlers apropiados según el método HTTP
"""

import json
import os
import time


def lambda_handler(event, context):
    """
    Router principal que dirige a los handlers específicos
    
    - Para /upload y /documents -> upload_handler
    - Para /query -> query_handler
    """
    
    print(f"Path: {event.get('path', '')}")
    print(f"HTTP Method: {event.get('httpMethod', '')}")
    
    # Demo temporal de clase, sin credenciales para los asistentes.
    expires_at = os.environ.get("DEMO_EXPIRES_AT")
    if expires_at and time.time() >= int(expires_at):
        return {"statusCode": 410, "headers": {"Access-Control-Allow-Origin": "*", "Content-Type": "application/json"},
                "body": json.dumps({"error": "La demo de clase ha terminado."})}

    # Determinar el handler basado en el path
    path = event.get('path', '')
    
    if path.endswith('/upload') or path.endswith('/documents'):
        print("Enviando a upload_handler")
        # Importar solo cuando se necesita
        from upload_handler import lambda_handler as upload_handler
        return upload_handler(event, context)
    elif path.endswith('/query'):
        print("Enviando a query_handler")
        # Importar solo cuando se necesita
        from query_handler import lambda_handler as query_handler
        return query_handler(event, context)
    else:
        print("Path no reconocido")
        return {
            "statusCode": 404,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "Content-Type,Authorization,X-Amz-Date,X-Amz-Security-Token",
                "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
            },
            "body": json.dumps({"error": f"Path no encontrado: {path}"}),
        }
