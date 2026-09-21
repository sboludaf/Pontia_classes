import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { LambdaClient, InvokeCommand } from '@aws-sdk/client-lambda';
import { region } from './client.js';

export const lambdas = new LambdaClient({ region });
export async function call(name: string, payload: Record<string, unknown>) {
  const response = await lambdas.send(new InvokeCommand({ FunctionName: name, Payload: Buffer.from(JSON.stringify(payload)) }));
  assert(!response.FunctionError, Buffer.from(response.Payload ?? []).toString());
  return JSON.parse(Buffer.from(response.Payload ?? []).toString());
}
export async function checkBase(out: Record<string, string>) {
  const alumnoId = `test_${randomUUID().replaceAll('-', '')}`;
  const key = { alumnoId, usuarioId: 'u1' };
  try {
    assert.equal((await call(out.ReadFunctionName, { ...key, action: 'get' })).error, 'NOT_FOUND');
    assert.equal((await call(out.WriteFunctionName, { ...key, action: 'create', nombre: 'Usuario Demo', email: 'demo@example.com' })).ok, true);
    assert.equal((await call(out.WriteFunctionName, { ...key, action: 'create', nombre: 'Otro', email: 'otro@example.com' })).error, 'ALREADY_EXISTS');
    const fetched = await call(out.ReadFunctionName, { ...key, action: 'get' });
    assert.equal(fetched.user.nombre, 'Usuario Demo');
    const list = await call(out.ReadFunctionName, { alumnoId, action: 'list' });
    assert.equal(list.users.length, 1);
    assert.equal((await call(out.ReadFunctionName, { ...key, alumnoId: `${alumnoId}_otro`, action: 'get' })).error, 'NOT_FOUND');
    assert.equal((await call(out.WriteFunctionName, { ...key, action: 'delete' })).ok, true);
    assert.equal((await call(out.ReadFunctionName, { ...key, action: 'get' })).error, 'NOT_FOUND');
    assert.equal((await call(out.WriteFunctionName, { ...key, action: 'delete' })).error, 'NOT_FOUND');
    console.log('Base verificada: crear, duplicado, consultar, listar, separar claves, eliminar y confirmar ausencia.');
  } finally {
    await call(out.WriteFunctionName, { ...key, action: 'delete' });
  }
}
