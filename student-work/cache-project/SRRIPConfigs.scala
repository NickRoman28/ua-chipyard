package chipyard

import org.chipsalliance.cde.config._
import freechips.rocketchip.subsystem._
import freechips.rocketchip.rocket._
import freechips.rocketchip.tile._

class WithSRRIPDCache(
  sets: Int,
  ways: Int
) extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nSets = sets,
              nWays = ways,
              replacementPolicy = "srrip"
            ))
          ))
      }
  })
)

/*
 * All SRRIP configs are 8 KiB D$ (sets x ways x 64 B), matching the Random and
 * LRU configs in CacheReplacementConfigs.scala, so associativity and policy are
 * the only variables. Rocket requires nSets * blockBytes <= 4 KiB for the D$
 * (at most 64 sets), which caps a 2-way cache at 8 KiB.
 */
class SRRIP2WayConfig extends Config(
  new WithSRRIPDCache(64, 2) ++    // 64 x 2  x 64 B = 8 KiB
  new BaselineConfig
)

class SRRIP4WayConfig extends Config(
  new WithSRRIPDCache(32, 4) ++    // 32 x 4  x 64 B = 8 KiB
  new BaselineConfig
)

class SRRIP8WayConfig extends Config(
  new WithSRRIPDCache(16, 8) ++    // 16 x 8  x 64 B = 8 KiB
  new BaselineConfig
)

class SRRIP16WayConfig extends Config(
  new WithSRRIPDCache(8, 16) ++    //  8 x 16 x 64 B = 8 KiB
  new BaselineConfig
)
