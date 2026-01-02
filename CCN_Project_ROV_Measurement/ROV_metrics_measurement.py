"""
ROV-Side Metrics Measurement Module

This module implements network metrics measurement at the ROV (base station) side,
complementing the AUV-side measurements for a comprehensive view of link quality.

Author: Prototype Implementation
Date: 2024
"""

import re
import time
import os
import sys
import subprocess
import math
import numpy as np

from mininet.node import Controller, RemoteController
from mininet.link import TCLink
from mininet.log import setLogLevel, info
from mn_wifi.net import Mininet_wifi


class ROVMetricsMeasurement:
    """
    Measure network metrics at ROV (base station) side
    
    This class complements AUV-side measurements by providing:
    - Actual received throughput (measured at ROV)
    - Packet loss (counted at ROV)
    - BER (detected at ROV)
    - Signal strength (received from AUV at ROV)
    - One-way latency (AUV→ROV)
    """
    
    def __init__(self):
        """Initialize ROV metrics measurement"""
        self.measurement_history = {}  # Store measurement history per AUV
    
    def extract_iwconfig_values_rov(self, rov, _iwconfig):
        """
        Extract wireless interface values from ROV's iwconfig output
        
        :param rov: ROV access point node
        :param _iwconfig: iwconfig command output
        :return: Dictionary of extracted values
        """
        data = {}
        
        # Extract ESSID
        essid_match = re.search(r'ESSID:"([^"]+)"', _iwconfig)
        if essid_match:
            data['ESSID'] = essid_match.group(1)
        
        # Extract Signal Level (received from AUV)
        signal_level_match = re.search(r'Signal level=(-?[\d]+ dBm)', _iwconfig)
        if signal_level_match:
            data['Signal_Level_ROV'] = signal_level_match.group(1)
        
        # Extract Link Quality
        link_quality_match = re.search(r'Link Quality=([\d/]+)', _iwconfig)
        if link_quality_match:
            data['Link_Quality_ROV'] = link_quality_match.group(1)
        
        # Extract Bit Rate
        bitrate_match = re.search(r'Bit Rate:([\d\.]+ Mb/s)', _iwconfig)
        if bitrate_match:
            data['Bit_Rate_ROV'] = bitrate_match.group(1)
        
        return data
    
    def measure_received_throughput(self, rov, auv, duration=2):
        """
        Measure actual data rate received by ROV from AUV
        
        This measures the actual throughput at the ROV (base station) side,
        which is more accurate than theoretical calculations.
        
        :param rov: ROV access point node
        :param auv: AUV station node
        :param duration: Duration for measurement in seconds
        :return: Throughput in Mbps (actual received data rate)
        """
        try:
            # Method 1: Monitor network interface statistics
            # Get initial byte count
            initial_stats = rov.cmd('cat /proc/net/dev | grep {}'.format(rov.name))
            
            # Wait for duration
            time.sleep(duration)
            
            # Get final byte count
            final_stats = rov.cmd('cat /proc/net/dev | grep {}'.format(rov.name))
            
            # Parse byte counts (simplified - would need proper parsing)
            # For prototype, use iperf3 server on ROV
            info(f"  📡 ROV-Side Throughput Measurement:")
            info(f"     Starting iperf3 server on ROV {rov.name}...")
            
            # Use unique port per ROV to avoid conflicts
            # rov_ap1 -> 5001, rov_ap2 -> 5002, rov_ap3 -> 5003, rov_ap4 -> 5004
            try:
                rov_num = int(rov.name[-1])  # Extract number from 'rov_ap1', 'rov_ap2', etc.
                port = 5000 + rov_num
            except:
                port = 5001  # Fallback
            
            # Kill any existing iperf3 servers on this port
            rov.cmd(f'pkill -9 -f "iperf3.*-p {port}" 2>/dev/null')
            time.sleep(0.5)
            
            # Start iperf3 server on ROV (background) with unique port
            info(f"     Starting iperf3 server on port {port}...")
            rov.cmd(f'iperf3 -s -p {port} > /tmp/iperf3_{rov.name}.log 2>&1 &')
            time.sleep(2.5)  # Increased wait time for server to start properly
            
            # Verify server is running
            server_check = rov.cmd(f'pgrep -f "iperf3.*-s.*-p {port}"')
            if not server_check.strip():
                info(f"     ⚠️  iperf3 server failed to start")
                return 0.0
            
            # Run iperf3 client on AUV to send data to ROV (with timeout)
            info(f"     Running iperf3 client on AUV {auv.name}...")
            iperf_result = auv.cmd(f'timeout {duration+3} iperf3 -c {rov.IP()} -p {port} -t {duration} -f m 2>&1')
            
            # Parse throughput from iperf3 output (multiple patterns)
            throughput_mbps = 0.0
            
            # Pattern 1: Standard iperf3 output
            throughput_match = re.search(r'(\d+\.\d+)\s+Mbits/sec', iperf_result)
            if throughput_match:
                throughput_mbps = float(throughput_match.group(1))
            else:
                # Pattern 2: Alternative format
                throughput_match = re.search(r'(\d+)\s+Mbits/sec', iperf_result)
                if throughput_match:
                    throughput_mbps = float(throughput_match.group(1))
            
            if throughput_mbps > 0:
                info(f"     ✅ Measured Throughput: {throughput_mbps:.3f} Mbps")
                return throughput_mbps
            
            # Check for specific error messages
            if 'Connection refused' in iperf_result:
                info(f"     ⚠️  iperf3 connection refused (server not ready or wrong port)")
            elif 'No route' in iperf_result or 'Network is unreachable' in iperf_result:
                info(f"     ⚠️  No route to ROV (connection issue)")
            elif 'timeout' in iperf_result.lower():
                info(f"     ⚠️  iperf3 timeout (connection too slow)")
            else:
                info(f"     ⚠️  iperf3 failed (check logs for details)")
            
            # Clean up server
            rov.cmd(f'pkill -9 -f "iperf3.*-s.*-p {port}" 2>/dev/null')
            
            return 0.0
            
        except Exception as e:
            info(f"     ❌ Error measuring throughput: {e}")
            return 0.0
    
    def count_lost_packets(self, rov, auv, packet_count=10):
        """
        Count packets lost (not received) by ROV from AUV
        
        Uses sequence numbers or ping to detect lost packets.
        
        :param rov: ROV access point node
        :param auv: AUV station node
        :param packet_count: Number of packets to send
        :return: Packet loss percentage (0-100)
        """
        try:
            info(f"  📦 ROV-Side Packet Loss Measurement:")
            
            # Method 1: Try to get packet loss from iperf3 if available
            # (More accurate than ping for actual data packets)
            try:
                # Check if iperf3 log exists and parse packet loss
                iperf_log = rov.cmd(f'cat /tmp/iperf3_{rov.name}.log 2>/dev/null | tail -20')
                if 'packet loss' in iperf_log.lower():
                    loss_match = re.search(r'(\d+\.?\d*)% packet loss', iperf_log, re.IGNORECASE)
                    if loss_match:
                        packet_loss = float(loss_match.group(1))
                        info(f"     ✅ Packet Loss (from iperf3): {packet_loss:.1f}%")
                        return packet_loss
            except:
                pass
            
            # Method 2: Use ping as fallback (less accurate but available)
            # Note: Ping uses ICMP, not actual data packets, so may not reflect real packet loss
            info(f"     Using ping for packet loss estimation (less accurate)...")
            ping_result = rov.cmd(f'ping -c {packet_count} -i 0.2 -W 1 {auv.IP()} 2>&1')
            
            # Parse packet loss
            loss_match = re.search(r'(\d+)% packet loss', ping_result)
            if loss_match:
                packet_loss = float(loss_match.group(1))
                info(f"     ⚠️  Packet Loss (from ping, may not reflect data packets): {packet_loss:.1f}%")
                return packet_loss
            
            # Method 3: Check interface statistics for dropped packets
            try:
                # Get RX dropped packets from interface
                if_stats = rov.cmd(f'cat /proc/net/dev | grep -E "wlan|eth" | head -1')
                if 'drop' in if_stats.lower():
                    # Parse dropped packets (simplified - would need proper parsing)
                    info(f"     ⚠️  Could not parse interface stats, using ping fallback")
            except:
                pass
            
            # If all methods fail, don't assume 100% - return a warning value
            info(f"     ⚠️  Could not measure packet loss reliably")
            return 50.0  # Return 50% as "unknown" rather than 100% (which implies complete failure)
            
        except Exception as e:
            info(f"     ❌ Error measuring packet loss: {e}")
            return 100.0
    
    def detect_bit_errors(self, rov, auv, duration=2):
        """
        Detect bit errors in packets received by ROV from AUV
        
        Uses CRC/checksum errors or frame errors to calculate BER.
        
        :param rov: ROV access point node
        :param auv: AUV station node
        :param duration: Duration for measurement
        :return: Bit Error Rate (BER) as decimal (0.0 to 1.0)
        """
        try:
            info(f"  🔍 ROV-Side BER Detection:")
            
            # Method: Check interface error statistics
            # Get error counters from ROV interface
            error_stats = rov.cmd('cat /proc/net/dev | grep {}'.format(rov.name))
            
            # Parse errors (simplified - would need proper parsing)
            # In real implementation, would track:
            # - CRC errors
            # - Frame errors
            # - Total bits received
            
            # For prototype, estimate BER from packet loss
            # (In real system, would use actual error counters)
            packet_loss = self.count_lost_packets(rov, auv, packet_count=5)
            
            # Estimate BER from packet loss (simplified relationship)
            # BER ≈ packet_loss / 100 for small values
            ber = min(1.0, packet_loss / 100.0)
            
            info(f"     ✅ Estimated BER: {ber:.6f} (from packet loss)")
            return ber
            
        except Exception as e:
            info(f"     ❌ Error detecting BER: {e}")
            return 1.0  # Worst case
    
    def measure_one_way_latency(self, rov, auv, packet_count=5):
        """
        Measure one-way latency (AUV→ROV)
        
        Note: Requires synchronized clocks or timestamps in packets.
        For prototype, uses ping which gives RTT, then estimates one-way.
        
        :param rov: ROV access point node
        :param auv: AUV station node
        :param packet_count: Number of packets to measure
        :return: One-way latency in milliseconds
        """
        try:
            info(f"  ⏱️  ROV-Side One-Way Latency Measurement:")
            
            # Method: ROV pings AUV (gives RTT, estimate one-way as RTT/2)
            # In real implementation, would use synchronized clocks or timestamps
            ping_result = rov.cmd(f'ping -c {packet_count} -i 0.2 {auv.IP()}')
            
            # Parse average latency
            match = re.search(r'avg\/', ping_result)
            if match:
                stats = re.search(r'=\s*([\d\.]+)/([\d\.]+)/([\d\.]+)/([\d\.]+)\s*ms', ping_result)
                if stats:
                    rtt_avg = float(stats.group(1))
                    one_way = rtt_avg / 2.0  # Estimate one-way as half of RTT
                    info(f"     ✅ One-Way Latency (estimated): {one_way:.2f} ms")
                    return one_way
            
            info(f"     ⚠️  Could not measure latency")
            return 0.0
            
        except Exception as e:
            info(f"     ❌ Error measuring latency: {e}")
            return 0.0
    
    def collect_metrics_at_rov(self, rov, auv, time_step, duration=2, distance_km=None):
        """
        Collect all metrics at ROV (base station) side
        
        This is the main method that collects all ROV-side metrics.
        
        :param rov: ROV access point node
        :param auv: AUV station node
        :param time_step: Current time step
        :param duration: Duration for measurements
        :param distance_km: Distance in kilometers (for reference)
        :return: Dictionary of ROV-side metrics
        """
        info(f"\n📊 Collecting ROV-Side Metrics:")
        info(f"   ROV: {rov.name}, AUV: {auv.name}, Time: {time_step}")
        
        metrics = {
            'time': time_step,
            'rov_name': rov.name,
            'auv_name': auv.name,
            'distance_km': distance_km
        }
        
        # 1. Signal Strength (ROV receives from AUV)
        try:
            rov_iwconfig = rov.cmd('iwconfig')
            iwconfig_values = self.extract_iwconfig_values_rov(rov, rov_iwconfig)
            metrics.update(iwconfig_values)
        except Exception as e:
            info(f"   ⚠️  Error reading iwconfig: {e}")
        
        # 2. Throughput (ROV measures received data rate)
        throughput = self.measure_received_throughput(rov, auv, duration)
        metrics['Throughput_ROV'] = throughput  # Mbps
        
        # 3. Packet Loss (ROV counts lost packets)
        packet_loss = self.count_lost_packets(rov, auv, packet_count=5)
        metrics['Packet_Loss_ROV'] = packet_loss  # Percentage
        
        # 4. BER (ROV detects bit errors)
        ber = self.detect_bit_errors(rov, auv, duration)
        metrics['BER_ROV'] = ber  # Decimal (0.0 to 1.0)
        
        # 5. One-way Latency (ROV measures packet arrival time)
        latency_one_way = self.measure_one_way_latency(rov, auv, packet_count=5)
        metrics['Latency_OneWay_ROV'] = latency_one_way  # Milliseconds
        
        info(f"   ✅ ROV-Side Metrics Collected:")
        info(f"      Throughput: {throughput:.3f} Mbps")
        info(f"      Packet Loss: {packet_loss:.1f}%")
        info(f"      BER: {ber:.6f}")
        info(f"      One-Way Latency: {latency_one_way:.2f} ms")
        
        return metrics
    
    def combine_with_auv_metrics(self, rov_metrics, auv_metrics):
        """
        Combine ROV-side and AUV-side metrics for comprehensive view
        
        :param rov_metrics: Metrics measured at ROV
        :param auv_metrics: Metrics measured at AUV
        :return: Combined metrics dictionary
        """
        combined = {}
        
        # AUV-side metrics (client perspective)
        combined.update({
            'Signal_Level_AUV': auv_metrics.get('Signal_Level', 'N/A'),
            'Latency_RTT_AUV': auv_metrics.get('Latency', 0.0),
            'Jitter_AUV': auv_metrics.get('Jitter', 0.0),
            'Throughput_Theoretical': auv_metrics.get('Throughput', 0.0),
        })
        
        # ROV-side metrics (base station perspective)
        combined.update({
            'Signal_Level_ROV': rov_metrics.get('Signal_Level_ROV', 'N/A'),
            'Throughput_Actual_ROV': rov_metrics.get('Throughput_ROV', 0.0),
            'Packet_Loss_ROV': rov_metrics.get('Packet_Loss_ROV', 0.0),
            'BER_ROV': rov_metrics.get('BER_ROV', 0.0),
            'Latency_OneWay_ROV': rov_metrics.get('Latency_OneWay_ROV', 0.0),
        })
        
        # Comparison and validation
        theoretical_throughput = auv_metrics.get('Throughput', 0.0)
        actual_throughput = rov_metrics.get('Throughput_ROV', 0.0)
        
        if theoretical_throughput > 0 and actual_throughput > 0:
            efficiency = (actual_throughput / theoretical_throughput) * 100
            combined['Throughput_Efficiency'] = efficiency
            info(f"  📈 Throughput Efficiency: {efficiency:.1f}% (Actual/Theoretical)")
        
        return combined



