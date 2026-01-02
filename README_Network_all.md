# Network_all.py - Unified Network Simulation Launcher

## Overview

`Network_all.py` is a unified interface that allows you to run Network simulations from all project subfolders using a single command. It automatically selects and executes the appropriate Network file based on your specified project and mode.

## Features

- **Unified Interface**: Run any Network simulation from any subfolder with one command
- **Project Selection**: Choose from multiple project implementations
- **Mode Selection**: Select simulation mode (1AUV, 3AUV, or full)
- **Algorithm Selection**: For CCN_Project, choose from multiple handover algorithms
- **Automatic Path Resolution**: Automatically finds project directories in common locations
- **Error Handling**: Clear error messages and validation

## Requirements

- **Root Privileges**: Must run with `sudo` (Mininet requires root access)
- **Python 3**: Python 3.x installed
- **Mininet-WiFi**: Mininet-WiFi framework installed
- **Project Dependencies**: Each project folder must have its required dependencies installed

## Supported Projects

| Project | Description | Algorithms Available |
|---------|-------------|---------------------|
| `CCN_Project` | Distance-based handover (baseline) | distance, fuzzy, linucb, qlearning, qlearning_improved, underwater_qlearning |
| `CCN_Project_Fuzzy` | Fuzzy Logic based handover | N/A (uses fuzzy logic) |
| `CCN_Project_LinUCB` | LinUCB contextual bandit handover | N/A (uses LinUCB) |
| `CCN_Project_QLearning_Improved` | Improved Q-Learning handover | N/A (uses improved Q-Learning) |

## Usage

### Basic Syntax

```bash
sudo python3 Network_all.py --project <PROJECT_NAME> --mode <MODE> [--algorithm <ALGORITHM>]
```

### Required Arguments

- `--project`: Project folder to use
  - Choices: `CCN_Project`, `CCN_Project_Fuzzy`, `CCN_Project_LinUCB`, `CCN_Project_QLearning_Improved`

- `--mode`: Simulation mode
  - Choices: `full` (10 AUVs), `3auv` (3 AUVs), `1auv` (1 AUV)
  - Default: `full`

### Optional Arguments

- `--algorithm`: Algorithm to use (only for `CCN_Project` with `full` mode)
  - Choices: `distance`, `fuzzy`, `linucb`, `qlearning`, `qlearning_improved`, `underwater_qlearning`
  - Note: Only used when `--project CCN_Project` and `--mode full`

## Examples

### Example 1: Distance-Based Handover (Full Mode)

Run distance-based handover simulation with 10 AUVs:

```bash
sudo python3 Network_all.py --project CCN_Project --mode full --algorithm distance
```

### Example 2: Fuzzy Logic Handover (3 AUVs)

Run fuzzy logic handover using CCN_Project with 3 AUVs:

```bash
sudo python3 Network_all.py --project CCN_Project --mode 3auv --algorithm fuzzy
```

Or use the dedicated Fuzzy project:

```bash
sudo python3 Network_all.py --project CCN_Project_Fuzzy --mode 3auv
```

### Example 3: LinUCB Handover (1 AUV)

Run LinUCB handover simulation with 1 AUV:

```bash
sudo python3 Network_all.py --project CCN_Project_LinUCB --mode 1auv
```

### Example 4: Improved Q-Learning (Full Mode)

Run improved Q-Learning handover with 10 AUVs:

```bash
sudo python3 Network_all.py --project CCN_Project_QLearning_Improved --mode full
```

### Example 5: Q-Learning Algorithm (Full Mode)

Run Q-Learning algorithm using CCN_Project:

```bash
sudo python3 Network_all.py --project CCN_Project --mode full --algorithm qlearning_improved
```

## How It Works

1. **Project Discovery**: The script searches for the specified project directory in common locations:
   - Current directory
   - Parent directory
   - `/home/mohammad/shared-folder`
   - `/home/mohammad/SharedF`
   - `/home/ubuntu/shared`
   - `/home/ubuntu/underwater`
   - User's home directory (`~/shared-folder`, `~/shared`, `~/underwater`)

2. **File Selection**: The script always uses the main Network file for each method:
   - `CCN_Project` → `distance_Network.py`
   - `CCN_Project_Fuzzy` → `fuzzy_Network.py`
   - `CCN_Project_LinUCB` → `linucb_Network.py`
   - `CCN_Project_QLearning_Improved` → `qlearning_improved_Network.py`
   
   The `--mode` argument (1auv, 3auv, or full) is passed to the Network file, which handles all modes internally.

3. **Module Execution**: Dynamically loads and executes the Network module with proper path resolution and environment setup, passing the mode as a command-line argument.

## Project Structure

The script expects the following structure:

```
.
├── Network_all.py
├── Controllers.sh
├── CCN_Project/
│   ├── distance_Network.py  (handles all modes: full, 3auv, 1auv)
│   └── ...
├── CCN_Project_Fuzzy/
│   ├── fuzzy_Network.py  (handles all modes: full, 3auv, 1auv)
│   └── ...
├── CCN_Project_LinUCB/
│   ├── linucb_Network.py  (handles all modes: full, 3auv, 1auv)
│   └── ...
└── CCN_Project_QLearning_Improved/
    ├── qlearning_improved_Network.py  (handles all modes: full, 3auv, 1auv)
    └── ...
```

