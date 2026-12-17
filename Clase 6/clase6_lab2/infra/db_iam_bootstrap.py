import boto3


def ecs_client():
    return boto3.client("ecs")


def on_event(event, context):
    if event["RequestType"] == "Delete":
        return {"PhysicalResourceId": event.get("PhysicalResourceId", "LotteryIamRole")}

    properties = event["ResourceProperties"]
    response = ecs_client().run_task(
        cluster=properties["ClusterArn"],
        taskDefinition=properties["TaskDefinitionArn"],
        launchType="FARGATE",
        count=1,
        networkConfiguration={
            "awsvpcConfiguration": {
                "subnets": properties["SubnetIds"],
                "securityGroups": [properties["SecurityGroupId"]],
                "assignPublicIp": "ENABLED",
            }
        },
    )
    if response.get("failures") or len(response.get("tasks", [])) != 1:
        raise RuntimeError(f"No se pudo ejecutar el bootstrap: {response.get('failures')}")
    return {
        "PhysicalResourceId": "LotteryIamRole",
        "Data": {
            "TaskArn": response["tasks"][0]["taskArn"],
            "ClusterArn": properties["ClusterArn"],
        },
    }


def is_complete(event, context):
    if event["RequestType"] == "Delete":
        return {"IsComplete": True}

    response = ecs_client().describe_tasks(
        cluster=event["Data"]["ClusterArn"],
        tasks=[event["Data"]["TaskArn"]],
    )
    if response.get("failures"):
        raise RuntimeError(f"No se pudo consultar el bootstrap: {response['failures']}")
    if not response["tasks"] or response["tasks"][0]["lastStatus"] != "STOPPED":
        return {"IsComplete": False}
    task = response["tasks"][0]
    if task.get("containers") and task["containers"][0].get("exitCode") is None:
        return {"IsComplete": False}
    if not task.get("containers") or task["containers"][0].get("exitCode") != 0:
        raise RuntimeError(
            f"El bootstrap SQL falló: {task.get('stoppedReason', 'revisar CloudWatch Logs')}"
        )
    return {"IsComplete": True}
