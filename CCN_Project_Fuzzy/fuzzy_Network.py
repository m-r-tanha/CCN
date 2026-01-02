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
import os
import sys
import numpy as np
import math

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

from SDN_metrics_measurement import SDNMetricsMeasurement
from fuzzy_handover import FuzzyHandoverController

# Import shared modules at module level
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

try:
    from shared_metrics_structure import initialize_optimal_ap_assignment
except ImportError:
    # Fallback if shared module not available
    def initialize_optimal_ap_assignment(AUVs, init_positions, rov_positions):
        # Fallback: use hardcoded assignment
        auv_ap_mapping = {}
        for i, _auv in enumerate(AUVs):
            if i < len(AUVs) // 2:
                auv_ap_mapping[_auv.name] = 'rov_ap1'
            else:
                auv_ap_mapping[_auv.name] = 'rov_ap2'
        return auv_ap_mapping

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

def topology(init_pos, mode='full'):
    """Create network topology based on mode"""
    net = Mininet_wifi(link=TCLink)

    # Load network configuration
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    try:
        from shared_config_loader import load_config, get_network_config, get_underwater_acoustic_config
        config = load_config()
        network_config = get_network_config(config)
        acoustic_config = get_underwater_acoustic_config(config)
        rov_range = network_config.get('rov_range_km', 0.03)
        auv_range = network_config.get('auv_range_km', 0.02)
        frequency_hz = acoustic_config.get('frequency_hz', 20000)
    except ImportError:
        # Fallback to hardcoded values
        rov_range = 0.03
        auv_range = 0.02
        frequency_hz = 20000

    # Add controllers
    usv_mc = net.addController('usv_mc', controller=Controller, port=6653)
    rov_lc1 = net.addController('rov_lc1', controller=Controller, port=6654)
    rov_lc2 = net.addController('rov_lc2', controller=Controller, port=6655)
    rov_lc3 = net.addController('rov_lc3', controller=Controller, port=6656)
    rov_lc4 = net.addController('rov_lc4', controller=Controller, port=6657)
    
    # Add switches (rov access points)
    rov_ap1 = net.addAccessPoint('rov_ap1', ssid="rov1", mode="g", channel="1", position=init_pos['rov1'], ip='10.0.0.1', range=rov_range)
    rov_ap2 = net.addAccessPoint('rov_ap2', ssid="rov2", mode="g", channel="1", position=init_pos['rov2'], ip='10.0.0.2', range=rov_range)
    rov_ap3 = net.addAccessPoint('rov_ap3', ssid="rov3", mode="g", channel="1", position=init_pos.get('rov3', '10,50,5'), ip='10.0.0.3', range=rov_range)
    rov_ap4 = net.addAccessPoint('rov_ap4', ssid="rov4", mode="g", channel="1", position=init_pos.get('rov4', '50,10,6'), ip='10.0.0.4', range=rov_range)

    # Add main switch
    s1 = net.addSwitch('s1')

    # Add AUVs based on mode (only create AUVs present in init_pos)
    AUVs = []
    auv_nodes = {}  # Store nodes by name for later use
    
    if mode == '1auv':
        # Get selected AUV from config (default: auv2)
        try:
            from shared_config_loader import get_selected_auv_1auv
            selected_auv_num = get_selected_auv_1auv()
        except ImportError:
            selected_auv_num = 2  # Default to auv2
        
        selected_auv_name = f'auv{selected_auv_num}'
        selected_auv_ip = f'10.0.0.1{selected_auv_num}/24'
        
        if selected_auv_name in init_pos:
            selected_auv = net.addStation(selected_auv_name, ip=selected_auv_ip, 
                                         position=init_pos[selected_auv_name], range=auv_range)
            AUVs.append(selected_auv)
            auv_nodes[selected_auv_name] = selected_auv
            print(f"✓ Using configured AUV for 1auv mode: {selected_auv_name}")
        else:
            print(f"⚠️  Warning: {selected_auv_name} not found in init_pos, falling back to auv2")
            if 'auv2' in init_pos:
                auv2 = net.addStation('auv2', ip='10.0.0.12/24', position=init_pos['auv2'], range=auv_range)
                AUVs.append(auv2)
                auv_nodes['auv2'] = auv2
    elif mode == '3auv':
        # AUV1, AUV2, AUV3
        for i in [1, 2, 3]:
            auv_name = f'auv{i}'
            if auv_name in init_pos:
                auv = net.addStation(auv_name, ip=f'10.0.0.1{i}/24', position=init_pos[auv_name], range=auv_range)
                AUVs.append(auv)
                auv_nodes[auv_name] = auv
    else:  # full mode - all 10 AUVs
        for i in range(1, 11):
            auv_name = f'auv{i}'
            if auv_name in init_pos:
                auv = net.addStation(auv_name, ip=f'10.0.0.1{i}/24', position=init_pos[auv_name], range=auv_range)
                AUVs.append(auv)
                auv_nodes[auv_name] = auv

    # Set underwater acoustic propagation model parameters from config
    try:
        acoustic_config = get_underwater_acoustic_config(config)
        PropagationModel.depth = acoustic_config.get('depth_meters', 100)
        PropagationModel.temperature = acoustic_config.get('temperature_celsius', 10)
        PropagationModel.salinity = acoustic_config.get('salinity_psu', 35)
        PropagationModel.frequency = acoustic_config.get('frequency_hz', 20000)
    except:
        # Fallback to hardcoded values
        PropagationModel.depth = 100
        PropagationModel.temperature = 10
        PropagationModel.salinity = 35
        PropagationModel.frequency = 20000
    PropagationModel.txpower = 14

    net.setPropagationModel(model="urick")

    info("*** Configuring Wmediumd with interference\n")
    net.configureWifiNodes()

    # Set IPs for AUVs (only those that were created)
    for auv in AUVs:
        auv.setIP(f'{auv.params["ip"]}', intf=f'{auv.name}-wlan0')

    rov_ap1.setIP('10.0.0.1/24', intf='rov_ap1-wlan1')
    rov_ap2.setIP('10.0.0.2/24', intf='rov_ap2-wlan1')

    # Links from AUVs to APs (connect all AUVs to both APs)
    for auv in AUVs:
        net.addLink(auv, rov_ap1)
        net.addLink(auv, rov_ap2)
        net.addLink(auv, rov_ap3)
        net.addLink(auv, rov_ap4)

    # Connect APs to the switch
    net.addLink(rov_ap1, s1)
    net.addLink(rov_ap2, s1)
    net.addLink(rov_ap3, s1)
    net.addLink(rov_ap4, s1)

    # Connect switch (s1) to global controller (usv_mc)
    net.addLink(s1, usv_mc)

    ROVs = [rov_ap1, rov_ap2, rov_ap3, rov_ap4]
    CLTs = [usv_mc, rov_lc1, rov_lc2, rov_lc3, rov_lc4]

    return net, AUVs, ROVs, CLTs

