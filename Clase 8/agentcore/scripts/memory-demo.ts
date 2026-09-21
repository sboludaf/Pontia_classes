import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { ListEventsCommand, RetrieveMemoryRecordsCommand } from '@aws-sdk/client-bedrock-agentcore';
import { control, data, invoke, outputs, waitReady } from './client.js';

try {
  const out = await outputs();
  await waitReady(out.HarnessId);
  const actorId = `memory_${randomUUID().replaceAll('-', '')}`;
  const sessionId = randomUUID();
  console.log(`Actor de prueba: ${actorId}; sesión inicial: ${sessionId}`);
  await invoke(out.HarnessArn,
    'Mi formato preferido para listar usuarios es una tabla Markdown. Prefiero respuestas en español. Recuerda estas preferencias para futuras conversaciones.',
    { actorId, sessionId });
  const events = await data.send(new ListEventsCommand({ memoryId: out.MemoryId, actorId, sessionId, maxResults: 10 }));
  assert((events.events?.length ?? 0) > 0, 'No se encontraron eventos persistidos en Memory.');
  console.log('Eventos persistidos en Memory: verificados. Esperando extracción de preferencias...');
  const deadline = Date.now() + 300_000;
  let extracted = false;
  while (Date.now() < deadline) {
    const records = await data.send(new RetrieveMemoryRecordsCommand({
      memoryId: out.MemoryId, namespace: `/preferences/${actorId}/`,
      searchCriteria: { searchQuery: 'preferred user listing format Markdown table language', topK: 5 },
    }));
    const content = records.memoryRecordSummaries?.map(record => record.content?.text ?? '').join(' ') ?? '';
    if (/Markdown/i.test(content)) {
      console.log('Registro de preferencias extraído con Markdown: verificado.');
      extracted = true;
      break;
    }
    await new Promise(resolve => setTimeout(resolve, 15_000));
  }
  assert(extracted, 'No se observó extracción en 5 minutos; revisar estrategias/servicio, no asumir memoria validada.');
  const recalled = await invoke(out.HarnessArn, 'Sin consultar ni listar usuarios y sin usar herramientas, dime exclusivamente cuál es mi formato preferido para las listas.', {
    actorId, sessionId: randomUUID(),
  });
  assert.equal(recalled.tools.length, 0, 'Una pregunta de preferencias no debe invocar tools de usuarios.');
  console.log(recalled.answerText);
  assert(/Markdown/i.test(recalled.answerText), 'No recuperó Markdown en una sesión nueva.');
  const other = await data.send(new RetrieveMemoryRecordsCommand({
    memoryId: out.MemoryId, namespace: `/preferences/other_${randomUUID().replaceAll('-', '')}/`,
    searchCriteria: { searchQuery: 'preferred user listing format', topK: 5 },
  }));
  assert.equal(other.memoryRecordSummaries?.length ?? 0, 0, 'El namespace de otro actor devolvió datos inesperados.');
  console.log('Verificados: persistencia, extracción a largo plazo, recuperación en sesión nueva y namespace de otro actor vacío.');
} catch (error) {
  console.error(error instanceof Error ? error.message : error);
  process.exitCode = 1;
} finally { control.destroy(); data.destroy(); }
