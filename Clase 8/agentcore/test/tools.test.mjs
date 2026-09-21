import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createHandler as reader } from '../functions/read-users/index.mjs';
import { createHandler as writer } from '../functions/write-users/index.mjs';

test('rechaza argumentos inválidos antes de consultar DynamoDB', async () => {
  const db = { send() { throw new Error('No debe invocar DynamoDB'); } };
  assert.equal((await reader(db, 'users')({ action: 'list' })).error, 'INVALID_INPUT');
  assert.equal((await reader(db, 'users')({ alumnoId: 'ana', action: 'get' })).error, 'INVALID_USER_ID');
  assert.equal((await writer(db, 'users')({ alumnoId: 'ana', usuarioId: 'u1', action: 'update' })).error, 'INVALID_INPUT');
  assert.equal((await writer(db, 'users')({ alumnoId: 'ana', usuarioId: 'u1', action: 'create', nombre: 'Demo', email: 'demo@real.es' })).error, 'INVALID_USER');
});
test('lectura consistente, separación por clave y paginación', async () => {
  const calls = [];
  const read = reader({ async send(command) {
    calls.push(command.input);
    return command.constructor.name === 'GetCommand' ? {} : { Items: [{ usuarioId: 'u1' }], LastEvaluatedKey: { alumnoId: 'ana', usuarioId: 'u1' } };
  } }, 'users');
  assert.equal((await read({ alumnoId: 'ana', action: 'get', usuarioId: 'u1' })).error, 'NOT_FOUND');
  assert.deepEqual(calls[0].Key, { alumnoId: 'ana', usuarioId: 'u1' });
  const page = await read({ alumnoId: 'ana', action: 'list', afterUserId: 'u0' });
  assert.equal(page.nextUserId, 'u1');
  assert.equal(calls[1].ExpressionAttributeValues[':alumno'], 'ana');
  assert.deepEqual(calls[1].ExclusiveStartKey, { alumnoId: 'ana', usuarioId: 'u0' });
  assert.equal(calls[1].ConsistentRead, true);
});
test('escrituras condicionadas distinguen duplicados y ausentes; propagan fallos reales', async () => {
  const seen = [];
  const write = writer({ async send(command) {
    seen.push(command.input);
    const error = new Error('conditional'); error.name = 'ConditionalCheckFailedException'; throw error;
  } }, 'users');
  const key = { alumnoId: 'ana', usuarioId: 'u1' };
  assert.equal((await write({ ...key, action: 'create', nombre: 'Demo', email: 'demo@example.com' })).error, 'ALREADY_EXISTS');
  assert.match(seen[0].ConditionExpression, /attribute_not_exists/);
  assert.equal((await write({ ...key, action: 'delete' })).error, 'NOT_FOUND');
  assert.match(seen[1].ConditionExpression, /attribute_exists/);
  await assert.rejects(writer({ async send() { throw new Error('AccessDenied'); } }, 'users')({ ...key, action: 'delete' }), /AccessDenied/);
});
