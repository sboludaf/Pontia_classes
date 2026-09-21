import assert from 'node:assert/strict';
import { test } from 'node:test';
import { App } from 'aws-cdk-lib';
import { Template } from 'aws-cdk-lib/assertions';
import { PontiaStack } from '../lib/stack.js';

for (const supportOnly of [true, false]) {
  test(`infraestructura ${supportOnly ? 'base sin agentes' : 'completa'} y permisos de datos`, () => {
    const template = Template.fromStack(new PontiaStack(new App(), 'Test', {
      suffix: supportOnly ? 'aula' : 'usuarios_cdk', supportOnly,
      env: { account: '123456789012', region: 'eu-west-1' },
    }));
    template.resourceCountIs('AWS::DynamoDB::Table', 1);
    template.resourceCountIs('AWS::Lambda::Function', 2);
    for (const type of ['Gateway', 'Memory', 'Harness', 'HarnessEndpoint']) {
      template.resourceCountIs(`AWS::BedrockAgentCore::${type}`, supportOnly ? 0 : 1);
    }
    template.resourceCountIs('AWS::BedrockAgentCore::GatewayTarget', supportOnly ? 0 : 2);
    const policies = template.findResources('AWS::IAM::Policy');
    for (const [label, expected] of [
      ['ReadUsersFunction', ['dynamodb:GetItem', 'dynamodb:Query']],
      ['WriteUsersFunction', ['dynamodb:DeleteItem', 'dynamodb:PutItem']],
    ] as const) {
      const policy = Object.entries(policies).find(([id]) => id.startsWith(label))?.[1];
      assert(policy);
      const actions = policy.Properties.PolicyDocument.Statement.flatMap((statement: { Action: string | string[] }) =>
        [statement.Action].flat().filter((action: string) => action.startsWith('dynamodb:')));
      assert.deepEqual(actions.sort(), [...expected].sort());
    }
    const harnessPolicy = Object.entries(policies).find(([id]) => id.startsWith('HarnessRole'))?.[1];
    assert(!JSON.stringify(harnessPolicy).includes('dynamodb:'), 'Harness no debe acceder directamente a DynamoDB');
    if (supportOnly) {
      const policyText = JSON.stringify(harnessPolicy);
      assert(policyText.includes(':bedrock-agentcore:eu-west-1:123456789012:gateway/*'));
      assert(policyText.includes(':bedrock-agentcore:eu-west-1:123456789012:memory/*'));
      const roles = template.findResources('AWS::IAM::Role');
      for (const prefix of ['GatewayRole', 'HarnessRole']) {
        const role = Object.entries(roles).find(([id]) => id.startsWith(prefix))?.[1];
        const trust = JSON.stringify(role.Properties.AssumeRolePolicyDocument);
        assert(!trust.includes('aws:SourceArn'), 'La base permite nombres libres');
        assert(trust.includes('aws:SourceAccount'), 'Debe conservar la restricción de cuenta');
      }
    }
  });
}