def perform_handover(net, auv, from_ap, to_ap):
    """Perform handover of AUV from one AP to another"""
    print(f"    🔄 FUZZY HANDOVER: {auv.name} switching from {from_ap} to {to_ap}")
    
    # Disconnect from current AP and connect to new AP
    if to_ap == 'rov_ap1':
        auv.cmd(f'iwconfig {auv.name}-wlan0 essid rov1')
    elif to_ap == 'rov_ap2':
        auv.cmd(f'iwconfig {auv.name}-wlan0 essid rov2')
    elif to_ap == 'rov_ap3':
        auv.cmd(f'iwconfig {auv.name}-wlan0 essid rov3')
    elif to_ap == 'rov_ap4':
        auv.cmd(f'iwconfig {auv.name}-wlan0 essid rov4')
    else:
        auv.cmd(f'iwconfig {auv.name}-wlan0 essid rov1')  # Default fallback
    
    time.sleep(2)  # Allow time for handover
    
    # Verify connection
    iwconfig = auv.cmd('iwconfig')
    new_essid = re.search(r'ESSID:"([^"]+)"', iwconfig)
    if new_essid:
        print(f"    ✓ Handover complete: Connected to {new_essid.group(1)}")

def retrieve_info_fuzzy(SDNmm, _auv, ROVs, fuzzy_controller, auv_ap_mapping, t, auv_position=None, rov_positions=None):
    """
    Retrieve network info and make Fuzzy Logic based handover decision
    
    Args:
        SDNmm: SDN metrics measurement object
        _auv: AUV station node
        ROVs: List of ROV access points
        fuzzy_controller: Fuzzy logic controller
        auv_ap_mapping: Dictionary tracking current AP for each AUV
        t: Current time step
        auv_position: AUV position string "x,y,z" (kilometers)
        rov_positions: Dictionary with ROV positions {'rov_ap1': 'x,y,z', 'rov_ap2': 'x,y,z'}
        
    Returns:
        tuple: (auv_dict_info, should_handover, target_ap, fitness_current, fitness_alternative)
    """
    # Import shared metrics structure
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    
    try:
        from shared_metrics_structure import create_standard_metrics_base, merge_metrics, calculate_distance_3d, initialize_optimal_ap_assignment
    except ImportError:
        def calculate_distance_3d(pos1, pos2):
            try:
                x1, y1, z1 = map(float, pos1.split(','))
                x2, y2, z2 = map(float, pos2.split(','))
                return math.sqrt((x2-x1)**2 + (y2-y1)**2 + (z2-z1)**2)
            except:
                return 0.0
        def initialize_optimal_ap_assignment(AUVs, init_positions, rov_positions):
            # Fallback: use hardcoded assignment
            auv_ap_mapping = {}
            for i, _auv in enumerate(AUVs):
                if i < 5:
                    auv_ap_mapping[_auv.name] = 'rov_ap1'
                else:
                    auv_ap_mapping[_auv.name] = 'rov_ap2'
            return auv_ap_mapping
        create_standard_metrics_base = None
        merge_metrics = None
    
    _iwconfig = _auv.cmd('iwconfig')
    server_essid = SDNmm.extract_ESSID(_iwconfig)
    
    # Determine current AP based on ESSID
    if server_essid == 'rov1':
        current_ap_name = 'rov_ap1'
        current_rov = ROVs[0]
    elif server_essid == 'rov2':
        current_ap_name = 'rov_ap2'
        current_rov = ROVs[1]
    elif server_essid == 'rov3':
        current_ap_name = 'rov_ap3'
        current_rov = ROVs[2]
    elif server_essid == 'rov4':
        current_ap_name = 'rov_ap4'
        current_rov = ROVs[3]
    else:
        current_ap_name = 'rov_ap1'
        current_rov = ROVs[0]
    
    # Get AUV position
    if not auv_position:
        try:
            auv_position = _auv.params.get('position', '0,0,0')
        except:
            auv_position = '0,0,0'
    
    # Get ROV positions
    if not rov_positions:
        rov_positions = {}
        try:
            rov_positions['rov_ap1'] = ROVs[0].params.get('position', None) or getattr(ROVs[0], 'position', '0,0,0')
            rov_positions['rov_ap2'] = ROVs[1].params.get('position', None) or getattr(ROVs[1], 'position', '0,0,0')
            if len(ROVs) > 2:
                rov_positions['rov_ap3'] = ROVs[2].params.get('position', None) or getattr(ROVs[2], 'position', '0,0,0')
            if len(ROVs) > 3:
                rov_positions['rov_ap4'] = ROVs[3].params.get('position', None) or getattr(ROVs[3], 'position', '0,0,0')
        except:
            rov_positions = {'rov_ap1': '0,0,0', 'rov_ap2': '0,0,0', 'rov_ap3': '0,0,0', 'rov_ap4': '0,0,0'}
    
    # Create standardized base metrics with distance calculations
    if create_standard_metrics_base:
        base_metrics = create_standard_metrics_base(_auv.name, current_ap_name, auv_position, rov_positions, t)
    else:
        base_metrics = {
            'AUV_ID': _auv.name,
            'node': _auv.name,
            'Timestamp': t,
            'time': t,
            'position': auv_position,
            'current_ap': current_ap_name,
            'distance_to_rov_ap1': calculate_distance_3d(auv_position, rov_positions.get('rov_ap1', '0,0,0')),
            'distance_to_rov_ap2': calculate_distance_3d(auv_position, rov_positions.get('rov_ap2', '0,0,0')),
            'distance_to_current_ap': 0.0,
            'handover_decision': current_ap_name,
            'decision_reason': 'No handover',
            'handover_occurred': False,
        }
        if current_ap_name == 'rov_ap1':
            base_metrics['distance_to_current_ap'] = base_metrics['distance_to_rov_ap1']
        elif current_ap_name == 'rov_ap2':
            base_metrics['distance_to_current_ap'] = base_metrics['distance_to_rov_ap2']
    
    # Get distance to current AP for throughput and packet loss calculation
    distance_to_current_ap_km = base_metrics.get('distance_to_current_ap', 0.0)
    
    # CRITICAL FIX: Find the BEST alternative AP (closest among all ROVs except current)
    # This must be done BEFORE metrics collection so we can use the correct alternative_rov
    distances_to_rovs = {
        'rov_ap1': base_metrics.get('distance_to_rov_ap1', float('inf')),
        'rov_ap2': base_metrics.get('distance_to_rov_ap2', float('inf')),
        'rov_ap3': base_metrics.get('distance_to_rov_ap3', float('inf')),
        'rov_ap4': base_metrics.get('distance_to_rov_ap4', float('inf'))
    }
    # Remove current AP from consideration
    if current_ap_name in distances_to_rovs:
        del distances_to_rovs[current_ap_name]
    
    # Find closest alternative AP (this is the one we should compare with)
    if distances_to_rovs:
        alternative_ap_name = min(distances_to_rovs, key=distances_to_rovs.get)
        distance_to_alternative_ap_km = distances_to_rovs[alternative_ap_name]
        # Get the corresponding ROV node
        rov_index_map = {'rov_ap1': 0, 'rov_ap2': 1, 'rov_ap3': 2, 'rov_ap4': 3}
        alternative_rov = ROVs[rov_index_map.get(alternative_ap_name, 0)]
    else:
        # Fallback (shouldn't happen if there's more than one ROV)
        alternative_ap_name = 'rov_ap1' if current_ap_name != 'rov_ap1' else 'rov_ap2'
        rov_index_map = {'rov_ap1': 0, 'rov_ap2': 1, 'rov_ap3': 2, 'rov_ap4': 3}
        alternative_rov = ROVs[rov_index_map.get(alternative_ap_name, 0)]
        distance_to_alternative_ap_km = base_metrics.get(f'distance_to_{alternative_ap_name}', 0.0)
    
    # Collect metrics for current AP
    # Pass distance for theoretical throughput and packet loss calculation
    sdn_metrics_current = SDNmm.collect_and_log_metrics(_auv, current_rov, alternative_rov, time=t, duration=2, distance_km=distance_to_current_ap_km)
    
    # Merge base metrics with SDN metrics for current AP
    if merge_metrics:
        current_metrics = merge_metrics(base_metrics, sdn_metrics_current)
    else:
        current_metrics = base_metrics.copy()
        current_metrics.update(sdn_metrics_current)
    
    # Collect metrics for alternative AP - calculate based on distance to alternative AP
    # Create alternative base metrics
    alternative_base_metrics = base_metrics.copy()
    alternative_base_metrics['current_ap'] = alternative_ap_name
    alternative_base_metrics['distance_to_current_ap'] = distance_to_alternative_ap_km
    
    # Collect metrics for alternative AP using distance to alternative AP
    sdn_metrics_alternative = SDNmm.collect_and_log_metrics(_auv, alternative_rov, current_rov, time=t, duration=2, distance_km=distance_to_alternative_ap_km)
    
    # Merge alternative base metrics with alternative SDN metrics
    if merge_metrics:
        alternative_metrics = merge_metrics(alternative_base_metrics, sdn_metrics_alternative)
    else:
        alternative_metrics = alternative_base_metrics.copy()
        alternative_metrics.update(sdn_metrics_alternative)
    
    # Fuzzy Logic decision
    should_handover, target_ap, fitness_current, fitness_alternative, decision_info = \
        fuzzy_controller.decide_handover(
            current_metrics, 
            alternative_metrics,
            current_ap_name,
            alternative_ap_name
        )
    
    # Store decision info in metrics (method-specific fields)
    current_metrics['fuzzy_decision'] = 'Handover' if should_handover else 'Stay'
    current_metrics['fitness_current'] = fitness_current
    current_metrics['fitness_alternative'] = fitness_alternative
    current_metrics['fitness_difference'] = fitness_alternative - fitness_current
    current_metrics['target_ap'] = target_ap
    current_metrics['energy_current_ap'] = fuzzy_controller.get_node_energy(current_ap_name)
    current_metrics['energy_alternative_ap'] = fuzzy_controller.get_node_energy(alternative_ap_name)
    
    # Update standardized handover fields
    current_metrics['handover_decision'] = target_ap
    current_metrics['decision_reason'] = f'Fuzzy Logic: fitness_diff={fitness_alternative - fitness_current:.3f}'
    current_metrics['handover_occurred'] = should_handover
    
    return current_metrics, should_handover, target_ap, fitness_current, fitness_alternative