This module implements network metrics measurement at the ROV (base station) side,
complementing the AUV-side measurements for a comprehensive view of link quality.

Author: Prototype Implementation
Date: 2024
"""

import re
import time
import os
import sys
import subprocess
import math
import numpy as np

from mininet.node import Controller, RemoteController
from mininet.link import TCLink
from mininet.log import setLogLevel, info
from mn_wifi.net import Mininet_wifi


class ROVMetricsMeasurement:
    """
    Measure network metrics at ROV (base station) side
    
    This class complements AUV-side measurements by providing:
    - Actual received throughput (measured at ROV)
    - Packet loss (counted at ROV)
    - BER (detected at ROV)
    - Signal strength (received from AUV at ROV)
    - One-way latency (AUV→ROV)
    """
    
    def __init__(self):
        """Initialize ROV metrics measurement"""
        self.measurement_history = {}  # Store measurement history per AUV
    
    def extract_iwconfig_values_rov(self, rov, _iwconfig):
        """
        Extract wireless interface values from ROV's iwconfig output
        
        :param rov: ROV access point node
        :param _iwconfig: iwconfig command output
        :return: Dictionary of extracted values
        """
        data = {}
        
        # Extract ESSID
        essid_match = re.search(r'ESSID:"([^"]+)"', _iwconfig)
        if essid_match:
            data['ESSID'] = essid_match.group(1)
        
        # Extract Signal Level (received from AUV)
        signal_level_match = re.search(r'Signal level=(-?[\d]+ dBm)', _iwconfig)
        if signal_level_match:
            data['Signal_Level_ROV'] = signal_level_match.group(1)
        
        # Extract Link Quality
        link_quality_match = re.search(r'Link Quality=([\d/]+)', _iwconfig)
        if link_quality_match:
            data['Link_Quality_ROV'] = link_quality_match.group(1)
        
        # Extract Bit Rate
        bitrate_match = re.search(r'Bit Rate:([\d\.]+ Mb/s)', _iwconfig)
        if bitrate_match:
            data['Bit_Rate_ROV'] = bitrate_match.group(1)
        
        return data
    
    def measure_received_throughput(self, rov, auv, duration=2):
        """
        Measure actual data rate received by ROV from AUV
        
        This measures the actual throughput at the ROV (base station) side,
        which is more accurate than theoretical calculations.
        
        :param rov: ROV access point node
        :param auv: AUV station node
        :param duration: Duration for measurement in seconds
        :return: Throughput in Mbps (actual received data rate)
        """
        try:
            # Method 1: Monitor network interface statistics
            # Get initial byte count
            initial_stats = rov.cmd('cat /proc/net/dev | grep {}'.format(rov.name))
            
            # Wait for duration
            time.sleep(duration)
            
            # Get final byte count
            final_stats = rov.cmd('cat /proc/net/dev | grep {}'.format(rov.name))
            
            # Parse byte counts (simplified - would need proper parsing)
            # For prototype, use iperf3 server on ROV
            info(f"  📡 ROV-Side Throughput Measurement:")
            info(f"     Starting iperf3 server on ROV {rov.name}...")
            
            # Use unique port per ROV to avoid conflicts
            # rov_ap1 -> 5001, rov_ap2 -> 5002, rov_ap3 -> 5003, rov_ap4 -> 5004
            try:
                rov_num = int(rov.name[-1])  # Extract number from 'rov_ap1', 'rov_ap2', etc.
                port = 5000 + rov_num
            except:
                port = 5001  # Fallback
            
            # Kill any existing iperf3 servers on this port
            rov.cmd(f'pkill -9 -f "iperf3.*-p {port}" 2>/dev/null')
            time.sleep(0.5)
            
            # Start iperf3 server on ROV (background) with unique port
            info(f"     Starting iperf3 server on port {port}...")
            rov.cmd(f'iperf3 -s -p {port} > /tmp/iperf3_{rov.name}.log 2>&1 &')
            time.sleep(2.5)  # Increased wait time for server to start properly
            
            # Verify server is running
            server_check = rov.cmd(f'pgrep -f "iperf3.*-s.*-p {port}"')
            if not server_check.strip():
                info(f"     ⚠️  iperf3 server failed to start")
                return 0.0
            
            # Run iperf3 client on AUV to send data to ROV (with timeout)
            info(f"     Running iperf3 client on AUV {auv.name}...")
            iperf_result = auv.cmd(f'timeout {duration+3} iperf3 -c {rov.IP()} -p {port} -t {duration} -f m 2>&1')
            
            # Parse throughput from iperf3 output (multiple patterns)
            throughput_mbps = 0.0
            
            # Pattern 1: Standard iperf3 output
            throughput_match = re.search(r'(\d+\.\d+)\s+Mbits/sec', iperf_result)
            if throughput_match:
                throughput_mbps = float(throughput_match.group(1))
            else:
                # Pattern 2: Alternative format
                throughput_match = re.search(r'(\d+)\s+Mbits/sec', iperf_result)
                if throughput_match:
                    throughput_mbps = float(throughput_match.group(1))
            
            if throughput_mbps > 0:
                info(f"     ✅ Measured Throughput: {throughput_mbps:.3f} Mbps")
                return throughput_mbps
            
            # Check for specific error messages
            if 'Connection refused' in iperf_result:
                info(f"     ⚠️  iperf3 connection refused (server not ready or wrong port)")
            elif 'No route' in iperf_result or 'Network is unreachable' in iperf_result:
                info(f"     ⚠️  No route to ROV (connection issue)")
            elif 'timeout' in iperf_result.lower():
                info(f"     ⚠️  iperf3 timeout (connection too slow)")
            else:
                info(f"     ⚠️  iperf3 failed (check logs for details)")
            
            # Clean up server
            rov.cmd(f'pkill -9 -f "iperf3.*-s.*-p {port}" 2>/dev/null')
            
            return 0.0
            
        except Exception as e:
            info(f"     ❌ Error measuring throughput: {e}")
            return 0.0
    
    def count_lost_packets(self, rov, auv, packet_count=10):
        """
        Count packets lost (not received) by ROV from AUV
        
        Uses sequence numbers or ping to detect lost packets.
        
        :param rov: ROV access point node
        :param auv: AUV station node
        :param packet_count: Number of packets to send
        :return: Packet loss percentage (0-100)
        """
        try:
            info(f"  📦 ROV-Side Packet Loss Measurement:")
            
            # Method 1: Try to get packet loss from iperf3 if available
            # (More accurate than ping for actual data packets)
            try:
                # Check if iperf3 log exists and parse packet loss
                iperf_log = rov.cmd(f'cat /tmp/iperf3_{rov.name}.log 2>/dev/null | tail -20')
                if 'packet loss' in iperf_log.lower():
                    loss_match = re.search(r'(\d+\.?\d*)% packet loss', iperf_log, re.IGNORECASE)
                    if loss_match:
                        packet_loss = float(loss_match.group(1))
                        info(f"     ✅ Packet Loss (from iperf3): {packet_loss:.1f}%")
                        return packet_loss
            except:
                pass
            
            # Method 2: Use ping as fallback (less accurate but available)
            # Note: Ping uses ICMP, not actual data packets, so may not reflect real packet loss
            info(f"     Using ping for packet loss estimation (less accurate)...")
            ping_result = rov.cmd(f'ping -c {packet_count} -i 0.2 -W 1 {auv.IP()} 2>&1')
            
            # Parse packet loss
            loss_match = re.search(r'(\d+)% packet loss', ping_result)
            if loss_match:
                packet_loss = float(loss_match.group(1))
                info(f"     ⚠️  Packet Loss (from ping, may not reflect data packets): {packet_loss:.1f}%")
                return packet_loss
            
            # Method 3: Check interface statistics for dropped packets
            try:
                # Get RX dropped packets from interface
                if_stats = rov.cmd(f'cat /proc/net/dev | grep -E "wlan|eth" | head -1')
                if 'drop' in if_stats.lower():
                    # Parse dropped packets (simplified - would need proper parsing)
                    info(f"     ⚠️  Could not parse interface stats, using ping fallback")
            except:
                pass
            
            # If all methods fail, don't assume 100% - return a warning value
            info(f"     ⚠️  Could not measure packet loss reliably")
            return 50.0  # Return 50% as "unknown" rather than 100% (which implies complete failure)
            
        except Exception as e:
            info(f"     ❌ Error measuring packet loss: {e}")
            return 100.0
    
    def detect_bit_errors(self, rov, auv, duration=2):
        """
        Detect bit errors in packets received by ROV from AUV
        
        Uses CRC/checksum errors or frame errors to calculate BER.
        
        :param rov: ROV access point node
        :param auv: AUV station node
        :param duration: Duration for measurement
        :return: Bit Error Rate (BER) as decimal (0.0 to 1.0)
        """
        try:
            info(f"  🔍 ROV-Side BER Detection:")
            
            # Method: Check interface error statistics
            # Get error counters from ROV interface
            error_stats = rov.cmd('cat /proc/net/dev | grep {}'.format(rov.name))
            
            # Parse errors (simplified - would need proper parsing)
            # In real implementation, would track:
            # - CRC errors
            # - Frame errors
            # - Total bits received
            
            # For prototype, estimate BER from packet loss
            # (In real system, would use actual error counters)
            packet_loss = self.count_lost_packets(rov, auv, packet_count=5)
            
            # Estimate BER from packet loss (simplified relationship)
            # BER ≈ packet_loss / 100 for small values
            ber = min(1.0, packet_loss / 100.0)
            
            info(f"     ✅ Estimated BER: {ber:.6f} (from packet loss)")
            return ber
            
        except Exception as e:
            info(f"     ❌ Error detecting BER: {e}")
            return 1.0  # Worst case
    
    def measure_one_way_latency(self, rov, auv, packet_count=5):
        """
        Measure one-way latency (AUV→ROV)
        
        Note: Requires synchronized clocks or timestamps in packets.
        For prototype, uses ping which gives RTT, then estimates one-way.
        
        :param rov: ROV access point node
        :param auv: AUV station node
        :param packet_count: Number of packets to measure
        :return: One-way latency in milliseconds
        """
        try:
            info(f"  ⏱️  ROV-Side One-Way Latency Measurement:")
            
            # Method: ROV pings AUV (gives RTT, estimate one-way as RTT/2)
            # In real implementation, would use synchronized clocks or timestamps
            ping_result = rov.cmd(f'ping -c {packet_count} -i 0.2 {auv.IP()}')
            
            # Parse average latency
            match = re.search(r'avg\/', ping_result)
            if match:
                stats = re.search(r'=\s*([\d\.]+)/([\d\.]+)/([\d\.]+)/([\d\.]+)\s*ms', ping_result)
                if stats:
                    rtt_avg = float(stats.group(1))
                    one_way = rtt_avg / 2.0  # Estimate one-way as half of RTT
                    info(f"     ✅ One-Way Latency (estimated): {one_way:.2f} ms")
                    return one_way
            
            info(f"     ⚠️  Could not measure latency")
            return 0.0
            
        except Exception as e:
            info(f"     ❌ Error measuring latency: {e}")
            return 0.0
    
    def collect_metrics_at_rov(self, rov, auv, time_step, duration=2, distance_km=None):
        """
        Collect all metrics at ROV (base station) side
        
        This is the main method that collects all ROV-side metrics.
        
        :param rov: ROV access point node
        :param auv: AUV station node
        :param time_step: Current time step
        :param duration: Duration for measurements
        :param distance_km: Distance in kilometers (for reference)
        :return: Dictionary of ROV-side metrics
        """
        info(f"\n📊 Collecting ROV-Side Metrics:")
        info(f"   ROV: {rov.name}, AUV: {auv.name}, Time: {time_step}")
        
        metrics = {
            'time': time_step,
            'rov_name': rov.name,
            'auv_name': auv.name,
            'distance_km': distance_km
        }
        
        # 1. Signal Strength (ROV receives from AUV)
        try:
            rov_iwconfig = rov.cmd('iwconfig')
            iwconfig_values = self.extract_iwconfig_values_rov(rov, rov_iwconfig)
            metrics.update(iwconfig_values)
        except Exception as e:
            info(f"   ⚠️  Error reading iwconfig: {e}")
        
        # 2. Throughput (ROV measures received data rate)
        throughput = self.measure_received_throughput(rov, auv, duration)
        metrics['Throughput_ROV'] = throughput  # Mbps
        
        # 3. Packet Loss (ROV counts lost packets)
        packet_loss = self.count_lost_packets(rov, auv, packet_count=5)
        metrics['Packet_Loss_ROV'] = packet_loss  # Percentage
        
        # 4. BER (ROV detects bit errors)
        ber = self.detect_bit_errors(rov, auv, duration)
        metrics['BER_ROV'] = ber  # Decimal (0.0 to 1.0)
        
        # 5. One-way Latency (ROV measures packet arrival time)
        latency_one_way = self.measure_one_way_latency(rov, auv, packet_count=5)
        metrics['Latency_OneWay_ROV'] = latency_one_way  # Milliseconds
        
        info(f"   ✅ ROV-Side Metrics Collected:")
        info(f"      Throughput: {throughput:.3f} Mbps")
        info(f"      Packet Loss: {packet_loss:.1f}%")
        info(f"      BER: {ber:.6f}")
        info(f"      One-Way Latency: {latency_one_way:.2f} ms")
        
        return metrics
    
    def combine_with_auv_metrics(self, rov_metrics, auv_metrics):
        """
        Combine ROV-side and AUV-side metrics for comprehensive view
        
        :param rov_metrics: Metrics measured at ROV
        :param auv_metrics: Metrics measured at AUV
        :return: Combined metrics dictionary
        """
        combined = {}
        
        # AUV-side metrics (client perspective)
        combined.update({
            'Signal_Level_AUV': auv_metrics.get('Signal_Level', 'N/A'),
            'Latency_RTT_AUV': auv_metrics.get('Latency', 0.0),
            'Jitter_AUV': auv_metrics.get('Jitter', 0.0),
            'Throughput_Theoretical': auv_metrics.get('Throughput', 0.0),
        })
        
        # ROV-side metrics (base station perspective)
        combined.update({
            'Signal_Level_ROV': rov_metrics.get('Signal_Level_ROV', 'N/A'),
            'Throughput_Actual_ROV': rov_metrics.get('Throughput_ROV', 0.0),
            'Packet_Loss_ROV': rov_metrics.get('Packet_Loss_ROV', 0.0),
            'BER_ROV': rov_metrics.get('BER_ROV', 0.0),
            'Latency_OneWay_ROV': rov_metrics.get('Latency_OneWay_ROV', 0.0),
        })
        
        # Comparison and validation
        theoretical_throughput = auv_metrics.get('Throughput', 0.0)
        actual_throughput = rov_metrics.get('Throughput_ROV', 0.0)
        
        if theoretical_throughput > 0 and actual_throughput > 0:
            efficiency = (actual_throughput / theoretical_throughput) * 100
            combined['Throughput_Efficiency'] = efficiency
            info(f"  📈 Throughput Efficiency: {efficiency:.1f}% (Actual/Theoretical)")
        
        return combined
