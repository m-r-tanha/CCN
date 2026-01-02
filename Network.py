#!/usr/bin/env python3
"""
Consolidated Network Simulation for Multiple Handover Algorithms

This script supports multiple handover algorithms:
- distance: Distance-based handover (baseline)
- fuzzy: Fuzzy Logic based handover
- linucb: LinUCB contextual bandit handover
- qlearning: Q-Learning based handover
- qlearning_improved: Improved Q-Learning handover
- underwater_qlearning: Underwater acoustic Q-Learning handover

Usage:
    python3 Network.py --algorithm distance --mode full
    python3 Network.py --algorithm fuzzy --mode 3auv
    python3 Network.py --algorithm linucb --mode 1auv
"""

import argparse
import sys
import os
from mn_wifi.net import Mininet_wifi
from mininet.node import RemoteController, OVSKernelSwitch, Controller
from mn_wifi.node import OVSKernelAP
from mininet.link import TCLink
from mininet.log import setLogLevel, info
from mininet.cli import CLI
from mn_wifi.node import Station
from mn_wifi.link import wmediumd
from mn_wifi.wmediumdConnector import interference
from mn_wifi.propagationModels import PropagationModel
import time
import json
import re
import pandas as pd
import subprocess
import numpy as np

# Load mac80211_hwsim module before mininet cleanup
try:
    result = subprocess.run(['lsmod'], capture_output=True, text=True)
    if 'mac80211_hwsim' not in result.stdout:
        print("Loading mac80211_hwsim module...")
        subprocess.run(['sudo', 'modprobe', 'mac80211_hwsim', 'radios=0'], 
                      stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
except:
    pass

os.system('mn -c')

# Import SDN_metrics_measurement with robust path handling
import sys
possible_paths = [
    '/home/mohammad/shared-folder/CCN_Project',
    '/home/mohammad/shared-folder',
    os.path.dirname(os.path.abspath(__file__)),
    '.',
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'CCN_Project')
]

# Add all possible paths to sys.path first
for path in possible_paths:
    if os.path.exists(path) and path not in sys.path:
        sys.path.insert(0, path)

# Now try to import
try:
    from SDN_metrics_measurement import SDNMetricsMeasurement
    print("✓ Successfully imported SDNMetricsMeasurement")
except ImportError as e:
    print(f"❌ Could not import SDNMetricsMeasurement: {e}")
    print(f"   Current working directory: {os.getcwd()}")
    print(f"   Script directory: {os.path.dirname(os.path.abspath(__file__))}")
    print(f"   Python path: {sys.path[:3]}...")  # Show first 3 paths
    raise ImportError("Could not find SDN_metrics_measurement module. Please run from CCN_Project directory or ensure the module is in the Python path.")

# Algorithm-specific imports (will be imported conditionally)
def import_algorithm_modules(algorithm):
    """Import algorithm-specific modules based on the selected algorithm"""
    modules = {}
    
    if algorithm == 'fuzzy':
        try:
            sys.path.append('/home/mohammad/shared-folder/CCN_Project_Fuzzy')
            from fuzzy_handover import FuzzyHandoverController
            modules['controller_class'] = FuzzyHandoverController
        except ImportError as e:
            print(f"Error importing Fuzzy Logic modules: {e}")
            return None
            
    elif algorithm == 'linucb':
        try:
            sys.path.append('/home/mohammad/shared-folder/CCN_Project_LinUCB')
            from linucb_handover import LinUCBHandover
            modules['controller_class'] = LinUCBHandover
        except ImportError as e:
            print(f"Error importing LinUCB modules: {e}")
            return None
            
    elif algorithm == 'qlearning':
        try:
            sys.path.append('/home/mohammad/shared-folder/CCN_Project_QLearning')
            from qlearning_handover import QLearningHandover
            modules['controller_class'] = QLearningHandover
        except ImportError as e:
            print(f"Error importing Q-Learning modules: {e}")
            return None
            
    elif algorithm == 'qlearning_improved':
        try:
            sys.path.append('/home/mohammad/shared-folder/CCN_Project_QLearning_Improved')
            from qlearning_improved import ImprovedQLearningHandover
            modules['controller_class'] = ImprovedQLearningHandover
        except ImportError as e:
            print(f"Error importing Improved Q-Learning modules: {e}")
            return None
            
    elif algorithm == 'underwater_qlearning':
        try:
            sys.path.append('/home/mohammad/shared-folder/CCN_Project_Underwater_QLearning')
            from underwater_qlearning import UnderwaterQLearningHandover
            modules['controller_class'] = UnderwaterQLearningHandover
        except ImportError as e:
            print(f"Error importing Underwater Q-Learning modules: {e}")
            return None
    
    return modules

