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
from linucb_handover import LinUCBHandover

# Import shared modules at module level
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

try:
    from shared_print_format import print_time_step_header, print_processing_auv, print_auv_summary, print_handover_notification
except ImportError:
    # Fallback if shared module not available
    def print_time_step_header(t):
        print(f"\n{'='*60}")
        print(f"TIME STEP {t}")
        print(f"{'='*60}")
    def print_processing_auv(auv_name):
        print(f"\n  Processing {auv_name}...")
    def print_handover_notification(auv_name, from_ap, to_ap, method_name="HANDOVER"):
        print(f"🔄 {method_name}: {auv_name} switching from {from_ap} to {to_ap}")
    def print_auv_summary(auv_name, auv_dict_info, method_specific_info=None):
        print(f"\n{'='*60}")
        print(f"AUV: {auv_name}")
        print(f"{'='*60}")
        print(f"Current AP: {auv_dict_info.get('current_ap', 'N/A')}")
        print(f"Decision: {auv_dict_info.get('handover_decision', 'N/A')}")
        if method_specific_info:
            for key, value in method_specific_info.items():
                print(f"{key}: {value}")

try:
    from shared_metrics_structure import initialize_optimal_ap_assignment
except ImportError:
    # Fallback if shared module not available
    def initialize_optimal_ap_assignment(AUVs, init_positions, rov_positions):
        # Fallback: use hardcoded assignment
        auv_ap_mapping = {}
        for i, _auv in enumerate(AUVs):
            if i < 5:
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
    rov_ap3.setIP('10.0.0.3/24', intf='rov_ap3-wlan1')
    rov_ap4.setIP('10.0.0.4/24', intf='rov_ap4-wlan1')

    # Links from AUVs to APs (connect all AUVs to all APs)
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
    print(f"    🔄 LinUCB HANDOVER: {auv.name} switching from {from_ap} to {to_ap}")
    
    # Disconnect from current AP first
    try:
        auv.cmd(f'iwconfig {auv.name}-wlan0 essid off')
        time.sleep(0.5)
    except:
        pass
    
    # Connect to new AP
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
    else:
        print(f"    ⚠️  Handover verification: Could not detect ESSID")

