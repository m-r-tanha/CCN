#!/usr/bin/env python3
"""
Shared Metrics Structure

This module provides standardized metrics structure and helper functions
to ensure all methods output results in the same format.
"""

import math

def calculate_distance_3d(pos1, pos2):
    """
    Calculate 3D Euclidean distance between two positions (in kilometers).
    
    Args:
        pos1: Position string "x,y,z" (kilometers)
        pos2: Position string "x,y,z" (kilometers)
    
    Returns:
        float: Distance in kilometers
    """
    try:
        x1, y1, z1 = map(float, pos1.split(','))
        x2, y2, z2 = map(float, pos2.split(','))
        return math.sqrt((x2-x1)**2 + (y2-y1)**2 + (z2-z1)**2)
    except:
        return 0.0

def create_standard_metrics_base(auv_name, current_ap, auv_position, rov_positions, timestamp):
    """
    Create a standardized base metrics dictionary that all methods should use.
    
    Args:
        auv_name: Name of the AUV (e.g., 'auv1', 'auv2')
        current_ap: Current access point name (e.g., 'rov_ap1', 'rov_ap2')
        auv_position: AUV position string "x,y,z" (kilometers)
        rov_positions: Dictionary with ROV positions {'rov_ap1': 'x,y,z', 'rov_ap2': 'x,y,z'}
        timestamp: Time step (integer)
    
    Returns:
        dict: Standardized base metrics dictionary
    """
    base_metrics = {
        # Standard identification fields
        'AUV_ID': auv_name,
        'node': auv_name,
        'Timestamp': timestamp,
        'time': timestamp,
        
        # Position information
        'position': auv_position,
        'current_ap': current_ap,
        
        # Distance calculations (in kilometers)
        'distance_to_rov_ap1': calculate_distance_3d(auv_position, rov_positions.get('rov_ap1', '0,0,0')),
        'distance_to_rov_ap2': calculate_distance_3d(auv_position, rov_positions.get('rov_ap2', '0,0,0')),
        'distance_to_rov_ap3': calculate_distance_3d(auv_position, rov_positions.get('rov_ap3', '0,0,0')),
        'distance_to_rov_ap4': calculate_distance_3d(auv_position, rov_positions.get('rov_ap4', '0,0,0')),
        'distance_to_current_ap': 0.0,  # Will be set based on current_ap
        
        # Handover decision fields (standardized)
        'handover_decision': current_ap,  # Default: no handover
        'decision_reason': 'No handover',
        'handover_occurred': False,
        
        # Network metrics (will be populated by SDNmm.collect_and_log_metrics)
        # These are standard fields that should be present in all methods
        'Throughput': 0.0,
        'Latency': 0.0,
        'Packet_Loss': 0.0,
        'Jitter': 0.0,
        'Signal_Level': '-100 dBm',
        'BitRate1': '0 Mb/s',
        'Bitrate2': 0.0,
        'Link_Quality': '0/100',
        'ESSID': '',
        'Mode': '',
        'Frequency': '',
        'Access_Point': '',
        'Tx-Power': '0 dBm',
        'Retransmissions': 0,
        'Invalid_misc': 0,
    }
    
    # Set distance to current AP
    if current_ap == 'rov_ap1':
        base_metrics['distance_to_current_ap'] = base_metrics['distance_to_rov_ap1']
    elif current_ap == 'rov_ap2':
        base_metrics['distance_to_current_ap'] = base_metrics['distance_to_rov_ap2']
    elif current_ap == 'rov_ap3':
        base_metrics['distance_to_current_ap'] = base_metrics['distance_to_rov_ap3']
    elif current_ap == 'rov_ap4':
        base_metrics['distance_to_current_ap'] = base_metrics['distance_to_rov_ap4']
    
    return base_metrics

