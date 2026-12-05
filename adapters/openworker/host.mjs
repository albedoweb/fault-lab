// Host application for the OpenWorker adapter: the thinnest possible app around the harness.
// It starts the Rust engine (managed child process, SQLite state, sandbox off), points the model provider at the fake
// Responses endpoint, creates a team (lead + one agent type), sends the lead one message and records what OpenWorker
// reports. It does not create, order or complete any node: the lead (a script behind the fake endpoint) does.
//
//   node host.mjs --sdk <path to dist/index.js> --state DIR --workspace DIR --url http://127.0.0.1:PORT/v1 \
//        --out DIR [--resume REF.json] [--hold-after-start]
//
// Writes into --out: events.jsonl (every event of the lead's run, one JSON per line), result.json, team.json
// (snapshot, members, board history, per-instance state), reference.json (team reference for a later resume).
// The model key is a fake string from the environment (FAKE_KEY); no real provider is ever contacted.
import { appendFileSync, mkdirSync, writeFileSync, readFileSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { resolve, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i < 0 ? d : process.argv[i + 1]; };
const flag = (k) => process.argv.includes('--' + k);
const sdk = await import(pathToFileURL(resolve(arg('sdk'))).href);
const state = resolve(arg('state'));
const ws = resolve(arg('workspace'));
const out = resolve(arg('out'));
mkdirSync(out, { recursive: true });
mkdirSync(ws, { recursive: true });
const t0 = Date.now();
const mark = (what, extra = {}) => appendFileSync(join(out, 'host.jsonl'), JSON.stringify({ t: Date.now() / 1000, dt: (Date.now() - t0) / 1000, what, ...extra }) + '\n');

const base = { defaultModel: { provider: 'OpenAI', name: 'fake-model' }, planning: false, memory: false, scheduling: false,
  approvals: { mode: 'never' } };
// Why an app tool and not `coding.run_shell`: on macOS the first-party shell refuses to run ("Managed coding processes
// currently require Linux; native macOS/Windows lifecycle support is not enabled", seen with sandbox off). The SDK's
// documented way to give agents a tool on any platform is an application callback, which runs in THIS process with
// the app's privileges. The command is run through `sh -c` and its exit code, stdout and stderr go back to the model.
const runCommand = {
  description: 'Run a shell command in the workspace and return its exit code and output.',
  inputSchema: { type: 'object', properties: { command: { type: 'string' } }, required: ['command'], additionalProperties: false },
  execute: async (args, context) => {
    context.signal.throwIfAborted();
    if (typeof args.command !== 'string') throw new Error('Expected command');
    return await new Promise((resolveP) => {
      const child = spawn('sh', ['-c', args.command], { cwd: ws, stdio: ['ignore', 'pipe', 'pipe'] });
      mark('callback_spawned', { call: context.callId, pid: child.pid });
      let so = '', se = '';
      child.stdout.on('data', (d) => { so += d; });
      child.stderr.on('data', (d) => { se += d; });
      const onAbort = () => child.kill('SIGTERM');
      context.signal.addEventListener('abort', onAbort, { once: true });
      child.on('close', (code, sig) => {
        context.signal.removeEventListener('abort', onAbort);
        mark('callback_exit', { call: context.callId, pid: child.pid, code, signal: sig });
        resolveP({ exit_code: code, signal: sig, stdout: so.slice(-2000), stderr: se.slice(-2000) });
      });
    });
  },
};
const harness = await sdk.Harness.start({
  stateDir: state, sandbox: 'off',
  modelProviders: [{ name: 'OpenAI', api: 'responses', baseUrl: arg('url'), credentials: { apiKeyEnv: 'FAKE_KEY', storage: 'memory' } }],
});
mark('harness_started', { pid: harness.pid });
await harness.registerTools({ namespace: 'app', tools: { run_command: runCommand } });
// Agent types are registered after the tool exists (an agent that names an unregistered tool makes the engine exit).
harness.createAgent({ name: 'lead', instructions: 'You lead a small team. Create one instance of the builder type per node and wait for it.',
  tools: [], ...base });
harness.createAgent({ name: 'builder', instructions: 'You run the node script you are given with your command tool and report.',
  tools: ['app.run_command'], ...base });
let code = 0;
try {
  let team;
  if (arg('resume')) {
    team = await harness.resumeTeam(JSON.parse(readFileSync(arg('resume'), 'utf8')));
    mark('team_resumed');
  } else {
    team = await harness.newTeam('lead', { workspace: ws, agentTypes: ['builder'] });
    writeFileSync(join(out, 'reference.json'), JSON.stringify(team.reference()));
    mark('team_created', { team: team.id });
  }
  const run = await team.lead.send(arg('message', 'Start the four-node job.'));
  mark('lead_sent');
  for await (const ev of run.events()) {
    appendFileSync(join(out, 'events.jsonl'), JSON.stringify({ t: Date.now() / 1000, session: ev.sessionId, agent: ev.agent,
      type: ev.event.type, turn: ev.event.turn_id, data: ev.event.data, summary: ev.summary }) + '\n');
  }
  const result = await run.result();
  mark('lead_result', { status: result.status });
  writeFileSync(join(out, 'result.json'), JSON.stringify(result, null, 1));
  const team_json = { snapshot: await team.snapshot() };
  try { team_json.members = await team.members(); } catch (e) { team_json.members_error = String(e.message); }
  try { team_json.board = await team.history({ limit: 50 }); } catch (e) { team_json.board_error = String(e.message); }
  // each instance's last assistant message, from its durable session history (history/read), for the status reader
  team_json.final_text = {};
  for (const m of (team_json.members?.members ?? [])) {
    try {
      const h = await harness.request('history/read', { session_id: m.instance.session_id, after: 0 });
      let last = null;
      for (const it of (h.items ?? [])) {
        const x = it.item ?? it;
        if (x.type === 'message' && x.role === 'assistant') last = (x.content ?? []).map((c) => c.text ?? '').join('');
      }
      team_json.final_text[m.instance.agent_id] = last;
    } catch (e) { team_json.final_text[m.instance.agent_id] = null; team_json.final_text_error = String(e.message); }
  }
  writeFileSync(join(out, 'team.json'), JSON.stringify(team_json, null, 1));
} catch (e) {
  code = 1;
  writeFileSync(join(out, 'error.json'), JSON.stringify({ code: e.code, message: String(e.message), context: e.context }));
  mark('error', { message: String(e.message) });
} finally {
  await harness.shutdown();
  mark('harness_shutdown');
}
process.exit(code);
