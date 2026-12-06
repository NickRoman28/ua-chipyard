package chipyard

import org.chipsalliance.cde.config._
import freechips.rocketchip.subsystem._
import freechips.rocketchip.rocket._
import freechips.rocketchip.tile._

/*
 * ============================================================
 * Random Replacement Configurations
 * All configurations use an 8 KiB L1 data cache
 * with 64-byte cache lines.
 * ============================================================
 */

/*
 * 8 KiB, 2-way D-cache
 * 64 sets × 2 ways × 64 bytes = 8192 bytes
 */
class Random2WayConfig extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nSets = 64,
              nWays = 2,
              replacementPolicy = "random"
            ))
          ))
      }
  }) ++
  new BaselineConfig
)

/*
 * 8 KiB, 4-way D-cache
 * 32 sets × 4 ways × 64 bytes = 8192 bytes
 */
class Random4WayConfig extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nSets = 32,
              nWays = 4,
              replacementPolicy = "random"
            ))
          ))
      }
  }) ++
  new BaselineConfig
)

/*
 * 8 KiB, 8-way D-cache
 * 16 sets × 8 ways × 64 bytes = 8192 bytes
 */
class Random8WayConfig extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nSets = 16,
              nWays = 8,
              replacementPolicy = "random"
            ))
          ))
      }
  }) ++
  new BaselineConfig
)

/*
 * 8 KiB, 16-way D-cache
 * 8 sets × 16 ways × 64 bytes = 8192 bytes
 */
class Random16WayConfig extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nSets = 8,
              nWays = 16,
              replacementPolicy = "random"
            ))
          ))
      }
  }) ++
  new BaselineConfig
)


/*
 * ============================================================
 * True LRU Replacement Configurations
 * Same 8 KiB cache geometries as the Random configurations.
 * ============================================================
 */

/*
 * 8 KiB, 2-way D-cache
 */
class LRU2WayConfig extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nSets = 64,
              nWays = 2,
              replacementPolicy = "lru"
            ))
          ))
      }
  }) ++
  new BaselineConfig
)

/*
 * 8 KiB, 4-way D-cache
 */
class LRU4WayConfig extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nSets = 32,
              nWays = 4,
              replacementPolicy = "lru"
            ))
          ))
      }
  }) ++
  new BaselineConfig
)

/*
 * 8 KiB, 8-way D-cache
 */
class LRU8WayConfig extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nSets = 16,
              nWays = 8,
              replacementPolicy = "lru"
            ))
          ))
      }
  }) ++
  new BaselineConfig
)

/*
 * 8 KiB, 16-way D-cache
 */
class LRU16WayConfig extends Config(
  new Config((site, here, up) => {
    case TilesLocated(InSubsystem) =>
      up(TilesLocated(InSubsystem), site) map {
        case tp: RocketTileAttachParams =>
          tp.copy(tileParams = tp.tileParams.copy(
            dcache = tp.tileParams.dcache.map(_.copy(
              nSets = 8,
              nWays = 16,
              replacementPolicy = "lru"
            ))
          ))
      }
  }) ++
  new BaselineConfig
)