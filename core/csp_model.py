from core.board import (
    grid_size,
    box_size,
    all_digits_bitmask,
    digit_to_bitmask,
    bitmask_to_digits,
    is_singleton_bitmask,
    bitmask_to_single_digit,
    build_unit_bitmasks,
)


def get_all_variables():
    """
    Returns all 81 Sudoku variables as (row_index, column_index) tuples:
    [(0, 0), (0, 1), ..., (8, 8)].
    """
    variables = []
    for row_index in range(grid_size):
        for column_index in range(grid_size):
            variables.append((row_index, column_index))
    return variables


def build_neighbors_and_arcs():
    """
    Builds the Sudoku constraint graph following the lab specification:
    - For each row, creates binary arcs between all pairs of cells in that row.
    - For each column, creates binary arcs between all pairs of cells in that column.
    - For each 3x3 subgrid, creates binary arcs between all pairs of cells in that subgrid.
    Returns:
        neighbors_map: dict mapping each cell (r, c) to a set of its 20 connected peer cells.
        binary_arcs: list of all 1,620 directed binary constraint pairs ((r1, c1), (r2, c2)).
    """
    variables = get_all_variables()
    neighbors_map = {cell: set() for cell in variables}

    # 1. Add row constraints (all pairs in each row)
    for row_index in range(grid_size):
        row_cells = [(row_index, column_index) for column_index in range(grid_size)]
        for first_cell in row_cells:
            for second_cell in row_cells:
                if first_cell != second_cell:
                    neighbors_map[first_cell].add(second_cell)

    # 2. Add column constraints (all pairs in each column)
    for column_index in range(grid_size):
        column_cells = [(row_index, column_index) for row_index in range(grid_size)]
        for first_cell in column_cells:
            for second_cell in column_cells:
                if first_cell != second_cell:
                    neighbors_map[first_cell].add(second_cell)

    # 3. Add 3x3 subgrid constraints (all pairs in each 3x3 box)
    for box_start_row in range(0, grid_size, box_size):
        for box_start_column in range(0, grid_size, box_size):
            box_cells = [
                (box_start_row + row_offset, box_start_column + column_offset)
                for row_offset in range(box_size)
                for column_offset in range(box_size)
            ]
            for first_cell in box_cells:
                for second_cell in box_cells:
                    if first_cell != second_cell:
                        neighbors_map[first_cell].add(second_cell)

    # Build the complete list of directed arcs (Xi, Xj)
    binary_arcs = []
    for source_cell in variables:
        for target_cell in sorted(neighbors_map[source_cell]):
            binary_arcs.append((source_cell, target_cell))

    return neighbors_map, binary_arcs


def initialize_domains(sudoku_grid, apply_initial_reduction=True):
    """
    Initializes the domain bitmask for every cell in the 9x9 grid:
    - Pre-filled cells get a singleton bitmask for their fixed digit (e.g., 5 -> 0b000010000).
    - Empty cells get all_digits_bitmask (0b111111111 representing [1..9]).
    - If apply_initial_reduction is True, removes digits of pre-filled peers from empty
      cells' domains (node/initial consistency before running AC-3).
    Returns:
        domains_bitmask_map: dict mapping (row_index, column_index) -> 9-bit integer mask,
        or None if the initial board already contains duplicate conflicts.
    """
    # Validate that the given clues do not already violate row/column/box constraints
    if build_unit_bitmasks(sudoku_grid) is None:
        return None

    domains_bitmask_map = {}
    for row_index in range(grid_size):
        for column_index in range(grid_size):
            cell_value = sudoku_grid[row_index][column_index]
            if cell_value != 0:
                domains_bitmask_map[(row_index, column_index)] = digit_to_bitmask(cell_value)
            else:
                domains_bitmask_map[(row_index, column_index)] = all_digits_bitmask

    # Perform initial domain reduction from pre-filled cells to their peers
    if apply_initial_reduction:
        neighbors_map, _ = build_neighbors_and_arcs()
        for row_index in range(grid_size):
            for column_index in range(grid_size):
                cell_value = sudoku_grid[row_index][column_index]
                if cell_value != 0:
                    fixed_digit_mask = digit_to_bitmask(cell_value)
                    for peer_cell in neighbors_map[(row_index, column_index)]:
                        if sudoku_grid[peer_cell[0]][peer_cell[1]] == 0:
                            domains_bitmask_map[peer_cell] &= ~fixed_digit_mask
                            # If any empty cell loses all possible digits, the board is unsolvable
                            if domains_bitmask_map[peer_cell] == 0:
                                return None

    return domains_bitmask_map


def domains_to_grid(domains_bitmask_map):
    """
    Converts the current domains_bitmask_map back into a standard 9x9 integer grid
    for GUI rendering or terminal display:
    - Cells with a singleton domain get that digit (1..9).
    - Cells with multiple candidates remaining get 0.
    """
    updated_grid = [[0 for _ in range(grid_size)] for _ in range(grid_size)]
    for (row_index, column_index), domain_bitmask in domains_bitmask_map.items():
        if is_singleton_bitmask(domain_bitmask):
            updated_grid[row_index][column_index] = bitmask_to_single_digit(domain_bitmask)
    return updated_grid


def domains_to_readable_lists(domains_bitmask_map):
    """
    Converts all 81 bitmask domains into human-readable lists of integers (e.g., [1, 4, 9])
    so the GUI and Arc Consistency trace logs can display candidate numbers clearly.
    """
    readable_domains = {}
    for cell, domain_bitmask in domains_bitmask_map.items():
        readable_domains[cell] = bitmask_to_digits(domain_bitmask)
    return readable_domains