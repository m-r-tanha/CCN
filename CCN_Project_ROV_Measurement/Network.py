#!/usr/bin/env python3
"""
Network Simulation with ROV-Side Measurement

This network simulation integrates both AUV-side and ROV-side metrics measurement
for comprehensive network analysis.

Usage:
    Step 1: Start controllers
        ./Controllers.sh
    
    Step 2: Run network simulation
        sudo python3 Network.py
        OR
        sudo python3 Network_all.py --project CCN_Project_ROV_Measurement --mode 1auv
"""

from mn_wifi.net import Mininet_wifi
from mininet.node import RemoteController, OVSKernelSwitch, Controller
from mininet.log import setLogLevel, info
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

# Import ROV-side measurement
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

# Import measurement modules - try from Q-Learning project first (has the latest version)
# Also try current directory in case file is copied here
sdn_module_found = False
search_paths = [
    os.path.join(parent_dir, 'CCN_Project_QLearning_Improved'),  # Latest version
    os.path.join(parent_dir, 'CCN_Project_Fuzzy'),
    os.path.join(parent_dir, 'CCN_Project_LinUCB'),
    os.path.join(parent_dir, 'CCN_Project'),
    os.path.dirname(os.path.abspath(__file__)),  # Current directory
]

for search_path in search_paths:
    if os.path.isdir(search_path) and search_path not in sys.path:
        sys.path.insert(0, search_path)
    sdn_file = os.path.join(search_path, 'SDN_metrics_measurement.py')
    if os.path.isfile(sdn_file):
        try:
            from SDN_metrics_measurement import SDNMetricsMeasurement
            sdn_module_found = True
            print(f"✓ Loaded SDN_metrics_measurement from: {search_path}")
            break
        except ImportError as e:
            continue

if not sdn_module_found:
    print("❌ Error: Could not find SDN_metrics_measurement module")
    print("   Searched in:")
    for path in search_paths:
        print(f"     - {path}")
    print("   Please ensure at least one project (CCN_Project, CCN_Project_Fuzzy, etc.) exists")
    sys.exit(1)

try:
    from CCN_Project_ROV_Measurement.ROV_metrics_measurement import ROVMetricsMeasurement
    from CCN_Project_ROV_Measurement.hybrid_measurement_example import HybridMetricsCollection
    ROV_MEASUREMENT_AVAILABLE = True
except ImportError as e:
    print(f"⚠️  Warning: ROV measurement module not available: {e}")
    print("   Continuing with AUV-side measurement only")
    ROV_MEASUREMENT_AVAILABLE = False

# Import shared modules
try:
    from shared_metrics_structure import initialize_optimal_ap_assignment, create_standard_metrics_base, merge_metrics
    from shared_config_loader import load_config, get_network_config, get_underwater_acoustic_config, get_selected_auv_1auv
    from shared_result_paths import get_logs_directory, get_images_directory, get_project_name
except ImportError:
    print("⚠️  Warning: Shared modules not available, using fallback functions")
    def initialize_optimal_ap_assignment(AUVs, init_positions, rov_positions):
        auv_ap_mapping = {}
        for _auv in AUVs:
            auv_ap_mapping[_auv.name] = 'rov_ap1'
        return auv_ap_mapping

def get_link_depth(pos1, pos2):
    """Calculate average depth between two positions"""
    try:
        z1 = float(pos1.split(',')[2]) if isinstance(pos1, str) else 0
        z2 = float(pos2.split(',')[2]) if isinstance(pos2, str) else 0
        return (z1 + z2) / 2
    except:
        return 0.0

def topology(init_pos, mode='full'):
    """Create network topology with 4 ROVs"""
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
        rov_range = 0.03
        auv_range = 0.02
        frequency_hz = 20000

    # Add controllers (use Controller for local)
    usv_mc = net.addController('usv_mc', controller=Controller, port=6653)
    rov_lc1 = net.addController('rov_lc1', controller=Controller, port=6654)
    rov_lc2 = net.addController('rov_lc2', controller=Controller, port=6655)
    rov_lc3 = net.addController('rov_lc3', controller=Controller, port=6656)
    rov_lc4 = net.addController('rov_lc4', controller=Controller, port=6657)
    
    # Add main switch
    s1 = net.addSwitch('s1')
    
    # Add ROV access points (all 4 ROVs)
    rov_ap1 = net.addAccessPoint('rov_ap1', ssid="rov1", mode="g", channel="1", 
                                position=init_pos.get('rov1', '10,10,5'), ip='10.0.0.1', range=rov_range)
    rov_ap2 = net.addAccessPoint('rov_ap2', ssid="rov2", mode="g", channel="1", 
                                position=init_pos.get('rov2', '50,50,6'), ip='10.0.0.2', range=rov_range)
    rov_ap3 = net.addAccessPoint('rov_ap3', ssid="rov3", mode="g", channel="1", 
                                position=init_pos.get('rov3', '10,50,5'), ip='10.0.0.3', range=rov_range)
    rov_ap4 = net.addAccessPoint('rov_ap4', ssid="rov4", mode="g", channel="1", 
                                position=init_pos.get('rov4', '50,10,6'), ip='10.0.0.4', range=rov_range)

    # Add AUVs based on mode (use /24 subnet mask, not /8)
    AUVs = []
    if mode == '1auv':
        # Get selected AUV from config
        try:
            config = load_config()
            selected_auv_num = get_selected_auv_1auv(config)
            auv_name = f'auv{selected_auv_num}'
            selected_auv_ip = f'10.0.0.1{selected_auv_num}/24'
            if auv_name in init_pos:
                auv = net.addStation(auv_name, ip=selected_auv_ip, 
                                   position=init_pos[auv_name], range=auv_range)
                AUVs = [auv]
            else:
                # Fallback to auv2
                auv2 = net.addStation('auv2', ip='10.0.0.12/24', 
                                     position=init_pos.get('auv2', '20,20,0'), range=auv_range)
                AUVs = [auv2]
        except:
            # Fallback to auv2
            auv2 = net.addStation('auv2', ip='10.0.0.12/24',
                                 position=init_pos.get('auv2', '20,20,0'), range=auv_range)
            AUVs = [auv2]
    elif mode == '3auv':
        for i in [1, 2, 3]:
            auv = net.addStation(f'auv{i}', ip=f'10.0.0.1{i}/24', 
                               position=init_pos.get(f'auv{i}', f'{20+i*5},{20+i*5},0'), range=auv_range)
            AUVs.append(auv)
    else:  # full mode
        for i in range(1, 11):
            auv = net.addStation(f'auv{i}', ip=f'10.0.0.1{i}/24', 
                               position=init_pos.get(f'auv{i}', f'{20+i*5},{20+i*5},0'), range=auv_range)
            AUVs.append(auv)
    
    # Set underwater acoustic propagation model parameters
    try:
        acoustic_config = get_underwater_acoustic_config(config)
        PropagationModel.depth = acoustic_config.get('depth_meters', 100)
        PropagationModel.temperature = acoustic_config.get('temperature_celsius', 10)
        PropagationModel.salinity = acoustic_config.get('salinity_psu', 35)
        PropagationModel.frequency = acoustic_config.get('frequency_hz', 20000)
    except:
        PropagationModel.depth = 100
        PropagationModel.temperature = 10
        PropagationModel.salinity = 35
        PropagationModel.frequency = frequency_hz
    PropagationModel.txpower = 14

    net.setPropagationModel(model="urick")

    info("*** Configuring Wmediumd with interference\n")
    net.configureWifiNodes()

    # Set IPs for all AUVs explicitly with interface names
    for auv in AUVs:
        auv.setIP(f'{auv.params["ip"]}', intf=f'{auv.name}-wlan0')

    # Set IPs for ROV APs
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

    # Add USV station
    usv_mc_node = net.addStation('usv_mc', mac='00:00:00:00:00:01', ip='10.0.0.100/24',
                                position=init_pos.get('usv_mc', '30,30,1'), range=0.05)

    # Connect switch to USV
    net.addLink(s1, usv_mc_node)

    ROVs = [rov_ap1, rov_ap2, rov_ap3, rov_ap4]
    CLTs = [usv_mc, rov_lc1, rov_lc2, rov_lc3, rov_lc4]

    return net, AUVs, ROVs, CLTs

