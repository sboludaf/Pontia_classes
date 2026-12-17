#!/usr/bin/env python3
"""
RAG Lab - AWS CDK Application
Despliegue completo de una aplicación RAG con Bedrock Knowledge Base, Lambda, API Gateway y Bedrock
"""

import aws_cdk as cdk
import time
from stacks.storage_stack import StorageStack
from stacks.knowledge_base_stack import KnowledgeBaseStack
from stacks.lambda_stack import LambdaStack
from stacks.api_stack import ApiStack
from stacks.frontend_stack import FrontendStack


def boolean_context(app, key):
    """Los valores de JSON son booleanos; CDK CLI entrega cadenas."""
    value = app.node.try_get_context(key)
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in {"true", "false"}:
        return value.lower() == "true"
    raise ValueError(f"{key} debe ser true o false")


class RagLabApp(cdk.App):
    """Sintetiza juntos los stacks para conservar las referencias y exports de CDK."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        lab_name = (self.node.try_get_context("lab_name") or "rag-lab").lower()
        region = self.node.try_get_context("region") or "eu-west-1"
        upload_frontend = boolean_context(self, "upload_frontend")
        public_demo = boolean_context(self, "public_demo")
        if self.node.try_get_context("stack"):
            raise ValueError("El contexto -c stack ya no se usa. Sintetiza todos los stacks "
                             "y selecciona por nombre en CDK si es necesario.")
        if upload_frontend and not public_demo:
            raise ValueError("La web sin firma AWS requiere -c public_demo=true")
        if public_demo and not upload_frontend:
            raise ValueError("La demo pública requiere -c upload_frontend=true")

        demo_expires_at = None
        if public_demo:
            value = self.node.try_get_context("demo_expires_at")
            if not isinstance(value, (str, int)) or not str(value).isascii() or not str(value).isdigit():
                raise ValueError("Usa -c demo_expires_at=<epoch UTC en segundos>")
            demo_expires_at = int(value)
            if not 0 < demo_expires_at - time.time() <= 8 * 60 * 60:
                raise ValueError("demo_expires_at debe estar en el futuro y a un máximo de 8 horas")

        # ==================== STORAGE STACK ====================
        storage_stack = StorageStack(
            self,
            f"{lab_name}-storage",
            lab_name=lab_name,
            env=cdk.Environment(region=region)
        )
        
        # ==================== KNOWLEDGE BASE STACK ====================
        kb_stack = KnowledgeBaseStack(
            self,
            f"{lab_name}-kb",
            lab_name=lab_name,
            documents_bucket=storage_stack.documents_bucket,
            env=cdk.Environment(region=region)
        )
        kb_stack.add_dependency(storage_stack)

        # ==================== LAMBDA STACK ====================
        lambda_stack = LambdaStack(
            self,
            f"{lab_name}-lambdas",
            lab_name=lab_name,
            documents_bucket=storage_stack.documents_bucket,
            documents_table=storage_stack.documents_table,
            queries_table=storage_stack.queries_table,
            knowledge_base_id=kb_stack.knowledge_base.knowledge_base_id,
            data_source_id=kb_stack.data_source.data_source_id,
            knowledge_base_arn=kb_stack.knowledge_base_arn,
            data_source_arn=kb_stack.data_source_arn,
            demo_expires_at=demo_expires_at,
            env=cdk.Environment(region=region)
        )
        lambda_stack.add_dependency(storage_stack)
        lambda_stack.add_dependency(kb_stack)
        
        # ==================== API STACK ====================
        api_stack = ApiStack(
            self,
            f"{lab_name}-api",
            lab_name=lab_name,
            upload_function=lambda_stack.upload_function,
            query_function=lambda_stack.query_function,
            public_demo=public_demo,
            env=cdk.Environment(region=region)
        )
        api_stack.add_dependency(lambda_stack)
        
        # ==================== FRONTEND STACK ====================
        if upload_frontend:
            api_endpoint_str = str(api_stack.api_endpoint)
            frontend_stack = FrontendStack(
                self,
                f"{lab_name}-frontend",
                lab_name=lab_name,
                api_endpoint=api_endpoint_str,
                env=cdk.Environment(region=region)
            )
            frontend_stack.add_dependency(api_stack)


if __name__ == "__main__":
    app = RagLabApp()
    app.synth()
