import { App } from 'aws-cdk-lib';
import { PontiaStack } from '../lib/stack.js';

const app = new App();
const suffix = process.env.LAB_NAME ?? 'usuarios_cdk';
if (process.env.LAB_MODE && !['full', 'support'].includes(process.env.LAB_MODE)) throw new Error('LAB_MODE debe ser full o support.');
if (!/^[a-z][a-z0-9_]{0,19}$/.test(suffix)) throw new Error('LAB_NAME: letra minúscula seguida de letras, números o _, máximo 20 caracteres.');
new PontiaStack(app, `PontiaClase8-${suffix.replaceAll('_', '-')}`, {
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: process.env.AWS_REGION ?? process.env.AWS_DEFAULT_REGION ?? 'eu-west-1' },
  suffix,
  supportOnly: process.env.LAB_MODE === 'support',
});