def collect_hybrid_metrics(auv, current_rov, time_step, distance_km, 
                          auv_measurement, rov_measurement=None, hybrid_collection=None,
                          all_rovs=None, distances_to_all_rovs=None):
    """
    Collect metrics from both AUV and ROV sides
    
    Since metrics are measured from ROV side, we should consider all ROVs
    for comprehensive network analysis.
    
    :param auv: AUV node
    :param current_rov: Current ROV node (currently connected)
    :param time_step: Current time step
    :param distance_km: Distance to current ROV in kilometers
    :param auv_measurement: SDNMetricsMeasurement instance
    :param rov_measurement: ROVMetricsMeasurement instance (optional)
    :param hybrid_collection: HybridMetricsCollection instance (optional)
    :param all_rovs: List of all ROV nodes (optional, for multi-ROV measurement)
    :param distances_to_all_rovs: Dict of distances to all ROVs (optional)
    :return: Combined metrics dictionary
    """
    # Verify connection before measuring
    try:
        _iwconfig = auv.cmd('iwconfig')
        current_essid_match = re.search(r'ESSID:"([^"]+)"', _iwconfig)
        current_essid = current_essid_match.group(1) if current_essid_match else ''
        
        # Check if AUV is connected to the expected ROV
        expected_rov_num = current_rov.name[-1]  # Extract number from 'rov_ap1', etc.
        expected_essid = f'rov{expected_rov_num}'
        
        if current_essid != expected_essid:
            print(f"     ⚠️  WARNING: AUV connected to '{current_essid}' but expected '{expected_essid}'")
            print(f"     ⚠️  Metrics may be from wrong ROV!")
    except Exception as e:
        print(f"     ⚠️  Could not verify connection: {e}")
    
    # Collect AUV-side metrics from current ROV (always available)
    auv_metrics = auv_measurement.collect_and_log_metrics(
        station=auv,
        ap=current_rov,
        dst=current_rov,
        time=time_step,
        duration=5,  # Increased from 2 to 5 seconds for stability
        distance_km=distance_km
    )
    
    # Collect ROV-side metrics if available
    if ROV_MEASUREMENT_AVAILABLE and rov_measurement:
        try:
            print(f"\n📡 Collecting ROV-side metrics for {auv.name}...")
            
            # Collect metrics from current ROV (increased duration for stability)
            rov_metrics_current = rov_measurement.collect_metrics_at_rov(
                rov=current_rov,
                auv=auv,
                time_step=time_step,
                duration=5,  # Increased from 2 to 5 seconds for more stable measurements
                distance_km=distance_km
            )
            
            # If we have all ROVs and distances, collect metrics from alternative ROVs too
            rov_metrics_all = {'current': rov_metrics_current}
            if all_rovs and distances_to_all_rovs:
                print(f"  📊 Collecting metrics from all ROVs for comparison...")
                for rov in all_rovs:
                    if rov.name != current_rov.name:
                        rov_distance = distances_to_all_rovs.get(rov.name, float('inf'))
                        try:
                            rov_metrics_alt = rov_measurement.collect_metrics_at_rov(
                                rov=rov,
                                auv=auv,
                                time_step=time_step,
                                duration=3,  # Increased from 1 to 3 seconds for more reliable alternative measurements
                                distance_km=rov_distance
                            )
                            rov_metrics_all[rov.name] = rov_metrics_alt
                            print(f"    ✓ Collected from {rov.name} (distance: {rov_distance:.3f} km)")
                        except Exception as e:
                            print(f"    ⚠️  Could not collect from {rov.name}: {e}")
            
            # Combine current ROV metrics with AUV metrics
            combined = rov_measurement.combine_with_auv_metrics(rov_metrics_current, auv_metrics)
            
            # Add alternative ROV metrics for comparison
            if len(rov_metrics_all) > 1:
                combined['alternative_rov_metrics'] = {
                    rov_name: metrics for rov_name, metrics in rov_metrics_all.items() 
                    if rov_name != 'current'
                }
                print(f"  ✅ Collected metrics from {len(rov_metrics_all)} ROV(s)")
            
            return combined
        except Exception as e:
            print(f"⚠️  Error collecting ROV-side metrics: {e}")
            print("   Using AUV-side metrics only")
            return auv_metrics
    else:
        # Return AUV metrics only
        return auv_metrics

