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
import numpy as np
import argparse
import sys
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
from qlearning_improved import ImprovedQLearningHandover

# Import shared metrics structure at module level
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

try:
    from shared_metrics_structure import initialize_optimal_ap_assignment
except ImportError:
    # Fallback if shared module not available
    def initialize_optimal_ap_assignment(AUVs, init_positions, rov_positions):
        # Fallback: assign all to rov_ap1
        auv_ap_mapping = {}
        for _auv in AUVs:
            auv_ap_mapping[_auv.name] = 'rov_ap1'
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
    
    # Add switches (rov access points) - all 4 ROVs
    rov_ap1 = net.addAccessPoint('rov_ap1', ssid="rov1", mode="g", channel="1", position=init_pos.get('rov1', init_pos.get('rov_ap1', '10,10,5')), ip='10.0.0.1', range=rov_range)
    rov_ap2 = net.addAccessPoint('rov_ap2', ssid="rov2", mode="g", channel="1", position=init_pos.get('rov2', init_pos.get('rov_ap2', '50,50,6')), ip='10.0.0.2', range=rov_range)
    rov_ap3 = net.addAccessPoint('rov_ap3', ssid="rov3", mode="g", channel="1", position=init_pos.get('rov3', init_pos.get('rov_ap3', '10,50,5')), ip='10.0.0.3', range=rov_range)
    rov_ap4 = net.addAccessPoint('rov_ap4', ssid="rov4", mode="g", channel="1", position=init_pos.get('rov4', init_pos.get('rov_ap4', '50,10,6')), ip='10.0.0.4', range=rov_range)

    # Add main switch
    s1 = net.addSwitch('s1')

    # Add AUVs based on mode
    AUVs = []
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
            AUVs = [selected_auv]
            print(f"✓ Using configured AUV for 1auv mode: {selected_auv_name}")
        else:
            print(f"⚠️  Warning: {selected_auv_name} not found in init_pos, falling back to auv2")
            if 'auv2' in init_pos:
                fallback_auv = net.addStation('auv2', ip='10.0.0.12/24', position=init_pos['auv2'], range=auv_range)
                AUVs = [fallback_auv]
            else:
                AUVs = []
    elif mode == '3auv':
        # AUV1, AUV2, AUV3
        for i in [1, 2, 3]:
            auv = net.addStation(f'auv{i}', ip=f'10.0.0.1{i}/24', position=init_pos[f'auv{i}'], range=auv_range)
            AUVs.append(auv)
    else:  # full mode - all 10 AUVs
        for i in range(1, 11):
            auv = net.addStation(f'auv{i}', ip=f'10.0.0.1{i}/24', position=init_pos[f'auv{i}'], range=auv_range)
            AUVs.append(auv)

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

    # Set IPs for all AUVs
    for auv in AUVs:
        auv.setIP(f'{auv.params["ip"]}', intf=f'{auv.name}-wlan0')

    rov_ap1.setIP('10.0.0.1/24', intf='rov_ap1-wlan1')
    rov_ap2.setIP('10.0.0.2/24', intf='rov_ap2-wlan1')
    rov_ap3.setIP('10.0.0.3/24', intf='rov_ap3-wlan1')
    rov_ap4.setIP('10.0.0.4/24', intf='rov_ap4-wlan1')

    # Links from AUVs to APs (all 4 ROVs)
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
    """Perform handover with longer stabilization"""
    print(f"    🔄 HANDOVER: {auv.name} switching from {from_ap} to {to_ap}")
    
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
    
    time.sleep(5)  # Increased stabilization time
    
    # Verify connection
    iwconfig = auv.cmd('iwconfig')
    new_essid = re.search(r'ESSID:"([^"]+)"', iwconfig)
    if new_essid:
        print(f"    ✓ Handover verified: Connected to {new_essid.group(1)}")
        return True
    else:
        print(f"    ✗ Handover failed")
        return False

