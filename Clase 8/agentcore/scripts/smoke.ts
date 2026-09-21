import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { control, data, invoke, outputs, waitReady } from './client.js';
import { call, checkBase, lambdas } from './base-check.js';

try {
  const out = await outputs();
  await checkBase(out);
  await waitReady(out.HarnessId);
  const actorId = `smoke_${randomUUID().replaceAll('-', '')}`;
  const sessionId = randomUUID();
  const key = { alumnoId: actorId, usuarioId: 'u_agente' };
  try {
    const created = await invoke(out.HarnessArn,
      `Mi alumnoId es ${actorId}. Crea el usuario ficticio u_agente con nombre Usuario Agente y email agente@example.com.`,
      { sessionId, actorId, print: true });
    assert(created.tools.some(name => name.includes('write_users')), 'No ejecutó escritura.');
    assert.equal((await call(out.ReadFunctionName, { ...key, action: 'get' })).user?.email, 'agente@example.com');
    const read = await invoke(out.HarnessArn, 'Consulta en DynamoDB el usuario u_agente de mi alumnoId.', { sessionId, actorId, print: true });
    assert(read.tools.some(name => name.includes('read_users')), 'No ejecutó lectura.');
    const deleted = await invoke(out.HarnessArn, 'Elimina el usuario u_agente de mi alumnoId. Solicito expresamente su borrado.', { sessionId, actorId, print: true });
    assert(deleted.tools.some(name => name.includes('write_users')), 'No ejecutó borrado.');
    assert.equal((await call(out.ReadFunctionName, { ...key, action: 'get' })).error, 'NOT_FOUND');
    const keyword = `PONTIA_${randomUUID().slice(0, 8)}`;
    await invoke(out.HarnessArn, `El código de esta conversación es ${keyword}. Recuérdalo.`, { sessionId, actorId });
    assert((await invoke(out.HarnessArn, '¿Cuál es el código de esta conversación?', { sessionId, actorId })).answerText.includes(keyword));
    console.log('Agente verificado: creación y borrado reales, tool de lectura y memoria de sesión.');
  } finally { await call(out.WriteFunctionName, { ...key, action: 'delete' }); }
} catch (error) { console.error(error); process.exitCode = 1; }
finally { lambdas.destroy(); control.destroy(); data.destroy(); }
