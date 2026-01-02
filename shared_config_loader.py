"""
Shared Configuration Loader

Loads configuration from Data/config.json and provides helper functions
to access configuration values throughout the project.
"""

import json
import os
import sys


def find_config_file():
    """
    Find config.json file in common locations.
    
    Returns:
        str: Path to config.json file, or None if not found
    """
    # Get the directory of this file
    current_dir = os.path.dirname(os.path.abspath(__file__))
    
    # Common search locations
    search_locations = [
        os.path.join(current_dir, 'Data', 'config.json'),
        os.path.join(current_dir, 'Data', 'InputData', 'config.json'),
        os.path.join(os.path.dirname(current_dir), 'Data', 'config.json'),
        os.path.join(os.path.dirname(current_dir), 'Data', 'InputData', 'config.json'),
        '/home/mohammad/shared-folder/Data/config.json',
        '/home/mohammad/SharedF/Data/config.json',
        '/home/ubuntu/shared/Data/config.json',
        '/home/ubuntu/underwater/Data/config.json',
        os.path.expanduser('~/shared-folder/Data/config.json'),
        os.path.expanduser('~/SharedF/Data/config.json'),
        os.path.expanduser('~/underwater/Data/config.json'),
    ]
    
    for path in search_locations:
        if os.path.isfile(path):
            return path
    
    return None


def load_config():
    """
    Load configuration from config.json file.
    
    Returns:
        dict: Configuration dictionary, or None if file not found
    """
    config_path = find_config_file()
    if not config_path:
        print("⚠️  config.json not found, using default values")
        return get_default_config()
    
    try:
        with open(config_path, 'r') as f:
            config = json.load(f)
        print(f"✓ Loaded config.json from: {config_path}")
        return config
    except Exception as e:
        print(f"⚠️  Error loading config.json: {e}, using default values")
        return get_default_config()


def get_default_config():
    """
    Get default configuration values.
    
    Returns:
        dict: Default configuration dictionary
    """
    return {
        "simulation": {
            "num_auvs": {
                "full": 10,
                "3auv": 3,
                "1auv": 1
            },
            "time_steps": {
                "auto_detect": True,
                "manual_override": None
            }
        },
        "network": {
            "rov_range_km": 0.03,
            "auv_range_km": 0.02,
            "usv_range_km": 0.05
        },
        "underwater_acoustic": {
            "tx_power_dbm": 180.0,
            "frequency_hz": 20000,
            "bandwidth_hz": 2000,
            "noise_floor_dbm": -90.0,
            "temperature_celsius": 10,
            "salinity_psu": 35,
            "depth_meters": 100
        },
        "propagation": {
            "model": "urick"
        }
    }


def get_num_auvs(mode, config=None):
    """
    Get number of AUVs for a given mode.
    
    Args:
        mode: Simulation mode ('full', '3auv', '1auv')
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        int: Number of AUVs
    """
    if config is None:
        config = load_config()
    
    return config.get("simulation", {}).get("num_auvs", {}).get(mode, 10 if mode == 'full' else (3 if mode == '3auv' else 1))


def get_selected_auv_1auv(config=None):
    """
    Get the selected AUV number for 1auv mode.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        int: AUV number (1-10), defaults to 2 (auv2) if not specified
    """
    if config is None:
        config = load_config()
    
    selected = config.get("simulation", {}).get("selected_auvs", {}).get("1auv", 2)
    # Ensure it's within valid range
    if not (1 <= selected <= 10):
        print(f"⚠️  Warning: selected_auv_1auv ({selected}) is out of range (1-10), using default: 2")
        return 2
    return selected


