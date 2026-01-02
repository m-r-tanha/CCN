#!/usr/bin/env python3
"""
Generate Position_LatLong.json with smooth AUV trajectories using lat/long coordinates.
Uses the exact endpoints provided by the user and ensures smooth linear interpolation.
"""

import json

def linear_interpolate(start, end, num_steps):
    """
    Generate smooth linear interpolation between start and end positions.
    Depth increases gradually, reaching max depth around step 14-15, then stays constant.
    Returns list of positions including start and end.
    """
    positions = []
    for i in range(num_steps):
        t = i / (num_steps - 1) if num_steps > 1 else 0
        lat = start[0] + (end[0] - start[0]) * t
        lon = start[1] + (end[1] - start[1]) * t
        
        # Depth progression: gradually increase to max, then stay constant
        # Similar to user's example where depth reaches 50.0 around step 14-15
        if i < 15:
            # Gradually increase depth
            depth = start[2] + (end[2] - start[2]) * (i / 15.0)
        else:
            # Stay at max depth
            depth = end[2]
        
        positions.append(f"{lat:.6f},{lon:.6f},{depth:.1f}")
    return positions

def parse_position(pos_str):
    """Parse position string 'lat,lon,depth' to tuple"""
    try:
        parts = pos_str.strip().rstrip(',').split(',')
        return (float(parts[0]), float(parts[1]), float(parts[2]))
    except:
        return (0.0, 0.0, 0.0)

# Base coordinates (from user example)
base_lat = 45.250908
base_lon = 12.889045

# USV position
usv_mc = f"{base_lat:.6f},{base_lon:.6f},1"

# ROV positions (from user example)
rov_position = {
    "rov_ap1": "45.250908,12.889045,5",
    "rov_ap2": "45.250908,12.990845,6",
    "rov_ap3": "45.323008,12.889045,5",
    "rov_ap4": "45.286958,12.978045,6"
}

# AUV start positions (approximate, will be adjusted to match endpoints)
# These are starting points near the base location
auv_starts = {
    "auv1": "45.252000,12.887000,1",
    "auv2": "45.252000,12.887000,1",
    "auv3": "45.251500,12.888600,1.2",
    "auv4": "45.321500,12.890600,2.1",
    "auv5": "45.320500,12.891500,0.5",
    "auv6": "45.249300,12.991600,0.5",
    "auv7": "45.287700,12.976600,2.1",
    "auv8": "45.286700,12.978600,1.3",
    "auv9": "45.251800,12.992100,2.1",
    "auv10": "45.250300,12.990600,2.1"
}

# AUV endpoints (from user example)
auv_endpoints = {
    "auv1": "45.271100,13.014924,50",
    "auv2": "45.326250,12.947337,50",
    "auv3": "45.250333,13.020432,50",
    "auv4": "45.230735,12.943556,50",
    "auv5": "45.337362,12.913358,50",
    "auv6": "45.327365,12.865129,50",
    "auv7": "45.224159,12.930943,50",
    "auv8": "45.276512,12.926752,50",
    "auv9": "45.287611,12.913487,50",
    "auv10": "45.327899,12.922869,50"
}

# Generate smooth trajectories for each AUV
auv_position = {}
for auv_name in [f"auv{i}" for i in range(1, 11)]:
    start_str = auv_starts[auv_name]
    end_str = auv_endpoints[auv_name]
    
    start = parse_position(start_str)
    end = parse_position(end_str)
    
    # Generate 30 timesteps with smooth linear interpolation
    trajectory = linear_interpolate(start, end, 30)
    
    # Create dictionary with timesteps 0-29
    auv_position[auv_name] = {str(i): trajectory[i] for i in range(30)}

# Create final JSON structure
output_data = {
    "usv_mc": usv_mc,
    "rov_position": rov_position,
    "auv_position": auv_position
}

# Write to file
output_file = 'Data/Position_LatLong.json'
with open(output_file, 'w') as f:
    json.dump(output_data, f, indent=2)

print(f"✅ Generated {output_file}")
print(f"   USV_MC: {usv_mc}")
print(f"   ROVs: {len(rov_position)}")
print(f"   AUVs: {len(auv_position)}")
print(f"   Timesteps per AUV: 30 (0-29)")
print("\n✅ All trajectories use smooth linear interpolation:")
print("   - No sudden turns or jumps")
print("   - Consistent direction and velocity")
print("   - Natural arrival at endpoints via linear interpolation")