# 3D plotting function
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D

def plot_network_3d(usv_pos, rov_positions, auv_positions, connections, t, handovers=None):
    """Plot 3D network topology with handover indicators"""
    fig = plt.figure(figsize=(12, 9))
    ax = fig.add_subplot(111, projection='3d')
    
    # Plot USV
    try:
        usv_x, usv_y, usv_z = map(float, usv_pos.split(','))
        ax.scatter(usv_x, usv_y, usv_z, c='magenta', s=150, label='USV_MC', marker='^', edgecolors='black', linewidths=2)
    except (ValueError, AttributeError):
        print(f"⚠️  Warning: Invalid USV position: '{usv_pos}', skipping...")
    
    # Plot ROVs
    colors_rov = {'rov_ap1': 'red', 'rov_ap2': 'orange', 'rov_ap3': 'green', 'rov_ap4': 'purple'}
    for rov_name, rov_pos in rov_positions.items():
        if not rov_pos or not rov_pos.strip():
            continue
        try:
            x, y, z = map(float, rov_pos.split(','))
            ax.scatter(x, y, z, c=colors_rov.get(rov_name, 'red'), s=120, 
                      label=rov_name.upper(), marker='s', edgecolors='black', linewidths=2)
        except (ValueError, AttributeError):
            print(f"⚠️  Warning: Invalid position for {rov_name}: '{rov_pos}', skipping...")
            continue
    
    # Plot AUVs (highlight those that performed handover)
    for auv_name, auv_pos in auv_positions.items():
        # Skip empty or invalid positions
        if not auv_pos or not auv_pos.strip() or auv_pos.strip() == '':
            continue
        try:
            x, y, z = map(float, auv_pos.split(','))
        except (ValueError, AttributeError) as e:
            print(f"⚠️  Warning: Invalid position for {auv_name}: '{auv_pos}', skipping...")
            continue
        if handovers and auv_name in handovers:
            # Highlight handover AUVs
            ax.scatter(x, y, z, c='lime', s=100, marker='o', edgecolors='black', linewidths=2)
            ax.text(x, y, z+1, auv_name.upper()+'*', fontsize=8, color='green', weight='bold')
        else:
            ax.scatter(x, y, z, c='blue', s=80, marker='o', alpha=0.7)
            ax.text(x, y, z+1, auv_name.upper(), fontsize=7, color='blue')
    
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
        if src_pos and dst_pos and src_pos.strip() and dst_pos.strip():
            try:
                x1, y1, z1 = map(float, src_pos.split(','))
                x2, y2, z2 = map(float, dst_pos.split(','))
                ax.plot([x1, x2], [y1, y2], [z1, z2], c='gray', linewidth=1.5, alpha=0.6)
            except (ValueError, AttributeError) as e:
                # Skip invalid positions
                continue
    
    ax.set_xlabel('X (kilometers)', fontsize=10, weight='bold')
    ax.set_ylabel('Y (kilometers)', fontsize=10, weight='bold')
    ax.set_zlabel('Z - Depth (kilometers)', fontsize=10, weight='bold')
    ax.set_title(f'Fuzzy Logic SDN Network Topology at t={t}\n(* = Handover performed)', 
                fontsize=12, weight='bold')
    
    # Avoid duplicate labels
    handles, labels = ax.get_legend_handles_labels()
    by_label = dict(zip(labels, handles))
    ax.legend(by_label.values(), by_label.keys(), loc='upper right')
    ax.invert_zaxis()
    
    # Add grid
    ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    # Save visualization to Results/images/{project_name}/ directory
    # Add parent directory to path to import shared_result_paths
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    
    try:
        from shared_result_paths import get_images_directory, fix_file_ownership
        vis_dir = get_images_directory(file_path=__file__)
        fix_file_ownership(vis_dir)
    except ImportError:
        # Fallback to old path if shared_result_paths not available
        vis_dir = '/home/mohammad/shared-folder/Visualization/Fuzzy-Logic'
        os.makedirs(vis_dir, exist_ok=True)
        try:
            import pwd
            original_user = os.environ.get('SUDO_USER', os.environ.get('USER', 'mohammad'))
            if original_user and hasattr(os, 'chown'):
                uid = pwd.getpwnam(original_user).pw_uid
                gid = pwd.getpwnam(original_user).pw_gid
                os.chown(vis_dir, uid, gid)
        except:
            pass
    
    try:
            
        png_file = f'{vis_dir}/network_3d_fuzzy_t{t}.png'
        png_file = os.path.abspath(png_file)
        
        # Save the plot
        plt.savefig(png_file, dpi=200, bbox_inches='tight', facecolor='white')
        plt.close()
        
        # Immediately fix file ownership to prevent trash movement
        try:
            import pwd
            original_user = os.environ.get('SUDO_USER', os.environ.get('USER', 'mohammad'))
            if original_user and hasattr(os, 'chown') and os.path.exists(png_file):
                uid = pwd.getpwnam(original_user).pw_uid
                gid = pwd.getpwnam(original_user).pw_gid
                os.chown(png_file, uid, gid)
                # Also set proper file permissions
                os.chmod(png_file, 0o644)
        except:
            pass
    except Exception as e:
        print(f"  ❌ Error saving plot for t={t}: {e}")
        plt.close()