def retrieve_info_linucb(SDNmm, _auv, ROVs, rov_positions, auv_position, 
                        linucb_controller, auv_ap_mapping, t):
    """
    Retrieve network info and make LinUCB-based handover decision
    
    Args:
        SDNmm: SDN metrics measurement object
        _auv: AUV station node
        ROVs: List of ROV access points
        rov_positions: Dictionary of ROV positions
        auv_position: Current AUV position
        linucb_controller: LinUCB controller
        auv_ap_mapping: Dictionary tracking current AP for each AUV
        t: Current time step
        
    Returns:
        tuple: (auv_dict_info, should_handover, target_ap, ucb_values)
    """
    _iwconfig = _auv.cmd('iwconfig')
    server_essid = SDNmm.extract_ESSID(_iwconfig)
    
    # Determine current AP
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
            'distance_to_rov_ap3': calculate_distance_3d(auv_position, rov_positions.get('rov_ap3', '0,0,0')),
            'distance_to_rov_ap4': calculate_distance_3d(auv_position, rov_positions.get('rov_ap4', '0,0,0')),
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
            base_metrics['distance_to_current_ap'] = base_metrics['distance_to_rov_ap3']
        elif current_ap_name == 'rov_ap4':
            base_metrics['distance_to_current_ap'] = base_metrics['distance_to_rov_ap4']
    
    # Get distance to current AP for throughput and packet loss calculation
    # NOTE: calculate_distance_3d returns distance in METERS (since positions are in meters)
    # Convert to kilometers for functions that expect km
    distance_to_current_ap_m = base_metrics.get('distance_to_current_ap', 0.0)
    distance_to_current_ap_km = distance_to_current_ap_m / 1000.0  # Convert meters to kilometers
    
    # CRITICAL FIX: Find the BEST alternative AP by evaluating UCB for ALL alternatives
    # This ensures we compare with the AP that has the best conditions, not just closest
    distances_to_rovs = {
        'rov_ap1': base_metrics.get('distance_to_rov_ap1', float('inf')),
        'rov_ap2': base_metrics.get('distance_to_rov_ap2', float('inf')),
        'rov_ap3': base_metrics.get('distance_to_rov_ap3', float('inf')),
        'rov_ap4': base_metrics.get('distance_to_rov_ap4', float('inf'))
    }
    # Remove current AP from consideration
    if current_ap_name in distances_to_rovs:
        del distances_to_rovs[current_ap_name]
    
    # First, collect metrics for current AP (needed for context extraction)
    # We'll use closest AP as initial alternative for metrics collection
    if distances_to_rovs:
        closest_alternative = min(distances_to_rovs, key=distances_to_rovs.get)
        rov_index_map = {'rov_ap1': 0, 'rov_ap2': 1, 'rov_ap3': 2, 'rov_ap4': 3}
        alternative_rov = ROVs[rov_index_map.get(closest_alternative, 0)]
    else:
        # Fallback (shouldn't happen if there's more than one ROV)
        closest_alternative = 'rov_ap1' if current_ap_name != 'rov_ap1' else 'rov_ap2'
        rov_index_map = {'rov_ap1': 0, 'rov_ap2': 1, 'rov_ap3': 2, 'rov_ap4': 3}
        alternative_rov = ROVs[rov_index_map.get(closest_alternative, 0)]
    
    # Collect metrics (pass distance for theoretical throughput and packet loss calculation)
    # Now we use the correct alternative_rov (closest alternative)
    sdn_metrics = SDNmm.collect_and_log_metrics(_auv, current_rov, alternative_rov, time=t, duration=2, distance_km=distance_to_current_ap_km)
    
    # Merge base metrics with SDN metrics
    if merge_metrics:
        current_metrics = merge_metrics(base_metrics, sdn_metrics)
    else:
        current_metrics = base_metrics.copy()
        current_metrics.update(sdn_metrics)
    
    # Print comparison info now that we have current_metrics
    # Convert distances to km for display (distances are stored in meters)
    current_dist_km = current_metrics.get('distance_to_current_ap', 0.0) / 1000.0
    
    # Evaluate UCB for ALL alternative APs to find the best one
    # CRITICAL: Calculate theoretical metrics for each alternative AP
    # (since we can't measure them - AUV is only connected to current AP)
    alternative_ucbs = {}
    for alt_ap in ['rov_ap1', 'rov_ap2', 'rov_ap3', 'rov_ap4']:
        if alt_ap != current_ap_name and alt_ap in distances_to_rovs:
            # Calculate theoretical metrics for this alternative AP based on distance
            alt_distance_km = distances_to_rovs[alt_ap] / 1000.0  # Convert meters to km
            alt_rov_position = rov_positions.get(alt_ap, '0,0,0')
            
            # Calculate theoretical metrics for alternative AP
            tx_power_dbm = 180.0
            frequency_hz = 20000
            received_signal_dbm, _, _ = SDNmm.calculate_received_signal_strength(
                tx_power_dbm, frequency_hz, alt_distance_km
            )
            noise_floor_dbm = -90.0
            snr_db = received_signal_dbm - noise_floor_dbm
            theoretical_packet_loss = SDNmm.measure_packet_loss(
                None, None, count=5, snr_db=snr_db, distance_km=alt_distance_km,
                tx_power_dbm=tx_power_dbm, frequency_hz=frequency_hz
            )
            # calculate_theoretical_throughput returns a single float, not a tuple
            theoretical_throughput = SDNmm.calculate_theoretical_throughput(
                tx_power_dbm, frequency_hz, alt_distance_km,
                packet_loss_percent=theoretical_packet_loss if isinstance(theoretical_packet_loss, (int, float)) else 0
            )
            # Estimate latency (speed of sound in water ~1500 m/s)
            speed_of_sound_mps = 1500.0
            distance_m = alt_distance_km * 1000.0
            theoretical_latency = (distance_m / speed_of_sound_mps) * 1000.0  # ms
            theoretical_jitter = theoretical_latency * 0.15
            
            # Create theoretical metrics dict for alternative AP
            alt_theoretical_metrics = {
                'Signal_Level': f"{received_signal_dbm:.1f} dBm",
                'Throughput': theoretical_throughput,
                'Latency': theoretical_latency,
                'Packet_Loss': theoretical_packet_loss if isinstance(theoretical_packet_loss, (int, float)) else 0.0,
                'Jitter': theoretical_jitter,
                'Link_Quality': min(70, max(0, int((received_signal_dbm + 100) * 0.7)))
            }
            
            # Extract context using theoretical metrics for alternative AP
            alt_context = linucb_controller.extract_context(
                current_metrics, current_ap_name, alt_ap, auv_position, rov_positions,
                alternative_metrics=alt_theoretical_metrics
            )
            # Compute UCB for handover to this alternative (with distance penalty)
            alt_distance_km_for_penalty = alt_distance_km
            # Don't show verbose here - we'll show it for the selected alternative after it's chosen
            ucb_alt, _, _ = linucb_controller.compute_ucb(alt_context, 1, distance_penalty=alt_distance_km_for_penalty, verbose=False)
            alternative_ucbs[alt_ap] = ucb_alt
    
    # Choose alternative: Prioritize CLOSEST AP (distance-based), not just highest theoretical UCB
    # This ensures we consider the physically closest AP even if model hasn't learned it's better
    if distances_to_rovs:
        # Find closest alternative AP by distance
        closest_alt_ap = min(distances_to_rovs, key=distances_to_rovs.get)
        closest_alt_distance = distances_to_rovs[closest_alt_ap]
        
        # Also find alternative with highest theoretical UCB
        if alternative_ucbs:
            best_ucb_alt_ap = max(alternative_ucbs, key=alternative_ucbs.get)
            best_ucb_value = alternative_ucbs[best_ucb_alt_ap]
        else:
            best_ucb_alt_ap = closest_alt_ap
            best_ucb_value = 0.0
        
        # Choose closest if it's significantly closer, otherwise choose best UCB
        current_distance_m = base_metrics.get('distance_to_current_ap', float('inf'))
        distance_advantage = current_distance_m - closest_alt_distance
        
        # If closest is significantly closer (>100m advantage), prefer it
        if distance_advantage > 100.0:
            alternative_ap_name = closest_alt_ap
            best_ucb = alternative_ucbs.get(closest_alt_ap, 0.0)
            print(f"    📍 Choosing closest alternative: {alternative_ap_name} ({closest_alt_distance:.1f} m, {distance_advantage:.1f} m closer)")
        else:
            # Use best theoretical UCB
            alternative_ap_name = best_ucb_alt_ap
            best_ucb = best_ucb_value
            print(f"    📊 Choosing best theoretical UCB: {alternative_ap_name} (UCB: {best_ucb:.3f})")
        
        rov_index_map = {'rov_ap1': 0, 'rov_ap2': 1, 'rov_ap3': 2, 'rov_ap4': 3}
        alternative_rov = ROVs[rov_index_map.get(alternative_ap_name, 0)]
        
        # Show verbose UCB calculation for the selected alternative
        print(f"    📐 Computing theoretical UCB for Handover to {alternative_ap_name}:")
        # Get the theoretical metrics that were already calculated in the loop
        alt_distance_km_selected = distances_to_rovs[alternative_ap_name] / 1000.0
        # Re-extract context with theoretical metrics for verbose display
        tx_power_dbm = 180.0
        frequency_hz = 20000
        received_signal_dbm, _, _ = SDNmm.calculate_received_signal_strength(
            tx_power_dbm, frequency_hz, alt_distance_km_selected
        )
        noise_floor_dbm = -90.0
        snr_db = received_signal_dbm - noise_floor_dbm
        theoretical_packet_loss = SDNmm.measure_packet_loss(
            None, None, count=5, snr_db=snr_db, distance_km=alt_distance_km_selected,
            tx_power_dbm=tx_power_dbm, frequency_hz=frequency_hz
        )
        theoretical_throughput = SDNmm.calculate_theoretical_throughput(
            tx_power_dbm, frequency_hz, alt_distance_km_selected,
            packet_loss_percent=theoretical_packet_loss if isinstance(theoretical_packet_loss, (int, float)) else 0
        )
        speed_of_sound_mps = 1500.0
        distance_m_selected = alt_distance_km_selected * 1000.0
        theoretical_latency = (distance_m_selected / speed_of_sound_mps) * 1000.0
        theoretical_jitter = theoretical_latency * 0.15
        
        alt_theoretical_metrics_selected = {
            'Signal_Level': f"{received_signal_dbm:.1f} dBm",
            'Throughput': theoretical_throughput,
            'Latency': theoretical_latency,
            'Packet_Loss': theoretical_packet_loss if isinstance(theoretical_packet_loss, (int, float)) else 0.0,
            'Jitter': theoretical_jitter,
            'Link_Quality': min(70, max(0, int((received_signal_dbm + 100) * 0.7)))
        }
        
        alt_context_selected = linucb_controller.extract_context(
            current_metrics, current_ap_name, alternative_ap_name, auv_position, rov_positions,
            alternative_metrics=alt_theoretical_metrics_selected
        )
        best_ucb_verbose, _, _ = linucb_controller.compute_ucb(alt_context_selected, 1, distance_penalty=alt_distance_km_selected, verbose=True)
    else:
        # Fallback to closest
        alternative_ap_name = closest_alternative
        best_ucb = 0.0
    
    alternative_dist_km = distances_to_rovs.get(alternative_ap_name, 0.0) / 1000.0
    
    # STEP 1: Check if theoretical metrics suggest handover
    # Calculate UCB for staying (using actual current metrics)
    current_context = linucb_controller.extract_context(
        current_metrics, current_ap_name, alternative_ap_name, auv_position, rov_positions
    )
    # Apply distance penalty to prevent UCB from increasing when distance increases
    current_distance_km = base_metrics.get('distance_to_current_ap', float('inf')) / 1000.0
    print(f"    📐 Computing theoretical UCB for Stay:")
    ucb_stay_theoretical, exp_stay_theoretical, conf_stay_theoretical = linucb_controller.compute_ucb(current_context, 0, distance_penalty=current_distance_km, verbose=True)
    ucb_handover_theoretical = best_ucb
    theoretical_ucb_diff = ucb_handover_theoretical - ucb_stay_theoretical
    
    print(f"    🔍 LinUCB: Theoretical comparison - {current_ap_name} (UCB: {ucb_stay_theoretical:.3f}) vs {alternative_ap_name} (UCB: {best_ucb:.3f}, diff: {theoretical_ucb_diff:.3f})")
    
    # STEP 2: Probe ONLY when alternative is closer (distance-based trigger)
    # This ensures we measure actual conditions when a closer AP is available
    # Do NOT probe every step - only when alternative is actually closer
    current_distance_m = base_metrics.get('distance_to_current_ap', float('inf'))
    alternative_distance_m = distances_to_rovs.get(alternative_ap_name, float('inf'))
    alternative_distance_km = alternative_distance_m / 1000.0  # Convert to km for use in probing and UCB calculation
    alternative_is_closer = alternative_distance_m < current_distance_m
    
    # Only probe if alternative is closer (not every step, only when closer)
    should_probe = alternative_is_closer
    
    alternative_actual_metrics = None
    
    if should_probe:
        distance_advantage = current_distance_m - alternative_distance_m
        print(f"    🔬 PROBING: {alternative_ap_name} is closer ({alternative_distance_m:.1f} m < {current_distance_m:.1f} m, {distance_advantage:.1f} m advantage), measuring actual conditions...")
        
        # Save current connection state
        current_essid = server_essid
        
        # Probe alternative ROV: Temporarily connect and measure
        try:
            # Temporarily connect to alternative ROV
            if alternative_ap_name == 'rov_ap1':
                _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov1')
            elif alternative_ap_name == 'rov_ap2':
                _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov2')
            elif alternative_ap_name == 'rov_ap3':
                _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov3')
            elif alternative_ap_name == 'rov_ap4':
                _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov4')
            
            time.sleep(2)  # Wait for connection to stabilize
            
            # Measure actual metrics from alternative ROV
            alternative_actual_metrics_raw = SDNmm.collect_and_log_metrics(
                _auv, alternative_rov, current_rov, time=t, duration=1, distance_km=alternative_distance_km
            )
            
            # Convert to dict format if needed
            if isinstance(alternative_actual_metrics_raw, dict):
                alternative_actual_metrics = alternative_actual_metrics_raw
            else:
                alternative_actual_metrics = alternative_actual_metrics_raw if alternative_actual_metrics_raw else {}
            
            print(f"    ✓ Probed {alternative_ap_name}: Signal={alternative_actual_metrics.get('Signal_Level', 'N/A')}, Throughput={alternative_actual_metrics.get('Throughput', 'N/A')}, Latency={alternative_actual_metrics.get('Latency', 'N/A')}")
            
        except Exception as e:
            print(f"    ⚠️  Probing {alternative_ap_name} failed: {e}, using theoretical metrics")
            alternative_actual_metrics = None
        finally:
            # Restore connection to current ROV
            try:
                if current_essid == 'rov1':
                    _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov1')
                elif current_essid == 'rov2':
                    _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov2')
                elif current_essid == 'rov3':
                    _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov3')
                elif current_essid == 'rov4':
                    _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov4')
                time.sleep(1)  # Wait for reconnection
            except:
                pass
    
    # STEP 3: Make decision using actual metrics if available, otherwise theoretical
    if alternative_actual_metrics:
        # Use actual measured metrics from alternative ROV
        print(f"    📊 COMPARING ACTUAL METRICS:")
        print(f"       Current ({current_ap_name}): Signal={current_metrics.get('Signal_Level', 'N/A')}, Throughput={current_metrics.get('Throughput', 'N/A')}, Latency={current_metrics.get('Latency', 'N/A')}")
        print(f"       Alternative ({alternative_ap_name}): Signal={alternative_actual_metrics.get('Signal_Level', 'N/A')}, Throughput={alternative_actual_metrics.get('Throughput', 'N/A')}, Latency={alternative_actual_metrics.get('Latency', 'N/A')}")
        
        # CRITICAL: Use the SAME context for both actions to ensure fair comparison
        # The context should represent the current state with both current and alternative metrics
        # This ensures that when distances are similar, the context features are similar
        # Extract context using actual alternative metrics (this context includes both distances)
        comparison_context = linucb_controller.extract_context(
            current_metrics, current_ap_name, alternative_ap_name, auv_position, rov_positions,
            alternative_metrics=alternative_actual_metrics
        )
        
        # Compute UCB for both actions using the SAME context
        # This ensures fair comparison - same formula, same context, only different learned parameters
        print(f"    📐 Computing UCB for both actions using SAME context:")
        ucb_stay_actual, exp_stay_actual, conf_stay_actual = linucb_controller.compute_ucb(comparison_context, 0, distance_penalty=current_distance_km, verbose=True)
        ucb_handover_actual, exp_handover_actual, conf_handover_actual = linucb_controller.compute_ucb(comparison_context, 1, distance_penalty=alternative_distance_km, verbose=True)
        
        actual_ucb_diff = ucb_handover_actual - ucb_stay_actual
        
        # Check if distances are similar - when they are, expected rewards should be similar too
        distance_diff_pct = abs(current_distance_km - alternative_distance_km) / max(current_distance_km, alternative_distance_km, 0.001) * 100
        if distance_diff_pct < 10.0 and abs(exp_stay_actual - exp_handover_actual) > 3.0:
            print(f"    ⚠️  WARNING: Distances are similar ({distance_diff_pct:.1f}% diff), but Expected rewards differ significantly:")
            print(f"       Expected(Stay)={exp_stay_actual:.3f} vs Expected(Handover)={exp_handover_actual:.3f}")
            print(f"       This indicates model bias - the model has learned to favor 'stay' regardless of conditions.")
            print(f"       Consider resetting the model (rm linucb_model.pkl) to retrain with proper distance-based rewards.")
        
        print(f"    📊 ACTUAL UCB: Stay={ucb_stay_theoretical:.3f} (Expected={exp_stay_actual:.3f}, Conf={conf_stay_actual:.3f}), Handover={ucb_handover_actual:.3f} (Expected={exp_handover_actual:.3f}, Conf={conf_handover_actual:.3f}), Diff={actual_ucb_diff:.3f}")
        
        # CRITICAL: If metrics are similar but UCB is very different, it's due to model bias
        # Compare actual metric values to verify they're similar
        current_throughput = float(str(current_metrics.get('Throughput', 0)).replace(' kbps', '').replace(' Mbps', '')) if isinstance(current_metrics.get('Throughput'), str) else float(current_metrics.get('Throughput', 0))
        alt_throughput = float(str(alternative_actual_metrics.get('Throughput', 0)).replace(' kbps', '').replace(' Mbps', '')) if isinstance(alternative_actual_metrics.get('Throughput'), str) else float(alternative_actual_metrics.get('Throughput', 0))
        throughput_diff_pct = abs(current_throughput - alt_throughput) / max(current_throughput, alt_throughput, 0.001) * 100
        
        if throughput_diff_pct < 5.0 and abs(actual_ucb_diff) > 3.0:
            print(f"    ⚠️  WARNING: Metrics are very similar (throughput diff: {throughput_diff_pct:.1f}%), but UCB diff is large ({actual_ucb_diff:.3f})")
            print(f"       This indicates model bias: Expected(Handover)={exp_handover_actual:.3f} vs Expected(Stay)={exp_stay_actual:.3f}")
            print(f"       The model hasn't learned that handover can be beneficial. Consider resetting the model.")
        
        # Use actual UCB values for decision
        ucb_values_for_decision = {
            'ucb_stay': ucb_stay_actual,
            'ucb_handover': ucb_handover_actual,
            'ucb_difference': actual_ucb_diff
        }
        
        # Make decision based on actual metrics
        # CRITICAL: If metrics are similar and alternative is closer, use distance-based override
        # This prevents model bias from blocking handovers when conditions are actually better
        try:
            current_throughput_val = current_metrics.get('Throughput', 0)
            alt_throughput_val = alternative_actual_metrics.get('Throughput', 0)
            if isinstance(current_throughput_val, str):
                current_throughput = float(str(current_throughput_val).replace(' kbps', '').replace(' Mbps', '').strip())
            else:
                current_throughput = float(current_throughput_val)
            if isinstance(alt_throughput_val, str):
                alt_throughput = float(str(alt_throughput_val).replace(' kbps', '').replace(' Mbps', '').strip())
            else:
                alt_throughput = float(alt_throughput_val)
            
            throughput_diff_pct = abs(current_throughput - alt_throughput) / max(current_throughput, alt_throughput, 0.001) * 100
            metrics_are_similar = throughput_diff_pct < 5.0
        except:
            metrics_are_similar = False
        
        effective_hysteresis = linucb_controller.hysteresis_margin
        in_cooldown = False
        if _auv.name and t is not None:
            last_handover = linucb_controller.last_handover_time.get(_auv.name, -999)
            if t - last_handover < linucb_controller.handover_cooldown:
                in_cooldown = True
        
        # CRITICAL: Force exploration to break the vicious cycle
        # Problem: If b[1] is always zero, handovers never happen, so b[1] never gets updated
        # Solution: Force handover when alternative is closer AND handover hasn't been tried recently
        force_exploration = False
        if _auv.name and t is not None:
            last_handover_action = linucb_controller.last_handover_action_time.get(_auv.name, -999)
            steps_since_handover_action = t - last_handover_action
            # Force exploration if: alternative is closer AND handover hasn't been tried in 5+ steps
            if alternative_is_closer and steps_since_handover_action >= 5:
                force_exploration = True
                print(f"    🔬 FORCED EXPLORATION: Alternative {alternative_ap_name} is closer and handover hasn't been tried in {steps_since_handover_action} steps")
                print(f"       This breaks the cycle: b[1] will be updated so model can learn handover value")
        
        # Decision logic:
        # 1. Force exploration if needed (breaks the b[1]=zero cycle)
        # 2. If metrics are similar AND alternative is closer, use distance-based override
        # 3. Otherwise, use normal UCB-based decision
        if force_exploration:
            # Force handover to allow model to learn
            should_handover = not in_cooldown
            if should_handover:
                print(f"    ✅ FORCED HANDOVER: Breaking exploration cycle, allowing model to learn handover value")
        elif metrics_are_similar and alternative_is_closer:
            # When metrics are similar and alternative is closer, use a more lenient threshold
            # This overrides model bias when conditions are actually equivalent or better
            distance_based_threshold = 0.0  # If closer and metrics similar, handover
            should_handover = (actual_ucb_diff > distance_based_threshold) and not in_cooldown
            if should_handover:
                print(f"    ✅ DISTANCE-BASED OVERRIDE: Metrics similar and {alternative_ap_name} is closer, overriding model bias")
        else:
            # Normal UCB-based decision
            should_handover = (actual_ucb_diff > effective_hysteresis) and not in_cooldown
        
        target_ap = alternative_ap_name if should_handover else current_ap_name
        action = 1 if should_handover else 0
        
        # Create full ucb_values dict for compatibility
        ucb_values = {
            'ucb_stay': ucb_stay_actual,
            'ucb_handover': ucb_handover_actual,
            'expected_stay': exp_stay_actual,
            'expected_handover': exp_handover_actual,
            'confidence_stay': conf_stay_actual,
            'confidence_handover': conf_handover_actual,
            'ucb_difference': actual_ucb_diff,
            'hysteresis_margin': linucb_controller.hysteresis_margin,
            'effective_hysteresis': effective_hysteresis,
            'in_cooldown': in_cooldown,
            'decision_reason': f"Based on ACTUAL measurements (diff: {actual_ucb_diff:.3f})" if should_handover else f"Stay: actual diff {actual_ucb_diff:.3f} <= threshold {effective_hysteresis:.3f}"
        }
        context = comparison_context
    else:
        # Use theoretical metrics (original behavior)
        should_handover, target_ap, context, action, ucb_values = \
            linucb_controller.decide_handover(
                current_metrics,
                current_ap_name,
                alternative_ap_name,
                auv_position,
                rov_positions,
                auv_name=_auv.name,
                current_time=t
            )
    
    # Calculate reward with distance information to help model learn
    # Convert distances from meters to kilometers for reward calculation
    distance_to_current = current_metrics.get('distance_to_current_ap', None)
    if distance_to_current is not None:
        distance_to_current = distance_to_current / 1000.0  # Convert meters to km
    # Use the alternative_ap_name we already determined above
    distance_to_alternative = distances_to_rovs.get(alternative_ap_name, None) if distances_to_rovs else None
    if distance_to_alternative is not None:
        distance_to_alternative = distance_to_alternative / 1000.0  # Convert meters to km
    reward = linucb_controller.calculate_reward(current_metrics, 
                                                distance_to_current_ap=distance_to_current,
                                                distance_to_alternative_ap=distance_to_alternative)
    
    # Update LinUCB model
    linucb_controller.update(context, action, reward, auv_name=_auv.name, current_time=t)
    
    # Store decision info
    linucb_controller.decision_history.append({
        'time': t,
        'auv': _auv.name,
        'action': action,
        'reward': reward
    })
    
    if should_handover:
        linucb_controller.handover_history.append({
            'time': t,
            'auv': _auv.name,
            'from_ap': current_ap_name,
            'to_ap': target_ap
        })
    
    # Store info in metrics (method-specific fields)
    current_metrics['linucb_action'] = action
    current_metrics['linucb_action_name'] = linucb_controller.action_names[action]
    current_metrics['linucb_reward'] = reward
    current_metrics['ucb_stay'] = ucb_values['ucb_stay']
    current_metrics['ucb_handover'] = ucb_values['ucb_handover']
    current_metrics['expected_stay'] = ucb_values['expected_stay']
    current_metrics['expected_handover'] = ucb_values['expected_handover']
    current_metrics['ucb_difference'] = ucb_values.get('ucb_difference', 0.0)  # Store the actual difference
    current_metrics['hysteresis_margin'] = ucb_values.get('hysteresis_margin', 2.0)
    current_metrics['effective_hysteresis'] = ucb_values.get('effective_hysteresis', 2.0)
    current_metrics['in_cooldown'] = ucb_values.get('in_cooldown', False)
    current_metrics['target_ap'] = target_ap
    
    # Update standardized handover fields
    current_metrics['handover_decision'] = target_ap
    current_metrics['decision_reason'] = f'LinUCB: UCB_diff={ucb_values.get("ucb_difference", 0):.3f}'
    current_metrics['handover_occurred'] = should_handover
    current_metrics['time'] = t
    current_metrics['node'] = _auv.name
    
    return current_metrics, should_handover, target_ap, ucb_values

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
    ax.set_title(f'LinUCB SDN Network Topology at t={t}\n(* = Handover performed)', 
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
        # Fallback: use Results/images/{project_name}/ directory
        script_dir = os.path.dirname(os.path.abspath(__file__))
        # Get project name from the directory containing this file
        project_name = os.path.basename(script_dir)  # Should be 'CCN_Project_LinUCB'
        # Get workspace root (one level up from script_dir, which is the project directory)
        workspace_root = os.path.dirname(script_dir)  # Should be /home/mohammad/SharedF
        vis_dir = os.path.join(workspace_root, 'Results', 'images', project_name)
        os.makedirs(vis_dir, exist_ok=True)
    plt.savefig(f'{vis_dir}/network_3d_linucb_t{t}.png', dpi=200, bbox_inches='tight')
    plt.close()

if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='LinUCB Network Simulation')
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
    
    # Initialize LinUCB Controller with ping-pong prevention
    print("\n" + "="*60)
    print("INITIALIZING LinUCB HANDOVER CONTROLLER")
    print("With Ping-Pong Prevention:")
    print("  - Hysteresis Margin: 2.0 (UCB difference required)")
    print("  - Handover Cooldown: 2 time steps")
    print("="*60)
    # Initialize LinUCB controller with parameters from config.json
    try:
        from shared_config_loader import get_linucb_config, load_config
        config = load_config()
        linucb_config = get_linucb_config(config)
        linucb_controller = LinUCBHandover(
            alpha=linucb_config.get('alpha', 1.0),
            context_dim=linucb_config.get('context_dim', 10),
            hysteresis_margin=linucb_config.get('hysteresis_margin', 0.3),
            handover_cooldown=linucb_config.get('handover_cooldown', 0),
            exploration_boost_threshold=linucb_config.get('exploration_boost_threshold', 10)
        )
        print(f"✓ Loaded LinUCB parameters from config.json:")
        print(f"   alpha={linucb_config.get('alpha', 1.0)}, "
              f"hysteresis_margin={linucb_config.get('hysteresis_margin', 0.3)}, "
              f"handover_cooldown={linucb_config.get('handover_cooldown', 0)}")
    except Exception as e:
        print(f"⚠️  Warning: Could not load LinUCB config: {e}, using defaults")
        linucb_controller = LinUCBHandover(
            alpha=1.0,
            context_dim=10,
            hysteresis_margin=0.3,
            handover_cooldown=0
        )
    
    # Define model file path for both loading and saving
    # Save results to Results/logs/{project_name}/ directory
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    
    try:
        from shared_result_paths import get_logs_directory, fix_file_ownership
        result_dir = get_logs_directory(file_path=__file__)
        fix_file_ownership(result_dir)
    except ImportError:
        # Fallback to old path if shared_result_paths not available
        result_dir = '/home/mohammad/shared-folder/Data/Result/LinUCB'
        os.makedirs(result_dir, exist_ok=True)
    
    model_file = os.path.join(result_dir, 'linucb_model.pkl')
    
    # Try to load existing model from centralized location first
    if linucb_controller.load_model(model_file):
        print(f"✓ Loaded existing LinUCB model from {model_file}")
    else:
        # Fallback to local file
        local_model_file = 'linucb_model.pkl'
        if linucb_controller.load_model(local_model_file):
            print(f"✓ Loaded existing LinUCB model from local {local_model_file}")
        else:
            print("✓ Starting with new LinUCB model")
    
    # ROV positions dictionary
    rov_positions = {
        'rov_ap1': positions["rov_position"]["rov_ap1"],
        'rov_ap2': positions["rov_position"]["rov_ap2"],
        'rov_ap3': positions["rov_position"].get("rov_ap3", "10,50,5"),
        'rov_ap4': positions["rov_position"].get("rov_ap4", "50,10,6")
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
    # We need to check actual connections and handover to optimal APs
    print("\n" + "="*60)
    print("APPLYING OPTIMAL INITIAL AP ASSIGNMENT")
    print("="*60)
    
    # Wait a bit for network to stabilize
    time.sleep(3)
    
    # Check actual connections and perform handovers if needed
    handovers_performed = 0
    for _auv in AUVs:
        optimal_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
        
        # Check actual current connection via ESSID (use same method as retrieve_info_linucb)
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
    
    time.sleep(3)  # Reduced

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
        elif optimal_ap == 'rov_ap2':
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
            time.sleep(0.3)
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov2')
        elif optimal_ap == 'rov_ap3':
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
            time.sleep(0.3)
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov3')
        elif optimal_ap == 'rov_ap4':
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
            time.sleep(0.3)
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov4')
        else:
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov1')  # Default fallback
        time.sleep(0.5)
    
    time.sleep(3)  # Wait for all handovers to complete
    print("="*60 + "\n")
    
    print("\n" + "="*60)
    print("STARTING LinUCB BASED HANDOVER SIMULATION")
    print("="*60 + "\n")
    
    # Final verification of connections before simulation starts
    # NOTE: This runs AFTER startMobility, so Mininet-WiFi may have auto-associated AUVs
    print("🔍 Final connection verification before simulation...")
    verification_issues = []
    for _auv in AUVs:
        optimal_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
        try:
            _iwconfig = _auv.cmd('iwconfig')
            # Try multiple methods to detect ESSID
            server_essid = SDNmm.extract_ESSID(_iwconfig)
            
            # If extract_ESSID fails, try regex directly
            if not server_essid or server_essid == '':
                essid_match = re.search(r'ESSID:"([^"]+)"', _iwconfig)
                if essid_match:
                    server_essid = essid_match.group(1)
                else:
                    # Try without quotes
                    essid_match = re.search(r'ESSID:(\S+)', _iwconfig)
                    if essid_match:
                        server_essid = essid_match.group(1).strip()
            
            if server_essid == 'rov1' or 'rov1' in str(server_essid):
                actual_ap = 'rov_ap1'
            elif server_essid == 'rov2' or 'rov2' in str(server_essid):
                actual_ap = 'rov_ap2'
            elif server_essid == 'rov3' or 'rov3' in str(server_essid):
                actual_ap = 'rov_ap3'
            elif server_essid == 'rov4' or 'rov4' in str(server_essid):
                actual_ap = 'rov_ap4'
            else:
                # If we still can't detect, try to infer from iwconfig output
                if 'rov1' in _iwconfig.lower() or 'rov_ap1' in _iwconfig.lower():
                    actual_ap = 'rov_ap1'
                elif 'rov2' in _iwconfig.lower() or 'rov_ap2' in _iwconfig.lower():
                    actual_ap = 'rov_ap2'
                elif 'rov3' in _iwconfig.lower() or 'rov_ap3' in _iwconfig.lower():
                    actual_ap = 'rov_ap3'
                elif 'rov4' in _iwconfig.lower() or 'rov_ap4' in _iwconfig.lower():
                    actual_ap = 'rov_ap4'
                else:
                    # Last resort: check which AP is closer based on position
                    auv_pos_str = init_pos.get(_auv.name, '0,0,0')
                    distances = {
                        'rov_ap1': calculate_distance_3d(auv_pos_str, rov_positions.get('rov_ap1', '0,0,0')),
                        'rov_ap2': calculate_distance_3d(auv_pos_str, rov_positions.get('rov_ap2', '0,0,0')),
                        'rov_ap3': calculate_distance_3d(auv_pos_str, rov_positions.get('rov_ap3', '0,0,0')),
                        'rov_ap4': calculate_distance_3d(auv_pos_str, rov_positions.get('rov_ap4', '0,0,0'))
                    }
                    actual_ap = min(distances, key=distances.get)
                    print(f"  ⚠️  {_auv.name}: Could not detect ESSID, inferred {actual_ap} from distance")
            
            print(f"  {_auv.name}: Optimal={optimal_ap}, Actual={actual_ap}, ESSID='{server_essid}'")
            
            if actual_ap != optimal_ap:
                verification_issues.append((_auv.name, actual_ap, optimal_ap))
                print(f"  ⚠️  {_auv.name}: MISMATCH! Expected {optimal_ap}, but connected to {actual_ap}")
        except Exception as e:
            print(f"  ❌ {_auv.name}: Error verifying connection: {e}")
            import traceback
            traceback.print_exc()
            verification_issues.append((_auv.name, 'unknown', optimal_ap))
    
    # Perform handovers for all mismatches
    if verification_issues:
        print(f"\n  🔄 Performing {len(verification_issues)} corrective handover(s)...")
        for auv_name, current_ap, optimal_ap in verification_issues:
            _auv = next((a for a in AUVs if a.name == auv_name), None)
            if _auv:
                print(f"  🔄 {auv_name}: Forcing handover from {current_ap} to {optimal_ap}")
                perform_handover(net, _auv, current_ap, optimal_ap)
                time.sleep(1)
        
        # Verify again after handovers
        time.sleep(2)
        print("\n  🔍 Re-verifying after corrective handovers...")
        still_wrong = []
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
                    still_wrong.append((_auv.name, actual_ap, optimal_ap))
                    print(f"  ❌ {_auv.name}: STILL WRONG! Expected {optimal_ap}, got {actual_ap}")
                else:
                    print(f"  ✓ {_auv.name}: Now correctly on {optimal_ap}")
            except Exception as e:
                print(f"  ❌ {_auv.name}: Error in re-verification: {e}")
        
        if still_wrong:
            print(f"\n  ⚠️  WARNING: {len(still_wrong)} AUV(s) still not on optimal AP after handovers!")
            print(f"     This may be due to Mininet-WiFi auto-association based on signal strength.")
        else:
            print(f"\n  ✓ All AUVs now correctly on optimal APs")
    else:
        print("  ✓ All AUVs already on optimal APs")
    
    time.sleep(2)  # Final stabilization
    print("✓ Connection verification complete\n")
    
    # Process all AUVs at each time step
    for t in range(1, duration):
        print_time_step_header(t)
        
        handovers_this_step = []
        
        for _auv in AUVs:
            print_processing_auv(_auv.name)
            
            auv_position = positions["auv_position"][str(_auv)][str(t)]
            
            # Get metrics and LinUCB decision
            auv_dict_info, should_handover, target_ap, ucb_values = retrieve_info_linucb(
                SDNmm, _auv, ROVs, rov_positions, auv_position,
                linucb_controller, auv_ap_mapping, t
            )
            
            # Add position
            auv_dict_info["position"] = auv_position
            
            # Recalculate distance_to_current_ap based on the actual current_ap (from ESSID)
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
            
            # Perform handover if decided by LinUCB
            if should_handover and target_ap != auv_ap_mapping[_auv.name]:
                old_ap = auv_ap_mapping[_auv.name]
                perform_handover(net, _auv, old_ap, target_ap)
                auv_ap_mapping[_auv.name] = target_ap
                handovers_this_step.append(_auv.name)
                print_handover_notification(_auv.name, old_ap, target_ap, "LinUCB HANDOVER")
            
            # Store metrics
            ID = str(t) + '_' + f"{_auv.name}"
            main_dict[ID] = auv_dict_info
            
            # Prepare method-specific info for printing
            method_info = {
                'Algorithm': 'LinUCB',
                'Action': auv_dict_info.get('linucb_action_name', 'N/A'),
                'UCB (Stay)': ucb_values.get('ucb_stay', 0.0),
                'UCB (Handover)': ucb_values.get('ucb_handover', 0.0),
                'UCB Difference': ucb_values.get('ucb_difference', 0.0),
                'Expected (Stay)': ucb_values.get('expected_stay', 0.0),
                'Expected (Handover)': ucb_values.get('expected_handover', 0.0),
                'Reward': auv_dict_info.get('linucb_reward', 0.0)
            }
            
            # Add cooldown/hysteresis info with detailed reason
            decision_reason = ucb_values.get('decision_reason', 'Unknown')
            if ucb_values.get('in_cooldown', False):
                method_info['Status'] = f"⏸️  In cooldown period"
                method_info['Reason'] = decision_reason
            elif ucb_values.get('ucb_difference', 0) > 0 and ucb_values.get('ucb_difference', 0) < ucb_values.get('effective_hysteresis', ucb_values.get('hysteresis_margin', 0)):
                effective_threshold = ucb_values.get('effective_hysteresis', ucb_values.get('hysteresis_margin', 0))
                method_info['Status'] = f"⏸️  Below hysteresis threshold ({effective_threshold:.3f})"
                method_info['Reason'] = decision_reason
                method_info['UCB Details'] = f"Stay: {ucb_values.get('ucb_stay', 0):.3f}, Handover: {ucb_values.get('ucb_handover', 0):.3f}, Diff: {ucb_values.get('ucb_difference', 0):.3f}"
            else:
                method_info['Reason'] = decision_reason
            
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
            linucb_controller.print_statistics()

    net.stopMobility(time=duration+1)
    time.sleep(5)

    # Save LinUCB model
    linucb_controller.save_model(model_file)
    
    # Final statistics
    print("\n" + "="*60)
    print("SIMULATION COMPLETE - FINAL STATISTICS")
    print("="*60)
    linucb_controller.print_statistics()
    
    # Save metrics (convert NumPy types) to Results/logs/{project_name}/ directory
    # result_dir already set above, but ensure it's using the new path
    if 'result_dir' not in locals() or result_dir.startswith('/home/mohammad/shared-folder'):
        try:
            from shared_result_paths import get_logs_directory, fix_file_ownership
            result_dir = get_logs_directory(file_path=__file__)
            fix_file_ownership(result_dir)
        except ImportError:
            result_dir = '/home/mohammad/shared-folder/Data/Result/LinUCB'
            os.makedirs(result_dir, exist_ok=True)
    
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
    with open(f"{result_dir}/Metrics_LinUCB.json", "w") as json_file:
        json.dump(serializable_dict, json_file, indent=4)
    
    # Get visualization directory (same as used in plot_network_3d)
    try:
        from shared_result_paths import get_images_directory
        vis_dir = get_images_directory(file_path=__file__)
    except ImportError:
        # Fallback: use Results/images/{project_name}/ directory
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_name = os.path.basename(script_dir)  # Should be 'CCN_Project_LinUCB'
        workspace_root = os.path.dirname(script_dir)  # Should be /home/mohammad/SharedF
        vis_dir = os.path.join(workspace_root, 'Results', 'images', project_name)
    
    print(f"\n✓ Metrics saved to {result_dir}/Metrics_LinUCB.json")
    print(f"✓ LinUCB model saved to {model_file}")
    print(f"✓ Network topology plots saved to {vis_dir}/network_3d_linucb_t*.png\n")
    
    CLI(net)
    net.stop()


                # Skip invalid positions
                continue
    
    ax.set_xlabel('X (kilometers)', fontsize=10, weight='bold')
    ax.set_ylabel('Y (kilometers)', fontsize=10, weight='bold')
    ax.set_zlabel('Z - Depth (kilometers)', fontsize=10, weight='bold')
    ax.set_title(f'LinUCB SDN Network Topology at t={t}\n(* = Handover performed)', 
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
        # Fallback: use Results/images/{project_name}/ directory
        script_dir = os.path.dirname(os.path.abspath(__file__))
        # Get project name from the directory containing this file
        project_name = os.path.basename(script_dir)  # Should be 'CCN_Project_LinUCB'
        # Get workspace root (one level up from script_dir, which is the project directory)
        workspace_root = os.path.dirname(script_dir)  # Should be /home/mohammad/SharedF
        vis_dir = os.path.join(workspace_root, 'Results', 'images', project_name)
        os.makedirs(vis_dir, exist_ok=True)
    plt.savefig(f'{vis_dir}/network_3d_linucb_t{t}.png', dpi=200, bbox_inches='tight')
    plt.close()

if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='LinUCB Network Simulation')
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
    
    # Initialize LinUCB Controller with ping-pong prevention
    print("\n" + "="*60)
    print("INITIALIZING LinUCB HANDOVER CONTROLLER")
    print("With Ping-Pong Prevention:")
    print("  - Hysteresis Margin: 2.0 (UCB difference required)")
    print("  - Handover Cooldown: 2 time steps")
    print("="*60)
    # Initialize LinUCB controller with parameters from config.json
    try:
        from shared_config_loader import get_linucb_config, load_config
        config = load_config()
        linucb_config = get_linucb_config(config)
        linucb_controller = LinUCBHandover(
            alpha=linucb_config.get('alpha', 1.0),
            context_dim=linucb_config.get('context_dim', 10),
            hysteresis_margin=linucb_config.get('hysteresis_margin', 0.3),
            handover_cooldown=linucb_config.get('handover_cooldown', 0),
            exploration_boost_threshold=linucb_config.get('exploration_boost_threshold', 10)
        )
        print(f"✓ Loaded LinUCB parameters from config.json:")
        print(f"   alpha={linucb_config.get('alpha', 1.0)}, "
              f"hysteresis_margin={linucb_config.get('hysteresis_margin', 0.3)}, "
              f"handover_cooldown={linucb_config.get('handover_cooldown', 0)}")
    except Exception as e:
        print(f"⚠️  Warning: Could not load LinUCB config: {e}, using defaults")
        linucb_controller = LinUCBHandover(
            alpha=1.0,
            context_dim=10,
            hysteresis_margin=0.3,
            handover_cooldown=0
        )
    
    # Define model file path for both loading and saving
    # Save results to Results/logs/{project_name}/ directory
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)
    
    try:
        from shared_result_paths import get_logs_directory, fix_file_ownership
        result_dir = get_logs_directory(file_path=__file__)
        fix_file_ownership(result_dir)
    except ImportError:
        # Fallback to old path if shared_result_paths not available
        result_dir = '/home/mohammad/shared-folder/Data/Result/LinUCB'
        os.makedirs(result_dir, exist_ok=True)
    
    model_file = os.path.join(result_dir, 'linucb_model.pkl')
    
    # Try to load existing model from centralized location first
    if linucb_controller.load_model(model_file):
        print(f"✓ Loaded existing LinUCB model from {model_file}")
    else:
        # Fallback to local file
        local_model_file = 'linucb_model.pkl'
        if linucb_controller.load_model(local_model_file):
            print(f"✓ Loaded existing LinUCB model from local {local_model_file}")
        else:
            print("✓ Starting with new LinUCB model")
    
    # ROV positions dictionary
    rov_positions = {
        'rov_ap1': positions["rov_position"]["rov_ap1"],
        'rov_ap2': positions["rov_position"]["rov_ap2"],
        'rov_ap3': positions["rov_position"].get("rov_ap3", "10,50,5"),
        'rov_ap4': positions["rov_position"].get("rov_ap4", "50,10,6")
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
    # We need to check actual connections and handover to optimal APs
    print("\n" + "="*60)
    print("APPLYING OPTIMAL INITIAL AP ASSIGNMENT")
    print("="*60)
    
    # Wait a bit for network to stabilize
    time.sleep(3)
    
    # Check actual connections and perform handovers if needed
    handovers_performed = 0
    for _auv in AUVs:
        optimal_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
        
        # Check actual current connection via ESSID (use same method as retrieve_info_linucb)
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
    
    time.sleep(3)  # Reduced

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
        elif optimal_ap == 'rov_ap2':
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
            time.sleep(0.3)
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov2')
        elif optimal_ap == 'rov_ap3':
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
            time.sleep(0.3)
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov3')
        elif optimal_ap == 'rov_ap4':
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
            time.sleep(0.3)
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov4')
        else:
            _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid rov1')  # Default fallback
        time.sleep(0.5)
    
    time.sleep(3)  # Wait for all handovers to complete
    print("="*60 + "\n")
    
    print("\n" + "="*60)
    print("STARTING LinUCB BASED HANDOVER SIMULATION")
    print("="*60 + "\n")
    
    # Final verification of connections before simulation starts
    # NOTE: This runs AFTER startMobility, so Mininet-WiFi may have auto-associated AUVs
    print("🔍 Final connection verification before simulation...")
    verification_issues = []
    for _auv in AUVs:
        optimal_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
        try:
            _iwconfig = _auv.cmd('iwconfig')
            # Try multiple methods to detect ESSID
            server_essid = SDNmm.extract_ESSID(_iwconfig)
            
            # If extract_ESSID fails, try regex directly
            if not server_essid or server_essid == '':
                essid_match = re.search(r'ESSID:"([^"]+)"', _iwconfig)
                if essid_match:
                    server_essid = essid_match.group(1)
                else:
                    # Try without quotes
                    essid_match = re.search(r'ESSID:(\S+)', _iwconfig)
                    if essid_match:
                        server_essid = essid_match.group(1).strip()
            
            if server_essid == 'rov1' or 'rov1' in str(server_essid):
                actual_ap = 'rov_ap1'
            elif server_essid == 'rov2' or 'rov2' in str(server_essid):
                actual_ap = 'rov_ap2'
            elif server_essid == 'rov3' or 'rov3' in str(server_essid):
                actual_ap = 'rov_ap3'
            elif server_essid == 'rov4' or 'rov4' in str(server_essid):
                actual_ap = 'rov_ap4'
            else:
                # If we still can't detect, try to infer from iwconfig output
                if 'rov1' in _iwconfig.lower() or 'rov_ap1' in _iwconfig.lower():
                    actual_ap = 'rov_ap1'
                elif 'rov2' in _iwconfig.lower() or 'rov_ap2' in _iwconfig.lower():
                    actual_ap = 'rov_ap2'
                elif 'rov3' in _iwconfig.lower() or 'rov_ap3' in _iwconfig.lower():
                    actual_ap = 'rov_ap3'
                elif 'rov4' in _iwconfig.lower() or 'rov_ap4' in _iwconfig.lower():
                    actual_ap = 'rov_ap4'
                else:
                    # Last resort: check which AP is closer based on position
                    auv_pos_str = init_pos.get(_auv.name, '0,0,0')
                    distances = {
                        'rov_ap1': calculate_distance_3d(auv_pos_str, rov_positions.get('rov_ap1', '0,0,0')),
                        'rov_ap2': calculate_distance_3d(auv_pos_str, rov_positions.get('rov_ap2', '0,0,0')),
                        'rov_ap3': calculate_distance_3d(auv_pos_str, rov_positions.get('rov_ap3', '0,0,0')),
                        'rov_ap4': calculate_distance_3d(auv_pos_str, rov_positions.get('rov_ap4', '0,0,0'))
                    }
                    actual_ap = min(distances, key=distances.get)
                    print(f"  ⚠️  {_auv.name}: Could not detect ESSID, inferred {actual_ap} from distance")
            
            print(f"  {_auv.name}: Optimal={optimal_ap}, Actual={actual_ap}, ESSID='{server_essid}'")
            
            if actual_ap != optimal_ap:
                verification_issues.append((_auv.name, actual_ap, optimal_ap))
                print(f"  ⚠️  {_auv.name}: MISMATCH! Expected {optimal_ap}, but connected to {actual_ap}")
        except Exception as e:
            print(f"  ❌ {_auv.name}: Error verifying connection: {e}")
            import traceback
            traceback.print_exc()
            verification_issues.append((_auv.name, 'unknown', optimal_ap))
    
    # Perform handovers for all mismatches
    if verification_issues:
        print(f"\n  🔄 Performing {len(verification_issues)} corrective handover(s)...")
        for auv_name, current_ap, optimal_ap in verification_issues:
            _auv = next((a for a in AUVs if a.name == auv_name), None)
            if _auv:
                print(f"  🔄 {auv_name}: Forcing handover from {current_ap} to {optimal_ap}")
                perform_handover(net, _auv, current_ap, optimal_ap)
                time.sleep(1)
        
        # Verify again after handovers
        time.sleep(2)
        print("\n  🔍 Re-verifying after corrective handovers...")
        still_wrong = []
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
                    still_wrong.append((_auv.name, actual_ap, optimal_ap))
                    print(f"  ❌ {_auv.name}: STILL WRONG! Expected {optimal_ap}, got {actual_ap}")
                else:
                    print(f"  ✓ {_auv.name}: Now correctly on {optimal_ap}")
            except Exception as e:
                print(f"  ❌ {_auv.name}: Error in re-verification: {e}")
        
        if still_wrong:
            print(f"\n  ⚠️  WARNING: {len(still_wrong)} AUV(s) still not on optimal AP after handovers!")
            print(f"     This may be due to Mininet-WiFi auto-association based on signal strength.")
        else:
            print(f"\n  ✓ All AUVs now correctly on optimal APs")
    else:
        print("  ✓ All AUVs already on optimal APs")
    
    time.sleep(2)  # Final stabilization
    print("✓ Connection verification complete\n")
    
    # Process all AUVs at each time step
    for t in range(1, duration):
        print_time_step_header(t)
        
        handovers_this_step = []
        
        for _auv in AUVs:
            print_processing_auv(_auv.name)
            
            auv_position = positions["auv_position"][str(_auv)][str(t)]
            
            # Get metrics and LinUCB decision
            auv_dict_info, should_handover, target_ap, ucb_values = retrieve_info_linucb(
                SDNmm, _auv, ROVs, rov_positions, auv_position,
                linucb_controller, auv_ap_mapping, t
            )
            
            # Add position
            auv_dict_info["position"] = auv_position
            
            # Recalculate distance_to_current_ap based on the actual current_ap (from ESSID)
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
            
            # Perform handover if decided by LinUCB
            if should_handover and target_ap != auv_ap_mapping[_auv.name]:
                old_ap = auv_ap_mapping[_auv.name]
                perform_handover(net, _auv, old_ap, target_ap)
                auv_ap_mapping[_auv.name] = target_ap
                handovers_this_step.append(_auv.name)
                print_handover_notification(_auv.name, old_ap, target_ap, "LinUCB HANDOVER")
            
            # Store metrics
            ID = str(t) + '_' + f"{_auv.name}"
            main_dict[ID] = auv_dict_info
            
            # Prepare method-specific info for printing
            method_info = {
                'Algorithm': 'LinUCB',
                'Action': auv_dict_info.get('linucb_action_name', 'N/A'),
                'UCB (Stay)': ucb_values.get('ucb_stay', 0.0),
                'UCB (Handover)': ucb_values.get('ucb_handover', 0.0),
                'UCB Difference': ucb_values.get('ucb_difference', 0.0),
                'Expected (Stay)': ucb_values.get('expected_stay', 0.0),
                'Expected (Handover)': ucb_values.get('expected_handover', 0.0),
                'Reward': auv_dict_info.get('linucb_reward', 0.0)
            }
            
            # Add cooldown/hysteresis info with detailed reason
            decision_reason = ucb_values.get('decision_reason', 'Unknown')
            if ucb_values.get('in_cooldown', False):
                method_info['Status'] = f"⏸️  In cooldown period"
                method_info['Reason'] = decision_reason
            elif ucb_values.get('ucb_difference', 0) > 0 and ucb_values.get('ucb_difference', 0) < ucb_values.get('effective_hysteresis', ucb_values.get('hysteresis_margin', 0)):
                effective_threshold = ucb_values.get('effective_hysteresis', ucb_values.get('hysteresis_margin', 0))
                method_info['Status'] = f"⏸️  Below hysteresis threshold ({effective_threshold:.3f})"
                method_info['Reason'] = decision_reason
                method_info['UCB Details'] = f"Stay: {ucb_values.get('ucb_stay', 0):.3f}, Handover: {ucb_values.get('ucb_handover', 0):.3f}, Diff: {ucb_values.get('ucb_difference', 0):.3f}"
            else:
                method_info['Reason'] = decision_reason
            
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
            linucb_controller.print_statistics()

    net.stopMobility(time=duration+1)
    time.sleep(5)

    # Save LinUCB model
    linucb_controller.save_model(model_file)
    
    # Final statistics
    print("\n" + "="*60)
    print("SIMULATION COMPLETE - FINAL STATISTICS")
    print("="*60)
    linucb_controller.print_statistics()
    
    # Save metrics (convert NumPy types) to Results/logs/{project_name}/ directory
    # result_dir already set above, but ensure it's using the new path
    if 'result_dir' not in locals() or result_dir.startswith('/home/mohammad/shared-folder'):
        try:
            from shared_result_paths import get_logs_directory, fix_file_ownership
            result_dir = get_logs_directory(file_path=__file__)
            fix_file_ownership(result_dir)
        except ImportError:
            result_dir = '/home/mohammad/shared-folder/Data/Result/LinUCB'
            os.makedirs(result_dir, exist_ok=True)
    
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
    with open(f"{result_dir}/Metrics_LinUCB.json", "w") as json_file:
        json.dump(serializable_dict, json_file, indent=4)
    
    # Get visualization directory (same as used in plot_network_3d)
    try:
        from shared_result_paths import get_images_directory
        vis_dir = get_images_directory(file_path=__file__)
    except ImportError:
        # Fallback: use Results/images/{project_name}/ directory
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_name = os.path.basename(script_dir)  # Should be 'CCN_Project_LinUCB'
        workspace_root = os.path.dirname(script_dir)  # Should be /home/mohammad/SharedF
        vis_dir = os.path.join(workspace_root, 'Results', 'images', project_name)
    
    print(f"\n✓ Metrics saved to {result_dir}/Metrics_LinUCB.json")
    print(f"✓ LinUCB model saved to {model_file}")
    print(f"✓ Network topology plots saved to {vis_dir}/network_3d_linucb_t*.png\n")
    
    CLI(net)
    net.stop()
