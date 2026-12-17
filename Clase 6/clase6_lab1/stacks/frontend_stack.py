"""
Frontend Stack - S3 Static Hosting
Sube el frontend a S3 con la URL del API inyectada
"""

import aws_cdk as cdk
from aws_cdk import aws_s3 as s3, aws_s3_deployment as s3_deployment, aws_cloudfront as cloudfront, aws_cloudfront_origins as origins
from constructs import Construct
from pathlib import Path

class FrontendStack(cdk.Stack):
    def __init__(self, scope: Construct, construct_id: str, lab_name: str, api_endpoint: str, **kwargs):
        super().__init__(scope, construct_id, **kwargs)
        bucket = s3.Bucket(
            self, "FrontendBucket", bucket_name=f"{lab_name}-frontend-{self.account}",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL, enforce_ssl=True,
            versioned=True, removal_policy=cdk.RemovalPolicy.DESTROY, auto_delete_objects=True,
        )
        site = cloudfront.Distribution(
            self, "DemoDistribution", default_root_object="index.html",
            price_class=cloudfront.PriceClass.PRICE_CLASS_100,
            default_behavior=cloudfront.BehaviorOptions(
                origin=origins.S3BucketOrigin.with_origin_access_control(bucket),
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
                response_headers_policy=cloudfront.ResponseHeadersPolicy.SECURITY_HEADERS,
            ),
        )
        s3_deployment.BucketDeployment(
            self, "DeployFrontend",
            sources=[
                s3_deployment.Source.asset(str(Path(__file__).parent.parent / "frontend"), exclude=["config.json"]),
                s3_deployment.Source.json_data("config.json", {"apiEndpoint": api_endpoint, "labName": lab_name}),
            ],
            destination_bucket=bucket, memory_limit=512,
        )
        cdk.CfnOutput(self, "FrontendBucketName", value=bucket.bucket_name)
        cdk.CfnOutput(self, "FrontendUrl", value=f"https://{site.distribution_domain_name}/")
        cdk.CfnOutput(self, "ApiEndpoint", value=api_endpoint)