def retrieve_info_improved_qlearning(SDNmm, _auv, ROVs, rov_positions, auv_position,
                                     q_agent, auv_ap_mapping, previous_metrics, 
                                     previous_position, t):
    """
    Retrieve info and make improved Q-Learning decision
    
    Uses enhanced reward function with HO cost, SINR, RSRP, and ToS
    """
    _iwconfig = _auv.cmd('iwconfig')
    server_essid = SDNmm.extract_ESSID(_iwconfig)
    
    # Determine current AP based on ESSID with bounds checking
    if server_essid == 'rov1':
        current_ap_name = 'rov_ap1'
        server_rov = ROVs[0] if len(ROVs) > 0 else None
        neighbor_rov = ROVs[1] if len(ROVs) > 1 else (ROVs[0] if len(ROVs) > 0 else None)
    elif server_essid == 'rov2':
        current_ap_name = 'rov_ap2'
        server_rov = ROVs[1] if len(ROVs) > 1 else None
        neighbor_rov = ROVs[0] if len(ROVs) > 0 else None
    elif server_essid == 'rov3':
        current_ap_name = 'rov_ap3'
        server_rov = ROVs[2] if len(ROVs) > 2 else None
        neighbor_rov = ROVs[0] if len(ROVs) > 0 else None
    elif server_essid == 'rov4':
        current_ap_name = 'rov_ap4'
        server_rov = ROVs[3] if len(ROVs) > 3 else None
        neighbor_rov = ROVs[0] if len(ROVs) > 0 else None
    else:
        current_ap_name = 'rov_ap1'
        server_rov = ROVs[0] if len(ROVs) > 0 else None
        neighbor_rov = ROVs[1] if len(ROVs) > 1 else (ROVs[0] if len(ROVs) > 0 else None)
    
    # Safety check: if server_rov is None, fallback to first ROV
    if server_rov is None:
        if len(ROVs) > 0:
            server_rov = ROVs[0]
            current_ap_name = 'rov_ap1'
            print(f"    ⚠️  WARNING: Could not find ROV for ESSID '{server_essid}', using rov_ap1 as fallback")
        else:
            raise ValueError("No ROVs available in the network!")
    
    # Safety check: if neighbor_rov is None, use first available ROV
    if neighbor_rov is None:
        neighbor_rov = ROVs[0] if len(ROVs) > 0 else server_rov
    
    # Log which ROV we're measuring from (confirms metrics from correct AP after HO)
    print(f"    📡 Measuring metrics from: {current_ap_name} (ESSID: {server_essid})")
    
    # CRITICAL FIX: Sync the mapping with actual network state
    # This ensures the mapping reflects the real ESSID, not just our expectation
    if auv_ap_mapping.get(_auv.name) != current_ap_name:
        print(f"    🔄 Mapping sync: {_auv.name} was {auv_ap_mapping.get(_auv.name)}, now detected as {current_ap_name}")
        auv_ap_mapping[_auv.name] = current_ap_name
    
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
            # Fallback: assign all to rov_ap1
            auv_ap_mapping = {}
            for _auv in AUVs:
                auv_ap_mapping[_auv.name] = 'rov_ap1'
            return auv_ap_mapping
        create_standard_metrics_base = None
        merge_metrics = None
    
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
        elif current_ap_name == 'rov_ap3':
            base_metrics['distance_to_current_ap'] = base_metrics.get('distance_to_rov_ap3', 0.0)
        elif current_ap_name == 'rov_ap4':
            base_metrics['distance_to_current_ap'] = base_metrics.get('distance_to_rov_ap4', 0.0)
    
    # Get distance to current AP for throughput and packet loss calculation
    distance_to_current_ap_km = base_metrics.get('distance_to_current_ap', 0.0)
    
    # Collect metrics FROM THE CURRENT AP (will be new AP if handover just occurred)
    # Pass distance for theoretical throughput and packet loss calculation
    sdn_metrics = SDNmm.collect_and_log_metrics(_auv, server_rov, neighbor_rov, time=t, duration=2, distance_km=distance_to_current_ap_km)
    
    # Merge base metrics with SDN metrics
    if merge_metrics:
        auv_dict_info = merge_metrics(base_metrics, sdn_metrics)
    else:
        auv_dict_info = base_metrics.copy()
        auv_dict_info.update(sdn_metrics)
    
    # Verify signal was collected
    signal_check = auv_dict_info.get('Signal_Level')
    if not signal_check or signal_check == []:
        print(f"    ⚠️  WARNING: No signal data from {current_ap_name} (connection may be unstable)")
    
    # Get current state using underwater-specific state features
    prev_metrics = previous_metrics.get(_auv.name, {}).get('metrics') if previous_metrics.get(_auv.name) else None
    state = q_agent.get_state(auv_dict_info, current_ap_name, auv_position, rov_positions, prev_metrics)
    
    # Available actions (APs) - all 4 ROVs
    available_aps = ['rov_ap1', 'rov_ap2', 'rov_ap3', 'rov_ap4']
    
    # Choose action using ε-greedy with ping-pong prevention
    selected_ap, q_values, in_cooldown, decision_reason = q_agent.choose_action(
        state, available_aps, current_ap_name, 
        auv_name=_auv.name, current_time=t,
        auv_position=auv_position, rov_positions=rov_positions
    )
    
    # Determine if handover needed
    handover_occurred = (selected_ap != current_ap_name)
    
    # Calculate underwater-specific reward
    reward, reward_details = q_agent.calculate_underwater_reward(
        auv_dict_info,
        handover_occurred
    )
    
    # Update Q-table if we have previous state
    if previous_metrics.get(_auv.name) is not None:
        prev_state = previous_metrics[_auv.name]['state']
        prev_action = previous_metrics[_auv.name]['action']
        prev_reward = previous_metrics[_auv.name]['reward']
        
        # Update with previous experience
        q_agent.update_q_value(prev_state, prev_action, prev_reward, state, available_aps)
    
    # Store info (method-specific fields)
    auv_dict_info['ql_improved_action'] = selected_ap
    auv_dict_info['ql_improved_handover'] = handover_occurred
    auv_dict_info['ql_improved_reward'] = reward
    auv_dict_info['reward_components'] = reward_details
    auv_dict_info['ql_state'] = str(state)
    auv_dict_info['target_ap'] = selected_ap
    auv_dict_info['q_values'] = {k: float(v) for k, v in q_values.items()}
    auv_dict_info['in_cooldown'] = in_cooldown
    
    # Update standardized handover fields
    auv_dict_info['handover_decision'] = selected_ap
    auv_dict_info['decision_reason'] = decision_reason
    auv_dict_info['handover_occurred'] = handover_occurred
    
    return auv_dict_info, handover_occurred, selected_ap, state, reward, q_values, in_cooldown, decision_reason

