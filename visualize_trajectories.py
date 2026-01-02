#!/usr/bin/env python3
"""
AUV and ROV Trajectory Visualization

This script visualizes AUV trajectories and ROV positions from Position_Enhanced.json.
It creates a 3D plot showing:
- Each AUV's trajectory over time
- ROV positions (fixed)
- USV position (fixed)
- Start and end points for each AUV

Usage:
    python3 visualize_trajectories.py
    python3 visualize_trajectories.py --output trajectory_plot.png
    python3 visualize_trajectories.py --interactive
"""

import json
import os
import sys
import argparse
import numpy as np
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend for headless environments
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import matplotlib.cm as cm

# Import shared position loader
parent_dir = os.path.dirname(os.path.abspath(__file__))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

try:
    from shared_position_loader import load_position_file
except ImportError:
    def load_position_file():
        """Fallback position loader"""
        current_dir = os.path.dirname(os.path.abspath(__file__))
        possible_paths = [
            os.path.join(current_dir, 'Data/Position_Enhanced.json'),
            os.path.join(current_dir, 'Data/InputData/Position_Enhanced.json'),
            '/home/mohammad/SharedF/Data/Position_Enhanced.json',
            '/home/ubuntu/underwater/Data/Position_Enhanced.json',
        ]
        
        for path in possible_paths:
            if os.path.exists(path):
                with open(path, 'r') as f:
                    return json.load(f)
        
        raise FileNotFoundError("Position_Enhanced.json not found")

def parse_position(pos_str):
    """Parse position string 'x,y,z' to tuple of floats (in kilometers)"""
    try:
        parts = pos_str.strip().split(',')
        return tuple(float(p.strip()) for p in parts)
    except:
        return (0.0, 0.0, 0.0)

def extract_auv_trajectories(positions):
    """Extract AUV trajectories from positions dictionary"""
    trajectories = {}
    
    if 'auv_position' not in positions:
        return trajectories
    
    for auv_name, time_steps in positions['auv_position'].items():
        trajectory = []
        time_points = []
        
        # Sort time steps numerically
        sorted_times = sorted(time_steps.keys(), key=lambda x: int(x) if x.isdigit() else 0)
        
        for t in sorted_times:
            pos_str = time_steps[t]
            x, y, z = parse_position(pos_str)
            trajectory.append((x, y, z))
            time_points.append(int(t))
        
        if trajectory:
            trajectories[auv_name] = {
                'points': np.array(trajectory),
                'times': time_points,
                'start': trajectory[0],
                'end': trajectory[-1]
            }
    
    return trajectories

def extract_rov_positions(positions):
    """Extract ROV positions from positions dictionary"""
    rov_positions = {}
    
    if 'rov_position' not in positions:
        return rov_positions
    
    for rov_name, pos_str in positions['rov_position'].items():
        x, y, z = parse_position(pos_str)
        rov_positions[rov_name] = (x, y, z)
    
    return rov_positions

def extract_usv_position(positions):
    """Extract USV position from positions dictionary"""
    if 'usv_mc' in positions:
        return parse_position(positions['usv_mc'])
    return None