Generate Position_LatLong.json with smooth AUV trajectories using lat/long coordinates.
Uses the exact endpoints provided by the user and ensures smooth linear interpolation.
"""

import json

def linear_interpolate(start, end, num_steps):
    """
    Generate smooth linear interpolation between start and end positions.
    Depth increases gradually, reaching max depth around step 14-15, then stays constant.
    Returns list of positions including start and end.
    """
    positions = []
    for i in range(num_steps):
        t = i / (num_steps - 1) if num_steps > 1 else 0
        lat = start[0] + (end[0] - start[0]) * t
        lon = start[1] + (end[1] - start[1]) * t
        
        # Depth progression: gradually increase to max, then stay constant
        # Similar to user's example where depth reaches 50.0 around step 14-15
        if i < 15:
            # Gradually increase depth
            depth = start[2] + (end[2] - start[2]) * (i / 15.0)
        else:
            # Stay at max depth
            depth = end[2]
        
        positions.append(f"{lat:.6f},{lon:.6f},{depth:.1f}")
    return positions

def parse_position(pos_str):
    """Parse position string 'lat,lon,depth' to tuple"""
    try:
        parts = pos_str.strip().rstrip(',').split(',')
        return (float(parts[0]), float(parts[1]), float(parts[2]))
    except:
        return (0.0, 0.0, 0.0)

# Base coordinates (from user example)
base_lat = 45.250908
base_lon = 12.889045

# USV position
usv_mc = f"{base_lat:.6f},{base_lon:.6f},1"

# ROV positions (from user example)
rov_position = {
    "rov_ap1": "45.250908,12.889045,5",
    "rov_ap2": "45.250908,12.990845,6",
    "rov_ap3": "45.323008,12.889045,5",
    "rov_ap4": "45.286958,12.978045,6"
}

# AUV start positions (approximate, will be adjusted to match endpoints)
# These are starting points near the base location
auv_starts = {
    "auv1": "45.252000,12.887000,1",
    "auv2": "45.252000,12.887000,1",
    "auv3": "45.251500,12.888600,1.2",
    "auv4": "45.321500,12.890600,2.1",
    "auv5": "45.320500,12.891500,0.5",
    "auv6": "45.249300,12.991600,0.5",
    "auv7": "45.287700,12.976600,2.1",
    "auv8": "45.286700,12.978600,1.3",
    "auv9": "45.251800,12.992100,2.1",
    "auv10": "45.250300,12.990600,2.1"
}

# AUV endpoints (from user example)
auv_endpoints = {
    "auv1": "45.271100,13.014924,50",
    "auv2": "45.326250,12.947337,50",
    "auv3": "45.250333,13.020432,50",
    "auv4": "45.230735,12.943556,50",
    "auv5": "45.337362,12.913358,50",
    "auv6": "45.327365,12.865129,50",
    "auv7": "45.224159,12.930943,50",
    "auv8": "45.276512,12.926752,50",
    "auv9": "45.287611,12.913487,50",
    "auv10": "45.327899,12.922869,50"
}

# Generate smooth trajectories for each AUV
auv_position = {}
for auv_name in [f"auv{i}" for i in range(1, 11)]:
    start_str = auv_starts[auv_name]
    end_str = auv_endpoints[auv_name]
    
    start = parse_position(start_str)
    end = parse_position(end_str)
    
    # Generate 30 timesteps with smooth linear interpolation
    trajectory = linear_interpolate(start, end, 30)
    
    # Create dictionary with timesteps 0-29
    auv_position[auv_name] = {str(i): trajectory[i] for i in range(30)}

# Create final JSON structure
output_data = {
    "usv_mc": usv_mc,
    "rov_position": rov_position,
    "auv_position": auv_position
}

# Write to file
output_file = 'Data/Position_LatLong.json'
with open(output_file, 'w') as f:
    json.dump(output_data, f, indent=2)

print(f"✅ Generated {output_file}")
print(f"   USV_MC: {usv_mc}")
print(f"   ROVs: {len(rov_position)}")
print(f"   AUVs: {len(auv_position)}")
print(f"   Timesteps per AUV: 30 (0-29)")
print("\n✅ All trajectories use smooth linear interpolation:")
print("   - No sudden turns or jumps")
print("   - Consistent direction and velocity")
print("   - Natural arrival at endpoints via linear interpolation")
