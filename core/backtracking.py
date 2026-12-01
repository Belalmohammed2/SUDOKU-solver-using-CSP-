import time
from core.board import (
    grid_size,
    digit_to_bitmask,
    bitmask_to_digits,
    is_singleton_bitmask,
)
from core.csp_model import (
    build_neighbors_and_arcs,
    domains_to_grid,
)
from core.ac3 import run_ac3, solve_with_arc_consistency


def is_assignment_complete(domains_bitmask_map):
    """Returns True when every cell's domain has narrowed down to a single digit."""
    for domain_bitmask in domains_bitmask_map.values():
        if not is_singleton_bitmask(domain_bitmask):
            return False
    return True


def select_unassigned_variable_mrv(domains_bitmask_map):
    """
    Implements SELECT-UNASSIGNED-VARIABLE using the Minimum Remaining Values (MRV) heuristic:
    Picks the unassigned cell (more than 1 candidate) with the fewest legal digits remaining.
    """
    best_cell = None
    minimum_domain_size = grid_size + 1

    for cell in sorted(domains_bitmask_map.keys()):
        domain_mask = domains_bitmask_map[cell]
        domain_size = domain_mask.bit_count()
        if 1 < domain_size < minimum_domain_size:
            minimum_domain_size = domain_size
            best_cell = cell

    return best_cell


def backtrack_with_inference(
    domains_bitmask_map,
    neighbors_map,
    binary_arcs,
    search_stats,
    trace_history=None,
    record_trace=False,
    search_depth=0,
):
    """
    Implements BACKTRACK(assignment, csp) with AC-3 inference:
    - Records search guesses (with nesting depth), forward AC-3 propagations,
      dead-end conflicts, and explicit backtrack undo steps so the GUI animation
      always stays synchronized with the actual search state.
    """
    if is_assignment_complete(domains_bitmask_map):
        return domains_bitmask_map

    selected_cell = select_unassigned_variable_mrv(domains_bitmask_map)
    candidate_digits = bitmask_to_digits(domains_bitmask_map[selected_cell])
    grid_before_guess = domains_to_grid(domains_bitmask_map) if record_trace else None

    for candidate_digit in candidate_digits:
        search_stats["nodes_explored"] += 1
        branched_domains = domains_bitmask_map.copy()
        branched_domains[selected_cell] = digit_to_bitmask(candidate_digit)

        if record_trace and trace_history is not None:
            trace_history.append({
                "step_number": len(trace_history) + 1,
                "event_type": "guess",
                "search_depth": search_depth,
                "arc": (selected_cell, selected_cell),
                "source_cell": selected_cell,
                "target_cell": selected_cell,
                "removed_digits": [d for d in candidate_digits if d != candidate_digit],
                "domain_before": candidate_digits,
                "domain_after": [candidate_digit],
                "became_singleton": True,
                "assigned_digit": candidate_digit,
                "caused_by_arc": None,
                "grid_snapshot": domains_to_grid(branched_domains),
            })

        # Propagate this guess to all connected cells using AC-3
        is_consistent, pass_revisions, pass_stats = run_ac3(
            branched_domains,
            neighbors_map=neighbors_map,
            binary_arcs=binary_arcs,
            parent_arc=(selected_cell, selected_cell),
        )
        search_stats["arcs_checked"] += pass_stats["arcs_checked"]
        search_stats["arcs_revised"] += pass_stats["arcs_revised"]
        search_stats["values_pruned"] += pass_stats["values_pruned"]

        if record_trace and trace_history is not None:
            for entry in pass_revisions:
                entry["step_number"] = len(trace_history) + 1
                entry["event_type"] = "ac3_revision"
                entry["search_depth"] = search_depth
                trace_history.append(entry)

        if is_consistent:
            solution_domains = backtrack_with_inference(
                branched_domains,
                neighbors_map,
                binary_arcs,
                search_stats,
                trace_history=trace_history,
                record_trace=record_trace,
                search_depth=search_depth + 1,
            )
            if solution_domains is not None:
                return solution_domains

        # Either AC-3 hit an empty domain (dead end) or deeper recursion failed -> backtrack
        search_stats["backtracks"] += 1
        if record_trace and trace_history is not None:
            failure_reason = (
                "AC-3 empty domain conflict"
                if not is_consistent
                else "Deeper search branch failed"
            )
            trace_history.append({
                "step_number": len(trace_history) + 1,
                "event_type": "backtrack",
                "search_depth": search_depth,
                "arc": (selected_cell, selected_cell),
                "source_cell": selected_cell,
                "target_cell": selected_cell,
                "removed_digits": [],
                "domain_before": [candidate_digit],
                "domain_after": candidate_digits,
                "became_singleton": False,
                "assigned_digit": 0,
                "caused_by_arc": None,
                "failure_reason": failure_reason,
                "grid_snapshot": grid_before_guess,
            })

    return None


