"""
Helper functions to improve handover performance

These fixes address common issues that prevent advanced methods
from outperforming simple distance-based approaches.
"""

import math
import time as time_module

def calculate_distance_3d(pos1, pos2):
    """Calculate 3D Euclidean distance"""
    try:
        x1, y1, z1 = map(float, pos1.split(','))
        x2, y2, z2 = map(float, pos2.split(','))
        return math.sqrt((x2-x1)**2 + (y2-y1)**2 + (z2-z1)**2)
    except:
        return float('inf')

def initialize_optimal_assignment(AUVs, init_pos, rov_positions):
    """
    Initialize AUVs to closest AP based on distance
    (instead of arbitrary first 5 / last 5)
    
    Args:
        AUVs: List of AUV nodes
        init_pos: Initial positions dictionary
        rov_positions: ROV positions dictionary
        
    Returns:
        auv_ap_mapping: Dictionary of optimal initial assignments
    """
    auv_ap_mapping = {}
    rov1_pos = rov_positions.get('rov_ap1', '10,10,5')
    rov2_pos = rov_positions.get('rov_ap2', '50,50,6')
    
    print("\n" + "="*60)
    print("OPTIMAL INITIAL AP ASSIGNMENT (Distance-Based)")
    print("="*60)
    
    for _auv in AUVs:
        auv_pos = init_pos.get(_auv.name)
        if not auv_pos:
            # Fallback to arbitrary assignment
            auv_ap_mapping[_auv.name] = 'rov_ap1' if _auv.name in ['auv1','auv2','auv3','auv4','auv5'] else 'rov_ap2'
            continue
        
        # Calculate distance to both ROVs
        dist_to_rov1 = calculate_distance_3d(auv_pos, rov1_pos)
        dist_to_rov2 = calculate_distance_3d(auv_pos, rov2_pos)
        
        # Assign to closer ROV
        if dist_to_rov1 < dist_to_rov2:
            auv_ap_mapping[_auv.name] = 'rov_ap1'
            print(f"  {_auv.name}: ROV1 (dist: {dist_to_rov1:.1f}m vs {dist_to_rov2:.1f}m)")
        else:
            auv_ap_mapping[_auv.name] = 'rov_ap2'
            print(f"  {_auv.name}: ROV2 (dist: {dist_to_rov2:.1f}m vs {dist_to_rov1:.1f}m)")
    
    print("="*60 + "\n")
    
    return auv_ap_mapping

def perform_handover_with_verification(net, auv, from_ap, to_ap, wait_time=5):
    """
    Perform handover with verification and proper stabilization time
    
    Args:
        net: Mininet network
        auv: AUV node
        from_ap: Current AP name
        to_ap: Target AP name
        wait_time: Time to wait for stabilization (seconds)
        
    Returns:
        success: True if handover succeeded
    """
    print(f"    🔄 HANDOVER: {auv.name} switching from {from_ap} to {to_ap}")
    
    # Execute handover command
    target_essid = 'rov1' if to_ap == 'rov_ap1' else 'rov2'
    auv.cmd(f'iwconfig {auv.name}-wlan0 essid {target_essid}')
    
    # Wait for handover to complete
    time_module.sleep(wait_time)  # Increased wait time
    
    # Verify handover succeeded
    iwconfig = auv.cmd('iwconfig')
    import re
    new_essid = re.search(r'ESSID:"([^"]+)"', iwconfig)
    
    if new_essid and new_essid.group(1) == target_essid:
        print(f"    ✅ Handover VERIFIED: Connected to {target_essid}")
        return True
    else:
        print(f"    ❌ Handover FAILED: Still on {from_ap}")
        return False

def should_handover_distance_based(auv_position, current_ap, rov_positions, hysteresis=3.0):
    """
    Distance-based handover decision with hysteresis
    
    Args:
        auv_position: AUV position string
        current_ap: Current AP name
        rov_positions: ROV positions dict
        hysteresis: Distance margin required (kilometers)
        
    Returns:
        (should_handover, target_ap)
    """
    rov1_pos = rov_positions.get('rov_ap1', '10,10,5')
    rov2_pos = rov_positions.get('rov_ap2', '50,50,6')
    
    dist_to_rov1 = calculate_distance_3d(auv_position, rov1_pos)
    dist_to_rov2 = calculate_distance_3d(auv_position, rov2_pos)
    
    # Determine which ROV is closer
    if dist_to_rov1 < dist_to_rov2:
        closer_ap = 'rov_ap1'
        dist_difference = dist_to_rov2 - dist_to_rov1
    else:
        closer_ap = 'rov_ap2'
        dist_difference = dist_to_rov1 - dist_to_rov2
    
    # Handover only if:
    # 1. Closer to other AP
    # 2. Distance difference > hysteresis (prevents ping-pong)
    should_handover = (closer_ap != current_ap) and (dist_difference > hysteresis)
    target_ap = closer_ap if should_handover else current_ap
    
    return should_handover, target_ap, dist_to_rov1, dist_to_rov2

