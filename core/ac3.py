from collections import deque
from core.board import (
    grid_size,
    digit_to_bitmask,
    bitmask_to_digits,
    is_singleton_bitmask,
    bitmask_to_single_digit,
)
from core.csp_model import (
    build_neighbors_and_arcs,
    initialize_domains,
    domains_to_grid,
)


def revise_arc(domains_bitmask_map, source_cell, target_cell):
    """
    Implements REVISE(csp, Xi, Xj) from the lecture:
    Checks every candidate digit x in D(source_cell). If there is no consistent
    digit y in D(target_cell) with x != y, removes x from D(source_cell).
    Returns:
        (was_revised, removed_digits_list)
    """
    was_revised = False
    removed_digits = []

    source_domain_mask = domains_bitmask_map[source_cell]
    target_domain_mask = domains_bitmask_map[target_cell]

    for candidate_digit in bitmask_to_digits(source_domain_mask):
        candidate_mask = digit_to_bitmask(candidate_digit)
        # Check if target_cell has at least one allowed digit different from candidate_digit
        consistent_target_mask = target_domain_mask & (~candidate_mask)

        if consistent_target_mask == 0:
            # No supporting value y in D(target_cell) satisfies x != y; delete x from D(source_cell)
            domains_bitmask_map[source_cell] &= ~candidate_mask
            removed_digits.append(candidate_digit)
            was_revised = True

    return was_revised, removed_digits


def run_ac3(domains_bitmask_map, neighbors_map=None, binary_arcs=None, parent_arc=None):
    """
    Runs the AC-3 constraint propagation algorithm on domains_bitmask_map in place.
    Enforces arc consistency across all arcs until the queue is empty or an inconsistency
    (empty domain) is detected.
    Returns:
        (is_consistent, revision_history, stats)
    """
    if neighbors_map is None or binary_arcs is None:
        neighbors_map, binary_arcs = build_neighbors_and_arcs()

    arcs_queue = deque(binary_arcs)
    queued_arcs_set = set(binary_arcs)

    # Track which parent arc caused each cell's latest reduction (for building the AC log/tree)
    last_cause_for_cell = {}
    if parent_arc is not None:
        for cell in domains_bitmask_map:
            last_cause_for_cell[cell] = parent_arc

    revision_history = []
    arcs_checked_count = 0
    arcs_revised_count = 0
    values_pruned_count = 0

    while arcs_queue:
        source_cell, target_cell = arcs_queue.popleft()
        queued_arcs_set.discard((source_cell, target_cell))
        arcs_checked_count += 1

        domain_before_list = bitmask_to_digits(domains_bitmask_map[source_cell])
        was_revised, removed_digits = revise_arc(domains_bitmask_map, source_cell, target_cell)

        if was_revised:
            arcs_revised_count += 1
            values_pruned_count += len(removed_digits)

            updated_mask = domains_bitmask_map[source_cell]
            domain_after_list = bitmask_to_digits(updated_mask)
            became_singleton = is_singleton_bitmask(updated_mask)
            assigned_digit = bitmask_to_single_digit(updated_mask) if became_singleton else 0

            # If any variable's domain becomes empty, the CSP has no valid solution
            if updated_mask == 0:
                revision_entry = {
                    "step_number": len(revision_history) + 1,
                    "arc": (source_cell, target_cell),
                    "source_cell": source_cell,
                    "target_cell": target_cell,
                    "removed_digits": removed_digits,
                    "domain_before": domain_before_list,
                    "domain_after": domain_after_list,
                    "became_singleton": False,
                    "assigned_digit": 0,
                    "caused_by_arc": last_cause_for_cell.get(target_cell, parent_arc),
                    "added_arcs": [],
                }
                revision_history.append(revision_entry)
                stats = {
                    "arcs_checked": arcs_checked_count,
                    "arcs_revised": arcs_revised_count,
                    "values_pruned": values_pruned_count,
                }
                return False, revision_history, stats

            # Re-enqueue (Xk, Xi) for all neighbors Xk of Xi except Xj
            added_arcs = []
            for neighbor_cell in sorted(neighbors_map[source_cell]):
                if neighbor_cell != target_cell:
                    neighbor_arc = (neighbor_cell, source_cell)
                    if neighbor_arc not in queued_arcs_set:
                        arcs_queue.append(neighbor_arc)
                        queued_arcs_set.add(neighbor_arc)
                        added_arcs.append(neighbor_arc)

            # Record this revision node for the Arc Consistency log/tree and GUI animation
            revision_entry = {
                "step_number": len(revision_history) + 1,
                "arc": (source_cell, target_cell),
                "source_cell": source_cell,
                "target_cell": target_cell,
                "removed_digits": removed_digits,
                "domain_before": domain_before_list,
                "domain_after": domain_after_list,
                "became_singleton": became_singleton,
                "assigned_digit": assigned_digit,
                "caused_by_arc": last_cause_for_cell.get(target_cell, parent_arc),
                "added_arcs": added_arcs,
            }
            revision_history.append(revision_entry)
            last_cause_for_cell[source_cell] = (source_cell, target_cell)

    stats = {
        "arcs_checked": arcs_checked_count,
        "arcs_revised": arcs_revised_count,
        "values_pruned": values_pruned_count,
    }
    return True, revision_history, stats