def get_selected_auvs(mode, config=None):
    """
    Get list of AUV numbers to use for a given mode.
    
    Args:
        mode: Simulation mode ('full', '3auv', '1auv')
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        list: List of AUV numbers (e.g., [1, 2, 3] for auv1, auv2, auv3)
    """
    if config is None:
        config = load_config()
    
    selected_auvs = config.get("simulation", {}).get("selected_auvs", {})
    
    if mode in selected_auvs:
        return selected_auvs[mode]
    
    # Fallback to defaults
    if mode == 'full':
        return list(range(1, 11))  # [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    elif mode == '3auv':
        return [1, 2, 3]
    else:  # 1auv
        return [2]  # Default to auv2


def get_time_steps_from_config(positions=None, mode='full', config=None):
    """
    Get number of time steps from config or auto-detect from position file.
    
    Args:
        positions: Position dictionary (required if auto_detect is True)
        mode: Simulation mode ('full', '3auv', '1auv')
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        int: Number of time steps (duration value for range)
    """
    if config is None:
        config = load_config()
    
    time_steps_config = config.get("simulation", {}).get("time_steps", {})
    auto_detect = time_steps_config.get("auto_detect", True)
    manual_override = time_steps_config.get("manual_override")
    
    # If manual override is set, use it
    if manual_override is not None:
        print(f"📊 Using manual time steps override: {manual_override}")
        return manual_override + 1  # +1 because range(1, duration) excludes duration
    
    # If auto_detect is True, detect from position file
    if auto_detect and positions is not None:
        # Get available time steps from position data (excluding "0" which is initial position)
        if mode == '1auv':
            # Use configured AUV for 1auv mode
            selected_auv_num = get_selected_auv_1auv(config)
            selected_auv_name = f"auv{selected_auv_num}"
            auv_timesteps = list(positions["auv_position"][selected_auv_name].keys())
        elif mode == '3auv':
            # Use auv1 for 3auv mode
            auv_timesteps = list(positions["auv_position"]["auv1"].keys())
        else:  # full mode
            # Use auv1 for full mode
            auv_timesteps = list(positions["auv_position"]["auv1"].keys())
        
        # Filter out "0" and convert to int for sorting
        available_timesteps = sorted([int(ts) for ts in auv_timesteps if ts != "0"])
        duration = max(available_timesteps) + 1  # +1 because range(1, duration) excludes duration
        
        print(f"📊 Auto-detected time steps: {len(available_timesteps)} (steps {min(available_timesteps)}-{max(available_timesteps)})")
        return duration
    
    # Fallback: default to 10
    print("⚠️  Could not determine time steps, using default: 10")
    return 10


def get_network_config(config=None):
    """
    Get network configuration parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: Network configuration
    """
    if config is None:
        config = load_config()
    
    return config.get("network", {
        "rov_range_km": 0.03,
        "auv_range_km": 0.02,
        "usv_range_km": 0.05
    })


def get_underwater_acoustic_config(config=None):
    """
    Get underwater acoustic communication parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: Underwater acoustic configuration
    """
    if config is None:
        config = load_config()
    
    return config.get("underwater_acoustic", {
        "tx_power_dbm": 180.0,
        "frequency_hz": 20000,
        "bandwidth_hz": 2000,
        "noise_floor_dbm": -90.0,
        "temperature_celsius": 10,
        "salinity_psu": 35,
        "depth_meters": 100
    })


def get_propagation_model(config=None):
    """
    Get propagation model name.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        str: Propagation model name
    """
    if config is None:
        config = load_config()
    
    return config.get("propagation", {}).get("model", "urick")


def get_linucb_config(config=None):
    """
    Get LinUCB handover method parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: LinUCB configuration parameters
    """
    if config is None:
        config = load_config()
    
    return config.get("handover_methods", {}).get("linucb", {
        "alpha": 1.0,
        "context_dim": 10,
        "hysteresis_margin": 0.3,
        "handover_cooldown": 0,
        "exploration_boost_threshold": 10
    })