# 3D plotting function
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D

def plot_network_3d(usv_pos, rov_positions, auv_positions, connections, t, mode='full', handovers=None):
    """Plot 3D network topology"""
    fig = plt.figure(figsize=(12, 9))
    ax = fig.add_subplot(111, projection='3d')
    
    # Plot USV
    try:
        usv_x, usv_y, usv_z = map(float, usv_pos.split(','))
        ax.scatter(usv_x, usv_y, usv_z, c='magenta', s=150, label='USV_MC', marker='^', edgecolors='black', linewidths=2)
    except (ValueError, AttributeError):
        print(f"⚠️  Warning: Invalid USV position: '{usv_pos}', skipping...")
    
    # Plot ROVs
    colors_rov = {'rov_ap1': 'red', 'rov_ap2': 'orange'}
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
    
    # Plot AUVs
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
    ax.set_title(f'Improved Q-Learning Network - t={t}', fontsize=12, weight='bold')
    
    handles, labels = ax.get_legend_handles_labels()
    by_label = dict(zip(labels, handles))
    ax.legend(by_label.values(), by_label.keys(), loc='upper right')
    ax.invert_zaxis()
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
        if mode == '1auv':
            png_file = f'{vis_dir}/network_3d_qlearning_improved_1auv_t{t}.png'
        elif mode == '3auv':
            png_file = f'{vis_dir}/network_3d_qlearning_improved_3auv_t{t}.png'
        else:
            png_file = f'{vis_dir}/network_3d_qlearning_improved_t{t}.png'
    except ImportError:
        # Fallback to current directory if shared_result_paths not available
        png_file = f'network_3d_qlearning_improved_t{t}.png'
    
    plt.savefig(png_file, dpi=200, bbox_inches='tight')
    plt.close()

