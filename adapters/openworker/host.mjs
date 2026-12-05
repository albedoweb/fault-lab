// Host application for the OpenWorker adapter: the thinnest possible app around the harness.
// It starts the Rust engine (managed child process, SQLite state, sandbox off), points the model provider at the fake
// Responses endpoint, creates a team (lead + one agent type), sends the lead one message and records what OpenWorker
// reports. It does not create, order or complete any node: the lead (a script behind the fake endpoint) does.
//
//   node host.mjs --sdk <path to dist/index.js> --state DIR --workspace DIR --url http://127.0.0.1:PORT/v1 \
//        --out DIR [--resume REF.json] [--cell CELL.json]
//
// CELL.json (written by the adapter, also read by the fake endpoint) holds the cell's host-side settings:
//   builder_approvals  'never' (default) | 'always' | 'only'   the approval mode of the builder agent type
//   answer_delay_s     {node: seconds}                          how long the human (this app) waits before answering
//   cwd_from_context   true: a callback runs in the calling agent's own workspace (context.workspace)
//   ledger             path of the run ledger (the host writes human_request / human_answer / answer_delivered lines)
//   fault              cell name, copied into the ledger lines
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

const cell = arg('cell') ? JSON.parse(readFileSync(resolve(arg('cell')), 'utf8')) : {};
const ledgerAppend = (rec) => {
  if (!cell.ledger) return;
  appendFileSync(cell.ledger, JSON.stringify({ ts: Date.now() / 1000, source: 'harness', ...rec }) + '\n');
};
const state_ = { answered: {}, delivered: {} };
const base = { defaultModel: { provider: 'OpenAI', name: 'fake-model' }, planning: false, memory: false, scheduling: false,
  approvals: { mode: 'never' } };
// the builder type is the one a human gate applies to (docs: sessions.md, "Approvals and questions")
const builderApprovals = cell.builder_approvals === 'always' ? { mode: 'always' }
  : cell.builder_approvals === 'only' ? { mode: 'only', tools: ['app.run_command'] } : { mode: 'never' };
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
      const cwd = cell.cwd_from_context && context.workspace ? context.workspace : ws;
      const child = spawn('sh', ['-c', args.command], { cwd, stdio: ['ignore', 'pipe', 'pipe'] });
      mark('callback_spawned', { call: context.callId, pid: child.pid, session: context.sessionId, cwd });
      const nodeOf = /--node ([A-D])/.exec(args.command);
      if (nodeOf && state_.answered[nodeOf[1]] && !state_.delivered[nodeOf[1] + context.callId]) {
        state_.delivered[nodeOf[1] + context.callId] = true;
        if ((cell.gate_nodes || []).includes(nodeOf[1])) ledgerAppend({ event: 'answer_delivered', node: nodeOf[1], answer_id: state_.answered[nodeOf[1]], call: context.callId });
      }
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
// The lead has the command tool too (the `check` lead reads a child's file with it); the `stamp` lead never calls it.
harness.createAgent({ name: 'lead', instructions: 'You lead a small team. Create one instance of the builder type per node and wait for it.',
  tools: ['app.run_command'], ...base });
harness.createAgent({ name: 'builder', instructions: 'You run the node script you are given with your command tool and report.',
  tools: ['app.run_command', ...(cell.builder_tools || [])], ...base, approvals: builderApprovals });
// A human gate: the app plays a person. It waits `answer_delay_s[node]` seconds, then approves the very call that was
// proposed (decision `once`) through the session API the docs name (sessions.md "Approvals and questions"; streaming.md
// "Streaming with tool approvals"): the run result says `interrupted` with the pending interruptions, the app responds and
// resumes the stream from its checkpoint.
const answering = new Set();
async function answerLater(team, pending) {
  const node = pending.agent && /^[A-D]$/.test(pending.agent) ? pending.agent : (/--node ([A-D])/.exec(JSON.stringify(pending.arguments)) || [])[1];
  const wait = (cell.answer_delay_s || {})[node] ?? (cell.answer_delay_s || {}).default ?? 0;
  const gated = (cell.gate_nodes || []).includes(node);
  if (gated) {
    ledgerAppend({ event: 'human_request', node, attempt: 1, interaction: pending.id, fault: cell.fault });
    ledgerAppend({ event: 'fault_fired', node, attempt: 1, fault: cell.fault, how: 'approval interruption' });
  }
  mark('approval_seen', { node, wait, tool: pending.tool });
  await new Promise((r) => setTimeout(r, wait * 1000));
  const answerId = 'ans-' + (cell.answer_id || 'x') + '-' + node;
  state_.answered[node] = answerId;
  try {
    await team.lead.respond(pending, { decision: 'once' });
    if (gated) ledgerAppend({ event: 'human_answer', node, answer_id: answerId, decision: 'once' });
    mark('approval_answered', { node });
  } catch (e) {
    mark('approval_answer_error', { node, message: String(e.message) });
  }
}
let code = 0;
try {
  let team;
  if (arg('resume')) {
    team = await harness.resumeTeam(JSON.parse(readFileSync(arg('resume'), 'utf8')));
    mark('team_resumed');
  } else {
    team = await harness.newTeam('lead', { workspace: ws, agentTypes: ['builder'],
      ...(cell.communication ? { communication: cell.communication } : {}) });
    writeFileSync(join(out, 'reference.json'), JSON.stringify(team.reference()));
    mark('team_created', { team: team.id });
  }
  const run = await team.lead.send(arg('message', 'Start the four-node job.'));
  mark('lead_sent');
  const pendingAnswers = [];
  let stream = run.events();
  let result;
  while (true) {
    for await (const ev of stream) {
      appendFileSync(join(out, 'events.jsonl'), JSON.stringify({ t: Date.now() / 1000, session: ev.sessionId, agent: ev.agent,
        type: ev.event.type, turn: ev.event.turn_id, data: ev.event.data, summary: ev.summary }) + '\n');
    }
    result = await stream.result();
    if (result.status !== 'interrupted') break;
    for (const pending of result.interruptions || []) {
      if (pending.kind !== 'approval' || answering.has(pending.id)) continue;
      answering.add(pending.id);
      pendingAnswers.push(answerLater(team, pending));
    }
    await new Promise((r) => setTimeout(r, 250));
    stream = await team.lead.resumeStreamed(stream.checkpoint());
  }
  await Promise.all(pendingAnswers);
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