def update_grid_from_singletons(sudoku_grid, domains_bitmask_map):
    """
    Assigns every cell whose domain has shrunk to a single value onto sudoku_grid.
    Returns the count of newly filled cells during this pass.
    """
    newly_filled_count = 0
    for (row_index, column_index), domain_bitmask in domains_bitmask_map.items():
        if sudoku_grid[row_index][column_index] == 0 and is_singleton_bitmask(domain_bitmask):
            sudoku_grid[row_index][column_index] = bitmask_to_single_digit(domain_bitmask)
            newly_filled_count += 1
    return newly_filled_count


def is_board_completely_filled(sudoku_grid):
    """Returns True if all 81 cells in sudoku_grid contain a non-zero digit (1..9)."""
    for row_index in range(grid_size):
        for column_index in range(grid_size):
            if sudoku_grid[row_index][column_index] == 0:
                return False
    return True


def solve_with_arc_consistency(initial_sudoku_grid):
    """
    Executes the full iterative Arc Consistency workflow specified in Section 2.3:
    1. Initial Domain Reduction from pre-filled clues.
    2. Iteratively apply AC-3 across all arcs.
    3. Update Sudoku grid for every singleton domain.
    4. Repeat until no more changes occur or the entire board is filled.
    Returns a result dictionary containing:
        - is_consistent: False if contradiction found, True otherwise
        - is_solved: True if all 81 cells were filled purely by AC-3
        - solved_grid: 9x9 integer grid with all singleton assignments applied
        - domains_bitmask_map: final 81 domain bitmasks
        - revision_history: ordered list of all AC-3 revision steps for log/tree display
        - stats: total passes, arcs checked, arcs revised, and values pruned
    """
    working_grid = [row[:] for row in initial_sudoku_grid]
    neighbors_map, binary_arcs = build_neighbors_and_arcs()

    domains_bitmask_map = initialize_domains(working_grid, apply_initial_reduction=True)
    if domains_bitmask_map is None:
        return {
            "is_consistent": False,
            "is_solved": False,
            "solved_grid": working_grid,
            "domains_bitmask_map": None,
            "revision_history": [],
            "stats": {"passes": 0, "arcs_checked": 0, "arcs_revised": 0, "values_pruned": 0},
        }

    # Record any singletons already created by initial clue reduction
    update_grid_from_singletons(working_grid, domains_bitmask_map)

    all_revisions = []
    total_passes = 0
    total_arcs_checked = 0
    total_arcs_revised = 0
    total_values_pruned = 0

    while not is_board_completely_filled(working_grid):
        total_passes += 1
        is_consistent, pass_revisions, pass_stats = run_ac3(
            domains_bitmask_map, neighbors_map, binary_arcs
        )

        # Re-number steps continuously across passes
        for entry in pass_revisions:
            entry["step_number"] = len(all_revisions) + 1
            all_revisions.append(entry)

        total_arcs_checked += pass_stats["arcs_checked"]
        total_arcs_revised += pass_stats["arcs_revised"]
        total_values_pruned += pass_stats["values_pruned"]

        if not is_consistent:
            return {
                "is_consistent": False,
                "is_solved": False,
                "solved_grid": working_grid,
                "domains_bitmask_map": domains_bitmask_map,
                "revision_history": all_revisions,
                "stats": {
                    "passes": total_passes,
                    "arcs_checked": total_arcs_checked,
                    "arcs_revised": total_arcs_revised,
                    "values_pruned": total_values_pruned,
                },
            }

        newly_filled_cells = update_grid_from_singletons(working_grid, domains_bitmask_map)

        # Stop if a full pass produced neither domain revisions nor new cell assignments
        if len(pass_revisions) == 0 and newly_filled_cells == 0:
            break

    # Sync final grid with any remaining singleton masks
    final_grid = domains_to_grid(domains_bitmask_map)
    solved_completely = is_board_completely_filled(final_grid)

    return {
        "is_consistent": True,
        "is_solved": solved_completely,
        "solved_grid": final_grid,
        "domains_bitmask_map": domains_bitmask_map,
        "revision_history": all_revisions,
        "stats": {
            "passes": total_passes,
            "arcs_checked": total_arcs_checked,
            "arcs_revised": total_arcs_revised,
            "values_pruned": total_values_pruned,
        },
    }