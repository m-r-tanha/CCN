#!/usr/bin/env python3
"""
Shared Result Path Utilities

This module provides centralized functions to get result directory paths
for images and logs, organized by project name.
"""

import os
import sys

def get_project_name(file_path=None):
    """
    Extract project name from file path or current working directory.
    
    Args:
        file_path: Optional path to the Network file. If None, uses __file__ from caller.
    
    Returns:
        str: Project name (e.g., 'CCN_Project', 'CCN_Project_Fuzzy')
    """
    if file_path is None:
        # Try to get caller's __file__
        import inspect
        frame = inspect.currentframe().f_back
        try:
            file_path = frame.f_globals.get('__file__', None)
            if file_path is None:
                # Fallback: use current working directory
                cwd = os.getcwd()
                # Extract project name from path
                parts = cwd.split('/')
                for part in parts:
                    if part.startswith('CCN_Project'):
                        return part
                return 'CCN_Project'  # Default
        finally:
            del frame
    
    # Extract project name from file path
    abs_path = os.path.abspath(file_path)
    parts = abs_path.split('/')
    
    for part in parts:
        if part.startswith('CCN_Project'):
            return part
    
    # Fallback
    return 'CCN_Project'

def get_results_base_path():
    """
    Get the base Results directory path with dynamic detection.
    
    Returns:
        str: Path to Results directory
    """
    current_dir = os.getcwd()
    current_user = os.path.basename(os.path.expanduser('~'))
    
    # List of possible base paths to check
    possible_paths = []
    
    # 1. Relative to current directory
    possible_paths.extend([
        os.path.join(current_dir, 'Results'),
        os.path.join(os.path.dirname(current_dir), 'Results'),
        os.path.join(os.path.dirname(os.path.dirname(current_dir)), 'Results'),
    ])
    
    # 2. If we're in a shared/shared-folder/underwater directory
    path_parts = current_dir.split('/')
    for i, part in enumerate(path_parts):
        if part in ['shared', 'shared-folder', 'underwater', 'SharedF']:
            base_path = '/'.join(path_parts[:i+1])
            possible_paths.extend([
                os.path.join(base_path, 'Results'),
                os.path.join(os.path.dirname(base_path), 'Results'),
            ])
    
    # 3. Known VM paths
    possible_paths.extend([
        '/home/ubuntu/shared/Results',
        '/home/mohammad/shared-folder/Results',
        '/home/mohammad/SharedF/Results',
    ])
    
    # 4. Auto-detect based on current user
    for user in [current_user, 'ubuntu', 'mohammad']:
        possible_paths.extend([
            f'/home/{user}/shared/Results',
            f'/home/{user}/shared-folder/Results',
            f'/home/{user}/underwater/Results',
        ])
    
    # Remove duplicates while preserving order
    possible_paths = list(dict.fromkeys(possible_paths))
    
    # Return first existing path, or create the first one
    for path in possible_paths:
        if os.path.exists(path):
            return path
    
    # If none exist, use the first reasonable path
    # Prefer paths that contain 'shared' or 'SharedF'
    for path in possible_paths:
        if 'shared' in path.lower() or 'SharedF' in path:
            return path
    
    # Final fallback
    return possible_paths[0] if possible_paths else os.path.join(current_dir, 'Results')

def get_images_directory(project_name=None, file_path=None):
    """
    Get the images directory path for a project.
    
    Args:
        project_name: Optional project name. If None, extracted from file_path.
        file_path: Optional path to the Network file. Used to extract project name.
    
    Returns:
        str: Path to Results/images/{project_name}/
    """
    if project_name is None:
        project_name = get_project_name(file_path)
    
    base_path = get_results_base_path()
    images_dir = os.path.join(base_path, 'images', project_name)
    
    # Create directory if it doesn't exist
    os.makedirs(images_dir, exist_ok=True)
    
    return images_dir

def get_logs_directory(project_name=None, file_path=None):
    """
    Get the logs directory path for a project.
    
    Args:
        project_name: Optional project name. If None, extracted from file_path.
        file_path: Optional path to the Network file. Used to extract project name.
    
    Returns:
        str: Path to Results/logs/{project_name}/
    """
    if project_name is None:
        project_name = get_project_name(file_path)
    
    base_path = get_results_base_path()
    logs_dir = os.path.join(base_path, 'logs', project_name)
    
    # Create directory if it doesn't exist
    os.makedirs(logs_dir, exist_ok=True)
    
    return logs_dir

def fix_file_ownership(file_path):
    """
    Fix file ownership if running as root.
    Attempts to change ownership to the original user (from SUDO_USER).
    
    Args:
        file_path: Path to file or directory to fix
    """
    try:
        import pwd
        original_user = os.environ.get('SUDO_USER', os.environ.get('USER', 'mohammad'))
        if original_user and hasattr(os, 'chown') and os.geteuid() == 0:
            uid = pwd.getpwnam(original_user).pw_uid
            gid = pwd.getpwnam(original_user).pw_gid
            os.chown(file_path, uid, gid)
    except:
        pass

if __name__ == '__main__':
    # Test the functions
    print("Testing result path utilities...")
    print(f"Project name: {get_project_name()}")
    print(f"Results base path: {get_results_base_path()}")
    print(f"Images directory: {get_images_directory()}")
    print(f"Logs directory: {get_logs_directory()}")





