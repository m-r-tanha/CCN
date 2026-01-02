#!/usr/bin/env python3
"""
Shared Position File Loader

This module provides a centralized function to load Position_Enhanced.json
from the Data/InputData directory, with automatic path detection for different
VM environments and user configurations.
"""

import os
import json
import sys

def find_position_file():
    """
    Find Position_Enhanced.json in Data/InputData directory with automatic path detection.
    
    This function searches for the position file in common locations:
    - Data/InputData/Position_Enhanced.json (relative to current directory)
    - ../Data/InputData/Position_Enhanced.json (parent directory)
    - /home/{user}/shared/Data/InputData/Position_Enhanced.json
    - /home/{user}/shared-folder/Data/InputData/Position_Enhanced.json
    - And other common VM paths
    
    Returns:
        tuple: (positions_dict, file_path) if found, (None, None) if not found
    """
    current_dir = os.getcwd()
    current_user = os.path.basename(os.path.expanduser('~'))
    
    def get_search_paths():
        """Generate list of paths to search for Position_Enhanced.json"""
        paths_to_check = []
        
        # 1. Relative to current directory
        paths_to_check.extend([
            os.path.join(current_dir, 'Data/Position_Enhanced.json'),
            os.path.join(current_dir, 'Data/InputData/Position_Enhanced.json'),
            os.path.join(os.path.dirname(current_dir), 'Data/Position_Enhanced.json'),
            os.path.join(os.path.dirname(current_dir), 'Data/InputData/Position_Enhanced.json'),
            os.path.join(os.path.dirname(os.path.dirname(current_dir)), 'Data/Position_Enhanced.json'),
            os.path.join(os.path.dirname(os.path.dirname(current_dir)), 'Data/InputData/Position_Enhanced.json'),
        ])
        
        # 2. If we're in a shared/shared-folder/underwater directory, check relative paths
        path_parts = current_dir.split('/')
        for i, part in enumerate(path_parts):
            if part in ['shared', 'shared-folder', 'underwater', 'SharedF']:
                base_path = '/'.join(path_parts[:i+1])
                paths_to_check.extend([
                    os.path.join(base_path, 'Data/Position_Enhanced.json'),
                    os.path.join(base_path, 'Data/InputData/Position_Enhanced.json'),
                    os.path.join(os.path.dirname(base_path), 'Data/Position_Enhanced.json'),
                    os.path.join(os.path.dirname(base_path), 'Data/InputData/Position_Enhanced.json'),
                ])
        
        # 3. Known VM paths
        paths_to_check.extend([
            '/home/mohammad/SharedF/Data/Position_Enhanced.json',
            '/home/mohammad/SharedF/Data/InputData/Position_Enhanced.json',
            '/home/ubuntu/shared/Data/Position_Enhanced.json',
            '/home/ubuntu/shared/Data/InputData/Position_Enhanced.json',
            '/home/mohammad/shared-folder/Data/Position_Enhanced.json',
            '/home/mohammad/shared-folder/Data/InputData/Position_Enhanced.json',
        ])
        
        # 4. Auto-detect based on current user
        for user in [current_user, 'ubuntu', 'mohammad']:
            paths_to_check.extend([
                f'/home/{user}/SharedF/Data/Position_Enhanced.json',
                f'/home/{user}/SharedF/Data/InputData/Position_Enhanced.json',
                f'/home/{user}/shared/Data/Position_Enhanced.json',
                f'/home/{user}/shared/Data/InputData/Position_Enhanced.json',
                f'/home/{user}/shared-folder/Data/Position_Enhanced.json',
                f'/home/{user}/shared-folder/Data/InputData/Position_Enhanced.json',
                f'/home/{user}/underwater/Data/Position_Enhanced.json',
                f'/home/{user}/underwater/Data/InputData/Position_Enhanced.json',
            ])
        
        # Remove duplicates while preserving order
        return list(dict.fromkeys(paths_to_check))
    
    possible_paths = get_search_paths()
    
    # Try Position_Enhanced.json first
    for path in possible_paths:
        if os.path.exists(path):
            try:
                with open(path, 'r') as file:
                    positions = json.load(file)
                print(f"✓ Loaded Position_Enhanced.json from: {path}")
                return positions, path
            except (json.JSONDecodeError, KeyError, UnicodeDecodeError) as e:
                print(f"❌ Error loading JSON from {path}: {e}")
                continue
            except Exception as e:
                print(f"❌ Unexpected error loading {path}: {e}")
                continue
    
    # Fallback to Position.json if Position_Enhanced.json not found
    print("⚠️  Position_Enhanced.json not found, trying Position.json...")
    for path in possible_paths:
        fallback_path = path.replace('Position_Enhanced.json', 'Position.json')
        if os.path.exists(fallback_path):
            try:
                with open(fallback_path, 'r') as file:
                    positions = json.load(file)
                print(f"✓ Loaded Position.json from: {fallback_path}")
                return positions, fallback_path
            except Exception as e:
                print(f"❌ Error loading {fallback_path}: {e}")
                continue
    
    # Not found
    print(f"❌ Error: Position files not found in any expected location")
    print(f"   Searched {len(possible_paths)} paths")
    print(f"   Current working directory: {current_dir}")
    print(f"   Example paths searched:")
    for path in possible_paths[:5]:  # Show first 5
        print(f"     - {path}")
    if len(possible_paths) > 5:
        print(f"     ... and {len(possible_paths) - 5} more")
    
    return None, None

def load_position_file():
    """
    Load position file and return positions dictionary.
    
    This is a convenience wrapper that calls find_position_file() and
    returns just the positions dictionary, or exits if not found.
    
    Returns:
        dict: Positions dictionary
        
    Exits:
        sys.exit(1) if position file not found
    """
    positions, file_path = find_position_file()
    
    if positions is None:
        print("❌ Fatal: Could not load position file. Exiting.")
        sys.exit(1)
    
    return positions

if __name__ == '__main__':
    # Test the function
    positions, path = find_position_file()
    if positions:
        print(f"✅ Successfully loaded position file from: {path}")
        print(f"   ROV positions: {list(positions.get('rov_position', {}).keys())}")
        print(f"   AUV positions: {list(positions.get('auv_position', {}).keys())}")
    else:
        print("❌ Failed to load position file")

