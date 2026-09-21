import { DynamoDBClient } from '@aws-sdk/client-dynamodb';
import { DynamoDBDocumentClient, PutCommand, DeleteCommand } from '@aws-sdk/lib-dynamodb';

const client = DynamoDBDocumentClient.from(new DynamoDBClient({}));
const validId = value => typeof value === 'string' && /^[a-zA-Z0-9_-]{1,64}$/.test(value);
export function createHandler(db, tableName) {
  return async (event = {}) => {
    if (!event || !validId(event.alumnoId) || !validId(event.usuarioId) || !['create', 'delete'].includes(event.action)) {
      return { ok: false, error: 'INVALID_INPUT', message: 'Indica alumnoId, usuarioId y action create o delete.' };
    }
    if (event.action === 'create' && (
      typeof event.nombre !== 'string' || event.nombre.trim().length < 1 || event.nombre.length > 100 ||
      typeof event.email !== 'string' || !/^[a-zA-Z0-9._+-]{1,64}@example\.com$/.test(event.email)
    )) return { ok: false, error: 'INVALID_USER', message: 'Nombre de 1 a 100 caracteres y email ficticio @example.com.' };
    if (!tableName) throw new Error('USERS_TABLE no configurada');
    const Key = { alumnoId: event.alumnoId, usuarioId: event.usuarioId };
    try {
      if (event.action === 'create') {
        const user = { ...Key, nombre: event.nombre.trim(), email: event.email, createdAt: new Date().toISOString() };
        await db.send(new PutCommand({ TableName: tableName, Item: user,
          ConditionExpression: 'attribute_not_exists(alumnoId) AND attribute_not_exists(usuarioId)' }));
        return { ok: true, action: 'created', user };
      }
      await db.send(new DeleteCommand({ TableName: tableName, Key,
        ConditionExpression: 'attribute_exists(alumnoId) AND attribute_exists(usuarioId)' }));
      return { ok: true, action: 'deleted', ...Key };
    } catch (error) {
      if (error.name === 'ConditionalCheckFailedException') {
        return { ok: false, error: event.action === 'create' ? 'ALREADY_EXISTS' : 'NOT_FOUND' };
      }
      throw error;
    }
  };
}
export const handler = createHandler(client, process.env.USERS_TABLE);
