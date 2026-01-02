#!/usr/bin/env python3
"""
Script to convert Position_Enhanced.json from meters to kilometers
"""

import json
import os
import sys

def convert_position_to_km(position_str):
    """Convert position string from meters to kilometers"""
    try:
        parts = position_str.split(',')
        if len(parts) == 3:
            x_m = float(parts[0].strip())
            y_m = float(parts[1].strip())
            z_m = float(parts[2].strip())
            
            # Convert to kilometers
            x_km = x_m / 1000.0
            y_km = y_m / 1000.0
            z_km = z_m / 1000.0
            
            return f"{x_km},{y_km},{z_km}"
        else:
            return position_str
    except:
        return position_str

def convert_json_to_km(input_file, output_file):
    """Convert entire position JSON file from meters to kilometers"""
    with open(input_file, 'r') as f:
        data = json.load(f)
    
    # Convert usv_mc
    if 'usv_mc' in data:
        data['usv_mc'] = convert_position_to_km(data['usv_mc'])
    
    # Convert rov_position
    if 'rov_position' in data:
        for key in data['rov_position']:
            data['rov_position'][key] = convert_position_to_km(data['rov_position'][key])
    
    # Convert auv_position
    if 'auv_position' in data:
        for auv_key in data['auv_position']:
            for time_key in data['auv_position'][auv_key]:
                data['auv_position'][auv_key][time_key] = convert_position_to_km(
                    data['auv_position'][auv_key][time_key]
                )
    
    # Add metadata
    data['_metadata'] = {
        'units': 'kilometers',
        'coordinate_system': 'x,y,z (kilometers)',
        'converted_from': 'meters',
        'conversion_factor': 0.001
    }
    
    # Write to output file
    with open(output_file, 'w') as f:
        json.dump(data, f, indent=2)
    
    print(f"✅ Converted {input_file} to {output_file}")
    print(f"   All positions converted from meters to kilometers")

if __name__ == '__main__':
    # Find Position_Enhanced.json
    possible_paths = [
        'Data/Position_Enhanced.json',
        'Data/InputData/Position_Enhanced.json',
        '../Data/Position_Enhanced.json',
        '../Data/InputData/Position_Enhanced.json',
        '/home/mohammad/SharedF/Data/Position_Enhanced.json',
        '/home/mohammad/SharedF/Data/InputData/Position_Enhanced.json',
        '/home/mohammad/shared-folder/Data/Position_Enhanced.json',
        '/home/mohammad/shared-folder/Data/InputData/Position_Enhanced.json',
        '/home/ubuntu/shared/Data/Position_Enhanced.json',
        '/home/ubuntu/shared/Data/InputData/Position_Enhanced.json',
    ]
    
    input_file = None
    for path in possible_paths:
        if os.path.exists(path):
            input_file = path
            break
    
    if not input_file:
        print("❌ Error: Position_Enhanced.json not found")
        sys.exit(1)
    
    # Create backup
    backup_file = input_file + '.backup_meters'
    if not os.path.exists(backup_file):
        import shutil
        shutil.copy2(input_file, backup_file)
        print(f"📋 Created backup: {backup_file}")
    
    # Convert
    convert_json_to_km(input_file, input_file)
    print(f"\n✅ Conversion complete!")
    print(f"   Original file backed up to: {backup_file}")

