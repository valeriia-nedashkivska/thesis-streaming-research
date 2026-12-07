#!/bin/bash
cd "$HOME/diploma"
. .venv/bin/activate
export PYTHONPATH="$HOME/diploma"
export TLS=1
pkill -f 'python -m servers' 2>/dev/null || true
sleep 1
for m in grpc_server ws_server wt_server; do
  setsid bash -c "cd \"$HOME/diploma\" && . .venv/bin/activate && export PYTHONPATH=\"$HOME/diploma\" TLS=1 && exec python -m servers.$m.main" >"$HOME/diploma/$m.log" 2>&1 < /dev/null &
done
sleep 7
ss -lntu 2>/dev/null | grep -E '50051|8080|4433|9101|9102|9103' | sort
echo servers_up
