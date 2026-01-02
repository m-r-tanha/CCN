#!/usr/bin/env python3
"""
Network Simulation with LinUCB Handover and ROV-Side Measurement

This network simulation integrates LinUCB handover decisions with ROV-side
(base station) metrics measurement for comprehensive network analysis.

Usage:
    Step 1: Start controllers
        ./Controllers.sh
    
    Step 2: Run network simulation
        sudo python3 Network.py --mode 1auv
        OR
        sudo python3 Network_all.py --project CCN_Project_LinUCB_BSC_Side --mode 1auv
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

# Import LinUCB handover controller
from linucb_handover import LinUCBHandover

# Import ROV-side measurement
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

# Import measurement modules
sdn_module_found = False
search_paths = [
    os.path.join(parent_dir, 'CCN_Project_QLearning_Improved'),
    os.path.join(parent_dir, 'CCN_Project_Fuzzy'),
    os.path.join(parent_dir, 'CCN_Project_LinUCB'),
    os.path.join(parent_dir, 'CCN_Project'),
    os.path.dirname(os.path.abspath(__file__)),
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
    sys.exit(1)

try:
    from ROV_metrics_measurement import ROVMetricsMeasurement
    ROV_MEASUREMENT_AVAILABLE = True
except ImportError as e:
    print(f"⚠️  Warning: ROV measurement module not available: {e}")
    ROV_MEASUREMENT_AVAILABLE = False

# Import shared modules
try:
    from shared_metrics_structure import initialize_optimal_ap_assignment, create_standard_metrics_base, merge_metrics, calculate_distance_3d
    from shared_print_format import print_time_step_header, print_processing_auv, print_auv_summary, print_handover_notification
    from shared_position_loader import load_positions
    from shared_result_paths import get_logs_directory, get_images_directory, fix_file_ownership
except ImportError:
    def calculate_distance_3d(pos1, pos2):
        try:
            x1, y1, z1 = map(float, pos1.split(','))
            x2, y2, z2 = map(float, pos2.split(','))
            return math.sqrt((x2-x1)**2 + (y2-y1)**2 + (z2-z1)**2)
        except:
            return 0.0
    def print_time_step_header(t):
        print(f"\n{'='*60}")
        print(f"TIME STEP {t}")
        print(f"{'='*60}")
    def print_processing_auv(auv_name):
        print(f"\n  Processing {auv_name}...")
    def print_auv_summary(auv_name, metrics):
        print(f"  {auv_name} summary: {metrics.get('current_ap', 'unknown')}")
    def print_handover_notification(auv_name, old_ap, new_ap, method):
        print(f"  🔄 {method}: {auv_name} {old_ap} → {new_ap}")
    def load_positions():
        position_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Data', 'Position_Enhanced.json')
        with open(position_file, 'r') as f:
            return json.load(f)
    def get_logs_directory(file_path=None):
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_name = os.path.basename(script_dir)
        workspace_root = os.path.dirname(script_dir)
        return os.path.join(workspace_root, 'Results', 'logs', project_name)
    def get_images_directory(file_path=None):
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_name = os.path.basename(script_dir)
        workspace_root = os.path.dirname(script_dir)
        return os.path.join(workspace_root, 'Results', 'images', project_name)
    def fix_file_ownership(directory):
        pass

def topology(init_pos, mode):
    """Create network topology"""
    net = Mininet_wifi(controller=Controller, link=TCLink)
    
    # Create switch
    s1 = net.addSwitch('s1', cls=OVSKernelSwitch)
    
    # Create controllers
    usv_mc = net.addController('usv_mc', controller=Controller, ip='127.0.0.1', port=6653)
    rov_lc1 = net.addController('rov_lc1', controller=Controller, ip='127.0.0.1', port=6654)
    rov_lc2 = net.addController('rov_lc2', controller=Controller, ip='127.0.0.1', port=6655)
    rov_lc3 = net.addController('rov_lc3', controller=Controller, ip='127.0.0.1', port=6656)
    rov_lc4 = net.addController('rov_lc4', controller=Controller, ip='127.0.0.1', port=6657)
    
    # Create ROV APs
    rov_ap1 = net.addAccessPoint('rov_ap1', cls=OVSKernelAP, ssid='rov1', mode='g', channel='1',
                                position=init_pos.get('rov1', '10,10,5'), range=100)
    rov_ap2 = net.addAccessPoint('rov_ap2', cls=OVSKernelAP, ssid='rov2', mode='g', channel='6',
                                position=init_pos.get('rov2', '50,50,6'), range=100)
    rov_ap3 = net.addAccessPoint('rov_ap3', cls=OVSKernelAP, ssid='rov3', mode='g', channel='11',
                                position=init_pos.get('rov3', '10,50,5'), range=100)
    rov_ap4 = net.addAccessPoint('rov_ap4', cls=OVSKernelAP, ssid='rov4', mode='g', channel='1',
                                position=init_pos.get('rov4', '50,10,6'), range=100)
    
    # Create AUVs based on mode
    AUVs = []
    if mode == '1auv':
        try:
            from shared_config_loader import get_selected_auv_1auv
            selected_auv_num = get_selected_auv_1auv()
        except:
            selected_auv_num = 2
        auv_name = f'auv{selected_auv_num}'
        auv_pos = init_pos.get(auv_name, '20,20,0')
        AUVs.append(net.addStation(auv_name, mac=f'00:00:00:00:00:{selected_auv_num:02d}',
                                  ip=f'10.0.0.{100+selected_auv_num}/24',
                                  position=auv_pos, range=0.05))
    elif mode == '3auv':
        for i in [1, 2, 3]:
            auv_name = f'auv{i}'
            auv_pos = init_pos.get(auv_name, f'{20+i*5},{20+i*5},0')
            AUVs.append(net.addStation(auv_name, mac=f'00:00:00:00:00:{i:02d}',
                                      ip=f'10.0.0.{100+i}/24',
                                      position=auv_pos, range=0.05))
    else:  # full mode
        for i in range(1, 11):
            auv_name = f'auv{i}'
            auv_pos = init_pos.get(auv_name, f'{20+i*5},{20+i*5},0')
            AUVs.append(net.addStation(auv_name, mac=f'00:00:00:00:00:{i:02d}',
                                      ip=f'10.0.0.{100+i}/24',
                                      position=auv_pos, range=0.05))
    
    # Configure propagation model (underwater acoustic)
    try:
        config_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Data', 'config.json')
        with open(config_file, 'r') as f:
            config = json.load(f)
        acoustic_config = config.get('acoustic_propagation', {})
        PropagationModel.depth = acoustic_config.get('depth_m', 100)
        PropagationModel.temperature = acoustic_config.get('temperature_c', 10)
        PropagationModel.salinity = acoustic_config.get('salinity_psu', 35)
        PropagationModel.frequency = acoustic_config.get('frequency_hz', 20000)
    except:
        PropagationModel.depth = 100
        PropagationModel.temperature = 10
        PropagationModel.salinity = 35
        PropagationModel.frequency = 20000
    PropagationModel.txpower = 14
    
    net.setPropagationModel(model="urick")
    net.configureWifiNodes()
    
    # Set IPs
    for auv in AUVs:
        auv.setIP(f'{auv.params["ip"]}', intf=f'{auv.name}-wlan0')
    
    rov_ap1.setIP('10.0.0.1/24', intf='rov_ap1-wlan1')
    rov_ap2.setIP('10.0.0.2/24', intf='rov_ap2-wlan1')
    rov_ap3.setIP('10.0.0.3/24', intf='rov_ap3-wlan1')
    rov_ap4.setIP('10.0.0.4/24', intf='rov_ap4-wlan1')
    
    # Links
    for auv in AUVs:
        net.addLink(auv, rov_ap1)
        net.addLink(auv, rov_ap2)
        net.addLink(auv, rov_ap3)
        net.addLink(auv, rov_ap4)
    
    net.addLink(rov_ap1, s1)
    net.addLink(rov_ap2, s1)
    net.addLink(rov_ap3, s1)
    net.addLink(rov_ap4, s1)
    
    usv_mc_node = net.addStation('usv_mc', mac='00:00:00:00:00:01', ip='10.0.0.100/24',
                                position=init_pos.get('usv_mc', '30,30,1'), range=0.05)
    net.addLink(s1, usv_mc_node)
    
    ROVs = [rov_ap1, rov_ap2, rov_ap3, rov_ap4]
    CLTs = [usv_mc, rov_lc1, rov_lc2, rov_lc3, rov_lc4]
    
    return net, AUVs, ROVs, CLTs

def perform_handover(net, auv, old_ap_name, new_ap_name):
    """Perform handover from old AP to new AP"""
    try:
        # Map AP names to ESSIDs
        ap_to_essid = {
            'rov_ap1': 'rov1',
            'rov_ap2': 'rov2',
            'rov_ap3': 'rov3',
            'rov_ap4': 'rov4'
        }
        new_essid = ap_to_essid.get(new_ap_name, new_ap_name)
        
        # Disconnect from old AP
        auv.cmd('iwconfig {} essid off'.format(auv.name + '-wlan0'))
        time.sleep(0.5)
        
        # Connect to new AP
        auv.cmd('iwconfig {} essid {}'.format(auv.name + '-wlan0', new_essid))
        time.sleep(1.0)
        
        # Verify connection
        _iwconfig = auv.cmd('iwconfig')
        if new_essid in _iwconfig:
            return True
        return False
    except Exception as e:
        print(f"    ⚠️  Handover error: {e}")
        return False

def collect_rov_side_metrics(auv, current_rov, time_step, distance_km, SDNmm, all_rovs=None, distances_to_all_rovs=None):
    """
    Collect ROV-side metrics using theoretical/estimated calculations
    
    Metrics calculation:
    - Throughput: Theoretical (calculated using Shannon-Hartley)
    - Packet Loss: Estimated from ping
    - BER: Estimated from packet loss
    - Signal Strength: ROV receives from AUV (from iwconfig at ROV)
    """
    metrics = {}
    
    print(f"\n    📊 Collecting ROV-Side Metrics (Theoretical/Estimated):")
    print(f"       ROV: {current_rov.name}, AUV: {auv.name}, Distance: {distance_km:.3f} km")
    
    try:
        # 1. Signal Strength: ROV receives from AUV (from ROV's iwconfig)
        try:
            rov_iwconfig = current_rov.cmd('iwconfig')
            signal_match = re.search(r'Signal level=(-?[\d]+ dBm)', rov_iwconfig)
            if signal_match:
                metrics['Signal_Level'] = signal_match.group(1)
                print(f"    📡 Signal Strength: {signal_match.group(1)} (from ROV iwconfig)")
            else:
                # Calculate theoretical signal strength if not available
                tx_power_dbm = 180.0  # Underwater acoustic TX power
                frequency_hz = 20000  # 20 KHz
                received_signal_dbm, _, _ = SDNmm.calculate_received_signal_strength(
                    tx_power_dbm, frequency_hz, distance_km
                )
                metrics['Signal_Level'] = f"{received_signal_dbm:.1f} dBm"
                print(f"    📡 Signal Strength: {received_signal_dbm:.1f} dBm (theoretical)")
        except Exception as e:
            print(f"    ⚠️  Error getting signal strength: {e}")
            metrics['Signal_Level'] = '-100 dBm'
            print(f"    📡 Signal Strength: -100 dBm (fallback)")
        
        # 2. Throughput: Theoretical (calculated)
        try:
            tx_power_dbm = 180.0  # Underwater acoustic TX power
            frequency_hz = 20000  # 20 KHz
            theoretical_throughput = SDNmm.calculate_theoretical_throughput(
                tx_power_dbm=tx_power_dbm,
                frequency_hz=frequency_hz,
                distance_km=distance_km
            )
            metrics['Throughput'] = theoretical_throughput
            throughput_kbps = theoretical_throughput * 1000.0  # Convert to kbps
            print(f"    📊 Throughput: {throughput_kbps:.3f} kbps (theoretical, Shannon-Hartley)")
        except Exception as e:
            print(f"    ⚠️  Error calculating theoretical throughput: {e}")
            metrics['Throughput'] = 0.0
            print(f"    📊 Throughput: 0.0 Mbps (fallback)")
        
        # 3. Packet Loss: Estimated from ping (ROV pings AUV)
        try:
            # Get AUV IP
            auv_ifconfig = auv.cmd('ifconfig')
            auv_ip = SDNmm.return_IP(auv, auv_ifconfig)
            if auv_ip and auv_ip != '0':
                packet_loss = SDNmm.measure_packet_loss(
                    src=current_rov,
                    dst=auv,
                    count=10,
                    distance_km=distance_km
                )
                metrics['Packet_Loss'] = packet_loss
                print(f"    📦 Packet Loss: {packet_loss:.2f}% (estimated from ping)")
            else:
                # Fallback: estimate from SNR
                signal_str = metrics.get('Signal_Level', '-100 dBm')
                try:
                    signal_dbm = float(signal_str.replace(' dBm', '').strip())
                    # Estimate SNR (signal - noise_floor, noise_floor ~ -90 dBm for underwater)
                    snr_db = signal_dbm - (-90.0)
                    packet_loss = SDNmm.calculate_packet_loss_from_snr(snr_db)
                    metrics['Packet_Loss'] = packet_loss
                    print(f"    📦 Packet Loss: {packet_loss:.2f}% (estimated from SNR)")
                except:
                    metrics['Packet_Loss'] = 50.0
                    print(f"    📦 Packet Loss: 50.0% (fallback)")
        except Exception as e:
            print(f"    ⚠️  Error measuring packet loss: {e}")
            # Fallback: estimate from SNR
            try:
                signal_str = metrics.get('Signal_Level', '-100 dBm')
                signal_dbm = float(signal_str.replace(' dBm', '').strip())
                snr_db = signal_dbm - (-90.0)
                packet_loss = SDNmm.calculate_packet_loss_from_snr(snr_db)
                metrics['Packet_Loss'] = packet_loss
                print(f"    📦 Packet Loss: {packet_loss:.2f}% (estimated from SNR, fallback)")
            except:
                metrics['Packet_Loss'] = 50.0
                print(f"    📦 Packet Loss: 50.0% (fallback)")
        
        # 4. BER: Estimated from packet loss
        try:
            packet_loss_percent = metrics.get('Packet_Loss', 50.0)
            # Simple estimation: BER ≈ packet_loss / packet_size_in_bits
            # For 8000-bit packets: BER ≈ packet_loss_percent / 100 / 8000
            packet_loss_ratio = packet_loss_percent / 100.0
            # More accurate: BER from packet loss assuming independent bit errors
            # packet_loss = 1 - (1 - BER)^packet_size
            # Solving for BER: BER ≈ packet_loss / packet_size (for small BER)
            packet_size_bits = 8000
            if packet_loss_ratio < 0.01:
                ber = packet_loss_ratio / packet_size_bits
            else:
                # For higher packet loss, use approximation
                ber = min(1.0, packet_loss_ratio / packet_size_bits * 10)
            metrics['BER'] = ber
            print(f"    🔍 BER: {ber:.6f} (estimated from packet loss)")
        except Exception as e:
            print(f"    ⚠️  Error estimating BER: {e}")
            metrics['BER'] = 0.01
            print(f"    🔍 BER: 0.01 (fallback)")
        
        # 5. Latency: Estimate from ping (one-way from ROV to AUV)
        try:
            auv_ifconfig = auv.cmd('ifconfig')
            auv_ip = SDNmm.return_IP(auv, auv_ifconfig)
            if auv_ip and auv_ip != '0':
                # Ping from ROV to AUV
                ping_result = current_rov.cmd(f'ping -c 5 -W 1 {auv_ip} 2>&1')
                # Extract average RTT
                rtt_match = re.search(r'min/avg/max[^=]*=\s*([\d.]+)/([\d.]+)/([\d.]+)', ping_result)
                if rtt_match:
                    avg_rtt = float(rtt_match.group(2))
                    # One-way latency ≈ RTT / 2
                    metrics['Latency'] = avg_rtt / 2.0
                    print(f"    ⏱️  Latency: {avg_rtt/2.0:.2f} ms (one-way, estimated from ping RTT)")
                else:
                    # Estimate from distance (acoustic propagation ~1500 m/s)
                    speed_of_sound = 1500.0  # m/s
                    distance_m = distance_km * 1000.0
                    metrics['Latency'] = (distance_m / speed_of_sound) * 1000.0  # Convert to ms
                    print(f"    ⏱️  Latency: {metrics['Latency']:.2f} ms (estimated from distance)")
            else:
                # Estimate from distance
                speed_of_sound = 1500.0  # m/s
                distance_m = distance_km * 1000.0
                metrics['Latency'] = (distance_m / speed_of_sound) * 1000.0  # Convert to ms
                print(f"    ⏱️  Latency: {metrics['Latency']:.2f} ms (estimated from distance)")
        except Exception as e:
            print(f"    ⚠️  Error measuring latency: {e}")
            # Estimate from distance
            speed_of_sound = 1500.0  # m/s
            distance_m = distance_km * 1000.0
            metrics['Latency'] = (distance_m / speed_of_sound) * 1000.0  # Convert to ms
            print(f"    ⏱️  Latency: {metrics['Latency']:.2f} ms (estimated from distance, fallback)")
        
        # 6. Link Quality: Extract from ROV's iwconfig
        try:
            rov_iwconfig = current_rov.cmd('iwconfig')
            link_quality_match = re.search(r'Link Quality=([\d/]+)', rov_iwconfig)
            if link_quality_match:
                metrics['Link_Quality'] = link_quality_match.group(1)
            else:
                metrics['Link_Quality'] = '0/70'
        except:
            metrics['Link_Quality'] = '0/70'
        
        # Collect from alternative ROVs for comparison
        if all_rovs and distances_to_all_rovs:
            alternative_metrics = {}
            for rov in all_rovs:
                if rov.name != current_rov.name:
                    rov_distance = distances_to_all_rovs.get(rov.name, float('inf'))
                    rov_distance_km = rov_distance / 1000.0  # Convert meters to km
                    try:
                        # Calculate theoretical metrics for alternative ROV
                        alt_metrics = {}
                        
                        # Signal strength (theoretical)
                        tx_power_dbm = 180.0
                        frequency_hz = 20000
                        received_signal_dbm, _, _ = SDNmm.calculate_received_signal_strength(
                            tx_power_dbm, frequency_hz, rov_distance_km
                        )
                        alt_metrics['Signal_Level'] = f"{received_signal_dbm:.1f} dBm"
                        
                        # Theoretical throughput
                        alt_metrics['Throughput'] = SDNmm.calculate_theoretical_throughput(
                            tx_power_dbm=tx_power_dbm,
                            frequency_hz=frequency_hz,
                            distance_km=rov_distance_km
                        )
                        
                        # Estimated packet loss
                        alt_metrics['Packet_Loss'] = SDNmm.measure_packet_loss(
                            src=rov,
                            dst=auv,
                            count=5,
                            distance_km=rov_distance_km
                        )
                        
                        # Estimated BER from packet loss
                        packet_loss_percent = alt_metrics['Packet_Loss']
                        packet_loss_ratio = packet_loss_percent / 100.0
                        packet_size_bits = 8000
                        if packet_loss_ratio < 0.01:
                            ber = packet_loss_ratio / packet_size_bits
                        else:
                            ber = min(1.0, packet_loss_ratio / packet_size_bits * 10)
                        alt_metrics['BER'] = ber
                        
                        alternative_metrics[rov.name] = alt_metrics
                    except Exception as e:
                        print(f"    ⚠️  Could not calculate metrics for {rov.name}: {e}")
            
            if alternative_metrics:
                metrics['alternative_rov_metrics'] = alternative_metrics
        
        # Mark as ROV-side theoretical/estimated metrics
        metrics['ROV_Side_Measurement'] = True
        metrics['Measurement_Type'] = 'Theoretical_Estimated'  # Indicates theoretical/estimated, not actual
        
    except Exception as e:
        print(f"⚠️  Error collecting ROV-side metrics: {e}")
        metrics['ROV_Side_Measurement'] = False
        metrics['Measurement_Type'] = 'Error'
    
    return metrics

def retrieve_info_linucb_rov_side(SDNmm, _auv, ROVs, rov_positions, auv_position, 
                                  linucb_controller, auv_ap_mapping, t):
    """Retrieve network info using ROV-side metrics and make LinUCB decision"""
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
    
    # Get AUV position
    if not auv_position:
        try:
            auv_position = _auv.params.get('position', '0,0,0')
        except:
            auv_position = '0,0,0'
    
    # Calculate distances to all ROVs
    distances_to_all_rovs = {}
    for i, rov in enumerate(ROVs):
        rov_name = f'rov_ap{i+1}'
        rov_pos = rov_positions.get(rov_name, '0,0,0')
        distances_to_all_rovs[rov_name] = calculate_distance_3d(auv_position, rov_pos)
    
    distance_to_current = distances_to_all_rovs.get(current_ap_name, 0.0)
    distance_to_current_km = distance_to_current / 1000.0
    
    # Collect ROV-side metrics (theoretical/estimated)
    current_metrics = collect_rov_side_metrics(
        _auv, current_rov, t, distance_to_current_km,
        SDNmm, ROVs, distances_to_all_rovs
    )
    
    # Add base information
    current_metrics.update({
        'AUV_ID': _auv.name,
        'node': _auv.name,
        'Timestamp': t,
        'time': t,
        'position': auv_position,
        'current_ap': current_ap_name,
        'distance_to_current_ap': distance_to_current,
        'distance_to_current_ap_km': distance_to_current_km,
    })
    
    # Add distances to all ROVs
    for rov_name, dist in distances_to_all_rovs.items():
        current_metrics[f'distance_to_{rov_name}'] = dist
        current_metrics[f'distance_to_{rov_name}_km'] = dist / 1000.0
    
    # Find best alternative AP based on distance
    alternative_ap_name = None
    alternative_distance = float('inf')
    for rov_name, dist in distances_to_all_rovs.items():
        if rov_name != current_ap_name and dist < alternative_distance:
            alternative_distance = dist
            alternative_ap_name = rov_name
    
    if not alternative_ap_name:
        alternative_ap_name = 'rov_ap2' if current_ap_name != 'rov_ap2' else 'rov_ap1'
    
    # Collect alternative AP metrics for reward computation when handover is chosen
    distance_to_alternative = distances_to_all_rovs.get(alternative_ap_name, float('inf'))
    distance_to_alternative_km = distance_to_alternative / 1000.0
    alternative_rov = None
    for i, rov in enumerate(ROVs):
        if f'rov_ap{i+1}' == alternative_ap_name:
            alternative_rov = rov
            break
    
    # Try to get alternative metrics from current_metrics first (if collected)
    alternative_metrics = None
    if 'alternative_rov_metrics' in current_metrics and alternative_rov:
        if alternative_rov.name in current_metrics['alternative_rov_metrics']:
            alt_metrics = current_metrics['alternative_rov_metrics'][alternative_rov.name]
            # Map to standard format
            alternative_metrics = {
                'Signal_Level': alt_metrics.get('Signal_Level', alt_metrics.get('Signal_Level_ROV', '-100 dBm')),
                'Throughput': alt_metrics.get('Throughput', alt_metrics.get('Throughput_ROV', 0.0)),
                'Packet_Loss': alt_metrics.get('Packet_Loss', alt_metrics.get('Packet_Loss_ROV', 100.0)),
                'Latency': alt_metrics.get('Latency', alt_metrics.get('Latency_OneWay_ROV', 1000.0)),
                'BER': alt_metrics.get('BER', alt_metrics.get('BER_ROV', 1.0)),
                'Link_Quality': alt_metrics.get('Link_Quality', alt_metrics.get('Link_Quality_ROV', '0/70')),
                'Jitter': alt_metrics.get('Jitter', 0.0),
            }
    
    # If not available, collect them now
    if not alternative_metrics and alternative_rov:
        alternative_metrics = collect_rov_side_metrics(
            _auv, alternative_rov, t, distance_to_alternative_km,
            SDNmm, None, None  # Don't need all ROVs for alternative
        )
    
    # Make LinUCB decision (pass alternative_metrics so context can be built correctly)
    should_handover, target_ap, context, action, ucb_values = \
        linucb_controller.decide_handover(
            current_metrics,
            current_ap_name,
            alternative_ap_name,
            auv_position,
            rov_positions,
            alternative_metrics=alternative_metrics,  # Pass alternative metrics for proper context
            auv_name=_auv.name,
            current_time=t
        )
    
    # CRITICAL FIX: Calculate reward based on the correct AP metrics
    # If handover action, use alternative AP metrics; if stay action, use current AP metrics
    if action == 1 and alternative_metrics:
        # Use alternative AP metrics for handover reward
        reward_metrics = alternative_metrics.copy()
        reward_distance = distance_to_alternative_km
        print(f"\n    💰 Computing reward for Handover using alternative AP ({alternative_ap_name}) metrics")
        print(f"       Distance to alternative: {distance_to_alternative_km:.6f} km")
    else:
        # Use current AP metrics for stay reward
        reward_metrics = current_metrics
        reward_distance = distance_to_current_km
        print(f"\n    💰 Computing reward for Stay using current AP ({current_ap_name}) metrics")
        print(f"       Distance to current: {distance_to_current_km:.6f} km")
    
    reward = linucb_controller.calculate_reward(
        reward_metrics,
        distance_to_current_ap=reward_distance
    )
    print(f"       Reward: {reward:.6f}")
    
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
    
    # Add LinUCB-specific fields
    current_metrics['linucb_action'] = action
    current_metrics['linucb_action_name'] = linucb_controller.action_names[action]
    current_metrics['linucb_reward'] = reward
    current_metrics['ucb_stay'] = ucb_values['ucb_stay']
    current_metrics['ucb_handover'] = ucb_values['ucb_handover']
    current_metrics['expected_stay'] = ucb_values['expected_stay']
    current_metrics['expected_handover'] = ucb_values['expected_handover']
    current_metrics['ucb_difference'] = ucb_values.get('ucb_difference', 0.0)
    current_metrics['hysteresis_margin'] = ucb_values.get('hysteresis_margin', 2.0)
    current_metrics['effective_hysteresis'] = ucb_values.get('effective_hysteresis', 2.0)
    current_metrics['in_cooldown'] = ucb_values.get('in_cooldown', False)
    current_metrics['target_ap'] = target_ap
    current_metrics['handover_decision'] = target_ap
    current_metrics['decision_reason'] = f'LinUCB (ROV-Side): {ucb_values.get("decision_reason", "N/A")}'
    current_metrics['handover_occurred'] = should_handover
    
    # Update last_handover_action_time if handover happens
    if should_handover and _auv.name and t is not None:
        linucb_controller.last_handover_action_time[_auv.name] = t
    
    return current_metrics, should_handover, target_ap, ucb_values

def main():
    """Main simulation function"""
    parser = argparse.ArgumentParser(description='LinUCB Network Simulation with ROV-Side Measurement')
    parser.add_argument('--mode', choices=['full', '3auv', '1auv'], default='1auv',
                      help='Simulation mode (default: 1auv)')
    args = parser.parse_args()
    mode = args.mode
    
    print("="*70)
    print("LINUCB NETWORK SIMULATION WITH ROV-SIDE MEASUREMENT")
    print("="*70)
    print(f"Mode: {mode}")
    print(f"ROV Measurement: {'✅ Available' if ROV_MEASUREMENT_AVAILABLE else '❌ Not Available'}")
    print("="*70)
    
    # Load positions
    positions = load_positions()
    
    init_pos = {}
    init_pos['rov1'] = positions.get('rov_position', {}).get('rov_ap1', '10,10,5')
    init_pos['rov2'] = positions.get('rov_position', {}).get('rov_ap2', '50,50,6')
    init_pos['rov3'] = positions.get('rov_position', {}).get('rov_ap3', '10,50,5')
    init_pos['rov4'] = positions.get('rov_position', {}).get('rov_ap4', '50,10,6')
    init_pos['usv_mc'] = positions.get('usv_mc', '30,30,1')
    
    # Set AUV positions based on mode
    if mode == '1auv':
        try:
            from shared_config_loader import get_selected_auv_1auv
            selected_auv_num = get_selected_auv_1auv()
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
    
    # Start controllers
    CLTs[0].start()
    CLTs[1].start()
    CLTs[2].start()
    CLTs[3].start()
    CLTs[4].start()
    
    ROVs[0].start([CLTs[1]])
    ROVs[1].start([CLTs[2]])
    ROVs[2].start([CLTs[3]])
    ROVs[3].start([CLTs[4]])
    
    # Disable firewall
    for _auv in AUVs:
        _auv.cmd("sudo ufw disable")
    for _rov in ROVs:
        _rov.cmd("sudo ufw disable")
    
    # Initialize measurement modules
    SDNmm = SDNMetricsMeasurement()
    # Note: ROV_measurement not needed - using theoretical/estimated metrics instead
    
    # Initialize LinUCB controller with parameters from config.json
    try:
        from shared_config_loader import get_linucb_bsc_side_config, load_config
        config = load_config()
        linucb_config = get_linucb_bsc_side_config(config)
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
    
    # Load or create model
    try:
        result_dir = get_logs_directory()
        os.makedirs(result_dir, exist_ok=True)  # Create directory if it doesn't exist
        fix_file_ownership(result_dir)
        model_file = os.path.join(result_dir, 'linucb_model.pkl')
        if linucb_controller.load_model(model_file):
            print(f"✓ Loaded existing LinUCB model from {model_file}")
        else:
            print("✓ Starting with new LinUCB model")
    except Exception as e:
        print(f"⚠️  Warning: Could not get logs directory: {e}")
        # Fallback to local file
        result_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Results', 'logs', 'CCN_Project_LinUCB_BSC_Side')
        os.makedirs(result_dir, exist_ok=True)
        model_file = os.path.join(result_dir, 'linucb_model.pkl')
        if linucb_controller.load_model(model_file):
            print(f"✓ Loaded existing LinUCB model from {model_file}")
        else:
            print("✓ Starting with new LinUCB model")
    
    # ROV positions
    rov_positions = {
        'rov_ap1': init_pos['rov1'],
        'rov_ap2': init_pos['rov2'],
        'rov_ap3': init_pos['rov3'],
        'rov_ap4': init_pos['rov4']
    }
    
    # Initialize AP mapping
    auv_ap_mapping = {}
    for _auv in AUVs:
        # Find closest ROV
        auv_pos = init_pos.get(_auv.name, '20,20,0')
        min_dist = float('inf')
        closest_ap = 'rov_ap1'
        for ap_name, ap_pos in rov_positions.items():
            dist = calculate_distance_3d(auv_pos, ap_pos)
            if dist < min_dist:
                min_dist = dist
                closest_ap = ap_name
        auv_ap_mapping[_auv.name] = closest_ap
    
    # Initial AP assignment
    net.startMobility(time=0)
    for _auv in AUVs:
        target_ap = auv_ap_mapping[_auv.name]
        ap_to_essid = {'rov_ap1': 'rov1', 'rov_ap2': 'rov2', 'rov_ap3': 'rov3', 'rov_ap4': 'rov4'}
        essid = ap_to_essid.get(target_ap, 'rov1')
        _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid {essid}')
        time.sleep(0.5)
    
    # Determine simulation duration
    try:
        duration = len(positions.get('auv_position', {}).get('auv1', {})) - 1
    except:
        duration = 30
    
    # Main simulation loop
    main_dict = {}
    summary_data = []  # Store summary data for final table
    
    # FORCED EXPLORATION: DISABLED - Using pure UCB from step 0
    # Both b[0] and b[1] start at 0.02 (balanced initialization)
    forced_exploration_steps = 0  # Disabled - pure UCB from start
    all_rov_names = ['rov_ap1', 'rov_ap2', 'rov_ap3', 'rov_ap4']
    
    for t in range(duration + 1):
        print_time_step_header(t)
        handovers_this_step = []
        
        # Update AUV positions
        for _auv in AUVs:
            try:
                auv_pos = positions.get('auv_position', {}).get(_auv.name, {}).get(str(t), None)
                if auv_pos:
                    _auv.setPosition(auv_pos)
            except:
                pass
        
        time.sleep(1)
        
        # Process each AUV
        for _auv in AUVs:
            print_processing_auv(_auv.name)
            
            # Get current position
            try:
                auv_position = positions.get('auv_position', {}).get(_auv.name, {}).get(str(t), '0,0,0')
            except:
                auv_position = '0,0,0'
            
            # FORCED EXPLORATION: At steps 0-3, force handover to each ROV in sequence to initialize b[1]
            # This gives b[1] real rewards from all ROVs, making it comparable to b[0]
            # After step 3, pure UCB decides (distance is already a factor in context/reward)
            if t < forced_exploration_steps:
                # Determine target ROV for this step (cycle through all 4)
                target_rov_index = t % len(all_rov_names)
                forced_target_ap = all_rov_names[target_rov_index]
                current_ap_name = auv_ap_mapping.get(_auv.name, 'rov_ap1')
                
                # Only force if not already connected to target
                if forced_target_ap != current_ap_name:
                    print(f"    🔬 FORCED EXPLORATION (Step {t}): Forcing handover to {forced_target_ap} to initialize b[1]")
                    
                    # Get current metrics to build context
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
                    
                    # Calculate distances
                    distances_to_all_rovs = {}
                    for i, rov in enumerate(ROVs):
                        rov_name = f'rov_ap{i+1}'
                        rov_pos = rov_positions.get(rov_name, '0,0,0')
                        distances_to_all_rovs[rov_name] = calculate_distance_3d(auv_position, rov_pos)
                    
                    distance_to_target = distances_to_all_rovs.get(forced_target_ap, float('inf'))
                    distance_to_target_km = distance_to_target / 1000.0
                    
                    # Find target ROV
                    target_rov_index = all_rov_names.index(forced_target_ap)
                    target_rov = ROVs[target_rov_index]
                    
                    # Collect metrics for target ROV (the one we're handovering TO)
                    target_metrics = collect_rov_side_metrics(
                        _auv, target_rov, t, distance_to_target_km,
                        SDNmm, None, None
                    )
                    
                    # Build handover context using target ROV metrics
                    context_handover = linucb_controller.extract_context(
                        {},  # Empty metrics dict - we'll use alternative_metrics
                        current_ap_name,
                        forced_target_ap,
                        auv_position,
                        rov_positions,
                        alternative_metrics=target_metrics
                    )
                    
                    # Calculate reward for handover action using target ROV metrics
                    reward = linucb_controller.calculate_reward(
                        target_metrics,
                        distance_to_current_ap=distance_to_target_km
                    )
                    
                    print(f"    💰 Forced handover reward: {reward:.6f} (using {forced_target_ap} metrics)")
                    
                    # Update model with handover action (action=1)
                    linucb_controller.update(context_handover, action=1, reward=reward, auv_name=_auv.name, current_time=t)
                    
                    # Actually perform the handover
                    old_ap = current_ap_name
                    if perform_handover(net, _auv, old_ap, forced_target_ap):
                        auv_ap_mapping[_auv.name] = forced_target_ap
                        handovers_this_step.append(_auv.name)
                        print_handover_notification(_auv.name, old_ap, forced_target_ap, "FORCED EXPLORATION")
                        
                        # Build metrics dict for storage
                        auv_dict_info = target_metrics.copy()
                        auv_dict_info.update({
                            'AUV_ID': _auv.name,
                            'node': _auv.name,
                            'Timestamp': t,
                            'time': t,
                            'position': auv_position,
                            'current_ap': forced_target_ap,
                            'distance_to_current_ap': distance_to_target,
                            'distance_to_current_ap_km': distance_to_target_km,
                            'linucb_action': 1,
                            'linucb_action_name': 'Handover',
                            'linucb_reward': reward,
                            'forced_exploration': True,
                        })
                        
                        # Store metrics
                        ID = str(t) + '_' + f"{_auv.name}"
                        main_dict[ID] = auv_dict_info
                    else:
                        print(f"    ⚠️  Forced handover failed!")
                        # Continue with normal flow
                        auv_dict_info, should_handover, target_ap, ucb_values = \
                            retrieve_info_linucb_rov_side(
                                SDNmm, _auv, ROVs, rov_positions, auv_position,
                                linucb_controller, auv_ap_mapping, t
                            )
                else:
                    print(f"    🔬 FORCED EXPLORATION (Step {t}): Already connected to {forced_target_ap}, collecting metrics")
                    # Already connected to target, just collect metrics normally
                    auv_dict_info, should_handover, target_ap, ucb_values = \
                        retrieve_info_linucb_rov_side(
                            SDNmm, _auv, ROVs, rov_positions, auv_position,
                            linucb_controller, auv_ap_mapping, t
                        )
            else:
                # Normal decision flow (steps 4+)
                # Retrieve info and make decision
                auv_dict_info, should_handover, target_ap, ucb_values = \
                    retrieve_info_linucb_rov_side(
                        SDNmm, _auv, ROVs, rov_positions, auv_position,
                        linucb_controller, auv_ap_mapping, t
                    )
                
                # Perform handover if needed
                if should_handover and target_ap != auv_ap_mapping.get(_auv.name, 'rov_ap1'):
                    old_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
                    if perform_handover(net, _auv, old_ap, target_ap):
                        auv_ap_mapping[_auv.name] = target_ap
                        handovers_this_step.append(_auv.name)
                        print_handover_notification(_auv.name, old_ap, target_ap, "LinUCB (ROV-Side)")
            
            # Store metrics (if not already stored during forced exploration)
            if t >= forced_exploration_steps or 'forced_exploration' not in auv_dict_info:
                ID = str(t) + '_' + f"{_auv.name}"
                main_dict[ID] = auv_dict_info
            
            # Store summary data for final table (skip forced exploration steps in summary)
            if t >= forced_exploration_steps:
                signal_level = auv_dict_info.get('Signal_Level', '-100 dBm')
                if isinstance(signal_level, str):
                    signal_value = signal_level.replace(' dBm', '').strip()
                else:
                    signal_value = str(signal_level)
                
                summary_data.append({
                'Time': t,
                'AUV': _auv.name,
                'Connected_ROV': auv_dict_info.get('current_ap', 'unknown'),
                'Signal_Level': signal_value,
                'Throughput_kbps': auv_dict_info.get('Throughput', 0.0) * 1000.0,  # Convert to kbps
                'Packet_Loss': auv_dict_info.get('Packet_Loss', 100.0),
                'BER': auv_dict_info.get('BER', 1.0),
                'Latency_ms': auv_dict_info.get('Latency', 1000.0),
                'Distance_km': auv_dict_info.get('distance_to_current_ap_km', 0.0),
                'UCB_Stay': auv_dict_info.get('ucb_stay', 0.0),
                'UCB_Handover': auv_dict_info.get('ucb_handover', 0.0),
                'Expected_Stay': auv_dict_info.get('expected_stay', 0.0),
                'Expected_Handover': auv_dict_info.get('expected_handover', 0.0),
                'UCB_Difference': auv_dict_info.get('ucb_difference', 0.0),
                'Action': auv_dict_info.get('linucb_action_name', 'Stay'),
                'Handover_Occurred': auv_dict_info.get('handover_occurred', False),
                'Reward': auv_dict_info.get('linucb_reward', 0.0)
                })
        
        time.sleep(1)
    
    net.stopMobility(time=duration+1)
    time.sleep(5)
    
    # Save model
    try:
        result_dir = get_logs_directory()
        os.makedirs(result_dir, exist_ok=True)  # Create directory if it doesn't exist
        fix_file_ownership(result_dir)
        model_file = os.path.join(result_dir, 'linucb_model.pkl')
    except Exception as e:
        print(f"⚠️  Warning: Could not get logs directory: {e}")
        # Fallback to local file
        result_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Results', 'logs', 'CCN_Project_LinUCB_BSC_Side')
        os.makedirs(result_dir, exist_ok=True)
        model_file = os.path.join(result_dir, 'linucb_model.pkl')
    
    linucb_controller.save_model(model_file)
    
    # Print statistics
    print("\n" + "="*60)
    print("SIMULATION COMPLETE - FINAL STATISTICS")
    print("="*60)
    linucb_controller.print_statistics()
    
    # Save metrics
    try:
        result_dir = get_logs_directory()
        os.makedirs(result_dir, exist_ok=True)  # Create directory if it doesn't exist
        fix_file_ownership(result_dir)
        from shared_metrics_structure import standardize_metrics_for_saving
        main_dict = standardize_metrics_for_saving(main_dict)
    except Exception as e:
        print(f"⚠️  Warning: Could not get logs directory: {e}")
        result_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Results', 'logs', 'CCN_Project_LinUCB_BSC_Side')
        os.makedirs(result_dir, exist_ok=True)
    
    # Convert to JSON serializable
    def convert_to_json_serializable(obj):
        if isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, dict):
            return {k: convert_to_json_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [convert_to_json_serializable(item) for item in obj]
        return obj
    
    serializable_dict = convert_to_json_serializable(main_dict)
    with open(f"{result_dir}/Metrics_LinUCB_BSC_Side.json", "w") as json_file:
        json.dump(serializable_dict, json_file, indent=4)
    
    print(f"\n✓ Metrics saved to {result_dir}/Metrics_LinUCB_BSC_Side.json")
    print(f"✓ LinUCB model saved to {model_file}")
    
    # Print summary table
    print("\n" + "="*150)
    print("SUMMARY TABLE: All Metrics and UCB Values for All Time Steps")
    print("="*150)
    
    if summary_data:
        # Create table header
        header = (f"{'Time':<6} {'AUV':<8} {'ROV':<12} {'Signal':<12} {'Thruput':<12} {'PktLoss':<10} "
                 f"{'BER':<10} {'Latency':<10} {'Dist':<8} {'UCB_Stay':<12} {'UCB_Handover':<12} "
                 f"{'UCB_Diff':<12} {'Action':<10} {'HO':<6} {'Reward':<8}")
        print(header)
        print("-" * 150)
        
        # Print each row
        for row in summary_data:
            signal_str = str(row['Signal_Level'])
            if len(signal_str) > 11:
                signal_str = signal_str[:11]
            
            line = (f"{row['Time']:<6} "
                   f"{row['AUV']:<8} "
                   f"{row['Connected_ROV']:<12} "
                   f"{signal_str:<12} "
                   f"{row['Throughput_kbps']:<12.3f} "
                   f"{row['Packet_Loss']:<10.2f} "
                   f"{row['BER']:<10.6f} "
                   f"{row['Latency_ms']:<10.2f} "
                   f"{row['Distance_km']:<8.3f} "
                   f"{row['UCB_Stay']:<12.6f} "
                   f"{row['UCB_Handover']:<12.6f} "
                   f"{row['UCB_Difference']:<12.6f} "
                   f"{row['Action']:<10} "
                   f"{'Yes' if row['Handover_Occurred'] else 'No':<6} "
                   f"{row['Reward']:<8.3f}")
            print(line)
        
        print("="*150)
        print(f"\nTotal time steps: {len(summary_data)}")
        handovers_count = sum(1 for row in summary_data if row['Handover_Occurred'])
        print(f"Total handovers: {handovers_count}")
        if len(summary_data) > 0:
            print(f"Handover rate: {handovers_count/len(summary_data)*100:.1f}%")
    else:
        print("No summary data available")
    
    net.stop()

if __name__ == '__main__':
    setLogLevel('info')
    main()


Network Simulation with LinUCB Handover and ROV-Side Measurement

This network simulation integrates LinUCB handover decisions with ROV-side
(base station) metrics measurement for comprehensive network analysis.

Usage:
    Step 1: Start controllers
        ./Controllers.sh
    
    Step 2: Run network simulation
        sudo python3 Network.py --mode 1auv
        OR
        sudo python3 Network_all.py --project CCN_Project_LinUCB_BSC_Side --mode 1auv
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

# Import LinUCB handover controller
from linucb_handover import LinUCBHandover

# Import ROV-side measurement
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

# Import measurement modules
sdn_module_found = False
search_paths = [
    os.path.join(parent_dir, 'CCN_Project_QLearning_Improved'),
    os.path.join(parent_dir, 'CCN_Project_Fuzzy'),
    os.path.join(parent_dir, 'CCN_Project_LinUCB'),
    os.path.join(parent_dir, 'CCN_Project'),
    os.path.dirname(os.path.abspath(__file__)),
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
    sys.exit(1)

try:
    from ROV_metrics_measurement import ROVMetricsMeasurement
    ROV_MEASUREMENT_AVAILABLE = True
except ImportError as e:
    print(f"⚠️  Warning: ROV measurement module not available: {e}")
    ROV_MEASUREMENT_AVAILABLE = False

# Import shared modules
try:
    from shared_metrics_structure import initialize_optimal_ap_assignment, create_standard_metrics_base, merge_metrics, calculate_distance_3d
    from shared_print_format import print_time_step_header, print_processing_auv, print_auv_summary, print_handover_notification
    from shared_position_loader import load_positions
    from shared_result_paths import get_logs_directory, get_images_directory, fix_file_ownership
except ImportError:
    def calculate_distance_3d(pos1, pos2):
        try:
            x1, y1, z1 = map(float, pos1.split(','))
            x2, y2, z2 = map(float, pos2.split(','))
            return math.sqrt((x2-x1)**2 + (y2-y1)**2 + (z2-z1)**2)
        except:
            return 0.0
    def print_time_step_header(t):
        print(f"\n{'='*60}")
        print(f"TIME STEP {t}")
        print(f"{'='*60}")
    def print_processing_auv(auv_name):
        print(f"\n  Processing {auv_name}...")
    def print_auv_summary(auv_name, metrics):
        print(f"  {auv_name} summary: {metrics.get('current_ap', 'unknown')}")
    def print_handover_notification(auv_name, old_ap, new_ap, method):
        print(f"  🔄 {method}: {auv_name} {old_ap} → {new_ap}")
    def load_positions():
        position_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Data', 'Position_Enhanced.json')
        with open(position_file, 'r') as f:
            return json.load(f)
    def get_logs_directory(file_path=None):
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_name = os.path.basename(script_dir)
        workspace_root = os.path.dirname(script_dir)
        return os.path.join(workspace_root, 'Results', 'logs', project_name)
    def get_images_directory(file_path=None):
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_name = os.path.basename(script_dir)
        workspace_root = os.path.dirname(script_dir)
        return os.path.join(workspace_root, 'Results', 'images', project_name)
    def fix_file_ownership(directory):
        pass

def topology(init_pos, mode):
    """Create network topology"""
    net = Mininet_wifi(controller=Controller, link=TCLink)
    
    # Create switch
    s1 = net.addSwitch('s1', cls=OVSKernelSwitch)
    
    # Create controllers
    usv_mc = net.addController('usv_mc', controller=Controller, ip='127.0.0.1', port=6653)
    rov_lc1 = net.addController('rov_lc1', controller=Controller, ip='127.0.0.1', port=6654)
    rov_lc2 = net.addController('rov_lc2', controller=Controller, ip='127.0.0.1', port=6655)
    rov_lc3 = net.addController('rov_lc3', controller=Controller, ip='127.0.0.1', port=6656)
    rov_lc4 = net.addController('rov_lc4', controller=Controller, ip='127.0.0.1', port=6657)
    
    # Create ROV APs
    rov_ap1 = net.addAccessPoint('rov_ap1', cls=OVSKernelAP, ssid='rov1', mode='g', channel='1',
                                position=init_pos.get('rov1', '10,10,5'), range=100)
    rov_ap2 = net.addAccessPoint('rov_ap2', cls=OVSKernelAP, ssid='rov2', mode='g', channel='6',
                                position=init_pos.get('rov2', '50,50,6'), range=100)
    rov_ap3 = net.addAccessPoint('rov_ap3', cls=OVSKernelAP, ssid='rov3', mode='g', channel='11',
                                position=init_pos.get('rov3', '10,50,5'), range=100)
    rov_ap4 = net.addAccessPoint('rov_ap4', cls=OVSKernelAP, ssid='rov4', mode='g', channel='1',
                                position=init_pos.get('rov4', '50,10,6'), range=100)
    
    # Create AUVs based on mode
    AUVs = []
    if mode == '1auv':
        try:
            from shared_config_loader import get_selected_auv_1auv
            selected_auv_num = get_selected_auv_1auv()
        except:
            selected_auv_num = 2
        auv_name = f'auv{selected_auv_num}'
        auv_pos = init_pos.get(auv_name, '20,20,0')
        AUVs.append(net.addStation(auv_name, mac=f'00:00:00:00:00:{selected_auv_num:02d}',
                                  ip=f'10.0.0.{100+selected_auv_num}/24',
                                  position=auv_pos, range=0.05))
    elif mode == '3auv':
        for i in [1, 2, 3]:
            auv_name = f'auv{i}'
            auv_pos = init_pos.get(auv_name, f'{20+i*5},{20+i*5},0')
            AUVs.append(net.addStation(auv_name, mac=f'00:00:00:00:00:{i:02d}',
                                      ip=f'10.0.0.{100+i}/24',
                                      position=auv_pos, range=0.05))
    else:  # full mode
        for i in range(1, 11):
            auv_name = f'auv{i}'
            auv_pos = init_pos.get(auv_name, f'{20+i*5},{20+i*5},0')
            AUVs.append(net.addStation(auv_name, mac=f'00:00:00:00:00:{i:02d}',
                                      ip=f'10.0.0.{100+i}/24',
                                      position=auv_pos, range=0.05))
    
    # Configure propagation model (underwater acoustic)
    try:
        config_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Data', 'config.json')
        with open(config_file, 'r') as f:
            config = json.load(f)
        acoustic_config = config.get('acoustic_propagation', {})
        PropagationModel.depth = acoustic_config.get('depth_m', 100)
        PropagationModel.temperature = acoustic_config.get('temperature_c', 10)
        PropagationModel.salinity = acoustic_config.get('salinity_psu', 35)
        PropagationModel.frequency = acoustic_config.get('frequency_hz', 20000)
    except:
        PropagationModel.depth = 100
        PropagationModel.temperature = 10
        PropagationModel.salinity = 35
        PropagationModel.frequency = 20000
    PropagationModel.txpower = 14
    
    net.setPropagationModel(model="urick")
    net.configureWifiNodes()
    
    # Set IPs
    for auv in AUVs:
        auv.setIP(f'{auv.params["ip"]}', intf=f'{auv.name}-wlan0')
    
    rov_ap1.setIP('10.0.0.1/24', intf='rov_ap1-wlan1')
    rov_ap2.setIP('10.0.0.2/24', intf='rov_ap2-wlan1')
    rov_ap3.setIP('10.0.0.3/24', intf='rov_ap3-wlan1')
    rov_ap4.setIP('10.0.0.4/24', intf='rov_ap4-wlan1')
    
    # Links
    for auv in AUVs:
        net.addLink(auv, rov_ap1)
        net.addLink(auv, rov_ap2)
        net.addLink(auv, rov_ap3)
        net.addLink(auv, rov_ap4)
    
    net.addLink(rov_ap1, s1)
    net.addLink(rov_ap2, s1)
    net.addLink(rov_ap3, s1)
    net.addLink(rov_ap4, s1)
    
    usv_mc_node = net.addStation('usv_mc', mac='00:00:00:00:00:01', ip='10.0.0.100/24',
                                position=init_pos.get('usv_mc', '30,30,1'), range=0.05)
    net.addLink(s1, usv_mc_node)
    
    ROVs = [rov_ap1, rov_ap2, rov_ap3, rov_ap4]
    CLTs = [usv_mc, rov_lc1, rov_lc2, rov_lc3, rov_lc4]
    
    return net, AUVs, ROVs, CLTs

def perform_handover(net, auv, old_ap_name, new_ap_name):
    """Perform handover from old AP to new AP"""
    try:
        # Map AP names to ESSIDs
        ap_to_essid = {
            'rov_ap1': 'rov1',
            'rov_ap2': 'rov2',
            'rov_ap3': 'rov3',
            'rov_ap4': 'rov4'
        }
        new_essid = ap_to_essid.get(new_ap_name, new_ap_name)
        
        # Disconnect from old AP
        auv.cmd('iwconfig {} essid off'.format(auv.name + '-wlan0'))
        time.sleep(0.5)
        
        # Connect to new AP
        auv.cmd('iwconfig {} essid {}'.format(auv.name + '-wlan0', new_essid))
        time.sleep(1.0)
        
        # Verify connection
        _iwconfig = auv.cmd('iwconfig')
        if new_essid in _iwconfig:
            return True
        return False
    except Exception as e:
        print(f"    ⚠️  Handover error: {e}")
        return False

def collect_rov_side_metrics(auv, current_rov, time_step, distance_km, SDNmm, all_rovs=None, distances_to_all_rovs=None):
    """
    Collect ROV-side metrics using theoretical/estimated calculations
    
    Metrics calculation:
    - Throughput: Theoretical (calculated using Shannon-Hartley)
    - Packet Loss: Estimated from ping
    - BER: Estimated from packet loss
    - Signal Strength: ROV receives from AUV (from iwconfig at ROV)
    """
    metrics = {}
    
    print(f"\n    📊 Collecting ROV-Side Metrics (Theoretical/Estimated):")
    print(f"       ROV: {current_rov.name}, AUV: {auv.name}, Distance: {distance_km:.3f} km")
    
    try:
        # 1. Signal Strength: ROV receives from AUV (from ROV's iwconfig)
        try:
            rov_iwconfig = current_rov.cmd('iwconfig')
            signal_match = re.search(r'Signal level=(-?[\d]+ dBm)', rov_iwconfig)
            if signal_match:
                metrics['Signal_Level'] = signal_match.group(1)
                print(f"    📡 Signal Strength: {signal_match.group(1)} (from ROV iwconfig)")
            else:
                # Calculate theoretical signal strength if not available
                tx_power_dbm = 180.0  # Underwater acoustic TX power
                frequency_hz = 20000  # 20 KHz
                received_signal_dbm, _, _ = SDNmm.calculate_received_signal_strength(
                    tx_power_dbm, frequency_hz, distance_km
                )
                metrics['Signal_Level'] = f"{received_signal_dbm:.1f} dBm"
                print(f"    📡 Signal Strength: {received_signal_dbm:.1f} dBm (theoretical)")
        except Exception as e:
            print(f"    ⚠️  Error getting signal strength: {e}")
            metrics['Signal_Level'] = '-100 dBm'
            print(f"    📡 Signal Strength: -100 dBm (fallback)")
        
        # 2. Throughput: Theoretical (calculated)
        try:
            tx_power_dbm = 180.0  # Underwater acoustic TX power
            frequency_hz = 20000  # 20 KHz
            theoretical_throughput = SDNmm.calculate_theoretical_throughput(
                tx_power_dbm=tx_power_dbm,
                frequency_hz=frequency_hz,
                distance_km=distance_km
            )
            metrics['Throughput'] = theoretical_throughput
            throughput_kbps = theoretical_throughput * 1000.0  # Convert to kbps
            print(f"    📊 Throughput: {throughput_kbps:.3f} kbps (theoretical, Shannon-Hartley)")
        except Exception as e:
            print(f"    ⚠️  Error calculating theoretical throughput: {e}")
            metrics['Throughput'] = 0.0
            print(f"    📊 Throughput: 0.0 Mbps (fallback)")
        
        # 3. Packet Loss: Estimated from ping (ROV pings AUV)
        try:
            # Get AUV IP
            auv_ifconfig = auv.cmd('ifconfig')
            auv_ip = SDNmm.return_IP(auv, auv_ifconfig)
            if auv_ip and auv_ip != '0':
                packet_loss = SDNmm.measure_packet_loss(
                    src=current_rov,
                    dst=auv,
                    count=10,
                    distance_km=distance_km
                )
                metrics['Packet_Loss'] = packet_loss
                print(f"    📦 Packet Loss: {packet_loss:.2f}% (estimated from ping)")
            else:
                # Fallback: estimate from SNR
                signal_str = metrics.get('Signal_Level', '-100 dBm')
                try:
                    signal_dbm = float(signal_str.replace(' dBm', '').strip())
                    # Estimate SNR (signal - noise_floor, noise_floor ~ -90 dBm for underwater)
                    snr_db = signal_dbm - (-90.0)
                    packet_loss = SDNmm.calculate_packet_loss_from_snr(snr_db)
                    metrics['Packet_Loss'] = packet_loss
                    print(f"    📦 Packet Loss: {packet_loss:.2f}% (estimated from SNR)")
                except:
                    metrics['Packet_Loss'] = 50.0
                    print(f"    📦 Packet Loss: 50.0% (fallback)")
        except Exception as e:
            print(f"    ⚠️  Error measuring packet loss: {e}")
            # Fallback: estimate from SNR
            try:
                signal_str = metrics.get('Signal_Level', '-100 dBm')
                signal_dbm = float(signal_str.replace(' dBm', '').strip())
                snr_db = signal_dbm - (-90.0)
                packet_loss = SDNmm.calculate_packet_loss_from_snr(snr_db)
                metrics['Packet_Loss'] = packet_loss
                print(f"    📦 Packet Loss: {packet_loss:.2f}% (estimated from SNR, fallback)")
            except:
                metrics['Packet_Loss'] = 50.0
                print(f"    📦 Packet Loss: 50.0% (fallback)")
        
        # 4. BER: Estimated from packet loss
        try:
            packet_loss_percent = metrics.get('Packet_Loss', 50.0)
            # Simple estimation: BER ≈ packet_loss / packet_size_in_bits
            # For 8000-bit packets: BER ≈ packet_loss_percent / 100 / 8000
            packet_loss_ratio = packet_loss_percent / 100.0
            # More accurate: BER from packet loss assuming independent bit errors
            # packet_loss = 1 - (1 - BER)^packet_size
            # Solving for BER: BER ≈ packet_loss / packet_size (for small BER)
            packet_size_bits = 8000
            if packet_loss_ratio < 0.01:
                ber = packet_loss_ratio / packet_size_bits
            else:
                # For higher packet loss, use approximation
                ber = min(1.0, packet_loss_ratio / packet_size_bits * 10)
            metrics['BER'] = ber
            print(f"    🔍 BER: {ber:.6f} (estimated from packet loss)")
        except Exception as e:
            print(f"    ⚠️  Error estimating BER: {e}")
            metrics['BER'] = 0.01
            print(f"    🔍 BER: 0.01 (fallback)")
        
        # 5. Latency: Estimate from ping (one-way from ROV to AUV)
        try:
            auv_ifconfig = auv.cmd('ifconfig')
            auv_ip = SDNmm.return_IP(auv, auv_ifconfig)
            if auv_ip and auv_ip != '0':
                # Ping from ROV to AUV
                ping_result = current_rov.cmd(f'ping -c 5 -W 1 {auv_ip} 2>&1')
                # Extract average RTT
                rtt_match = re.search(r'min/avg/max[^=]*=\s*([\d.]+)/([\d.]+)/([\d.]+)', ping_result)
                if rtt_match:
                    avg_rtt = float(rtt_match.group(2))
                    # One-way latency ≈ RTT / 2
                    metrics['Latency'] = avg_rtt / 2.0
                    print(f"    ⏱️  Latency: {avg_rtt/2.0:.2f} ms (one-way, estimated from ping RTT)")
                else:
                    # Estimate from distance (acoustic propagation ~1500 m/s)
                    speed_of_sound = 1500.0  # m/s
                    distance_m = distance_km * 1000.0
                    metrics['Latency'] = (distance_m / speed_of_sound) * 1000.0  # Convert to ms
                    print(f"    ⏱️  Latency: {metrics['Latency']:.2f} ms (estimated from distance)")
            else:
                # Estimate from distance
                speed_of_sound = 1500.0  # m/s
                distance_m = distance_km * 1000.0
                metrics['Latency'] = (distance_m / speed_of_sound) * 1000.0  # Convert to ms
                print(f"    ⏱️  Latency: {metrics['Latency']:.2f} ms (estimated from distance)")
        except Exception as e:
            print(f"    ⚠️  Error measuring latency: {e}")
            # Estimate from distance
            speed_of_sound = 1500.0  # m/s
            distance_m = distance_km * 1000.0
            metrics['Latency'] = (distance_m / speed_of_sound) * 1000.0  # Convert to ms
            print(f"    ⏱️  Latency: {metrics['Latency']:.2f} ms (estimated from distance, fallback)")
        
        # 6. Link Quality: Extract from ROV's iwconfig
        try:
            rov_iwconfig = current_rov.cmd('iwconfig')
            link_quality_match = re.search(r'Link Quality=([\d/]+)', rov_iwconfig)
            if link_quality_match:
                metrics['Link_Quality'] = link_quality_match.group(1)
            else:
                metrics['Link_Quality'] = '0/70'
        except:
            metrics['Link_Quality'] = '0/70'
        
        # Collect from alternative ROVs for comparison
        if all_rovs and distances_to_all_rovs:
            alternative_metrics = {}
            for rov in all_rovs:
                if rov.name != current_rov.name:
                    rov_distance = distances_to_all_rovs.get(rov.name, float('inf'))
                    rov_distance_km = rov_distance / 1000.0  # Convert meters to km
                    try:
                        # Calculate theoretical metrics for alternative ROV
                        alt_metrics = {}
                        
                        # Signal strength (theoretical)
                        tx_power_dbm = 180.0
                        frequency_hz = 20000
                        received_signal_dbm, _, _ = SDNmm.calculate_received_signal_strength(
                            tx_power_dbm, frequency_hz, rov_distance_km
                        )
                        alt_metrics['Signal_Level'] = f"{received_signal_dbm:.1f} dBm"
                        
                        # Theoretical throughput
                        alt_metrics['Throughput'] = SDNmm.calculate_theoretical_throughput(
                            tx_power_dbm=tx_power_dbm,
                            frequency_hz=frequency_hz,
                            distance_km=rov_distance_km
                        )
                        
                        # Estimated packet loss
                        alt_metrics['Packet_Loss'] = SDNmm.measure_packet_loss(
                            src=rov,
                            dst=auv,
                            count=5,
                            distance_km=rov_distance_km
                        )
                        
                        # Estimated BER from packet loss
                        packet_loss_percent = alt_metrics['Packet_Loss']
                        packet_loss_ratio = packet_loss_percent / 100.0
                        packet_size_bits = 8000
                        if packet_loss_ratio < 0.01:
                            ber = packet_loss_ratio / packet_size_bits
                        else:
                            ber = min(1.0, packet_loss_ratio / packet_size_bits * 10)
                        alt_metrics['BER'] = ber
                        
                        alternative_metrics[rov.name] = alt_metrics
                    except Exception as e:
                        print(f"    ⚠️  Could not calculate metrics for {rov.name}: {e}")
            
            if alternative_metrics:
                metrics['alternative_rov_metrics'] = alternative_metrics
        
        # Mark as ROV-side theoretical/estimated metrics
        metrics['ROV_Side_Measurement'] = True
        metrics['Measurement_Type'] = 'Theoretical_Estimated'  # Indicates theoretical/estimated, not actual
        
    except Exception as e:
        print(f"⚠️  Error collecting ROV-side metrics: {e}")
        metrics['ROV_Side_Measurement'] = False
        metrics['Measurement_Type'] = 'Error'
    
    return metrics

def retrieve_info_linucb_rov_side(SDNmm, _auv, ROVs, rov_positions, auv_position, 
                                  linucb_controller, auv_ap_mapping, t):
    """Retrieve network info using ROV-side metrics and make LinUCB decision"""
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
    
    # Get AUV position
    if not auv_position:
        try:
            auv_position = _auv.params.get('position', '0,0,0')
        except:
            auv_position = '0,0,0'
    
    # Calculate distances to all ROVs
    distances_to_all_rovs = {}
    for i, rov in enumerate(ROVs):
        rov_name = f'rov_ap{i+1}'
        rov_pos = rov_positions.get(rov_name, '0,0,0')
        distances_to_all_rovs[rov_name] = calculate_distance_3d(auv_position, rov_pos)
    
    distance_to_current = distances_to_all_rovs.get(current_ap_name, 0.0)
    distance_to_current_km = distance_to_current / 1000.0
    
    # Collect ROV-side metrics (theoretical/estimated)
    current_metrics = collect_rov_side_metrics(
        _auv, current_rov, t, distance_to_current_km,
        SDNmm, ROVs, distances_to_all_rovs
    )
    
    # Add base information
    current_metrics.update({
        'AUV_ID': _auv.name,
        'node': _auv.name,
        'Timestamp': t,
        'time': t,
        'position': auv_position,
        'current_ap': current_ap_name,
        'distance_to_current_ap': distance_to_current,
        'distance_to_current_ap_km': distance_to_current_km,
    })
    
    # Add distances to all ROVs
    for rov_name, dist in distances_to_all_rovs.items():
        current_metrics[f'distance_to_{rov_name}'] = dist
        current_metrics[f'distance_to_{rov_name}_km'] = dist / 1000.0
    
    # Find best alternative AP based on distance
    alternative_ap_name = None
    alternative_distance = float('inf')
    for rov_name, dist in distances_to_all_rovs.items():
        if rov_name != current_ap_name and dist < alternative_distance:
            alternative_distance = dist
            alternative_ap_name = rov_name
    
    if not alternative_ap_name:
        alternative_ap_name = 'rov_ap2' if current_ap_name != 'rov_ap2' else 'rov_ap1'
    
    # Collect alternative AP metrics for reward computation when handover is chosen
    distance_to_alternative = distances_to_all_rovs.get(alternative_ap_name, float('inf'))
    distance_to_alternative_km = distance_to_alternative / 1000.0
    alternative_rov = None
    for i, rov in enumerate(ROVs):
        if f'rov_ap{i+1}' == alternative_ap_name:
            alternative_rov = rov
            break
    
    # Try to get alternative metrics from current_metrics first (if collected)
    alternative_metrics = None
    if 'alternative_rov_metrics' in current_metrics and alternative_rov:
        if alternative_rov.name in current_metrics['alternative_rov_metrics']:
            alt_metrics = current_metrics['alternative_rov_metrics'][alternative_rov.name]
            # Map to standard format
            alternative_metrics = {
                'Signal_Level': alt_metrics.get('Signal_Level', alt_metrics.get('Signal_Level_ROV', '-100 dBm')),
                'Throughput': alt_metrics.get('Throughput', alt_metrics.get('Throughput_ROV', 0.0)),
                'Packet_Loss': alt_metrics.get('Packet_Loss', alt_metrics.get('Packet_Loss_ROV', 100.0)),
                'Latency': alt_metrics.get('Latency', alt_metrics.get('Latency_OneWay_ROV', 1000.0)),
                'BER': alt_metrics.get('BER', alt_metrics.get('BER_ROV', 1.0)),
                'Link_Quality': alt_metrics.get('Link_Quality', alt_metrics.get('Link_Quality_ROV', '0/70')),
                'Jitter': alt_metrics.get('Jitter', 0.0),
            }
    
    # If not available, collect them now
    if not alternative_metrics and alternative_rov:
        alternative_metrics = collect_rov_side_metrics(
            _auv, alternative_rov, t, distance_to_alternative_km,
            SDNmm, None, None  # Don't need all ROVs for alternative
        )
    
    # Make LinUCB decision (pass alternative_metrics so context can be built correctly)
    should_handover, target_ap, context, action, ucb_values = \
        linucb_controller.decide_handover(
            current_metrics,
            current_ap_name,
            alternative_ap_name,
            auv_position,
            rov_positions,
            alternative_metrics=alternative_metrics,  # Pass alternative metrics for proper context
            auv_name=_auv.name,
            current_time=t
        )
    
    # CRITICAL FIX: Calculate reward based on the correct AP metrics
    # If handover action, use alternative AP metrics; if stay action, use current AP metrics
    if action == 1 and alternative_metrics:
        # Use alternative AP metrics for handover reward
        reward_metrics = alternative_metrics.copy()
        reward_distance = distance_to_alternative_km
        print(f"\n    💰 Computing reward for Handover using alternative AP ({alternative_ap_name}) metrics")
        print(f"       Distance to alternative: {distance_to_alternative_km:.6f} km")
    else:
        # Use current AP metrics for stay reward
        reward_metrics = current_metrics
        reward_distance = distance_to_current_km
        print(f"\n    💰 Computing reward for Stay using current AP ({current_ap_name}) metrics")
        print(f"       Distance to current: {distance_to_current_km:.6f} km")
    
    reward = linucb_controller.calculate_reward(
        reward_metrics,
        distance_to_current_ap=reward_distance
    )
    print(f"       Reward: {reward:.6f}")
    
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
    
    # Add LinUCB-specific fields
    current_metrics['linucb_action'] = action
    current_metrics['linucb_action_name'] = linucb_controller.action_names[action]
    current_metrics['linucb_reward'] = reward
    current_metrics['ucb_stay'] = ucb_values['ucb_stay']
    current_metrics['ucb_handover'] = ucb_values['ucb_handover']
    current_metrics['expected_stay'] = ucb_values['expected_stay']
    current_metrics['expected_handover'] = ucb_values['expected_handover']
    current_metrics['ucb_difference'] = ucb_values.get('ucb_difference', 0.0)
    current_metrics['hysteresis_margin'] = ucb_values.get('hysteresis_margin', 2.0)
    current_metrics['effective_hysteresis'] = ucb_values.get('effective_hysteresis', 2.0)
    current_metrics['in_cooldown'] = ucb_values.get('in_cooldown', False)
    current_metrics['target_ap'] = target_ap
    current_metrics['handover_decision'] = target_ap
    current_metrics['decision_reason'] = f'LinUCB (ROV-Side): {ucb_values.get("decision_reason", "N/A")}'
    current_metrics['handover_occurred'] = should_handover
    
    # Update last_handover_action_time if handover happens
    if should_handover and _auv.name and t is not None:
        linucb_controller.last_handover_action_time[_auv.name] = t
    
    return current_metrics, should_handover, target_ap, ucb_values

def main():
    """Main simulation function"""
    parser = argparse.ArgumentParser(description='LinUCB Network Simulation with ROV-Side Measurement')
    parser.add_argument('--mode', choices=['full', '3auv', '1auv'], default='1auv',
                      help='Simulation mode (default: 1auv)')
    args = parser.parse_args()
    mode = args.mode
    
    print("="*70)
    print("LINUCB NETWORK SIMULATION WITH ROV-SIDE MEASUREMENT")
    print("="*70)
    print(f"Mode: {mode}")
    print(f"ROV Measurement: {'✅ Available' if ROV_MEASUREMENT_AVAILABLE else '❌ Not Available'}")
    print("="*70)
    
    # Load positions
    positions = load_positions()
    
    init_pos = {}
    init_pos['rov1'] = positions.get('rov_position', {}).get('rov_ap1', '10,10,5')
    init_pos['rov2'] = positions.get('rov_position', {}).get('rov_ap2', '50,50,6')
    init_pos['rov3'] = positions.get('rov_position', {}).get('rov_ap3', '10,50,5')
    init_pos['rov4'] = positions.get('rov_position', {}).get('rov_ap4', '50,10,6')
    init_pos['usv_mc'] = positions.get('usv_mc', '30,30,1')
    
    # Set AUV positions based on mode
    if mode == '1auv':
        try:
            from shared_config_loader import get_selected_auv_1auv
            selected_auv_num = get_selected_auv_1auv()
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
    
    # Start controllers
    CLTs[0].start()
    CLTs[1].start()
    CLTs[2].start()
    CLTs[3].start()
    CLTs[4].start()
    
    ROVs[0].start([CLTs[1]])
    ROVs[1].start([CLTs[2]])
    ROVs[2].start([CLTs[3]])
    ROVs[3].start([CLTs[4]])
    
    # Disable firewall
    for _auv in AUVs:
        _auv.cmd("sudo ufw disable")
    for _rov in ROVs:
        _rov.cmd("sudo ufw disable")
    
    # Initialize measurement modules
    SDNmm = SDNMetricsMeasurement()
    # Note: ROV_measurement not needed - using theoretical/estimated metrics instead
    
    # Initialize LinUCB controller with parameters from config.json
    try:
        from shared_config_loader import get_linucb_bsc_side_config, load_config
        config = load_config()
        linucb_config = get_linucb_bsc_side_config(config)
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
    
    # Load or create model
    try:
        result_dir = get_logs_directory()
        os.makedirs(result_dir, exist_ok=True)  # Create directory if it doesn't exist
        fix_file_ownership(result_dir)
        model_file = os.path.join(result_dir, 'linucb_model.pkl')
        if linucb_controller.load_model(model_file):
            print(f"✓ Loaded existing LinUCB model from {model_file}")
        else:
            print("✓ Starting with new LinUCB model")
    except Exception as e:
        print(f"⚠️  Warning: Could not get logs directory: {e}")
        # Fallback to local file
        result_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Results', 'logs', 'CCN_Project_LinUCB_BSC_Side')
        os.makedirs(result_dir, exist_ok=True)
        model_file = os.path.join(result_dir, 'linucb_model.pkl')
        if linucb_controller.load_model(model_file):
            print(f"✓ Loaded existing LinUCB model from {model_file}")
        else:
            print("✓ Starting with new LinUCB model")
    
    # ROV positions
    rov_positions = {
        'rov_ap1': init_pos['rov1'],
        'rov_ap2': init_pos['rov2'],
        'rov_ap3': init_pos['rov3'],
        'rov_ap4': init_pos['rov4']
    }
    
    # Initialize AP mapping
    auv_ap_mapping = {}
    for _auv in AUVs:
        # Find closest ROV
        auv_pos = init_pos.get(_auv.name, '20,20,0')
        min_dist = float('inf')
        closest_ap = 'rov_ap1'
        for ap_name, ap_pos in rov_positions.items():
            dist = calculate_distance_3d(auv_pos, ap_pos)
            if dist < min_dist:
                min_dist = dist
                closest_ap = ap_name
        auv_ap_mapping[_auv.name] = closest_ap
    
    # Initial AP assignment
    net.startMobility(time=0)
    for _auv in AUVs:
        target_ap = auv_ap_mapping[_auv.name]
        ap_to_essid = {'rov_ap1': 'rov1', 'rov_ap2': 'rov2', 'rov_ap3': 'rov3', 'rov_ap4': 'rov4'}
        essid = ap_to_essid.get(target_ap, 'rov1')
        _auv.cmd(f'iwconfig {_auv.name}-wlan0 essid {essid}')
        time.sleep(0.5)
    
    # Determine simulation duration
    try:
        duration = len(positions.get('auv_position', {}).get('auv1', {})) - 1
    except:
        duration = 30
    
    # Main simulation loop
    main_dict = {}
    summary_data = []  # Store summary data for final table
    
    # FORCED EXPLORATION: DISABLED - Using pure UCB from step 0
    # Both b[0] and b[1] start at 0.02 (balanced initialization)
    forced_exploration_steps = 0  # Disabled - pure UCB from start
    all_rov_names = ['rov_ap1', 'rov_ap2', 'rov_ap3', 'rov_ap4']
    
    for t in range(duration + 1):
        print_time_step_header(t)
        handovers_this_step = []
        
        # Update AUV positions
        for _auv in AUVs:
            try:
                auv_pos = positions.get('auv_position', {}).get(_auv.name, {}).get(str(t), None)
                if auv_pos:
                    _auv.setPosition(auv_pos)
            except:
                pass
        
        time.sleep(1)
        
        # Process each AUV
        for _auv in AUVs:
            print_processing_auv(_auv.name)
            
            # Get current position
            try:
                auv_position = positions.get('auv_position', {}).get(_auv.name, {}).get(str(t), '0,0,0')
            except:
                auv_position = '0,0,0'
            
            # FORCED EXPLORATION: At steps 0-3, force handover to each ROV in sequence to initialize b[1]
            # This gives b[1] real rewards from all ROVs, making it comparable to b[0]
            # After step 3, pure UCB decides (distance is already a factor in context/reward)
            if t < forced_exploration_steps:
                # Determine target ROV for this step (cycle through all 4)
                target_rov_index = t % len(all_rov_names)
                forced_target_ap = all_rov_names[target_rov_index]
                current_ap_name = auv_ap_mapping.get(_auv.name, 'rov_ap1')
                
                # Only force if not already connected to target
                if forced_target_ap != current_ap_name:
                    print(f"    🔬 FORCED EXPLORATION (Step {t}): Forcing handover to {forced_target_ap} to initialize b[1]")
                    
                    # Get current metrics to build context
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
                    
                    # Calculate distances
                    distances_to_all_rovs = {}
                    for i, rov in enumerate(ROVs):
                        rov_name = f'rov_ap{i+1}'
                        rov_pos = rov_positions.get(rov_name, '0,0,0')
                        distances_to_all_rovs[rov_name] = calculate_distance_3d(auv_position, rov_pos)
                    
                    distance_to_target = distances_to_all_rovs.get(forced_target_ap, float('inf'))
                    distance_to_target_km = distance_to_target / 1000.0
                    
                    # Find target ROV
                    target_rov_index = all_rov_names.index(forced_target_ap)
                    target_rov = ROVs[target_rov_index]
                    
                    # Collect metrics for target ROV (the one we're handovering TO)
                    target_metrics = collect_rov_side_metrics(
                        _auv, target_rov, t, distance_to_target_km,
                        SDNmm, None, None
                    )
                    
                    # Build handover context using target ROV metrics
                    context_handover = linucb_controller.extract_context(
                        {},  # Empty metrics dict - we'll use alternative_metrics
                        current_ap_name,
                        forced_target_ap,
                        auv_position,
                        rov_positions,
                        alternative_metrics=target_metrics
                    )
                    
                    # Calculate reward for handover action using target ROV metrics
                    reward = linucb_controller.calculate_reward(
                        target_metrics,
                        distance_to_current_ap=distance_to_target_km
                    )
                    
                    print(f"    💰 Forced handover reward: {reward:.6f} (using {forced_target_ap} metrics)")
                    
                    # Update model with handover action (action=1)
                    linucb_controller.update(context_handover, action=1, reward=reward, auv_name=_auv.name, current_time=t)
                    
                    # Actually perform the handover
                    old_ap = current_ap_name
                    if perform_handover(net, _auv, old_ap, forced_target_ap):
                        auv_ap_mapping[_auv.name] = forced_target_ap
                        handovers_this_step.append(_auv.name)
                        print_handover_notification(_auv.name, old_ap, forced_target_ap, "FORCED EXPLORATION")
                        
                        # Build metrics dict for storage
                        auv_dict_info = target_metrics.copy()
                        auv_dict_info.update({
                            'AUV_ID': _auv.name,
                            'node': _auv.name,
                            'Timestamp': t,
                            'time': t,
                            'position': auv_position,
                            'current_ap': forced_target_ap,
                            'distance_to_current_ap': distance_to_target,
                            'distance_to_current_ap_km': distance_to_target_km,
                            'linucb_action': 1,
                            'linucb_action_name': 'Handover',
                            'linucb_reward': reward,
                            'forced_exploration': True,
                        })
                        
                        # Store metrics
                        ID = str(t) + '_' + f"{_auv.name}"
                        main_dict[ID] = auv_dict_info
                    else:
                        print(f"    ⚠️  Forced handover failed!")
                        # Continue with normal flow
                        auv_dict_info, should_handover, target_ap, ucb_values = \
                            retrieve_info_linucb_rov_side(
                                SDNmm, _auv, ROVs, rov_positions, auv_position,
                                linucb_controller, auv_ap_mapping, t
                            )
                else:
                    print(f"    🔬 FORCED EXPLORATION (Step {t}): Already connected to {forced_target_ap}, collecting metrics")
                    # Already connected to target, just collect metrics normally
                    auv_dict_info, should_handover, target_ap, ucb_values = \
                        retrieve_info_linucb_rov_side(
                            SDNmm, _auv, ROVs, rov_positions, auv_position,
                            linucb_controller, auv_ap_mapping, t
                        )
            else:
                # Normal decision flow (steps 4+)
                # Retrieve info and make decision
                auv_dict_info, should_handover, target_ap, ucb_values = \
                    retrieve_info_linucb_rov_side(
                        SDNmm, _auv, ROVs, rov_positions, auv_position,
                        linucb_controller, auv_ap_mapping, t
                    )
                
                # Perform handover if needed
                if should_handover and target_ap != auv_ap_mapping.get(_auv.name, 'rov_ap1'):
                    old_ap = auv_ap_mapping.get(_auv.name, 'rov_ap1')
                    if perform_handover(net, _auv, old_ap, target_ap):
                        auv_ap_mapping[_auv.name] = target_ap
                        handovers_this_step.append(_auv.name)
                        print_handover_notification(_auv.name, old_ap, target_ap, "LinUCB (ROV-Side)")
            
            # Store metrics (if not already stored during forced exploration)
            if t >= forced_exploration_steps or 'forced_exploration' not in auv_dict_info:
                ID = str(t) + '_' + f"{_auv.name}"
                main_dict[ID] = auv_dict_info
            
            # Store summary data for final table (skip forced exploration steps in summary)
            if t >= forced_exploration_steps:
                signal_level = auv_dict_info.get('Signal_Level', '-100 dBm')
                if isinstance(signal_level, str):
                    signal_value = signal_level.replace(' dBm', '').strip()
                else:
                    signal_value = str(signal_level)
                
                summary_data.append({
                'Time': t,
                'AUV': _auv.name,
                'Connected_ROV': auv_dict_info.get('current_ap', 'unknown'),
                'Signal_Level': signal_value,
                'Throughput_kbps': auv_dict_info.get('Throughput', 0.0) * 1000.0,  # Convert to kbps
                'Packet_Loss': auv_dict_info.get('Packet_Loss', 100.0),
                'BER': auv_dict_info.get('BER', 1.0),
                'Latency_ms': auv_dict_info.get('Latency', 1000.0),
                'Distance_km': auv_dict_info.get('distance_to_current_ap_km', 0.0),
                'UCB_Stay': auv_dict_info.get('ucb_stay', 0.0),
                'UCB_Handover': auv_dict_info.get('ucb_handover', 0.0),
                'Expected_Stay': auv_dict_info.get('expected_stay', 0.0),
                'Expected_Handover': auv_dict_info.get('expected_handover', 0.0),
                'UCB_Difference': auv_dict_info.get('ucb_difference', 0.0),
                'Action': auv_dict_info.get('linucb_action_name', 'Stay'),
                'Handover_Occurred': auv_dict_info.get('handover_occurred', False),
                'Reward': auv_dict_info.get('linucb_reward', 0.0)
                })
        
        time.sleep(1)
    
    net.stopMobility(time=duration+1)
    time.sleep(5)
    
    # Save model
    try:
        result_dir = get_logs_directory()
        os.makedirs(result_dir, exist_ok=True)  # Create directory if it doesn't exist
        fix_file_ownership(result_dir)
        model_file = os.path.join(result_dir, 'linucb_model.pkl')
    except Exception as e:
        print(f"⚠️  Warning: Could not get logs directory: {e}")
        # Fallback to local file
        result_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Results', 'logs', 'CCN_Project_LinUCB_BSC_Side')
        os.makedirs(result_dir, exist_ok=True)
        model_file = os.path.join(result_dir, 'linucb_model.pkl')
    
    linucb_controller.save_model(model_file)
    
    # Print statistics
    print("\n" + "="*60)
    print("SIMULATION COMPLETE - FINAL STATISTICS")
    print("="*60)
    linucb_controller.print_statistics()
    
    # Save metrics
    try:
        result_dir = get_logs_directory()
        os.makedirs(result_dir, exist_ok=True)  # Create directory if it doesn't exist
        fix_file_ownership(result_dir)
        from shared_metrics_structure import standardize_metrics_for_saving
        main_dict = standardize_metrics_for_saving(main_dict)
    except Exception as e:
        print(f"⚠️  Warning: Could not get logs directory: {e}")
        result_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Results', 'logs', 'CCN_Project_LinUCB_BSC_Side')
        os.makedirs(result_dir, exist_ok=True)
    
    # Convert to JSON serializable
    def convert_to_json_serializable(obj):
        if isinstance(obj, np.integer):
            return int(obj)
        elif isinstance(obj, np.floating):
            return float(obj)
        elif isinstance(obj, np.ndarray):
            return obj.tolist()
        elif isinstance(obj, dict):
            return {k: convert_to_json_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [convert_to_json_serializable(item) for item in obj]
        return obj
    
    serializable_dict = convert_to_json_serializable(main_dict)
    with open(f"{result_dir}/Metrics_LinUCB_BSC_Side.json", "w") as json_file:
        json.dump(serializable_dict, json_file, indent=4)
    
    print(f"\n✓ Metrics saved to {result_dir}/Metrics_LinUCB_BSC_Side.json")
    print(f"✓ LinUCB model saved to {model_file}")
    
    # Print summary table
    print("\n" + "="*150)
    print("SUMMARY TABLE: All Metrics and UCB Values for All Time Steps")
    print("="*150)
    
    if summary_data:
        # Create table header
        header = (f"{'Time':<6} {'AUV':<8} {'ROV':<12} {'Signal':<12} {'Thruput':<12} {'PktLoss':<10} "
                 f"{'BER':<10} {'Latency':<10} {'Dist':<8} {'UCB_Stay':<12} {'UCB_Handover':<12} "
                 f"{'UCB_Diff':<12} {'Action':<10} {'HO':<6} {'Reward':<8}")
        print(header)
        print("-" * 150)
        
        # Print each row
        for row in summary_data:
            signal_str = str(row['Signal_Level'])
            if len(signal_str) > 11:
                signal_str = signal_str[:11]
            
            line = (f"{row['Time']:<6} "
                   f"{row['AUV']:<8} "
                   f"{row['Connected_ROV']:<12} "
                   f"{signal_str:<12} "
                   f"{row['Throughput_kbps']:<12.3f} "
                   f"{row['Packet_Loss']:<10.2f} "
                   f"{row['BER']:<10.6f} "
                   f"{row['Latency_ms']:<10.2f} "
                   f"{row['Distance_km']:<8.3f} "
                   f"{row['UCB_Stay']:<12.6f} "
                   f"{row['UCB_Handover']:<12.6f} "
                   f"{row['UCB_Difference']:<12.6f} "
                   f"{row['Action']:<10} "
                   f"{'Yes' if row['Handover_Occurred'] else 'No':<6} "
                   f"{row['Reward']:<8.3f}")
            print(line)
        
        print("="*150)
        print(f"\nTotal time steps: {len(summary_data)}")
        handovers_count = sum(1 for row in summary_data if row['Handover_Occurred'])
        print(f"Total handovers: {handovers_count}")
        if len(summary_data) > 0:
            print(f"Handover rate: {handovers_count/len(summary_data)*100:.1f}%")
    else:
        print("No summary data available")
    
    net.stop()

if __name__ == '__main__':
    setLogLevel('info')
    main()
