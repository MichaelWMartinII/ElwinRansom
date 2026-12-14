#!/bin/zsh
# Elwin's brain: AtomicChat Qwen4-35B-A3B Uncensored IQ2_XS on llama.cpp (tuned 2026-12-13 on the 16 GB M1).
# Attention + 20 layers of experts on GPU, other experts on CPU, n-gram (PLE) table read lazily from SSD.
# 2 slots (chat + tools/extraction) so they don't evict each other's prompt cache. Vision projector on CPU.
# Measured: ~11-13 tok/s, 0.2 s first token when cached, 5-8 s per Elwin turn. Tested 2026-12-13 and rejected: MTP drafting (n-max 1/2/3 all slower, 6 tok/s), -t 6/8 (slower), top-k 20/top-p 0.9 (worse answers), full GPU offload (crashes).
cd "$(dirname "$0")/atomicchat"
M=Qwen4-35B-A3B-Uncensored-AD-IQ2_XS-00001-of-00002.gguf
# Warm Elwin's stable system-prompt prefix in the background once the server is up.
( for i in {1..120}; do curl -s -m 2 http://127.0.0.1:8092/health | grep -q '"ok"' && break; sleep 5; done
  /Users/michael/Repo/ElwinRansom/.venv/bin/python /Users/michael/Repo/ElwinRansom/models/qwen4-brain/warmup.py ) &
exec /opt/homebrew/bin/llama-server -m "$M" --mmproj mmproj-Qwen4-35B-A3B-F16.gguf --image-max-tokens 256 \
  --host 127.0.0.1 --port 8092 --lora Qwen4-35B-A3B-Uncensored-Repair-LoRA.gguf -ngl 99 -ncmoe 20 -fa on --load-mode mmap --lazy-mode on \
  -t 4 -c 32768 -np 2 --jinja --no-warmup -cms 64 -ctxcp 64 "$@"
