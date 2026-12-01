# Constants for standard 9x9 Sudoku dimensions
grid_size = 9
box_size = 3
total_cells = 81
all_digits_bitmask = 0b111111111  # 511 in decimal: bits 0..8 represent digits 1..9


def digit_to_bitmask(digit_value):
    """Converts a single digit (1..9) into a 9-bit integer mask (e.g., 4 -> 0b000001000)."""
    return 1 << (digit_value - 1)


def bitmask_to_digits(domain_bitmask):
    """Converts a 9-bit domain mask back into a sorted list of allowed integers [1..9]."""
    allowed_digits = []
    for digit_value in range(1, grid_size + 1):
        if domain_bitmask & digit_to_bitmask(digit_value):
            allowed_digits.append(digit_value)
    return allowed_digits


def is_singleton_bitmask(domain_bitmask):
    """Returns True if the domain bitmask has exactly one possible digit remaining."""
    return domain_bitmask != 0 and (domain_bitmask & (domain_bitmask - 1)) == 0


def bitmask_to_single_digit(domain_bitmask):
    """Extracts the integer value (1..9) from a singleton bitmask, or returns 0 if not singleton."""
    if not is_singleton_bitmask(domain_bitmask):
        return 0
    return domain_bitmask.bit_length()


def get_box_index(row_index, column_index):
    """Returns the 3x3 subgrid index (0..8) for a given (row_index, column_index)."""
    return (row_index // box_size) * box_size + (column_index // box_size)


def create_empty_grid():
    """Creates an empty 9x9 Sudoku grid filled with 0s."""
    return [[0 for _ in range(grid_size)] for _ in range(grid_size)]


def build_unit_bitmasks(sudoku_grid):
    """
    Scans a 9x9 grid and builds three 9-element bitmask arrays tracking which digits
    are already placed in each row, column, and 3x3 box.
    Returns (row_bitmasks, column_bitmasks, box_bitmasks) or None if the grid already violates rules.
    """
    row_bitmasks = [0] * grid_size
    column_bitmasks = [0] * grid_size
    box_bitmasks = [0] * grid_size

    for row_index in range(grid_size):
        for column_index in range(grid_size):
            cell_value = sudoku_grid[row_index][column_index]
            if cell_value == 0:
                continue

            if not (1 <= cell_value <= 9):
                return None

            digit_mask = digit_to_bitmask(cell_value)
            box_index = get_box_index(row_index, column_index)

            # Check if this digit already exists in the same row, column, or 3x3 box
            if (row_bitmasks[row_index] & digit_mask) or \
               (column_bitmasks[column_index] & digit_mask) or \
               (box_bitmasks[box_index] & digit_mask):
                return None

            row_bitmasks[row_index] |= digit_mask
            column_bitmasks[column_index] |= digit_mask
            box_bitmasks[box_index] |= digit_mask

    return row_bitmasks, column_bitmasks, box_bitmasks


def check_move_constraints(sudoku_grid, row_index, column_index, candidate_digit):
    """
    Checks whether placing candidate_digit (1..9) at (row_index, column_index)
    is valid without modifying the grid.
    Returns (is_valid_move, violated_constraints, conflicting_cells)
    so the GUI (including Bonus interactive mode) can highlight exact conflicts.
    """
    violated_constraints = []
    conflicting_cells = []

    # 1. Check row constraint
    for check_column in range(grid_size):
        if check_column != column_index and sudoku_grid[row_index][check_column] == candidate_digit:
            if "Row" not in violated_constraints:
                violated_constraints.append("Row")
            conflicting_cells.append((row_index, check_column))

    # 2. Check column constraint
    for check_row in range(grid_size):
        if check_row != row_index and sudoku_grid[check_row][column_index] == candidate_digit:
            if "Column" not in violated_constraints:
                violated_constraints.append("Column")
            conflicting_cells.append((check_row, column_index))

    # 3. Check 3x3 subgrid constraint
    box_start_row = (row_index // box_size) * box_size
    box_start_column = (column_index // box_size) * box_size
    for check_row in range(box_start_row, box_start_row + box_size):
        for check_column in range(box_start_column, box_start_column + box_size):
            if (check_row != row_index or check_column != column_index) and \
               sudoku_grid[check_row][check_column] == candidate_digit:
                if "3x3 Subgrid" not in violated_constraints:
                    violated_constraints.append("3x3 Subgrid")
                if (check_row, check_column) not in conflicting_cells:
                    conflicting_cells.append((check_row, check_column))

    is_valid_move = (len(violated_constraints) == 0)
    return is_valid_move, violated_constraints, conflicting_cells


def get_valid_digits_for_cell(sudoku_grid, row_index, column_index):
    """Returns a list of valid digits (1..9) that can legally be placed in (row_index, column_index)."""
    unit_masks = build_unit_bitmasks(sudoku_grid)
    if unit_masks is None:
        return []

    row_bitmasks, column_bitmasks, box_bitmasks = unit_masks
    box_index = get_box_index(row_index, column_index)
    used_digits_mask = row_bitmasks[row_index] | column_bitmasks[column_index] | box_bitmasks[box_index]
    legal_digits_mask = (~used_digits_mask) & all_digits_bitmask
    return bitmask_to_digits(legal_digits_mask)


def print_sudoku_grid(sudoku_grid):
    """Prints the 9x9 Sudoku board cleanly in the terminal for debugging."""
    horizontal_divider = "+-------+-------+-------+"
    for row_index in range(grid_size):
        if row_index % box_size == 0:
            print(horizontal_divider)
        row_tokens = []
        for column_index in range(grid_size):
            if column_index % box_size == 0:
                row_tokens.append("|")
            cell_value = sudoku_grid[row_index][column_index]
            row_tokens.append(str(cell_value) if cell_value != 0 else ".")
        row_tokens.append("|")
        print(" ".join(row_tokens))
    print(horizontal_divider)