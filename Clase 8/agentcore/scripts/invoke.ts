import { randomUUID } from 'node:crypto';
import { control, data, invoke, outputs, waitReady } from './client.js';

try {
  const out = await outputs();
  await waitReady(out.HarnessId);
  const sessionId = process.env.SESSION_ID ?? randomUUID();
  console.log(`SESSION_ID=${sessionId}`);
  await invoke(out.HarnessArn, process.argv.slice(2).join(' ') || 'Lista los usuarios de alumnoId demo.', {
    sessionId, actorId: process.env.ACTOR_ID ?? 'alumno_demo',
    qualifier: process.env.ENDPOINT ?? 'clase', print: true,
  });
} catch (error) {
  console.error(error instanceof Error ? error.message : error);
  process.exitCode = 1;
} finally { control.destroy(); data.destroy(); }
