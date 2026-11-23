package chipyard

import org.chipsalliance.cde.config._
import freechips.rocketchip.subsystem._
import freechips.rocketchip.rocket._
import freechips.rocketchip.tile._

/*
 * Random replacement baseline
 *
 * 64 sets × 4 ways × 64 bytes = 16 KiB D-cache
 */
class Random4WayConfig extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nWays = 4,
              replacementPolicy = "random"
            ))
          ))
      }
  }) ++
  new BaselineConfig
)

/*
 * LRU replacement
 *
 * Same cache geometry as Random4WayConfig.
 * The only experimental variable is the replacement policy.
 */
class LRU4WayConfig extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nWays = 4,
              replacementPolicy = "lru"
            ))
          ))
      }
  }) ++
  new BaselineConfig
)

/*
 * Random / LRU at 2 and 8 ways, completing the 2/4/8-way grid together with
 * SRRIP{2,4,8}WayConfig. Every config in the grid is 16 KiB (sets x ways x
 * 64 B) so associativity and policy are the only variables:
 *
 *    2-way: 128 sets   (legal maximum: nSets*64 <= 4096*nWays)
 *    4-way:  64 sets   (Random4WayConfig / LRU4WayConfig above)
 *    8-way:  32 sets
 */
class WithDCachePolicy(
  sets: Int,
  ways: Int,
  policy: String
) extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nSets = sets,
              nWays = ways,
              replacementPolicy = policy
            ))
          ))
      }
  })
)

class Random2WayConfig extends Config(
  new WithDCachePolicy(128, 2, "random") ++   // 128 x 2 x 64 B = 16 KiB
  new BaselineConfig
)

class Random8WayConfig extends Config(
  new WithDCachePolicy(32, 8, "random") ++    //  32 x 8 x 64 B = 16 KiB
  new BaselineConfig
)

class LRU2WayConfig extends Config(
  new WithDCachePolicy(128, 2, "lru") ++      // 128 x 2 x 64 B = 16 KiB
  new BaselineConfig
)

class LRU8WayConfig extends Config(
  new WithDCachePolicy(32, 8, "lru") ++       //  32 x 8 x 64 B = 16 KiB
  new BaselineConfig
)