def main():
    """Main simulation function"""
    parser = argparse.ArgumentParser(description='Network Simulation with ROV-Side Measurement')
    parser.add_argument('--mode', choices=['full', '3auv', '1auv'], default='1auv',
                      help='Simulation mode (default: 1auv)')
    args = parser.parse_args()
    mode = args.mode
    
    print("="*70)
    print("NETWORK SIMULATION WITH HYBRID MEASUREMENT")
    print("="*70)
    print(f"Mode: {mode}")
    print(f"ROV Measurement: {'✅ Available' if ROV_MEASUREMENT_AVAILABLE else '❌ Not Available'}")
    print("="*70)
    
    # Load positions
    position_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Data', 'Position_Enhanced.json')
    with open(position_file, 'r') as f:
        positions = json.load(f)
    
    init_pos = {}
    init_pos['rov1'] = positions.get('rov_position', {}).get('rov_ap1', '10,10,5')
    init_pos['rov2'] = positions.get('rov_position', {}).get('rov_ap2', '50,50,6')
    init_pos['rov3'] = positions.get('rov_position', {}).get('rov_ap3', '10,50,5')
    init_pos['rov4'] = positions.get('rov_position', {}).get('rov_ap4', '50,10,6')
    init_pos['usv_mc'] = positions.get('usv_position', {}).get('usv_mc', '30,30,1')
    
    # Set AUV positions based on mode
    if mode == '1auv':
        try:
            config = load_config()
            selected_auv_num = get_selected_auv_1auv(config)
            auv_name = f'auv{selected_auv_num}'
            init_pos[auv_name] = positions.get('auv_position', {}).get(auv_name, {}).get('0', '20,20,0')
        except:
            init_pos['auv2'] = positions.get('auv_position', {}).get('auv2', {}).get('0', '20,20,0')
    elif mode == '3auv':
        for i in [1, 2, 3]:
            init_pos[f'auv{i}'] = positions.get('auv_position', {}).get(f'auv{i}', {}).get('0', f'{20+i*5},{20+i*5},0')
    else:
        for i in range(1, 11):
            init_pos[f'auv{i}'] = positions.get('auv_position', {}).get(f'auv{i}', {}).get('0', f'{20+i*5},{20+i*5},0')
    
    # Create network
    net, AUVs, ROVs, CLTs = topology(init_pos, mode)
    
    # Build and start network
    info('*** Building network...\n')
    net.build()
    info('*** Starting network...\n')
    net.start()
    
    # Disable firewall
    for _auv in AUVs:
        _auv.cmd("sudo ufw disable")
    for _rov in ROVs:
        _rov.cmd("sudo ufw disable")
    
    # CRITICAL: Start mobility to enable position updates and auto-association
    print("\n" + "="*60)
    print("STARTING MOBILITY")
    print("="*60)
    net.startMobility(time=0)
    time.sleep(2)  # Wait for mobility to initialize
    
    # Force initial optimal AP assignment (AUVs may not be connected yet)
    print("\n" + "="*60)
    print("FORCING INITIAL AP ASSIGNMENT")
    print("="*60)
    
    # Calculate optimal AP for each AUV based on initial positions
    from shared_metrics_structure import initialize_optimal_ap_assignment
    auv_init_positions = {auv.name: init_pos.get(auv.name, '20,20,0') for auv in AUVs}
    rov_positions = {rov.name: init_pos.get(f'rov{rov.name[-1]}', '10,10,5') for rov in ROVs}
    auv_ap_mapping = initialize_optimal_ap_assignment(AUVs, auv_init_positions, rov_positions)
    
    # Force connection to optimal AP
    for _auv in AUVs:
        optimal_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
        print(f"  🔄 {_auv.name}: Connecting to {optimal_ap}...")
        
        # Extract ROV number from AP name (rov_ap1 -> rov1, rov_ap2 -> rov2, etc.)
        rov_num = optimal_ap[-1]  # Get last character
        essid = f'rov{rov_num}'
        
        # Force connection
        _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
        time.sleep(0.3)
        _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid {essid}')
        time.sleep(0.5)
    
    time.sleep(3)  # Wait for all connections to stabilize
    print("="*60 + "\n")
    
    # Initialize measurement modules
    auv_measurement = SDNMetricsMeasurement()
    rov_measurement = None
    hybrid_collection = None
    
    if ROV_MEASUREMENT_AVAILABLE:
        try:
            rov_measurement = ROVMetricsMeasurement()
            hybrid_collection = HybridMetricsCollection()
            print("✅ ROV measurement modules initialized")
        except Exception as e:
            print(f"⚠️  Could not initialize ROV measurement: {e}")
    
    # Determine simulation duration from position file (same as Q-Learning)
    try:
        from shared_config_loader import get_time_steps_from_config
        config = load_config()
        duration = get_time_steps_from_config(positions, mode, config)
        print(f"📊 Simulation will run for {duration} time steps")
    except ImportError:
        # Fallback: determine duration dynamically from position file
        if mode == '1auv':
            try:
                config = load_config()
                selected_auv_num = get_selected_auv_1auv(config)
                selected_auv_name = f'auv{selected_auv_num}'
            except:
                selected_auv_name = 'auv2'
            auv_timesteps = list(positions.get('auv_position', {}).get(selected_auv_name, {}).keys())
        elif mode == '3auv':
            auv_timesteps = list(positions.get('auv_position', {}).get('auv1', {}).keys())
        else:
            auv_timesteps = list(positions.get('auv_position', {}).get('auv1', {}).keys())
        available_timesteps = sorted([int(ts) for ts in auv_timesteps if ts != "0"])
        duration = max(available_timesteps) + 1 if available_timesteps else 10
        print(f"📊 Available time steps in position file: {len(available_timesteps)} (steps {min(available_timesteps) if available_timesteps else 0}-{max(available_timesteps) if available_timesteps else 0})")
        print(f"📊 Simulation will run for {duration} time steps")
    
    # Initialize metrics dictionary to store all collected metrics
    main_dict = {}
    
    # Simulation loop
    print("\n" + "="*70)
    print("SIMULATION LOOP")
    print("="*70)
    
    for t in range(duration):
        print(f"\n⏱️  Time Step {t}")
        print("-"*70)
        
        # Update AUV positions for this time step
        for auv in AUVs:
            # Get position for this time step
            auv_name = auv.name
            try:
                if mode == '1auv':
                    try:
                        config = load_config()
                        selected_auv_num = get_selected_auv_1auv(config)
                        selected_auv_name = f'auv{selected_auv_num}'
                    except:
                        selected_auv_name = 'auv2'
                    if auv_name == selected_auv_name:
                        position_str = positions.get('auv_position', {}).get(auv_name, {}).get(str(t), init_pos.get(auv_name, '20,20,0'))
                elif mode == '3auv':
                    if auv_name in ['auv1', 'auv2', 'auv3']:
                        position_str = positions.get('auv_position', {}).get(auv_name, {}).get(str(t), init_pos.get(auv_name, '20,20,0'))
                    else:
                        continue
                else:
                    position_str = positions.get('auv_position', {}).get(auv_name, {}).get(str(t), init_pos.get(auv_name, '20,20,0'))
                
                # Update position
                auv.params['position'] = position_str
                coords = [float(x) for x in position_str.split(',')]
                net.setMobilityModel(time=t, model='RandomWayPoint', node=auv, x=coords[0], y=coords[1], z=coords[2])
            except Exception as e:
                print(f"  ⚠️  Could not update position for {auv_name}: {e}")
                # Use default position
                auv.params['position'] = init_pos.get(auv_name, '20,20,0')
        
        # Wait a bit for positions to update
        time.sleep(0.5)
        
        for auv in AUVs:
            # Get current AP from ESSID (same approach as Q-Learning project)
            _iwconfig = auv.cmd('iwconfig')
            essid_match = re.search(r'ESSID:"([^"]+)"', _iwconfig)
            current_essid = essid_match.group(1) if essid_match else ''
            
            # If ESSID is empty, try to reconnect
            if not current_essid or current_essid == '':
                print(f"  ⚠️  {auv.name} not connected (ESSID empty), attempting to connect...")
                # Try to connect to closest ROV
                auv_pos = auv.params.get('position', '0,0,0')
                try:
                    auv_coords = [float(x) for x in auv_pos.split(',')]
                except:
                    auv_coords = [20.0, 20.0, 0.0]
                
                # Find closest ROV
                min_dist = float('inf')
                closest_rov_idx = 0
                for i, rov in enumerate(ROVs):
                    rov_pos = rov.params.get('position', '0,0,0')
                    try:
                        rov_coords = [float(x) for x in rov_pos.split(',')]
                        dist = math.sqrt(sum([(a-r)**2 for a, r in zip(auv_coords, rov_coords)]))
                        if dist < min_dist:
                            min_dist = dist
                            closest_rov_idx = i
                    except:
                        pass
                
                # Connect to closest ROV
                rov_num = closest_rov_idx + 1
                essid = f'rov{rov_num}'
                auv.cmd(f'iwconfig {auv.name}-wlan0 essid off')
                time.sleep(0.3)
                auv.cmd(f'iwconfig {auv.name}-wlan0 essid {essid}')
                time.sleep(1)  # Wait for connection
                current_essid = essid
                print(f"  ✅ Connected {auv.name} to {essid}")
            
            # Find current ROV by mapping ESSID to ROV index (same as Q-Learning)
            current_rov = None
            if current_essid == 'rov1':
                current_rov = ROVs[0] if len(ROVs) > 0 else None
            elif current_essid == 'rov2':
                current_rov = ROVs[1] if len(ROVs) > 1 else None
            elif current_essid == 'rov3':
                current_rov = ROVs[2] if len(ROVs) > 2 else None
            elif current_essid == 'rov4':
                current_rov = ROVs[3] if len(ROVs) > 3 else None
            else:
                current_rov = ROVs[0] if len(ROVs) > 0 else None  # Default to first ROV
            
            if not current_rov:
                current_rov = ROVs[0] if len(ROVs) > 0 else None  # Fallback
            
            # Calculate distances to ALL ROVs (important for ROV-side measurement)
            auv_pos = auv.params.get('position', '0,0,0')
            
            # If position is invalid, try to get from position file
            if auv_pos == '0,0,0' or not auv_pos:
                try:
                    if mode == '1auv':
                        try:
                            config = load_config()
                            selected_auv_num = get_selected_auv_1auv(config)
                            selected_auv_name = f'auv{selected_auv_num}'
                        except:
                            selected_auv_name = 'auv2'
                        if auv.name == selected_auv_name:
                            auv_pos = positions.get('auv_position', {}).get(auv.name, {}).get(str(t), '20,20,0')
                    else:
                        auv_pos = positions.get('auv_position', {}).get(auv.name, {}).get(str(t), '20,20,0')
                    auv.params['position'] = auv_pos
                except:
                    auv_pos = '20,20,0'  # Default fallback
                    auv.params['position'] = auv_pos
            
            try:
                auv_coords = [float(x) for x in auv_pos.split(',')]
            except:
                auv_coords = [20.0, 20.0, 0.0]  # Use reasonable default instead of 0,0,0
                auv_pos = '20,20,0'
                auv.params['position'] = auv_pos
            
            # Calculate distance to each ROV
            distances_to_rovs = {}
            rov_positions_dict = {}
            for i, rov in enumerate(ROVs):
                rov_name = rov.name
                rov_pos = rov.params.get('position', '0,0,0')
                rov_positions_dict[rov_name] = rov_pos
                try:
                    rov_coords = [float(x) for x in rov_pos.split(',')]
                    distance_km = math.sqrt(sum([(a-r)**2 for a, r in zip(auv_coords, rov_coords)])) / 1000.0
                except:
                    distance_km = 0.0
                distances_to_rovs[rov_name] = distance_km
                distances_to_rovs[f'distance_to_{rov_name}'] = distance_km
            
            # Get distance to current ROV for metrics collection
            distance_to_current_rov_km = distances_to_rovs.get(current_rov.name, 0.0)
            
            # Find closest ROV (for potential handover decision)
            rov_names_only = ['rov_ap1', 'rov_ap2', 'rov_ap3', 'rov_ap4']
            closest_rov_name = min(rov_names_only, 
                                  key=lambda k: distances_to_rovs.get(k, float('inf')))
            closest_rov_distance = distances_to_rovs.get(closest_rov_name, float('inf'))
            
            # Collect hybrid metrics from current ROV and all alternative ROVs
            metrics = collect_hybrid_metrics(
                auv=auv,
                current_rov=current_rov,
                time_step=t,
                distance_km=distance_to_current_rov_km,
                auv_measurement=auv_measurement,
                rov_measurement=rov_measurement,
                hybrid_collection=hybrid_collection,
                all_rovs=ROVs,  # Pass all ROVs for comprehensive measurement
                distances_to_all_rovs=distances_to_rovs  # Pass distances to all ROVs
            )
            
            # Add distances to all ROVs to metrics (standardized format)
            metrics['distance_to_rov_ap1'] = distances_to_rovs.get('rov_ap1', 0.0)
            metrics['distance_to_rov_ap2'] = distances_to_rovs.get('rov_ap2', 0.0)
            metrics['distance_to_rov_ap3'] = distances_to_rovs.get('rov_ap3', 0.0)
            metrics['distance_to_rov_ap4'] = distances_to_rovs.get('rov_ap4', 0.0)
            metrics['distance_to_current_ap'] = distance_to_current_rov_km
            metrics['closest_rov'] = closest_rov_name
            metrics['closest_rov_distance'] = closest_rov_distance
            metrics['rov_positions'] = rov_positions_dict
            metrics['auv_position'] = auv_pos
            
            # Add summary information
            # NOTE: Distances are in METERS (since positions are in meters)
            print(f"  📏 Distances to ROVs:")
            print(f"     rov_ap1: {metrics['distance_to_rov_ap1']:.3f} m")
            print(f"     rov_ap2: {metrics['distance_to_rov_ap2']:.3f} m")
            print(f"     rov_ap3: {metrics['distance_to_rov_ap3']:.3f} m")
            print(f"     rov_ap4: {metrics['distance_to_rov_ap4']:.3f} m")
            print(f"     Closest: {closest_rov_name} ({closest_rov_distance:.3f} m)")
            
            # Store metrics in main_dict for saving
            if auv.name not in main_dict:
                main_dict[auv.name] = {}
            main_dict[auv.name][str(t)] = metrics
            
            print(f"  {auv.name}: Metrics collected")
            if ROV_MEASUREMENT_AVAILABLE and 'Throughput_Actual_ROV' in metrics:
                print(f"    Throughput (Actual ROV): {metrics.get('Throughput_Actual_ROV', 0):.3f} Mbps")
                print(f"    Throughput (Theoretical): {metrics.get('Throughput_Theoretical', 0):.3f} Mbps")
                if 'Throughput_Efficiency' in metrics:
                    print(f"    Efficiency: {metrics['Throughput_Efficiency']:.1f}%")
    
    print("\n" + "="*70)
    print("SAVING METRICS")
    print("="*70)
    
    try:
        from shared_result_paths import get_logs_directory, fix_file_ownership
        result_dir = get_logs_directory(file_path=__file__)
        fix_file_ownership(result_dir)
        
        if mode == '1auv':
            metrics_file = f"{result_dir}/Metrics_ROV_Measurement_1AUV.json"
            mode_str = "1 AUV"
        elif mode == '3auv':
            metrics_file = f"{result_dir}/Metrics_ROV_Measurement_3AUV.json"
            mode_str = "3 AUVs"
        else:
            metrics_file = f"{result_dir}/Metrics_ROV_Measurement.json"
            mode_str = "10 AUVs"
    except ImportError:
        # Fallback to current directory
        if mode == '1auv':
            metrics_file = "Metrics_ROV_Measurement_1AUV.json"
            mode_str = "1 AUV"
        elif mode == '3auv':
            metrics_file = "Metrics_ROV_Measurement_3AUV.json"
            mode_str = "3 AUVs"
        else:
            metrics_file = "Metrics_ROV_Measurement.json"
            mode_str = "10 AUVs"
    
    # Convert metrics to JSON-serializable format
    def convert_to_json_serializable(obj):
        """Convert NumPy types to native Python types"""
        if isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, dict):
            return {key: convert_to_json_serializable(value) for key, value in obj.items()}
        elif isinstance(obj, list):
            return [convert_to_json_serializable(item) for item in obj]
        return obj
    
    serializable_dict = convert_to_json_serializable(main_dict)
    with open(metrics_file, "w") as json_file:
        json.dump(serializable_dict, json_file, indent=4)
    
    print(f"✅ Metrics saved to {metrics_file}")
    print(f"✅ ROV MEASUREMENT ({mode_str}) complete!")
    
    print("\n" + "="*70)
    print("SIMULATION COMPLETE")
    print("="*70)
    print("\nEntering Mininet CLI...")
    print("Type 'exit' to stop the simulation")
    
    CLI(net)
    net.stop()

