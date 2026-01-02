#!/usr/bin/env python3
"""
Script to update all range parameters from meters to kilometers
"""

import os
import re
import glob

# Conversion factors
CONVERSIONS = {
    'range=30': 'range=0.03',  # 30m = 0.03 km
    'range=20': 'range=0.02',  # 20m = 0.02 km
    'range=50': 'range=0.05',  # 50m = 0.05 km
    'range=30)': 'range=0.03)',  # With closing paren
    'range=20)': 'range=0.02)',
    'range=50)': 'range=0.05)',
}

# Files to update
NETWORK_FILES = [
    'CCN_Project/Network.py',
    'CCN_Project/Network_1AUV.py',
    'CCN_Project/Network_3AUV.py',
    'CCN_Project_Fuzzy/Network.py',
    'CCN_Project_Fuzzy/Network_1AUV.py',
    'CCN_Project_Fuzzy/Network_3AUV.py',
    'CCN_Project_LinUCB/Network.py',
    'CCN_Project_LinUCB/Network_1AUV.py',
    'CCN_Project_LinUCB/Network_3AUV.py',
    'CCN_Project_QLearning_Improved/Network.py',
    'CCN_Project_QLearning_Improved/Network_1AUV.py',
    'CCN_Project_QLearning_Improved/Network_3AUV.py',
]

def update_file(filepath):
    """Update range parameters in a file"""
    if not os.path.exists(filepath):
        return False
    
    with open(filepath, 'r') as f:
        content = f.read()
    
    original_content = content
    
    # Apply conversions
    for old, new in CONVERSIONS.items():
        content = content.replace(old, new)
    
    # Update AP_RANGE
    content = re.sub(r'self\.AP_RANGE = 30\.0\s*# AP coverage range \(meters\)',
                     r'self.AP_RANGE = 0.03  # AP coverage range (kilometers)',
                     content)
    
    # Update distance thresholds in Q-value initialization
    content = re.sub(r'distance / 30\.0',
                     r'distance / 0.03',
                     content)
    
    # Update axis labels
    content = re.sub(r"ax\.set_xlabel\('X \(meters\)'",
                     r"ax.set_xlabel('X (kilometers)'",
                     content)
    content = re.sub(r"ax\.set_ylabel\('Y \(meters\)'",
                     r"ax.set_ylabel('Y (kilometers)'",
                     content)
    content = re.sub(r"ax\.set_zlabel\('Z - Depth \(meters\)'",
                     r"ax.set_zlabel('Z - Depth (kilometers)'",
                     content)
    
    # Update simple labels
    content = re.sub(r"ax\.set_xlabel\('X'\)",
                     r"ax.set_xlabel('X (kilometers)', fontsize=10, weight='bold')",
                     content)
    content = re.sub(r"ax\.set_ylabel\('Y'\)",
                     r"ax.set_ylabel('Y (kilometers)', fontsize=10, weight='bold')",
                     content)
    content = re.sub(r"ax\.set_zlabel\('Z \(depth\)'",
                     r"ax.set_zlabel('Z - Depth (kilometers)'",
                     content)
    
    if content != original_content:
        with open(filepath, 'w') as f:
            f.write(content)
        return True
    return False

if __name__ == '__main__':
    updated_count = 0
    for filepath in NETWORK_FILES:
        if update_file(filepath):
            print(f"✅ Updated: {filepath}")
            updated_count += 1
        else:
            print(f"⏭️  No changes: {filepath}")
    
    print(f"\n✅ Updated {updated_count} files")





