package chipyard

import org.chipsalliance.cde.config._
import freechips.rocketchip.subsystem._
import freechips.rocketchip.rocket._
import freechips.rocketchip.tile._

/*
 * Random and LRU D$ configs for the 2/4/8-way policy grid.
 *
 * Every config in the grid (these, plus SRRIP{2,4,8}WayConfig) is 8 KiB
 * (sets x ways x 64 B), so associativity and replacement policy are the only
 * variables:
 *
 *    2-way: 64 sets
 *    4-way: 32 sets
 *    8-way: 16 sets
 *
 * Why 8 KiB: Rocket requires nSets * blockBytes <= 4 KiB for the D$ (the set
 * index must fit in the page offset), i.e. at most 64 sets. A 2-way cache is
 * therefore capped at 8 KiB, and 8 KiB is the largest capacity all three
 * associativities can share.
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

// Random replacement
class Random2WayConfig extends Config(
  new WithDCachePolicy(64, 2, "random") ++   // 64 x 2 x 64 B = 8 KiB
  new BaselineConfig
)

class Random4WayConfig extends Config(
  new WithDCachePolicy(32, 4, "random") ++   // 32 x 4 x 64 B = 8 KiB
  new BaselineConfig
)

class Random8WayConfig extends Config(
  new WithDCachePolicy(16, 8, "random") ++   // 16 x 8 x 64 B = 8 KiB
  new BaselineConfig
)

// True LRU replacement
class LRU2WayConfig extends Config(
  new WithDCachePolicy(64, 2, "lru") ++      // 64 x 2 x 64 B = 8 KiB
  new BaselineConfig
)

class LRU4WayConfig extends Config(
  new WithDCachePolicy(32, 4, "lru") ++      // 32 x 4 x 64 B = 8 KiB
  new BaselineConfig
)

class LRU8WayConfig extends Config(
  new WithDCachePolicy(16, 8, "lru") ++      // 16 x 8 x 64 B = 8 KiB
  new BaselineConfig
)