# Function to convert NumPy types to native Python types for JSON serialization
def convert_to_json_serializable(obj):
    """Recursively convert NumPy types to native Python types"""
    if isinstance(obj, dict):
        return {k: convert_to_json_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_to_json_serializable(item) for item in obj]
    elif isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    else:
        return obj

def get_link_depth(pos1, pos2):
    """Given two position strings 'x,y,z', return the average of their z values as depth."""
    z1 = float(pos1.split(',')[2])
    z2 = float(pos2.split(',')[2])
    return (z1 + z2) / 2

def get_dynamic_directory_path(subdir, folder_name):
    """Get dynamic directory path that adapts to VM environment"""
    current_dir = os.getcwd()
    
    # Get current user properly
    current_user = os.path.basename(os.path.expanduser('~'))
    sudo_user = os.environ.get('SUDO_USER')
    
    # Possible paths for different environments - prioritize based on current context
    possible_paths = []
    
    # Add paths based on detected environment
    if 'ubuntu' in current_dir or sudo_user == 'ubuntu' or current_user == 'ubuntu':
        possible_paths.extend([
            f'/home/ubuntu/shared/{subdir}/{folder_name}',
            f'{current_dir}/{subdir}/{folder_name}',
        ])
    
    if 'mohammad' in current_dir or sudo_user == 'mohammad' or current_user == 'mohammad':
        possible_paths.extend([
            f'/home/mohammad/shared-folder/{subdir}/{folder_name}',
            f'{current_dir}/{subdir}/{folder_name}',
        ])
    
    # Add fallback paths
    possible_paths.extend([
        f'/home/mohammad/shared-folder/{subdir}/{folder_name}',
        f'/home/ubuntu/shared/{subdir}/{folder_name}',
        f'{current_dir}/{subdir}/{folder_name}',
        os.path.join(current_dir, f'../{subdir}/{folder_name}'),
    ])
    
    # Remove duplicates while preserving order
    seen = set()
    unique_paths = []
    for path in possible_paths:
        if path not in seen:
            seen.add(path)
            unique_paths.append(path)
    
    # Find the best path based on current environment
    for path in unique_paths:
        try:
            os.makedirs(path, exist_ok=True)
            # Test if we can write to this path
            test_file = os.path.join(path, '.test_write')
            with open(test_file, 'w') as f:
                f.write('test')
            os.remove(test_file)
            return path
        except Exception as e:
            continue
    # Return default path if all fail
    return unique_paths[0] if unique_paths else f'/tmp/{subdir}/{folder_name}'

def fix_file_ownership(file_path):
    """Fix file ownership and permissions to prevent files from being moved to trash"""
    try:
        import pwd
        
        # Determine the correct user - try multiple sources
        original_user = None
        possible_users = [
            os.environ.get('SUDO_USER'),
            os.environ.get('USER'), 
            os.path.basename(os.path.expanduser('~')),
            'mohammad', 'ubuntu'  # fallback options
        ]
        
        for user in possible_users:
            if user and user != 'root':
                try:
                    pwd.getpwnam(user)  # Test if user exists
                    original_user = user
                    break
                except KeyError:
                    continue
        
        if original_user and hasattr(os, 'chown') and os.path.exists(file_path):
            uid = pwd.getpwnam(original_user).pw_uid
            gid = pwd.getpwnam(original_user).pw_gid
            
            # Fix both directory and file ownership
            dir_path = os.path.dirname(file_path)
            if os.path.exists(dir_path):
                os.chown(dir_path, uid, gid)
                os.chmod(dir_path, 0o755)
            
            os.chown(file_path, uid, gid)
            os.chmod(file_path, 0o644)
            print(f"  🔧 Fixed ownership for {os.path.basename(file_path)} (user: {original_user})")
        else:
            print(f"  ⚠️  Could not determine proper user for ownership fix")
    except Exception as e:
        print(f"  ⚠️  Could not fix ownership for {file_path}: {e}")

