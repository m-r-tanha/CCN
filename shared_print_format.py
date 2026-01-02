#!/usr/bin/env python3
"""
Shared Print Format

This module provides standardized printing functions to ensure
all methods display results in the same format.
"""

def print_auv_summary(auv_name, auv_dict_info, method_specific_info=None):
    """
    Print standardized AUV summary information.
    
    Args:
        auv_name: Name of the AUV (e.g., 'auv1')
        auv_dict_info: Dictionary containing metrics and decision info
        method_specific_info: Optional dictionary with method-specific fields to display
    """
    current_ap = auv_dict_info.get('current_ap', 'unknown')
    handover_decision = auv_dict_info.get('handover_decision', current_ap)
    decision_reason = auv_dict_info.get('decision_reason', 'No handover')
    handover_occurred = auv_dict_info.get('handover_occurred', False)
    
    # Distance information
    distance_to_current = auv_dict_info.get('distance_to_current_ap', 0.0)
    distance_to_rov1 = auv_dict_info.get('distance_to_rov_ap1', 0.0)
    distance_to_rov2 = auv_dict_info.get('distance_to_rov_ap2', 0.0)
    distance_to_rov3 = auv_dict_info.get('distance_to_rov_ap3', 0.0)
    distance_to_rov4 = auv_dict_info.get('distance_to_rov_ap4', 0.0)
    
    # Network metrics
    signal_level = auv_dict_info.get('Signal_Level', 'N/A')
    throughput = auv_dict_info.get('Throughput', 'N/A')
    latency = auv_dict_info.get('Latency', 'N/A')
    
    # Print header
    print(f"    {'='*56}")
    print(f"    AUV: {auv_name}")
    print(f"    {'='*56}")
    
    # Print connection status
    print(f"    Current AP: {current_ap}")
    print(f"    Decision: {handover_decision}")
    
    # Print distance information
    # NOTE: Distances are stored in METERS (since positions are in meters)
    # Determine which AP is closer (consider all 4 ROVs)
    distances = {
        'rov_ap1': distance_to_rov1,
        'rov_ap2': distance_to_rov2,
        'rov_ap3': distance_to_rov3,
        'rov_ap4': distance_to_rov4
    }
    closer_ap = min(distances, key=distances.get)
    closer_distance = distances[closer_ap]
    
    # Check if current AP matches closer AP
    ap_status = ""
    if current_ap != closer_ap:
        ap_status = f" ⚠️ (Closer AP: {closer_ap} at {closer_distance:.3f} m)"
    
    # Print distances in meters (values are already in meters)
    print(f"    Distance to Current AP ({current_ap}): {distance_to_current:.3f} m{ap_status}")
    print(f"    Distance to ROV_AP1: {distance_to_rov1:.3f} m")
    print(f"    Distance to ROV_AP2: {distance_to_rov2:.3f} m")
    print(f"    Distance to ROV_AP3: {distance_to_rov3:.3f} m")
    print(f"    Distance to ROV_AP4: {distance_to_rov4:.3f} m")
    
    # Print handover status
    if handover_occurred:
        print(f"    Status: 🔄 HANDOVER ({decision_reason})")
    else:
        print(f"    Status: ✅ STAY ({decision_reason})")
    
    # Print network metrics
    # Convert throughput to kbps for better readability (underwater acoustic values are typically in kbps)
    if isinstance(throughput, (int, float)):
        if throughput < 1.0:  # If less than 1 Mbps, display in kbps
            throughput_kbps = throughput * 1000  # Convert Mbps to kbps
            throughput_str = f"{throughput_kbps:.2f} kbps"
        else:
            throughput_str = f"{throughput:.2f} Mbps"
    else:
        throughput_str = str(throughput)
    
    if isinstance(latency, (int, float)):
        latency_str = f"{latency:.3f} ms"
    else:
        latency_str = str(latency)
    
    print(f"    Signal Level: {signal_level}")
    print(f"    Throughput: {throughput_str}")
    print(f"    Latency: {latency_str}")
    
    # Print method-specific information if provided
    if method_specific_info:
        print(f"    {'─'*56}")
        print(f"    Method-Specific Info:")
        for key, value in method_specific_info.items():
            if isinstance(value, float):
                print(f"      {key}: {value:.3f}")
            elif isinstance(value, dict):
                print(f"      {key}:")
                for k, v in value.items():
                    if isinstance(v, float):
                        print(f"        {k}: {v:.3f}")
                    else:
                        print(f"        {k}: {v}")
            else:
                print(f"      {key}: {value}")
    
    print(f"    {'='*56}\n")

def print_time_step_header(t):
    """Print standardized time step header."""
    print(f"\n{'='*60}")
    print(f"TIME STEP {t}")
    print(f"{'='*60}")

def print_processing_auv(auv_name):
    """Print standardized processing message."""
    print(f"\n  Processing {auv_name}...")

def print_handover_notification(auv_name, from_ap, to_ap, method_name="HANDOVER"):
    """Print standardized handover notification."""
    print(f"    🔄 {method_name}: {auv_name} switching from {from_ap} to {to_ap}")

def print_handover_blocked(auv_name, reason):
    """Print standardized handover blocked message."""
    print(f"    ⏸️  Handover BLOCKED for {auv_name}: {reason}")

def print_handover_prevented(auv_name, reason):
    """Print standardized handover prevented message."""
    print(f"    ⏸️  Handover PREVENTED for {auv_name}: {reason}")

if __name__ == '__main__':
    # Test the print functions
    print("Testing shared print format...")
    
    # Test summary
    test_metrics = {
        'current_ap': 'rov_ap1',
        'handover_decision': 'rov_ap2',
        'decision_reason': 'Distance-based handover',
        'handover_occurred': True,
        'distance_to_current_ap': 0.015,
        'distance_to_rov_ap1': 0.015,
        'distance_to_rov_ap2': 0.008,
        'Signal_Level': '-65 dBm',
        'Throughput': 45.2,
        'Latency': 12.5
    }
    
    method_info = {
        'algorithm': 'distance',
        'confidence': 0.95
    }
    
    print_auv_summary('auv1', test_metrics, method_info)

