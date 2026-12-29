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
//   platform           'linux': the agents get OpenWorker's own managed shell (coding.run_shell, coding.process_*), not the app callback
//   recovery           F7: 'docs' = after the engine died and the SDK restarted it, reattach as the docs say (resumeTeam, session.state(),
//                      resumeStreamed from the saved checkpoint); anything else = the app does nothing of its own
//   rekey              recovery = 'docs' only. The model key is kept in memory and the restarted engine does not have it, so the
//                      app gives it again (setModelProvider) before resumeTeam, as the guide asks (sessions.md:46-47). Default:
//                      true. false = leave it out, as the runs published before 2026-12-28 did (amendments.md).
//
// Writes into --out: events.jsonl (every event of the lead's run, one JSON per line), result.json, team.json
// (snapshot, members, board history, per-instance state), reference.json (team reference for a later resume).
// The model key is a fake string from the environment (FAKE_KEY); no real provider is ever contacted.
import { appendFileSync, mkdirSync, writeFileSync, readFileSync, existsSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { resolve, join, dirname } from 'node:path';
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
      mark('callback_spawned', { call: context.callId, pid: child.pid, session: context.sessionId, cwd, assigned: context.workspace || null });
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
// Sandbox cells (amendment A3): `cell.sandbox === 'openshell'` turns OpenWorker's own sandbox on (the SDK default). The Linux
// runtime binary the sandbox needs as its native runner comes from the environment (FAULT_LAB_OW_RUNNER, an absolute path); the
// environment names the OpenShell client and Docker need are passed on by name (SDK option `inheritEnv`), values stay in the env.
// With the sandbox off these options are not added: the harness is started exactly as before.
const sandboxed = cell.sandbox === 'openshell';
const sandboxOptions = sandboxed ? {
  runner: process.env.FAULT_LAB_OW_RUNNER,
  // the SDK already passes PATH, HOME, DOCKER_HOST/CONTEXT/CONFIG and OPENSHELL_GATEWAY when they are set; the OpenShell client's
  // config directory is the one name it does not pass, and it must be set here (a name that is not set makes Harness.start fail)
  inheritEnv: ['XDG_CONFIG_HOME'].filter((k) => process.env[k] !== undefined),
} : {};
// `storage: 'memory'`: only this process holds the key. After an engine restart the app has to hand it over again.
const provider = { name: 'OpenAI', api: 'responses', baseUrl: arg('url'), credentials: { apiKeyEnv: 'FAKE_KEY', storage: 'memory' } };
const harness = await sdk.Harness.start({
  stateDir: state, sandbox: sandboxed ? 'openshell' : 'off', ...sandboxOptions,
  modelProviders: [provider],
});
mark('harness_started', { pid: harness.pid });
let wasRecovering = false;
let recoveredResolve = null;   // resolved when the SDK reports `ready` again after `recovering` (only listened to when recovery = docs)
harness.onStateChange((st) => {
  mark('conn_state', { state: st, engine_pid: harness.pid });
  if (st === 'recovering') wasRecovering = true;
  if (st === 'ready' && wasRecovering) { wasRecovering = false; ledgerAppend({ event: 'coordinator_restart', via: 'sdk restarted the engine', engine_pid: harness.pid }); if (recoveredResolve) recoveredResolve(); }
});
await harness.registerTools({ namespace: 'app', tools: { run_command: runCommand } });
// Agent types are registered after the tool exists (an agent that names an unregistered tool makes the engine exit).
// The lead has the command tool too (the `check` lead reads a child's file with it); the `stamp` lead never calls it.
// Linux cells: OpenWorker's own managed shell and process tools are the worker's path; no app callback is given to the agents.
const linux = cell.platform === 'linux';
const shellTools = ['coding.run_shell', 'coding.process_status', 'coding.process_logs', 'coding.process_stop'];
harness.createAgent({ name: 'lead', instructions: 'You lead a small team. Create one instance of the builder type per node and wait for it.',
  tools: linux ? shellTools : ['app.run_command'], ...base });
harness.createAgent({ name: 'builder', instructions: 'You run the node script you are given with your command tool and report.',
  tools: [...(linux ? shellTools : ['app.run_command']), ...(cell.builder_tools || [])], ...base, approvals: builderApprovals });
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
// Sandbox cells only: when the team cannot be created with the sandbox on, the same host tries the smallest thing the sandbox
// could still serve, ONE session of the builder agent with one scripted message (no team), and records what the engine's
// own events say (sandbox_creating / sandbox_ready / sandbox_closed / turn_completed). A diagnostic of what is refused where;
// it is not a cell and its result is never used as one.
async function sandboxProbe(teamError) {
  const rec = { team_error: { code: teamError.code, message: String(teamError.message) }, session: null };
  try {
    const session = await harness.session('builder', { workspace: ws });
    const run = await session.send('NODE: A\nSandbox probe: run the node script.');
    const events = [];
    for await (const ev of run.events()) {
      const t = ev.event.type;
      if (t.startsWith('sandbox_') || t === 'turn_completed') events.push({ type: t, data: ev.event.data && Object.fromEntries(Object.entries(ev.event.data).filter(([k]) => ['name', 'enforcement', 'provider', 'error', 'status'].includes(k))) });
    }
    const res = await run.result();
    rec.session = { events, status: res.status, failure: res.failure };
  } catch (e) {
    rec.session_error = { code: e.code, message: String(e.message) };
  }
  writeFileSync(join(out, 'sandbox_probe.json'), JSON.stringify(rec, null, 1));
}
let code = 0;
try {
  let team, teamRef;
  if (arg('resume')) {
    teamRef = JSON.parse(readFileSync(arg('resume'), 'utf8'));
    team = await harness.resumeTeam(teamRef);
    mark('team_resumed');
  } else {
    team = await harness.newTeam('lead', { workspace: ws, agentTypes: ['builder'],
      ...(cell.communication ? { communication: cell.communication } : {}) });
    teamRef = team.reference();
    writeFileSync(join(out, 'reference.json'), JSON.stringify(teamRef));
    mark('team_created', { team: team.id });
  }
  async function collectTeam() {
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
    return team_json;
  }
  // Linux cells with a restart (F7): the run may stall for good, so the team's own account is saved every 3 s as well
  // (the same call as at the end of a normal run; errors while the engine is down are ignored).
  let snapBusy = false;
  const snapTimer = cell.platform === 'linux' && cell.fault === 'F7' ? setInterval(async () => {
    if (snapBusy || harness.state !== 'ready') return;
    snapBusy = true;
    try { const j = await collectTeam(); j.partial_at = Date.now() / 1000; writeFileSync(join(out, 'team.json'), JSON.stringify(j, null, 1)); } catch (e) { /* engine down or busy: the next tick tries again */ }
    snapBusy = false;
  }, 3000) : null;
  const run = await team.lead.send(arg('message', 'Start the four-node job.'));
  mark('lead_sent');
  const pendingAnswers = [];
  let stream = run.events();
  let result;
  let cp = null;
  const waitReady = async (secs) => {
    const t = Date.now();
    while (harness.state !== 'ready' && Date.now() - t < secs * 1000) await new Promise((r) => setTimeout(r, 100));
    return harness.state === 'ready';
  };
  // One consumption of the lead's stream. Without recovery it waits for the stream as before. With recovery = docs it also
  // listens for the SDK's own signal that the engine was restarted (the state `ready` after `recovering`): the stream the
  // old engine served does not end or fail by itself (seen in the first trials: it simply stalls).
  async function consume(stream) {
    const recovered = new Promise((r) => { recoveredResolve = r; });
    const work = (async () => {
      for await (const ev of stream) {
        appendFileSync(join(out, 'events.jsonl'), JSON.stringify({ t: Date.now() / 1000, session: ev.sessionId, agent: ev.agent,
          type: ev.event.type, turn: ev.event.turn_id, data: ev.event.data, summary: ev.summary }) + '\n');
        cp = stream.checkpoint();
      }
      return { result: await stream.result() };
    })();
    if (cell.recovery !== 'docs') return work;
    work.catch(() => {});
    return Promise.race([work, recovered.then(() => ({ recovered: true }))]);
  }
  while (true) {
    let r;
    try {
      r = await consume(stream);
    } catch (e) {
      mark('stream_error', { message: String(e.message), code: e.code, state: harness.state });
      if (cell.recovery !== 'docs') throw e;
      r = { recovered: true };
    }
    if (r.recovered) {
      // What the docs tell an application after a restart (sessions.md "Continue after an application restart", streaming.md):
      // wait until the harness is ready again, reattach to the saved team and session instead of creating a new one, inspect
      // session.state() first, resume the stream from the last saved checkpoint, never resend the message.
      mark('recovery_signal', { state: harness.state });
      if (!(await waitReady(30))) throw new Error('harness not ready 30 s after the engine died');
      // The SDK's own restart does not bring the memory-only key back, and without it the engine does not wake a session.
      if (cell.rekey !== false) { await harness.setModelProvider(provider); mark('provider_key_given_again'); }
      team = await harness.resumeTeam(teamRef);
      mark('team_reattached', { team: team.id });
      const st = await team.lead.state();
      mark('lead_state', { status: st.status, canAcceptMessage: st.canAcceptMessage, lastOutcome: st.lastOutcome, pending: (st.pending || []).length, active: JSON.stringify(st.active || []).slice(0, 400) });
      stream = await team.lead.resumeStreamed(cp || {});
      mark('stream_resumed');
      continue;
    }
    result = r.result;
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
  if (snapTimer) clearInterval(snapTimer);
  const team_json = await collectTeam();
  writeFileSync(join(out, 'team.json'), JSON.stringify(team_json, null, 1));
  if (cell.keep_engine_s) {
    // F2: an application's engine normally stays up. Keep it up for a stated window after the lead finished, so that what
    // the managed shell left behind after its timeout can be seen while the engine runs (the engine's own shutdown ends
    // its children). At the end of the window the processes of the run that are still alive are written to the ledger.
    await new Promise((r) => setTimeout(r, cell.keep_engine_s * 1000));
    if (sandboxed) {
      // the worker's pids live in the sandbox, not on this machine: the adapter reads them there (container ps) and writes the
      // survivor lines itself; wait for its signal file before the engine is shut down (the shutdown removes the sandbox)
      mark('keep_engine_window_end', { window_s: cell.keep_engine_s });
      const done = join(dirname(cell.ledger), 'survivors.done');
      for (let i = 0; i < 300 && !existsSync(done); i++) await new Promise((r) => setTimeout(r, 100));
    } else {
    const alive = (pid) => { try { const st = readFileSync('/proc/' + pid + '/stat', 'utf8'); return st.slice(st.lastIndexOf(')') + 2, st.lastIndexOf(')') + 3) !== 'Z'; } catch { return false; } };
    for (const line of readFileSync(cell.ledger, 'utf8').split('\n')) {
      if (!line.trim()) continue;
      const e = JSON.parse(line);
      if ((e.event === 'start' || e.event === 'child') && e.pid && alive(e.pid)) {
        ledgerAppend({ event: 'survivor_at_harness_stop', pid: e.pid, node: e.node, attempt: e.attempt, kind: e.kind || 'worker', window_s: cell.keep_engine_s });
      }
    }
    mark('keep_engine_window_end', { window_s: cell.keep_engine_s });
    }
  }
} catch (e) {
  code = 1;
  if (sandboxed && !existsSync(join(out, 'sandbox_probe.json'))) await sandboxProbe(e);
  writeFileSync(join(out, 'error.json'), JSON.stringify({ code: e.code, message: String(e.message), context: e.context }));
  mark('error', { message: String(e.message) });
} finally {
  // the shutdown ends the engine and with it any worker still alive: the worker watch takes its last look first
  if (cell && cell.ledger) {
    mark('harness_stopping');
    const seen = join(dirname(cell.ledger), 'watch.done');
    for (let i = 0; i < 50 && !existsSync(seen); i++) await new Promise((r) => setTimeout(r, 100));
  }
  await harness.shutdown();
  mark('harness_shutdown');
}
process.exit(code);