if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Fuzzy Logic Network Simulation')
    parser.add_argument('--mode', default='full', choices=['full', '3auv', '1auv'],
                       help='Simulation mode: full (10 AUVs), 3auv (3 AUVs), 1auv (1 AUV). Default: full')
    
    args = parser.parse_args()
    mode = args.mode
    
    main_dict = {}
    
    # Load position data from centralized Data/InputData directory
    # Add parent directory to path to import shared_position_loader
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    
    try:
        from shared_position_loader import load_position_file
        positions = load_position_file()
    except ImportError:
        # Fallback if shared_position_loader not available
        print("⚠️  shared_position_loader not found, using fallback path detection")
        from shared_position_loader import find_position_file
        positions, _ = find_position_file()
        if positions is None:
            print("❌ Fatal: Could not load position file. Exiting.")
            sys.exit(1)

    setLogLevel('info')
    
    # Initial AUV Positions based on mode
    init_pos = {}
    init_pos['rov1'] = positions["rov_position"]["rov_ap1"]
    init_pos['rov2'] = positions["rov_position"]["rov_ap2"]
    init_pos['rov3'] = positions["rov_position"].get("rov_ap3", "10,50,5")
    init_pos['rov4'] = positions["rov_position"].get("rov_ap4", "50,10,6")
    
    if mode == '1auv':
        # Get selected AUV from config
        try:
            from shared_config_loader import get_selected_auv_1auv
            selected_auv_num = get_selected_auv_1auv()
        except ImportError:
            selected_auv_num = 2  # Default to auv2
        selected_auv_name = f'auv{selected_auv_num}'
        init_pos[selected_auv_name] = positions["auv_position"][selected_auv_name]["0"]
    elif mode == '3auv':
        for i in [1, 2, 3]:
            init_pos[f'auv{i}'] = positions["auv_position"][f"auv{i}"]["0"]
    else:  # full mode
        for i in range(1, 11):
            init_pos[f'auv{i}'] = positions["auv_position"][f"auv{i}"]["0"]

    net, AUVs, ROVs, CLTs = topology(init_pos, mode)

    # Start the network
    info('*** Building network...\n')
    net.build()
    info('*** Starting controllers...\n')
    CLTs[0].start()
    CLTs[1].start()
    CLTs[2].start()
    ROVs[0].start([CLTs[1]])
    ROVs[1].start([CLTs[2]])
    
    # Disable Firewall
    for _auv in AUVs:
        _auv.cmd("sudo ufw disable")
    for _rov in ROVs:
        _rov.cmd("sudo ufw disable")
    
    SDNmm = SDNMetricsMeasurement()
    
    # Initialize Fuzzy Logic Controller
    print("\n" + "="*60)
    print("INITIALIZING FUZZY LOGIC HANDOVER CONTROLLER")
    print("="*60)
    fuzzy_controller = FuzzyHandoverController()
    
    # Try to load existing state
    model_file = 'fuzzy_model.pkl'
    if fuzzy_controller.load_model(model_file):
        print("✓ Loaded existing fuzzy controller state")
    else:
        print("✓ Starting with new fuzzy controller")
    
    # ROV positions dictionary
    rov_positions = {
        'rov_ap1': positions["rov_position"]["rov_ap1"],
        'rov_ap2': positions["rov_position"]["rov_ap2"]
    }
    
    # Initialize optimal AP assignment based on distance (not hardcoded)
    # Build initial positions dictionary for AUVs based on mode
    auv_init_positions = {}
    if mode == '1auv':
        # Get selected AUV from config
        try:
            from shared_config_loader import get_selected_auv_1auv
            selected_auv_num = get_selected_auv_1auv()
        except ImportError:
            selected_auv_num = 2  # Default to auv2
        selected_auv_name = f'auv{selected_auv_num}'
        if selected_auv_name in init_pos:
            auv_init_positions[selected_auv_name] = init_pos[selected_auv_name]
    elif mode == '3auv':
        for i in [1, 2, 3]:
            auv_name = f'auv{i}'
            if auv_name in init_pos:
                auv_init_positions[auv_name] = init_pos[auv_name]
    else:  # full mode
        for i in range(1, 11):
            auv_name = f'auv{i}'
            if auv_name in init_pos:
                auv_init_positions[auv_name] = init_pos[auv_name]
    
    # Use distance-based optimal assignment
    auv_ap_mapping = initialize_optimal_ap_assignment(AUVs, auv_init_positions, rov_positions)
    
    # Apply optimal assignment by performing initial handovers
    # Mininet-WiFi may connect AUVs based on signal strength, which might not match optimal assignment
    print("\n" + "="*60)
    print("APPLYING OPTIMAL INITIAL AP ASSIGNMENT")
    print("="*60)
    
    # Wait a bit for network to stabilize
    time.sleep(3)
    
    # Check actual connections and perform handovers if needed
    handovers_performed = 0
    for _auv in AUVs:
        optimal_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
        
        # Check actual current connection via ESSID
        try:
            _iwconfig = _auv.cmd('iwconfig')
            server_essid = SDNmm.extract_ESSID(_iwconfig)
            if server_essid == 'rov1':
                current_ap = 'rov_ap1'
            elif server_essid == 'rov2':
                current_ap = 'rov_ap2'
            elif server_essid == 'rov3':
                current_ap = 'rov_ap3'
            elif server_essid == 'rov4':
                current_ap = 'rov_ap4'
            else:
                current_ap = 'rov_ap1'  # Default
        except:
            current_ap = 'rov_ap1'  # Default on error
        
        if optimal_ap != current_ap:
            print(f"  🔄 {_auv.name}: Handovering from {current_ap} to {optimal_ap} (optimal assignment)")
            perform_handover(net, _auv, current_ap, optimal_ap)
            handovers_performed += 1
            auv_ap_mapping[_auv.name] = optimal_ap  # Update mapping
        else:
            print(f"  ✓ {_auv.name}: Already connected to optimal AP ({optimal_ap})")
    
    # Wait for all handovers to complete
    if handovers_performed > 0:
        time.sleep(3)
        print(f"  ✓ Applied {handovers_performed} initial handover(s), verifying connections...")
        
        # Verify all connections are correct
        verification_failed = []
        for _auv in AUVs:
            optimal_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
            try:
                _iwconfig = _auv.cmd('iwconfig')
                server_essid = SDNmm.extract_ESSID(_iwconfig)
                if server_essid == 'rov1':
                    actual_ap = 'rov_ap1'
                elif server_essid == 'rov2':
                    actual_ap = 'rov_ap2'
                else:
                    actual_ap = 'rov_ap1'
                
                if actual_ap != optimal_ap:
                    verification_failed.append((_auv.name, optimal_ap, actual_ap))
                    # Try handover one more time
                    print(f"  ⚠️  {_auv.name}: Verification failed (expected {optimal_ap}, got {actual_ap}), retrying...")
                    perform_handover(net, _auv, actual_ap, optimal_ap)
            except Exception as e:
                verification_failed.append((_auv.name, optimal_ap, f"Error: {e}"))
        
        if verification_failed:
            time.sleep(2)
            print(f"  ⚠️  {len(verification_failed)} AUV(s) may not be on optimal AP after handovers")
        else:
            print(f"  ✓ All AUVs verified to be on optimal APs")
    else:
        print("  ✓ All AUVs already connected to optimal APs")
    
    print("="*60 + "\n")
    
    time.sleep(3)

    # Import shared print format
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    try:
        from shared_print_format import print_time_step_header, print_processing_auv, print_auv_summary, print_handover_notification
    except ImportError:
        # Fallback functions if module not available
        def print_time_step_header(t):
            print(f"\n{'='*60}\nTIME STEP {t}\n{'='*60}")
        def print_processing_auv(auv_name):
            print(f"\n  Processing {auv_name}...")
        def print_auv_summary(auv_name, auv_dict_info, method_specific_info=None):
            print(f"    AP: {auv_dict_info.get('current_ap', 'unknown')} | Decision: {auv_dict_info.get('fuzzy_decision', 'unknown')}")
        def print_handover_notification(auv_name, from_ap, to_ap, method_name="HANDOVER"):
            print(f"    🔄 {method_name}: {auv_name} switching from {from_ap} to {to_ap}")

    # --------------- Mobility --------------------
    # Load configuration for time steps
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    try:
        from shared_config_loader import load_config, get_time_steps_from_config
        config = load_config()
        duration = get_time_steps_from_config(positions, mode, config)
    except ImportError:
        # Fallback: determine duration dynamically from position file
        if mode == '1auv':
            # Get selected AUV from config
            try:
                from shared_config_loader import get_selected_auv_1auv
                selected_auv_num = get_selected_auv_1auv()
            except ImportError:
                selected_auv_num = 2  # Default to auv2
            selected_auv_name = f'auv{selected_auv_num}'
            auv_timesteps = list(positions["auv_position"][selected_auv_name].keys())
        elif mode == '3auv':
            auv_timesteps = list(positions["auv_position"]["auv1"].keys())
        else:
            auv_timesteps = list(positions["auv_position"]["auv1"].keys())
        available_timesteps = sorted([int(ts) for ts in auv_timesteps if ts != "0"])
        duration = max(available_timesteps) + 1
        print(f"📊 Available time steps in position file: {len(available_timesteps)} (steps {min(available_timesteps)}-{max(available_timesteps)})")
        print(f"📊 Simulation will run for {len(available_timesteps)} time steps (steps 1-{max(available_timesteps)})")
    
    net.startMobility(time=0)
    
    # CRITICAL: After startMobility, Mininet-WiFi auto-associates AUVs based on signal strength
    # We MUST force them to their optimal APs immediately after mobility starts
    print("\n" + "="*60)
    print("FORCING OPTIMAL AP ASSIGNMENT AFTER MOBILITY START")
    print("="*60)
    time.sleep(2)  # Wait for mobility to initialize
    
    for _auv in AUVs:
        optimal_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
        print(f"  🔄 {_auv.name}: Forcing connection to {optimal_ap}...")
        # Force handover regardless of current state
        if optimal_ap == 'rov_ap1':
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
            time.sleep(0.3)
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov1')
        else:
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
            time.sleep(0.3)
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov2')
        time.sleep(0.5)
        auv_ap_mapping[_auv.name] = optimal_ap  # Update mapping
    
    time.sleep(3)  # Wait for all handovers to complete
    print("="*60 + "\n")
    
    print("\n" + "="*60)
    print("STARTING FUZZY LOGIC BASED HANDOVER SIMULATION")
    print("="*60 + "\n")
    
    # Process all AUVs at each time step
    for t in range(1, duration):
        print_time_step_header(t)
        
        handovers_this_step = []
        
        for _auv in AUVs:
            print_processing_auv(_auv.name)
            
            auv_position = positions["auv_position"][str(_auv)][str(t)]
            
            # Get ROV positions
            rov_positions = {
                'rov_ap1': positions["rov_position"]["rov_ap1"],
                'rov_ap2': positions["rov_position"]["rov_ap2"]
            }
            
            # Get metrics and Fuzzy Logic decision
            auv_dict_info, should_handover, target_ap, fitness_curr, fitness_alt = retrieve_info_fuzzy(
                SDNmm, _auv, ROVs, fuzzy_controller, auv_ap_mapping, t, auv_position, rov_positions
            )
            
            # Add position
            auv_dict_info["position"] = auv_position
            
            # Recalculate distance_to_current_ap based on the actual current_ap (from ESSID)
            actual_current_ap = auv_dict_info.get('current_ap', 'rov_ap1')
            if actual_current_ap == 'rov_ap1':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap1', 0.0)
            elif actual_current_ap == 'rov_ap2':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap2', 0.0)
            else:
                dist1 = auv_dict_info.get('distance_to_rov_ap1', 0.0)
                dist2 = auv_dict_info.get('distance_to_rov_ap2', 0.0)
                auv_dict_info['distance_to_current_ap'] = min(dist1, dist2)
            
            # Perform handover if decided by Fuzzy Logic
            if should_handover and target_ap != auv_ap_mapping[_auv.name]:
                old_ap = auv_ap_mapping[_auv.name]
                perform_handover(net, _auv, old_ap, target_ap)
                auv_ap_mapping[_auv.name] = target_ap
                handovers_this_step.append(_auv.name)
                print_handover_notification(_auv.name, old_ap, target_ap, "FUZZY HANDOVER")
            
            # Store metrics
            ID = str(t) + '_' + f"{_auv.name}"
            main_dict[ID] = auv_dict_info
            
            # Prepare method-specific info for printing
            method_info = {
                'Algorithm': 'Fuzzy Logic',
                'Fuzzy Decision': auv_dict_info.get('fuzzy_decision', 'N/A'),
                'Fitness (Current)': fitness_curr,
                'Fitness (Alternative)': fitness_alt,
                'Fitness Difference': fitness_alt - fitness_curr,
                'Energy (Current AP)': auv_dict_info.get('energy_current_ap', 'N/A'),
                'Energy (Alternative AP)': auv_dict_info.get('energy_alternative_ap', 'N/A')
            }
            
            # Print standardized summary
            print_auv_summary(_auv.name, auv_dict_info, method_info)
            
            # Update position
            net.mobility(_auv, 'start', time=t, position=auv_position)
            _auv.setPosition(auv_position)
            time.sleep(1)
        
        # 3D plot for this time step
        usv_pos = positions.get('usv_mc', '30,30,1')
        rov_positions_plot = {k: v for k, v in positions['rov_position'].items()}
        
        # Only include AUVs that actually exist in the network (use actual AUVs list)
        auv_positions = {}
        for _auv in AUVs:
            auv_name = _auv.name
            # Get position for this time step
            try:
                pos = positions['auv_position'][auv_name][str(t)]
                if pos and pos.strip():  # Only add if position is not empty
                    auv_positions[auv_name] = pos
            except (KeyError, AttributeError):
                # If position not found, try to get from current AUV position
                try:
                    current_pos = _auv.getPosition()
                    if current_pos:
                        auv_positions[auv_name] = current_pos
                except:
                    continue  # Skip if position not found
        
        # Build connections based on current AP mapping
        connections = []
        for auv_name in auv_positions:
            current_ap = auv_ap_mapping.get(auv_name, 'rov_ap1')
            connections.append((auv_name, current_ap))
        connections.append(('rov_ap1', 'usv_mc'))
        connections.append(('rov_ap2', 'usv_mc'))
        connections.append(('rov_ap3', 'usv_mc'))
        connections.append(('rov_ap4', 'usv_mc'))
        
        plot_network_3d(usv_pos, rov_positions_plot, auv_positions, connections, t, handovers_this_step)
        
        # Print statistics every few steps
        if t % 2 == 0:
            fuzzy_controller.print_statistics()

    net.stopMobility(time=duration+1)
    time.sleep(5)

    # Function to fix file ownership and permissions
    def fix_file_ownership(file_path):
        try:
            import pwd
            original_user = os.environ.get('SUDO_USER', os.environ.get('USER', 'mohammad'))
            if original_user and hasattr(os, 'chown') and os.path.exists(file_path):
                uid = pwd.getpwnam(original_user).pw_uid
                gid = pwd.getpwnam(original_user).pw_gid
                os.chown(file_path, uid, gid)
                # Set proper file permissions to prevent automatic cleanup
                os.chmod(file_path, 0o644)
                print(f"  🔧 Fixed ownership and permissions for: {os.path.basename(file_path)}")
        except Exception as e:
            print(f"  ⚠️  Could not fix ownership for {file_path}: {e}")
    
    # Save results to Results/logs/{project_name}/ directory
    try:
        from shared_result_paths import get_logs_directory, fix_file_ownership
        result_dir = get_logs_directory(file_path=__file__)
        fix_file_ownership(result_dir)
    except ImportError:
        # Fallback to old path if shared_result_paths not available
        result_dir = '/home/mohammad/shared-folder/Data/Result/Fuzzy-Logic'
        os.makedirs(result_dir, exist_ok=True)
        try:
            import pwd
            original_user = os.environ.get('SUDO_USER', os.environ.get('USER', 'mohammad'))
            if original_user and hasattr(os, 'chown'):
                uid = pwd.getpwnam(original_user).pw_uid
                gid = pwd.getpwnam(original_user).pw_gid
                os.chown(result_dir, uid, gid)
        except:
            pass
    
    try:
        
        # Save model with proper path and ownership fixing
        model_file = os.path.join(result_dir, 'fuzzy_model.pkl')
        fuzzy_controller.save_model(model_file)
        
        # Immediately fix ownership to prevent trash movement
        if os.path.exists(model_file):
            fix_file_ownership(model_file)
    except Exception as e:
        print(f"❌ Error saving model: {e}")
    
    # Final statistics
    print("\n" + "="*60)
    print("SIMULATION COMPLETE - FINAL STATISTICS")
    print("="*60)
    fuzzy_controller.print_statistics()
    
    # Standardize metrics before saving
    try:
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        from shared_metrics_structure import standardize_metrics_for_saving
        main_dict = standardize_metrics_for_saving(main_dict)
    except ImportError:
        pass  # Continue without standardization if module not available
    
    # Save metrics (convert NumPy types) to algorithm-specific directory
    try:
        serializable_dict = convert_to_json_serializable(main_dict)
        metrics_file = f"{result_dir}/Metrics_Fuzzy.json"
        with open(metrics_file, "w") as json_file:
            json.dump(serializable_dict, json_file, indent=4)
        
        # Immediately fix ownership to prevent trash movement
        if os.path.exists(metrics_file):
            fix_file_ownership(metrics_file)
    except Exception as e:
        print(f"❌ Error saving metrics: {e}")
    
    print(f"\n✓ Metrics saved to {result_dir}/Metrics_Fuzzy.json")
    print(f"✓ Fuzzy controller state saved to {result_dir}/fuzzy_model.pkl")
    print("✓ Network topology plots saved as network_3d_fuzzy_t*.png\n")
    
    CLI(net)
    net.stop()


        # Check actual current connection via ESSID
        try:
            _iwconfig = _auv.cmd('iwconfig')
            server_essid = SDNmm.extract_ESSID(_iwconfig)
            if server_essid == 'rov1':
                current_ap = 'rov_ap1'
            elif server_essid == 'rov2':
                current_ap = 'rov_ap2'
            elif server_essid == 'rov3':
                current_ap = 'rov_ap3'
            elif server_essid == 'rov4':
                current_ap = 'rov_ap4'
            else:
                current_ap = 'rov_ap1'  # Default
        except:
            current_ap = 'rov_ap1'  # Default on error
        
        if optimal_ap != current_ap:
            print(f"  🔄 {_auv.name}: Handovering from {current_ap} to {optimal_ap} (optimal assignment)")
            perform_handover(net, _auv, current_ap, optimal_ap)
            handovers_performed += 1
            auv_ap_mapping[_auv.name] = optimal_ap  # Update mapping
        else:
            print(f"  ✓ {_auv.name}: Already connected to optimal AP ({optimal_ap})")
    
    # Wait for all handovers to complete
    if handovers_performed > 0:
        time.sleep(3)
        print(f"  ✓ Applied {handovers_performed} initial handover(s), verifying connections...")
        
        # Verify all connections are correct
        verification_failed = []
        for _auv in AUVs:
            optimal_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
            try:
                _iwconfig = _auv.cmd('iwconfig')
                server_essid = SDNmm.extract_ESSID(_iwconfig)
                if server_essid == 'rov1':
                    actual_ap = 'rov_ap1'
                elif server_essid == 'rov2':
                    actual_ap = 'rov_ap2'
                else:
                    actual_ap = 'rov_ap1'
                
                if actual_ap != optimal_ap:
                    verification_failed.append((_auv.name, optimal_ap, actual_ap))
                    # Try handover one more time
                    print(f"  ⚠️  {_auv.name}: Verification failed (expected {optimal_ap}, got {actual_ap}), retrying...")
                    perform_handover(net, _auv, actual_ap, optimal_ap)
            except Exception as e:
                verification_failed.append((_auv.name, optimal_ap, f"Error: {e}"))
        
        if verification_failed:
            time.sleep(2)
            print(f"  ⚠️  {len(verification_failed)} AUV(s) may not be on optimal AP after handovers")
        else:
            print(f"  ✓ All AUVs verified to be on optimal APs")
    else:
        print("  ✓ All AUVs already connected to optimal APs")
    
    print("="*60 + "\n")
    
    time.sleep(3)

    # Import shared print format
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    try:
        from shared_print_format import print_time_step_header, print_processing_auv, print_auv_summary, print_handover_notification
    except ImportError:
        # Fallback functions if module not available
        def print_time_step_header(t):
            print(f"\n{'='*60}\nTIME STEP {t}\n{'='*60}")
        def print_processing_auv(auv_name):
            print(f"\n  Processing {auv_name}...")
        def print_auv_summary(auv_name, auv_dict_info, method_specific_info=None):
            print(f"    AP: {auv_dict_info.get('current_ap', 'unknown')} | Decision: {auv_dict_info.get('fuzzy_decision', 'unknown')}")
        def print_handover_notification(auv_name, from_ap, to_ap, method_name="HANDOVER"):
            print(f"    🔄 {method_name}: {auv_name} switching from {from_ap} to {to_ap}")

    # --------------- Mobility --------------------
    # Load configuration for time steps
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    try:
        from shared_config_loader import load_config, get_time_steps_from_config
        config = load_config()
        duration = get_time_steps_from_config(positions, mode, config)
    except ImportError:
        # Fallback: determine duration dynamically from position file
        if mode == '1auv':
            # Get selected AUV from config
            try:
                from shared_config_loader import get_selected_auv_1auv
                selected_auv_num = get_selected_auv_1auv()
            except ImportError:
                selected_auv_num = 2  # Default to auv2
            selected_auv_name = f'auv{selected_auv_num}'
            auv_timesteps = list(positions["auv_position"][selected_auv_name].keys())
        elif mode == '3auv':
            auv_timesteps = list(positions["auv_position"]["auv1"].keys())
        else:
            auv_timesteps = list(positions["auv_position"]["auv1"].keys())
        available_timesteps = sorted([int(ts) for ts in auv_timesteps if ts != "0"])
        duration = max(available_timesteps) + 1
        print(f"📊 Available time steps in position file: {len(available_timesteps)} (steps {min(available_timesteps)}-{max(available_timesteps)})")
        print(f"📊 Simulation will run for {len(available_timesteps)} time steps (steps 1-{max(available_timesteps)})")
    
    net.startMobility(time=0)
    
    # CRITICAL: After startMobility, Mininet-WiFi auto-associates AUVs based on signal strength
    # We MUST force them to their optimal APs immediately after mobility starts
    print("\n" + "="*60)
    print("FORCING OPTIMAL AP ASSIGNMENT AFTER MOBILITY START")
    print("="*60)
    time.sleep(2)  # Wait for mobility to initialize
    
    for _auv in AUVs:
        optimal_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
        print(f"  🔄 {_auv.name}: Forcing connection to {optimal_ap}...")
        # Force handover regardless of current state
        if optimal_ap == 'rov_ap1':
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
            time.sleep(0.3)
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov1')
        else:
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
            time.sleep(0.3)
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov2')
        time.sleep(0.5)
        auv_ap_mapping[_auv.name] = optimal_ap  # Update mapping
    
    time.sleep(3)  # Wait for all handovers to complete
    print("="*60 + "\n")
    
    print("\n" + "="*60)
    print("STARTING FUZZY LOGIC BASED HANDOVER SIMULATION")
    print("="*60 + "\n")
    
    # Process all AUVs at each time step
    for t in range(1, duration):
        print_time_step_header(t)
        
        handovers_this_step = []
        
        for _auv in AUVs:
            print_processing_auv(_auv.name)
            
            auv_position = positions["auv_position"][str(_auv)][str(t)]
            
            # Get ROV positions
            rov_positions = {
                'rov_ap1': positions["rov_position"]["rov_ap1"],
                'rov_ap2': positions["rov_position"]["rov_ap2"]
            }
            
            # Get metrics and Fuzzy Logic decision
            auv_dict_info, should_handover, target_ap, fitness_curr, fitness_alt = retrieve_info_fuzzy(
                SDNmm, _auv, ROVs, fuzzy_controller, auv_ap_mapping, t, auv_position, rov_positions
            )
            
            # Add position
            auv_dict_info["position"] = auv_position
            
            # Recalculate distance_to_current_ap based on the actual current_ap (from ESSID)
            actual_current_ap = auv_dict_info.get('current_ap', 'rov_ap1')
            if actual_current_ap == 'rov_ap1':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap1', 0.0)
            elif actual_current_ap == 'rov_ap2':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap2', 0.0)
            else:
                dist1 = auv_dict_info.get('distance_to_rov_ap1', 0.0)
                dist2 = auv_dict_info.get('distance_to_rov_ap2', 0.0)
                auv_dict_info['distance_to_current_ap'] = min(dist1, dist2)
            
            # Perform handover if decided by Fuzzy Logic
            if should_handover and target_ap != auv_ap_mapping[_auv.name]:
                old_ap = auv_ap_mapping[_auv.name]
                perform_handover(net, _auv, old_ap, target_ap)
                auv_ap_mapping[_auv.name] = target_ap
                handovers_this_step.append(_auv.name)
                print_handover_notification(_auv.name, old_ap, target_ap, "FUZZY HANDOVER")
            
            # Store metrics
            ID = str(t) + '_' + f"{_auv.name}"
            main_dict[ID] = auv_dict_info
            
            # Prepare method-specific info for printing
            method_info = {
                'Algorithm': 'Fuzzy Logic',
                'Fuzzy Decision': auv_dict_info.get('fuzzy_decision', 'N/A'),
                'Fitness (Current)': fitness_curr,
                'Fitness (Alternative)': fitness_alt,
                'Fitness Difference': fitness_alt - fitness_curr,
                'Energy (Current AP)': auv_dict_info.get('energy_current_ap', 'N/A'),
                'Energy (Alternative AP)': auv_dict_info.get('energy_alternative_ap', 'N/A')
            }
            
            # Print standardized summary
            print_auv_summary(_auv.name, auv_dict_info, method_info)
            
            # Update position
            net.mobility(_auv, 'start', time=t, position=auv_position)
            _auv.setPosition(auv_position)
            time.sleep(1)
        
        # 3D plot for this time step
        usv_pos = positions.get('usv_mc', '30,30,1')
        rov_positions_plot = {k: v for k, v in positions['rov_position'].items()}
        
        # Only include AUVs that actually exist in the network (use actual AUVs list)
        auv_positions = {}
        for _auv in AUVs:
            auv_name = _auv.name
            # Get position for this time step
            try:
                pos = positions['auv_position'][auv_name][str(t)]
                if pos and pos.strip():  # Only add if position is not empty
                    auv_positions[auv_name] = pos
            except (KeyError, AttributeError):
                # If position not found, try to get from current AUV position
                try:
                    current_pos = _auv.getPosition()
                    if current_pos:
                        auv_positions[auv_name] = current_pos
                except:
                    continue  # Skip if position not found
        
        # Build connections based on current AP mapping
        connections = []
        for auv_name in auv_positions:
            current_ap = auv_ap_mapping.get(auv_name, 'rov_ap1')
            connections.append((auv_name, current_ap))
        connections.append(('rov_ap1', 'usv_mc'))
        connections.append(('rov_ap2', 'usv_mc'))
        connections.append(('rov_ap3', 'usv_mc'))
        connections.append(('rov_ap4', 'usv_mc'))
        
        plot_network_3d(usv_pos, rov_positions_plot, auv_positions, connections, t, handovers_this_step)
        
        # Print statistics every few steps
        if t % 2 == 0:
            fuzzy_controller.print_statistics()

    net.stopMobility(time=duration+1)
    time.sleep(5)

    # Function to fix file ownership and permissions
    def fix_file_ownership(file_path):
        try:
            import pwd
            original_user = os.environ.get('SUDO_USER', os.environ.get('USER', 'mohammad'))
            if original_user and hasattr(os, 'chown') and os.path.exists(file_path):
                uid = pwd.getpwnam(original_user).pw_uid
                gid = pwd.getpwnam(original_user).pw_gid
                os.chown(file_path, uid, gid)
                # Set proper file permissions to prevent automatic cleanup
                os.chmod(file_path, 0o644)
                print(f"  🔧 Fixed ownership and permissions for: {os.path.basename(file_path)}")
        except Exception as e:
            print(f"  ⚠️  Could not fix ownership for {file_path}: {e}")
    
    # Save results to Results/logs/{project_name}/ directory
    try:
        from shared_result_paths import get_logs_directory, fix_file_ownership
        result_dir = get_logs_directory(file_path=__file__)
        fix_file_ownership(result_dir)
    except ImportError:
        # Fallback to old path if shared_result_paths not available
        result_dir = '/home/mohammad/shared-folder/Data/Result/Fuzzy-Logic'
        os.makedirs(result_dir, exist_ok=True)
        try:
            import pwd
            original_user = os.environ.get('SUDO_USER', os.environ.get('USER', 'mohammad'))
            if original_user and hasattr(os, 'chown'):
                uid = pwd.getpwnam(original_user).pw_uid
                gid = pwd.getpwnam(original_user).pw_gid
                os.chown(result_dir, uid, gid)
        except:
            pass
    
    try:
        
        # Save model with proper path and ownership fixing
        model_file = os.path.join(result_dir, 'fuzzy_model.pkl')
        fuzzy_controller.save_model(model_file)
        
        # Immediately fix ownership to prevent trash movement
        if os.path.exists(model_file):
            fix_file_ownership(model_file)
    except Exception as e:
        print(f"❌ Error saving model: {e}")
    
    # Final statistics
    print("\n" + "="*60)
    print("SIMULATION COMPLETE - FINAL STATISTICS")
    print("="*60)
    fuzzy_controller.print_statistics()
    
    # Standardize metrics before saving
    try:
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        from shared_metrics_structure import standardize_metrics_for_saving
        main_dict = standardize_metrics_for_saving(main_dict)
    except ImportError:
        pass  # Continue without standardization if module not available
    
    # Save metrics (convert NumPy types) to algorithm-specific directory
    try:
        serializable_dict = convert_to_json_serializable(main_dict)
        metrics_file = f"{result_dir}/Metrics_Fuzzy.json"
        with open(metrics_file, "w") as json_file:
            json.dump(serializable_dict, json_file, indent=4)
        
        # Immediately fix ownership to prevent trash movement
        if os.path.exists(metrics_file):
            fix_file_ownership(metrics_file)
    except Exception as e:
        print(f"❌ Error saving metrics: {e}")
    
    print(f"\n✓ Metrics saved to {result_dir}/Metrics_Fuzzy.json")
    print(f"✓ Fuzzy controller state saved to {result_dir}/fuzzy_model.pkl")
    print("✓ Network topology plots saved as network_3d_fuzzy_t*.png\n")
    
    CLI(net)
    net.stop()
