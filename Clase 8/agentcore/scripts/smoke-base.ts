import { outputs, control, data } from './client.js';
import { checkBase, lambdas } from './base-check.js';
try { await checkBase(await outputs(false)); }
catch (error) { console.error(error); process.exitCode = 1; }
finally { lambdas.destroy(); control.destroy(); data.destroy(); }