def solve_sudoku_csp(initial_sudoku_grid, record_trace=True):
    """
    Full hybrid CSP solver:
    1. Runs solve_with_arc_consistency() first (initial reduction + iterative AC-3 + singleton grid updates).
    2. If AC-3 alone solves the board, returns immediately with 0 backtracks.
    3. Otherwise finishes the remaining unassigned cells using Backtracking + MRV + AC-3 inference.
    """
    start_time = time.perf_counter()
    working_grid = [row[:] for row in initial_sudoku_grid]

    # Step 1: Run pure Arc Consistency solver from Milestone 2
    ac3_result = solve_with_arc_consistency(working_grid)
    ac3_stats = ac3_result["stats"]

    search_stats = {
        "nodes_explored": 0,
        "backtracks": 0,
        "arcs_checked": ac3_stats["arcs_checked"],
        "arcs_revised": ac3_stats["arcs_revised"],
        "values_pruned": ac3_stats["values_pruned"],
        "solved_purely_by_ac3": ac3_result["is_solved"],
        "solve_time_ms": 0.0,
    }
    trace_history = []

    if record_trace:
        for entry in ac3_result["revision_history"]:
            entry["step_number"] = len(trace_history) + 1
            entry["event_type"] = "ac3_revision"
            entry["search_depth"] = 0
            trace_history.append(entry)

    if not ac3_result["is_consistent"]:
        search_stats["solve_time_ms"] = (time.perf_counter() - start_time) * 1000.0
        return {
            "is_solvable": False,
            "solved_grid": working_grid,
            "revision_history": trace_history,
            "stats": search_stats,
        }

    # If pure AC-3 already filled all 81 cells, no backtracking is needed
    if ac3_result["is_solved"]:
        search_stats["solve_time_ms"] = (time.perf_counter() - start_time) * 1000.0
        return {
            "is_solvable": True,
            "solved_grid": ac3_result["solved_grid"],
            "revision_history": trace_history,
            "stats": search_stats,
        }

    # Step 2: Finish remaining cells using Backtracking + MRV + AC-3
    neighbors_map, binary_arcs = build_neighbors_and_arcs()
    solution_domains = backtrack_with_inference(
        ac3_result["domains_bitmask_map"],
        neighbors_map,
        binary_arcs,
        search_stats,
        trace_history=trace_history,
        record_trace=record_trace,
        search_depth=0,
    )

    search_stats["solve_time_ms"] = (time.perf_counter() - start_time) * 1000.0

    if solution_domains is None:
        return {
            "is_solvable": False,
            "solved_grid": working_grid,
            "revision_history": trace_history,
            "stats": search_stats,
        }

    return {
        "is_solvable": True,
        "solved_grid": domains_to_grid(solution_domains),
        "revision_history": trace_history,
        "stats": search_stats,
    }


def validate_user_puzzle(user_sudoku_grid):
    """
    Validates a user-entered Sudoku board for Mode 2:
    1. Checks that at least one cell is filled and no duplicate digits exist in rows/cols/boxes.
    2. Runs the CSP solver to confirm the puzzle has at least one valid solution.
    Returns (is_valid_and_solvable, message, solved_grid_or_none).
    """
    filled_clues_count = sum(
        1
        for row_index in range(grid_size)
        for column_index in range(grid_size)
        if user_sudoku_grid[row_index][column_index] != 0
    )
    if filled_clues_count == 0:
        return False, "Board is empty. Please enter at least one clue.", None

    from core.csp_model import initialize_domains

    domains_check = initialize_domains(user_sudoku_grid, apply_initial_reduction=False)
    if domains_check is None:
        return False, "Invalid board: duplicate numbers found in a row, column, or 3x3 box.", None

    result = solve_sudoku_csp(user_sudoku_grid, record_trace=False)
    if not result["is_solvable"]:
        return False, "Unsolvable puzzle: no valid Sudoku solution exists for these clues.", None

    return True, "Valid and solvable Sudoku puzzle!", result["solved_grid"]