def topology(init_pos, algorithm, mode):
    """Create network topology based on algorithm and mode"""
    net = Mininet_wifi(link=TCLink)

    # Check if Ryu controllers are running first
    ryu_controllers_running = False
    try:
        import socket
        for port in [6653, 6654, 6655]:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.5)
            result = sock.connect_ex(('127.0.0.1', port))
            sock.close()
            if result == 0:
                ryu_controllers_running = True
                break
    except:
        ryu_controllers_running = False
    
    # Add controllers based on availability
    if ryu_controllers_running:
        try:
            usv_mc = net.addController('usv_mc', controller=RemoteController, ip='127.0.0.1', port=6653)
            rov_lc1 = net.addController('rov_lc1', controller=RemoteController, ip='127.0.0.1', port=6654)
            rov_lc2 = net.addController('rov_lc2', controller=RemoteController, ip='127.0.0.1', port=6655)
            print("✓ Using RemoteController for Ryu SDN controllers")
            use_ryu_controllers = True
        except Exception as e:
            print(f"⚠️  Could not connect to Ryu controllers: {e}")
            print("   Falling back to basic controllers")
            usv_mc = net.addController('usv_mc', controller=Controller, port=6653)
            rov_lc1 = net.addController('rov_lc1', controller=Controller, port=6654)
            rov_lc2 = net.addController('rov_lc2', controller=Controller, port=6655)
            use_ryu_controllers = False
    else:
        print("⚠️  No Ryu controllers detected, using basic controllers")
        usv_mc = net.addController('usv_mc', controller=Controller, port=6653)
        rov_lc1 = net.addController('rov_lc1', controller=Controller, port=6654)
        rov_lc2 = net.addController('rov_lc2', controller=Controller, port=6655)
        use_ryu_controllers = False
    
    # Add switches (rov access points)
    rov_ap1 = net.addAccessPoint('rov_ap1', ssid="rov1", mode="g", channel="1", 
                                position=init_pos['rov1'], ip='10.0.0.1', range=0.03)  # 30m = 0.03 km
    rov_ap2 = net.addAccessPoint('rov_ap2', ssid="rov2", mode="g", channel="1", 
                                position=init_pos['rov2'], ip='10.0.0.2', range=0.03)  # 30m = 0.03 km
    
    # Configure propagation model for underwater acoustics
    PropagationModel.propagationModel = 'Urick'
    PropagationModel.frequency = 20000  # 20 KHz for underwater acoustics
    
    # Add USV (Mobile Controller)
    usv_mc_node = net.addStation('usv_mc', mac='00:00:00:00:00:01', ip='10.0.0.100/8',
                                position=init_pos.get('usv_mc', '30,30,1'), range=0.05)  # 50m = 0.05 km
    
    # Add AUVs based on mode
    AUVs = []
    if mode == '1auv':
        # Only AUV2
        auv2 = net.addStation('auv2', mac='02:02:02:02:02:02', ip='10.0.0.12/8',
                             position=init_pos['auv2'], range=0.02)  # 20m = 0.02 km
        AUVs = [auv2]
    elif mode == '3auv':
        # AUV1, AUV2, AUV3
        for i in [1, 2, 3]:
            auv = net.addStation(f'auv{i}', mac=f'0{i}:0{i}:0{i}:0{i}:0{i}:0{i}', 
                               ip=f'10.0.0.1{i}/8', position=init_pos[f'auv{i}'], range=0.02)  # 20m = 0.02 km
            AUVs.append(auv)
    else:  # full mode - all 10 AUVs
        for i in range(1, 11):
            auv = net.addStation(f'auv{i}', mac=f'0{i}:0{i}:0{i}:0{i}:0{i}:0{i}', 
                               ip=f'10.0.0.1{i}/8', position=init_pos[f'auv{i}'], range=0.02)  # 20m = 0.02 km
            AUVs.append(auv)
    
    ROVs = [rov_ap1, rov_ap2]
    CLTs = [usv_mc, rov_lc1, rov_lc2]
    
    # Add links
    net.addLink(usv_mc_node, rov_ap1)
    net.addLink(usv_mc_node, rov_ap2)
    
    # Connect all AUVs to both ROVs
    for auv in AUVs:
        net.addLink(auv, rov_ap1)
        net.addLink(auv, rov_ap2)
    
    return net, AUVs, ROVs, CLTs, usv_mc_node, use_ryu_controllers

