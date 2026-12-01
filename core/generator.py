import random
from core.board import (
    grid_size,
    box_size,
    create_empty_grid,
    digit_to_bitmask,
    bitmask_to_digits,
    is_singleton_bitmask,
)
from core.csp_model import (
    build_neighbors_and_arcs,
    initialize_domains,
    domains_to_grid,
)
from core.ac3 import run_ac3
from core.backtracking import select_unassigned_variable_mrv, is_assignment_complete, validate_user_puzzle


# Number of empty cells to remove per difficulty level
difficulty_empty_cells = {
    "Easy": 36,          # 45 given clues (typically solved purely by AC-3)
    "Intermediate": 46,  # 35 given clues
    "Hard": 54,          # 27 given clues (exercises AC-3 + Backtracking)
}


def _randomized_backtrack_fill(domains_bitmask_map, neighbors_map, binary_arcs):
    """
    Fills a Sudoku board completely using Backtracking + MRV + AC-3 with randomized
    value ordering so every generated board is unique and valid.
    """
    if is_assignment_complete(domains_bitmask_map):
        return domains_bitmask_map

    selected_cell = select_unassigned_variable_mrv(domains_bitmask_map)
    candidate_digits = bitmask_to_digits(domains_bitmask_map[selected_cell])
    random.shuffle(candidate_digits)

    for candidate_digit in candidate_digits:
        branched_domains = domains_bitmask_map.copy()
        branched_domains[selected_cell] = digit_to_bitmask(candidate_digit)

        is_consistent, _, _ = run_ac3(
            branched_domains, neighbors_map=neighbors_map, binary_arcs=binary_arcs
        )
        if is_consistent:
            completed = _randomized_backtrack_fill(
                branched_domains, neighbors_map, binary_arcs
            )
            if completed is not None:
                return completed

    return None


def generate_complete_valid_board():
    """
    Generates a full, valid 9x9 Sudoku solution grid:
    1. Fills the three independent diagonal 3x3 boxes with random permutations of 1..9.
    2. Uses randomized Backtracking + AC-3 to complete the remaining 54 cells.
    """
    grid = create_empty_grid()
    for box_start in range(0, grid_size, box_size):
        digits = list(range(1, grid_size + 1))
        random.shuffle(digits)
        index = 0
        for row_offset in range(box_size):
            for column_offset in range(box_size):
                grid[box_start + row_offset][box_start + column_offset] = digits[index]
                index += 1

    neighbors_map, binary_arcs = build_neighbors_and_arcs()
    domains_bitmask_map = initialize_domains(grid, apply_initial_reduction=True)
    completed_domains = _randomized_backtrack_fill(
        domains_bitmask_map, neighbors_map, binary_arcs
    )
    return domains_to_grid(completed_domains)


def generate_random_puzzle(difficulty_level="Easy"):
    """
    Generates a random, guaranteed-solvable Sudoku puzzle for the chosen difficulty
    ('Easy', 'Intermediate', or 'Hard'):
    1. Builds a complete valid 9x9 solution using Backtracking.
    2. Removes cells at random while verifying solvability via Backtracking.
    Returns (puzzle_grid, solution_grid).
    """
    cells_to_remove = difficulty_empty_cells.get(difficulty_level, 36)
    solution_grid = generate_complete_valid_board()
    puzzle_grid = [row[:] for row in solution_grid]

    all_positions = [
        (row_index, column_index)
        for row_index in range(grid_size)
        for column_index in range(grid_size)
    ]
    random.shuffle(all_positions)

    removed_count = 0
    for row_index, column_index in all_positions:
        if removed_count >= cells_to_remove:
            break

        backup_value = puzzle_grid[row_index][column_index]
        puzzle_grid[row_index][column_index] = 0

        # Confirm with Backtracking that the puzzle remains valid and solvable
        is_solvable, _, _ = validate_user_puzzle(puzzle_grid)
        if is_solvable:
            removed_count += 1
        else:
            puzzle_grid[row_index][column_index] = backup_value

    return puzzle_grid, solution_grid