#!/bin/bash
# waits for batch 3, then the repaired pause cases, then the second and third run of every fault case, then case 8
cd "$(dirname "$0")/.."
until [ "$(grep -c '== tmux_plain done' logs/c2-p3.log 2>/dev/null)" -ge 3 ] || [ -e logs/stop2 ]; do sleep 30; done
R="race second second_kill resend resend_after chk retry die helper quiet nobound down30s hang30s down120s hang120s pause_w pause_both"
scripts/chain2.sh pause_ctl pause_w pause_both $R race second second_kill resend resend_after chk retry die helper quiet nobound down30s hang30s down120s hang120s pause_w pause_both \
  b_early_sc b_early_sc b_early_sc b_early b_early b_early b_early b_early b_early b_early b_early b_early b_early > logs/c2-p4.log 2>&1
echo "ALL DONE" >> logs/c2-p4.log
