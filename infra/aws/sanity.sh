#!/bin/bash
cd "$HOME/diploma"
. .venv/bin/activate
export PYTHONPATH="$HOME/diploma"
S=$1
run() {
  python -m loadgen --method "$1" --scenario echo --clients 2 --frequency 20 \
    --duration 4 --warmup 1 --cooldown 1 --payload-size 256 \
    --target "$S:$2" --tls --ca-cert certs/cert.pem --output "/tmp/$1.csv" >/tmp/$1.log 2>&1
  echo "[$1] exit=$? rows=$(wc -l < /tmp/$1.csv 2>/dev/null) tail:"
  tail -1 /tmp/$1.log
}
run grpc 50051
run websocket 8080
run webtransport 4433
echo SANITY_DONE
