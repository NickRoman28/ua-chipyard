/* Force-included (-include) for integer PolyBench builds.
 *
 * PolyBench's DATA_TYPE_IS_INT leaves SCALAR_VAL undefined, but kernels use
 * SCALAR_VAL(0.0) / (1.0) / (9.0). Map them to int constants so no
 * floating-point instruction is emitted (BaselineConfig has no FPU).
 * jacobi-2d's SCALAR_VAL(0.2) * x cannot be expressed this way; it is
 * rewritten to x / 5 by patches/jacobi-2d-int.patch on a build-tree copy.
 */
#ifndef PB_INT_H
#define PB_INT_H
#define SCALAR_VAL(x) ((int)(x))
#endif
