import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import * as cdk from 'aws-cdk-lib';
import * as ac from 'aws-cdk-lib/aws-bedrockagentcore';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import type { Construct } from 'constructs';

interface Props extends cdk.StackProps { readonly suffix: string; readonly supportOnly: boolean }
const local = (relative: string) => fileURLToPath(new URL(`../${relative}`, import.meta.url));
interface JsonSchema {
  readonly type: string;
  readonly description?: string;
  readonly properties?: Record<string, JsonSchema>;
  readonly required?: string[];
}
function toolSchema(filename: string): ac.ToolSchema {
  const raw = JSON.parse(readFileSync(local(`schemas/${filename}.json`), 'utf8')) as {
    name: string; description: string; inputSchema: JsonSchema;
  }[];
  const convert = (schema: JsonSchema): ac.SchemaDefinition => ({
    type: ac.SchemaDefinitionType.of(schema.type), description: schema.description,
    required: schema.required,
    properties: schema.properties && Object.fromEntries(Object.entries(schema.properties).map(([k, v]) => [k, convert(v)])),
  });
  return ac.ToolSchema.fromInline(raw.map(tool => ({ ...tool, inputSchema: convert(tool.inputSchema) })));
}

export class PontiaStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props: Props) {
    super(scope, id, props);
    const name = `pontia8_${props.suffix}`;
    const foundationModel = 'amazon.nova-micro-v1:0';
    const modelId = `eu.${foundationModel}`;
    cdk.Tags.of(this).add('Project', 'PontiaClase8');
    cdk.Tags.of(this).add('Lab', props.suffix);
    const trust = (resource: string) => new iam.ServicePrincipal('bedrock-agentcore.amazonaws.com', {
      conditions: { StringEquals: { 'aws:SourceAccount': this.account },
        ...(props.supportOnly ? {} : { ArnLike: { 'aws:SourceArn': `arn:${this.partition}:bedrock-agentcore:${this.region}:${this.account}:${resource}` } }) },
    });
    const table = new dynamodb.Table(this, 'UsersTable', {
      partitionKey: { name: 'alumnoId', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'usuarioId', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    const roleName = (purpose: string) => props.supportOnly
      ? `pontia-lab1-${props.suffix.replaceAll('_', '-')}-${purpose}` : undefined;
    const makeFunction = (logicalId: string, folder: string) => {
      const logGroup = new logs.LogGroup(this, `${logicalId}Logs`, {
        retention: logs.RetentionDays.ONE_WEEK, removalPolicy: cdk.RemovalPolicy.DESTROY,
      });
      const fn = new lambda.Function(this, logicalId, {
        functionName: roleName(folder === 'read-users' ? 'usuarios-lectura' : 'usuarios-escritura'),
        runtime: lambda.Runtime.NODEJS_22_X, handler: 'index.handler',
        code: lambda.Code.fromAsset(local(`functions/${folder}`)),
        memorySize: 128, timeout: cdk.Duration.seconds(20), logGroup,
        environment: { USERS_TABLE: table.tableName },
      });
      if (props.supportOnly) {
        const role = fn.role?.node.defaultChild;
        if (!(role instanceof iam.CfnRole)) throw new Error('No se encontró el rol de ejecución Lambda.');
        role.roleName = roleName(folder === 'read-users' ? 'lambda-lectura' : 'lambda-escritura');
      }
      return fn;
    };
    const reader = makeFunction('ReadUsersFunction', 'read-users');
    const writer = makeFunction('WriteUsersFunction', 'write-users');
    table.grant(reader, 'dynamodb:GetItem', 'dynamodb:Query');
    table.grant(writer, 'dynamodb:PutItem', 'dynamodb:DeleteItem');
    const gatewayPrefix = name.replaceAll('_', '-');
    const gatewayRole = new iam.Role(this, 'GatewayRole', {
      roleName: roleName('gateway'),
      assumedBy: trust(`gateway/${gatewayPrefix}-*`),
    });
    reader.grantInvoke(gatewayRole);
    writer.grantInvoke(gatewayRole);
    let gateway: ac.Gateway | undefined;
    let memory: ac.Memory | undefined;
    if (!props.supportOnly) {
      gateway = new ac.Gateway(this, 'Gateway', {
        gatewayName: gatewayPrefix, role: gatewayRole,
        authorizerConfiguration: ac.GatewayAuthorizer.usingAwsIam(),
        protocolConfiguration: ac.GatewayProtocol.mcp({ supportedVersions: [ac.MCPProtocolVersion.MCP_2025_03_26] }),
      });
      gateway.addLambdaTarget('ReadTarget', {
        gatewayTargetName: 'read', lambdaFunction: reader, toolSchema: toolSchema('read-users'),
      });
      gateway.addLambdaTarget('WriteTarget', {
        gatewayTargetName: 'write', lambdaFunction: writer, toolSchema: toolSchema('write-users'),
      });
      gateway.applyRemovalPolicy(cdk.RemovalPolicy.DESTROY);
      memory = new ac.Memory(this, 'Memory', {
        memoryName: `${name}_memory`, expirationDuration: cdk.Duration.days(7),
        memoryStrategies: [
          ac.MemoryStrategy.usingUserPreference({ strategyName: 'Preferences', namespaces: ['/preferences/{actorId}/'] }),
          ac.MemoryStrategy.usingSemantic({ strategyName: 'Facts', namespaces: ['/facts/{actorId}/'] }),
          ac.MemoryStrategy.usingSummarization({ strategyName: 'Summaries', namespaces: ['/summaries/{actorId}/{sessionId}/'] }),
        ],
      });
      for (const child of memory.node.findAll()) {
        if (child instanceof ac.CfnMemory) child.applyRemovalPolicy(cdk.RemovalPolicy.DESTROY);
      }
    }
    const executionRole = new iam.Role(this, 'HarnessRole', {
      roleName: roleName('harness'),
      assumedBy: new iam.ServicePrincipal('bedrock-agentcore.amazonaws.com', {
        conditions: { StringEquals: { 'aws:SourceAccount': this.account }, ...(props.supportOnly ? {} : { ArnLike: {
          'aws:SourceArn': [
            `arn:${this.partition}:bedrock-agentcore:${this.region}:${this.account}:harness/${name}${props.supportOnly ? '_*' : '-*'}`,
            `arn:${this.partition}:bedrock-agentcore:${this.region}:${this.account}:runtime/*`,
          ],
        } }) },
      }),
    });
    executionRole.addToPolicy(new iam.PolicyStatement({
      actions: ['bedrock:InvokeModel', 'bedrock:InvokeModelWithResponseStream'],
      resources: [
        `arn:${this.partition}:bedrock:${this.region}:${this.account}:inference-profile/${modelId}`,
        `arn:${this.partition}:bedrock:eu-*::foundation-model/${foundationModel}`,
      ],
    }));
    if (gateway && memory) {
      gateway.grantInvoke(executionRole);
      gateway.grantRead(executionRole);
      memory.grantRead(executionRole);
      memory.grantWrite(executionRole);
    } else {
      // Recursos creados por alumnos: cualquier nombre en esta cuenta y región.
      executionRole.addToPolicy(new iam.PolicyStatement({
        actions: ['bedrock-agentcore:InvokeGateway', 'bedrock-agentcore:GetGateway'],
        resources: [`arn:${this.partition}:bedrock-agentcore:${this.region}:${this.account}:gateway/*`],
      }));
      executionRole.addToPolicy(new iam.PolicyStatement({
        actions: ['bedrock-agentcore:CreateEvent', 'bedrock-agentcore:GetEvent', 'bedrock-agentcore:ListEvents',
          'bedrock-agentcore:RetrieveMemoryRecords', 'bedrock-agentcore:ListMemoryRecords', 'bedrock-agentcore:GetMemoryRecord', 'bedrock-agentcore:GetMemory'],
        resources: [`arn:${this.partition}:bedrock-agentcore:${this.region}:${this.account}:memory/*`],
      }));
    }
    executionRole.addToPolicy(new iam.PolicyStatement({
      actions: ['ecr-public:GetAuthorizationToken', 'sts:GetServiceBearerToken'], resources: ['*'],
    }));
    executionRole.addToPolicy(new iam.PolicyStatement({
      actions: ['xray:PutTraceSegments', 'xray:PutTelemetryRecords', 'xray:GetSamplingRules', 'xray:GetSamplingTargets'], resources: ['*'],
    }));
    executionRole.addToPolicy(new iam.PolicyStatement({
      actions: ['logs:CreateLogGroup', 'logs:DescribeLogStreams', 'logs:CreateLogStream', 'logs:PutLogEvents', 'logs:PutResourcePolicy'],
      resources: [`arn:${this.partition}:logs:${this.region}:${this.account}:log-group:/aws/bedrock-agentcore/runtimes/*`],
    }));
    executionRole.addToPolicy(new iam.PolicyStatement({ actions: ['logs:DescribeLogGroups'],
      resources: [`arn:${this.partition}:logs:${this.region}:${this.account}:log-group:*`] }));
    executionRole.addToPolicy(new iam.PolicyStatement({
      actions: ['bedrock-agentcore:GetWorkloadAccessToken'], resources: [
        `arn:${this.partition}:bedrock-agentcore:${this.region}:${this.account}:workload-identity-directory/default`,
        `arn:${this.partition}:bedrock-agentcore:${this.region}:${this.account}:workload-identity-directory/default/workload-identity/*`,
      ],
    }));
    const passRoles = new iam.ManagedPolicy(this, 'StudentPassRoles', {
      description: 'Permite pasar exclusivamente los roles preparados para AgentCore. Complementa los permisos de laboratorio del alumno.',
      statements: [new iam.PolicyStatement({
        actions: ['iam:PassRole'], resources: [gatewayRole.roleArn, executionRole.roleArn],
        conditions: { StringEquals: { 'iam:PassedToService': 'bedrock-agentcore.amazonaws.com' } },
      })],
    });
    const outputs: Record<string, string> = {
      UsersTableName: table.tableName, UsersTableArn: table.tableArn,
      ReadFunctionName: reader.functionName, ReadFunctionArn: reader.functionArn,
      WriteFunctionName: writer.functionName, WriteFunctionArn: writer.functionArn,
      GatewayRoleArn: gatewayRole.roleArn, HarnessRoleArn: executionRole.roleArn,
      StudentPassRolesPolicyArn: passRoles.managedPolicyArn,
      HarnessNamePrefix: props.supportOnly ? `${name}_` : name,
      GatewayNamePrefix: props.supportOnly ? `${gatewayPrefix}-` : gatewayPrefix,
      MemoryNamePrefix: `${name}_`, ModelId: modelId,
      LabMode: props.supportOnly ? 'support' : 'full',
    };
    if (gateway && memory) {
      outputs.GatewayArn = gateway.gatewayArn;
      outputs.MemoryArn = memory.memoryArn;
      outputs.MemoryId = memory.memoryId;
      const harness = new ac.CfnHarness(this, 'Harness', {
        harnessName: name, executionRoleArn: executionRole.roleArn,
        model: { bedrockModelConfig: { modelId, maxTokens: 1024, temperature: 0.1, apiFormat: 'converse_stream' } },
        systemPrompt: [{ text: readFileSync(local('system-prompt.txt'), 'utf8') + (process.env.LAB_PROMPT_SUFFIX ?? '') }],
        tools: [{ type: 'agentcore_gateway', name: 'pontia', config: { agentCoreGateway: {
          gatewayArn: gateway.gatewayArn, outboundAuth: { awsIam: {} },
        } } }],
        allowedTools: ['@pontia/*'],
        memory: { agentCoreMemoryConfiguration: { arn: memory.memoryArn, messagesCount: 20 } },
        maxIterations: 6, maxTokens: 4096, timeoutSeconds: 120,
      });
      harness.node.addDependency(executionRole, gateway);
      harness.applyRemovalPolicy(cdk.RemovalPolicy.DESTROY);
      const endpoint = new ac.CfnHarnessEndpoint(this, 'ClassEndpoint', {
        harnessId: harness.attrHarnessId, endpointName: 'clase',
        targetVersion: process.env.LAB_TARGET_VERSION ?? harness.attrVersion,
      });
      endpoint.applyRemovalPolicy(cdk.RemovalPolicy.DESTROY);
      outputs.HarnessArn = harness.attrArn;
      outputs.HarnessId = harness.attrHarnessId;
      outputs.HarnessVersion = harness.attrVersion;
      outputs.EndpointName = 'clase';
      outputs.ConsoleUrl = `https://${this.region}.console.aws.amazon.com/bedrock-agentcore/harnesses?region=${this.region}`;
    }
    for (const [key, value] of Object.entries(outputs)) new cdk.CfnOutput(this, key, { value });
  }
}