def retrieve_info(SDNmm, _auv, ROVs, t, algorithm, controller):
    """Retrieve information from AUV and make handover decision based on algorithm"""
    auv_dict_info = {}
    
    # Get current metrics
    auv_dict_info = SDNmm.measure_all_metrics(_auv, ROVs)
    auv_dict_info['Timestamp'] = t
    auv_dict_info['AUV_ID'] = _auv.name
    
    # Get current AP connection
    current_ap = None
    for rov in ROVs:
        result = _auv.cmd(f"iwconfig {_auv.params['wlan'][0]} | grep 'ESSID'")
        if rov.name.replace('_ap', '') in result:
            current_ap = rov.name
            break
    
    if not current_ap:
        current_ap = 'rov_ap1'  # default
    
    auv_dict_info['current_ap'] = current_ap
    
    # Algorithm-specific handover decision
    if algorithm == 'distance':
        # Distance-based handover (baseline)
        auv_pos = _auv.params['position']
        auv_x, auv_y, auv_z = map(float, auv_pos.split(','))
        
        # Calculate distances to both ROVs
        dist_to_rov1 = float(ROVs[0].params['position'].split(',')[0]) - auv_x
        dist_to_rov2 = float(ROVs[1].params['position'].split(',')[0]) - auv_x
        
        if abs(dist_to_rov2) < abs(dist_to_rov1):
            selected_ap = 'rov_ap2'
            decision_reason = 'Distance-based handover'
        else:
            selected_ap = 'rov_ap1'
            decision_reason = 'Distance-based handover'
            
        auv_dict_info['handover_decision'] = selected_ap
        auv_dict_info['decision_reason'] = decision_reason
        
    elif algorithm in ['fuzzy', 'linucb', 'qlearning', 'qlearning_improved', 'underwater_qlearning']:
        # AI-based handover decision
        if controller:
            try:
                # Get metrics for decision making
                decision = controller.make_decision(_auv, ROVs, auv_dict_info)
                auv_dict_info.update(decision)
            except Exception as e:
                print(f"Error in {algorithm} decision making: {e}")
                auv_dict_info['handover_decision'] = current_ap
                auv_dict_info['decision_reason'] = 'Error - staying connected'
        else:
            auv_dict_info['handover_decision'] = current_ap
            auv_dict_info['decision_reason'] = 'No controller available'
    
    return auv_dict_info