def merge_metrics(base_metrics, sdn_metrics, method_specific_metrics=None):
    """
    Merge base metrics with SDN collected metrics and method-specific metrics.
    
    Args:
        base_metrics: Standardized base metrics dictionary
        sdn_metrics: Metrics from SDNmm.collect_and_log_metrics()
        method_specific_metrics: Optional dictionary with method-specific fields
    
    Returns:
        dict: Complete metrics dictionary
    """
    # Start with base metrics
    complete_metrics = base_metrics.copy()
    
    # Update with SDN metrics (these may overwrite defaults from base_metrics)
    if sdn_metrics:
        complete_metrics.update(sdn_metrics)
    
    # Add method-specific metrics (these are unique to each algorithm)
    if method_specific_metrics:
        complete_metrics.update(method_specific_metrics)
    
    # Ensure distance_to_current_ap is updated if current_ap changed
    # This must be done AFTER all updates to ensure we use the final current_ap value
    current_ap = complete_metrics.get('current_ap', 'rov_ap1')
    
    # Get the distance values (they should already be calculated)
    dist_to_rov1 = complete_metrics.get('distance_to_rov_ap1', 0.0)
    dist_to_rov2 = complete_metrics.get('distance_to_rov_ap2', 0.0)
    
    # Set distance_to_current_ap based on the actual current_ap
    if current_ap == 'rov_ap1':
        complete_metrics['distance_to_current_ap'] = dist_to_rov1
    elif current_ap == 'rov_ap2':
        complete_metrics['distance_to_current_ap'] = dist_to_rov2
    else:
        # Fallback: use the smaller distance
        complete_metrics['distance_to_current_ap'] = min(dist_to_rov1, dist_to_rov2)
    
    return complete_metrics

def initialize_optimal_ap_assignment(AUVs, init_positions, rov_positions):
    """
    Initialize AUVs to closest AP based on distance (in kilometers).
    This replaces arbitrary hardcoded assignments (e.g., "first 5 to rov_ap1").
    Now supports 4 ROVs (rov_ap1, rov_ap2, rov_ap3, rov_ap4).
    
    Args:
        AUVs: List of AUV node objects
        init_positions: Dictionary mapping AUV names to initial position strings "x,y,z" (kilometers)
        rov_positions: Dictionary with ROV positions {'rov_ap1': 'x,y,z', 'rov_ap2': 'x,y,z', ...} (kilometers)
    
    Returns:
        dict: Dictionary mapping AUV names to their optimal initial AP assignment
    """
    auv_ap_mapping = {}
    
    # Get all available ROV positions
    rov_keys = ['rov_ap1', 'rov_ap2', 'rov_ap3', 'rov_ap4']
    rov_positions_dict = {}
    for key in rov_keys:
        if key in rov_positions:
            rov_positions_dict[key] = rov_positions[key]
    
    # Fallback if no ROVs found
    if not rov_positions_dict:
        print("⚠️  Warning: No ROV positions found, using default rov_ap1")
        for _auv in AUVs:
            auv_ap_mapping[_auv.name] = 'rov_ap1'
        return auv_ap_mapping
    
    print("\n" + "="*60)
    print("OPTIMAL INITIAL AP ASSIGNMENT (Distance-Based)")
    print("="*60)
    
    for _auv in AUVs:
        auv_pos = init_positions.get(_auv.name)
        if not auv_pos:
            # Fallback: assign to first available ROV
            auv_ap_mapping[_auv.name] = list(rov_positions_dict.keys())[0]
            print(f"  ⚠️  {_auv.name}: No initial position found, using fallback assignment")
            continue
        
        # Calculate distance to all available ROVs (in kilometers)
        distances = {}
        for rov_key, rov_pos in rov_positions_dict.items():
            distances[rov_key] = calculate_distance_3d(auv_pos, rov_pos)
        
        # Find closest ROV
        closest_rov = min(distances, key=distances.get)
        closest_dist = distances[closest_rov]
        
        # Get second closest for comparison
        sorted_rovs = sorted(distances.items(), key=lambda x: x[1])
        second_closest_dist = sorted_rovs[1][1] if len(sorted_rovs) > 1 else closest_dist
        
        auv_ap_mapping[_auv.name] = closest_rov
        print(f"  ✓ {_auv.name}: {closest_rov} (dist: {closest_dist:.6f} km < {second_closest_dist:.6f} km)")
    
    print("="*60 + "\n")
    
    return auv_ap_mapping

def standardize_metrics_for_saving(metrics_dict):
    """
    Ensure all metrics dictionaries in the main_dict have the standard structure.
    This is called before saving to JSON.
    
    Args:
        metrics_dict: Dictionary with key format "timestamp_auvname" and metrics as values
    
    Returns:
        dict: Standardized metrics dictionary
    """
    standardized = {}
    
    for key, metrics in metrics_dict.items():
        # Ensure all required standard fields exist
        standardized_metrics = metrics.copy()
        
        # Ensure distance fields exist
        if 'distance_to_rov_ap1' not in standardized_metrics:
            standardized_metrics['distance_to_rov_ap1'] = 0.0
        if 'distance_to_rov_ap2' not in standardized_metrics:
            standardized_metrics['distance_to_rov_ap2'] = 0.0
        if 'distance_to_current_ap' not in standardized_metrics:
            # Calculate if we have position and current_ap
            if 'position' in standardized_metrics and 'current_ap' in standardized_metrics:
                # This will be calculated during merge, but add default here
                standardized_metrics['distance_to_current_ap'] = 0.0
        
        standardized[key] = standardized_metrics
    
    return standardized

