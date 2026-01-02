# Conversion to Kilometers - Summary

## ✅ Completed Conversions

### 1. Position Files
- **Position_Enhanced.json**: Converted all coordinates from meters to kilometers
  - Backup created: `Position_Enhanced.json.backup_meters`
  - All x, y, z values divided by 1000
  - Metadata added indicating units are now kilometers

### 2. Range Parameters
All network range parameters converted:
- `range=30` → `range=0.03` (30m = 0.03 km) - ROV access points
- `range=20` → `range=0.02` (20m = 0.02 km) - AUV stations
- `range=50` → `range=0.05` (50m = 0.05 km) - USV mobile controller

**Files Updated:**
- All `Network.py`, `Network_1AUV.py`, `Network_3AUV.py` files across all projects
- CCN_Project, CCN_Project_Fuzzy, CCN_Project_LinUCB, CCN_Project_QLearning_Improved

### 3. Constants
- **AP_RANGE**: `30.0` → `0.03` (kilometers) in `qlearning_improved.py`
- **Distance thresholds**: `distance / 30.0` → `distance / 0.03` in Q-value initialization

### 4. Distance Discretization
- Updated in `qlearning_improved.py`:
  - Distance discretization: `(0-100m → 0-4)` → `(0-0.1 km → 0-4)`
  - Threshold: `distance / 20` → `distance / 0.02` (0.02 km = 20m per level)

### 5. Plotting Labels
- All axis labels updated:
  - `'X (meters)'` → `'X (kilometers)'`
  - `'Y (meters)'` → `'Y (kilometers)'`
  - `'Z - Depth (meters)'` → `'Z - Depth (kilometers)'`

### 6. Comments and Documentation
- Updated function parameter comments
- Updated distance-related comments in algorithms

## 📋 Conversion Factors

| Original (meters) | Converted (kilometers) |
|-------------------|------------------------|
| 30 m              | 0.03 km                |
| 20 m              | 0.02 km                |
| 50 m              | 0.05 km                |
| 100 m             | 0.1 km                 |

## 🔬 Urick Propagation Model

The Urick model now works correctly with kilometers:
- **Transmission Loss**: `TL = alpha * dist + 20 * log10(dist)`
- **alpha**: Absorption coefficient in dB/km
- **dist**: Distance in kilometers (now correct!)
- **Result**: TL in dB (correct units)

## ⚠️ Important Notes

1. **Velocity**: Kept in m/s (standard unit, not converted)
2. **Position values**: All coordinates now in kilometers
3. **Range parameters**: All in kilometers
4. **Distance calculations**: Euclidean distance now returns kilometers
5. **Backup**: Original position file backed up with `.backup_meters` extension

## 🧪 Testing Recommendations

1. Verify position values are reasonable (e.g., 0.03 km instead of 30 m)
2. Check that range parameters work correctly with new values
3. Verify Urick model produces reasonable signal strength values
4. Test handover algorithms with new distance thresholds

## 📝 Files Modified

- `Data/InputData/Position_Enhanced.json` (converted)
- All `Network*.py` files (range parameters)
- `CCN_Project_QLearning_Improved/qlearning_improved.py` (AP_RANGE, discretization)
- `CCN_Project_LinUCB/improved_network_helpers.py` (comments)
- All plotting functions (axis labels)

## 🔄 Reverting

To revert to meters:
1. Restore `Position_Enhanced.json.backup_meters` to `Position_Enhanced.json`
2. Run conversion script in reverse (multiply by 1000)
3. Update all range parameters back to meter values
4. Update axis labels back to meters





