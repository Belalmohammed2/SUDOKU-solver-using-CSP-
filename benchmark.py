import os
import sys

# Ensure project root is importable when running directly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.board import grid_size
from core.generator import generate_random_puzzle
from core.backtracking import solve_sudoku_csp


def run_benchmark(puzzles_per_level=20):
    difficulties = ["Easy", "Intermediate", "Hard"]
    print(f"Benchmarking {puzzles_per_level} random solvable puzzles per difficulty...\n")

    header = (
        "| Difficulty | Avg Clues | Pure AC-3 Solved | Avg Nodes | Avg Backtracks | "
        "Avg Arcs Checked | Avg Values Pruned | Avg Solve Time (ms) |"
    )
    divider = "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |"
    print(header)
    print(divider)

    for level in difficulties:
        total_clues = 0
        pure_ac3_count = 0
        total_nodes = 0
        total_backtracks = 0
        total_arcs_checked = 0
        total_values_pruned = 0
        total_time_ms = 0.0

        for _ in range(puzzles_per_level):
            puzzle_grid, _ = generate_random_puzzle(level)
            clues = sum(
                1
                for r in range(grid_size)
                for c in range(grid_size)
                if puzzle_grid[r][c] != 0
            )
            result = solve_sudoku_csp(puzzle_grid, record_trace=False)
            stats = result["stats"]

            total_clues += clues
            if stats["solved_purely_by_ac3"]:
                pure_ac3_count += 1
            total_nodes += stats["nodes_explored"]
            total_backtracks += stats["backtracks"]
            total_arcs_checked += stats["arcs_checked"]
            total_values_pruned += stats["values_pruned"]
            total_time_ms += stats["solve_time_ms"]

        avg_clues = total_clues / puzzles_per_level
        avg_nodes = total_nodes / puzzles_per_level
        avg_backtracks = total_backtracks / puzzles_per_level
        avg_arcs = total_arcs_checked / puzzles_per_level
        avg_pruned = total_values_pruned / puzzles_per_level
        avg_time = total_time_ms / puzzles_per_level

        print(
            f"| **{level}** | {avg_clues:.1f} | {pure_ac3_count}/{puzzles_per_level} | "
            f"{avg_nodes:.2f} | {avg_backtracks:.2f} | {avg_arcs:.1f} | "
            f"{avg_pruned:.1f} | **{avg_time:.2f} ms** |"
        )


if __name__ == "__main__":
    run_benchmark(puzzles_per_level=20)