def get_linucb_bsc_side_config(config=None):
    """
    Get LinUCB BSC Side handover method parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: LinUCB BSC Side configuration parameters
    """
    if config is None:
        config = load_config()
    
    return config.get("handover_methods", {}).get("linucb_bsc_side", {
        "alpha": 1.0,
        "context_dim": 10,
        "hysteresis_margin": 0.3,
        "handover_cooldown": 0,
        "exploration_boost_threshold": 10
    })


def get_qlearning_improved_config(config=None):
    """
    Get Q-Learning Improved handover method parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: Q-Learning Improved configuration parameters
    """
    if config is None:
        config = load_config()
    
    default_config = {
        "learning_rate": 0.1,
        "discount_factor": 0.95,
        "epsilon": 0.3,
        "epsilon_decay": 0.995,
        "epsilon_min": 0.01,
        "q_value_margin": 0.1,
        "handover_cooldown": 1,
        "reward_weights": {
            "w_throughput": 0.4,
            "w_ber": 0.2,
            "w_delay": 0.2,
            "w_ho_cost": 0.2
        }
    }
    
    method_config = config.get("handover_methods", {}).get("qlearning_improved", {})
    
    # Merge with defaults to ensure all keys exist
    result = default_config.copy()
    result.update(method_config)
    
    # Handle nested reward_weights
    if "reward_weights" in method_config:
        result["reward_weights"] = {**default_config["reward_weights"], **method_config["reward_weights"]}
    
    return result


def get_fuzzy_config(config=None):
    """
    Get Fuzzy Logic handover method parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: Fuzzy Logic configuration parameters
    """
    if config is None:
        config = load_config()
    
    return config.get("handover_methods", {}).get("fuzzy", {
        "hysteresis_threshold": 5.0
    })


def get_linucb_customized_config(config=None):
    """
    Get Customized LinUCB handover method parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: Customized LinUCB configuration parameters
    """
    if config is None:
        config = load_config()
    
    return config.get("handover_methods", {}).get("linucb_customized", {
        "alpha": 1.0,
        "lambda_reg": 1.0,
        "context_dim": 10
    })