**Note**: Each method uses a single Network file that accepts a `--mode` argument to handle different simulation modes (1auv, 3auv, or full). This consolidation simplifies maintenance and ensures consistent behavior across all modes.

## Output

The script will:

1. Display project and file discovery status
2. Load the Network module
3. Execute the simulation with the specified mode
4. Generate results in standardized output directories:
   - Metrics: `Results/logs/<Project-Name>/Metrics_*.json`
   - Visualizations: `Results/images/<Project-Name>/network_3d_*.png`
   - Model files: `Results/logs/<Project-Name>/*_model.pkl` (if applicable)
   - Log files: `Results/logs/<Project-Name>/auv*_metrics.log`

## Troubleshooting

### Error: "Project directory not found"

**Solution**: Ensure the project folder exists in one of the search locations. Check:
- Current working directory
- Parent directories
- Common shared folder locations

### Error: "Network file not found"

**Solution**: 
- Verify that the main Network file exists in the project directory (e.g., `distance_Network.py`, `fuzzy_Network.py`, etc.)
- Ensure the file naming follows the convention: `{method}_Network.py`
- The mode is passed as an argument, so all modes use the same file

### Error: "This script must be run with root privileges"

**Solution**: Run the script with `sudo`:
```bash
sudo python3 Network_all.py --project <PROJECT> --mode <MODE>
```

### Error: "Mininet must run as root"

**Solution**: This error should be caught early by the script's root check. If you still see it, ensure you're using `sudo`.

### Display Warnings (Non-Critical)

If you see warnings like:
```
Unable to init server: Could not connect: Connection refused
Gdk-CRITICAL **: gdk_cursor_new_for_display: assertion 'GDK_IS_DISPLAY (display)' failed
```

These are normal in headless/server environments and don't affect functionality. The script uses matplotlib's non-interactive backend.

### Import Errors

If you encounter import errors:
- Ensure all project dependencies are installed
- Check that `SDN_metrics_measurement.py` is accessible
- Verify Python path includes the project directories

## Command Reference

### Get Help

```bash
python3 Network_all.py --help
```

### List Available Projects

The help output shows all available project choices:
- `CCN_Project`
- `CCN_Project_Fuzzy`
- `CCN_Project_LinUCB`
- `CCN_Project_QLearning_Improved`

### List Available Modes

- `full`: 10 AUVs simulation
- `3auv`: 3 AUVs simulation
- `1auv`: 1 AUV simulation

### List Available Algorithms (CCN_Project only)

- `distance`: Distance-based handover
- `fuzzy`: Fuzzy Logic handover
- `linucb`: LinUCB contextual bandit
- `qlearning`: Q-Learning (maps to qlearning_improved)
- `qlearning_improved`: Improved Q-Learning
- `underwater_qlearning`: Underwater acoustic Q-Learning

## Notes

1. **Root Privileges**: Always run with `sudo` as Mininet requires root access to create network namespaces.

2. **Algorithm Parameter**: The `--algorithm` parameter is only used when:
   - `--project` is `CCN_Project`
   - This uses `CCN_Project/distance_Network.py` which supports multiple algorithms via the `--algorithm` argument

3. **Unified Network Files**: Each method uses a single Network file (e.g., `distance_Network.py`, `fuzzy_Network.py`) that handles all modes (1auv, 3auv, full) via the `--mode` command-line argument. This consolidation eliminates the need for separate files per mode.

4. **Path Resolution**: The script searches multiple locations for project directories, making it flexible across different environments.

5. **Working Directory**: The script changes to the project directory before execution to ensure relative imports work correctly.

6. **Mode Handling**: All Network files accept a `--mode` argument that can be `full` (10 AUVs), `3auv` (3 AUVs), or `1auv` (1 AUV). The mode determines which AUVs are included in the simulation.

## Related Files

- Individual project READMEs in each project folder
- `{method}_Network.py` files in each project directory (e.g., `distance_Network.py`, `fuzzy_Network.py`)
- `Controllers.sh` - Common script for starting Ryu controllers
- `shared_position_loader.py` - Centralized position file loader
- `shared_metrics_structure.py` - Standardized metrics structure
- `shared_result_paths.py` - Standardized result directory management
- Project-specific documentation and quickstart guides

## Support

For issues specific to:
- **Network_all.py**: Check this README and the script's help output
- **Individual projects**: Refer to the README in each project folder
- **Mininet-WiFi**: Consult Mininet-WiFi documentation

## Version

This README corresponds to `Network_all.py` version 2.0

### Version 2.0 Changes

- **Consolidated Network Files**: All methods now use a single `{method}_Network.py` file that handles all modes (1auv, 3auv, full) via the `--mode` argument
- **Simplified File Structure**: Removed separate `_Network_1AUV.py` and `_Network_3AUV.py` files
- **Standardized Output**: Results are saved to `Results/logs/` and `Results/images/` directories
- **Improved Path Resolution**: Enhanced project directory discovery across different environments

---

**Last Updated**: 2024







- **Improved Path Resolution**: Enhanced project directory discovery across different environments

---

**Last Updated**: 2024





