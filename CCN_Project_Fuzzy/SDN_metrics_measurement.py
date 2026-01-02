"""
SDN Wireless Metrics Measurement Script using Mininet-WiFi

This script sets up a wireless network topology using Mininet-WiFi and measures various network metrics:
- Throughput
- Latency
- Packet Loss
- Bandwidth Utilization
- Controller Throughput
- Controller Latency
"""

import re
import time
import os
import subprocess
import sys
import csv
import math
import numpy as np
import matplotlib.pyplot as plt

from mininet.node import Controller, RemoteController
from mininet.link import TCLink
from mininet.log import setLogLevel, info
from mininet.cli import CLI
from mn_wifi.net import Mininet_wifi
from mininet.link import TCLink, Link
from mn_wifi.node import OVSKernelAP

class SDNMetricsMeasurement:
    
    def __init__(self):
        """Initialize SDNMetricsMeasurement with config values."""
        # Load configuration for default values
        self.config = None
        self.acoustic_config = None
        try:
            import os
            import sys
            parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if parent_dir not in sys.path:
                sys.path.insert(0, parent_dir)
            from shared_config_loader import load_config, get_underwater_acoustic_config
            self.config = load_config()
            self.acoustic_config = get_underwater_acoustic_config(self.config)
        except ImportError:
            # Use default values if config not available
            self.acoustic_config = {
                'tx_power_dbm': 180.0,
                'frequency_hz': 20000,
                'bandwidth_hz': 2000,
                'noise_floor_dbm': -90.0,
                'temperature_celsius': 10,
                'salinity_psu': 35,
                'depth_meters': 100
            }

    # ===========================
    # Measurement Functions
    # ===========================
    def return_IP(self, node, _ifconfig):

        # Use regular expression to find the IP address after 'inet'
        match = re.search(fr'{node}-wlan.*\n\s*inet\s+(\d+\.\d+\.\d+\.\d+)', _ifconfig)

        if match:
            ip_address = match.group(1)
            # print(f"The extracted IP address is: {ip_address}")
            return ip_address
        else:
            print("No IP address found.")
            return 0

    def extract_iwconfig_values(self, auv, _iwconfig):
        data = {}

        # Extract ESSID
        essid_match = re.search(r'ESSID:"([^"]+)"', _iwconfig)
        if essid_match:
            data['ESSID'] = essid_match.group(1)

        # Extract Mode
        mode_match = re.search(r'Mode:([^\s]+)', _iwconfig)
        if mode_match:
            data['Mode'] = mode_match.group(1)

        # Extract Frequency
        frequency_match = re.search(r'Frequency:([\d\.]+) GHz', _iwconfig)
        if frequency_match:
            data['Frequency'] = frequency_match.group(1) + " GHz"

        # Extract Access Point
        ap_match = re.search(r'Access Point: ([\w:]+)', _iwconfig)
        if ap_match:
            data['Access_Point'] = ap_match.group(1)

        # Extract Bit Rate
        bitrate_match = re.search(r'Bit Rate:([\d\.]+ Mb/s)', _iwconfig)
        if bitrate_match:
            data['Bit_Rate'] = bitrate_match.group(1)

        # Extract Tx-Power
        txpower_match = re.search(r'Tx-Power=([\d]+ dBm)', _iwconfig)
        if txpower_match:
            data['Tx-Power'] = txpower_match.group(1)

        # Extract Link Quality
        link_quality_match = re.search(r'Link Quality=([\d/]+)', _iwconfig)
        if link_quality_match:
            data['Link_Quality'] = link_quality_match.group(1)

        # Extract Signal Level
        signal_level_match = re.search(r'Signal level=(-?[\d]+ dBm)', _iwconfig)
        if signal_level_match:
            data['Signal_Level'] = signal_level_match.group(1)

        # Extract Invalid misc
        invalid_misc_match = re.search(r'Invalid misc:([\d]+)', _iwconfig)
        if invalid_misc_match:
            data['Invalid_misc'] = invalid_misc_match.group(1)

        return data

    def calculate_absorption_coefficient(self, frequency_hz, temperature=10, salinity=35, depth=100):
        """
        Calculate absorption coefficient for underwater acoustic propagation
        using Urick model (simplified version).
        
        :param frequency_hz: Frequency in Hz
        :param temperature: Temperature in Celsius (default: 10°C)
        :param salinity: Salinity in PSU (default: 35 PSU)
        :param depth: Depth in meters (default: 100m)
        :return: Absorption coefficient in dB/km
        """
        # Convert frequency to kHz for the formula
        f_khz = frequency_hz / 1000.0
        
        # Urick absorption coefficient formula (simplified)
        # A = 0.1 * f^2 / (1 + f^2)
        # B = 40 * f^2 / (4100 + f^2) * exp(-depth/6000)
        # C = 2.75e-4 * f^2
        # alpha = A + B + C (in dB/km)
        
        A = 0.1 * (f_khz ** 2) / (1 + f_khz ** 2)
        B = 40 * (f_khz ** 2) / (4100 + f_khz ** 2) * math.exp(-depth / 6000.0)
        C = 2.75e-4 * (f_khz ** 2)
        
        alpha = A + B + C  # Absorption coefficient in dB/km
        
        return alpha
    
    def calculate_received_signal_strength(self, tx_power_dbm, frequency_hz, distance_km,
                                          temperature=10, salinity=35, depth=100):
        """
        Calculate received signal strength based on transmit power and path loss.
        
        Received Signal = TX Power - Absorption Loss - Spreading Loss
        
        Where:
        - Absorption Loss = alpha * distance (dB)
        - Spreading Loss = 20 * log10(distance) (dB, spherical spreading)
        
        :param tx_power_dbm: Transmit power in dBm (e.g., 180 dBm)
        :param frequency_hz: Frequency in Hz (e.g., 20000 for 20 KHz)
        :param distance_km: Distance in kilometers
        :param temperature: Temperature in Celsius (default: 10°C)
        :param salinity: Salinity in PSU (default: 35 PSU)
        :param depth: Depth in meters (default: 100m)
        :return: Received signal strength in dBm
        """
        # Calculate absorption coefficient
        alpha_db_per_km = self.calculate_absorption_coefficient(
            frequency_hz, temperature, salinity, depth
        )
        
        # Absorption loss: alpha * distance (in dB)
        absorption_loss_db = alpha_db_per_km * distance_km
        
        # Spreading loss: 20 * log10(distance) for spherical spreading (in dB)
        distance_m = distance_km * 1000  # Convert to meters
        spreading_loss_db = 20 * math.log10(distance_m) if distance_m > 0 else 0
        
        # Total path loss
        total_path_loss_db = absorption_loss_db + spreading_loss_db
        
        # Received signal strength
        received_signal_dbm = tx_power_dbm - total_path_loss_db
        
        return received_signal_dbm, absorption_loss_db, spreading_loss_db
    
    def calculate_theoretical_throughput(self, tx_power_dbm, frequency_hz, distance_km, 
                                        packet_loss_percent=0, bandwidth_hz=None,
                                        temperature=10, salinity=35, depth=100,
                                        signal_level_dbm=None):
        """
        Calculate theoretical throughput using Shannon-Hartley capacity formula
        for underwater acoustic communication.
        
        C = B * log2(1 + SNR)
        
        Where:
        - B = bandwidth (can be provided or estimated from frequency)
        - SNR = signal-to-noise ratio (calculated from TX power, path loss, and noise floor)
        - Effective throughput = C * (1 - packet_loss) * efficiency_factor
        
        Path loss includes:
        - Absorption loss: alpha * distance (frequency, temperature, salinity, depth dependent)
        - Spreading loss: 20 * log10(distance) (spherical spreading)
        
        :param tx_power_dbm: Transmit power in dBm (e.g., 180 dBm). If None, uses signal_level_dbm.
        :param frequency_hz: Frequency in Hz (e.g., 20000 for 20 KHz)
        :param distance_km: Distance in kilometers
        :param packet_loss_percent: Packet loss percentage (0-100)
        :param bandwidth_hz: Bandwidth in Hz (optional, will estimate from frequency if not provided)
        :param temperature: Temperature in Celsius (default: 10°C)
        :param salinity: Salinity in PSU (default: 35 PSU)
        :param depth: Depth in meters (default: 100m)
        :param signal_level_dbm: Received signal level in dBm (optional, if provided, uses this instead of calculating)
        :return: Theoretical throughput in Mbps
        """
        # Calculate received signal strength from TX power and path loss
        if signal_level_dbm is None:
            if tx_power_dbm is None:
                # Fallback: use default TX power for underwater acoustic
                tx_power_dbm = 180.0  # dBm (typical for underwater acoustic transmitters)
            received_signal_dbm, absorption_loss_db, spreading_loss_db = \
                self.calculate_received_signal_strength(
                    tx_power_dbm, frequency_hz, distance_km,
                    temperature, salinity, depth
                )
        else:
            # Use provided signal level (from iwconfig)
            received_signal_dbm = signal_level_dbm
            # Calculate path loss components for display
            alpha_db_per_km = self.calculate_absorption_coefficient(
                frequency_hz, temperature, salinity, depth
            )
            absorption_loss_db = alpha_db_per_km * distance_km
            distance_m = distance_km * 1000
            spreading_loss_db = 20 * math.log10(distance_m) if distance_m > 0 else 0
        
        # Underwater acoustic noise floor (typical: -90 to -80 dBm)
        # Depends on sea state, depth, and frequency
        noise_floor_dbm = -90.0  # Conservative estimate for 20 KHz
        
        # Calculate SNR in dB
        snr_db = received_signal_dbm - noise_floor_dbm
        
        # Convert SNR to linear scale
        snr_linear = 10 ** (snr_db / 10.0)
        
        # Determine bandwidth
        if bandwidth_hz is None:
            # Estimate bandwidth from frequency
            # For underwater acoustic: bandwidth is typically 1-10% of center frequency
            # At 20 KHz, typical bandwidth is 1-5 KHz (1000-5000 Hz)
            # Use 2 KHz (2000 Hz) as a reasonable default for 20 KHz center frequency
            if frequency_hz == 20000:
                bandwidth_hz = 2000  # 2 KHz bandwidth for 20 KHz center frequency
            else:
                # General rule: 10% of frequency, but cap at reasonable limits
                bandwidth_hz = min(frequency_hz * 0.1, 10000)  # Max 10 KHz
        
        # Shannon-Hartley capacity: C = B * log2(1 + SNR)
        # This gives the theoretical maximum data rate in bits per second
        capacity_bps = bandwidth_hz * math.log2(1 + snr_linear)
        
        # Convert to Mbps
        capacity_mbps = capacity_bps / 1e6
        
        # Apply packet loss: effective_throughput = capacity * (1 - packet_loss)
        packet_loss_ratio = packet_loss_percent / 100.0
        effective_throughput = capacity_mbps * (1 - packet_loss_ratio)
        
        # Apply efficiency factor to account for protocol overhead, multipath, etc.
        efficiency_factor = 0.8  # 80% efficiency (conservative)
        effective_throughput *= efficiency_factor
        
        return max(0.0, effective_throughput)
    
    def calculate_packet_loss_from_snr(self, snr_db, modulation='BPSK'):
        """
        Calculate packet loss percentage from SNR for underwater acoustic communication.
        
        Packet loss is related to Bit Error Rate (BER), which depends on SNR and modulation scheme.
        For underwater acoustic communication, we use a simplified model:
        - BER = 0.5 * erfc(sqrt(SNR_linear)) for BPSK
        - Packet loss ≈ 1 - (1 - BER)^packet_size_bits
        
        :param snr_db: Signal-to-noise ratio in dB
        :param modulation: Modulation scheme (default: 'BPSK')
        :return: Packet loss percentage (0-100)
        """
        # Convert SNR from dB to linear scale
        snr_linear = 10 ** (snr_db / 10.0)
        
        # Calculate Bit Error Rate (BER) based on modulation
        if modulation == 'BPSK':
            # BER for BPSK: 0.5 * erfc(sqrt(SNR))
            sqrt_snr = math.sqrt(snr_linear)
            if sqrt_snr > 0:
                # Use scipy.special.erfc if available, otherwise use approximation
                try:
                    from scipy.special import erfc
                    ber = 0.5 * erfc(sqrt_snr)
                except ImportError:
                    # Approximation for erfc(x) for x > 0
                    if sqrt_snr > 3:
                        # Large x approximation
                        ber = (1.0 / (2.0 * math.sqrt(math.pi))) * math.exp(-snr_linear) / sqrt_snr
                    elif sqrt_snr > 1:
                        # Medium x: use Q-function approximation
                        ber = 0.5 * math.exp(-snr_linear)
                    else:
                        # Low SNR: use more accurate approximation
                        ber = 0.5 * (1.0 - sqrt_snr / math.sqrt(2.0 * math.pi))
                        ber = max(0.0, min(0.5, ber))
            else:
                ber = 0.5  # Worst case
        else:
            # Default: simple exponential model
            ber = 0.5 * math.exp(-snr_linear)
        
        # Ensure BER is in valid range
        ber = max(1e-10, min(0.5, ber))  # Avoid zero and cap at 0.5
        
        # Typical packet size for underwater acoustic: 100-1000 bytes = 800-8000 bits
        # Use 1000 bytes = 8000 bits as typical packet size
        packet_size_bits = 8000
        
        # Packet loss = 1 - (1 - BER)^packet_size
        if ber < 1e-6:
            # Very small BER: use linear approximation
            packet_loss_ratio = min(1.0, ber * packet_size_bits)
        elif ber < 0.01:
            # Small BER: use approximation
            packet_loss_ratio = min(1.0, ber * packet_size_bits)
        else:
            # Larger BER: use exact formula
            try:
                packet_loss_ratio = 1.0 - math.exp(packet_size_bits * math.log(1.0 - ber))
            except (ValueError, OverflowError):
                # If calculation fails, use approximation
                packet_loss_ratio = min(1.0, ber * packet_size_bits)
        
        # Convert to percentage
        packet_loss_percent = packet_loss_ratio * 100.0
        
        # Ensure we have a minimum non-zero value
        if packet_loss_percent < 0.01:
            packet_loss_percent = 0.01  # 0.01% minimum
        
        # Cap at reasonable values (0-100%)
        packet_loss_percent = max(0.01, min(100.0, packet_loss_percent))
        
        return packet_loss_percent

    def measure_throughput(self, server, client, duration=5, distance_km=None, 
                         signal_level_dbm=None, frequency_hz=20000, packet_loss_percent=None,
                         bandwidth_hz=None, tx_power_dbm=180.0):
        """
        Calculate throughput using Shannon-Hartley capacity formula:
        C = B * log2(1 + SNR) * (1 - packet_loss) * efficiency_factor
        
        Based on:
        - Bandwidth (B) - from frequency or provided
        - SNR - calculated from TX power, path loss (absorption + spreading), and noise floor
        - Packet loss - reduces effective throughput
        
        :param server: Server node
        :param client: Client node
        :param duration: Duration for iperf3 (not used, kept for compatibility)
        :param distance_km: Distance in kilometers (required)
        :param signal_level_dbm: Signal level in dBm (optional, if not provided, calculates from TX power)
        :param frequency_hz: Frequency in Hz (default: 20000 for 20 KHz)
        :param packet_loss_percent: Packet loss percentage (0-100)
        :param bandwidth_hz: Bandwidth in Hz (optional, will estimate from frequency)
        :param tx_power_dbm: Transmit power in dBm (default: 180 dBm for underwater acoustic)
        :return: Throughput in Mbps (calculated from physical parameters)
        """
        # PRIMARY METHOD: Calculate theoretical throughput using Shannon-Hartley
        # Use TX power (180 dBm) to calculate received signal strength from path loss
        if distance_km is not None:
            # Calculate received signal strength from TX power and path loss
            received_signal_dbm, absorption_loss_db, spreading_loss_db = \
                self.calculate_received_signal_strength(
                    tx_power_dbm, frequency_hz, distance_km
                )
            
            # Calculate theoretical throughput using calculated received signal
            theoretical_throughput = self.calculate_theoretical_throughput(
                tx_power_dbm, frequency_hz, distance_km,
                packet_loss_percent if packet_loss_percent is not None else 0,
                bandwidth_hz=bandwidth_hz,
                signal_level_dbm=received_signal_dbm
            )
            
            # Calculate SNR and display information
            noise_floor_dbm = -90.0
            snr_db = received_signal_dbm - noise_floor_dbm
            estimated_bw = bandwidth_hz if bandwidth_hz else (2000 if frequency_hz == 20000 else frequency_hz * 0.1)
            total_path_loss_db = absorption_loss_db + spreading_loss_db
            
            print(f"  📊 Throughput Calculation (Shannon-Hartley):")
            print(f"     TX Power: {tx_power_dbm:.1f} dBm")
            print(f"     Bandwidth: {estimated_bw/1000:.2f} KHz")
            print(f"     Distance: {distance_km:.3f} km")
            print(f"     Path Loss: {total_path_loss_db:.1f} dB (absorption: {absorption_loss_db:.1f} dB, spreading: {spreading_loss_db:.1f} dB)")
            print(f"     Received Signal: {received_signal_dbm:.1f} dBm (calculated from TX power - path loss)")
            print(f"     Noise: {noise_floor_dbm:.1f} dBm")
            print(f"     SNR: {snr_db:.1f} dB")
            print(f"     Packet Loss: {packet_loss_percent if packet_loss_percent is not None else 0:.1f}%")
            print(f"     Result: {theoretical_throughput:.6f} Mbps ({theoretical_throughput*1000:.3f} kbps)")
            
            return theoretical_throughput, None
        
        # FALLBACK: If theoretical calculation not possible
        print("  ⚠️  Cannot calculate theoretical throughput (missing signal_level or distance)")
        print("     Returning 0.0 Mbps")
        return 0.0, None

    def measure_combined_ping_metrics(self, src, dst, count=3):
        """
        OPTIMIZED: Combined function to measure latency, packet loss, and jitter in a single ping operation.
        This reduces execution time significantly by avoiding multiple ping calls.

        :param src: Source node
        :param dst: Destination node  
        :param count: Number of ping packets (reduced from 5-10 to 3 for speed)
        :return: Tuple of (latency, packet_loss, jitter)
        """
        # Single ping operation with short interval for faster execution
        ping_result = src.cmd('ping -c {} -i 0.2 {}'.format(count, dst.IP()))

        # Parse latency (average)
        match = re.search(r'avg\/', ping_result)
        if match:
            stats = re.search(r'=\s*([\d\.]+)/([\d\.]+)/([\d\.]+)/([\d\.]+)\s*ms', ping_result)
            if stats:
                avg_latency = float(stats.group(1))
            else:
                avg_latency = 0.0
        else:
            avg_latency = 0.0

        # Parse packet loss
        loss_match = re.search(r'(\d+)% packet loss', ping_result)
        packet_loss = float(loss_match.group(1)) if loss_match else 100.0

        # Calculate jitter from individual ping times
        ping_times = re.findall(r'time=([\d\.]+) ms', ping_result)
        ping_times = [float(t) for t in ping_times]

        if len(ping_times) >= 2:
            diffs = [abs(ping_times[i] - ping_times[i - 1]) for i in range(1, len(ping_times))]
            jitter = np.mean(diffs)
        else:
            jitter = 0.0

        return avg_latency, packet_loss, jitter

    def measure_latency(self, src, dst, count=3):
        """
        OPTIMIZED: Simplified latency measurement using combined function.
        """
        latency, _, _ = self.measure_combined_ping_metrics(src, dst, count)
        return latency

    def measure_packet_loss(self, src, dst, count=10, snr_db=None, distance_km=None, 
                           tx_power_dbm=180.0, frequency_hz=20000):
        """
        Measure packet loss between src and dst.
        
        For underwater acoustic communication, packet loss is calculated from SNR
        rather than ping, as ping may not accurately reflect the physical channel conditions.
        
        :param src: Source node
        :param dst: Destination node
        :param count: Number of ping packets (kept for compatibility, not used if SNR is provided)
        :param snr_db: Signal-to-noise ratio in dB (if provided, calculates from SNR)
        :param distance_km: Distance in kilometers (used to calculate SNR if not provided)
        :param tx_power_dbm: Transmit power in dBm (used to calculate SNR if distance is provided)
        :param frequency_hz: Frequency in Hz (used to calculate SNR if distance is provided)
        :return: Packet loss percentage
        """
        # If SNR is provided or can be calculated, use theoretical calculation
        if snr_db is None and distance_km is not None:
            # Calculate received signal strength
            received_signal_dbm, _, _ = self.calculate_received_signal_strength(
                tx_power_dbm, frequency_hz, distance_km
            )
            # Calculate SNR
            noise_floor_dbm = -90.0
            snr_db = received_signal_dbm - noise_floor_dbm
        
        if snr_db is not None:
            # Calculate packet loss from SNR (more accurate for underwater acoustic)
            packet_loss = self.calculate_packet_loss_from_snr(snr_db)
            
            # Add distance-dependent baseline loss for underwater acoustic channels
            if distance_km is not None:
                distance_baseline_loss = 0.01 * (distance_km ** 1.5)
                distance_baseline_loss = min(5.0, distance_baseline_loss)
                packet_loss = packet_loss + distance_baseline_loss
                packet_loss = max(0.01, packet_loss)
            
            return packet_loss
        
        # Fallback: Try to measure using ping
        try:
            _, packet_loss, _ = self.measure_combined_ping_metrics(src, dst, count)
            return packet_loss
        except:
            if distance_km is not None:
                return min(50.0, 0.1 * distance_km)
            return 0.0

    def measure_jitter(self, src, dst, count=3):
        """
        OPTIMIZED: Simplified jitter measurement using combined function.
        """
        _, _, jitter = self.measure_combined_ping_metrics(src, dst, count)
        return jitter

    def measure_bandwidth_utilization(self, link_bw, measured_throughput):
        """
        Calculate bandwidth utilization.

        :param link_bw: Link bandwidth in Mbps
        :param measured_throughput: Measured throughput in Mbps
        :return: Bandwidth utilization in percentage
        """
        utilization = (measured_throughput / link_bw) * 100 if link_bw > 0 else 0
        # info("*** Bandwidth Utilization: {:.2f}%\n".format(utilization))
        return utilization

    def measure_controller_throughput(self, controller_host, duration=10):
        """
        Measure controller throughput by monitoring the number of flow setup messages.
        This is a placeholder function and should be implemented based on the controller's API or logs.

        :param controller_host: Controller node
        :param duration: Duration to monitor in seconds
        :return: Controller throughput (flows per second)
        """
        # info("*** Measuring controller throughput\n")
        # Example implementation for a Ryu controller
        # This requires Ryu to expose an API or log flow setups
        # Here, we'll simulate by counting log entries (this is a placeholder)

        # Start monitoring
        log_file = "/var/log/ryu/ryu-manager.log"  # Update based on actual log location
        start_time = time.time()
        initial_flows = 0
        # Read initial number of flow setup messages
        initial_output = controller_host.cmd("grep 'Flow added' {}".format(log_file))
        initial_flows = len(initial_output.strip().split('\n')) if initial_output.strip() else 0

        time.sleep(duration)

        # Read flow setup messages after duration
        final_output = controller_host.cmd("grep 'Flow added' {}".format(log_file))
        final_flows = len(final_output.strip().split('\n')) if final_output.strip() else 0

        flow_throughput = (final_flows - initial_flows) / duration
        # info("*** Controller Throughput: {:.2f} flows/sec\n".format(flow_throughput))
        return flow_throughput

    def extract_ESSID(self, _iwconfig):
        essid = ''

        # Extract ESSID
        essid_match = re.search(r'ESSID:"([^"]+)"', _iwconfig)
        if essid_match:
            essid = essid_match.group(1)
        return essid

    def measure_resource_utilization(self, node, duration=10):
        """
        Measure CPU and Memory utilization of a node over a period.

        :param node: Node to monitor
        :param duration: Duration in seconds
        :return: Tuple of (CPU usage %, Memory usage %)
        """
        # info("*** Measuring resource utilization on {}\n".format(node.name))
        cpu_usage = []
        mem_usage = []

        for _ in range(duration):
            cpu = node.cmd("top -bn1 | grep 'Cpu(s)' | awk '{print $2 + $4}'")
            mem = node.cmd("free | grep Mem | awk '{print $3/$2 * 100.0}'")
            try:
                cpu = float(cpu.strip())
                mem = float(mem.strip())
                cpu_usage.append(cpu)
                mem_usage.append(mem)
            except ValueError:
                pass
            time.sleep(1)

        avg_cpu = np.mean(cpu_usage) if cpu_usage else 0.0
        avg_mem = np.mean(mem_usage) if mem_usage else 0.0

        # info("*** Average CPU Usage on {}: {:.2f}%\n".format(node.name, avg_cpu))
        # info("*** Average Memory Usage on {}: {:.2f}%\n".format(node.name, avg_mem))
        return avg_cpu, avg_mem

    def measure_bitrate(self, station, _iwconfig):
        """Measure bitrate using iwconfig."""
        # info(f"\n*** Measuring Bitrate for {station.name}\n")

        match_br = re.search(r'Bit Rate[:=](\d+)', _iwconfig)
        bitrate = match_br.group(1) + 'Mbps' if match_br else 'N/A'
        return bitrate

    def collect_and_log_metrics(self, station, ap, dst, time, duration=2, distance_km=None):
        """
        OPTIMIZED: Reduced default duration from 10 to 2 seconds for faster execution.
        Combined ping operations for latency, packet loss, and jitter.
        
        :param station: Station node (AUV)
        :param ap: Access point node (ROV)
        :param dst: Destination node
        :param time: Current time step
        :param duration: Duration for measurements
        :param distance_km: Distance in kilometers (for theoretical throughput and packet loss calculation)
        """
        data_sub = {'time': [], 'node': [], 'ESSID': [], "position": [], 'Mode': [], 'Frequency': [], 'Access_Point': [],
                    'BitRate1': [], 'Tx-Power': [], 'Link_Quality': [],
                    'Signal_Level': [], 'Invalid_misc': [], 'Throughput': [],
                    'Latency': [], 'Packet_Loss': [], 'Bitrate2': [], 'Retransmissions': [], 'Jitter': []}

        """Aggregate and log metrics."""
        # info(f"\n*** Collecting Metrics for {station.name} ***\n")
        _iwconfig = station.cmd('iwconfig')
        
        # Extract signal level and frequency for theoretical throughput calculation
        iwconfig_values = self.extract_iwconfig_values(station, _iwconfig)
        signal_level_str = iwconfig_values.get('Signal_Level', '-100 dBm')
        frequency_str = iwconfig_values.get('Frequency', '2.4 GHz')
        
        # Parse signal level (e.g., "-36 dBm" -> -36.0)
        signal_level_dbm = -100.0  # Default
        try:
            if isinstance(signal_level_str, list) and signal_level_str:
                signal_level_str = signal_level_str[0]
            signal_level_dbm = float(str(signal_level_str).replace(' dBm', '').strip())
        except:
            pass
        
        # Get config values (use instance config if available, otherwise defaults)
        if self.acoustic_config:
            default_frequency_hz = self.acoustic_config.get('frequency_hz', 20000)
            default_tx_power_dbm = self.acoustic_config.get('tx_power_dbm', 180.0)
            default_noise_floor_dbm = self.acoustic_config.get('noise_floor_dbm', -90.0)
            default_bandwidth_hz = self.acoustic_config.get('bandwidth_hz', 2000)
        else:
            default_frequency_hz = 20000
            default_tx_power_dbm = 180.0
            default_noise_floor_dbm = -90.0
            default_bandwidth_hz = 2000
        
        # Parse frequency (e.g., "2.4 GHz" -> 2400000000 Hz, but for underwater use config value)
        frequency_hz = default_frequency_hz
        
        # Latency and jitter (combined ping metrics)
        latency, _, jitter = self.measure_combined_ping_metrics(station, dst, count=3)
        
        # Throughput (with theoretical calculation using TX power, frequency, distance, and packet loss)
        # Use TX power from config for underwater acoustic communication
        tx_power_dbm = default_tx_power_dbm
        
        # Calculate received signal and SNR first (needed for packet loss calculation)
        if distance_km is not None:
            received_signal_dbm, _, _ = self.calculate_received_signal_strength(
                tx_power_dbm, frequency_hz, distance_km
            )
            noise_floor_dbm = default_noise_floor_dbm
            snr_db = received_signal_dbm - noise_floor_dbm
        else:
            snr_db = None
        
        # Packet Loss (calculated from SNR for underwater acoustic communication)
        packet_loss = self.measure_packet_loss(
            station, dst, count=3, 
            snr_db=snr_db, distance_km=distance_km,
            tx_power_dbm=tx_power_dbm, frequency_hz=frequency_hz
        )
        
        # Throughput calculation (uses packet_loss)
        throughput, retransmissions = self.measure_throughput(
            ap, station, duration=duration, distance_km=distance_km,
            signal_level_dbm=None,  # Don't use iwconfig signal (it's fixed), calculate from TX power
            frequency_hz=frequency_hz,
            packet_loss_percent=packet_loss if isinstance(packet_loss, (int, float)) else None,
            tx_power_dbm=tx_power_dbm,
            bandwidth_hz=default_bandwidth_hz
        )
        
        # Bitrate (fast operation)
        bitrate = self.measure_bitrate(station, _iwconfig)

        # Log or process metrics as needed
        # info(f"\n*** Metrics for {station.name} ***\n")
        # info(f"Throughput:\n{throughput}\n")
        # info(f"Latency:\n{latency}\n")
        # info(f"Packet Loss:\n{packet_loss}\n")
        # info(f"Bitrate: {bitrate}\n")

        dict1 = {'Throughput': throughput, 'Latency': latency,
                 'Packet_Loss': packet_loss, 'Bitrate2': bitrate,
                 'Retransmissions': retransmissions, 'Jitter': jitter}
        dict2 = self.extract_iwconfig_values(station, _iwconfig)

        data_sub.update(dict1)
        data_sub.update(dict2)



        # Optionally, write to a file or a database
        # Save to Results/logs/{project_name}/ directory
        try:
            # Try to get logs directory from shared_result_paths
            parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if parent_dir not in sys.path:
                sys.path.insert(0, parent_dir)
            from shared_result_paths import get_logs_directory, fix_file_ownership
            logs_dir = get_logs_directory(file_path=__file__)
            log_file_path = os.path.join(logs_dir, f"{station.name}_metrics.log")
        except ImportError:
            # Fallback to current directory if shared_result_paths not available
            log_file_path = f"{station.name}_metrics.log"
            fix_file_ownership = lambda x: None  # No-op if not available
        
        with open(log_file_path, "a") as log_file:
            log_file.write(f"Throughput:\n{throughput}\n")
            log_file.write(f"Latency:\n{latency}\n")
            log_file.write(f"Packet Loss:\n{packet_loss}\n")
            log_file.write(f"Bitrate: {bitrate}\n\n")
        
        # Fix file ownership if running as root
        try:
            fix_file_ownership(log_file_path)
        except:
            pass

        return data_sub
        :param client: Client node
        :param duration: Duration for iperf3 (not used, kept for compatibility)
        :param distance_km: Distance in kilometers (required)
        :param signal_level_dbm: Signal level in dBm (optional, if not provided, calculates from TX power)
        :param frequency_hz: Frequency in Hz (default: 20000 for 20 KHz)
        :param packet_loss_percent: Packet loss percentage (0-100)
        :param bandwidth_hz: Bandwidth in Hz (optional, will estimate from frequency)
        :param tx_power_dbm: Transmit power in dBm (default: 180 dBm for underwater acoustic)
        :return: Throughput in Mbps (calculated from physical parameters)
        """
        # PRIMARY METHOD: Calculate theoretical throughput using Shannon-Hartley
        # Use TX power (180 dBm) to calculate received signal strength from path loss
        if distance_km is not None:
            # Calculate received signal strength from TX power and path loss
            received_signal_dbm, absorption_loss_db, spreading_loss_db = \
                self.calculate_received_signal_strength(
                    tx_power_dbm, frequency_hz, distance_km
                )
            
            # Calculate theoretical throughput using calculated received signal
            theoretical_throughput = self.calculate_theoretical_throughput(
                tx_power_dbm, frequency_hz, distance_km,
                packet_loss_percent if packet_loss_percent is not None else 0,
                bandwidth_hz=bandwidth_hz,
                signal_level_dbm=received_signal_dbm
            )
            
            # Calculate SNR and display information
            noise_floor_dbm = -90.0
            snr_db = received_signal_dbm - noise_floor_dbm
            estimated_bw = bandwidth_hz if bandwidth_hz else (2000 if frequency_hz == 20000 else frequency_hz * 0.1)
            total_path_loss_db = absorption_loss_db + spreading_loss_db
            
            print(f"  📊 Throughput Calculation (Shannon-Hartley):")
            print(f"     TX Power: {tx_power_dbm:.1f} dBm")
            print(f"     Bandwidth: {estimated_bw/1000:.2f} KHz")
            print(f"     Distance: {distance_km:.3f} km")
            print(f"     Path Loss: {total_path_loss_db:.1f} dB (absorption: {absorption_loss_db:.1f} dB, spreading: {spreading_loss_db:.1f} dB)")
            print(f"     Received Signal: {received_signal_dbm:.1f} dBm (calculated from TX power - path loss)")
            print(f"     Noise: {noise_floor_dbm:.1f} dBm")
            print(f"     SNR: {snr_db:.1f} dB")
            print(f"     Packet Loss: {packet_loss_percent if packet_loss_percent is not None else 0:.1f}%")
            print(f"     Result: {theoretical_throughput:.6f} Mbps ({theoretical_throughput*1000:.3f} kbps)")
            
            return theoretical_throughput, None
        
        # FALLBACK: If theoretical calculation not possible
        print("  ⚠️  Cannot calculate theoretical throughput (missing signal_level or distance)")
        print("     Returning 0.0 Mbps")
        return 0.0, None

    def measure_combined_ping_metrics(self, src, dst, count=3):
        """
        OPTIMIZED: Combined function to measure latency, packet loss, and jitter in a single ping operation.
        This reduces execution time significantly by avoiding multiple ping calls.

        :param src: Source node
        :param dst: Destination node  
        :param count: Number of ping packets (reduced from 5-10 to 3 for speed)
        :return: Tuple of (latency, packet_loss, jitter)
        """
        # Single ping operation with short interval for faster execution
        ping_result = src.cmd('ping -c {} -i 0.2 {}'.format(count, dst.IP()))

        # Parse latency (average)
        match = re.search(r'avg\/', ping_result)
        if match:
            stats = re.search(r'=\s*([\d\.]+)/([\d\.]+)/([\d\.]+)/([\d\.]+)\s*ms', ping_result)
            if stats:
                avg_latency = float(stats.group(1))
            else:
                avg_latency = 0.0
        else:
            avg_latency = 0.0

        # Parse packet loss
        loss_match = re.search(r'(\d+)% packet loss', ping_result)
        packet_loss = float(loss_match.group(1)) if loss_match else 100.0

        # Calculate jitter from individual ping times
        ping_times = re.findall(r'time=([\d\.]+) ms', ping_result)
        ping_times = [float(t) for t in ping_times]

        if len(ping_times) >= 2:
            diffs = [abs(ping_times[i] - ping_times[i - 1]) for i in range(1, len(ping_times))]
            jitter = np.mean(diffs)
        else:
            jitter = 0.0

        return avg_latency, packet_loss, jitter

    def measure_latency(self, src, dst, count=3):
        """
        OPTIMIZED: Simplified latency measurement using combined function.
        """
        latency, _, _ = self.measure_combined_ping_metrics(src, dst, count)
        return latency

    def measure_packet_loss(self, src, dst, count=10, snr_db=None, distance_km=None, 
                           tx_power_dbm=180.0, frequency_hz=20000):
        """
        Measure packet loss between src and dst.
        
        For underwater acoustic communication, packet loss is calculated from SNR
        rather than ping, as ping may not accurately reflect the physical channel conditions.
        
        :param src: Source node
        :param dst: Destination node
        :param count: Number of ping packets (kept for compatibility, not used if SNR is provided)
        :param snr_db: Signal-to-noise ratio in dB (if provided, calculates from SNR)
        :param distance_km: Distance in kilometers (used to calculate SNR if not provided)
        :param tx_power_dbm: Transmit power in dBm (used to calculate SNR if distance is provided)
        :param frequency_hz: Frequency in Hz (used to calculate SNR if distance is provided)
        :return: Packet loss percentage
        """
        # If SNR is provided or can be calculated, use theoretical calculation
        if snr_db is None and distance_km is not None:
            # Calculate received signal strength
            received_signal_dbm, _, _ = self.calculate_received_signal_strength(
                tx_power_dbm, frequency_hz, distance_km
            )
            # Calculate SNR
            noise_floor_dbm = -90.0
            snr_db = received_signal_dbm - noise_floor_dbm
        
        if snr_db is not None:
            # Calculate packet loss from SNR (more accurate for underwater acoustic)
            packet_loss = self.calculate_packet_loss_from_snr(snr_db)
            
            # Add distance-dependent baseline loss for underwater acoustic channels
            if distance_km is not None:
                distance_baseline_loss = 0.01 * (distance_km ** 1.5)
                distance_baseline_loss = min(5.0, distance_baseline_loss)
                packet_loss = packet_loss + distance_baseline_loss
                packet_loss = max(0.01, packet_loss)
            
            return packet_loss
        
        # Fallback: Try to measure using ping
        try:
            _, packet_loss, _ = self.measure_combined_ping_metrics(src, dst, count)
            return packet_loss
        except:
            if distance_km is not None:
                return min(50.0, 0.1 * distance_km)
            return 0.0

    def measure_jitter(self, src, dst, count=3):
        """
        OPTIMIZED: Simplified jitter measurement using combined function.
        """
        _, _, jitter = self.measure_combined_ping_metrics(src, dst, count)
        return jitter

    def measure_bandwidth_utilization(self, link_bw, measured_throughput):
        """
        Calculate bandwidth utilization.

        :param link_bw: Link bandwidth in Mbps
        :param measured_throughput: Measured throughput in Mbps
        :return: Bandwidth utilization in percentage
        """
        utilization = (measured_throughput / link_bw) * 100 if link_bw > 0 else 0
        # info("*** Bandwidth Utilization: {:.2f}%\n".format(utilization))
        return utilization

    def measure_controller_throughput(self, controller_host, duration=10):
        """
        Measure controller throughput by monitoring the number of flow setup messages.
        This is a placeholder function and should be implemented based on the controller's API or logs.

        :param controller_host: Controller node
        :param duration: Duration to monitor in seconds
        :return: Controller throughput (flows per second)
        """
        # info("*** Measuring controller throughput\n")
        # Example implementation for a Ryu controller
        # This requires Ryu to expose an API or log flow setups
        # Here, we'll simulate by counting log entries (this is a placeholder)

        # Start monitoring
        log_file = "/var/log/ryu/ryu-manager.log"  # Update based on actual log location
        start_time = time.time()
        initial_flows = 0
        # Read initial number of flow setup messages
        initial_output = controller_host.cmd("grep 'Flow added' {}".format(log_file))
        initial_flows = len(initial_output.strip().split('\n')) if initial_output.strip() else 0

        time.sleep(duration)

        # Read flow setup messages after duration
        final_output = controller_host.cmd("grep 'Flow added' {}".format(log_file))
        final_flows = len(final_output.strip().split('\n')) if final_output.strip() else 0

        flow_throughput = (final_flows - initial_flows) / duration
        # info("*** Controller Throughput: {:.2f} flows/sec\n".format(flow_throughput))
        return flow_throughput

    def extract_ESSID(self, _iwconfig):
        essid = ''

        # Extract ESSID
        essid_match = re.search(r'ESSID:"([^"]+)"', _iwconfig)
        if essid_match:
            essid = essid_match.group(1)
        return essid

    def measure_resource_utilization(self, node, duration=10):
        """
        Measure CPU and Memory utilization of a node over a period.

        :param node: Node to monitor
        :param duration: Duration in seconds
        :return: Tuple of (CPU usage %, Memory usage %)
        """
        # info("*** Measuring resource utilization on {}\n".format(node.name))
        cpu_usage = []
        mem_usage = []

        for _ in range(duration):
            cpu = node.cmd("top -bn1 | grep 'Cpu(s)' | awk '{print $2 + $4}'")
            mem = node.cmd("free | grep Mem | awk '{print $3/$2 * 100.0}'")
            try:
                cpu = float(cpu.strip())
                mem = float(mem.strip())
                cpu_usage.append(cpu)
                mem_usage.append(mem)
            except ValueError:
                pass
            time.sleep(1)

        avg_cpu = np.mean(cpu_usage) if cpu_usage else 0.0
        avg_mem = np.mean(mem_usage) if mem_usage else 0.0

        # info("*** Average CPU Usage on {}: {:.2f}%\n".format(node.name, avg_cpu))
        # info("*** Average Memory Usage on {}: {:.2f}%\n".format(node.name, avg_mem))
        return avg_cpu, avg_mem

    def measure_bitrate(self, station, _iwconfig):
        """Measure bitrate using iwconfig."""
        # info(f"\n*** Measuring Bitrate for {station.name}\n")

        match_br = re.search(r'Bit Rate[:=](\d+)', _iwconfig)
        bitrate = match_br.group(1) + 'Mbps' if match_br else 'N/A'
        return bitrate

    def collect_and_log_metrics(self, station, ap, dst, time, duration=2, distance_km=None):
        """
        OPTIMIZED: Reduced default duration from 10 to 2 seconds for faster execution.
        Combined ping operations for latency, packet loss, and jitter.
        
        :param station: Station node (AUV)
        :param ap: Access point node (ROV)
        :param dst: Destination node
        :param time: Current time step
        :param duration: Duration for measurements
        :param distance_km: Distance in kilometers (for theoretical throughput and packet loss calculation)
        """
        data_sub = {'time': [], 'node': [], 'ESSID': [], "position": [], 'Mode': [], 'Frequency': [], 'Access_Point': [],
                    'BitRate1': [], 'Tx-Power': [], 'Link_Quality': [],
                    'Signal_Level': [], 'Invalid_misc': [], 'Throughput': [],
                    'Latency': [], 'Packet_Loss': [], 'Bitrate2': [], 'Retransmissions': [], 'Jitter': []}

        """Aggregate and log metrics."""
        # info(f"\n*** Collecting Metrics for {station.name} ***\n")
        _iwconfig = station.cmd('iwconfig')
        
        # Extract signal level and frequency for theoretical throughput calculation
        iwconfig_values = self.extract_iwconfig_values(station, _iwconfig)
        signal_level_str = iwconfig_values.get('Signal_Level', '-100 dBm')
        frequency_str = iwconfig_values.get('Frequency', '2.4 GHz')
        
        # Parse signal level (e.g., "-36 dBm" -> -36.0)
        signal_level_dbm = -100.0  # Default
        try:
            if isinstance(signal_level_str, list) and signal_level_str:
                signal_level_str = signal_level_str[0]
            signal_level_dbm = float(str(signal_level_str).replace(' dBm', '').strip())
        except:
            pass
        
        # Get config values (use instance config if available, otherwise defaults)
        if self.acoustic_config:
            default_frequency_hz = self.acoustic_config.get('frequency_hz', 20000)
            default_tx_power_dbm = self.acoustic_config.get('tx_power_dbm', 180.0)
            default_noise_floor_dbm = self.acoustic_config.get('noise_floor_dbm', -90.0)
            default_bandwidth_hz = self.acoustic_config.get('bandwidth_hz', 2000)
        else:
            default_frequency_hz = 20000
            default_tx_power_dbm = 180.0
            default_noise_floor_dbm = -90.0
            default_bandwidth_hz = 2000
        
        # Parse frequency (e.g., "2.4 GHz" -> 2400000000 Hz, but for underwater use config value)
        frequency_hz = default_frequency_hz
        
        # Latency and jitter (combined ping metrics)
        latency, _, jitter = self.measure_combined_ping_metrics(station, dst, count=3)
        
        # Throughput (with theoretical calculation using TX power, frequency, distance, and packet loss)
        # Use TX power from config for underwater acoustic communication
        tx_power_dbm = default_tx_power_dbm
        
        # Calculate received signal and SNR first (needed for packet loss calculation)
        if distance_km is not None:
            received_signal_dbm, _, _ = self.calculate_received_signal_strength(
                tx_power_dbm, frequency_hz, distance_km
            )
            noise_floor_dbm = default_noise_floor_dbm
            snr_db = received_signal_dbm - noise_floor_dbm
        else:
            snr_db = None
        
        # Packet Loss (calculated from SNR for underwater acoustic communication)
        packet_loss = self.measure_packet_loss(
            station, dst, count=3, 
            snr_db=snr_db, distance_km=distance_km,
            tx_power_dbm=tx_power_dbm, frequency_hz=frequency_hz
        )
        
        # Throughput calculation (uses packet_loss)
        throughput, retransmissions = self.measure_throughput(
            ap, station, duration=duration, distance_km=distance_km,
            signal_level_dbm=None,  # Don't use iwconfig signal (it's fixed), calculate from TX power
            frequency_hz=frequency_hz,
            packet_loss_percent=packet_loss if isinstance(packet_loss, (int, float)) else None,
            tx_power_dbm=tx_power_dbm,
            bandwidth_hz=default_bandwidth_hz
        )
        
        # Bitrate (fast operation)
        bitrate = self.measure_bitrate(station, _iwconfig)

        # Log or process metrics as needed
        # info(f"\n*** Metrics for {station.name} ***\n")
        # info(f"Throughput:\n{throughput}\n")
        # info(f"Latency:\n{latency}\n")
        # info(f"Packet Loss:\n{packet_loss}\n")
        # info(f"Bitrate: {bitrate}\n")

        dict1 = {'Throughput': throughput, 'Latency': latency,
                 'Packet_Loss': packet_loss, 'Bitrate2': bitrate,
                 'Retransmissions': retransmissions, 'Jitter': jitter}
        dict2 = self.extract_iwconfig_values(station, _iwconfig)

        data_sub.update(dict1)
        data_sub.update(dict2)



        # Optionally, write to a file or a database
        # Save to Results/logs/{project_name}/ directory
        try:
            # Try to get logs directory from shared_result_paths
            parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if parent_dir not in sys.path:
                sys.path.insert(0, parent_dir)
            from shared_result_paths import get_logs_directory, fix_file_ownership
            logs_dir = get_logs_directory(file_path=__file__)
            log_file_path = os.path.join(logs_dir, f"{station.name}_metrics.log")
        except ImportError:
            # Fallback to current directory if shared_result_paths not available
            log_file_path = f"{station.name}_metrics.log"
            fix_file_ownership = lambda x: None  # No-op if not available
        
        with open(log_file_path, "a") as log_file:
            log_file.write(f"Throughput:\n{throughput}\n")
            log_file.write(f"Latency:\n{latency}\n")
            log_file.write(f"Packet Loss:\n{packet_loss}\n")
            log_file.write(f"Bitrate: {bitrate}\n\n")
        
        # Fix file ownership if running as root
        try:
            fix_file_ownership(log_file_path)
        except:
            pass