Loads configuration from Data/config.json and provides helper functions
to access configuration values throughout the project.
"""

import json
import os
import sys


def find_config_file():
    """
    Find config.json file in common locations.
    
    Returns:
        str: Path to config.json file, or None if not found
    """
    # Get the directory of this file
    current_dir = os.path.dirname(os.path.abspath(__file__))
    
    # Common search locations
    search_locations = [
        os.path.join(current_dir, 'Data', 'config.json'),
        os.path.join(current_dir, 'Data', 'InputData', 'config.json'),
        os.path.join(os.path.dirname(current_dir), 'Data', 'config.json'),
        os.path.join(os.path.dirname(current_dir), 'Data', 'InputData', 'config.json'),
        '/home/mohammad/shared-folder/Data/config.json',
        '/home/mohammad/SharedF/Data/config.json',
        '/home/ubuntu/shared/Data/config.json',
        '/home/ubuntu/underwater/Data/config.json',
        os.path.expanduser('~/shared-folder/Data/config.json'),
        os.path.expanduser('~/SharedF/Data/config.json'),
        os.path.expanduser('~/underwater/Data/config.json'),
    ]
    
    for path in search_locations:
        if os.path.isfile(path):
            return path
    
    return None


def load_config():
    """
    Load configuration from config.json file.
    
    Returns:
        dict: Configuration dictionary, or None if file not found
    """
    config_path = find_config_file()
    if not config_path:
        print("⚠️  config.json not found, using default values")
        return get_default_config()
    
    try:
        with open(config_path, 'r') as f:
            config = json.load(f)
        print(f"✓ Loaded config.json from: {config_path}")
        return config
    except Exception as e:
        print(f"⚠️  Error loading config.json: {e}, using default values")
        return get_default_config()


def get_default_config():
    """
    Get default configuration values.
    
    Returns:
        dict: Default configuration dictionary
    """
    return {
        "simulation": {
            "num_auvs": {
                "full": 10,
                "3auv": 3,
                "1auv": 1
            },
            "time_steps": {
                "auto_detect": True,
                "manual_override": None
            }
        },
        "network": {
            "rov_range_km": 0.03,
            "auv_range_km": 0.02,
            "usv_range_km": 0.05
        },
        "underwater_acoustic": {
            "tx_power_dbm": 180.0,
            "frequency_hz": 20000,
            "bandwidth_hz": 2000,
            "noise_floor_dbm": -90.0,
            "temperature_celsius": 10,
            "salinity_psu": 35,
            "depth_meters": 100
        },
        "propagation": {
            "model": "urick"
        }
    }


def get_num_auvs(mode, config=None):
    """
    Get number of AUVs for a given mode.
    
    Args:
        mode: Simulation mode ('full', '3auv', '1auv')
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        int: Number of AUVs
    """
    if config is None:
        config = load_config()
    
    return config.get("simulation", {}).get("num_auvs", {}).get(mode, 10 if mode == 'full' else (3 if mode == '3auv' else 1))


def get_selected_auv_1auv(config=None):
    """
    Get the selected AUV number for 1auv mode.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        int: AUV number (1-10), defaults to 2 (auv2) if not specified
    """
    if config is None:
        config = load_config()
    
    selected = config.get("simulation", {}).get("selected_auvs", {}).get("1auv", 2)
    # Ensure it's within valid range
    if not (1 <= selected <= 10):
        print(f"⚠️  Warning: selected_auv_1auv ({selected}) is out of range (1-10), using default: 2")
        return 2
    return selected


def get_selected_auvs(mode, config=None):
    """
    Get list of AUV numbers to use for a given mode.
    
    Args:
        mode: Simulation mode ('full', '3auv', '1auv')
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        list: List of AUV numbers (e.g., [1, 2, 3] for auv1, auv2, auv3)
    """
    if config is None:
        config = load_config()
    
    selected_auvs = config.get("simulation", {}).get("selected_auvs", {})
    
    if mode in selected_auvs:
        return selected_auvs[mode]
    
    # Fallback to defaults
    if mode == 'full':
        return list(range(1, 11))  # [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    elif mode == '3auv':
        return [1, 2, 3]
    else:  # 1auv
        return [2]  # Default to auv2


def get_time_steps_from_config(positions=None, mode='full', config=None):
    """
    Get number of time steps from config or auto-detect from position file.
    
    Args:
        positions: Position dictionary (required if auto_detect is True)
        mode: Simulation mode ('full', '3auv', '1auv')
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        int: Number of time steps (duration value for range)
    """
    if config is None:
        config = load_config()
    
    time_steps_config = config.get("simulation", {}).get("time_steps", {})
    auto_detect = time_steps_config.get("auto_detect", True)
    manual_override = time_steps_config.get("manual_override")
    
    # If manual override is set, use it
    if manual_override is not None:
        print(f"📊 Using manual time steps override: {manual_override}")
        return manual_override + 1  # +1 because range(1, duration) excludes duration
    
    # If auto_detect is True, detect from position file
    if auto_detect and positions is not None:
        # Get available time steps from position data (excluding "0" which is initial position)
        if mode == '1auv':
            # Use configured AUV for 1auv mode
            selected_auv_num = get_selected_auv_1auv(config)
            selected_auv_name = f"auv{selected_auv_num}"
            auv_timesteps = list(positions["auv_position"][selected_auv_name].keys())
        elif mode == '3auv':
            # Use auv1 for 3auv mode
            auv_timesteps = list(positions["auv_position"]["auv1"].keys())
        else:  # full mode
            # Use auv1 for full mode
            auv_timesteps = list(positions["auv_position"]["auv1"].keys())
        
        # Filter out "0" and convert to int for sorting
        available_timesteps = sorted([int(ts) for ts in auv_timesteps if ts != "0"])
        duration = max(available_timesteps) + 1  # +1 because range(1, duration) excludes duration
        
        print(f"📊 Auto-detected time steps: {len(available_timesteps)} (steps {min(available_timesteps)}-{max(available_timesteps)})")
        return duration
    
    # Fallback: default to 10
    print("⚠️  Could not determine time steps, using default: 10")
    return 10


def get_network_config(config=None):
    """
    Get network configuration parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: Network configuration
    """
    if config is None:
        config = load_config()
    
    return config.get("network", {
        "rov_range_km": 0.03,
        "auv_range_km": 0.02,
        "usv_range_km": 0.05
    })


def get_underwater_acoustic_config(config=None):
    """
    Get underwater acoustic communication parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: Underwater acoustic configuration
    """
    if config is None:
        config = load_config()
    
    return config.get("underwater_acoustic", {
        "tx_power_dbm": 180.0,
        "frequency_hz": 20000,
        "bandwidth_hz": 2000,
        "noise_floor_dbm": -90.0,
        "temperature_celsius": 10,
        "salinity_psu": 35,
        "depth_meters": 100
    })


def get_propagation_model(config=None):
    """
    Get propagation model name.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        str: Propagation model name
    """
    if config is None:
        config = load_config()
    
    return config.get("propagation", {}).get("model", "urick")


def get_linucb_config(config=None):
    """
    Get LinUCB handover method parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: LinUCB configuration parameters
    """
    if config is None:
        config = load_config()
    
    return config.get("handover_methods", {}).get("linucb", {
        "alpha": 1.0,
        "context_dim": 10,
        "hysteresis_margin": 0.3,
        "handover_cooldown": 0,
        "exploration_boost_threshold": 10
    })


def get_linucb_bsc_side_config(config=None):
    """
    Get LinUCB BSC Side handover method parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: LinUCB BSC Side configuration parameters
    """
    if config is None:
        config = load_config()
    
    return config.get("handover_methods", {}).get("linucb_bsc_side", {
        "alpha": 1.0,
        "context_dim": 10,
        "hysteresis_margin": 0.3,
        "handover_cooldown": 0,
        "exploration_boost_threshold": 10
    })


def get_qlearning_improved_config(config=None):
    """
    Get Q-Learning Improved handover method parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: Q-Learning Improved configuration parameters
    """
    if config is None:
        config = load_config()
    
    default_config = {
        "learning_rate": 0.1,
        "discount_factor": 0.95,
        "epsilon": 0.3,
        "epsilon_decay": 0.995,
        "epsilon_min": 0.01,
        "q_value_margin": 0.1,
        "handover_cooldown": 1,
        "reward_weights": {
            "w_throughput": 0.4,
            "w_ber": 0.2,
            "w_delay": 0.2,
            "w_ho_cost": 0.2
        }
    }
    
    method_config = config.get("handover_methods", {}).get("qlearning_improved", {})
    
    # Merge with defaults to ensure all keys exist
    result = default_config.copy()
    result.update(method_config)
    
    # Handle nested reward_weights
    if "reward_weights" in method_config:
        result["reward_weights"] = {**default_config["reward_weights"], **method_config["reward_weights"]}
    
    return result


def get_fuzzy_config(config=None):
    """
    Get Fuzzy Logic handover method parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: Fuzzy Logic configuration parameters
    """
    if config is None:
        config = load_config()
    
    return config.get("handover_methods", {}).get("fuzzy", {
        "hysteresis_threshold": 5.0
    })


def get_linucb_customized_config(config=None):
    """
    Get Customized LinUCB handover method parameters.
    
    Args:
        config: Configuration dictionary (optional, will load if not provided)
    
    Returns:
        dict: Customized LinUCB configuration parameters
    """
    if config is None:
        config = load_config()
    
    return config.get("handover_methods", {}).get("linucb_customized", {
        "alpha": 1.0,
        "lambda_reg": 1.0,
        "context_dim": 10
    })
