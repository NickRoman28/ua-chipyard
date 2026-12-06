#!/bin/bash
# Build one Embench-iot benchmark for RISC-V bare metal (unmodified sources).
#   build_embench.sh tarfind  -> $OUT/riscv/eb-tarfind_E.riscv  (reported as kernel "eb-tarfind", size E)
# Run inside the chipyard container after `source env.sh`.
set -euo pipefail
K=$1
HERE=$(cd "$(dirname "$0")" && pwd)
EB=$HERE/../embench
OUT=${OUT:-$HERE/../../results/build}
mkdir -p "$OUT/riscv"
riscv64-unknown-elf-gcc -std=gnu99 -O2 -ffunction-sections -fno-builtin-printf \
    -march=rv64imafd -mabi=lp64d -mcmodel=medany -specs=htif_nano.specs \
    -DCPU_MHZ=1 -DPB_KERNEL="\"eb-$K\"" -I"$EB/support" -I"$EB/src/$K" -I"$HERE" \
    "$EB/src/$K/"*.c "$EB/support/beebsc.c" "$HERE/embench_bm.c" \
    -o "$OUT/riscv/eb-${K}_E.riscv" -static -T htif.ld -Wl,-gc-sections \
    -Wl,--defsym=__heap_size=0x100000
echo "$OUT/riscv/eb-${K}_E.riscv"