def plot_trajectories(positions, output_file=None, interactive=False):
    """Create 3D visualization of AUV trajectories and ROV positions"""
    # Extract data
    auv_trajectories = extract_auv_trajectories(positions)
    rov_positions = extract_rov_positions(positions)
    usv_position = extract_usv_position(positions)
    
    if not auv_trajectories:
        print("❌ No AUV trajectories found in position file")
        return
    
    # Create figure
    fig = plt.figure(figsize=(14, 10))
    ax = fig.add_subplot(111, projection='3d')
    
    # Color map for AUVs
    num_auvs = len(auv_trajectories)
    colors = cm.tab20(np.linspace(0, 1, max(num_auvs, 20)))
    
    # Plot AUV trajectories
    for idx, (auv_name, traj_data) in enumerate(sorted(auv_trajectories.items())):
        points = traj_data['points']
        color = colors[idx % len(colors)]
        
        # Plot trajectory line
        ax.plot(points[:, 0], points[:, 1], points[:, 2], 
               color=color, linewidth=2, alpha=0.7, label=auv_name)
        
        # Plot start point (green circle)
        start = traj_data['start']
        ax.scatter(start[0], start[1], start[2], 
                  c='green', marker='o', s=100, edgecolors='black', linewidths=1.5, zorder=5)
        
        # Plot end point (red square)
        end = traj_data['end']
        ax.scatter(end[0], end[1], end[2], 
                  c='red', marker='s', s=100, edgecolors='black', linewidths=1.5, zorder=5)
        
        # Add AUV name at start point
        ax.text(start[0], start[1], start[2], f'  {auv_name}', 
               fontsize=8, color=color, weight='bold')
    
    # Plot ROV positions
    rov_colors = {'rov_ap1': 'orange', 'rov_ap2': 'purple'}
    for rov_name, pos in sorted(rov_positions.items()):
        color = rov_colors.get(rov_name, 'gray')
        ax.scatter(pos[0], pos[1], pos[2], 
                  c=color, marker='^', s=300, edgecolors='black', linewidths=2, 
                  label=rov_name, zorder=6)
        ax.text(pos[0], pos[1], pos[2], f'  {rov_name}', 
               fontsize=10, color=color, weight='bold')
    
    # Plot USV position
    if usv_position:
        ax.scatter(usv_position[0], usv_position[1], usv_position[2], 
                  c='magenta', marker='*', s=500, edgecolors='black', linewidths=2, 
                  label='USV_MC', zorder=7)
        ax.text(usv_position[0], usv_position[1], usv_position[2], '  USV_MC', 
               fontsize=10, color='magenta', weight='bold')
    
    # Set labels and title
    ax.set_xlabel('X (kilometers)', fontsize=12, fontweight='bold')
    ax.set_ylabel('Y (kilometers)', fontsize=12, fontweight='bold')
    ax.set_zlabel('Z (kilometers)', fontsize=12, fontweight='bold')
    ax.set_title('AUV Trajectories and ROV Positions', fontsize=14, fontweight='bold', pad=20)
    
    # Set equal aspect ratio for better visualization
    # Get limits
    all_points = []
    for traj_data in auv_trajectories.values():
        all_points.append(traj_data['points'])
    if rov_positions:
        all_points.append(np.array(list(rov_positions.values())))
    if usv_position:
        all_points.append(np.array([usv_position]))
    
    if all_points:
        all_points = np.vstack(all_points)
        max_range = np.array([all_points[:, 0].max() - all_points[:, 0].min(),
                              all_points[:, 1].max() - all_points[:, 1].min(),
                              all_points[:, 2].max() - all_points[:, 2].min()]).max() / 2.0
        mid_x = (all_points[:, 0].max() + all_points[:, 0].min()) * 0.5
        mid_y = (all_points[:, 1].max() + all_points[:, 1].min()) * 0.5
        mid_z = (all_points[:, 2].max() + all_points[:, 2].min()) * 0.5
        
        ax.set_xlim(mid_x - max_range, mid_x + max_range)
        ax.set_ylim(mid_y - max_range, mid_y + max_range)
        ax.set_zlim(mid_z - max_range, mid_z + max_range)
    
    # Add legend
    ax.legend(bbox_to_anchor=(1.05, 1), loc='upper left', fontsize=9, ncol=1)
    
    # Add grid
    ax.grid(True, alpha=0.3)
    
    # Add text box with statistics
    stats_text = f"Total AUVs: {len(auv_trajectories)}\n"
    stats_text += f"ROVs: {len(rov_positions)}\n"
    if usv_position:
        stats_text += "USV: 1"
    
    ax.text2D(0.02, 0.98, stats_text, transform=ax.transAxes,
             fontsize=10, verticalalignment='top',
             bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))
    
    # Add legend for markers
    from matplotlib.lines import Line2D
    legend_elements = [
        Line2D([0], [0], marker='o', color='w', markerfacecolor='green', 
               markersize=10, label='Start', markeredgecolor='black', markeredgewidth=1.5),
        Line2D([0], [0], marker='s', color='w', markerfacecolor='red', 
               markersize=10, label='End', markeredgecolor='black', markeredgewidth=1.5),
    ]
    ax.legend(handles=legend_elements, loc='upper right', fontsize=9)
    
    # Adjust layout
    plt.tight_layout()
    
    # Save or show
    if output_file:
        plt.savefig(output_file, dpi=300, bbox_inches='tight')
        print(f"✓ Saved visualization to: {output_file}")
    elif interactive:
        plt.show()
    else:
        # Default: save to Results/images/
        try:
            from shared_result_paths import get_images_directory
            output_dir = get_images_directory(file_path=__file__)
            os.makedirs(output_dir, exist_ok=True)
            output_file = os.path.join(output_dir, 'auv_trajectories_visualization.png')
            plt.savefig(output_file, dpi=300, bbox_inches='tight')
            print(f"✓ Saved visualization to: {output_file}")
        except:
            output_file = 'auv_trajectories_visualization.png'
            plt.savefig(output_file, dpi=300, bbox_inches='tight')
            print(f"✓ Saved visualization to: {output_file}")
    
    plt.close()

def main():
    """Main function"""
    parser = argparse.ArgumentParser(
        description='Visualize AUV trajectories and ROV positions from Position_Enhanced.json'
    )
    parser.add_argument('--output', '-o', type=str, default=None,
                       help='Output file path for the visualization (e.g., plot.png)')
    parser.add_argument('--interactive', '-i', action='store_true',
                       help='Display interactive plot instead of saving')
    
    args = parser.parse_args()
    
    print("="*60)
    print("AUV and ROV Trajectory Visualization")
    print("="*60)
    
    # Load position file
    try:
        positions = load_position_file()
        print(f"✓ Successfully loaded position file")
    except Exception as e:
        print(f"❌ Error loading position file: {e}")
        sys.exit(1)
    
    # Create visualization
    try:
        plot_trajectories(positions, output_file=args.output, interactive=args.interactive)
        print("✓ Visualization complete!")
    except Exception as e:
        print(f"❌ Error creating visualization: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == '__main__':
    main()