def main():
    """Main simulation function"""
    parser = argparse.ArgumentParser(description='Improved Q-Learning Network Simulation')
    parser.add_argument('--mode', default='full', choices=['full', '3auv', '1auv'],
                       help='Simulation mode: full (10 AUVs), 3auv (3 AUVs), 1auv (1 AUV). Default: full')
    
    args = parser.parse_args()
    mode = args.mode
    
    print(f"\n{'='*60}")
    print(f"STARTING IMPROVED Q-LEARNING NETWORK SIMULATION")
    print(f"Mode: {mode.upper()}")
    print(f"{'='*60}\n")
    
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
            return 1

    setLogLevel('info')
    
    # Initial Positions based on mode
    init_pos = {}
    init_pos['rov1'] = positions["rov_position"]["rov_ap1"]
    init_pos['rov2'] = positions["rov_position"]["rov_ap2"]
    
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
    
    # Initialize Improved Q-Learning Agent
    print("\n" + "="*60)
    print("INITIALIZING IMPROVED Q-LEARNING HANDOVER AGENT")
    print("Based on HSR (High-Speed Rail) Algorithm")
    print("="*60)
    print("Reward Function: R = w₁·Throughput - w₂·BER - w₃·Delay - w₄·HO_cost")
    print("where Throughput = log(1 + SNR)")
    print("Weights: Throughput=0.4, BER=0.2, Delay=0.2, HO=0.2")
    print("State Space: {SNR, BER, distance, velocity, ΔSNR}")
    print("Ping-Pong Prevention (FIXED):")
    print("  - Q-value Margin: 0.3 (increased to prevent false handovers)")
    print("  - Handover Cooldown: 1 time step (responsive)")
    print("  - Exploration: 0.05 (reduced from 0.15 to minimize random decisions)")
    print("="*60)
    
    q_agent = ImprovedQLearningHandover(
        learning_rate=0.1,
        discount_factor=0.95,
        epsilon=0.05,        # FURTHER REDUCED exploration (was 0.15 - too much random)
        epsilon_decay=0.995,
        epsilon_min=0.01,
        w_throughput=0.4,  # w₁ - Maximize throughput
        w_ber=0.2,          # w₂ - Minimize BER
        w_delay=0.2,        # w₃ - Minimize delay
        w_ho_cost=0.15,     # w₄ - REDUCED HO penalty (was 0.2)
        q_value_margin=0.1,  # RELAXED: Reduced from 0.3 to 0.1 for more responsive handovers
        handover_cooldown=1   # Keep at 1 for responsiveness
    )
    
    # Try to load existing model
    model_file = 'qlearning_improved_model.pkl'
    if q_agent.load_model(model_file):
        print("✓ Loaded existing Improved Q-Learning model")
        # CRITICAL FIX: Override loaded parameters with new optimized values
        q_agent.q_value_margin = 0.1  # RELAXED: Reduced from 0.3 to 0.1 for more responsive handovers
        q_agent.handover_cooldown = 1  # Keep responsive
        q_agent.epsilon = 0.05  # REDUCED exploration
        print("✓ Applied parameter updates to loaded model")
    else:
        print("✓ Starting with new Improved Q-Learning model")
    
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
                elif server_essid == 'rov3':
                    actual_ap = 'rov_ap3'
                elif server_essid == 'rov4':
                    actual_ap = 'rov_ap4'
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
    
    # Store previous metrics and positions
    previous_metrics = {}
    previous_positions = {}
    
    time.sleep(3)  # Reduced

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
            print(f"    AP: {auv_dict_info.get('current_ap', 'unknown')} → {auv_dict_info.get('target_ap', 'unknown')}")
        def print_handover_notification(auv_name, from_ap, to_ap, method_name="HANDOVER"):
            print(f"    🔄 {method_name}: {auv_name} switching from {from_ap} to {to_ap}")

    # Mobility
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
    print("STARTING IMPROVED Q-LEARNING SIMULATION")
    if mode == '1auv':
        print(f"MODE: 1 AUV (auv2)")
    elif mode == '3auv':
        print(f"MODE: 3 AUVs (auv1, auv2, auv3)")
    else:
        print(f"MODE: FULL - 10 AUVs (auv1-auv10)")
    print("="*60 + "\n")
    
    # Process all AUVs at each time step
    for t in range(1, duration):
        print_time_step_header(t)
        
        handovers_this_step = []
        
        for _auv in AUVs:
            print_processing_auv(_auv.name)
            
            auv_position = positions["auv_position"][str(_auv)][str(t)]
            prev_position = previous_positions.get(_auv.name)
            
            # *** FIX: MOVE FIRST, THEN COLLECT METRICS ***
            # Move AUV to new position
            print(f"    Moving to position: {auv_position}")
            net.mobility(_auv, 'start', time=t, position=auv_position)
            _auv.setPosition(auv_position)
            
            # Wait for network to stabilize at new position
            time.sleep(2)  # Increased from 1 to allow stabilization
            
            # NOW collect metrics from the CURRENT position
            auv_dict_info, handover_occurred, selected_ap, state, reward, q_values, in_cooldown, decision_reason = \
                retrieve_info_improved_qlearning(
                    SDNmm, _auv, ROVs, rov_positions, auv_position,
                    q_agent, auv_ap_mapping, previous_metrics, prev_position, t
                )
            
            # Add position
            auv_dict_info["position"] = auv_position
            
            # Recalculate distance_to_current_ap based on the actual current_ap
            actual_current_ap = auv_dict_info.get('current_ap', 'rov_ap1')
            if actual_current_ap == 'rov_ap1':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap1', 0.0)
            elif actual_current_ap == 'rov_ap2':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap2', 0.0)
            elif actual_current_ap == 'rov_ap3':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap3', 0.0)
            elif actual_current_ap == 'rov_ap4':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap4', 0.0)
            else:
                # Find closest ROV
                distances = {
                    'rov_ap1': auv_dict_info.get('distance_to_rov_ap1', float('inf')),
                    'rov_ap2': auv_dict_info.get('distance_to_rov_ap2', float('inf')),
                    'rov_ap3': auv_dict_info.get('distance_to_rov_ap3', float('inf')),
                    'rov_ap4': auv_dict_info.get('distance_to_rov_ap4', float('inf'))
                }
                closest_ap = min(distances, key=distances.get)
                auv_dict_info['distance_to_current_ap'] = distances[closest_ap]
            
            # Perform handover if decided
            if handover_occurred and selected_ap != auv_ap_mapping[_auv.name]:
                old_ap = auv_ap_mapping[_auv.name]  # Save old AP BEFORE updating
                success = perform_handover(net, _auv, old_ap, selected_ap)
                if success:
                    auv_ap_mapping[_auv.name] = selected_ap  # Update to new AP
                    handovers_this_step.append(_auv.name)
                    # Update last handover time for cooldown tracking
                    q_agent.last_handover_time[_auv.name] = t
                    q_agent.handover_history.append({
                        'time': t,
                        'auv': _auv.name,
                        'from': old_ap,  # Use saved old AP
                        'to': selected_ap
                    })
                    print_handover_notification(_auv.name, old_ap, selected_ap, "Q-LEARNING HANDOVER")
                    
                    # EXTRA STABILIZATION: Wait longer after handover
                    print(f"    ⏳ Extra stabilization wait after handover (5s)...")
                    time.sleep(5)
            
            # Store metrics
            ID = str(t) + '_' + f"{_auv.name}"
            main_dict[ID] = auv_dict_info
            
            # Store for next iteration
            previous_metrics[_auv.name] = {
                'state': state,
                'action': selected_ap,
                'reward': reward,
                'metrics': auv_dict_info  # Store for ΔSNR calculation
            }
            previous_positions[_auv.name] = auv_position
            
            # Prepare method-specific info for printing
            method_info = {
                'Algorithm': 'Improved Q-Learning',
                'State': str(state),
                'Q-value (rov_ap1)': q_values.get('rov_ap1', 0.0),
                'Q-value (rov_ap2)': q_values.get('rov_ap2', 0.0),
                'Reward': reward,
                'Reward Components': {
                    'Throughput': auv_dict_info.get('reward_components', {}).get('throughput_component', 0.0),
                    'BER': auv_dict_info.get('reward_components', {}).get('ber_component', 0.0),
                    'Delay': auv_dict_info.get('reward_components', {}).get('delay_component', 0.0),
                    'HO Cost': auv_dict_info.get('reward_components', {}).get('ho_cost_component', 0.0)
                },
                'SNR (dB)': auv_dict_info.get('reward_components', {}).get('snr_db', 'N/A'),
                'Epsilon (ε)': q_agent.epsilon
            }
            
            # Add decision reason and status
            if in_cooldown:
                method_info['Status'] = "⏸️  In cooldown period"
            elif handover_occurred:
                if decision_reason == "exploration":
                    method_info['Status'] = f"🎲 Random exploration (ε={q_agent.epsilon:.3f})"
                elif decision_reason == "q_value_improvement":
                    method_info['Status'] = f"🔄 Q-value improvement (Δ>{q_agent.q_value_margin})"
                else:
                    method_info['Status'] = f"🔄 {decision_reason}"
            else:
                if decision_reason == "hysteresis_prevented":
                    current_q = q_values.get(auv_dict_info['current_ap'], 0.0)
                    best_q = max(q_values.values()) if q_values else 0.0
                    method_info['Status'] = f"⏸️  Q-diff {abs(best_q - current_q):.3f} < margin {q_agent.q_value_margin}"
                elif decision_reason == "already_best":
                    method_info['Status'] = "✅ Already at best AP"
                elif decision_reason == "exploration":
                    method_info['Status'] = f"🎲 Random exploration chose current AP"
                else:
                    method_info['Status'] = f"✅ {decision_reason}"
            
            # Print standardized summary
            print_auv_summary(_auv.name, auv_dict_info, method_info)
        
        # Decay exploration
        q_agent.decay_epsilon()
        
        # 3D plot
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
        
        # Build connections
        connections = []
        print(f"\n  📊 Building plot connections for t={t}:")
        print(f"     AUV AP Mapping: {auv_ap_mapping}")
        for auv_name in auv_positions:
            current_ap = auv_ap_mapping.get(auv_name, 'rov_ap1')
            connections.append((auv_name, current_ap))
            print(f"     {auv_name} → {current_ap}")
        connections.append(('rov_ap1', 'usv_mc'))
        connections.append(('rov_ap2', 'usv_mc'))
        
        plot_network_3d(usv_pos, rov_positions_plot, auv_positions, connections, t, mode, handovers_this_step)
        
        # Print statistics every few steps
        if t % 2 == 0:
            q_agent.print_statistics()

    net.stopMobility(time=duration+1)
    time.sleep(5)

    # Save model
    q_agent.save_model(model_file)
    
    # Final statistics
    print("\n" + "="*60)
    print("SIMULATION COMPLETE - FINAL STATISTICS")
    print("="*60)
    q_agent.print_statistics()
    
    # Save metrics to Results/logs/{project_name}/ directory
    serializable_dict = convert_to_json_serializable(main_dict)
    
    try:
        from shared_result_paths import get_logs_directory, fix_file_ownership
        result_dir = get_logs_directory(file_path=__file__)
        fix_file_ownership(result_dir)
        
        if mode == '1auv':
            metrics_file = f"{result_dir}/Metrics_QLearning_Improved_1AUV.json"
            mode_str = "1 AUV"
        elif mode == '3auv':
            metrics_file = f"{result_dir}/Metrics_QLearning_Improved_3AUV.json"
            mode_str = "3 AUVs"
        else:
            metrics_file = f"{result_dir}/Metrics_QLearning_Improved.json"
            mode_str = "10 AUVs"
    except ImportError:
        # Fallback to current directory if shared_result_paths not available
        if mode == '1auv':
            metrics_file = "Metrics_QLearning_Improved_1AUV.json"
            mode_str = "1 AUV"
        elif mode == '3auv':
            metrics_file = "Metrics_QLearning_Improved_3AUV.json"
            mode_str = "3 AUVs"
        else:
            metrics_file = "Metrics_QLearning_Improved.json"
            mode_str = "10 AUVs"
    
    # Standardize metrics before saving
    try:
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        from shared_metrics_structure import standardize_metrics_for_saving
        main_dict = standardize_metrics_for_saving(main_dict)
    except ImportError:
        pass  # Continue without standardization if module not available
    
    serializable_dict = convert_to_json_serializable(main_dict)
    with open(metrics_file, "w") as json_file:
        json.dump(serializable_dict, json_file, indent=4)
    
    print(f"\n✅ Metrics saved to {metrics_file}")
    print("✅ Model saved to qlearning_improved_model.pkl")
    print(f"✅ IMPROVED Q-LEARNING ({mode_str}) complete!\n")
    
    CLI(net)
    net.stop()
    return 0