if __name__ == '__main__':
    setLogLevel('info')
    main()


Network Simulation with ROV-Side Measurement

This network simulation integrates both AUV-side and ROV-side metrics measurement
for comprehensive network analysis.

Usage:
    Step 1: Start controllers
        ./Controllers.sh
    
    Step 2: Run network simulation
        sudo python3 Network.py
        OR
        sudo python3 Network_all.py --project CCN_Project_ROV_Measurement --mode 1auv
"""

from mn_wifi.net import Mininet_wifi
from mininet.node import RemoteController, OVSKernelSwitch, Controller
from mininet.log import setLogLevel, info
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

# Import ROV-side measurement
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

# Import measurement modules - try from Q-Learning project first (has the latest version)
# Also try current directory in case file is copied here
sdn_module_found = False
search_paths = [
    os.path.join(parent_dir, 'CCN_Project_QLearning_Improved'),  # Latest version
    os.path.join(parent_dir, 'CCN_Project_Fuzzy'),
    os.path.join(parent_dir, 'CCN_Project_LinUCB'),
    os.path.join(parent_dir, 'CCN_Project'),
    os.path.dirname(os.path.abspath(__file__)),  # Current directory
]

for search_path in search_paths:
    if os.path.isdir(search_path) and search_path not in sys.path:
        sys.path.insert(0, search_path)
    sdn_file = os.path.join(search_path, 'SDN_metrics_measurement.py')
    if os.path.isfile(sdn_file):
        try:
            from SDN_metrics_measurement import SDNMetricsMeasurement
            sdn_module_found = True
            print(f"✓ Loaded SDN_metrics_measurement from: {search_path}")
            break
        except ImportError as e:
            continue

if not sdn_module_found:
    print("❌ Error: Could not find SDN_metrics_measurement module")
    print("   Searched in:")
    for path in search_paths:
        print(f"     - {path}")
    print("   Please ensure at least one project (CCN_Project, CCN_Project_Fuzzy, etc.) exists")
    sys.exit(1)

try:
    from CCN_Project_ROV_Measurement.ROV_metrics_measurement import ROVMetricsMeasurement
    from CCN_Project_ROV_Measurement.hybrid_measurement_example import HybridMetricsCollection
    ROV_MEASUREMENT_AVAILABLE = True
except ImportError as e:
    print(f"⚠️  Warning: ROV measurement module not available: {e}")
    print("   Continuing with AUV-side measurement only")
    ROV_MEASUREMENT_AVAILABLE = False

# Import shared modules
try:
    from shared_metrics_structure import initialize_optimal_ap_assignment, create_standard_metrics_base, merge_metrics
    from shared_config_loader import load_config, get_network_config, get_underwater_acoustic_config, get_selected_auv_1auv
    from shared_result_paths import get_logs_directory, get_images_directory, get_project_name
except ImportError:
    print("⚠️  Warning: Shared modules not available, using fallback functions")
    def initialize_optimal_ap_assignment(AUVs, init_positions, rov_positions):
        auv_ap_mapping = {}
        for _auv in AUVs:
            auv_ap_mapping[_auv.name] = 'rov_ap1'
        return auv_ap_mapping

def get_link_depth(pos1, pos2):
    """Calculate average depth between two positions"""
    try:
        z1 = float(pos1.split(',')[2]) if isinstance(pos1, str) else 0
        z2 = float(pos2.split(',')[2]) if isinstance(pos2, str) else 0
        return (z1 + z2) / 2
    except:
        return 0.0

def topology(init_pos, mode='full'):
    """Create network topology with 4 ROVs"""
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
        rov_range = 0.03
        auv_range = 0.02
        frequency_hz = 20000

    # Add controllers (use Controller for local)
    usv_mc = net.addController('usv_mc', controller=Controller, port=6653)
    rov_lc1 = net.addController('rov_lc1', controller=Controller, port=6654)
    rov_lc2 = net.addController('rov_lc2', controller=Controller, port=6655)
    rov_lc3 = net.addController('rov_lc3', controller=Controller, port=6656)
    rov_lc4 = net.addController('rov_lc4', controller=Controller, port=6657)
    
    # Add main switch
    s1 = net.addSwitch('s1')
    
    # Add ROV access points (all 4 ROVs)
    rov_ap1 = net.addAccessPoint('rov_ap1', ssid="rov1", mode="g", channel="1", 
                                position=init_pos.get('rov1', '10,10,5'), ip='10.0.0.1', range=rov_range)
    rov_ap2 = net.addAccessPoint('rov_ap2', ssid="rov2", mode="g", channel="1", 
                                position=init_pos.get('rov2', '50,50,6'), ip='10.0.0.2', range=rov_range)
    rov_ap3 = net.addAccessPoint('rov_ap3', ssid="rov3", mode="g", channel="1", 
                                position=init_pos.get('rov3', '10,50,5'), ip='10.0.0.3', range=rov_range)
    rov_ap4 = net.addAccessPoint('rov_ap4', ssid="rov4", mode="g", channel="1", 
                                position=init_pos.get('rov4', '50,10,6'), ip='10.0.0.4', range=rov_range)

    # Add AUVs based on mode (use /24 subnet mask, not /8)
    AUVs = []
    if mode == '1auv':
        # Get selected AUV from config
        try:
            config = load_config()
            selected_auv_num = get_selected_auv_1auv(config)
            auv_name = f'auv{selected_auv_num}'
            selected_auv_ip = f'10.0.0.1{selected_auv_num}/24'
            if auv_name in init_pos:
                auv = net.addStation(auv_name, ip=selected_auv_ip, 
                                   position=init_pos[auv_name], range=auv_range)
                AUVs = [auv]
            else:
                # Fallback to auv2
                auv2 = net.addStation('auv2', ip='10.0.0.12/24', 
                                     position=init_pos.get('auv2', '20,20,0'), range=auv_range)
                AUVs = [auv2]
        except:
            # Fallback to auv2
            auv2 = net.addStation('auv2', ip='10.0.0.12/24',
                                 position=init_pos.get('auv2', '20,20,0'), range=auv_range)
            AUVs = [auv2]
    elif mode == '3auv':
        for i in [1, 2, 3]:
            auv = net.addStation(f'auv{i}', ip=f'10.0.0.1{i}/24', 
                               position=init_pos.get(f'auv{i}', f'{20+i*5},{20+i*5},0'), range=auv_range)
            AUVs.append(auv)
    else:  # full mode
        for i in range(1, 11):
            auv = net.addStation(f'auv{i}', ip=f'10.0.0.1{i}/24', 
                               position=init_pos.get(f'auv{i}', f'{20+i*5},{20+i*5},0'), range=auv_range)
            AUVs.append(auv)
    
    # Set underwater acoustic propagation model parameters
    try:
        acoustic_config = get_underwater_acoustic_config(config)
        PropagationModel.depth = acoustic_config.get('depth_meters', 100)
        PropagationModel.temperature = acoustic_config.get('temperature_celsius', 10)
        PropagationModel.salinity = acoustic_config.get('salinity_psu', 35)
        PropagationModel.frequency = acoustic_config.get('frequency_hz', 20000)
    except:
        PropagationModel.depth = 100
        PropagationModel.temperature = 10
        PropagationModel.salinity = 35
        PropagationModel.frequency = frequency_hz
    PropagationModel.txpower = 14

    net.setPropagationModel(model="urick")

    info("*** Configuring Wmediumd with interference\n")
    net.configureWifiNodes()

    # Set IPs for all AUVs explicitly with interface names
    for auv in AUVs:
        auv.setIP(f'{auv.params["ip"]}', intf=f'{auv.name}-wlan0')

    # Set IPs for ROV APs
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

    # Add USV station
    usv_mc_node = net.addStation('usv_mc', mac='00:00:00:00:00:01', ip='10.0.0.100/24',
                                position=init_pos.get('usv_mc', '30,30,1'), range=0.05)

    # Connect switch to USV
    net.addLink(s1, usv_mc_node)

    ROVs = [rov_ap1, rov_ap2, rov_ap3, rov_ap4]
    CLTs = [usv_mc, rov_lc1, rov_lc2, rov_lc3, rov_lc4]

    return net, AUVs, ROVs, CLTs

def collect_hybrid_metrics(auv, current_rov, time_step, distance_km, 
                          auv_measurement, rov_measurement=None, hybrid_collection=None,
                          all_rovs=None, distances_to_all_rovs=None):
    """
    Collect metrics from both AUV and ROV sides
    
    Since metrics are measured from ROV side, we should consider all ROVs
    for comprehensive network analysis.
    
    :param auv: AUV node
    :param current_rov: Current ROV node (currently connected)
    :param time_step: Current time step
    :param distance_km: Distance to current ROV in kilometers
    :param auv_measurement: SDNMetricsMeasurement instance
    :param rov_measurement: ROVMetricsMeasurement instance (optional)
    :param hybrid_collection: HybridMetricsCollection instance (optional)
    :param all_rovs: List of all ROV nodes (optional, for multi-ROV measurement)
    :param distances_to_all_rovs: Dict of distances to all ROVs (optional)
    :return: Combined metrics dictionary
    """
    # Verify connection before measuring
    try:
        _iwconfig = auv.cmd('iwconfig')
        current_essid_match = re.search(r'ESSID:"([^"]+)"', _iwconfig)
        current_essid = current_essid_match.group(1) if current_essid_match else ''
        
        # Check if AUV is connected to the expected ROV
        expected_rov_num = current_rov.name[-1]  # Extract number from 'rov_ap1', etc.
        expected_essid = f'rov{expected_rov_num}'
        
        if current_essid != expected_essid:
            print(f"     ⚠️  WARNING: AUV connected to '{current_essid}' but expected '{expected_essid}'")
            print(f"     ⚠️  Metrics may be from wrong ROV!")
    except Exception as e:
        print(f"     ⚠️  Could not verify connection: {e}")
    
    # Collect AUV-side metrics from current ROV (always available)
    auv_metrics = auv_measurement.collect_and_log_metrics(
        station=auv,
        ap=current_rov,
        dst=current_rov,
        time=time_step,
        duration=5,  # Increased from 2 to 5 seconds for stability
        distance_km=distance_km
    )
    
    # Collect ROV-side metrics if available
    if ROV_MEASUREMENT_AVAILABLE and rov_measurement:
        try:
            print(f"\n📡 Collecting ROV-side metrics for {auv.name}...")
            
            # Collect metrics from current ROV (increased duration for stability)
            rov_metrics_current = rov_measurement.collect_metrics_at_rov(
                rov=current_rov,
                auv=auv,
                time_step=time_step,
                duration=5,  # Increased from 2 to 5 seconds for more stable measurements
                distance_km=distance_km
            )
            
            # If we have all ROVs and distances, collect metrics from alternative ROVs too
            rov_metrics_all = {'current': rov_metrics_current}
            if all_rovs and distances_to_all_rovs:
                print(f"  📊 Collecting metrics from all ROVs for comparison...")
                for rov in all_rovs:
                    if rov.name != current_rov.name:
                        rov_distance = distances_to_all_rovs.get(rov.name, float('inf'))
                        try:
                            rov_metrics_alt = rov_measurement.collect_metrics_at_rov(
                                rov=rov,
                                auv=auv,
                                time_step=time_step,
                                duration=3,  # Increased from 1 to 3 seconds for more reliable alternative measurements
                                distance_km=rov_distance
                            )
                            rov_metrics_all[rov.name] = rov_metrics_alt
                            print(f"    ✓ Collected from {rov.name} (distance: {rov_distance:.3f} km)")
                        except Exception as e:
                            print(f"    ⚠️  Could not collect from {rov.name}: {e}")
            
            # Combine current ROV metrics with AUV metrics
            combined = rov_measurement.combine_with_auv_metrics(rov_metrics_current, auv_metrics)
            
            # Add alternative ROV metrics for comparison
            if len(rov_metrics_all) > 1:
                combined['alternative_rov_metrics'] = {
                    rov_name: metrics for rov_name, metrics in rov_metrics_all.items() 
                    if rov_name != 'current'
                }
                print(f"  ✅ Collected metrics from {len(rov_metrics_all)} ROV(s)")
            
            return combined
        except Exception as e:
            print(f"⚠️  Error collecting ROV-side metrics: {e}")
            print("   Using AUV-side metrics only")
            return auv_metrics
    else:
        # Return AUV metrics only
        return auv_metrics

def main():
    """Main simulation function"""
    parser = argparse.ArgumentParser(description='Network Simulation with ROV-Side Measurement')
    parser.add_argument('--mode', choices=['full', '3auv', '1auv'], default='1auv',
                      help='Simulation mode (default: 1auv)')
    args = parser.parse_args()
    mode = args.mode
    
    print("="*70)
    print("NETWORK SIMULATION WITH HYBRID MEASUREMENT")
    print("="*70)
    print(f"Mode: {mode}")
    print(f"ROV Measurement: {'✅ Available' if ROV_MEASUREMENT_AVAILABLE else '❌ Not Available'}")
    print("="*70)
    
    # Load positions
    position_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Data', 'Position_Enhanced.json')
    with open(position_file, 'r') as f:
        positions = json.load(f)
    
    init_pos = {}
    init_pos['rov1'] = positions.get('rov_position', {}).get('rov_ap1', '10,10,5')
    init_pos['rov2'] = positions.get('rov_position', {}).get('rov_ap2', '50,50,6')
    init_pos['rov3'] = positions.get('rov_position', {}).get('rov_ap3', '10,50,5')
    init_pos['rov4'] = positions.get('rov_position', {}).get('rov_ap4', '50,10,6')
    init_pos['usv_mc'] = positions.get('usv_position', {}).get('usv_mc', '30,30,1')
    
    # Set AUV positions based on mode
    if mode == '1auv':
        try:
            config = load_config()
            selected_auv_num = get_selected_auv_1auv(config)
            auv_name = f'auv{selected_auv_num}'
            init_pos[auv_name] = positions.get('auv_position', {}).get(auv_name, {}).get('0', '20,20,0')
        except:
            init_pos['auv2'] = positions.get('auv_position', {}).get('auv2', {}).get('0', '20,20,0')
    elif mode == '3auv':
        for i in [1, 2, 3]:
            init_pos[f'auv{i}'] = positions.get('auv_position', {}).get(f'auv{i}', {}).get('0', f'{20+i*5},{20+i*5},0')
    else:
        for i in range(1, 11):
            init_pos[f'auv{i}'] = positions.get('auv_position', {}).get(f'auv{i}', {}).get('0', f'{20+i*5},{20+i*5},0')
    
    # Create network
    net, AUVs, ROVs, CLTs = topology(init_pos, mode)
    
    # Build and start network
    info('*** Building network...\n')
    net.build()
    info('*** Starting network...\n')
    net.start()
    
    # Disable firewall
    for _auv in AUVs:
        _auv.cmd("sudo ufw disable")
    for _rov in ROVs:
        _rov.cmd("sudo ufw disable")
    
    # CRITICAL: Start mobility to enable position updates and auto-association
    print("\n" + "="*60)
    print("STARTING MOBILITY")
    print("="*60)
    net.startMobility(time=0)
    time.sleep(2)  # Wait for mobility to initialize
    
    # Force initial optimal AP assignment (AUVs may not be connected yet)
    print("\n" + "="*60)
    print("FORCING INITIAL AP ASSIGNMENT")
    print("="*60)
    
    # Calculate optimal AP for each AUV based on initial positions
    from shared_metrics_structure import initialize_optimal_ap_assignment
    auv_init_positions = {auv.name: init_pos.get(auv.name, '20,20,0') for auv in AUVs}
    rov_positions = {rov.name: init_pos.get(f'rov{rov.name[-1]}', '10,10,5') for rov in ROVs}
    auv_ap_mapping = initialize_optimal_ap_assignment(AUVs, auv_init_positions, rov_positions)
    
    # Force connection to optimal AP
    for _auv in AUVs:
        optimal_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
        print(f"  🔄 {_auv.name}: Connecting to {optimal_ap}...")
        
        # Extract ROV number from AP name (rov_ap1 -> rov1, rov_ap2 -> rov2, etc.)
        rov_num = optimal_ap[-1]  # Get last character
        essid = f'rov{rov_num}'
        
        # Force connection
        _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid off')
        time.sleep(0.3)
        _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid {essid}')
        time.sleep(0.5)
    
    time.sleep(3)  # Wait for all connections to stabilize
    print("="*60 + "\n")
    
    # Initialize measurement modules
    auv_measurement = SDNMetricsMeasurement()
    rov_measurement = None
    hybrid_collection = None
    
    if ROV_MEASUREMENT_AVAILABLE:
        try:
            rov_measurement = ROVMetricsMeasurement()
            hybrid_collection = HybridMetricsCollection()
            print("✅ ROV measurement modules initialized")
        except Exception as e:
            print(f"⚠️  Could not initialize ROV measurement: {e}")
    
    # Determine simulation duration from position file (same as Q-Learning)
    try:
        from shared_config_loader import get_time_steps_from_config
        config = load_config()
        duration = get_time_steps_from_config(positions, mode, config)
        print(f"📊 Simulation will run for {duration} time steps")
    except ImportError:
        # Fallback: determine duration dynamically from position file
        if mode == '1auv':
            try:
                config = load_config()
                selected_auv_num = get_selected_auv_1auv(config)
                selected_auv_name = f'auv{selected_auv_num}'
            except:
                selected_auv_name = 'auv2'
            auv_timesteps = list(positions.get('auv_position', {}).get(selected_auv_name, {}).keys())
        elif mode == '3auv':
            auv_timesteps = list(positions.get('auv_position', {}).get('auv1', {}).keys())
        else:
            auv_timesteps = list(positions.get('auv_position', {}).get('auv1', {}).keys())
        available_timesteps = sorted([int(ts) for ts in auv_timesteps if ts != "0"])
        duration = max(available_timesteps) + 1 if available_timesteps else 10
        print(f"📊 Available time steps in position file: {len(available_timesteps)} (steps {min(available_timesteps) if available_timesteps else 0}-{max(available_timesteps) if available_timesteps else 0})")
        print(f"📊 Simulation will run for {duration} time steps")
    
    # Initialize metrics dictionary to store all collected metrics
    main_dict = {}
    
    # Simulation loop
    print("\n" + "="*70)
    print("SIMULATION LOOP")
    print("="*70)
    
    for t in range(duration):
        print(f"\n⏱️  Time Step {t}")
        print("-"*70)
        
        # Update AUV positions for this time step
        for auv in AUVs:
            # Get position for this time step
            auv_name = auv.name
            try:
                if mode == '1auv':
                    try:
                        config = load_config()
                        selected_auv_num = get_selected_auv_1auv(config)
                        selected_auv_name = f'auv{selected_auv_num}'
                    except:
                        selected_auv_name = 'auv2'
                    if auv_name == selected_auv_name:
                        position_str = positions.get('auv_position', {}).get(auv_name, {}).get(str(t), init_pos.get(auv_name, '20,20,0'))
                elif mode == '3auv':
                    if auv_name in ['auv1', 'auv2', 'auv3']:
                        position_str = positions.get('auv_position', {}).get(auv_name, {}).get(str(t), init_pos.get(auv_name, '20,20,0'))
                    else:
                        continue
                else:
                    position_str = positions.get('auv_position', {}).get(auv_name, {}).get(str(t), init_pos.get(auv_name, '20,20,0'))
                
                # Update position
                auv.params['position'] = position_str
                coords = [float(x) for x in position_str.split(',')]
                net.setMobilityModel(time=t, model='RandomWayPoint', node=auv, x=coords[0], y=coords[1], z=coords[2])
            except Exception as e:
                print(f"  ⚠️  Could not update position for {auv_name}: {e}")
                # Use default position
                auv.params['position'] = init_pos.get(auv_name, '20,20,0')
        
        # Wait a bit for positions to update
        time.sleep(0.5)
        
        for auv in AUVs:
            # Get current AP from ESSID (same approach as Q-Learning project)
            _iwconfig = auv.cmd('iwconfig')
            essid_match = re.search(r'ESSID:"([^"]+)"', _iwconfig)
            current_essid = essid_match.group(1) if essid_match else ''
            
            # If ESSID is empty, try to reconnect
            if not current_essid or current_essid == '':
                print(f"  ⚠️  {auv.name} not connected (ESSID empty), attempting to connect...")
                # Try to connect to closest ROV
                auv_pos = auv.params.get('position', '0,0,0')
                try:
                    auv_coords = [float(x) for x in auv_pos.split(',')]
                except:
                    auv_coords = [20.0, 20.0, 0.0]
                
                # Find closest ROV
                min_dist = float('inf')
                closest_rov_idx = 0
                for i, rov in enumerate(ROVs):
                    rov_pos = rov.params.get('position', '0,0,0')
                    try:
                        rov_coords = [float(x) for x in rov_pos.split(',')]
                        dist = math.sqrt(sum([(a-r)**2 for a, r in zip(auv_coords, rov_coords)]))
                        if dist < min_dist:
                            min_dist = dist
                            closest_rov_idx = i
                    except:
                        pass
                
                # Connect to closest ROV
                rov_num = closest_rov_idx + 1
                essid = f'rov{rov_num}'
                auv.cmd(f'iwconfig {auv.name}-wlan0 essid off')
                time.sleep(0.3)
                auv.cmd(f'iwconfig {auv.name}-wlan0 essid {essid}')
                time.sleep(1)  # Wait for connection
                current_essid = essid
                print(f"  ✅ Connected {auv.name} to {essid}")
            
            # Find current ROV by mapping ESSID to ROV index (same as Q-Learning)
            current_rov = None
            if current_essid == 'rov1':
                current_rov = ROVs[0] if len(ROVs) > 0 else None
            elif current_essid == 'rov2':
                current_rov = ROVs[1] if len(ROVs) > 1 else None
            elif current_essid == 'rov3':
                current_rov = ROVs[2] if len(ROVs) > 2 else None
            elif current_essid == 'rov4':
                current_rov = ROVs[3] if len(ROVs) > 3 else None
            else:
                current_rov = ROVs[0] if len(ROVs) > 0 else None  # Default to first ROV
            
            if not current_rov:
                current_rov = ROVs[0] if len(ROVs) > 0 else None  # Fallback
            
            # Calculate distances to ALL ROVs (important for ROV-side measurement)
            auv_pos = auv.params.get('position', '0,0,0')
            
            # If position is invalid, try to get from position file
            if auv_pos == '0,0,0' or not auv_pos:
                try:
                    if mode == '1auv':
                        try:
                            config = load_config()
                            selected_auv_num = get_selected_auv_1auv(config)
                            selected_auv_name = f'auv{selected_auv_num}'
                        except:
                            selected_auv_name = 'auv2'
                        if auv.name == selected_auv_name:
                            auv_pos = positions.get('auv_position', {}).get(auv.name, {}).get(str(t), '20,20,0')
                    else:
                        auv_pos = positions.get('auv_position', {}).get(auv.name, {}).get(str(t), '20,20,0')
                    auv.params['position'] = auv_pos
                except:
                    auv_pos = '20,20,0'  # Default fallback
                    auv.params['position'] = auv_pos
            
            try:
                auv_coords = [float(x) for x in auv_pos.split(',')]
            except:
                auv_coords = [20.0, 20.0, 0.0]  # Use reasonable default instead of 0,0,0
                auv_pos = '20,20,0'
                auv.params['position'] = auv_pos
            
            # Calculate distance to each ROV
            distances_to_rovs = {}
            rov_positions_dict = {}
            for i, rov in enumerate(ROVs):
                rov_name = rov.name
                rov_pos = rov.params.get('position', '0,0,0')
                rov_positions_dict[rov_name] = rov_pos
                try:
                    rov_coords = [float(x) for x in rov_pos.split(',')]
                    distance_km = math.sqrt(sum([(a-r)**2 for a, r in zip(auv_coords, rov_coords)])) / 1000.0
                except:
                    distance_km = 0.0
                distances_to_rovs[rov_name] = distance_km
                distances_to_rovs[f'distance_to_{rov_name}'] = distance_km
            
            # Get distance to current ROV for metrics collection
            distance_to_current_rov_km = distances_to_rovs.get(current_rov.name, 0.0)
            
            # Find closest ROV (for potential handover decision)
            rov_names_only = ['rov_ap1', 'rov_ap2', 'rov_ap3', 'rov_ap4']
            closest_rov_name = min(rov_names_only, 
                                  key=lambda k: distances_to_rovs.get(k, float('inf')))
            closest_rov_distance = distances_to_rovs.get(closest_rov_name, float('inf'))
            
            # Collect hybrid metrics from current ROV and all alternative ROVs
            metrics = collect_hybrid_metrics(
                auv=auv,
                current_rov=current_rov,
                time_step=t,
                distance_km=distance_to_current_rov_km,
                auv_measurement=auv_measurement,
                rov_measurement=rov_measurement,
                hybrid_collection=hybrid_collection,
                all_rovs=ROVs,  # Pass all ROVs for comprehensive measurement
                distances_to_all_rovs=distances_to_rovs  # Pass distances to all ROVs
            )
            
            # Add distances to all ROVs to metrics (standardized format)
            metrics['distance_to_rov_ap1'] = distances_to_rovs.get('rov_ap1', 0.0)
            metrics['distance_to_rov_ap2'] = distances_to_rovs.get('rov_ap2', 0.0)
            metrics['distance_to_rov_ap3'] = distances_to_rovs.get('rov_ap3', 0.0)
            metrics['distance_to_rov_ap4'] = distances_to_rovs.get('rov_ap4', 0.0)
            metrics['distance_to_current_ap'] = distance_to_current_rov_km
            metrics['closest_rov'] = closest_rov_name
            metrics['closest_rov_distance'] = closest_rov_distance
            metrics['rov_positions'] = rov_positions_dict
            metrics['auv_position'] = auv_pos
            
            # Add summary information
            # NOTE: Distances are in METERS (since positions are in meters)
            print(f"  📏 Distances to ROVs:")
            print(f"     rov_ap1: {metrics['distance_to_rov_ap1']:.3f} m")
            print(f"     rov_ap2: {metrics['distance_to_rov_ap2']:.3f} m")
            print(f"     rov_ap3: {metrics['distance_to_rov_ap3']:.3f} m")
            print(f"     rov_ap4: {metrics['distance_to_rov_ap4']:.3f} m")
            print(f"     Closest: {closest_rov_name} ({closest_rov_distance:.3f} m)")
            
            # Store metrics in main_dict for saving
            if auv.name not in main_dict:
                main_dict[auv.name] = {}
            main_dict[auv.name][str(t)] = metrics
            
            print(f"  {auv.name}: Metrics collected")
            if ROV_MEASUREMENT_AVAILABLE and 'Throughput_Actual_ROV' in metrics:
                print(f"    Throughput (Actual ROV): {metrics.get('Throughput_Actual_ROV', 0):.3f} Mbps")
                print(f"    Throughput (Theoretical): {metrics.get('Throughput_Theoretical', 0):.3f} Mbps")
                if 'Throughput_Efficiency' in metrics:
                    print(f"    Efficiency: {metrics['Throughput_Efficiency']:.1f}%")
    
    print("\n" + "="*70)
    print("SAVING METRICS")
    print("="*70)
    
    try:
        from shared_result_paths import get_logs_directory, fix_file_ownership
        result_dir = get_logs_directory(file_path=__file__)
        fix_file_ownership(result_dir)
        
        if mode == '1auv':
            metrics_file = f"{result_dir}/Metrics_ROV_Measurement_1AUV.json"
            mode_str = "1 AUV"
        elif mode == '3auv':
            metrics_file = f"{result_dir}/Metrics_ROV_Measurement_3AUV.json"
            mode_str = "3 AUVs"
        else:
            metrics_file = f"{result_dir}/Metrics_ROV_Measurement.json"
            mode_str = "10 AUVs"
    except ImportError:
        # Fallback to current directory
        if mode == '1auv':
            metrics_file = "Metrics_ROV_Measurement_1AUV.json"
            mode_str = "1 AUV"
        elif mode == '3auv':
            metrics_file = "Metrics_ROV_Measurement_3AUV.json"
            mode_str = "3 AUVs"
        else:
            metrics_file = "Metrics_ROV_Measurement.json"
            mode_str = "10 AUVs"
    
    # Convert metrics to JSON-serializable format
    def convert_to_json_serializable(obj):
        """Convert NumPy types to native Python types"""
        if isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, dict):
            return {key: convert_to_json_serializable(value) for key, value in obj.items()}
        elif isinstance(obj, list):
            return [convert_to_json_serializable(item) for item in obj]
        return obj
    
    serializable_dict = convert_to_json_serializable(main_dict)
    with open(metrics_file, "w") as json_file:
        json.dump(serializable_dict, json_file, indent=4)
    
    print(f"✅ Metrics saved to {metrics_file}")
    print(f"✅ ROV MEASUREMENT ({mode_str}) complete!")
    
    print("\n" + "="*70)
    print("SIMULATION COMPLETE")
    print("="*70)
    print("\nEntering Mininet CLI...")
    print("Type 'exit' to stop the simulation")
    
    CLI(net)
    net.stop()

if __name__ == '__main__':
    setLogLevel('info')
    main()
