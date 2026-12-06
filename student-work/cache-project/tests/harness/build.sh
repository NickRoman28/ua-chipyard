#!/bin/bash
# Build one PolyBench kernel (integer data) for RISC-V bare metal or the host.
#
#   build.sh riscv gemm S1              -> $OUT/riscv/gemm_S1.riscv
#   build.sh riscv-dump gemm S1         -> same but with POLYBENCH_DUMP_ARRAYS
#   build.sh host-dump gemm S1          -> $OUT/host/gemm_S1  (x86 reference)
#
# Run inside the chipyard container after `source env.sh`. Upstream PolyBench
# sources are never modified; the one kernel that needs a source change
# (jacobi-2d: *0.2 -> /5, no FPU) is patched on a copy in $OUT/src.
set -euo pipefail
MODE=$1; K=$2; S=$3
HERE=$(cd "$(dirname "$0")" && pwd)
# Embench-iot benchmarks (kernel names "eb-<name>", single size E) use their own script.
if [[ $K == eb-* && $MODE == riscv ]]; then exec "$HERE/build_embench.sh" "${K#eb-}"; fi
PB=$HERE/../polybench
OUT=${OUT:-$HERE/../../results/build}
PY=${PY:-python3}

SRC=$PB/utilities/../$($PY -I "$HERE/sizes.py" path "$K")
DEFS=$($PY -I "$HERE/sizes.py" defs "$K" "$S")
KDIR=$(dirname "$SRC")

if [ -f "$HERE/patches/$K-int.patch" ]; then
    mkdir -p "$OUT/src/${K}_$S"
    tr -d '' < "$SRC" > "$OUT/src/${K}_$S/$(basename "$SRC")"   # submodule may be CRLF (autocrlf)
    patch -s "$OUT/src/${K}_$S/$(basename "$SRC")" "$HERE/patches/$K-int.patch"
    SRC=$OUT/src/${K}_$S/$(basename "$SRC")
fi

COMMON="-std=gnu99 -O2 -fwrapv -fno-common -DDATA_TYPE_IS_INT -include $HERE/pb_int.h \
        -I$PB/utilities -I$KDIR -I$HERE $DEFS"

case $MODE in
riscv|riscv-dump)
    mkdir -p "$OUT/riscv"
    EXTRA=""; [ $MODE = riscv-dump ] && EXTRA="-DPOLYBENCH_DUMP_ARRAYS" && N=${K}_${S}_dump || N=${K}_${S}
    # Same flags as course/benchmarks/Makefile (toolchain only ships the
    # rv64imafd/lp64d multilib; integer code emits no FP instructions).
    riscv64-unknown-elf-gcc $COMMON $EXTRA -fno-builtin-printf \
        -march=rv64imafd -mabi=lp64d -mcmodel=medany -specs=htif_nano.specs \
        -DPOLYBENCH_TIME -DPB_KERNEL="\"$K\"" -DPB_SIZE="\"$S\"" \
        "$SRC" "$HERE/polybench_bm.c" -o "$OUT/riscv/$N.riscv" -static -T htif.ld -Wl,--defsym=__heap_size=0x100000   # htif.ld default heap is 128K; trisolv/lu S4 need more
    echo "$OUT/riscv/$N.riscv";;
host-dump)
    mkdir -p "$OUT/host"
    gcc $COMMON -ffp-contract=off -DPOLYBENCH_DUMP_ARRAYS \
        "$SRC" "$PB/utilities/polybench.c" -o "$OUT/host/${K}_${S}" -lm
    echo "$OUT/host/${K}_${S}";;
*) echo "unknown mode $MODE" >&2; exit 2;;
esac
