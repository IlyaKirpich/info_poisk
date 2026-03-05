import sys
from dataclasses import dataclass
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


@dataclass
class FrequencyData:
    values: list[int]
    
    @property
    def sorted_desc(self) -> list[int]:
        return sorted(self.values, reverse=True)
    
    @property
    def ranks(self) -> np.ndarray:
        return np.arange(1, len(self.values) + 1, dtype=float)
    
    @property
    def frequencies(self) -> np.ndarray:
        return np.array(self.sorted_desc, dtype=float)
    
    @property
    def zipf_constant(self) -> float:
        return float(self.sorted_desc[0]) if self.values else 0.0


def parse_frequency_file(filepath: Path) -> FrequencyData:
    frequencies = []
    
    try:
        with open(filepath, 'r', encoding='utf-8') as file:
            for line_num, line in enumerate(file, 1):
                parts = line.strip().split('\t')
                if len(parts) == 2:
                    try:
                        frequencies.append(int(parts[1]))
                    except ValueError:
                        print(f"Warning: Invalid number at line {line_num}")
    except FileNotFoundError:
        print(f"Error: File '{filepath}' not found")
        sys.exit(1)
    
    return FrequencyData(frequencies)


def create_zipf_plot(data: FrequencyData) -> tuple[plt.Figure, plt.Axes]:
    c = data.zipf_constant
    zipf_ideal = c / data.ranks
    
    fig, ax = plt.subplots(figsize=(12, 8))
    
    ax.loglog(
        data.ranks, data.frequencies,
        color='#2E86AB', linewidth=1.2,
        label='Observed frequency', alpha=0.9
    )
    
    ax.loglog(
        data.ranks, zipf_ideal,
        color='#A23B72', linestyle='--', linewidth=2,
        label=f'Zipf\'s law: f = {c:.0f}/r'
    )
    
    ax.set_xlabel('Rank (log₁₀ scale)', fontsize=11, fontweight='semibold')
    ax.set_ylabel('Frequency (log₁₀ scale)', fontsize=11, fontweight='semibold')
    ax.set_title('Term Frequency Distribution: Zipf\'s Law Analysis', 
                 fontsize=14, fontweight='bold', pad=15)
    ax.legend(loc='upper right', framealpha=0.95, fontsize=10)
    ax.grid(True, alpha=0.25, linestyle='--', linewidth=0.5)
    
    return fig, ax


def print_statistics(data: FrequencyData) -> None:
    if not data.values:
        print("No frequency data to analyze")
        return
    
    stats = {
        'Total unique terms': len(data.values),
        'Maximum frequency': data.sorted_desc[0],
        'Minimum frequency': data.sorted_desc[-1],
        'Median frequency': np.median(data.frequencies),
        'Mean frequency': np.mean(data.frequencies),
    }
    
    print("\n" + "="*50)
    print("FREQUENCY DISTRIBUTION STATISTICS")
    print("="*50)
    for key, value in stats.items():
        print(f"{key:<20}: {value:>12,.0f}")
    print("="*50)


def main(input_file: str, output_image: str) -> None:
    data = parse_frequency_file(Path(input_file))
    
    if not data.values:
        print("Error: No valid frequency data found")
        sys.exit(1)
    
    figure, _ = create_zipf_plot(data)
    figure.tight_layout()
    figure.savefig(output_image, dpi=150, bbox_inches='tight')
    
    print(f"\n✓ Plot successfully saved to: {output_image}")
    print_statistics(data)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        print(f"\nUsage: {sys.argv[0]} <frequency_file> <output_image.png>")
        print("\nArguments:")
        print("  frequency_file    : Path to tab-separated file with term frequencies")
        print("  output_image.png  : Path where the plot will be saved")
        print("\nExample:")
        print(f"  {sys.argv[0]} frequencies.txt zipf_plot.png")
        sys.exit(1)
    
    main(sys.argv[1], sys.argv[2])