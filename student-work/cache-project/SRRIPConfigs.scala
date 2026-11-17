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
 * All SRRIP configs are 16 KiB D$ (sets x ways x 64 B), matching
 * Random4WayConfig / LRU4WayConfig, so associativity and policy are the
 * only variables. Rocket requires nSets * blockBytes <= pageSize * nWays
 * (4096 * ways), so 2-way at 128 sets is the legal maximum.
 */
class SRRIP2WayConfig extends Config(
  new WithSRRIPDCache(128, 2) ++   // 128 x 2  x 64 B = 16 KiB
  new BaselineConfig
)

class SRRIP4WayConfig extends Config(
  new WithSRRIPDCache(64, 4) ++    //  64 x 4  x 64 B = 16 KiB
  new BaselineConfig
)

class SRRIP8WayConfig extends Config(
  new WithSRRIPDCache(32, 8) ++    //  32 x 8  x 64 B = 16 KiB
  new BaselineConfig
)

class SRRIP16WayConfig extends Config(
  new WithSRRIPDCache(16, 16) ++   //  16 x 16 x 64 B = 16 KiB
  new BaselineConfig
)