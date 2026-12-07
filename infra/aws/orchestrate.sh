#!/bin/bash
set -e
SERVER_IP=$1
IFACE=${2:-ens5}
REPS=${3:-5}
PROFILES=${4:-"lan regional lossy"}

KEY=~/diploma/infra/aws/ssh_key.pem
chmod 600 "$KEY" 2>/dev/null || true
SSH="ssh -i $KEY -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=15"

cd ~/diploma
. .venv/bin/activate
export PYTHONPATH=~/diploma TLS=1

echo "== start servers on $SERVER_IP =="
$SSH ubuntu@$SERVER_IP "bash ~/diploma/infra/aws/start_servers.sh"

for P in $PROFILES; do
  echo "== profile $P =="
  $SSH ubuntu@$SERVER_IP "sudo python3 ~/diploma/scripts/netem.py apply $IFACE $P"
  sudo python3 ~/diploma/scripts/netem.py apply "$IFACE" "$P"
  python scripts/run_matrix_diploma.py --target-host "$SERVER_IP" --profile "$P" --reps "$REPS" --tls
  $SSH ubuntu@$SERVER_IP "sudo python3 ~/diploma/scripts/netem.py clear $IFACE" || true
  sudo python3 ~/diploma/scripts/netem.py clear "$IFACE" || true
done

echo "== scrape server metrics =="
$SSH ubuntu@$SERVER_IP 'for p in 9101 9102 9103; do echo "### port $p"; curl -s localhost:$p/metrics; done' \
  > analysis/results/full_run_diploma/_server_metrics_raw.txt 2>/dev/null || true

tar czf ~/results.tgz -C ~/diploma/analysis/results full_run_diploma
echo "ORCHESTRATE_DONE"