def plot_network_3d(usv_pos, rov_positions, auv_positions, connections, t, algorithm, mode='full', handovers=None):
    """Create 3D network visualization"""
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d import Axes3D
    
    fig = plt.figure(figsize=(10, 8))
    ax = fig.add_subplot(111, projection='3d')
    
    # Plot USV
    usv_x, usv_y, usv_z = map(float, usv_pos.split(','))
    ax.scatter(usv_x, usv_y, usv_z, c='magenta', s=120, label='usv_mc', marker='^')
    
    # Plot ROVs
    for rov_name, rov_pos in rov_positions.items():
        x, y, z = map(float, rov_pos.split(','))
        ax.scatter(x, y, z, c='red', s=100, label=rov_name, marker='s')
    
    # Plot AUVs
    for auv_name, auv_pos in auv_positions.items():
        x, y, z = map(float, auv_pos.split(','))
        # Highlight if handover occurred
        if handovers and auv_name in handovers:
            ax.scatter(x, y, z, c='orange', s=100, label=f'{auv_name} (HO)', marker='^')
        else:
            ax.scatter(x, y, z, c='blue', s=80, label=auv_name, marker='o')
    
    # Draw connections
    for src, dst in connections:
        src_pos = None
        dst_pos = None
        if src == 'usv_mc':
            src_pos = usv_pos
        elif src in rov_positions:
            src_pos = rov_positions[src]
        elif src in auv_positions:
            src_pos = auv_positions[src]
        if dst == 'usv_mc':
            dst_pos = usv_pos
        elif dst in rov_positions:
            dst_pos = rov_positions[dst]
        elif dst in auv_positions:
            dst_pos = auv_positions[dst]
        if src_pos and dst_pos:
            x1, y1, z1 = map(float, src_pos.split(','))
            x2, y2, z2 = map(float, dst_pos.split(','))
            ax.plot([x1, x2], [y1, y2], [z1, z2], c='gray', linewidth=2)
    
    ax.set_xlabel('X')
    ax.set_ylabel('Y')
    ax.set_zlabel('Z (depth)')
    ax.set_title(f'{algorithm.upper()} Network Topology at t={t}')
    
    # Avoid duplicate labels
    handles, labels = ax.get_legend_handles_labels()
    by_label = dict(zip(labels, handles))
    ax.legend(by_label.values(), by_label.keys())
    ax.invert_zaxis()
    
    plt.tight_layout()
    
    # Save visualization to algorithm-specific directory with dynamic path detection
    algorithm_name = algorithm.replace('_', '-').title()
    vis_dir = get_dynamic_directory_path('Visualization', algorithm_name)
    
    try:
        # Ensure directory exists with correct permissions and ownership
        os.makedirs(vis_dir, exist_ok=True)
        # Fix directory ownership immediately after creation
        if os.path.exists(vis_dir):
            fix_file_ownership(vis_dir)
            
        # Determine filename based on mode
        if mode == '1auv':
            png_file = f'{vis_dir}/network_3d_{algorithm}_1auv_t{t}.png'
        elif mode == '3auv':
            png_file = f'{vis_dir}/network_3d_{algorithm}_3auv_t{t}.png'
        else:
            png_file = f'{vis_dir}/network_3d_{algorithm}_t{t}.png'
            
        png_file = os.path.abspath(png_file)
        
        # Save to temporary file first, then move with proper ownership
        import tempfile
        import shutil
        import stat
        
        # Create temporary file in the target directory
        temp_fd, temp_path = tempfile.mkstemp(suffix='.png', dir=vis_dir)
        os.close(temp_fd)  # Close the file descriptor
        
        try:
            # Save to temporary file
            plt.savefig(temp_path, dpi=200, bbox_inches='tight', facecolor='white')
            plt.close()
            
            # Move to final location with proper ownership
            if os.path.exists(temp_path):
                # Set proper permissions on temp file
                os.chmod(temp_path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
                fix_file_ownership(temp_path)
                
                # Move to final location
                if os.path.exists(png_file):
                    os.remove(png_file)
                shutil.move(temp_path, png_file)
                
                # Fix ownership of final file
                fix_file_ownership(png_file)
                print(f"  ✅ Saved plot: {os.path.basename(png_file)} to {vis_dir}")
            else:
                print(f"  ❌ Failed to save plot to temp: {temp_path}")
        except Exception as save_error:
            # Cleanup temp file if it exists
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except:
                    pass
            print(f"  ❌ Error saving plot: {save_error}")
            plt.close()
    except Exception as e:
        print(f"  ❌ Error saving plot for t={t}: {e}")
        plt.close()

def main():
    """Main simulation function"""
    parser = argparse.ArgumentParser(description='Consolidated Network Simulation for Multiple Handover Algorithms')
    parser.add_argument('--algorithm', required=True, 
                       choices=['distance', 'fuzzy', 'linucb', 'qlearning', 'qlearning_improved', 'underwater_qlearning'],
                       help='Handover algorithm to use')
    parser.add_argument('--mode', default='full', choices=['full', '3auv', '1auv'],
                       help='Simulation mode: full (10 AUVs), 3auv (3 AUVs), 1auv (1 AUV)')
    
    args = parser.parse_args()
    algorithm = args.algorithm
    mode = args.mode
    
    print(f"\n{'='*60}")
    print(f"STARTING {algorithm.upper()} NETWORK SIMULATION")
    print(f"Mode: {mode.upper()}")
    print(f"{'='*60}\n")
    
    # Find Position_Enhanced.json - handles VM environments with different user paths
    current_dir = os.getcwd()
    print(f"🔍 Debug: Current working directory: {current_dir}")
    
    # First, try to detect the correct path automatically
    # If running from /home/ubuntu/shared, look for Data/InputData relative to current or parent directories
    
    def find_position_file():
        """Find Position_Enhanced.json by checking common locations"""
        
        # List of paths to check in order of preference
        paths_to_check = []
        
        # 1. If we're in a shared directory, check relative to current location
        if 'shared' in current_dir:
            paths_to_check.extend([
                os.path.join(current_dir, 'Data/InputData/Position_Enhanced.json'),
                os.path.join(os.path.dirname(current_dir), 'shared/Data/InputData/Position_Enhanced.json'),
            ])
        
        # 2. Known VM paths (based on user confirmation)
        paths_to_check.extend([
            '/home/ubuntu/shared/Data/InputData/Position_Enhanced.json',
            '/home/mohammad/shared-folder/Data/InputData/Position_Enhanced.json',
        ])
        
        # 3. Auto-detect based on current user and working directory
        current_user = os.path.basename(os.path.expanduser('~'))
        path_parts = current_dir.split('/')
        
        for i, part in enumerate(path_parts):
            if part in ['shared', 'shared-folder']:
                base_path = '/'.join(path_parts[:i+1])  # Include the shared part
                paths_to_check.append(f'{base_path}/Data/InputData/Position_Enhanced.json')
        
        # 4. Common user variations
        for user in [current_user, 'ubuntu', 'mohammad']:
            paths_to_check.extend([
                f'/home/{user}/shared/Data/InputData/Position_Enhanced.json',
                f'/home/{user}/shared-folder/Data/InputData/Position_Enhanced.json',
            ])
        
        # Remove duplicates while preserving order
        return list(dict.fromkeys(paths_to_check))
    
    possible_paths = find_position_file()
    
    positions = None
    position_file_path = None
    
    file_found = False
    for path in possible_paths:
        print(f"🔍 Debug: Checking path: {path}")
        print(f"🔍 Debug: File exists: {os.path.exists(path)}")
        if os.path.exists(path):
            try:
                with open(path, 'r') as file:
                    positions = json.load(file)
                    position_file_path = path
                    file_found = True
                    print(f"✓ Loaded Position_Enhanced.json from: {path}")
                    break
            except (json.JSONDecodeError, KeyError, UnicodeDecodeError) as e:
                print(f"❌ Error loading JSON from {path}: {e}")
                continue
            except Exception as e:
                print(f"❌ Unexpected error loading {path}: {e}")
                continue
    
    if not file_found:
        print(f"❌ Error: Position_Enhanced.json not found in any expected location")
        print(f"   Tried paths: {possible_paths}")
        print(f"   Current working directory: {os.getcwd()}")
        
        # Additional debugging
        if not os.path.exists(centralized_path):
            print(f"   Directory {centralized_path} does not exist!")
        else:
            print(f"   Directory {centralized_path} exists, listing contents:")
            try:
                for item in os.listdir(centralized_path):
                    print(f"     - {item}")
            except Exception as e:
                print(f"     Error listing directory: {e}")
        return 1
    
    setLogLevel('info')
    
    # Initial AUV Positions
    init_pos = {}
    init_pos['rov1'] = positions["rov_position"]["rov_ap1"]
    init_pos['rov2'] = positions["rov_position"]["rov_ap2"]
    init_pos['usv_mc'] = positions.get('usv_mc', '30,30,1')
    
    # Set up AUV positions based on mode
    if mode == '1auv':
        init_pos['auv2'] = positions["auv_position"]["auv2"]["0"]
    elif mode == '3auv':
        for i in [1, 2, 3]:
            init_pos[f'auv{i}'] = positions["auv_position"][f"auv{i}"]["0"]
    else:  # full mode
        for i in range(1, 11):
            init_pos[f'auv{i}'] = positions["auv_position"][f"auv{i}"]["0"]
    
    # Create network topology
    net, AUVs, ROVs, CLTs, usv_mc, use_ryu_controllers = topology(init_pos, algorithm, mode)
    
    # Start the network
    info('*** Building network...\n')
    net.build()
    info('*** Starting network...\n')
    
    # Start the network (controller detection already done in topology function)
    print("Starting network...")
    try:
        net.start()
        print("✓ Network started successfully")
    except Exception as e:
        print(f"❌ Error starting network: {e}")
        return 1
    
    # Disable Firewall
    for _auv in AUVs:
        _auv.cmd("sudo ufw disable")
    for _rov in ROVs:
        _rov.cmd("sudo ufw disable")
    
    SDNmm = SDNMetricsMeasurement()
    
    # Initialize algorithm-specific controller
    controller = None
    if algorithm != 'distance':
        modules = import_algorithm_modules(algorithm)
        if modules:
            try:
                controller = modules['controller_class']()
                print(f"✓ Initialized {algorithm} controller")
            except Exception as e:
                print(f"❌ Error initializing {algorithm} controller: {e}")
                return 1
        else:
            print(f"❌ Failed to load {algorithm} modules")
            return 1
    
    # Track current AP for each AUV
    auv_ap_mapping = {}
    for i, _auv in enumerate(AUVs):
        if i < len(AUVs) // 2:  # First half to rov_ap1, second half to rov_ap2
            auv_ap_mapping[_auv.name] = 'rov_ap1'
        else:
            auv_ap_mapping[_auv.name] = 'rov_ap2'
    
    main_dict = {}
    
    # Determine simulation duration based on mode
    if mode == 'full':
        duration = 10
    else:
        duration = 15  # More steps for reduced AUV modes
    
    net.startMobility(time=0)
    
    # Process all AUVs at each time step
    for t in range(1, duration-1):
        print(f"\nTime step {t}")
        handovers_this_step = []
        
        for _auv in AUVs:
            print(f"Processing {_auv.name}")
            
            # Retrieve information and make handover decision
            auv_dict_info = retrieve_info(SDNmm, _auv, ROVs, t, algorithm, controller)
            
            # Update position
            auv_position = positions["auv_position"][f"{_auv.name}"][str(t)]
            auv_dict_info['position'] = auv_position
            auv_dict_info['current_ap'] = auv_ap_mapping.get(_auv.name, 'rov_ap1')
            
            # Check if handover decision is different from current AP
            handover_decision = auv_dict_info.get('handover_decision', auv_dict_info['current_ap'])
            if handover_decision != auv_dict_info['current_ap']:
                # Perform handover
                try:
                    if handover_decision == 'rov_ap1':
                        _auv.cmd(f"iwconfig {_auv.params['wlan'][0]} essid 'rov1'")
                    else:
                        _auv.cmd(f"iwconfig {_auv.params['wlan'][0]} essid 'rov2'")
                    
                    auv_ap_mapping[_auv.name] = handover_decision
                    handovers_this_step.append(_auv.name)
                    print(f"  ✓ Handover: {_auv.name} -> {handover_decision}")
                except Exception as e:
                    print(f"  ❌ Handover failed for {_auv.name}: {e}")
            
            # Update AUV position
            net.mobility(_auv, 'start', time=t, position=auv_position)
            _auv.setPosition(auv_position)
            time.sleep(0.5)
            
            # Store metrics
            ID = str(t) + '_' + f"{_auv.name}"
            main_dict[ID] = auv_dict_info
            print(f"Information extraction of {_auv.name}: {main_dict[ID].get('current_ap', 'unknown')} | Decision: {handover_decision}")
        
        # 3D plot for this time step
        usv_pos = init_pos['usv_mc']
        rov_positions = {k: v for k, v in positions['rov_position'].items()}
        auv_positions = {auv.name: positions['auv_position'][auv.name][str(t)] for auv in AUVs if str(t) in positions['auv_position'][auv.name]}
        
        # Build connections based on current AP mapping
        connections = []
        for auv in AUVs:
            current_ap = auv_ap_mapping.get(auv.name, 'rov_ap1')
            connections.append((auv.name, current_ap))
        connections.append(('rov_ap1', 'usv_mc'))
        connections.append(('rov_ap2', 'usv_mc'))
        
        plot_network_3d(usv_pos, rov_positions, auv_positions, connections, t, algorithm, mode, handovers_this_step)
    
    net.stopMobility(time=duration+1)
    time.sleep(5)
    
    # Save algorithm-specific results
    algorithm_name = algorithm.replace('_', '-').title()
    algorithm_name_fixed = {
        'qlearning': 'Q-Learning',
        'qlearning_improved': 'Q-Learning-Improved', 
        'underwater_qlearning': 'Underwater-QLearning',
        'distance': 'Distance-Based',
        'fuzzy': 'Fuzzy-Logic',
        'linucb': 'LinUCB'
    }.get(algorithm, algorithm_name)
    
    result_dir = get_dynamic_directory_path('Data/Result', algorithm_name_fixed)
    
    try:
        os.makedirs(result_dir, exist_ok=True)
        
        # Fix directory ownership immediately after creation
        if os.path.exists(result_dir):
            fix_file_ownership(result_dir)
        
        # Determine metrics filename based on mode
        if mode == '1auv':
            metrics_file = f"{result_dir}/Metrics_{algorithm_name_fixed}_1AUV.json"
        elif mode == '3auv':
            metrics_file = f"{result_dir}/Metrics_{algorithm_name_fixed}_3AUV.json"
        else:
            metrics_file = f"{result_dir}/Metrics_{algorithm_name_fixed}.json"
        
        # Save metrics using temporary file approach
        serializable_dict = convert_to_json_serializable(main_dict)
        
        import tempfile
        import shutil
        import stat
        
        temp_fd, temp_path = tempfile.mkstemp(suffix='.json', dir=result_dir)
        os.close(temp_fd)
        
        try:
            with open(temp_path, "w") as json_file:
                json.dump(serializable_dict, json_file, indent=4)
            
            # Set proper permissions and fix ownership on temp file
            if os.path.exists(temp_path):
                os.chmod(temp_path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
                fix_file_ownership(temp_path)
                
                # Move to final location
                if os.path.exists(metrics_file):
                    os.remove(metrics_file)
                shutil.move(temp_path, metrics_file)
                
                # Fix ownership of final file
                fix_file_ownership(metrics_file)
        except Exception as save_error:
            # Cleanup temp file if it exists
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except:
                    pass
            print(f"❌ Error saving metrics: {save_error}")
            # Fallback to direct save
            with open(metrics_file, "w") as json_file:
                json.dump(serializable_dict, json_file, indent=4)
            fix_file_ownership(metrics_file)
        
        print(f"\n✓ Metrics saved to {metrics_file}")
        
        # Save model if controller exists
        if controller and hasattr(controller, 'save_model'):
            model_file = os.path.join(result_dir, f'{algorithm}_model.pkl')
            try:
                controller.save_model(model_file)
                if os.path.exists(model_file):
                    fix_file_ownership(model_file)
                print(f"✓ Model saved to {model_file}")
            except Exception as e:
                print(f"❌ Error saving model: {e}")
        
    except Exception as e:
        print(f"❌ Error saving results: {e}")
    
    print(f"✓ {algorithm.upper()} ({mode.upper()}) simulation complete!\n")
    
    CLI(net)
    net.stop()
    return 0

if __name__ == '__main__':
    exit_code = main()
    sys.exit(exit_code)