if __name__ == '__main__':
    # Test the functions
    print("Testing shared metrics structure...")
    
    # Test distance calculation
    dist = calculate_distance_3d("0.01,0.01,0.005", "0.05,0.05,0.006")
    print(f"Distance test: {dist:.6f} km (expected ~0.0566 km)")
    
    # Test base metrics creation
    rov_pos = {'rov_ap1': '0.01,0.01,0.005', 'rov_ap2': '0.05,0.05,0.006'}
    base = create_standard_metrics_base('auv1', 'rov_ap1', '0.02,0.02,0.003', rov_pos, 1)
    print(f"\nBase metrics keys: {list(base.keys())}")
    print(f"Distance to rov_ap1: {base['distance_to_rov_ap1']:.6f} km")
    print(f"Distance to rov_ap2: {base['distance_to_rov_ap2']:.6f} km")
    print(f"Distance to current AP: {base['distance_to_current_ap']:.6f} km")


        distances = {}
        for rov_key, rov_pos in rov_positions_dict.items():
            distances[rov_key] = calculate_distance_3d(auv_pos, rov_pos)
        
        # Find closest ROV
        closest_rov = min(distances, key=distances.get)
        closest_dist = distances[closest_rov]
        
        # Get second closest for comparison
        sorted_rovs = sorted(distances.items(), key=lambda x: x[1])
        second_closest_dist = sorted_rovs[1][1] if len(sorted_rovs) > 1 else closest_dist
        
        auv_ap_mapping[_auv.name] = closest_rov
        print(f"  ✓ {_auv.name}: {closest_rov} (dist: {closest_dist:.6f} km < {second_closest_dist:.6f} km)")
    
    print("="*60 + "\n")
    
    return auv_ap_mapping

def standardize_metrics_for_saving(metrics_dict):
    """
    Ensure all metrics dictionaries in the main_dict have the standard structure.
    This is called before saving to JSON.
    
    Args:
        metrics_dict: Dictionary with key format "timestamp_auvname" and metrics as values
    
    Returns:
        dict: Standardized metrics dictionary
    """
    standardized = {}
    
    for key, metrics in metrics_dict.items():
        # Ensure all required standard fields exist
        standardized_metrics = metrics.copy()
        
        # Ensure distance fields exist
        if 'distance_to_rov_ap1' not in standardized_metrics:
            standardized_metrics['distance_to_rov_ap1'] = 0.0
        if 'distance_to_rov_ap2' not in standardized_metrics:
            standardized_metrics['distance_to_rov_ap2'] = 0.0
        if 'distance_to_current_ap' not in standardized_metrics:
            # Calculate if we have position and current_ap
            if 'position' in standardized_metrics and 'current_ap' in standardized_metrics:
                # This will be calculated during merge, but add default here
                standardized_metrics['distance_to_current_ap'] = 0.0
        
        standardized[key] = standardized_metrics
    
    return standardized

if __name__ == '__main__':
    # Test the functions
    print("Testing shared metrics structure...")
    
    # Test distance calculation
    dist = calculate_distance_3d("0.01,0.01,0.005", "0.05,0.05,0.006")
    print(f"Distance test: {dist:.6f} km (expected ~0.0566 km)")
    
    # Test base metrics creation
    rov_pos = {'rov_ap1': '0.01,0.01,0.005', 'rov_ap2': '0.05,0.05,0.006'}
    base = create_standard_metrics_base('auv1', 'rov_ap1', '0.02,0.02,0.003', rov_pos, 1)
    print(f"\nBase metrics keys: {list(base.keys())}")
    print(f"Distance to rov_ap1: {base['distance_to_rov_ap1']:.6f} km")
    print(f"Distance to rov_ap2: {base['distance_to_rov_ap2']:.6f} km")
    print(f"Distance to current AP: {base['distance_to_current_ap']:.6f} km")