if __name__ == '__main__':
    exit_code = main()
    sys.exit(exit_code)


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
    print("STARTING IMPROVED Q-LEARNING SIMULATION")
    if mode == '1auv':
        print(f"MODE: 1 AUV (auv2)")
    elif mode == '3auv':
        print(f"MODE: 3 AUVs (auv1, auv2, auv3)")
    else:
        print(f"MODE: FULL - 10 AUVs (auv1-auv10)")
    print("="*60 + "\n")
    
    # Process all AUVs at each time step
    for t in range(1, duration):
        print_time_step_header(t)
        
        handovers_this_step = []
        
        for _auv in AUVs:
            print_processing_auv(_auv.name)
            
            auv_position = positions["auv_position"][str(_auv)][str(t)]
            prev_position = previous_positions.get(_auv.name)
            
            # *** FIX: MOVE FIRST, THEN COLLECT METRICS ***
            # Move AUV to new position
            print(f"    Moving to position: {auv_position}")
            net.mobility(_auv, 'start', time=t, position=auv_position)
            _auv.setPosition(auv_position)
            
            # Wait for network to stabilize at new position
            time.sleep(2)  # Increased from 1 to allow stabilization
            
            # NOW collect metrics from the CURRENT position
            auv_dict_info, handover_occurred, selected_ap, state, reward, q_values, in_cooldown, decision_reason = \
                retrieve_info_improved_qlearning(
                    SDNmm, _auv, ROVs, rov_positions, auv_position,
                    q_agent, auv_ap_mapping, previous_metrics, prev_position, t
                )
            
            # Add position
            auv_dict_info["position"] = auv_position
            
            # Recalculate distance_to_current_ap based on the actual current_ap
            actual_current_ap = auv_dict_info.get('current_ap', 'rov_ap1')
            if actual_current_ap == 'rov_ap1':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap1', 0.0)
            elif actual_current_ap == 'rov_ap2':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap2', 0.0)
            elif actual_current_ap == 'rov_ap3':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap3', 0.0)
            elif actual_current_ap == 'rov_ap4':
                auv_dict_info['distance_to_current_ap'] = auv_dict_info.get('distance_to_rov_ap4', 0.0)
            else:
                # Find closest ROV
                distances = {
                    'rov_ap1': auv_dict_info.get('distance_to_rov_ap1', float('inf')),
                    'rov_ap2': auv_dict_info.get('distance_to_rov_ap2', float('inf')),
                    'rov_ap3': auv_dict_info.get('distance_to_rov_ap3', float('inf')),
                    'rov_ap4': auv_dict_info.get('distance_to_rov_ap4', float('inf'))
                }
                closest_ap = min(distances, key=distances.get)
                auv_dict_info['distance_to_current_ap'] = distances[closest_ap]
            
            # Perform handover if decided
            if handover_occurred and selected_ap != auv_ap_mapping[_auv.name]:
                old_ap = auv_ap_mapping[_auv.name]  # Save old AP BEFORE updating
                success = perform_handover(net, _auv, old_ap, selected_ap)
                if success:
                    auv_ap_mapping[_auv.name] = selected_ap  # Update to new AP
                    handovers_this_step.append(_auv.name)
                    # Update last handover time for cooldown tracking
                    q_agent.last_handover_time[_auv.name] = t
                    q_agent.handover_history.append({
                        'time': t,
                        'auv': _auv.name,
                        'from': old_ap,  # Use saved old AP
                        'to': selected_ap
                    })
                    print_handover_notification(_auv.name, old_ap, selected_ap, "Q-LEARNING HANDOVER")
                    
                    # EXTRA STABILIZATION: Wait longer after handover
                    print(f"    ⏳ Extra stabilization wait after handover (5s)...")
                    time.sleep(5)
            
            # Store metrics
            ID = str(t) + '_' + f"{_auv.name}"
            main_dict[ID] = auv_dict_info
            
            # Store for next iteration
            previous_metrics[_auv.name] = {
                'state': state,
                'action': selected_ap,
                'reward': reward,
                'metrics': auv_dict_info  # Store for ΔSNR calculation
            }
            previous_positions[_auv.name] = auv_position
            
            # Prepare method-specific info for printing
            method_info = {
                'Algorithm': 'Improved Q-Learning',
                'State': str(state),
                'Q-value (rov_ap1)': q_values.get('rov_ap1', 0.0),
                'Q-value (rov_ap2)': q_values.get('rov_ap2', 0.0),
                'Reward': reward,
                'Reward Components': {
                    'Throughput': auv_dict_info.get('reward_components', {}).get('throughput_component', 0.0),
                    'BER': auv_dict_info.get('reward_components', {}).get('ber_component', 0.0),
                    'Delay': auv_dict_info.get('reward_components', {}).get('delay_component', 0.0),
                    'HO Cost': auv_dict_info.get('reward_components', {}).get('ho_cost_component', 0.0)
                },
                'SNR (dB)': auv_dict_info.get('reward_components', {}).get('snr_db', 'N/A'),
                'Epsilon (ε)': q_agent.epsilon
            }
            
            # Add decision reason and status
            if in_cooldown:
                method_info['Status'] = "⏸️  In cooldown period"
            elif handover_occurred:
                if decision_reason == "exploration":
                    method_info['Status'] = f"🎲 Random exploration (ε={q_agent.epsilon:.3f})"
                elif decision_reason == "q_value_improvement":
                    method_info['Status'] = f"🔄 Q-value improvement (Δ>{q_agent.q_value_margin})"
                else:
                    method_info['Status'] = f"🔄 {decision_reason}"
            else:
                if decision_reason == "hysteresis_prevented":
                    current_q = q_values.get(auv_dict_info['current_ap'], 0.0)
                    best_q = max(q_values.values()) if q_values else 0.0
                    method_info['Status'] = f"⏸️  Q-diff {abs(best_q - current_q):.3f} < margin {q_agent.q_value_margin}"
                elif decision_reason == "already_best":
                    method_info['Status'] = "✅ Already at best AP"
                elif decision_reason == "exploration":
                    method_info['Status'] = f"🎲 Random exploration chose current AP"
                else:
                    method_info['Status'] = f"✅ {decision_reason}"
            
            # Print standardized summary
            print_auv_summary(_auv.name, auv_dict_info, method_info)
        
        # Decay exploration
        q_agent.decay_epsilon()
        
        # 3D plot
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
        
        # Build connections
        connections = []
        print(f"\n  📊 Building plot connections for t={t}:")
        print(f"     AUV AP Mapping: {auv_ap_mapping}")
        for auv_name in auv_positions:
            current_ap = auv_ap_mapping.get(auv_name, 'rov_ap1')
            connections.append((auv_name, current_ap))
            print(f"     {auv_name} → {current_ap}")
        connections.append(('rov_ap1', 'usv_mc'))
        connections.append(('rov_ap2', 'usv_mc'))
        
        plot_network_3d(usv_pos, rov_positions_plot, auv_positions, connections, t, mode, handovers_this_step)
        
        # Print statistics every few steps
        if t % 2 == 0:
            q_agent.print_statistics()

    net.stopMobility(time=duration+1)
    time.sleep(5)

    # Save model
    q_agent.save_model(model_file)
    
    # Final statistics
    print("\n" + "="*60)
    print("SIMULATION COMPLETE - FINAL STATISTICS")
    print("="*60)
    q_agent.print_statistics()
    
    # Save metrics to Results/logs/{project_name}/ directory
    serializable_dict = convert_to_json_serializable(main_dict)
    
    try:
        from shared_result_paths import get_logs_directory, fix_file_ownership
        result_dir = get_logs_directory(file_path=__file__)
        fix_file_ownership(result_dir)
        
        if mode == '1auv':
            metrics_file = f"{result_dir}/Metrics_QLearning_Improved_1AUV.json"
            mode_str = "1 AUV"
        elif mode == '3auv':
            metrics_file = f"{result_dir}/Metrics_QLearning_Improved_3AUV.json"
            mode_str = "3 AUVs"
        else:
            metrics_file = f"{result_dir}/Metrics_QLearning_Improved.json"
            mode_str = "10 AUVs"
    except ImportError:
        # Fallback to current directory if shared_result_paths not available
        if mode == '1auv':
            metrics_file = "Metrics_QLearning_Improved_1AUV.json"
            mode_str = "1 AUV"
        elif mode == '3auv':
            metrics_file = "Metrics_QLearning_Improved_3AUV.json"
            mode_str = "3 AUVs"
        else:
            metrics_file = "Metrics_QLearning_Improved.json"
            mode_str = "10 AUVs"
    
    # Standardize metrics before saving
    try:
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        from shared_metrics_structure import standardize_metrics_for_saving
        main_dict = standardize_metrics_for_saving(main_dict)
    except ImportError:
        pass  # Continue without standardization if module not available
    
    serializable_dict = convert_to_json_serializable(main_dict)
    with open(metrics_file, "w") as json_file:
        json.dump(serializable_dict, json_file, indent=4)
    
    print(f"\n✅ Metrics saved to {metrics_file}")
    print("✅ Model saved to qlearning_improved_model.pkl")
    print(f"✅ IMPROVED Q-LEARNING ({mode_str}) complete!\n")
    
    CLI(net)
    net.stop()
    return 0

if __name__ == '__main__':
    exit_code = main()
    sys.exit(exit_code)
