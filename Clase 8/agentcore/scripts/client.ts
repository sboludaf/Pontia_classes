import { randomUUID } from 'node:crypto';
import { CloudFormationClient, DescribeStacksCommand } from '@aws-sdk/client-cloudformation';
import { BedrockAgentCoreClient, InvokeHarnessCommand } from '@aws-sdk/client-bedrock-agentcore';
import { BedrockAgentCoreControlClient, GetHarnessCommand } from '@aws-sdk/client-bedrock-agentcore-control';

export const region = process.env.AWS_REGION ?? process.env.AWS_DEFAULT_REGION ?? 'eu-west-1';
export const stackName = `PontiaClase8-${(process.env.LAB_NAME ?? 'usuarios_cdk').replaceAll('_', '-')}`;
export const data = new BedrockAgentCoreClient({ region, maxAttempts: 3 });
export const control = new BedrockAgentCoreControlClient({ region, maxAttempts: 3 });
export async function outputs(requireHarness = true): Promise<Record<string, string>> {
  const client = new CloudFormationClient({ region });
  try {
    const response = await client.send(new DescribeStacksCommand({ StackName: stackName }));
    const result: Record<string, string> = {};
    for (const item of response.Stacks?.[0]?.Outputs ?? []) {
      if (item.OutputKey && item.OutputValue) result[item.OutputKey] = item.OutputValue;
    }
    if (requireHarness && !result.HarnessArn) throw new Error('El stack no contiene Harness. El modo support solo prepara recursos para la consola.');
    return result;
  } finally { client.destroy(); }
}
export async function waitReady(harnessId: string): Promise<void> {
  const deadline = Date.now() + 600_000;
  while (Date.now() < deadline) {
    const { harness } = await control.send(new GetHarnessCommand({ harnessId }));
    if (harness?.status === 'READY') return;
    if (harness?.status?.includes('FAILED')) throw new Error(`${harness.status}: ${harness.failureReason}`);
    console.log(`Esperando Harness: ${harness?.status}`);
    await new Promise(resolve => setTimeout(resolve, 10_000));
  }
  throw new Error('Harness no llegó a READY en 10 minutos.');
}
export async function invoke(harnessArn: string, prompt: string, options: {
  sessionId?: string; actorId?: string; qualifier?: string; print?: boolean;
} = {}) {
  const sessionId = options.sessionId ?? randomUUID();
  const response = await data.send(new InvokeHarnessCommand({
    harnessArn, runtimeSessionId: sessionId,
    actorId: options.actorId ?? 'alumno_demo', qualifier: options.qualifier ?? 'clase',
    messages: [{ role: 'user', content: [{ text: prompt }] }],
  }));
  if (!response.stream) throw new Error('InvokeHarness no devolvió stream.');
  let text = '';
  const tools: string[] = [];
  const toolResults: unknown[] = [];
  let stopReason = '';
  for await (const event of response.stream) {
    if (event.runtimeClientError) throw new Error(`Runtime: ${event.runtimeClientError.message}`);
    if (event.validationException) throw new Error(`Validation: ${event.validationException.message}`);
    if (event.internalServerException) throw new Error(`Server: ${event.internalServerException.message}`);
    const use = event.contentBlockStart?.start?.toolUse;
    if (use?.name) {
      tools.push(use.name);
      if (options.print) process.stderr.write(`\n[tool: ${use.name}]\n`);
    }
    const delta = event.contentBlockDelta?.delta;
    if (delta?.text) {
      text += delta.text;
      if (options.print) process.stdout.write(delta.text);
    }
    if (delta?.toolResult) toolResults.push(delta.toolResult);
    if (event.messageStop?.stopReason) stopReason = event.messageStop.stopReason;
  }
  if (stopReason !== 'end_turn') throw new Error(`Invocación incompleta: ${stopReason || 'sin messageStop'}`);
  if (options.print) process.stdout.write('\n');
  const answerText = text.replace(/<thinking>[\s\S]*?<\/thinking>/gi, '').trim();
  return { text, answerText, tools, toolResults, sessionId, stopReason };
}
