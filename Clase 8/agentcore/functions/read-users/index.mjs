import { DynamoDBClient } from '@aws-sdk/client-dynamodb';
import { DynamoDBDocumentClient, GetCommand, QueryCommand } from '@aws-sdk/lib-dynamodb';

const client = DynamoDBDocumentClient.from(new DynamoDBClient({}));
const validId = value => typeof value === 'string' && /^[a-zA-Z0-9_-]{1,64}$/.test(value);
export function createHandler(db, tableName) {
  return async (event = {}) => {
    if (!event || !validId(event.alumnoId) || !['get', 'list'].includes(event.action)) {
      return { ok: false, error: 'INVALID_INPUT', message: 'Indica alumnoId y action get o list.' };
    }
    if (event.action === 'get' && !validId(event.usuarioId)) return { ok: false, error: 'INVALID_USER_ID' };
    if (event.afterUserId !== undefined && !validId(event.afterUserId)) return { ok: false, error: 'INVALID_CURSOR' };
    if (!tableName) throw new Error('USERS_TABLE no configurada');
    if (event.action === 'get') {
      const { Item } = await db.send(new GetCommand({
        TableName: tableName, Key: { alumnoId: event.alumnoId, usuarioId: event.usuarioId }, ConsistentRead: true,
      }));
      return Item ? { ok: true, user: Item } : { ok: false, error: 'NOT_FOUND' };
    }
    const { Items, LastEvaluatedKey } = await db.send(new QueryCommand({
      TableName: tableName, KeyConditionExpression: 'alumnoId = :alumno',
      ExpressionAttributeValues: { ':alumno': event.alumnoId }, ConsistentRead: true, Limit: 20,
      ...(event.afterUserId ? { ExclusiveStartKey: { alumnoId: event.alumnoId, usuarioId: event.afterUserId } } : {}),
    }));
    return { ok: true, users: Items ?? [], nextUserId: LastEvaluatedKey?.usuarioId ?? null };
  };
}
export const handler = createHandler(client, process.env.USERS_TABLE);
